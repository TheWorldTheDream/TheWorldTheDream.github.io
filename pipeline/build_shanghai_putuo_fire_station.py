"""Yichang Road fire station. Build with python3 pipeline/build_shanghai_putuo_fire_station.py.

The podium and watchtower use different axes. Coordinates are ENU X + iZ
metres about the centroid of OSM way 495706416. Source notes and assumptions
are in putuo/building/yichang-fire-station.json.
"""
import cmath
import math

import numpy as np

from build_region import triangulate_polygon_xz
from gltf_util import MeshBuilder, REPO_ROOT, encode_png_rgba, write_glb

OUTPUT = REPO_ROOT / "asia/china/shanghai/shanghai/putuo/landmarks/yichang-fire-station.glb"
# © OpenStreetMap contributors, ways 495706416 and 495706415 (ODbL 1.0).
PLAN = [-21.156-13.826j, -6.982-9.513j, -2.639-3.869j, -8.773+1.94j,
        -1.991+10.455j, -11.85+22.585j, -3.334+29.736j, 16.793+4.28j,
        11.993-13.183j, -18.318-23.694j]
TOWER = -5.67-3.25j
ROOF, RIVER_ROOF = 17.5, 21.5


def xyz(p, y):
    return (p.real, y, p.imag)


def sides(points):
    return zip(points, points[1:] + points[:1])


def deck(mat, points, y, reverse=False):
    uv = [(p.real, p.imag) for p in points]
    triangles = np.array(triangulate_polygon_xz(uv))
    mat.add_mesh([xyz(p, y) for p in points], triangles[:, ::-1] if reverse else triangles,
                 uv=np.array(uv) / 4)


class Wall:
    """Measure along a directed edge, then outwards in the horizontal plane."""
    def __init__(self, start, end):
        self.start = start
        self.length = abs(end-start)
        self.along = (end-start) / self.length
        self.angle = cmath.phase(self.along)

    def at(self, x, y, offset=0.):
        return xyz(self.start + self.along * complex(x, offset), y)

    def panel(self, mat, x, y, w, h, offset=0.):
        l, r = x-w/2, x+w/2
        mat.add_quad(self.at(l, y, offset), self.at(r, y, offset),
                     self.at(r, y+h, offset), self.at(l, y+h, offset),
                     (0, h/4), (w/4, h/4), (w/4, 0), (0, 0))

    def box(self, mat, x, y, w, h, d, offset=0.):
        mat.add_box(*self.at(x, y+h/2, offset), w, h, d, yaw=self.angle,
                    uv_meter_tile=4., cap_bottom=True)


class Station:
    def __init__(self):
        self.plaster = MeshBuilder("mat_stone_travertine_warm")
        self.cement = MeshBuilder("mat_concrete_architectural")
        self.plaza = MeshBuilder("mat_stone_granite_plaza")
        self.brick = MeshBuilder("mat_stone_granite_plaza", base_color=(.74, .185, .095, 1))
        self.glass = MeshBuilder("mat_glass_clear_structural")
        self.silver = MeshBuilder("mat_metal_anodized_silver")
        self.dark = MeshBuilder("mat_metal_anodized_silver", base_color=(.07, .08, .095, 1))
        self.red = MeshBuilder("mat_metal_anodized_silver", base_color=(.95, .018, .014, 1), metallic=.36)
        self.brass = MeshBuilder("mat_metal_champagne_bronze")
        self.trees = MeshBuilder("mat_foliage_canopy_lush")
        # Tint the SDK's daily wash toward the blue phase of the river show.
        self.wash = MeshBuilder("mat_led_accent_primary", base_color=(.72, .67, .58, 1),
                                emissive=(.1, .68, .89), roughness=.85,
                                emissive_png=encode_png_rgba(np.array([[[48, 156, 189, 255]]])))
        self.strip = MeshBuilder("mat_led_accent_secondary", emissive=(1., .74, .45))
        self.lamp = MeshBuilder("yichang_luminaires", emissive=(1., .48, .20))

    def sash(self, wall, x, y, w, h, count=2):
        """Continuous sill, 39 cm reveals, transom and steel casements."""
        wall.panel(self.glass, x, y, w, h, .035)
        for side in (-1, 1):
            wall.box(self.dark, x+side*(w/2-.039), y, .078, h, .40, .20)
        for level in (y, y+h-.07):
            wall.box(self.dark, x, level, w, .07, .40, .20)
        for i in range(1, count):
            wall.box(self.silver, x + w*(i/count-.5), y+.07, .048, h-.14, .12, .09)
        wall.box(self.dark, x, y+h*.76, w-.15, .054, .11, .09)
        wall.box(self.cement, x, y-.10, w+.17, .10, .56, .24)

    def cladding(self, wall, x, y, w, h):
        # Thin geometric mortar courses over a solid terracotta-coloured backing.
        wall.box(self.brick, x, y, w, h, .28, .14)
        for i in range(1, round(h/.095)):
            level = y + .095*i
            wall.panel(self.plaster, x, level, w, .007, .285)
            for joint in np.arange(-w/2+.12*(1+i%2), w/2-.014, .24):
                wall.panel(self.plaster, x+joint, level-.088, .008, .086, .285)

    def cooling(self, wall, x, y):
        wall.box(self.silver, x, y, .83, .52, .42, .47)
        wall.box(self.dark, x, y+.065, .6, .39, .04, .69)
        for i in range(6):
            wall.box(self.silver, x, y+.09+i*.066, .6, .022, .06, .725)

    def appliances(self, wall):
        """Three fire-engine exits, each with four folding door leaves."""
        width = wall.length
        for i in range(3):
            centre = width * (.22 + .28*i)
            wall.box(self.dark, centre, .06, 4.26, 4.37, .15, .09)
            for leaf in range(4):
                x = centre+(leaf-1.5)*1.04
                wall.box(self.red, x, 1.53, 1.018, 2.86, .11, .216)
                wall.box(self.dark, x, .14, 1.018, 1.38, .08, .217)
                for pane in range(3):
                    wall.panel(self.glass, x, 2.28+pane*.67, .87, .56, .283)
                    for side in (-1, 1):
                        wall.box(self.red, x+side*.455, 2.25+pane*.67, .044, .61, .075, .31)
                wall.box(self.brass, x+.36, 1.79, .032, .28, .072, .29)
            for side in (-1, 1):
                wall.box(self.plaster, centre+side*2.27, 1.83, .34, 2.74, .48, .23)
            wall.box(self.plaster, centre, 4.41, 4.87, .22, .52, .25)
            wall.box(self.lamp, centre, 4.62, 3.64, .085, .18, .66)
            # Three deep vertical bays divided by continuous pale ribs.
            for j in (-1, 0, 1):
                col = centre + j*1.22
                for level in (5.82, 9.48):
                    self.sash(wall, col, level, .91, 2.03, 1)
                self.cladding(wall, col, 7.83, .99, 1.54)
                self.cladding(wall, col, 11.52, .99, .38)
            for side in (-1, 1):
                wall.box(self.plaster, centre+side*.61, 5.27, .27, 6.72, .48, .23)
                wall.box(self.brick, centre+side*1.84, 5.25, .30, 10.42, .38, .18)
                wall.box(self.lamp, centre+side*.61, 5.51, .21, .10, .31, .53)
            wall.box(self.plaster, centre, 11.93, 3.43, 1.59, .32, .15)
            self.sash(wall, centre, 13.57, 3.4, 1.92, 5)
            wall.box(self.cement, centre, 15.55, 3.98, .16, .66, .28)
            self.cooling(wall, centre+1.17, 13.02)
        wall.box(self.dark, width/2, 4.69, width-.9, .25, 1.18, .56)
        wall.box(self.red, width/2, 4.94, width-.94, .55, 1.18, .56)
        wall.box(self.strip, width/2, 5.42, width-.96, .065, .08, 1.16)
        for u in (.05, .95):
            self.dark.add_tube(wall.at(u*width, .15, .37), wall.at(u*width, 16.63, .37),
                               .072, segments=8)
        # A flush apron leaves all three fire-engine paths clear.
        wall.box(self.plaza, width/2, -2.48, width+.25, 2.61, 6.6, 3.3)
        for u in (.09, .36, .64, .91):
            wall.box(self.cement, u*width, .132, .07, .018, 6.1, 3.35)

    def windows(self, wall, bays, levels, paired=False):
        pitch = wall.length/bays
        for i in range(bays):
            x = pitch*(i+.5)
            if paired:
                for sign in (-1, 1):
                    wall.box(self.brick, x+.59*sign, 1.67, 1.03, 10.85, .021, .006)
                wall.box(self.plaster, x, 1.68, .29, 10.86, .42, .22)
            for floor, y in enumerate(levels):
                if paired:
                    for sign in (-1, 1):
                        self.sash(wall, x+.59*sign, y, .86, 1.96, 1)
                else:
                    self.sash(wall, x, y, min(1.46, .52*pitch), 1.88)
                if (i+2*floor)%7 == 1:
                    self.cooling(wall, x+.36, y-.69)

    def cornice(self, wall, y, detailed):
        length = wall.length
        wall.box(self.plaster, length/2, y, length+.07, .61, .34)
        wall.box(self.cement, length/2, y+.61, length+.12, .12, .54)
        wall.box(self.strip, length/2, y+.48, length+.08, .105, .15, .204)
        if detailed:
            for x in np.arange(.20, length-.1, .36):
                wall.box(self.plaster, x, y-.23, .16, .27, .19, .11)

    def house(self):
        deck(self.cement, PLAN, -2.65, True)
        deck(self.cement, PLAN, ROOF)
        for i, (a, b) in enumerate(sides(PLAN)):
            wall = Wall(a, b)
            w = wall.length
            wall.panel(self.brick, w/2, -2.65, w, 4.48)
            wall.panel(self.plaster, w/2, 1.83, w, ROOF-1.83)
            if i == 7:
                self.appliances(wall)
            elif i in (6, 8):
                # Split each return into the recessed end bay and side wing.
                short = 8.4
                if i == 6:
                    join = b - short*wall.along
                    wing, corner = Wall(a, join), Wall(join, b)
                else:
                    join = a + short*wall.along
                    wing, corner = Wall(join, b), Wall(a, join)
                self.windows(corner, 1, [2.10, 5.82, 9.48, 13.57], True)
                if i == 8:
                    self.windows(wing, 6, [2.10, 5.82, 9.48, 12.83, 15.55], True)
                else:
                    self.windows(wing, 6, [2.10, 5.82, 9.48, 13.57], True)
            elif i in (0, 9):
                self.windows(wall, round(w/3.5), [2.10, 5.82, 9.48, 12.83, 15.55])
            elif i in (4, 5):
                self.windows(wall, round(w/3.5), [2.10, 5.82, 9.48, 13.57])
            if i not in (0, 8, 9):
                self.cornice(wall, ROOF, i in (6, 7))
        # Two added levels along the creek. The lower cornice stops at the step.
        join = PLAN[8] + (PLAN[9]-PLAN[8]) * (8.4 / abs(PLAN[9]-PLAN[8]))
        self.cornice(Wall(PLAN[8], join), ROOF, True)
        wing = [join, PLAN[9], PLAN[0], PLAN[1]]
        deck(self.cement, wing, RIVER_ROOF)
        for i, (a, b) in enumerate(sides(wing)):
            wall = Wall(a, b)
            wall.panel(self.plaster, wall.length/2, ROOF, wall.length, RIVER_ROOF-ROOF)
            self.cornice(wall, RIVER_ROOF, i == 0)
            if i != 3:
                if i == 0:
                    for x in np.linspace(wall.length/12, 11*wall.length/12, 6):
                        for dx in (-.59, .59):
                            self.sash(wall, x+dx, 18.36, .86, 1.96, 1)
                else:
                    self.windows(wall, round(wall.length/3.7), [18.36])
        for x, z, y in [(6., -6., ROOF), (4., 5., ROOF), (-12., -16., RIVER_ROOF)]:
            self.cement.add_box(x, y+.47, z, 3.7, .94, 1.9)
            for dx in (-.84, .84):
                self.dark.add_cylinder(x+dx, y+.94, z, .68, .7, .15, segments=16)
                for angle in np.arange(0, math.pi, math.pi/10):
                    self.silver.add_box(x+dx, y+1.11, z, 1.37, .04, .025, yaw=angle)

    def entrance(self):
        # Covered pedestrian entrance beside the vehicle bays on the river side.
        edge = Wall(PLAN[8], PLAN[9])
        x = 8.4
        edge.box(self.dark, x, .50, 1.64, 3.5, .45, .225)
        for sign in (-1, 1):
            self.sash(edge, x+sign*.39, .60, .71, 2.94, 1)
            edge.panel(self.glass, x+sign*.39, .67, .66, 2.83, .46)
            edge.box(self.brass, x+sign*.13, 1.42, .04, .57, .11, .51)
            edge.box(self.plaster, x+sign*.94, .15, .29, 3.95, .66, .34)
            self.dark.add_tube(edge.at(x+sign*1.33, 4.08, 2.41),
                               edge.at(x+sign*1.33, 5.56, .01), .038, segments=6)
        edge.box(self.dark, x, 3.92, 3.11, .17, 2.59, 1.28)
        edge.box(self.lamp, x, 3.84, 2.87, .09, .14, 2.4)
        for i in range(4):
            edge.box(self.plaza, x, -.82, 2.45, 1.43-i*.15, .55, .275+.55*i)
        for x in (5.96, 12., 20., 27.):
            tx, _, tz = edge.at(x, 0., 2.24)
            self.plaza.add_cylinder(tx, -.75, tz, .65, .72, 1.24, segments=12)
            self.dark.add_cylinder(tx, .49, tz, .10, .066, 2.38, segments=7)
            self.trees.add_lathe(tx, tz, [(.04, 4.57), (.74, 4.1), (1.04, 3.29),
                                         (.79, 2.62), (.06, 2.39)], segments=10)
        for x in (3., 14.3, 24.):
            tx, _, tz = edge.at(x, 0., 2.43)
            self.dark.add_cylinder(tx, -.81, tz, .108, .062, 5.16, segments=8)
            self.lamp.add_cylinder(tx, 4.35, tz, .12, .23, .52, segments=8)
            self.dark.add_cylinder(tx, 4.87, tz, .30, .18, .08, segments=8)

    def lookout(self):
        # Align the slit windows with the centreline of the garage elevation.
        along = Wall(PLAN[7], PLAN[8]).along
        def half(y):
            return 3.36 - .026*y

        def square(y):
            return [TOWER + p*half(y)*along for p in (-1+1j, 1+1j, 1-1j, -1-1j)]

        deck(self.cement, square(-2.65), -2.65, True)
        deck(self.cement, square(37.7), 37.7)
        for i in range(4):
            def side(y):
                pts = square(y)
                return Wall(pts[i], pts[(i+1)%4])

            for lo, hi in ((-2.65, 17.5), (17.5, 34.73), (34.73, 37.7)):
                bottom, top = side(lo), side(hi)
                mat = self.wash if lo >= 17.5 else self.plaster
                mat.add_quad(bottom.at(0, lo), bottom.at(bottom.length, lo),
                             top.at(top.length, hi), top.at(0, hi))
            wall = side(34.75)
            wall.box(self.cement, wall.length/2, 34.70, wall.length+.2, .23, .2)
            wall = side(37.7)
            wall.box(self.plaster, wall.length/2, 37.60, wall.length+.18, .18, .23)
            wall = side(35.74)
            self.sash(wall, wall.length/2, 35.74, 1.41, .75, 2)
            for k in (-1, 0, 1):
                bottom, top = side(17.55), side(34.74)
                for dx in (-.04, .04):
                    offset = k*1.07 + dx
                    self.plaster.add_tube(bottom.at(bottom.length/2+offset, 17.55, .081),
                                          top.at(top.length/2+offset, 34.74, .081), .086, segments=6)
            if i%2 == 0:
                for y in (18.22, 21.81, 25.40, 28.99, 32.58):
                    wall = side(y)
                    for dx in (-.55, .55):
                        self.sash(wall, wall.length/2+dx, y, .48, 1.68, 1)
        # The open octagon has a low masonry guard, eight individual piers,
        # bronze rails and a suspended bell, visible through the openings.
        x, z = TOWER.real, TOWER.imag
        for mat, y, r0, r1, h in [
            (self.plaster, 37.67, 2.18, 2.18, .95),
            (self.strip, 38.62, 2.26, 2.26, .12),
            (self.cement, 38.74, 2.27, 2.27, .16),
            (self.plaster, 38.90, 1.91, 1.91, .50),
            (self.lamp, 41.13, 2.32, 2.32, .10),
            (self.cement, 41.23, 2.43, 2.43, .19),
            (self.brass, 41.42, 2.43, .29, .58),
        ]:
            mat.add_cylinder(x, y, z, r0, r1, h, segments=8, smooth=False, cap_bottom=True)
        octagon = [TOWER + 1.77*cmath.exp(1j*i*math.pi/4) for i in range(8)]
        for a, b in sides(octagon):
            self.plaster.add_box(*xyz(a, 40.27), .31, 1.82, .31, yaw=cmath.phase(a-TOWER))
            self.brass.add_tube(xyz(a, 39.82), xyz(b, 39.82), .042, segments=7)
            for t in (.25, .5, .75):
                p = a + t*(b-a)
                self.brass.add_tube(xyz(p, 39.40), xyz(p, 39.82), .023, segments=6)
        self.dark.add_cylinder(x, 40.87, z, .065, .065, .26, segments=8)
        # Duplicate vertices at the rolled lip so the open underside receives
        # its own inward-facing normals.
        profile = [(.07, 40.88), (.35, 40.82), (.38, 40.25), (.50, 40.05),
                   (.55, 39.94), (.52, 39.91), (.43, 40.07), (.27, 40.71)]
        for lo, hi in ((0, 5), (4, 6), (5, 8)):
            self.brass.add_lathe(x, z, profile[lo:hi], segments=24)
        self.dark.add_cylinder(x, 39.82, z, .085, .035, .96, segments=8)

    def write(self):
        self.house()
        self.entrance()
        self.lookout()
        return write_glb(OUTPUT, list(vars(self).values()), scene_name="Yichang Road Fire Station")


if __name__ == "__main__":
    print(Station().write())
