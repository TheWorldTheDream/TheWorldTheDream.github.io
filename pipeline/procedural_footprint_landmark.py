#!/usr/bin/env python3
"""Compact, source-footprint-faithful procedural building asset generator.

For mapped buildings awaiting individual architectural review. These are
procedural LoD2+ context assets; no photo verification or fabricated signature
crowns. Geometry follows the original outline, courtyard and supplied height.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import shapely
from shapely.affinity import affine_transform
from shapely.geometry import shape
from shapely.geometry.polygon import orient

from build_region import LocalENU
from gltf_util import MeshBuilder, write_glb


def local_outline(feature, lon, lat, yaw_deg):
    """Map real source geometry into the viewer's inverse landmark yaw."""
    enu = LocalENU(lon, lat)
    a = math.radians(yaw_deg)
    c, s = math.cos(a), math.sin(a)
    geometry = affine_transform(shape(feature['geometry']), [enu.m_per_lon, 0, 0, -enu.m_per_lat,
                                                               -lon * enu.m_per_lon, lat * enu.m_per_lat])
    geometry = affine_transform(geometry, [c, -s, s, c, 0, 0])
    if not geometry.is_valid:
        geometry = shapely.make_valid(geometry)
    return geometry


def polygon_parts(geometry):
    for part in shapely.get_parts(geometry):
        if part.geom_type == 'Polygon' and part.area > .01:
            yield orient(part, sign=-1)
        elif part.geom_type in ('MultiPolygon', 'GeometryCollection'):
            yield from polygon_parts(part)


class Surface:
    """Accumulate material-specific planar quads and triangles in one batch."""
    def __init__(self, material, color, metallic=.04, emissive=(0, 0, 0)):
        self.mesh = MeshBuilder(material, base_color=(*color, 1.0), metallic=metallic, emissive=emissive)
        self.positions = []
        self.indices = []
        self.uvs = []

    def face(self, pts):
        pts = np.asarray(pts, dtype=np.float32)
        if len(pts) == 4:
            indices = (0, 1, 2, 0, 2, 3)
        else:
            indices = (0, 1, 2)
        # A tiny sliver may be introduced by polygon repair. It creates no
        # visible face or reliable normal in the compiled float32 geometry.
        n = np.linalg.norm(np.cross(pts[1] - pts[0], pts[2] - pts[0]))
        if n < 1e-6:
            return
        u = np.linalg.norm(pts[1] - pts[0]) / 4
        v = np.linalg.norm(pts[-1] - pts[0]) / 4
        base = len(self.positions)
        self.positions.extend(pts)
        self.indices.extend(base + index for index in indices)
        self.uvs.extend(((0, 0), (u, 0), (u, v), (0, v))[:len(pts)])

    def finish(self):
        if self.positions:
            self.mesh.add_mesh(np.asarray(self.positions), np.asarray(self.indices), uv=np.asarray(self.uvs))
        return self.mesh


def material_style(props):
    building = str(props.get('building') or 'yes').lower()
    material = str(props.get('building:material') or '').lower()
    if building in {'apartments', 'residential', 'house', 'dormitory', 'hotel'}:
        style = 'residential'
        body = (.76, .74, .68)
        glazing = (.20, .31, .38)
        ratio, pier, spacing, storey = .60, .31, 3.4, 3.2
    elif building in {'industrial', 'warehouse', 'hangar', 'garages', 'service', 'construction', 'shed'}:
        style = 'industrial'
        body = (.65, .66, .66)
        glazing = (.20, .30, .34)
        ratio, pier, spacing, storey = .25, .58, 6.0, 5.0
    elif building in {'commercial', 'office', 'retail', 'mall'} or material in {'glass', 'mirror'}:
        style = 'commercial'
        body = (.56, .60, .61)
        glazing = (.16, .30, .39)
        ratio, pier, spacing, storey = .75, .14, 3.0, 3.8
    else:
        style = 'masonry'
        body = (.72, .70, .66)
        glazing = (.21, .29, .33)
        ratio, pier, spacing, storey = .50, .42, 3.6, 3.4
    wall_material = 'mat_concrete_architectural'
    if material in {'brick', 'brickwork'}:
        wall_material = 'mat_stone_travertine_warm'
        body = (.60, .37, .30)
    elif material in {'stone', 'marble', 'sandstone'}:
        wall_material = 'mat_stone_travertine_warm'
    elif material in {'metal', 'steel', 'aluminium', 'aluminum'}:
        wall_material = 'mat_metal_anodized_silver'
    colour = str(props.get('building:colour') or '').strip()
    if len(colour) == 7 and colour[0] == '#':
        try:
            body = tuple(.18 + .82 * int(colour[i:i+2], 16) / 255 for i in (1, 3, 5))
        except ValueError:
            pass
    return style, wall_material, body, glazing, ratio, pier, spacing, storey


def cap(surface, polygon, height, down=False):
    for triangle in shapely.get_parts(shapely.constrained_delaunay_triangles(polygon)):
        xy = np.asarray(triangle.exterior.coords[:3], dtype=np.float32)
        points = np.column_stack((xy[:, 0], np.full(3, height), xy[:, 1]))
        if (np.cross(points[1] - points[0], points[2] - points[0])[1] < 0) != down:
            points = points[::-1]
        surface.face(points)


def wall_segment(surface, a, b, low, high):
    surface.face(((a[0], low, a[1]), (b[0], low, b[1]), (b[0], high, b[1]), (a[0], high, a[1])))


def facade_edge(a, b, body, frame, glazing, low, high, floors, ratio, pier, spacing, detail, compact=False):
    length = float(np.linalg.norm(b - a))
    if length < .4 or high - low < .8:
        wall_segment(body, a, b, low, high)
        return
    tangent = (b - a) / length
    normal = np.array([-tangent[1], tangent[0]])
    depth = min(.34, max(.12, length*.10))
    bays = max(1, round(length / spacing))
    # For very large / complex buildings retain the real volume, while
    # limiting repeated facade detail rather than generating fake towers.
    bays = min(bays, detail)
    glass_inset = -.85 * depth
    def point(along, y, off):
        x, z = a + along*tangent + off*normal
        return x, y, z
    def stripe(material, u0, u1, y0, y1, inset, reveal):
        # Slightly inset the spandrel to prevent coplanar overlap with
        # the continuous piers that reach the original footprint boundary.
        surface_offset = -.025
        material.face((point(u0, y0, surface_offset), point(u1, y0, surface_offset),
                       point(u1, y1, surface_offset), point(u0, y1, surface_offset)))
        if reveal:
            material.face((point(u0, y1, surface_offset), point(u1, y1, surface_offset),
                           point(u1, y1, inset), point(u0, y1, inset)))
            material.face((point(u1, y0, surface_offset), point(u0, y0, surface_offset),
                           point(u0, y0, inset), point(u1, y0, inset)))
    # Continuous recessed opaque structural glass backing, with physical
    # stone/metal rails and piers in front. This yields readable real depth
    # without issuing thousands of independent draw calls or texture grids.
    glazing.face((point(0, low, glass_inset), point(length, low, glass_inset),
                   point(length, high, glass_inset), point(0, high, glass_inset)))
    step = (high-low)/floors
    for fl in range(floors):
        y0 = low + fl*step
        stripe(body, 0, length, y0, y0+step*(1-ratio), -depth, reveal=fl%4 == 0 and (not compact or length>4))
    # Short survey segments in curved or stepped profiles need no giant
    # corner column at every survey vertex. Keep the source shape and floor
    # strips, while long planar facade faces carry visible 3D subdivisions.
    if compact and length<3.0:
        return
    bay_width = length/bays
    # Pillars on the exterior footprint, recessed reveal side walls next
    # to the panes and narrow intermediate mullions near the glass.
    for i in range(bays+1):
        center = i*bay_width
        w = min(.90, max(.11, bay_width*pier))
        u0, u1 = max(0,center-w*.5), min(length,center+w*.5)
        body.face((point(u0, low, 0), point(u1, low, 0), point(u1, high, 0), point(u0, high, 0)))
        body.face((point(u0, low, -depth), point(u0, low, 0), point(u0, high, 0), point(u0, high, -depth)))
        body.face((point(u1, low, 0), point(u1, low, -depth), point(u1, high, -depth), point(u1, high, 0)))
    if bay_width >= 2.1 and (not compact or bays>1):
        for i in range(bays):
            u = (i+.5)*bay_width
            u0,u1 = u-.035,u+.035
            frame.face((point(u0, low, glass_inset+.04), point(u1, low, glass_inset+.04),
                        point(u1, high, glass_inset+.04), point(u0, high, glass_inset+.04)))
            frame.face((point(u0,low,glass_inset),point(u0,low,glass_inset+.04),
                        point(u0,high,glass_inset+.04),point(u0,high,glass_inset)))
            frame.face((point(u1,low,glass_inset+.04),point(u1,low,glass_inset),
                        point(u1,high,glass_inset),point(u1,high,glass_inset+.04)))


def build_procedural_footprint(out_path: Path, cand, feature, height_m, foundation_depth=3.0, triangle_budget=650, compact=False,
                               combined=None, base_offset=0.0):
    """Build source extruded polygons; geometry and texture budgets independent of hero gate."""
    props = feature.get('properties', {})
    geometry = local_outline(feature, cand['lon'], cand['lat'], cand.get('yawDeg', 0))
    if compact:
        simplified=geometry.simplify(.15,preserve_topology=True)
        if not simplified.is_empty and abs(simplified.area-geometry.area)<=geometry.area*.01:
            geometry=simplified
    polygons = list(polygon_parts(geometry))
    if not polygons:
        raise ValueError(f'No valid source polygon for {cand["osmType"]}/{cand["osmId"]}')
    height = float(height_m)
    if not math.isfinite(height) or height <= 0:
        raise ValueError(f'Invalid building height {height!r}')
    style, material, color, glass_color, ratio, pier, spacing, storey = material_style(props)
    body = Surface(material, color)
    frame = Surface('mat_metal_anodized_silver', (.33,.36,.37), metallic=.38)
    glass = Surface('mat_glass_clear_structural', glass_color, metallic=.20, emissive=(.025,.027,.03))
    roof = Surface('mat_concrete_architectural', (.47,.48,.48))
    footing = body if compact else Surface('mat_concrete_architectural', (.58,.57,.54))
    try:
        floors = max(1, int(round(float(props.get('building:levels')))))
    except (TypeError, ValueError):
        floors = max(1, round(height/storey))
    edge_count = sum(sum(len(r.coords)-1 for r in (p.exterior, *p.interiors)) for p in polygons)
    # The independently loaded context assets must stay compact across a
    # whole city. Prioritize exact outlines and keep representative 3D relief;
    # for tall or complex source shapes use grouped approximate floor rhythm.
    floors_rendered = min(floors, max(1, min(90, int(triangle_budget*.62)//max(1, 3*edge_count))))
    detail = max(1, min(20, int(triangle_budget*.30)//max(1, 12*edge_count)))
    roof_band = min(.30, height*.10)
    for polygon in polygons:
        for ring in (polygon.exterior, *polygon.interiors):
            coords = np.asarray(ring.coords)
            for a,b in zip(coords[:-1], coords[1:]):
                if np.linalg.norm(b-a) < 1e-5:
                    continue
                wall_segment(footing, a, b, -foundation_depth, 0)
                facade_edge(a,b,body,frame,glass,0,height-roof_band,floors_rendered,ratio,pier,spacing,detail,compact)
                wall_segment(body,a,b,height-roof_band,height)
        cap(roof, polygon, height)
        cap(footing, polygon, -foundation_depth, down=True)
    surfaces=(body,frame,glass,roof) if compact else (body,frame,glass,roof,footing)
    if combined is None:
        active = [surface.finish() for surface in surfaces if surface.positions]
        stats = write_glb(out_path, active, scene_name=out_path.stem)
    else:
        # Each grouped building retains its own true outline, base elevation
        # and height. Batch shared material groups without duplicating draws.
        for surface in surfaces:
            if not surface.positions:
                continue
            mesh = surface.mesh
            key = (mesh.name, tuple(mesh.base_color), mesh.metallic, tuple(mesh.emissive))
            vertices = np.asarray(surface.positions, dtype=np.float32)
            vertices[:, 1] += base_offset
            if key not in combined:
                surface.positions = list(vertices)
                combined[key] = surface
            else:
                target=combined[key]
                start=len(target.positions)
                target.positions.extend(vertices)
                target.indices.extend(start+i for i in surface.indices)
                target.uvs.extend(surface.uvs)
        stats=None
    return stats, f'{style}_procedural', [
        f'OSM {cand["osmType"]}/{cand["osmId"]} mapped exterior outline and any courtyard holes retained; height {height:.2f}m.',
        f'Deterministic typological window strips, recessed glazing and piers (rendered floor grouping {floors_rendered}/{floors}). Individual facade, roof type, entrances, structure and lighting are unverified.',
    ] + (['Compact context rendition uses topology-preserving 0.15m simplification only when area change is within 1%.'] if compact else [])


def build_procedural_cluster(out_path: Path, components, triangle_budget=650):
    """Combine an existing grouped registry asset without merging building shapes.

    components contain candidate anchor, source feature, individual height,
    foundation depth and base elevation offset. This preserves the source
    footprints and grouping already expressed by the registry's cutout IDs.
    """
    combined = {}
    evidence = []
    for component in components:
        _, _, facts = build_procedural_footprint(out_path, **component, triangle_budget=triangle_budget, combined=combined)
        evidence.extend(facts)
    if len(combined) > 16:
        # Multi-source context only: use a common tint per canonical material
        # when numerous source color tags would exceed the draw budget.
        grouped={}
        for surface in combined.values():
            key=surface.mesh.name
            if key not in grouped:
                grouped[key]=surface
            else:
                target=grouped[key];start=len(target.positions)
                target.positions.extend(surface.positions)
                target.indices.extend(start+i for i in surface.indices)
                target.uvs.extend(surface.uvs)
        combined=grouped
    return write_glb(out_path,[surface.finish() for surface in combined.values()],scene_name=out_path.stem), evidence
