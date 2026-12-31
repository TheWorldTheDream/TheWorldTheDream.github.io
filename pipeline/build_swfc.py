#!/usr/bin/env python3
"""Shanghai World Financial Center, Pudong. Run with python3 pipeline/build_swfc.py.

The tower starts in the frame of the Sky Walk. The podium follows the sides
of the square office plan. Bake both bearings into ENU so yawDeg stays zero.
See building/shanghai-world-financial-center.json for references and estimates.
"""

import math
from pathlib import Path

import numpy as np

from gltf_util import MeshBuilder, write_glb

OUTPUT = (Path(__file__).resolve().parents[1] / "asia/china/shanghai/shanghai/pudong"
          / "landmarks/shanghai-world-financial-center.glb")
UP = np.array([0., 1., 0.])
R = 58 / math.sqrt(2)  # corner radius of the square, measured along the Sky Walk
ROOF, CROWN = 487., 492.
SILL, SOFFIT = 436., 470.
# Circular cut tangent to vertical at grade. Leave space for a maintenance
# slot between the two faces of the crest, as seen from Shanghai Tower.
BASE_DEPTH = R - 1.
SAG = BASE_DEPTH - 1.65
RADIUS = (CROWN ** 2 + SAG ** 2) / (2 * SAG)


def depth(y):
    return BASE_DEPTH - RADIUS + math.sqrt(RADIUS ** 2 - y ** 2)


def half_opening(y):
    return 22.5 + 5 * (y - SILL) / (SOFFIT - SILL)


def section(y, split=False):
    """CCW seen from above. Between sill and soffit there are two piers."""
    z = depth(y)
    x = R - z
    if split:
        a = half_opening(y)
        return [[(-R, y, 0), (-x, y, z), (-a, y, z), (-a, y, -z), (-x, y, -z)],
                [(a, y, z), (x, y, z), (R, y, 0), (x, y, -z), (a, y, -z)]]
    return [[(-R, y, 0), (-x, y, z), (x, y, z), (R, y, 0), (x, y, -z), (-x, y, -z)]]


def unit(v):
    return v / np.linalg.norm(v)


def quad(mat, p, q, r, s, tile=4.):
    u, v = math.dist(p, q) / tile, math.dist(p, s) / tile
    mat.add_quad(p, q, r, s, (0., v), (u, v), (u, 0.), (0., 0.))


def fin(mat, p, q, outward, width, relief, lamp=None, light_width=.12):
    """Three faces of a folded extrusion. The fourth sits against the glass."""
    p, q, out = np.array(p), np.array(q), np.array(outward)
    lateral = unit(np.cross(out, q - p))
    w = lateral * width / 2
    d = out * relief
    quad(mat, p - w, q - w, q - w + d, p - w + d)
    quad(mat, p - w + d, q - w + d, q + w + d, p + w + d)
    quad(mat, p + w + d, q + w + d, q + w, p + w)
    if lamp is not None:
        w = lateral * light_width / 2
        d += out * .025
        quad(lamp, p - w + d, q - w + d, q + w + d, p + w + d)


def cap(mat, footprint, height, down=False):
    # Convex polygons in the XZ plane, with optional downward winding.
    pts = [(x, height, z) for x, z in footprint]
    if down:
        pts.reverse()
    idx = [(0, i, i + 1) for i in range(1, len(pts) - 1)]
    mat.add_mesh(pts, idx, uv=np.array(pts)[:, (0, 2)] / 4)


def yaw(builders, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    matrix = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32)
    for mat in builders:
        for buf in (mat.positions, mat.normals):
            for arr in buf:
                arr[:] = arr @ matrix.T


def build_tower(glass, metal, frame, blue, white, light, concrete):
    # Interpolate non-public floor elevations between the identified decks.
    # Short bands above 97F are facade modules, not extra floors in the opening.
    heights = np.interp(np.arange(1, 97), [1, 4, 7, 78, 94, 96],
                        [.2, 15.8, 30., 345., 423., SILL])
    heights = [*heights, *np.linspace(SILL, SOFFIT, 9)[1:], 474., 478., 482.5, ROOF, CROWN]
    for floor, (lo, hi) in enumerate(zip(heights, heights[1:]), 1):
        split = SILL <= lo < SOFFIT
        for bottom, top in zip(section(lo, split), section(hi, split)):
            for i in range(len(bottom)):
                j = (i + 1) % len(bottom)
                a, b, c, d = map(np.array, (bottom[i], bottom[j], top[j], top[i]))
                n = unit(np.cross(b - a, d - a))
                curve = abs(n[2]) > .9
                jamb = abs(n[0]) > .9
                quad(glass, a, b, c, d)
                lamp = blue if curve else white
                # Horizontal light lines change colour at the curved facet.
                if floor > 3 or jamb:
                    fin(frame, a, b, n, .34, .45, None if jamb else lamp, .23 if curve else .14)
                    if not jamb and lo < SILL:
                        # Narrow lower drip rail and its shadow joint.
                        t = .39 / (hi - lo)
                        fin(frame, a + (d-a)*t, b + (c-b)*t, n, .13, .26)
                if floor in (18, 30, 42, 54, 66, 78, 90) and not curve:
                    for dy in (1.0, 1.34, 1.68, 2.02):
                        p, q = a + (d - a) * dy / (hi - lo), b + (c - b) * dy / (hi - lo)
                        v = .5 * (q - p)
                        fin(frame, p + .5*v, q - .5*v, n, .25, .55)
                if jamb:
                    for t in (.05, .25, .5, .75, .95):
                        fin(metal, a + t*(b-a), d + t*(c-d), n, .16, .4)

    # Non-tapering square sides have fixed, straight mullions. Stop each
    # one at the circle intersection so no trim floats across the void.
    for sx in (-1, 1):
        for sz in (-1, 1):
            normal = unit(np.array([sx, 0., sz]))
            for j in range(1, 32):
                offset = R * j / 32
                if offset >= BASE_DEPTH:
                    continue
                cut = BASE_DEPTH - offset
                y = min(491.8, math.sqrt(cut * (2 * RADIUS - cut)))
                x, z = sx * (R - offset), sz * offset
                fin(frame, (x, .22, z), (x, y, z), normal, .082, .39)
            # Narrow silver seam where the arc meets each flat facade.
            ys = np.linspace(.2, 491.8, 29)
            pts = [(sx * (R - depth(y)), y, sz * depth(y)) for y in ys]
            metal.add_polyline_tube(pts, .27, segments=5)
        # At both tips, a continuous vertical LED in a slender corner cover.
        metal.add_cylinder(sx*R, .2, 0, .32, .32, 491.8, segments=8)
        blue.add_cylinder(sx*(R+.26), .22, 0, .235, .235, 491.76, segments=8)

    # On each curved face use continuous vertical lines at fixed X. Bound
    # each line by the intersection with the moving corner and the opening.
    for sz in (-1, 1):
        for k in range(-19, 20):
            x = k * 1.95
            sag = max(0., abs(x) - (R - BASE_DEPTH))
            start = max(.22, math.sqrt(sag * (2 * RADIUS - sag)))
            end = min(SOFFIT, max(SILL, SILL + (abs(x) - 22.5) * (SOFFIT - SILL) / 5))
            runs = [(start, 491.8)] if end >= SOFFIT else [(start, end), (SOFFIT, 491.8)]
            for a, b in runs:
                ys = np.linspace(a, b, 1 + math.ceil((b-a)/22))
                for y, yy in zip(ys, ys[1:]):
                    fin(frame, (x, y, sz*depth(y)), (x, yy, sz*depth(yy)),
                        (0, 0, sz), .083, .39)

    # A real through-hole. Close only its soffit and sill. The 97F
    # glazed gallery occupies the centreline of the sill at 439 m.
    for y, down in ((SILL, False), (SOFFIT, True)):
        x, z = half_opening(y), depth(y)
        cap(metal, [(-x, z), (x, z), (x, -z), (-x, -z)], y, down)
    glass.add_box(0, 439.1, 0, 45.45, 6.2, 5.7, uv_meter_tile=4)
    for side in (-1, 1):
        # Narrow access catwalks down the two long sides of the glazed roof.
        for z in (4., 7.4):
            metal.add_tube((-22.4, 437.18, side*z), (22.4, 437.18, side*z), .06, segments=6)
            for x in range(-22, 23, 2):
                metal.add_tube((x, 436., side*z), (x, 437.18, side*z), .045, segments=5)
        for x in (-22.65, 22.65):
            metal.add_box(x, 442.35, side*1.5, 1.52, .24, 3.12)
    for x in np.linspace(-22., 22., 23):
        metal.add_box(x, 442.26, 0, .13, .2, 6.12)
        for sign in (-1, 1):
            metal.add_box(x, 439.18, sign*2.95, .13, 6.36, .24)
    for sign in (-1, 1):
        metal.add_box(0, 439., sign*2.98, 45.7, .2, .28)
        # Glass strips beneath the observation bridge and floor rails.
        glass.add_box(0, 469.96, sign*2.6, 54.9, .14, 1.2, cap_bottom=True)
        metal.add_box(0, 469.88, sign*3.24, 54.9, .22, .13, cap_bottom=True)
        light.add_box(0, 469.76, sign*3.24, 54.8, .055, .11, cap_bottom=True)
        # Cant the inner glazing outwards above eye level.
        base, head = depth(SOFFIT) + .15, 5.95

        def point(x, h, z):
            return (sign*x, h, sign*z)

        quad(glass, point(-27.5, 470, base), point(27.5, 470, base),
             point(27.5, 477.7, head), point(-27.5, 477.7, head))
        for x in np.linspace(-27.5, 27.5, 29):
            fin(metal, point(x, 470, base), point(x, 477.7, head), (0, 0, sign), .13, .36)
        quad(metal, point(-27.5, 477.7, head), point(27.5, 477.7, head),
             point(27.5, 477.7, 3.6), point(-27.5, 477.7, 3.6))
        for h, z in ((470., base), (474., base + (head-base)*4/7.7), (477.7, head)):
            fin(metal, point(-27.5, h, z), point(27.5, h, z), (0, 0, sign), .25, .44, blue)
    glass.add_box(0, 469.96, 0, 54.9, .14, 1.2, cap_bottom=True)
    for x in np.linspace(-27., 27., 19):
        metal.add_box(x, 469.78, 0, .12, .2, 9.35, cap_bottom=True)

    # Recessed rooftop track between two screen walls. A shallow service
    # lane and housings below the crest retain the blade-thin silhouette.
    cap(concrete, [(x, z) for x, _, z in section(ROOF)[0]], ROOF)
    for side in (-1, 1):
        for z in (.88, 1.52):
            metal.add_box(0, 487.15, side*z, 74, .3, .19)
        for x in range(-36, 37, 6):
            metal.add_box(x, 489.4, side*1.44, .23, 4.8, .24)
        metal.add_box(0, 491.85, side*1.65, 78.6, .30, .74)
        for x in (-36., 36.):
            metal.add_box(x, 489.42, side*.66, .36, 4.26, 1.32)
        for x in range(-36, 36, 6):
            metal.add_tube((x, 487.35, side*1.4), (x+6, 491.65, side*1.4), .065, segments=6)
    for x in range(-32, 33, 8):
        frame.add_box(x, 488.1, 0, 4.5, 2.2, 1.35)
        for j in (-1, 0, 1):
            metal.add_cylinder(x + 1.4*j, 489.2, 0, .5, .48, .35, segments=10)


def build_podium(glass, metal, frame, stone, plaza, concrete, leaves, light):
    # North entrance on Century Avenue and the two wings east and south.
    # Points run CCW as seen from above. Use separate convex caps for the
    # L-shaped forum roof and keep the tower opening clear.
    n = [(-16, -28.9), (71, -28.9), (74, -40), (-2, -74), (-16, -43)]
    e = [(28.9, -28.9), (28.9, 28.9), (69, 28.9), (71, -28.9)]
    s = [(-18, 28.9), (-18, 106), (55, 102), (67, 82), (69, 28.9)]
    for wing in (n, e, s):
        cap(concrete, wing, 15.8)
        cap(concrete, wing, -2.65, down=True)
    # Ground-level plinth, including the foot of the high-rise.
    plaza.add_box(0, -1.25, 0, 58., 2.90, 58., cap_bottom=True, uv_meter_tile=4.)
    perimeter = [*s, *n[1:], n[0]]
    for (x, z), (xx, zz) in zip(perimeter, perimeter[1:]):
        a, b = np.array([x, 0., z]), np.array([xx, 0., zz])
        tangent = unit(b - a)
        outward = np.cross(tangent, UP)
        length = math.dist(a, b)
        quad(stone, a - 2.65*UP, b - 2.65*UP, b + .65*UP, a + .65*UP, 6.)
        quad(glass, a + .65*UP, b + .65*UP, b + 15.8*UP, a + 15.8*UP)
        if (x, z) != n[2]:  # 15 m clear lobby on Century Avenue
            for h in (4.8, 8.8, 12.4):
                fin(stone, a + h*UP, b + h*UP, outward, 1.22, .6)
        for h in (.68, 15.69):
            fin(metal, a + h*UP, b + h*UP, outward, .40, .72)
        for t in np.linspace(0., 1., math.ceil(length/2.9) + 1):
            p = a + t*(b-a)
            fin(metal, p + .26*UP, p + 15.6*UP, outward, .15, .45)
        # A small parapet with granite coping.
        metal.add_box((x+xx)/2, 16.04, (z+zz)/2, length, .50, .35,
                      yaw=math.atan2(zz-z, xx-x))

    # Skylights and longitudinal maintenance walkways, parallel to the podium.
    for x, z, span in [(38, 25, 91), (48, 25, 91), (58, 25, 91), (9, 61, 53), (19, 61, 53)]:
        concrete.add_box(x, 16.1, z, 4.4, .6, span)
        glass.add_box(x, 16.6, z, 4., .4, span - .4)
        for t in np.arange(2, span, 3):
            metal.add_box(x, 16.84, z - span/2 + t, 4.35, .13, .15)
    for x in (-8, 1, 10, 19, 28, 37, 46):
        for z in (92, 97):
            frame.add_box(x, 16.75, z, 6.2, 1.9, 3.2)
            for dx in (-1.45, 1.45):
                metal.add_cylinder(x+dx, 17.7, z, 1.25, 1.21, .36, segments=12)
                frame.add_cylinder(x+dx, 18.06, z, 1., 1., .06, segments=12)
    for x in (1., 9., 17.):
        frame.add_box(x, 16.12, -44., 5., .64, 16.)
        for z in range(-51, -36):
            metal.add_box(x, 16.56, z, 4.82, .24, .53)

    def entrance(cx, cz, angle, width):
        # Local -Z points to the street.
        u, v = math.cos(angle), math.sin(angle)
        def at(x, y, z):
            return (cx + u*x - v*z, y, cz + v*x + u*z)
        def box(mat, x, y, z, w, h, d):
            mat.add_box(*at(x, y, z), w, h, d, yaw=angle, cap_bottom=True, uv_meter_tile=4.)
        box(plaza, 0, -1.15, -10, width+17, 2.70, 20)
        box(stone, 0, .55, -3., width+5, .70, 6)
        for step in range(5):
            box(plaza, 0, .49 - step*.07, -6.24 - step*.48, width+2, .72-step*.14, .48)
        # Sloping access on one side with a handrail.
        side = width/2+2.1
        quad(plaza, at(side-.95, .9, -6), at(side+.95, .9, -6),
             at(side+.95, .2, -14.4), at(side-.95, .2, -14.4))
        for x in (side-.9, side+.9):
            metal.add_tube(at(x, 1.94, -6), at(x, 1.24, -14.4), .055, segments=6)
            for i in range(5):
                y, z = .9-.175*i, -6-2.1*i
                metal.add_tube(at(x, y, z), at(x, y+1.04, z), .05, segments=6)
        # Framed vestibule set into the transparent lobby and projecting canopy.
        box(glass, 0, 2.81, -.72, width, 3.82, 1.44)
        box(metal, 0, 4.84, -1.1, width+.32, .24, 2.2)
        for x in np.linspace(-width/2, width/2, 11):
            box(frame, x, 2.8, -1.60, .145, 3.8, .34)
            box(metal, x+.19, 2.23, -1.75, .045, 1.20, .09)
        box(metal, 0, 7.15, -4.35, width+6.4, .36, 8.7)
        for x in np.linspace(-width/2-2, width/2+2, 7):
            box(frame, x, 6.84, -4.3, .14, .26, 8.5)
            box(light, x, 6.68, -4.3, .12, .07, 7.9)
        for sign in (-1, 1):
            x = sign*(width/2+1)
            metal.add_tube(at(x, .9, -5.2), at(x, 6.97, -5.2), .22, segments=10)
            metal.add_tube(at(x, 7.3, -8), at(x, 12, -.05), .072, segments=7)
            for z in (-9.6, -15, -19):
                tx, _, tz = at(sign*(width/2+6.4), .2, z)
                plaza.add_cylinder(tx, .2, tz, 1.35, 1.45, .61, segments=12)
                frame.add_cylinder(tx, .81, tz, .19, .12, 3.8, segments=7)
                leaves.add_lathe(tx, tz, [(.16, 7.4), (1.64, 6.6), (2.04, 5.4),
                                         (1.6, 4.1), (.08, 3.7)], segments=10)
                for dx, dz in ((1.2, .45), (-.84, 1.18), (-.73, -1.23)):
                    metal.add_tube((tx, 3.1, tz), (tx+dx, 4.68, tz+dz), .09, segments=5)
                    leaves.add_lathe(tx+dx, tz+dz, [(.08, 6.25), (1.25, 5.27),
                                                   (1.34, 4.4), (.12, 3.68)], segments=8)
            for z in (-12, -18):
                tx, _, tz = at(sign*(width/2+4), .2, z)
                metal.add_cylinder(tx, .2, tz, .13, .08, 5.3, segments=7)
                light.add_cylinder(tx, 5.5, tz, .2, .28, .62, segments=8)
                metal.add_cylinder(tx, 6.12, tz, .36, .28, .09, segments=8)

    entrance(17, -65.5, math.atan2(34., 76.), 20)
    entrance(-29, 0, -math.pi/2, 14)


def main():
    glass = MeshBuilder("mat_glass_clear_structural", double_sided=True)
    metal = MeshBuilder("mat_metal_anodized_silver")
    frame = MeshBuilder("mat_metal_anodized_silver", base_color=(.16, .22, .27, 1))
    stone = MeshBuilder("mat_stone_travertine_warm")
    plaza = MeshBuilder("mat_stone_granite_plaza")
    concrete = MeshBuilder("mat_concrete_architectural")
    leaves = MeshBuilder("mat_foliage_canopy_lush")
    blue = MeshBuilder("mat_led_accent_primary", base_color=(.15, .34, .46, 1),
                       emissive=(.10, .50, 1.))
    white = MeshBuilder("mat_led_accent_secondary", base_color=(.32, .4, .5, 1),
                        emissive=(.91, .81, .68))
    light = MeshBuilder("swfc_luminaires", emissive=(1., .81, .56))
    builders = [glass, metal, frame, stone, plaza, concrete, leaves, blue, white, light]
    build_tower(glass, metal, frame, blue, white, light, concrete)
    yaw(builders, 45)
    build_podium(glass, metal, frame, stone, plaza, concrete, leaves, light)
    yaw(builders, 5)
    print(write_glb(OUTPUT, builders, scene_name="Shanghai World Financial Center"))


if __name__ == "__main__":
    main()
