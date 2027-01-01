#!/usr/bin/env python3
"""Build the two surveyed Hongqiao terminal buildings at their true site.

Source inputs: OSM areas/parking-position centerlines, Copernicus DSM/ground,
and separately reviewed camera photographs. Roof height profiles are design-
and DSM-informed approximations; no external photograph is used as texture.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString, Point, box, shape
from shapely.ops import nearest_points

from build_region import RasterGrid
from gltf_util import MeshBuilder, REPO_ROOT, write_glb
from sync_building_provenance import inspect_glb_provenance

REGION = REPO_ROOT / "asia/china/shanghai/shanghai/hongqiao-airport"
RAW = REPO_ROOT / "raw-sources/shanghai/hongqiao-airport"
AUDIT = REPO_ROOT / "raw-sources/shanghai/hongqiao-terminal-heroes"
TERMINALS = {93184730: "hongqiao-t1-terminal", 21913345: "hongqiao-t2-terminal"}
ALIGNMENT_DEG = -2.7


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def material(name, rgb, **kwargs):
    return MeshBuilder(name, base_color=(*rgb, 1.0), **kwargs)


def polygons(geom):
    return [p for p in sh.get_parts(sh.make_valid(geom)) if p.geom_type == "Polygon" and p.area > 0.02]


def lines(geom):
    return [p for p in sh.get_parts(geom) if p.geom_type == "LineString" and p.length > 0.02]


def xyz(p, height):
    return float(p[0]), float(height), float(p[1])


def unit(vector):
    return vector / max(1e-9, np.linalg.norm(vector))


def line_point(a, u, distance, normal, offset, height):
    return xyz(a + u * distance + normal * offset, height)


class Plan:
    def __init__(self, osm_id, features):
        self.osm_id = osm_id
        feature = next(r for r in features
                       if r["properties"]["osm_id"] == osm_id
                       and r["geometry"]["type"] in ["Polygon", "MultiPolygon"])
        source = shape(feature["geometry"])
        c = source.centroid
        self.lon, self.lat = c.x, c.y
        self.mlon = 111320 * math.cos(math.radians(self.lat))
        self.mlat = 110960
        self.fp = self.project(source)
        ground = RasterGrid(load(RAW / "raster/ground.json"))
        dsm = RasterGrid(load(RAW / "raster/dem.json"))
        self.base = round(ground.sample(self.lon, self.lat), 3)
        surface = []
        x0, z0, x1, z1 = self.fp.bounds
        for x in np.arange(x0, x1, 10):
            for z in np.arange(z0, z1, 10):
                if not self.fp.covers(Point(x, z)):
                    continue
                pos = rotate(Point(x, z), ALIGNMENT_DEG, origin=(0, 0))
                lon, lat = self.lon + pos.x / self.mlon, self.lat - pos.y / self.mlat
                surface.append(dsm.sample(lon, lat) - ground.sample(lon, lat))
        self.dsm_summary = dict(zip(("p50", "p90", "p98", "max"),
                                    np.round(np.percentile(surface, [50, 90, 98, 100]), 2).tolist()))
        self.parts = {}
        parts_path = RAW / "excluded-structure-geometries.geojson"
        if osm_id == 21913345:
            for part in load(parts_path)["features"]:
                if part["properties"].get("parentIds") == ["relation/21913345"]:
                    self.parts[str(part["properties"]["osm_id"])] = self.project(shape(part["geometry"]))
        self.stands = []
        distance_limit = 55 if osm_id == 93184730 else 68
        for r in features:
            if r["properties"].get("aeroway") != "parking_position" or r["geometry"]["type"] != "LineString":
                continue
            line = self.project(shape(r["geometry"]))
            a, b = Point(line.coords[0]), Point(line.coords[-1])
            if a.distance(self.fp) > b.distance(self.fp):
                a, b = b, a
            distance = a.distance(self.fp)
            if not 1 <= distance <= distance_limit or b.distance(self.fp) <= distance + 12:
                continue
            anchor = nearest_points(a, self.fp.boundary)[1]
            self.stands.append((str(r["properties"]["osm_id"]),
                                np.array(anchor.coords[0]), np.array(a.coords[0]), distance))
        self.stands.sort(key=lambda r: (r[3], r[0]))

    def project(self, p):
        p = scale(translate(p, -self.lon, -self.lat), self.mlon, -self.mlat, origin=(0, 0))
        return rotate(p, -ALIGNMENT_DEG, origin=(0, 0))

    def output(self, meshes):
        # Undo the construction alignment; bake true source azimuth into GLB ENU.
        c, s = math.cos(math.radians(ALIGNMENT_DEG)), math.sin(math.radians(ALIGNMENT_DEG))
        matrix = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]], dtype=np.float32)
        radius = peak = 0
        for mesh in meshes:
            mesh.positions = [np.asarray(v) @ matrix.T for v in mesh.positions]
            mesh.normals = [np.asarray(v) @ matrix.T for v in mesh.normals]
            p = np.concatenate(mesh.positions)
            radius = max(radius, float(np.max(np.linalg.norm(p[:, [0, 2]], axis=1))))
            peak = max(peak, float(p[:, 1].max()))
            # Exact indexed-vertex reuse after independent frame/roof geometry.
            normals = np.concatenate(mesh.normals)
            uv = np.concatenate(mesh.uvs)
            triangles = np.concatenate(mesh.indices).reshape(-1, 3)
            corners = p[triangles]
            area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
            # Tiny collinear slivers introduced by GIS polygon intersections
            # can collapse when converted to float32; drop only those faces.
            indices = triangles[area > 1e-7].reshape(-1)
            key = np.column_stack([p, normals, uv])
            _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            mesh.positions, mesh.normals, mesh.uvs = [p[first]], [normals[first]], [uv[first]]
            mesh.indices = [inv[indices].astype(np.uint32)]
            mesh._vertex_count = len(first)
        slug = TERMINALS[self.osm_id]
        path = REGION / f"landmarks/{slug}.glb"
        write_glb(path, meshes, scene_name=slug)
        return inspect_glb_provenance(path), round(radius, 2), round(peak, 2)


class RoofZone:
    def __init__(self, name, footprint, axis, knots, style, seam):
        self.name = name
        self.footprint = footprint
        self.axis = axis
        self.knots = np.array(knots, dtype=float)
        self.style = style
        self.seam = seam

    def height(self, point):
        return float(np.interp(point[self.axis], self.knots[:, 0], self.knots[:, 1]))


class Terminal:
    def __init__(self, plan):
        self.plan = plan
        self.is_t1 = plan.osm_id == 93184730
        self.conc = material("mat_concrete_architectural", (.64, .65, .63), roughness=.92, metallic=.1)
        self.silver = material("mat_metal_anodized_silver", (.80, .83, .85), roughness=.58, metallic=.50)
        self.roof = material("mat_metal_anodized_silver", (.80, .81, .79), roughness=.63, metallic=.30)
        self.dark = material("mat_metal_anodized_silver", (.28, .31, .34), roughness=.60, metallic=.38)
        self.glass = material("mat_glass_clear_structural", (.50, .65, .74), roughness=.39, metallic=.16, emissive=(.35,.30,.24))
        self.glass_shade = material("mat_glass_clear_structural", (.34, .52, .61), roughness=.37, metallic=.19, emissive=(.10,.09,.08))
        self.white = material("mat_metal_anodized_silver", (.96, .96, .91), roughness=.66, metallic=.28)
        self.lights = material("mat_led_accent_primary", (.99, .95, .82), metallic=.1,
                               emissive=(.87, .72, .44), roughness=.65)
        self.red = material("mat_led_accent_secondary", (.65, .055, .028), metallic=.1,
                            emissive=(.88, .06, .02), roughness=.55)
        self.meshes = [self.conc, self.silver, self.roof, self.dark,
                       self.glass, self.glass_shade, self.white, self.lights, self.red]
        self.zones = []
        self.gates = []
        self.canopy_spans = []

    @staticmethod
    def cap(mat, polygon, height):
        for q in polygons(polygon):
            for tri in sh.get_parts(sh.constrained_delaunay_triangles(q)):
                pts = list(tri.exterior.coords)[:3]
                # Clockwise in the XZ plane yields upwards Y.
                cross = sum(pts[i][0] * pts[(i + 1) % 3][1] - pts[(i + 1) % 3][0] * pts[i][1]
                            for i in range(3))
                if cross > 0:
                    pts.reverse()
                pos = np.array([xyz(p, height(p) if callable(height) else height) for p in pts])
                mat.add_mesh(pos, np.array([0, 1, 2]), uv=pos[:, [0, 2]] / 4)

    @staticmethod
    def wall(mat, poly, low, high):
        for q in polygons(sh.orient_polygons(poly, exterior_cw=True)):
            for ring in (q.exterior, *q.interiors):
                for a, b in zip(ring.coords, list(ring.coords)[1:]):
                    mat.add_quad(xyz(a, low), xyz(b, low), xyz(b, high), xyz(a, high),
                                 (0, low / 4), (math.dist(a, b) / 4, low / 4),
                                 (math.dist(a, b) / 4, high / 4), (0, high / 4))

    @staticmethod
    def beam(mat, a, b, width, depth):
        """Box-section beam between arbitrary points, with true flat faces."""
        a, b = np.asarray(a), np.asarray(b)
        direction = unit(b - a)
        trial = np.array([0.0, 1.0, 0.0])
        if abs(np.dot(trial, direction)) > .95:
            trial = np.array([1.0, 0.0, 0.0])
        u = unit(np.cross(direction, trial)) * width / 2
        v = unit(np.cross(direction, u)) * depth / 2
        offsets = [u + v, -u + v, -u - v, u - v]
        aa = [a + o for o in offsets]
        bb = [b + o for o in offsets]
        for i in range(4):
            j = (i + 1) % 4
            mat.add_quad(aa[i], aa[j], bb[j], bb[i])
        mat.add_quad(*reversed(aa))
        mat.add_quad(*bb)

    def zone(self, name, boundary, axis, knots, style, seam=4.4):
        # Clip sequentially against the real source area. No apron infill.
        footprint = self.plan.fp.intersection(box(*boundary))
        for z in self.zones:
            footprint = footprint.difference(z.footprint)
        if footprint.area > .1:
            self.zones.append(RoofZone(name, footprint, axis, knots, style, seam))

    def define_t1(self):
        self.zone("North hall sloping roof", (-140, -150, 82, -8), 1,
                  [(-130, 11.7), (-98, 15.6), (-53, 14.2), (-8, 11.0)], "hall")
        self.zone("North landside hall", (82, -90, 162, -7), 0,
                  [(82, 12.4), (122, 13.1), (162, 12.4)], "hall")
        self.zone("South terminal hall", (-140, -8, 0, 157), 0,
                  [(-113, 10.5), (-78, 15.0), (-45, 14.4), (-14, 11.7)], "hall")
        self.zone("Secondary south pier", (-140, 157, 0, 237), 1,
                  [(157, 10.0), (200, 9.6), (240, 8.7)], "pier")
        self.zone("Narrow southern pier tip", (-140, 237, 0, 290), 1,
                  [(237, 7.2), (290, 6.9)], "pier")
        self.zone("Northern covered connection", (82, -150, 240, -90), 1,
                  [(-150, 8.1), (-90, 8.3)], "link")
        self.zone("Eastern diagonal connection", (-140, -150, 250, 290), 0,
                  [(-140, 7.3), (250, 7.3)], "link")

    def define_t2(self):
        # The two high roof bands and low outer piers correspond to the
        # surveyed terminal plan and the strong DSM main-hall/concourses contrast.
        self.zone("Rail-side approach hall", (-310, -160, -102, 145), 1,
                  [(-100, 19.0), (-76, 20.7), (-10, 23.3), (56, 20.7), (75, 19.0)], "hall", 5.5)
        self.zone("Terminal central hall", (-102, -153, 74, 128), 0,
                  [(-102, 19.8), (-78, 22.1), (-25, 24.5), (26, 25.4), (74, 22.0)], "hall", 5.5)
        # Both mapped parts are internal to this one terminal building.
        for osm_id, part in self.plan.parts.items():
            height = 14.4 if osm_id == "1576050058" else 15.8
            self.zones.append(RoofZone(f"South auxiliary source part {osm_id}",
                                       part.intersection(self.plan.fp), 0,
                                       [(-80, height), (20, height)], "service", 4.4))
        self.zone("South auxiliary connection", (-80, 128, 20, 292), 0,
                  [(-80, 14.6), (-6, 15.8), (20, 15.0)], "service")
        self.zone("Northern isolated concourse", (-73, -600, 408, -150), 0,
                  [(-73, 10.2), (64, 12.9), (140, 12.0), (390, 10.9)], "pier", 4.7)
        self.zone("Southern isolated concourse", (-73, 126, 408, 570), 0,
                  [(-73, 10.2), (64, 12.9), (140, 12.0), (390, 10.9)], "pier", 4.7)
        self.zone("Airside terminal connector", (-315, -610, 420, 580), 0,
                  [(-315, 11.0), (420, 11.0)], "pier")

    def roof_zone(self, zone):
        x0, z0, x1, z1 = zone.footprint.bounds
        # Section cuts at each slope break and rib coordinate, making actual
        # metal deck profile without a fictitious texture-based lattice.
        low = (z0, x0)[zone.axis == 0]
        high = (z1, x1)[zone.axis == 0]
        splits = sorted(set([low, high] + [float(v) for v in zone.knots[:, 0] if low < v < high]))
        coord = np.arange(math.ceil(low / zone.seam) * zone.seam, high, zone.seam)
        splits = sorted(set(splits + coord.tolist()))
        for a, b in zip(splits, splits[1:]):
            cell = box(a, z0 - 1, b, z1 + 1) if zone.axis == 0 else box(x0 - 1, a, x1 + 1, b)
            poly = zone.footprint.intersection(cell)
            self.cap(self.roof, poly, zone.height)
        # Low standing seam/rib geometry along the continuous roof panels.
        for v in coord:
            probe = LineString([(v, z0 - 1), (v, z1 + 1)] if zone.axis == 0 else [(x0 - 1, v), (x1 + 1, v)])
            for line in lines(zone.footprint.intersection(probe)):
                a, b = np.array(line.coords[0]), np.array(line.coords[-1])
                if np.linalg.norm(b - a) < 1.5:
                    continue
                self.beam(self.silver, xyz(a, zone.height(a) + .06), xyz(b, zone.height(b) + .06), .085, .12)
        # Raised fascia and actual clipped outer boundary; separate skins meet
        # at stepped roof sections without emitting duplicate internal walls.
        for q in polygons(sh.orient_polygons(zone.footprint, exterior_cw=True)):
            for ring in (q.exterior, *q.interiors):
                for a, b in zip(ring.coords, list(ring.coords)[1:]):
                    a, b = np.array(a), np.array(b)
                    length = np.linalg.norm(b - a)
                    if length < .08:
                        continue
                    mid = (a + b) / 2
                    if self.plan.fp.boundary.distance(Point(mid)) < .08:
                        # Exterior glazing follows each real roof pitch break.
                        axis = zone.axis
                        positions = [0.0, 1.0]
                        if abs(b[axis] - a[axis]) > .001:
                            positions.extend((k - a[axis]) / (b[axis] - a[axis])
                                             for k in zone.knots[:, 0]
                                             if min(a[axis], b[axis]) < k < max(a[axis], b[axis]))
                        positions.sort()
                        for start, stop in zip(positions, positions[1:]):
                            self.facade(zone, a + (b - a) * start, a + (b - a) * stop)
                    else:
                        for other in self.zones:
                            if other is zone or other.footprint.boundary.distance(Point(mid)) > .08:
                                continue
                            y0 = other.height(a)
                            y1 = other.height(b)
                            h0, h1 = zone.height(a), zone.height(b)
                            if zone.height(mid) > other.height(mid) + .08:
                                self.silver.add_quad(xyz(a, y0), xyz(b, y1), xyz(b, h1), xyz(a, h0))
                            break

    def facade(self, zone, a, b):
        length = np.linalg.norm(b - a)
        u = unit(b - a)
        n = np.array([-u[1], u[0]])
        h0, h1 = zone.height(a), zone.height(b)
        def h(t):
            return zone.height(a + u * t)
        def pos(t, y, outward=0):
            return line_point(a, u, t, n, outward, y)
        def quad(mat, t0, t1, y0, y1, y2, y3, d=0):
            mat.add_quad(pos(t0, y0, d), pos(t1, y1, d), pos(t1, y2, d), pos(t0, y3, d),
                         (t0 / 4, y0 / 4), (t1 / 4, y1 / 4), (t1 / 4, y2 / 4), (t0 / 4, y3 / 4))

        # At the narrow links (above roadway), independent glazed floors and
        # columns leave the roadway beneath open rather than a solid wall.
        link = zone.style == "link"
        base = 3.5 if link else 1.0
        fascia = 1.10 if zone.style == "hall" else .80
        quad(self.silver if zone.style in ("pier", "link") else self.dark,
             0, length, h0 - fascia, h1 - fascia, h1, h0)
        self.beam(self.silver, pos(0, h0), pos(length, h1), .24, .29)
        self.beam(self.silver, pos(0, h0 - fascia), pos(length, h1 - fascia), .16, .16)
        count = max(1, round(length / (2.8 if self.is_t1 else 3.1)))
        step = length / count
        rows = 5 if zone.style == "hall" and not self.is_t1 else (4 if zone.style == "hall" else 3)
        if link:
            rows = 1
        land_side = self.is_t1 and zone.style == "hall" and (n[0] > .72 or n[1] > .72)
        if land_side and length > 13 and h0 > 10 and h1 > 10:
            self.canopy_spans.append((a, b, n))
        def level(t, row):
            return base + (h(t) - fascia - base) * row / rows
        # Continuous real horizontal cover caps run across the elevation.
        # Keeping each transom as a single beam avoids unnecessary internal
        # faces at every glass-panel joint.
        for row in range(rows):
            self.beam(self.dark, pos(0, level(0, row)), pos(length, level(length, row)), .16, .19)
        for j in range(count):
            t0, t1 = j * step, (j + 1) * step
            # Vertically recessed panes, distinct cover caps and deep mullions.
            for row in range(rows):
                low0, low1 = level(t0, row), level(t1, row)
                high0, high1 = level(t0, row + 1), level(t1, row + 1)
                band = min(.3, (high0 - low0) * .18)
                if not (link and row == 0):
                    quad(self.silver if row in (0, rows - 1) else self.dark,
                         t0, t1, low0, low1, low1 + band, low0 + band, -.09)
                if t1 - t0 < .24 or high0 - low0 < .3:
                    continue
                glaze = self.glass if (j + row * 3) % 9 else self.glass_shade
                quad(glaze, t0 + .07, t1 - .07, low0 + band, low1 + band,
                     high1 - .06, high0 - .06, -.28)
            self.beam(self.dark, pos(t0, base), pos(t0, h(t0) - fascia), .17, .44)
            if j % 3 == 0 and length > 12:
                # Under-eave operational white downlight; no arbitrary color banding.
                self.beam(self.lights, pos(t0, h(t0) - fascia - .17, -.025),
                          pos(min(t0 + 1.0, t1), h(min(t0 + 1, t1)) - fascia - .17, -.025), .08, .08)
        self.beam(self.dark, pos(length, base), pos(length, h1 - fascia), .16, .44)
        if not link:
            quad(self.conc, 0, length, 0, 0, base, base)
        else:
            quad(self.silver, 0, length, base - .5, base - .5, base, base)
            for t in np.arange(7, length - 2, 13):
                self.beam(self.conc, pos(t, -.25, -.9), pos(t, base - .5, -.9), 1.1, 1.1)
        if land_side:
            # T1 has distinctive six-to-seven horizontal sun-shading fins.
            for y in np.arange(5.25, min(h0, h1) - 1.2, 1.05):
                self.beam(self.silver, pos(0, y, .56), pos(length, y, .56), 1.10, .16)
                for t in np.arange(1.5, length, 6):
                    self.beam(self.dark, pos(t, y, -.01), pos(t, y, .60), .08, .08)
        elif not self.is_t1 and zone.style == "hall":
            # Light-colored horizontal belt separates T2's hall glass tiers.
            y = max(5.5, min(h0, h1) * .57)
            self.beam(self.white, pos(0, y), pos(length, y), .68, .58)

    def canopy(self, a, b, n):
        length = np.linalg.norm(b - a)
        u = unit(b - a)
        y = 4.8
        depth = 5.2
        def pos(t, h, out=0):
            return line_point(a, u, t, n, out, h)
        # T1 road-facing cantilever is connected to the structure; open
        # below, with visibly diagonal white support branches.
        self.silver.add_quad(pos(0, y, 0), pos(0, y + .16, depth),
                             pos(length, y + .16, depth), pos(length, y, 0))
        self.beam(self.silver, pos(0, y, depth), pos(length, y, depth), .40, .46)
        for t in np.arange(4, length - 1.5, 9.2):
            self.beam(self.conc, pos(t, -.3, 1.1), pos(t, 3.6, 1.1), .42, .48)
            self.beam(self.silver, pos(t, 3.3, 1.1), pos(t - 2.6, y, depth), .20, .25)
            self.beam(self.silver, pos(t, 3.3, 1.1), pos(t + 2.6, y, depth), .20, .25)
            self.beam(self.lights, pos(t - 1.0, y - .15, depth - .60),
                      pos(t + 1.0, y - .15, depth - .60), .12, .09)

    def roof_treatment(self):
        # Raised ventilation/clerestory boxes: T1 operator's renovated
        # rooflights/ventilation towers and T2 camera-visible air-side vents.
        props = [
            (-66, -96, 12, 5, 1.1), (-7, -96, 12, 5, 1.1),
            (-68, 27, 6, 15, 1.2), (-68, 76, 6, 15, 1.2),
            (-68, 120, 6, 13, 1.2), (118, -47, 8, 4, .70)
        ] if self.is_t1 else [
            (-238, -11, 56, 5, 1.05), (-165, -11, 46, 5, 1.05),
            (-74, -65, 36, 5, 1.15), (-74, 43, 36, 5, 1.15),
            (23, -82, 5, 25, .85), (23, 55, 5, 25, .85),
            (176, -277, 13, 4.0, .65), (241, -277, 13, 4, .65), (310, -277, 13, 4, .65),
            (176, 257, 13, 4, .65), (241, 257, 13, 4, .65), (310, 257, 13, 4, .65)
        ]
        for x, z, dx, dz, height in props:
            fp = box(x - dx / 2, z - dz / 2, x + dx / 2, z + dz / 2)
            zone = next((p for p in self.zones if p.footprint.buffer(-.5).covers(fp)), None)
            if zone is None:
                continue
            y = zone.height((x, z))
            self.wall(self.glass_shade if self.is_t1 else self.dark, fp, y - .25, y + height)
            self.cap(self.silver, fp.buffer(.18), y + height)
            for q in polygons(fp):
                for a, b in zip(q.exterior.coords, list(q.exterior.coords)[1:]):
                    d = np.array(b) - np.array(a)
                    u = unit(d)
                    for t in np.arange(1.2, np.linalg.norm(d), 1.5):
                        p = np.array(a) + t * u
                        self.beam(self.silver, xyz(p, y - .15), xyz(p, y + height), .11, .12)

    def bridge_segment(self, a, b, y0, y1, width=3.2):
        # Glazed passenger boarding bridge with separate floor/roof/fascia,
        # operational vertical glazing mullions and belly structure.
        delta = b - a
        length = np.linalg.norm(delta)
        u = unit(delta)
        v = np.array([-u[1], u[0]])
        def p(t, lateral, offset):
            return xyz(a + u * t + v * lateral, y0 + (y1 - y0) * t / length + offset)
        for side in [-1, 1]:
            left = side * width / 2
            def panel(mat, t0, t1, y0, y1):
                pts = [p(t0, left, y0), p(t1, left, y0), p(t1, left, y1), p(t0, left, y1)]
                mat.add_quad(*(pts if side > 0 else pts[::-1]))
            panel(self.silver, 0, length, 0, .48)
            panel(self.silver, 0, length, 2.64, 3.10)
            count = max(1, round(length / 2.8))
            for j in range(count):
                t0, t1 = j * length / count, (j + 1) * length / count
                panel(self.glass, t0 + .07, t1 - .07, .49, 2.64)
                self.beam(self.dark, p(t0, left, .44), p(t0, left, 2.67), .12, .12)
        self.silver.add_quad(p(0, -width / 2, 3.10), p(0, width / 2, 3.10),
                             p(length, width / 2, 3.10), p(length, -width / 2, 3.10))
        self.beam(self.dark, p(0, 0, -.30), p(length, 0, -.30), .62, .45)

    def jetways(self):
        # Source stand guide lines are not bridge survey lines. Use actual
        # closest stand approaches to align bridges; approximate rotunda and
        # fixed/rotating articulation offsets from current airside photographs.
        accepted = []
        for osm_id, root, nose, distance in self.plan.stands:
            if any(np.linalg.norm(nose - other[2]) < 13 for other in accepted):
                continue
            if distance > 55 and any(np.linalg.norm(root - other[1]) < 15 for other in accepted):
                continue
            accepted.append((osm_id, root, nose, distance))
        for i, (osm_id, root, nose, distance) in enumerate(accepted):
            toward = unit(nose - root)
            side = np.array([-toward[1], toward[0]])
            start = root - toward * .7
            rotor = root + toward * min(7.3, distance * .35)
            end = root + toward * min(distance * .76, 31.0) + side * min(5.0, distance * .16) * (-1 if i % 2 else 1)
            deck = 3.55 if self.is_t1 else 4.5
            self.bridge_segment(start, rotor, deck, deck, 3.9)
            self.conc.add_cylinder(rotor[0], -.8, rotor[1], .52, .52, deck + .8, segments=10)
            self.silver.add_cylinder(rotor[0], deck, rotor[1], 2.25, 2.25, 3.0, segments=12)
            self.bridge_segment(rotor, end, deck, deck - .15, 3.35)
            y = deck - .15
            self.silver.add_box(end[0], y + 1.4, end[1], 3.5, 2.9, 3.5)
            midpoint = rotor * .3 + end * .7
            self.beam(self.dark, xyz(midpoint, -.30), xyz(midpoint, y), .55, .55)
            self.dark.add_box(midpoint[0], .49, midpoint[1], 2.25, .80, 1.55)
            for sign in (-1, 1):
                p = midpoint + side * sign * .78
                self.dark.add_cylinder(p[0], .05, p[1], .38, .38, .75, segments=10)
            # Ground-level service-access stairs are attached to the bridge.
            stair = end + side * 2.7
            for j in range(9):
                p = stair + toward * (j - 4) * .31
                self.silver.add_box(p[0], .25 + j * (y - .43) / 9, p[1], .40, .15, .95)
            self.gates.append(osm_id)

    def signage(self):
        # Original simple raised block lettering approximates the actual
        # airport text, using editable 3-D strokes and no imported logo art.
        glyphs = {
            "A": [(0,0,.5,1),(.5,1,1,0),(.23,.45,.77,.45)],
            "E": [(0,0,0,1),(0,1,1,1),(0,.5,.8,.5),(0,0,1,0)],
            "G": [(1,.86,.78,1),(.78,1,.20,1),(.20,1,0,.8),(0,.8,0,.2),(0,.2,.2,0),(.2,0,.82,0),(.82,0,1,.20),(1,.20,1,.47),(1,.47,.50,.47)],
            "H": [(0,0,0,1),(1,0,1,1),(0,.5,1,.5)],
            "I": [(.5,0,.5,1)],
            "L": [(0,1,0,0),(0,0,1,0)],
            "N": [(0,0,0,1),(0,1,1,0),(1,0,1,1)],
            "O": [(0,.2,0,.8),(0,.8,.2,1),(.2,1,.8,1),(.8,1,1,.8),(1,.8,1,.2),(1,.2,.8,0),(.8,0,.2,0),(.2,0,0,.2)],
            "P": [(0,0,0,1),(0,1,.75,1),(.75,1,1,.78),(1,.78,1,.62),(1,.62,.75,.47),(.75,.47,0,.47)],
            "Q": [(0,.2,0,.8),(0,.8,.2,1),(.2,1,.8,1),(.8,1,1,.8),(1,.8,1,.2),(1,.2,.8,0),(.8,0,.2,0),(.2,0,0,.2),(.64,.25,1.12,-.06)],
            "R": [(0,0,0,1),(0,1,.75,1),(.75,1,1,.78),(1,.78,1,.62),(1,.62,.75,.47),(.75,.47,0,.47),(.50,.47,1,0)],
            "S": [(1,.9,.77,1),(.77,1,.2,1),(.2,1,0,.75),(0,.75,.2,.5),(.2,.5,.8,.5),(.8,.5,1,.25),(1,.25,.8,0),(.8,0,.2,0),(.2,0,0,.13)],
            "T": [(0,1,1,1),(.5,1,.5,0)],
        }
        if self.is_t1:
            words, start, u, y, size, color = "HONGQIAO INTERNATIONAL AIRPORT", np.array([-14.5, 125.0]), np.array([0., -1.]), 9.2, 1.62, self.lights
        else:
            words, start, u, y, size, color = "SHANGHAI", np.array([72.5, 22.0]), np.array([0., -1.]), 22.1, 2.15, self.red
        for i, ch in enumerate(words):
            if ch == " ":
                continue
            for x0, h0, x1, h1 in glyphs.get(ch, []):
                a = start + u * (i * .91 + x0 * .72) * size
                b = start + u * (i * .91 + x1 * .72) * size
                self.beam(color, xyz(a, y + h0 * size), xyz(b, y + h1 * size), size * .125, .17)

    def build(self):
        self.define_t1() if self.is_t1 else self.define_t2()
        total = sh.union_all([z.footprint for z in self.zones])
        assert total.symmetric_difference(self.plan.fp).area < .2
        # Shared below-ground skirt follows the exact building shape; the
        # narrow elevated links remain open at the vehicle level.
        foundation = sh.union_all([z.footprint for z in self.zones if z.style != "link"])
        self.wall(self.conc, foundation, -2.7, 1.0)
        self.cap(self.conc, foundation, 1.0)
        for zone in self.zones:
            self.roof_zone(zone)
        for a, b, n in self.canopy_spans:
            self.canopy(a, b, n)
        self.roof_treatment()
        self.jetways()
        self.signage()
        return self.plan.output([m for m in self.meshes if m.vertex_count])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan", type=Path, default=RAW / "scan.geojson")
    parser.add_argument("--terminal", choices=["t1", "t2", "both"], default="both")
    args = parser.parse_args()
    features = load(args.scan)["features"]
    entries = []
    for osm_id, slug in TERMINALS.items():
        if args.terminal != "both" and args.terminal not in slug:
            continue
        plan = Plan(osm_id, features)
        model = Terminal(plan)
        stats, extent, height = model.build()
        t1 = model.is_t1
        entry = {
            "id": slug,
            "name": "上海虹桥国际机场1号航站楼" if t1 else "上海虹桥国际机场2号航站楼",
            "nameEn": "Shanghai Hongqiao International Airport Terminal 1" if t1 else "Shanghai Hongqiao International Airport Terminal 2",
            "category": "airport-terminal",
            "file": f"landmarks/{slug}.glb",
            "lon": round(plan.lon, 9), "lat": round(plan.lat, 9), "baseAltM": plan.base,
            "yawDeg": 0, "scale": 1, "cutoutRadiusM": 0,
            "replacesOsmIds": [str(osm_id)], "extentRadiusM": extent,
            "heightM": height, "qualityTier": "photo-reviewed",
            "focusYawDeg": -110 if t1 else 120, "focusDistanceM": 620 if t1 else 1300,
            "focusPitchDeg": 36 if t1 else 43, "focusAltM": 9 if t1 else 14,
            "description": "真实平面、不同标高机坪指廊与城市侧玻璃幕墙；立体登机桥、银色屋面与运营白色灯光。",
            "author": "TheWorld Contributors", "generator": "pipeline/build_hongqiao_terminals.py",
            "license": "TheWorld-Reciprocal-1.0 (CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant · Attribution Required)",
            "stats": stats,
        }
        work = {"entry": entry, "footprintAreaM2": round(plan.fp.area, 2),
                "dsmRelativeHeightSampleM": plan.dsm_summary,
                "inferredJetwayParkingPositionIds": model.gates,
                "scanSha256": hashlib.sha256(args.scan.read_bytes()).hexdigest(),
                "groundSha256": hashlib.sha256((RAW / "raster/ground.json").read_bytes()).hexdigest(),
                "dsmSha256": hashlib.sha256((RAW / "raster/dem.json").read_bytes()).hexdigest(),
                "roofZoneAreasM2": {p.name: round(p.footprint.area, 2) for p in model.zones}}
        save(AUDIT / (slug + "-build.json"), work)
        entries.append(entry)
        print(slug, "bridges", len(model.gates), "stats", stats)
    if args.terminal == "both":
        save(AUDIT / "terminal-entries.json", entries)


if __name__ == "__main__":
    main()
