// Cutouts are already identified by exact edge comparisons in the mid layer.
// Associate only those temporary silhouettes with registry anchors so switching
// to high doesn't drop an entire skyline when the first four files arrive.
export function createInfillMask(group, pieces, source, buffers) {
  const {ids, geometry} = source;
  const p = geometry.attributes.position;
  for (const piece of pieces) {
    let left = Infinity, right = -Infinity, front = Infinity, back = -Infinity;
    for (let i = piece.start; i < piece.end; i++) {
      const x = p.getX(ids[i]), z = p.getZ(ids[i]);
      left = Math.min(left, x);
      right = Math.max(right, x);
      front = Math.min(front, z);
      back = Math.max(back, z);
    }
    piece.x = (left + right) / 2;
    piece.z = (front + back) / 2;
  }
  let matched = false;
  const slots = buffers.map(mesh => mesh && {
    mesh, geometry: mesh.geometry, original: mesh.geometry.index.array.slice(),
  });
  function match(landmarks, enu) {
    if (matched) return;
    matched = true;
    const cells = new Map(), span = 350;
    const key = (x,z) => x + ':' + z;
    for (const [order, lm] of landmarks.entries()) {
      const {x,z} = enu.wgs84ToLocal(lm.lon, lm.lat);
      const cell = key(Math.floor(x / span), Math.floor(z / span));
      if (!cells.has(cell)) cells.set(cell, []);
      cells.get(cell).push({x,z,order,id:lm.id});
    }
    for (const piece of pieces) {
      let closest = Infinity, owner, first = Infinity;
      const col = Math.floor(piece.x/span), row = Math.floor(piece.z/span);
      for (let i = col - 1; i <= col + 1; i++) for (let j = row - 1; j <= row + 1; j++) {
        const cell = cells.get(key(i,j));
        if (!cell) continue;
        for (const lm of cell) {
          const d = (lm.x - piece.x)**2 + (lm.z - piece.z)**2;
          if (d < closest || (d === closest && lm.order < first)) {
            closest = d; owner = lm.id; first = lm.order;
          }
        }
      }
      // Missing or out-of-district ownership can occur at a shared border.
      // Preserve those silhouettes until a complete district is available.
      if (closest > 350**2) continue;
      piece.owner = owner;
    }
  }
  let filtered = false;
  function show(high, completed) {
    if (!high && !filtered) { group.visible = true; return; }
    let any = false;
    for (let family = 0; family < slots.length; family++) {
      if (!slots[family]) continue;
      const {geometry, original} = slots[family];
      const index = geometry.index;
      let offset = 0;
      if (!high) {
        index.array.set(original);
        offset = original.length;
      } else {
        for (const piece of pieces) {
          if (completed.has(piece.owner)) continue;
          const start = piece.from[family], end = piece.to[family];
          if (start === end) continue;
          index.array.set(original.subarray(start, end), offset);
          offset += end - start;
        }
      }
      slots[family].mesh.visible = offset > 0;
      geometry.setDrawRange(0, offset);
      index.needsUpdate = true;
      any ||= offset > 0;
    }
    group.visible = any;
    filtered = high;
  }
  return {match, show};
}
