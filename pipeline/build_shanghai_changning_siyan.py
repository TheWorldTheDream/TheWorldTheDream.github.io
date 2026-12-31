"""Rebuild Yen Hall, ECUPL. Run with Python and NumPy from the repository root.

Local station coordinates fit the eight corners of OSM way 494666672. The
south gallery is horizontal here. One final rotation aligns it to ENU.
See building/siyan-hall.json for the source photos and estimated dimensions.
"""
from math import atan2, cos, hypot, pi, sin

import numpy as np

from gltf_util import MeshBuilder, REPO_ROOT, write_glb


OUTPUT = REPO_ROOT / "asia/china/shanghai/shanghai/changning/landmarks/siyan-hall.glb"
AZIMUTH = atan2(-12.6, 41.0)
WEST, INNER_W, INNER_E, EAST = -22.60, -12.75, 4.05, 20.28
NORTH_W, NORTH_E, COURT, SOUTH = -30.62, -28.90, 12.10, 24.25
GRADE, EAVE, LOWER = .51, 13.05, 10.48


class Wall:
    """Local u runs to the viewer's right. Positive depth is outwards."""

    def __init__(self, x, z, end_x, end_z):
        self.x, self.z = x, z
        self.w = hypot(end_x-x, end_z-z)
        self.a = atan2(end_z-z, end_x-x)
        self.c, self.s = cos(self.a), sin(self.a)

    def point(self, u, y, d):
        return self.x + self.c*u - self.s*d, y, self.z + self.s*u + self.c*d

    def box(self, mat, u, y, d, width, height, depth):
        mat.add_box(*self.point(u, y, d), width, height, depth, yaw=self.a, cap_bottom=True)

    def band(self, mat, y, h, depth, d=0):
        self.box(mat, self.w/2, y, d, self.w, h, depth)

    def vault(self, hall, center, radius, spring, rise, top, depth=.57):
        """Continuous open soffit, raised archivolt, and masonry above the arch."""
        t = np.linspace(-pi/2, pi/2, 13)
        xx = center + radius*np.sin(t)
        yy = spring + rise*np.cos(t)

        def strip(material, y0, d0, y1, d1):
            grid = [[self.point(x, h, d) for x, h in zip(xx, row)] for row, d in ((y0, d0), (y1, d1))]
            material.add_grid_surface(grid, radius/2, .14, flip_winding=True)

        cap = np.full_like(t, top)
        strip(hall.red, yy, -.5*depth, yy, .5*depth+.065)
        strip(hall.red, yy, .5*depth+.065, yy+.24, .5*depth+.065)
        strip(hall.red, yy+.24, .5*depth+.065, yy+.24, .5*depth)
        strip(hall.wall, yy+.24, .5*depth, cap, .5*depth)
        strip(hall.wall, cap, -.5*depth, yy, -.5*depth)

    def lattice(self, hall, u, y, width):
        # Two crossing runs of ceramic slats, clipped to each balustrade panel.
        h = .79
        for sign in (-1, 1):
            for offset in np.arange(-h, width, .35):
                a, b = max(.0, -offset), min(h, width-offset)
                if b-a < .04:
                    continue
                pts = []
                for t, delta in [(a, -.035), (a, .035), (b, .035), (b, -.035)]:
                    pts.append(self.point(u-width/2+offset+t+delta, y+(t if sign > 0 else h-t),
                                          .025*sign))
                hall.ivory.add_quad(*pts)
        self.box(hall.wood, u, y+h+.04, .0, width+.09, .09, .17)
        self.box(hall.red, u, y-.045, .0, width+.09, .12, .26)

    def gallery(self, hall, bays, height=EAVE, floors=3):
        """Walkable shaded gallery with open arches and cross-pattern railings."""
        step = (height-GRADE)/floors
        pitch = self.w/bays
        pier = .23*pitch
        for i in range(bays+1):
            u = i*pitch
            self.box(hall.wall, u, (height+GRADE)/2, 0, pier, height-GRADE, .57)
            for j in range(floors):
                base = GRADE+j*step
                spring = base+step-1.51
                self.box(hall.red, u, spring-.06, 0, pier+.22, .16, .76)
                self.box(hall.red, u, spring-.23, 0, pier+.09, .10, .66)
                self.box(hall.red, u, base+.98, 0, pier+.015, .085, .59)
                self.box(hall.plinth, u, base+.1, 0, pier+.075, .2, .67)
        for j in range(floors):
            base, top = GRADE+j*step, GRADE+(j+1)*step
            self.band(hall.plinth, top-.095, .19, 2.98, -1.23)
            self.band(hall.red, top-.08, .17, .80)
            self.band(hall.red, top-.26, .085, .69)
            for i in range(bays):
                u = (i+.5)*pitch
                self.vault(hall, u, (pitch-pier)/2, top-1.51, .96, top-.18)
                if j:
                    self.lattice(hall, u, base+.11, pitch-pier)
                self.box(hall.lamps, u, top-.28, -1.33, .39, .12, .24)
        # Recessed doors and transoms line the inside wall of the arcade.
        self.windows(hall, bays, height, floors, setback=-2.28, gallery=True)

    def windows(self, hall, bays, height=EAVE, floors=3, setback=0, gallery=False):
        pitch = self.w/bays
        step = (height-GRADE)/floors
        depth = setback-.40
        self.band(hall.glass, (GRADE+height)/2, height-GRADE, .08, depth)
        for i in range(bays+1):
            # Terminate the wall behind the return instead of extruding its
            # last pier through the neighbouring exterior elevation.
            left = max(0, (i-.24)*pitch)
            right = min(self.w, (i+.24)*pitch)
            self.box(hall.wall, (left+right)/2, (height+GRADE)/2, setback-.13,
                     right-left, height-GRADE, .54)
        for j in range(floors):
            bottom, top = GRADE+j*step, GRADE+(j+1)*step
            if not gallery:
                self.band(hall.red, top-.16, .22, .8, -.09)
                self.band(hall.red, bottom+.81, .09, .75, -.10)
            self.band(hall.wall, top-.42, .84, .52, setback-.14)
            for i in range(bays):
                u = (i+.5)*pitch
                door = gallery and i%3 == 1
                sill = bottom+(.06 if door else .91)
                if not door:
                    self.box(hall.wall, u, bottom+.45, setback-.135, pitch*.53, .92, .51)
                self.box(hall.red, u, sill, setback-.10, pitch*.56, .11, .68)
                self.box(hall.wood, u, (top-.8+sill)/2, depth+.077, .086, top-.8-sill, .14)
                self.box(hall.wood, u, top-1.44, depth+.078, pitch*.53, .082, .16)

    def auditorium(self, hall):
        # The former assembly room has tall round-headed openings, with
        # masonry buttresses continuing down past the smaller lower windows.
        pitch = self.w/15
        for j in range(16):
            u = pitch*j
            self.box(hall.red, u, (LOWER+GRADE)/2, -.16, pitch*.35, LOWER-GRADE, .85)
            for y in (1.22, 3.45, 4.58, 8.24):
                self.box(hall.red, u, y, -.07, pitch*.43, .18, .98)
        self.band(hall.red, 4.64, .27, 1.04, -.12)
        self.band(hall.red, 4.86, .11, .94, -.10)
        self.band(hall.red, LOWER-.1, .20, .98, -.15)
        self.band(hall.glass, (LOWER+GRADE)/2, LOWER-GRADE, .15, -.62)
        for j in range(15):
            u = (j+.5)*pitch
            self.box(hall.wall, u, 1.01, -.24, pitch*.66, 1.01, .66)
            self.box(hall.wall, u, 4.09, -.24, pitch*.66, .98, .66)
            self.box(hall.wall, u, 5.23, -.24, pitch*.66, .89, .66)
            self.vault(hall, u, pitch*.325, 8.35, 1.39, LOWER-.15, .65)
            for s in (-1, 1):
                self.box(hall.red, u+s*pitch*.298, 6.99, .10, .21, 2.86, .53)
                self.box(hall.wood, u+s*.37, 7.45, -.48, .059, 3.78, .15)
            for y in (1.5, 3.05, 5.65, 8.35):
                self.box(hall.wood, u, y, -.46, pitch*.66, .09, .17)
            self.box(hall.wood, u, 2.57, -.48, .07, 2.18, .17)


class YenHall:
    def __init__(self):
        self.wall = MeshBuilder("mat_concrete_architectural")
        self.red = MeshBuilder("mat_stone_travertine_warm", base_color=(.94, .37, .19, 1))
        self.plinth = MeshBuilder("mat_stone_granite_plaza", base_color=(.70, .69, .64, 1))
        self.glass = MeshBuilder("mat_glass_clear_structural", emissive=(.32, .23, .15))
        self.wood = MeshBuilder("mat_metal_champagne_bronze", base_color=(.22, .07, .06, 1), metallic=.18)
        self.ivory = MeshBuilder("yen_ceramic_lattice", base_color=(.86, .84, .73, 1), double_sided=True)
        self.roof = MeshBuilder("mat_roof_clay_tile_jiangnan")
        self.green = MeshBuilder("mat_foliage_canopy_lush")
        self.lamps = MeshBuilder("mat_led_accent_secondary", base_color=(1, .89, .68, 1),
                                 emissive=(1, .71, .38))

    def hip(self, x0, x1, z0, z1, eave, ridge, lengthwise=False):
        # The current roofs have low straight eaves and pale ridge caps.
        cx, cz = (x0+x1)/2, (z0+z1)/2
        a, b, c, d = [(x, eave, z) for x, z in ((x0,z1),(x1,z1),(x1,z0),(x0,z0))]
        if lengthwise:
            a, b, c, d = b, c, d, a
        width, depth = hypot(b[0]-a[0], b[2]-a[2]), hypot(c[0]-b[0], c[2]-b[2])
        inset = min(width*.32, depth*.41)
        p, q = [(cx, ridge, cz-i) if lengthwise else (cx+i, ridge, cz)
                for i in (inset-width/2, width/2-inset)]
        for u, v, h, k in ((a,b,p,q), (c,d,q,p)):
            self.roof.add_quad(u, v, k, h, (0, depth/4), (width/2.4, depth/4),
                               ((width-inset)/2.4, 0), (inset/2.4, 0))
        for u, v, h in ((b,c,q),(d,a,p)):
            self.roof.add_mesh([u, v, h], [0, 1, 2], uv=[(0, depth/4),(depth/2.4, depth/4),(depth/4.8, 0)])
        for u, v in [(a,p), (b,q), (c,q), (d,p), (p,q)]:
            self.plinth.add_tube(u, v, .12, 8)
        self.wood.add_box(cx, eave-.09, cz, x1-x0, .18, z1-z0, cap_bottom=True)
        self.wall.add_box(cx, eave-.225, cz, x1-x0-.15, .10, z1-z0-.15, cap_bottom=True)

    def garden(self):
        # Stone treads and clipped planting sit inside the entrance forecourt.
        entrance = WEST+(INNER_E-WEST)*4.5/7
        for i in range(4):
            self.plinth.add_box(entrance, .07+i*.06, SOUTH+.7+(3-i)*.32,
                                3.22, .28+.12*i, .92, cap_bottom=True)
        for x, width in ((-14.8, 12.4), (7.6, 17.6)):
            self.plinth.add_box(x, .02, SOUTH+1.27, width, .49, 1.50)
            self.green.add_box(x, .55, SOUTH+1.27, width-.14, .68, 1.37)
        for x in (entrance-2.3, entrance+2.3):
            z = SOUTH+1.85
            self.wood.add_cylinder(x, -.15, z, .125, .07, 2.89, segments=8)
            self.lamps.add_cylinder(x, 2.73, z, .15, .23, .45, segments=8, smooth=False)
            self.wood.add_cylinder(x, 3.18, z, .31, .03, .23, segments=8)
        # Trees seen in the campus aerial views rise above the internal walks.
        for x, z, h in [(-6,-22,13.2), (-2,-15,15.9), (-7,-9,15.1), (-3,-2,14.1), (-6,5,16.3)]:
            self.plinth.add_cylinder(x, -.2, z, 1.62, 1.62, .49, segments=12)
            self.green.add_cylinder(x, .27, z, 1.42, 1.33, .48, segments=12)
            self.wood.add_cylinder(x, .3, z, .28, .10, h*.65, segments=9)
            self.green.add_lathe(x, z, [(1.15,h*.33),(2.62,h*.46),(2.83,h*.59),
                                        (1.91,h*.80),(.88,h*.94),(.04,h)], segments=13,
                                 ellip_z=1.25, flip_winding=False)

    def build(self):
        # Keep the entire U-shaped court open to the north.
        for left, right, back, front, y in [
            (WEST-.44, EAST+.44, COURT-.13, SOUTH+.47, GRADE),
            (WEST-.11, INNER_W+.46, NORTH_W-.21, COURT, GRADE-.01),
            (INNER_E-.47, EAST+.15, NORTH_E-.12, COURT, GRADE-.015)
        ]:
            self.plinth.add_box((left+right)/2, (y-2.5)/2, (back+front)/2,
                                right-left, y+2.5, front-back, cap_bottom=True)
        Wall(WEST, SOUTH, INNER_E, SOUTH).gallery(self, 7)
        Wall(INNER_E, SOUTH, EAST, SOUTH).gallery(self, 4, LOWER, 2)
        Wall(EAST, SOUTH, EAST, NORTH_E).auditorium(self)
        Wall(EAST, NORTH_E, INNER_E, NORTH_E).windows(self, 6, LOWER, 2)
        Wall(INNER_E, NORTH_E, INNER_E, COURT).windows(self, 12, LOWER, 2)
        Wall(INNER_E, COURT, INNER_W, COURT).windows(self, 6)
        Wall(INNER_W, COURT, INNER_W, NORTH_W).gallery(self, 11)
        Wall(INNER_W, NORTH_W, WEST, NORTH_W).windows(self, 3)
        Wall(WEST, NORTH_W, WEST, SOUTH).windows(self, 17)
        # Side wall above the step down to the eastern assembly hall.
        self.wall.add_box(INNER_E, 11.57, 18.13, .48, 3.13, 12.18)
        self.hip(WEST-.68, INNER_E+.58, COURT-.64, SOUTH+.68, 13.21, 16.68)
        self.hip(WEST-.66, INNER_W+.69, NORTH_W-.72, 18.3, 13.2, 16.24, True)
        self.hip(INNER_E-.74, EAST+.75, NORTH_E-.68, SOUTH-.58, 10.65, 14.61, True)
        # Short arcaded parapet along the lower southern roof.
        edge = Wall(INNER_E, SOUTH, EAST, SOUTH)
        edge.band(self.red, LOWER+.12, .24, .55)
        edge.band(self.red, LOWER+1.04, .17, .54)
        for i in range(21):
            edge.box(self.red, i*edge.w/20, LOWER+.58, .02, .48 if i%5 == 0 else .21, .82, .43)
            if i < 20:
                edge.vault(self, (i+.5)*edge.w/20, .30, LOWER+.65, .19, LOWER+1.10, .32)
        self.garden()

        c, s = cos(AZIMUTH), sin(AZIMUTH)
        rotation = np.array([[c,0,s],[0,1,0],[-s,0,c]], dtype=np.float32)
        slots = list(vars(self).values())
        for mat in slots:
            arrays = mat.build_arrays()
            mat.positions = [arrays["pos"] @ rotation]
            mat.normals = [arrays["nor"] @ rotation]
        return write_glb(OUTPUT, slots, scene_name="Yen Hall")


if __name__ == "__main__":
    print(YenHall().build())
