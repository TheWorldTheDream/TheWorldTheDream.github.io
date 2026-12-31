"""WorldSkills Museum and the adjacent Wing On warehouse, OSM way 1208662450.

Run python3 pipeline/build_shanghai_yangpu_worldskills.py, then provenance:sync.
Sources, floor heights and interpretation limits are in building/worldskills-museum.json.
In the drawing frame +Z faces the river. The final rotation bakes the quay's
bearing into positions and normals, leaving the registry yaw at zero.
"""
from math import cos, pi, radians, sin
from pathlib import Path

import numpy as np

from gltf_util import MeshBuilder, write_glb

REGION = Path(__file__).resolve().parents[1] / "asia/china/shanghai/shanghai/yangpu"
WEST, EAST, QUAY_YAW = -21.5, 35.5, radians(36.5)
LEVELS = (0.35, 5.15, 8.75, 12.35, 16.45)
DARK = (.17, .185, .195)
GREY = (.52, .55, .59)


def box(mat, x, y, z, w, h, d, color=None, yaw=0):
    mat.add_box(x, y, z, w, h, d, color=color, yaw=yaw, cap_bottom=True)


class Warehouses:
    def __init__(self):
        self.glass = MeshBuilder("mat_glass_clear_structural", emissive=(.14, .14, .12))
        self.wall = MeshBuilder("mat_concrete_architectural", use_vertex_color=True)
        self.stone = MeshBuilder("mat_stone_travertine_warm")
        self.paving = MeshBuilder("mat_stone_granite_plaza")
        self.metal = MeshBuilder("mat_metal_anodized_silver", use_vertex_color=True)
        self.green = MeshBuilder("mat_foliage_canopy_lush")
        self.rim = MeshBuilder("mat_led_accent_primary", base_color=(.85, .8, .66, 1),
                               emissive=(1, .76, .44), metallic=.36, roughness=.38)
        self.lamp = MeshBuilder("mat_led_accent_secondary", base_color=(.8, .83, .86, 1),
                                emissive=(1, .86, .67), metallic=.4, roughness=.42)

    def elevation(self, cx, nx, nz):
        # u follows a facade, s measures depth from its outer edge.
        def part(mat, u, y, s, width, height, depth, tint=None):
            x, z = cx + u * nz + (24 + s) * nx, 1 - u * nx + (24 + s) * nz
            w, d = (depth, width) if nx else (width, depth)
            box(mat, x, y, z, w, height, d, tint)

        west = cx == WEST
        tint = (.88, .82, .79) if west else (.63, .68, .72)
        for i in range(-3, 4):
            part(self.stone, 6*i, 8.5, -.19, .78, 16.6, .74)
        for floor, (bottom, top) in enumerate(zip(LEVELS, LEVELS[1:])):
            if not west and not floor:
                # The quay colonnade remains open below the east warehouse.
                part(self.glass, 0, 2.54, -4.6, 39, 4.5, .18)
                for i in range(-4, 5):
                    part(self.metal, i*4.65, 2.54, -4.42, .11, 4.45, .25, DARK)
                continue
            sill = top - 1.42
            if floor or not west or nz != 1:
                part(self.wall, 0, (sill+bottom)/2, -.36, 47.5, sill-bottom, .7, tint)
            else:
                # The two former loading doors interrupt the river-facing wall.
                for u, w in ((-20.36, 6.76), (0, 26.08), (20.36, 6.76)):
                    part(self.wall, u, (sill+bottom)/2, -.36, w, sill-bottom, .7, tint)
                for u in (-15, 15):
                    part(self.metal, u, 2, -.3, 4.05, 3.32, .16, DARK)
                    for j in range(-4, 5):
                        part(self.metal, u + j*.41, 2, -.20, .08, 3.27, .1, GREY)
                    part(self.metal, u, sill-.06, .42, 4.3, .12, 1.64, GREY)
                    part(self.lamp, u, sill-.14, 1.1, 3.8, .05, .08)
            # A continuous recessed glass ribbon, expressed steel-look sashes,
            # separate projecting columns, transoms, lintel and sill.
            part(self.glass, 0, sill+.57, -.465, 47.6, 1.18, .09)
            part(self.stone, 0, top-.14, -.295, 47.55, .28, .65)
            part(self.stone, 0, sill-.035, -.22, 47.56, .11, .59)
            part(self.metal, 0, sill+.58, -.345, 47.46, .055, .14, DARK)
            for u in range(-21, 22, 6):
                for j in range(-3, 4):
                    part(self.metal, u + j*.65, sill+.58, -.335,
                         .165 if not j else .055, 1.16, .18, DARK)
                if west and (nz > 0 or nx < 0):
                    part(self.rim, u, sill-.117, .016, 5.06, .055, .065)
        part(self.stone, 0, 16.57, .12, 48.76, .34, .91)
        part(self.wall, 0, 17.03, -.11, 48.08, .62, .34, tint)
        part(self.stone, 0, 17.38, -.1, 48.46, .15, .74)
        if west:
            part(self.rim, 0, 16.37, .46, 48.56, .08, .13)
        if nz:
            part(self.stone, 0, 18.23, -.075, 12.15, 1.54, .26)
            part(self.metal, 0, 19.02, -.075, 12.36, .085, .33, GREY)
            for sign in (-1, 1):
                part(self.metal, 6*sign, 19.12, -.05, .075, 4.12, .075)

    def warehouse(self, cx):
        box(self.wall, cx, -1, 1, 48, 2.72, 48)
        box(self.wall, cx, 4.94, 1, 47.9, .42, 47.86, GREY)
        box(self.wall, cx, 16.24, 1, 47.8, .42, 47.8, GREY)
        for nx, nz in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            self.elevation(cx, nx, nz)
        for x in (cx-23.7, cx+23.7):
            for z in (-22.7, 24.7):
                box(self.stone, x, 8.47, z, .97, 16.6, .97)
        # Metal maintenance stairs serving the west building's two end walls.
        if cx == WEST:
            for x in (cx-22.85, cx+22.85):
                for y in (3.88, 7.48, 11.08, 14.95):
                    box(self.wall, x, y, 25.55, 2.24, .16, 1.32)
                    for dx in (-1.07, 1.07):
                        box(self.metal, x+dx, y+.48, 26.12, .05, .96, .06, DARK)
                    for h in (.49, .96):
                        box(self.metal, x, y+h, 26.12, 2.18, .055, .055, DARK)
                for dx in (-.33, .33):
                    box(self.metal, x+dx, 10.5, 25.31, .07, 15.33, .08, DARK)
                for k in range(48):
                    box(self.metal, x, 3.1+k*.31, 25.31, .63, .04, .055, DARK)

    def guard(self, x, z, y, dx, dz, posts):
        for t in np.linspace(0, 1, posts):
            box(self.metal, x+t*dx, y+.51, z+t*dz, .055, 1.02, .055, GREY)
        for h in (.33, .99):
            box(self.metal, x+dx/2, y+h, z+dz/2, abs(dx)+.065, .067, abs(dz)+.065, GREY)

    def steps(self, x, z, y, end_z, rise, width):
        count = round(rise/.17)
        tread = (end_z-z)/count
        for i in range(count):
            h = (i+1)*rise/count
            box(self.wall, x, y+h-.132, z+(i+.5)*tread, width, .264, abs(tread)+.015)
        for u in (x-width/2, x+width/2):
            for h in (.015, 1.03):
                self.metal.add_tube((u, y+h, z), (u, y+h+rise, end_z), .077 if h < 1 else .045, 6)
            for t in np.linspace(0, 1, 7):
                box(self.metal, u, y+rise*t+.49, z+(end_z-z)*t, .06, 1.08, .06)

    def terraces(self):
        # Western annex: the retained cores carry four staggered balcony slabs.
        for z, h, d in ((-2.1, 17.18, 7.38), (11.5, 12.35, 6.92), (-10.82, 8.75, 1.2)):
            box(self.wall, -50.7, h/2, z, 6.8, h, d)
        decks = ((5.15, -5, 26, -58.44, -51.01, -48.15, 15.7, 23.48),
                 (8.75, -15, 10, -58.84, -57.2, -54.44, -6.32, .31),
                 (12.35, 2, 19.2, -57.17, -57.17, -54.45, 2, 2.97),
                 (17.22, -9.62, 2.9, -56.68, -54.62, -50.65, .84, 2.9))
        for y, z0, z1, outer, sx0, sx1, sz0, sz1 in decks:
            w = -45.4-outer
            # Keep each incoming stairwell open through the landing.
            for x0, x1, a, b in ((outer, sx0, z0, z1), (sx1, -45.4, z0, z1),
                                 (sx0, sx1, z0, sz0), (sx0, sx1, sz1, z1)):
                if x1 > x0 and b > a:
                    box(self.metal, (x0+x1)/2, y-.254, (a+b)/2, x1-x0, .51, b-a)
            box(self.lamp, outer-.025, y-.44, (z0+z1)/2, .055, .085, z1-z0)
            self.guard(outer+.16, z0+.2, y, 0, z1-z0-.4, int((z1-z0)*2.8))
            for z in (z0+.2, z1-.2):
                if sz0 <= z <= sz1:
                    self.guard(sx1, z, y, -45.75-sx1, 0, 9)
                    if sx0 > outer:
                        self.guard(outer+.16, z, y, sx0-outer-.16, 0, 6)
                else:
                    self.guard(outer+.16, z, y, w-.5, 0, 12)
        self.steps(-49.58, 24, .35, 15.7, 4.8, 2.36)
        self.steps(-55.83, .27, 5.15, -6.32, 3.6, 2.4)
        self.steps(-55.84, -3.89, 8.75, 2.87, 3.6, 2.42)
        # Roof access winds inside a cylindrical steel balustrade.
        cx, cz = -52.65, 2.83
        self.metal.add_cylinder(cx, 12.35, cz, .16, .16, 5.68, 12)
        rail = []
        for i in range(29):
            theta = pi*2*i/28
            y = 12.35 + i*4.87/28
            x, z = cos(theta), sin(theta)
            if i:
                box(self.metal, cx+x*.9, y-.09, cz+z*.9, 1.79, .18, .46, GREY, theta)
            box(self.metal, cx+x*1.8, y+.46, cz+z*1.8, .055, 1.03, .055, GREY)
            rail.append((cx+x*1.8, y+.96, cz+z*1.8))
        self.metal.add_polyline_tube(rail, .046, 6, GREY)

    def entrance(self):
        # The 5.4 m L-shaped cafe and entry porch, with a broad north threshold.
        for i in range(3):
            box(self.paving, -23, .108+i*.092, -29.76+i*.36, 34, .12, .41)
        for x, z, dx, dz, width in ((-58.7, -28.4, 1, 0, 60.85), (-58.7, -28.4, 0, 1, 44)):
            box(self.glass, x+dx*width/2, 2.055, z+dz*width/2, dx*width+.1, 3.46, dz*width+.1)
            # The two canopy panels meet at the inner corner of the L.
            inset = 5.4*dz
            box(self.metal, x+dx*width/2+dz*2.44, 3.87, z+dz*(width+inset)/2+dx*2.44,
                dx*width+dz*5.92, .27, dz*(width-inset)+dx*5.92)
            box(self.lamp, x+dx*width/2-dz*.45, 3.71, z+dz*width/2-dx*.45,
                dx*width+dz*.12, .07, dz*width+dx*.12)
            for u in np.linspace(0, width, round(width/2.9)):
                box(self.metal, x+dx*u, 2.1, z+dz*u, .13, 3.51, .13, DARK)
        box(self.glass, 2.15, 2.08, -25.71, .12, 3.5, 5.4)
        box(self.glass, -55.95, 2.08, 15.61, 5.58, 3.5, .12)
        for x in (-35, -21, -7):
            for dx in (-1.5, 0, 1.5):
                box(self.metal, x+dx, 1.7, -28.65, .13, 2.7, .34, GREY)
            box(self.metal, x, 3.04, -28.65, 3.22, .15, .34, GREY)
        for z in (-23.6, -18.1, -12.6, -7.1):
            box(self.stone, -53.7, 4.01, z, .8, 7.41, .8)
        box(self.wall, -49.72, 6, -15.36, 8.6, 4.83, 16.9)
        box(self.wall, -49.72, 6.02, -1.1, 8.54, 4.9, 11.64)

    def roof_sign(self):
        # Original raised single-stroke capitals on the west stair enclosure.
        strokes = {
            "W": ["06 10 23 30 46"], "O": ["01 05 16 36 45 41 30 10 01"],
            "R": ["00 06 36 45 44 33 03", "23 40"], "L": ["06 00 40"],
            "D": ["00 06 26 45 41 20 00"], "S": ["46 16 05 04 13 33 42 41 30 00"],
            "K": ["06 00", "46 03 40"], "I": ["26 20"], "M": ["00 06 23 46 40"],
            "U": ["06 01 10 30 41 46"], "E": ["46 06 00 40", "03 33"]
        }
        for word, h in (("WORLDSKILLS", 22.18), ("MUSEUM", 20.3)):
            for i, letter in enumerate(word):
                for stroke in strokes[letter]:
                    points = [(-42.46, h+int(y)*.225, -16.96+i*.95+int(u)*.16)
                              for u, y in stroke.split()]
                    self.lamp.add_polyline_tube(points, .054, 5)

    def roofs(self):
        # West: a visitor deck, skylight, north stair tower and raked seating.
        box(self.paving, WEST, 16.81, 1, 47.8, .78, 47.7)
        for x in (WEST-23.57, WEST+23.57):
            self.guard(x, -22.42, 17.2, 0, 46.84, 21)
        for z in (-22.42, 24.42):
            self.guard(WEST-23.57, z, 17.2, 47.1, 0, 21)
        box(self.wall, WEST, 17.49, 7, 13.16, .58, 13.16)
        box(self.glass, WEST, 17.87, 7, 12.24, .2, 12.24)
        for t in range(-6, 7, 2):
            box(self.metal, WEST+t, 18.01, 7, .1, .11, 12.26, GREY)
            box(self.metal, WEST, 18, 7+t, 12.26, .09, .1, GREY)
        box(self.metal, -39.87, 20.81, -11.87, 5.09, 7.22, 11.8, GREY)
        box(self.wall, -39.87, 24.51, -11.87, 5.12, .2, 11.86, DARK)
        box(self.metal, -42.45, 18.27, -10, .1, 2.18, 1.42, DARK)
        self.roof_sign()
        for i in range(9):
            h = .48*(i+1)
            box(self.wall, -24.67, 17.2+h/2, -9.13-i*1.1, 23.7, h, 1.1)
        for x in (-36.64, -12.68):
            box(self.metal, x, 19.3, -14, .32, 4.26, 10.58, GREY)
        box(self.metal, -24.67, 19.31, -19.38, 24.23, 4.44, 1.1, GREY)
        # East: exposed joists, long rooflight and plant room.
        for i in range(23):
            box(self.wall, 13.5+2*i, 16.85, 1, .25, .82, 47.74)
        for z in (-17, -11, -5, 1, 7, 13, 19):
            box(self.wall, EAST, 16.85, z, 47.73, .76, .36)
        box(self.glass, EAST, 17.51, -6.55, 35.75, .67, 6.27)
        for i in range(19):
            box(self.metal, 17.65+1.98*i, 17.86, -6.55, .083, .133, 6.58)
        box(self.wall, 51.22, 19.19, -18.36, 6, 5.22, 6.8)
        for i in range(12):
            box(self.metal, 51.22, 17.77+i*.24, -14.89, 4.8, .18, .21, DARK)

    def link(self):
        # Open 9 m gap with a recessed connecting stair and lift shaft.
        for x in (3.92, 10.08):
            box(self.wall, x, 8.55, -14.52, .66, 17.11, .86)
        box(self.glass, 7, 9.02, -13.12, 4.86, 17.8, 4.04)
        for k in range(4):
            y, h = LEVELS[k], LEVELS[k+1]-LEVELS[k]
            box(self.wall, 7, y+h-.16, -7.32, 9.35, .32, 7.62)
            box(self.wall, 7, y+h/2-.12, 2.22, 9.34, .24, 2.76)
            self.guard(2.76, 3.46, y+h/2, 8.48, 0, 6)
            self.steps(4.99, -3.51, y, .84, h/2, 3.41)
            self.steps(9.01, .84, y+h/2, -3.51, h/2, 3.41)
        # The restored water tank spans both roofs on a cross-braced trestle.
        for z in (17.84, 23.54):
            for i in range(5):
                x = -3 + 5*i
                box(self.stone, x, 19.12, z, .36, 4.9, .44)
                if i < 4:
                    for y0, y1 in ((17.36, 21.5), (21.5, 17.36)):
                        self.metal.add_tube((x, y0, z), (x+5, y1, z), .204, 4)
            box(self.stone, 7, 17.35, z, 20.58, .5, .51)
        box(self.wall, 7, 21.74, 20.68, 20.83, .45, 6.64)
        box(self.wall, 7, 23.83, 20.68, 20.37, 3.86, 6.22, (.74, .66, .6))
        for i in range(17):
            box(self.metal, -3.07+i*1.26, 23.89, 23.82, .061, 3.88, .072, GREY)
        box(self.metal, 7, 25.86, 20.68, 20.87, .28, 6.71, GREY)
        box(self.lamp, 7, 21.48, 23.91, 20.54, .079, .082)
        for x in (5.02, 8.98):
            for z in (2.39, 6.35):
                box(self.stone, x, 16.46, z, .24, 16.11, .24)
        for y in (12.35, 16.55, 20.52, 24.5):
            box(self.wall, 7, y, 4.37, 4.23, .26, 4.23)

    def plaza(self):
        box(self.paving, .3, -1.26, -.57, 123, 2.76, 63)
        box(self.paving, -28.2, .19, -6.56, 61.95, .3, 43.7)
        for x in (-42, -28, -16, -2, 16, 30, 42, 56):
            box(self.wall, x, .38, 28.43, 6.95, .59, 1.36, GREY)
            box(self.green, x, .78, 28.43, 6.66, .38, 1.15)
            box(self.metal, x-4.22, 2.78, 29, .117, 5.4, .117, GREY)
            box(self.metal, x-4.22, 5.48, 29, 1.12, .17, .3)
            for dx in (-.41, .41):
                box(self.lamp, x-4.22+dx, 5.31, 29, .28, .19, .29)
        for x in (-57, -49, -41, -31, -25, -17, -12, -2):
            box(self.wall, x, .31, -30.72, 2.43, .53, .87)
            box(self.green, x, .73, -30.72, 2.23, .45, .77)

    def save(self):
        self.plaza()
        self.warehouse(WEST)
        self.warehouse(EAST)
        self.entrance()
        self.terraces()
        self.roofs()
        self.link()
        c, s = cos(QUAY_YAW), sin(QUAY_YAW)
        rotation = np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)), dtype=np.float32)
        materials = [self.glass, self.wall, self.stone, self.paving, self.metal,
                     self.green, self.rim, self.lamp]
        for builder in materials:
            for values in (builder.positions, builder.normals):
                values[:] = [np.concatenate(values) @ rotation.T]
        return write_glb(REGION / "landmarks/worldskills-museum.glb", materials, "WorldSkills Museum")


if __name__ == "__main__":
    print(Warehouses().save())
