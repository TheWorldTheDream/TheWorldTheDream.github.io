/** Geometry ownership and local surface-stage sampling for the actual GLB water mesh. */

const EPSILON = 1e-6;

function coordinatesOf(root, mesh, THREE) {
  root.updateMatrixWorld(true);
  const transform = new THREE.Matrix4().copy(root.matrixWorld).invert().multiply(mesh.matrixWorld);
  const position = mesh.geometry.getAttribute('position');
  const data = new Float64Array(position.count * 3);
  const point = new THREE.Vector3();
  for (let i = 0; i < position.count; i++) {
    point.fromBufferAttribute(position, i).applyMatrix4(transform).toArray(data, i * 3);
  }
  return data;
}

function triangleIndices(geometry) {
  const index = geometry.getIndex();
  return index ? index.array : Array.from({ length: geometry.getAttribute('position').count }, (_, i) => i);
}

/** Build a read-only XZ spatial index. Its Y values come from the rendered surface facets. */
export function createWaterSurfaceSampler(THREE, root, waterGroup) {
  if (!waterGroup) return null;
  const triangles = [];
  let xmin = Infinity, xmax = -Infinity, zmin = Infinity, zmax = -Infinity;
  waterGroup.traverse((mesh) => {
    if (!mesh.isMesh || !mesh.geometry?.getAttribute('position')) return;
    const coords = coordinatesOf(root, mesh, THREE);
    const index = triangleIndices(mesh.geometry);
    for (let i = 0; i + 2 < index.length; i += 3) {
      const a = index[i] * 3, b = index[i + 1] * 3, c = index[i + 2] * 3;
      const ax = coords[a], az = coords[a + 2];
      const ux = coords[b] - ax, uz = coords[b + 2] - az;
      const vx = coords[c] - ax, vz = coords[c + 2] - az;
      const det = ux * vz - uz * vx;
      // Vertical retaining faces and degenerate triangles are not navigable surfaces.
      if (!Number.isFinite(det) || Math.abs(det) <= EPSILON) continue;
      const minX = Math.min(ax, coords[b], coords[c]);
      const maxX = Math.max(ax, coords[b], coords[c]);
      const minZ = Math.min(az, coords[b + 2], coords[c + 2]);
      const maxZ = Math.max(az, coords[b + 2], coords[c + 2]);
      triangles.push({ ax, az, ay: coords[a + 1], ux, uz, vx, vz, det,
        uy: coords[b + 1] - coords[a + 1], vy: coords[c + 1] - coords[a + 1],
        minX, maxX, minZ, maxZ });
      xmin = Math.min(xmin, minX); xmax = Math.max(xmax, maxX);
      zmin = Math.min(zmin, minZ); zmax = Math.max(zmax, maxZ);
    }
  });
  if (!triangles.length) return null;
  // A legacy manifest may omit a reference stage. Use an area-weighted median
  // of actual facets, rather than a fixed sea-level assumption.
  const stages = triangles.map(t => ({ y: t.ay + (t.uy + t.vy) / 3, area: Math.abs(t.det) / 2 })).sort((a, b) => a.y - b.y);
  const totalArea = stages.reduce((sum, t) => sum + t.area, 0);
  let areaBefore = 0;
  let referenceHeight = stages[0].y;
  for (const stage of stages) {
    areaBefore += stage.area;
    if (areaBefore >= totalArea / 2) { referenceHeight = stage.y; break; }
  }
  const cell = Math.max(16, Math.min(256, Math.sqrt((xmax - xmin) * (zmax - zmin) / triangles.length) * 5));
  const buckets = new Map(), large = [];
  const bucketKey = (x, z) => `${x}:${z}`;
  for (let index = 0; index < triangles.length; index++) {
    const t = triangles[index];
    const x0 = Math.floor(t.minX / cell), x1 = Math.floor(t.maxX / cell);
    const z0 = Math.floor(t.minZ / cell), z1 = Math.floor(t.maxZ / cell);
    if ((x1 - x0 + 1) * (z1 - z0 + 1) > 64) {
      large.push(index);
      continue;
    }
    for (let x = x0; x <= x1; x++) {
      for (let z = z0; z <= z1; z++) {
        const key = bucketKey(x, z);
        const list = buckets.get(key);
        if (list) list.push(index);
        else buckets.set(key, [index]);
      }
    }
  }
  return {
    bounds: [xmin, zmin, xmax, zmax],
    referenceHeight,
    sample(x, z) {
      if (x < xmin - EPSILON || x > xmax + EPSILON || z < zmin - EPSILON || z > zmax + EPSILON) return null;
      const candidates = buckets.get(bucketKey(Math.floor(x / cell), Math.floor(z / cell))) || [];
      let height = -Infinity;
      const test = (index) => {
        const t = triangles[index];
        if (x < t.minX - EPSILON || x > t.maxX + EPSILON || z < t.minZ - EPSILON || z > t.maxZ + EPSILON) return;
        const dx = x - t.ax, dz = z - t.az;
        const a = (dx * t.vz - dz * t.vx) / t.det;
        const b = (t.ux * dz - t.uz * dx) / t.det;
        if (a < -EPSILON || b < -EPSILON || a + b > 1 + EPSILON) return;
        height = Math.max(height, t.ay + a * t.uy + b * t.vy);
      };
      for (const i of candidates) test(i);
      for (const i of large) test(i);
      return Number.isFinite(height) ? height : null;
    },
  };
}

/** Assign exact source cores first, then the actual terrain-covered context.
 * Each district's narrow core retains small local water bodies even if a
 * broad neighbouring background uses a simplified version of the same OSM map.
 */
export function waterCoverageOrder(regions) {
  const area = b => (b[2] - b[0]) * (b[3] - b[1]);
  const entries = regions.map(region => ({ region, core: region.waterCoverageBounds(), extent: region.waterCoverageExtent() }))
    .filter(entry => entry.core && entry.extent);
  entries.sort((a, b) => area(a.core) - area(b.core) || a.region.id.localeCompare(b.region.id));
  const cores = entries.map(entry => entry.core);
  const earlierExtents = [];
  for (let i = 0; i < entries.length; i++) {
    const { region, core, extent } = entries[i];
    region.setWaterCoverage({ core, coreExclusions: cores.slice(0, i), fringeExclusions: [...cores, ...earlierExtents] });
    earlierExtents.push(extent);
  }
  return entries.map(entry => entry.region);
}

function clipHalfPlane(polygon, axis, boundary, keepGreater) {
  if (!polygon.length) return [];
  const output = [];
  const inside = p => keepGreater ? p[axis] >= boundary : p[axis] <= boundary;
  for (let i = 0; i < polygon.length; i++) {
    const a = polygon[i], b = polygon[(i + 1) % polygon.length];
    const ai = inside(a), bi = inside(b);
    if (ai) output.push(a);
    if (ai !== bi) {
      const t = (boundary - a[axis]) / (b[axis] - a[axis]);
      const p = { x: a.x + (b.x - a.x) * t, z: a.z + (b.z - a.z) * t,
        weights: a.weights.map((w, j) => w + (b.weights[j] - w) * t) };
      p[axis] = boundary;
      output.push(p);
    }
  }
  return output;
}

function polygonMinusRect(polygon, rect) {
  // The four disjoint exterior half-strips together cover the rectangle's complement.
  const out = [];
  let remaining = polygon;
  for (const [axis, value, greater] of [['x', rect[0], true], ['x', rect[2], false], ['z', rect[1], true], ['z', rect[3], false]]) {
    const outside = clipHalfPlane(remaining, axis, value, !greater);
    if (outside.length >= 3) out.push(outside);
    remaining = clipHalfPlane(remaining, axis, value, greater);
    if (remaining.length < 3) break;
  }
  return out;
}

function touchesRect(poly, rect) {
  let minX = Infinity, minZ = Infinity, maxX = -Infinity, maxZ = -Infinity;
  for (const p of poly) {
    minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x);
    minZ = Math.min(minZ, p.z); maxZ = Math.max(maxZ, p.z);
  }
  return maxX > rect[0] && minX < rect[2] && maxZ > rect[1] && minZ < rect[3];
}

function polygonInsideRect(polygon, rect) {
  let result = polygon;
  for (const [axis, boundary, greater] of [['x', rect[0], true], ['x', rect[2], false], ['z', rect[1], true], ['z', rect[3], false]]) {
    result = clipHalfPlane(result, axis, boundary, greater);
    if (result.length < 3) return [];
  }
  return result;
}

function subtractCoverage(pieces, rectangles) {
  for (const rect of rectangles) {
    pieces = pieces.flatMap(poly => touchesRect(poly, rect) ? polygonMinusRect(poly, rect) : [poly]);
    if (!pieces.length) break;
  }
  return pieces;
}

/** Clip overlapping legacy water, preserving original attributes and facet height interpolation.
 * Both core and context ownership rectangles are in the world ENU frame.
 */
export function clipWaterCoverage(THREE, waterGroup, coverage) {
  if (!waterGroup || !coverage) return;
  waterGroup.updateWorldMatrix(true, true);
  waterGroup.traverse(mesh => {
    if (!mesh.isMesh || !mesh.geometry?.getAttribute('position')) return;
    const source = mesh.geometry;
    const position = source.getAttribute('position');
    const index = triangleIndices(source);
    const transformed = new Float64Array(position.count * 2);
    const v = new THREE.Vector3();
    for (let i = 0; i < position.count; i++) {
      v.fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld);
      transformed[2 * i] = v.x; transformed[2 * i + 1] = v.z;
    }
    const attributes = Object.entries(source.attributes);
    const values = new Map(attributes.map(([name, attr]) => {
      const list = [];
      for (let i = 0; i < attr.count; i++) for (let j = 0; j < attr.itemSize; j++) list.push(attr.getComponent(i, j));
      return [name, list];
    }));
    const result = [];
    let clipped = false, nextVertex = position.count;
    for (let t = 0; t + 2 < index.length; t += 3) {
      const original = [index[t], index[t + 1], index[t + 2]];
      const triangle = original.map((id, i) => ({ id, x: transformed[id * 2], z: transformed[id * 2 + 1], weights: [+(i === 0), +(i === 1), +(i === 2)] }));
      const ownCore = touchesRect(triangle, coverage.core) ? polygonInsideRect(triangle, coverage.core) : [];
      const corePieces = ownCore.length ? subtractCoverage([ownCore], coverage.coreExclusions) : [];
      const fringePieces = subtractCoverage([triangle], coverage.fringeExclusions);
      const pieces = [...corePieces, ...fringePieces];
      if (pieces.length === 1 && pieces[0].length === 3 && pieces[0].every((p, i) => p === triangle[i])) {
        result.push(...original);
        continue;
      }
      clipped = true;
      const vertex = (p) => {
        if (p.id !== undefined) return p.id;
        if (p.generated !== undefined) return p.generated;
        for (const [name, attr] of attributes) {
          const data = values.get(name);
          for (let j = 0; j < attr.itemSize; j++) {
            data.push(p.weights.reduce((sum, weight, i) => sum + weight * attr.getComponent(original[i], j), 0));
          }
          if (name === 'normal' && attr.itemSize === 3) {
            const i = data.length - 3;
            const norm = Math.hypot(data[i], data[i + 1], data[i + 2]);
            if (norm > EPSILON) for (let j = 0; j < 3; j++) data[i + j] /= norm;
          }
        }
        p.generated = nextVertex++;
        return p.generated;
      };
      for (const poly of pieces) for (let j = 1; j + 1 < poly.length; j++) {
        const a = poly[0], b = poly[j], c = poly[j + 1];
        if (Math.abs((b.x - a.x) * (c.z - a.z) - (b.z - a.z) * (c.x - a.x)) <= EPSILON) continue;
        result.push(vertex(a), vertex(b), vertex(c));
      }
    }
    if (!clipped) return;
    const geometry = new THREE.BufferGeometry();
    for (const [name, attr] of attributes) geometry.setAttribute(name, new THREE.Float32BufferAttribute(values.get(name), attr.itemSize));
    geometry.setIndex(result);
    geometry.computeBoundingBox();
    geometry.computeBoundingSphere();
    mesh.geometry = geometry;
    source.dispose();
  });
}
