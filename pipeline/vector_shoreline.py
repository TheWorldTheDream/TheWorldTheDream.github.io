"""Clip a gridded ground model to OSM banks, including islands and river bends.

Optional build_region.py backend for --ground-json. Requires Shapely >= 2.1.
All clipping is in local metres. Both LODs share the same shoreline and water.
"""
import numpy as np
import shapely as sh
from shapely.geometry import shape

from gltf_util import MeshBuilder, compute_vertex_normals, write_glb


def _mesh(polygons):
    # GEOS returns a collection per polygon. Share all coincident grid corners.
    tris = sh.get_parts(sh.constrained_delaunay_triangles(polygons))
    coords = sh.get_coordinates(tris).reshape(-1, 4, 2)[:, :3].astype(np.float32)
    a, b, c = coords.transpose(1, 0, 2)
    u, v = b - a, c - a
    cross = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    coords[cross > 0] = coords[cross > 0, ::-1]
    # Negative XZ area is upward-facing in a Y-up frame.
    pts, idx = np.unique(coords[np.abs(cross) > 1e-6].reshape(-1, 2), axis=0, return_inverse=True)
    return pts, idx.reshape(-1, 3).astype(np.uint32)


def _match_edges(cells, xs, zs):
    """A 2:1 coarse tile meets a fine tile at every other sample.

    Insert the missing midpoints in the outermost cell rings before clipping.
    GEOS retains them in the constrained triangulation even on straight edges.
    """
    nx, nz = len(xs) - 1, len(zs) - 1
    rim = np.arange(len(cells)).reshape(nz, nx)
    for k in np.unique(np.r_[rim[0], rim[-1], rim[:, 0], rim[:, -1]]):
        j, i = divmod(k, nx)
        a, b = xs[i:i + 2]
        c, d = zs[j:j + 2]
        ring = [(a, c)]
        if j == 0:
            ring.append(((a + b) / 2, c))
        ring.append((b, c))
        if i == nx - 1:
            ring.append((b, (c + d) / 2))
        ring.append((b, d))
        if j == nz - 1:
            ring.append(((a + b) / 2, d))
        ring.append((a, d))
        if i == 0:
            ring.append((a, (c + d) / 2))
        cells[k] = sh.Polygon(ring)


def build_banks(region, features, enu, ground, lc, level, simplify_m=0.65, match_lod_edges=False,
                site_grades=(), preserve_ground_banks=False, terrain_exclusions=(), terrain_seam_heights=None,
                *, compact_indices=False):
    def project(coords):
        return (coords - [enu.lon0, enu.lat0]) * [enu.m_per_lon, -enu.m_per_lat]

    w, s, e, n = ground.bounds
    (left, top), (right, bottom) = project(np.array([[w, n], [e, s]]))
    block = sh.box(left, top, right, bottom)
    def water_levels(points):
        if not callable(level):
            return np.full(len(points), float(level))
        ll = points / [enu.m_per_lon, -enu.m_per_lat] + [enu.lon0, enu.lat0]
        return np.asarray(level(ll[:, 0], ll[:, 1]), dtype=float)
    bodies = [sh.transform(shape(f["geometry"]), project) for f in features]
    water = sh.union_all(bodies).intersection(block)
    if simplify_m > 0:
        water = water.simplify(simplify_m)
    # Detailed terrain replaces the actual mapped polygon in every LOD. Its
    # border is a land-to-land seam, not a river bank or a depth skirt.
    excluded = sh.union_all(list(terrain_exclusions)).intersection(block)
    water_stats = {"triangles": 0, "bytes": 0}
    if not water.is_empty:
        wet, wet_idx = _mesh(water)
        surface = MeshBuilder("water_surface", base_color=(0.07, 0.34, 0.52, 0.94),
                              metallic=0.35, roughness=0.14, double_sided=True, alpha_mode="BLEND")
        water_pos = np.insert(wet, 1, water_levels(wet), axis=1)
        surface.add_mesh(water_pos, wet_idx.ravel(), uv=wet * 0.012)
        water_stats = write_glb(region / "water/water.glb", [surface], scene_name="Water",
                                compact_indices=compact_indices)

    def terrain(lod, cols, rows):
        xs = np.linspace(left, right, cols + 1)
        zs = np.linspace(top, bottom, rows + 1)
        cells = sh.box(xs[:-1], zs[:-1, None], xs[1:], zs[1:, None]).ravel()
        if match_lod_edges and lod == "low":
            _match_edges(cells, xs, zs)
        sh.prepare(water)
        mask = sh.intersects(water, cells)
        cells[mask] = sh.difference(cells[mask], water)
        if not excluded.is_empty:
            mask = sh.intersects(excluded, cells)
            cells[mask] = sh.difference(cells[mask], excluded)
        # A coarse grid can bridge right over a graded field. Constrain its
        # outline before triangulation, keeping both halves of each split cell.
        for footprint, _ in site_grades:
            mask = sh.intersects(footprint, cells)
            inside = sh.intersection(cells[mask], footprint)
            cells[mask] = sh.difference(cells[mask], footprint)
            cells = np.concatenate((cells, inside))
        xz, idx = _mesh(cells)
        ll = xz / [enu.m_per_lon, -enu.m_per_lat] + [enu.lon0, enu.lat0]
        ll = np.clip(ll, [w, s], [e, n])
        heights = np.array([ground.sample(*p) for p in ll])
        for footprint, ceiling in site_grades:
            mask = sh.dwithin(footprint, sh.points(xz), .001)
            if callable(ceiling):
                # A surveyed road surface can establish an exact narrow
                # subgrade instead of flattening the surrounding hillside.
                heights[mask] = ceiling(xz[mask])
            else:
                heights[mask] = np.minimum(heights[mask], ceiling)
        if not excluded.is_empty and terrain_seam_heights is not None:
            seam = sh.dwithin(excluded.boundary, sh.points(xz), .002)
            heights[seam] = terrain_seam_heights(xz[seam])
        land = np.insert(xz, 1, heights, axis=1)
        color = np.tile([0.25, 0.28, 0.30], (len(land), 1))
        if lc:
            cover = np.array([lc.sample_nearest(*p) for p in ll])
            color[cover == 10] = (0.10, 0.30, 0.14)
            color[np.isin(cover, [20, 30, 40])] = (0.22, 0.36, 0.17)
        terrain_mb = MeshBuilder("terrain_surface", use_vertex_color=True, metallic=0.02, roughness=0.92)

        # Boundary edges have no opposite half-edge. Close each exposed bank
        # down to the river bed using the actual interpolated shoreline heights.
        edges = np.vstack((idx[:, [0, 1]], idx[:, [1, 2]], idx[:, [2, 0]]))
        _, first, counts = np.unique(np.sort(edges, axis=1), axis=0, return_index=True, return_counts=True)
        boundary_edges = edges[first[counts == 1]]
        if not excluded.is_empty:
            midpoints = xz[boundary_edges].mean(axis=1)
            site_edges = sh.dwithin(excluded.boundary, sh.points(midpoints), .002)
            boundary_edges = boundary_edges[~site_edges]
        boundary_underside = water_levels(xz[boundary_edges].reshape(-1, 2)).reshape(-1, 2) - 2
        normals = None
        if preserve_ground_banks:
            # Some real coastal terrain sits below the synthetic water-bed
            # depth. Lower each skirt bottom to keep its winding and retain
            # measured top heights, including the shared tile boundaries.
            boundary_underside = np.minimum(boundary_underside, land[boundary_edges, 1] - .05)
        elif callable(level):
            # A mountain pond's water estimate can sit above the neighbouring
            # DSM. Keep a positive bank height to avoid folded vertical quads.
            bank = land[boundary_edges, 1]
            land[boundary_edges, 1] = np.maximum(bank, boundary_underside + 2.05)
        if preserve_ground_banks or callable(level):
            # A thin shoreline sliver may face >90 degrees from its averaged
            # vertex normal. Give only these vertices the upward hemisphere
            # common to all adjacent, consistently wound terrain triangles.
            normal_land = land.astype(np.float32) if preserve_ground_banks else land
            normals = compute_vertex_normals(normal_land, idx.ravel())
            a, b, c = normal_land[idx].transpose(1, 0, 2)
            normals[idx[np.einsum("ij,ikj->ik", np.cross(b - a, c - a), normals[idx]) <= 0]] = (0, 1, 0)
        terrain_mb.add_mesh(land, idx.ravel(), nor=normals, uv=xz / 30, col=color)
        for (i, j), underside in zip(boundary_edges, boundary_underside):
            a, b = land[i], land[j]
            terrain_mb.add_quad((a[0], underside[0], a[2]), (b[0], underside[1], b[2]), b, a,
                                color=(0.26, 0.25, 0.23))
        if not water.is_empty:
            bed = water_pos.copy()
            bed[:, 1] -= 2
            terrain_mb.add_mesh(bed, wet_idx.ravel(), uv=wet / 30, col=(0.055, 0.10, 0.12))
        return write_glb(region / f"terrain/terrain-{lod}.glb", [terrain_mb], scene_name=f"terrain-{lod}",
                         compact_indices=compact_indices)

    low_size = (74, 60) if match_lod_edges else (64, 52)
    return terrain("low", *low_size), terrain("mid", 148, 120), water_stats
