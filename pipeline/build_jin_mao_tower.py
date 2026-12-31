"""Rebuild Pudong's Jin Mao Tower from the repository root with Python + NumPy.

Local ENU metres, origin on the main tower axis at grade. See the accompanying
building/jin-mao-tower.json for the survey, photographs and model assumptions.
"""
from math import atan2, cos, hypot, pi, sin

import numpy as np

from gltf_util import MeshBuilder, REPO_ROOT, write_glb

OUTPUT = REPO_ROOT / "asia/china/shanghai/shanghai/pudong/landmarks/jin-mao-tower.glb"


def quarter(x, z, side):
    """Repeat the south facade round the axis in positive glTF Y rotations."""
    return ((x, z), (z, -x), (-x, -z), (-z, x))[side]


def cap(mat, ring, y, center=(0, 0), bottom=False):
    """Close a star-shaped plan. Ring vertices run from west to east on the south face."""
    points = np.array([(x, y, z) for x, z in [center, *ring]])
    triangles = [(0, j + 1, (j + 1) % len(ring) + 1) for j in range(len(ring))]
    if bottom:
        triangles = [(a, c, b) for a, b, c in triangles]
    mat.add_mesh(points, triangles, uv=points[:, [0, 2]] / 6)


class Wall:
    """An oriented curtain-wall bay. Positive depth faces away from the glass."""

    def __init__(self, a, b):
        self.x, self.z = a
        dx, dz = b[0] - self.x, b[1] - self.z
        self.width = hypot(dx, dz)
        self.u, self.v = dx / self.width, dz / self.width
        self.yaw = atan2(dz, dx)

    def pt(self, s, y, d):
        return (self.x + self.u*s - self.v*d, y, self.z + self.v*s + self.u*d)

    def pane(self, mat, y0, y1, projection=0):
        """A pane or a sloping metal blade folded out from the window face."""
        w = self.width
        u, v = w / 4, hypot(y1 - y0, projection) / 4
        mat.add_quad(self.pt(0, y0, 0), self.pt(w, y0, 0),
                     self.pt(w, y1, projection), self.pt(0, y1, projection),
                     (0, v), (u, v), (u, 0), (0, 0))

    def beam(self, mat, y, h, d):
        mat.add_box(*self.pt(self.width/2, y, d/2), self.width, h, d,
                    yaw=self.yaw, uv_meter_tile=4, cap_bottom=True)

    def fin(self, mat, s, y0, y1, width, depth, face=None):
        # The three exposed faces of a folded profile; the rear is against glass.
        left, right = s - width/2, s + width/2
        a, b, c, d = (left, 0), (left, depth), (right, depth), (right, 0)
        for p, q, slot in ((a, b, mat), (b, c, face or mat), (c, d, mat)):
            u, v = hypot(q[0]-p[0], q[1]-p[1])/4, (y1-y0)/4
            slot.add_quad(self.pt(p[0], y0, p[1]), self.pt(q[0], y0, q[1]),
                          self.pt(q[0], y1, q[1]), self.pt(p[0], y1, p[1]),
                          (0, v), (u, v), (u, 0), (0, 0))


def tower_plan(radius, nose):
    # Eight piers stand in pairs either side of the centre line of each face.
    # The piers stay plumb while the side fields pull back, revealing the flanks.
    shoulder = radius * .73
    half = [(radius, radius), (shoulder, radius), (shoulder-1.6, radius+1.6),
            (6, radius+1.6), (6, nose)]
    front = [(-x, z) for x, z in half] + half[::-1]
    return [quarter(x, z, side) for side in range(4) for x, z in front[:-1]]


def walls(plan):
    return [Wall(a, b) for a, b in zip(plan, plan[1:] + plan[:1])]


class JinMao:
    def __init__(self):
        self.glass = MeshBuilder("mat_glass_clear_structural", emissive=(.15, .17, .22))
        self.silver = MeshBuilder("mat_metal_anodized_silver")
        self.bronze = MeshBuilder("mat_metal_champagne_bronze")
        self.concrete = MeshBuilder("mat_concrete_architectural")
        self.stone = MeshBuilder("mat_stone_granite_plaza")
        self.green = MeshBuilder("mat_foliage_canopy_lush")
        self.pool = MeshBuilder("jin_mao_mirror_pool", base_color=(.04, .17, .22, 1),
                                roughness=.06, metallic=.72)
        self.wash = MeshBuilder("mat_led_accent_primary", base_color=(.56, .62, .70, 1),
                                emissive=(.49, .53, .56), metallic=.67, roughness=.25)
        self.gold = MeshBuilder("mat_led_accent_secondary", base_color=(.75, .73, .65, 1),
                                emissive=(.95, .75, .40), metallic=.72, roughness=.23)
        self.lamps = MeshBuilder("jin_mao_luminaires", base_color=(.84, .77, .60, 1),
                                 emissive=(1, .78, .44))

    def shaft(self):
        # Approximate terrace schedule read from elevations and long-lens photos.
        # Office modules are 4 m. Anchor the last occupied slab at 348.4 m.
        slabs = [0, 5.5] + list(range(10, 203, 4)) + [207, 212]
        slabs += list(np.linspace(212, 348.4, 36)[1:]) + [354]
        assert len(slabs) == 89
        first = 0
        for last, radius in [(16, 26.7), (29, 26.1), (41, 25.4), (51, 24.7),
                             (59, 24.0), (66, 23.3), (72, 22.5), (77, 21.7),
                             (81, 20.9), (84, 20.0), (86, 19.0), (88, 18.0)]:
            y0, y1 = slabs[first], slabs[last]
            ring = tower_plan(radius, 30.2 if last <= 81 else 30.2 - (last - 81)*.6)
            if first == 0:
                cap(self.concrete, ring, -2.5, bottom=True)
            cap(self.concrete, ring, y1)
            for i, wall in enumerate(walls(ring)):
                if first == 0:
                    wall.pane(self.stone, -2.5, .6)
                start = max(.6, y0)
                wall.pane(self.glass, start, y1)
                field = i % 9
                # The paired column faces and ribs largely hide the vertical joints.
                if field == 4:
                    for x in (1.5, 10.5):
                        wall.fin(self.silver, x, start, y1, 1.48, .62)
                        wall.fin(self.wash, x, start, y1, .14, .68)
                    for x in (3, 4.5, 6, 7.5, 9):
                        wall.fin(self.silver, x, start, y1, .16, .43)
                else:
                    count = max(1, round(wall.width / 1.7))
                    for k in range(count):
                        wall.fin(self.silver, (k + .5) * wall.width / count, start, y1, .18, .46,
                                 self.wash if k == 0 and field in (0, 2, 6, 8) else None)
                for floor in range(first + 1, last + 1):
                    sill = slabs[floor]
                    if floor in (24, 25, 51, 52, 85, 86):
                        for offset in (.8, 1.5, 2.2, 2.9):
                            wall.pane(self.bronze, sill-offset-.20, sill-offset, .18)
                    if floor == last:
                        wall.beam(self.silver, sill-.27, .54, .56)
                    else:
                        wall.pane(self.silver, sill-.33, sill, .19)
            first = last

    def crown(self):
        # The three narrowing louvred screens above the observation deck expose
        # roof walks, maintenance cars and the splayed buttresses of the spire.
        for y0, y1, half, nose in [(354, 359.2, 14.8, 19.8),
                                    (359.2, 364.4, 12, 16), (364.4, 369.5, 9, 12)]:
            ring = [quarter(x, z, side) for side in range(4) for x, z in
                    [(-half, half), (-4, half), (-4, nose), (4, nose), (4, half)]]
            cap(self.concrete, ring, y1)
            for wall in walls(ring):
                wall.pane(self.glass, y0, y1)
                for s in np.arange(.35, wall.width, 1.1):
                    wall.fin(self.silver, s, y0, y1, .22, .42, self.gold)
                for level in np.arange(y0+.55, y1, .82):
                    wall.pane(self.gold, level-.18, level, .28)
                wall.beam(self.silver, y1-.16, .32, .56)
        for side in range(4):
            # Maintenance rails and a parked roof trolley on the outer terrace.
            for offset in (15.9, 16.5):
                x0, z0 = quarter(-15, offset, side)
                x1, z1 = quarter(-4, offset, side)
                self.silver.add_tube((x0, 354.1, z0), (x1, 354.1, z1), .11, 6)
            x, z = quarter(-10, 16.2, side)
            self.silver.add_box(x, 354.78, z, 2.5, 1.20, 1.35, -side*pi/2)
            self.silver.add_tube((x, 355, z), (1.16*x, 357, 1.16*z), .18)
        for i in range(8):
            a = pi/8 + i*pi/4
            def ray(r, y):
                return (r*cos(a), y, r*sin(a))
            self.gold.add_tube(ray(8.8, 369.5), ray(4.2, 383.5), .39, 6)
            self.silver.add_tube(ray(4.2, 383.5), ray(6.1, 401.5), .42, 6)
            self.gold.add_tube(ray(6.1, 401.5), ray(2.1, 397), .21, 5)
        for y0, y1, r0, r1 in [(369.5, 383.5, 8.4, 4.1), (383.5, 399, 4.1, 2.1),
                               (399, 413, 1.55, .86), (413, 420.5, .86, .16)]:
            self.silver.add_cylinder(0, y0, 0, r0, r1, y1-y0, 12, smooth=False)
            for y in np.arange(y0+.8, min(y1, 399), 1.7):
                r = r0 + (r1-r0)*(y-y0)/(y1-y0) + .14
                self.gold.add_cylinder(0, y, 0, r, r, .26, 12, cap_top=False, smooth=False)

    def podium(self):
        # West conference wing, simplified OSM way 167061959 in tower-local X/Z.
        ring = [(-85, 58), (-40, 63.5), (-45, -66), (-59, -75), (-73, -81),
                (-86, -81), (-89, -71)]
        cap(self.concrete, ring, 28, (-65, -8))
        cap(self.concrete, ring, -2.5, (-65, -8), bottom=True)
        for wall in walls(ring):
            wall.pane(self.stone, -2.5, .4)
            wall.pane(self.glass, .4, 28)
            for y in (5.75, 10, 14.4, 18.8, 23.2, 27.7):
                wall.beam(self.silver, y, .58, .45)
            for x in np.arange(.6, wall.width, 2.2):
                wall.fin(self.silver, x, .4, 28, .18, .42)
            wall.beam(self.concrete, 28.45, 1, .28)
            wall.beam(self.silver, 29, .15, .32)
        for z in (-44, 35):
            self.concrete.add_box(-66, 29, z, 31, 2, 20)
            for x in range(-78, -53, 4):
                for dz in (-6, 6):
                    self.silver.add_cylinder(x, 30, z+dz, 1.84, 1.58, 1, 12)
                    self.bronze.add_cylinder(x, 31, z+dz, 1.32, 1.32, .08, 12)
                self.glass.add_box(x, 30.36, z, 2.4, .72, 7, uv_meter_tile=4)
        self.glass.add_box(-64, 28.7, -5, 15, 1.4, 47, uv_meter_tile=4)
        for z in range(-28, 19, 2):
            self.silver.add_box(-64, 29.48, z, 15.4, .2, .14, uv_meter_tile=4)

    def porte_cochere(self, side):
        def pt(x, y, z):
            a, b = quarter(x, z, side)
            return (a, y, b)

        def box(mat, x, y, z, w, h, depth):
            mat.add_box(*pt(x, y, z), w, h, depth, yaw=-side*pi/2,
                        uv_meter_tile=4, cap_bottom=True)

        # Open drive under a segmental glazed roof with curved transverse ribs.
        mouth = (47, 46.8, 47, 43)[side]
        xs = np.linspace(-9, 9, 11)
        def arch(x):
            return 10.0 - 2.0 * (x/9)**2

        for a, b in zip(xs, xs[1:]):
            self.glass.add_quad(pt(a, arch(a), mouth), pt(b, arch(b), mouth),
                                pt(b, arch(b), 28.3), pt(a, arch(a), 28.3),
                                (0, 0), (.45, 0), (.45, 4), (0, 4))
            self.glass.add_quad(pt(a, arch(a)-.06, 28.3), pt(b, arch(b)-.06, 28.3),
                                pt(b, arch(b)-.06, mouth), pt(a, arch(a)-.06, mouth),
                                (0, 0), (.45, 0), (.45, 4), (0, 4))
        for z in np.linspace(30.7, mouth, 9):
            self.silver.add_polyline_tube([pt(x, arch(x), z) for x in xs], .15, 5)
        for x in (-8.85, 8.85):
            box(self.silver, x, 7.86, (mouth+28.4)/2, .38, .42, mouth-28.4)
            box(self.lamps, x, 7.63, (mouth+28.4)/2, .16, .08, mouth-28.4)
            for z in (29, 34):
                box(self.silver, x, 4.0, z, .48, 8.0, .48)
            self.silver.add_tube(pt(x, 5.2, 34), pt(x, 7.9, mouth-2), .16)
        for x in (-4.5, 0, 4.5):
            self.silver.add_tube(pt(x, arch(x)-.09, 30.3), pt(x, arch(x)-.09, mouth), .1)
        # Paired doors between the two mega-columns, steps and a ramp alongside.
        box(self.glass, 0, 2.72, 30.53, 7.4, 4.12, .7)
        for x in np.linspace(-3.66, 3.66, 7):
            box(self.bronze, x, 2.7, 30.96, .11, 4.08, .18)
        for x in (-2.64, -2.24, -.2, .2, 2.24, 2.64):
            self.bronze.add_tube(pt(x, 1.55, 31), pt(x, 2.5, 31), .045, 6)
        box(self.bronze, 0, 4.8, 30.78, 8.1, .22, .84)
        box(self.lamps, 0, 4.67, 31.1, 7.9, .08, .1)
        box(self.stone, 0, .36, 31.4, 13.8, .6, 2.4)
        for step in range(3):
            box(self.stone, 0, .29-.07*step, 32.8+.4*step, 9.4, .46-.14*step, .4)
        self.stone.add_quad(pt(4.78, .11, 39.6), pt(6.9, .11, 39.6),
                            pt(6.9, .66, 32.6), pt(4.78, .66, 32.6),
                            (0, 0), (.53, 0), (.53, 1.75), (0, 1.75))
        self.stone.add_quad(pt(4.78, -2, 39.6), pt(6.9, -2, 39.6),
                            pt(6.9, .11, 39.6), pt(4.78, .11, 39.6))
        for x in (4.78, 6.9):
            edge = [pt(x, -2, 32.6), pt(x, -2, 39.6), pt(x, .11, 39.6), pt(x, .66, 32.6)]
            self.stone.add_quad(*(edge if x == 4.78 else edge[::-1]))
            self.silver.add_tube(pt(x, 1.56, 32.6), pt(x, 1.01, 39.6), .055, 6)
            for i in range(5):
                y, z = 1.56-.55*i/4, 32.6+7*i/4
                self.silver.add_tube(pt(x, y-.9, z), pt(x, y, z), .045, 5)

    def courtyard(self):
        self.stone.add_box(0, -1.2, 0, 74, 2.6, 74, uv_meter_tile=4, cap_bottom=True)
        for side in range(4):
            self.porte_cochere(side)
            for sign in (-1, 1):
                x, z = quarter(sign*19, 30.6, side)
                w, d = (16, 5.7) if side % 2 == 0 else (5.7, 16)
                self.stone.add_box(x, .21, z, w, .26, d, uv_meter_tile=4)
                self.pool.add_box(x, .32, z, w-.56, .12, d-.56)
                x, z = quarter(sign*9.9, 35, side)
                self.bronze.add_cylinder(x, .1, z, .145, .085, 5.2, 8)
                self.lamps.add_cylinder(x, 5.3, z, .16, .31, .58, 8)
                self.silver.add_cylinder(x, 5.88, z, .42, .18, .12, 8)
            for i, (sx, sz) in enumerate([(30, 35), (34, 35), (34, 30), (34, 25)]):
                x, z = quarter(sx, sz, side)
                self.stone.add_box(x, .38, z, 3.1, .58, 3.1, uv_meter_tile=4)
                h = 3 + (side + i) % 3 * .32
                self.bronze.add_cylinder(x, .67, z, .22, .12, h, 7)
                self.green.add_lathe(x, z, [(.33, h), (1.87, h+.7), (2, h+2),
                                            (1.45, h+3.25), (.08, h+3.78)],
                                     segments=8, u_scale=6, v_scale=2, flip_winding=False)

    def build(self):
        self.shaft()
        self.crown()
        self.podium()
        self.courtyard()
        return write_glb(OUTPUT, [self.glass, self.silver, self.bronze, self.concrete, self.stone,
                                  self.green, self.pool, self.wash, self.gold, self.lamps],
                         scene_name="Jin Mao Tower")


if __name__ == "__main__":
    print(JinMao().build())
