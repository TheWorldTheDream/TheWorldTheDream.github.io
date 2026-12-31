"""Build Pudong's Shanghai Tower in local metres. Run with python3 pipeline/build_shanghai_tower.py.

See building/shanghai-tower.json for sources and visual approximations.
Plan coordinates below are complex numbers x + iz (east + i south).
"""
from math import pi

import numpy as np

from gltf_util import MeshBuilder, REPO_ROOT, write_glb

OUTPUT = REPO_ROOT / "asia/china/shanghai/shanghai/pudong/landmarks/shanghai-tower.glb"
# Nine vertical neighbourhoods, with two-storey mechanical bands between them.
ZONES = [0, 34, 104, 178, 252, 330, 408, 475, 548, 580]
FLOORS = [5, 15, 16, 16, 17, 17, 15, 16, 8]  # main structure through level 125
BAYS = 72  # pair adjacent panels from the 144-unit design
UP = np.array([0., 1., 0.])


def profile():
    """Three tangent arc pairs. See Gensler, façade design, figures 3–4."""
    radius, offset = 88.39, 47.565
    theta = np.deg2rad(25.3)
    centre_spacing = offset / (np.cos(theta) - np.sin(theta) / np.sqrt(3))
    corner_r = radius - centre_spacing
    corner_c = 2 * np.sin(theta) * centre_spacing / np.sqrt(3)
    arc = pi / 3 - theta
    u = np.arange(BAYS // 3) / (BAYS // 3)
    s = np.minimum(u, 1 - u) * 2 * (arc * corner_r + theta * radius)
    side = np.where(
        s < arc * corner_r,
        corner_c + corner_r * np.exp(1j * s / corner_r),
        np.exp(1j * pi / 3) * (radius * np.exp(1j * (s - arc * corner_r - theta * radius) / radius) - offset),
    )
    side = np.where(u <= .5, side, np.conj(side) * np.exp(2j * pi / 3))
    ring = np.concatenate([side * np.exp(2j * pi * i / 3) for i in range(3)])
    # The architectural V-strike is recessed, with a projecting edge on each side.
    ring[0] = 42.2
    return ring * np.exp(1j * np.deg2rad(146))


PROFILE = profile()


def section(y, outset=0):
    """Rotate clockwise seen from above. The crown continues beyond the 605 m profile."""
    taper = np.minimum(1., (np.asarray(y) - 43.) / (605. - 43.))
    angle = 2j * pi / 3 * np.clip(np.asarray(y) / 605., 0., 1.)
    return (PROFILE * .5586**taper + outset * PROFILE / abs(PROFILE)) * np.exp(angle)


def xyz(plan, y):
    return np.stack(np.broadcast_arrays(plan.real, y, plan.imag), axis=-1)


def wall(mat, rows, *, tile=4., reverse=False, closed=True):
    """Shared horizontal grid with an unwrapped UV seam. Rows ascend or turn inwards."""
    pts = np.stack([xyz(p, h) for p, h in rows])
    if closed:
        pts = np.concatenate((pts, pts[:, :1]), axis=1)
    w = np.linalg.norm(np.diff(pts[0], axis=0), axis=1).sum()
    h = np.linalg.norm(np.diff(pts[:, 0], axis=0), axis=1).sum()
    mat.add_grid_surface(pts, w / tile, h / tile, flip_winding=reverse)


def roof(mat, p, y):
    """Top fan for convex plans in clockwise order in the XZ plane."""
    verts = xyz(np.r_[p.mean(), p], y)
    j = np.arange(len(p))
    mat.add_mesh(verts, np.stack([j * 0, (j + 1) % len(p) + 1, j + 1], axis=1),
                 uv=verts[:, [0, 2]] / 4)


def ribs(mat, sections, count, width, depth):
    """Sweep folded aluminium fins along the surface, one at each panel joint."""
    for i in range(count):
        grid = []
        for ring, height in sections:
            p = ring[i]
            tangent = ring[(i + 1) % count] - ring[i - 1]
            across = tangent / abs(tangent)
            front = p - 1j * across * depth
            grid.append(xyz(np.array([p - across * width * .5, front - across * width * .4,
                                      front + across * width * .4, p + across * width * .5]),
                            np.broadcast_to(height, (count,))[i]))
        mat.add_grid_surface(np.array(grid), (2 * depth + width) / 4,
                             (grid[-1][0, 1] - grid[0][0, 1]) / 4)


class ShanghaiTower:
    def __init__(self):
        self.glass = MeshBuilder("mat_glass_clear_structural")
        self.skin = MeshBuilder("mat_glass_clear_structural", alpha_mode="BLEND",
                                base_color=(.95, .98, 1., .29))
        self.silver = MeshBuilder("mat_metal_anodized_silver", double_sided=True)
        self.bronze = MeshBuilder("mat_metal_champagne_bronze", double_sided=True)
        self.shadow = MeshBuilder("mat_concrete_architectural", base_color=(.13, .18, .24, 1.))
        self.granite = MeshBuilder("mat_stone_granite_plaza")
        self.green = MeshBuilder("mat_foliage_canopy_lush")
        self.led = MeshBuilder("mat_led_accent_primary", base_color=(.52, .61, .71, 1.),
                               emissive=(.36, .72, 1.))
        self.screen = MeshBuilder("mat_led_accent_secondary", base_color=(.5, .52, .55, 1.),
                                  emissive=(1., .58, .20))
        self.lights = MeshBuilder("shanghai_tower_luminaires", base_color=(.86, .79, .62, 1.),
                                  emissive=(1., .79, .52))

    def ring(self, mat, y, height, outset, lip=False):
        rows = [(section(y, outset), y), (section(y + height, outset), y + height)]
        if lip:
            rows.append((section(y + height, -.08), y + height))
        wall(mat, rows)

    def envelope(self):
        # Structural glass is inset behind the girt flanges and the twisting fins.
        levels = np.linspace(0, 580, 33)
        sections = [(section(y), y) for y in levels]
        wall(self.skin, sections)
        ribs(self.silver, sections, BAYS, .11, .4)
        base = section(0)
        wall(self.granite, [(base, -2.5), (base, .65)])
        roof(self.granite, base, .65)
        # Double V-strike. Lengthwise rails with individual light fittings.
        for i in (-1, 1):
            edge = [(section(y, .25)[i], y) for y in levels]
            rail = [xyz(p, y) for p, y in edge]
            self.silver.add_polyline_tube(rail, .41, segments=5)
            for y in np.arange(7., 580., 4.45):
                a, b = section(y, .73)[i], section(y + 1.16, .73)[i]
                self.led.add_tube(xyz(a, y), xyz(b, y + 1.16), .44, segments=4)

        # Opaque cylindrical inner wall; keep the outer triangular atrium clear.
        circle = np.exp(2j * pi * np.arange(40) / 40)
        for n, (y0, y1, floors) in enumerate(zip(ZONES, ZONES[1:], FLOORS)):
            rr = min(abs(section(y1))) - 1.6
            inner = circle * rr
            wall(self.glass, [(inner, y0), (inner, y1)])
            # Recessed office lights, grouped in short runs on selected floors.
            for j, y in enumerate(np.linspace(y0, y1, floors, endpoint=False)):
                if y < y1 - 10:
                    self.ring(self.silver, y + .3, .28, .46, lip=True)
                    if n <= 2:
                        # Suspended perimeter girt and radial struts across the atrium.
                        for p in section(y + .44, -.22)[::4]:
                            self.silver.add_tube(xyz(p, y + .44), xyz(p / abs(p) * rr, y + .44),
                                                 .135, segments=4)
                    for k in range(0, 40, 10):
                        if (3 * k // 10 + 2 * j + n) % 5 < 2:
                            lit = inner[k:k + 4 + (j % 5)] * (1 + .05 / rr)
                            wall(self.lights, [(lit, y + 2.35), (lit, y + 3.25)], closed=False)
            if n < 8:
                # Refuge floor, shadow slots, and the illuminated sky lobby above.
                self.ring(self.shadow, y1 - 9.4, 9.4, .08)
                for dy in (-9.45, -8., -6.8, -5.7, -4.5, -3.3, -2.1, -1.):
                    self.ring(self.silver, y1 + dy, .22, .34)
                self.ring(self.lights, y1 + .68, .64, .03)
                wall(self.shadow, [(section(y1), y1), (section(y1) * .6, y1)])

    def crown(self):
        # Short wind-power gallery, with exposed vanes behind the vents.
        opening = section(580)
        wall(self.shadow, [(opening * .79, 580), (opening * .79, 589)])
        for y in (580, 583, 586, 589):
            self.ring(self.silver, y, .41, .33, lip=True)
        ribs(self.silver, [(opening, 580), (section(589), 589)], BAYS, .38, .33)
        for p in opening[::2]:
            c = p * .88
            self.silver.add_cylinder(c.real, 580., c.imag, .12, .12, 9, 5)
            for dy in (0, 3, 6):
                # Stylised vertical-axis rotor group.
                span = np.array([-.8, .8])
                wall(self.silver, [(c + span, 580.4 + dy),
                                   (c + 1j * span, 581.7 + dy),
                                   (c - span, 582.9 + dy)], closed=False)
        roof(self.shadow, section(589), 589)
        # A deep open crown, rising round the perimeter to a break at the notch.
        # Both sides of the parapet and its return are visible from the air.
        phase = np.arange(BAYS) / (BAYS - 1)
        rim = 596 + 36 * phase
        inside = section(605) * .89
        top = section(rim)
        # Split the nearly vertical return from the sloped coping. Sharing corner
        # normals here would smooth across a 36 m drop at the end of the spiral.
        wall(self.silver, [(section(589), 589), (top, rim)])
        wall(self.silver, [(top, rim), (inside, rim)], closed=False)
        seam = [-1, 0]
        wall(self.silver, [(top[seam], rim[seam]), (inside[seam], rim[seam])], closed=False)
        wall(self.silver, [(inside, rim), (inside, 589)])
        ribs(self.silver, [(section(589), 589), (top, rim)], BAYS, .22, .28)

        def screen_line(y, projection):
            # Interpolate on each ruled panel, including those crossing the last
            # rotating section. Continuing the helix would bury the LEDs.
            p = section(589) + (top - section(589)) * (y - 589.) / (rim - 589.)
            return p + projection * p / abs(p)

        # Narrow, individually modelled screen strips. Terminate below the inclined cornice.
        for y in np.arange(590., 631., 1.08):
            mask = rim > y + 1.
            if mask.sum() > 1:
                wall(self.screen, [(screen_line(y, .15)[mask], y),
                                   (screen_line(y + .42, .15)[mask], y + .42)], closed=False)
        wall(self.led, [(screen_line(rim - .94, .32), rim - .94), (screen_line(rim, .32), rim)])
        # Roof equipment and the service ring are set down below the sloping veil.
        self.silver.add_cylinder(0, 589., 0, 14., 14., .72, 36, uv_meter_tile=4)
        self.glass.add_cylinder(0, 589.72, 0, 10., 9., 2.3, 32, uv_meter_tile=4)
        for p in 16.5 * np.exp(2j * pi * np.arange(10) / 10):
            self.silver.add_box(p.real, 590.1, p.imag, 3.5, 2.2, 2.6, yaw=np.angle(p))
            self.shadow.add_cylinder(p.real, 591.2, p.imag, .96, .96, .25, 10)

    def podium(self):
        # Approximate footprints in tower-local metres. Round the two wings before
        # lofting the curved retail glass and the folded gold conference centre.
        west = [-106-48j, -85-56j, -40-55j, -4-50j, -31-8j, -58+11j, -106-4j]
        east = [10-51j, 43-45j, 53-27j, 50-16j, 33-14j]
        for footprint, height in [(west, 32), (east, 21)]:
            p = np.asarray(footprint)
            for _ in range(3):
                p = np.column_stack([.8*p + .2*np.roll(p, -1), .2*p + .8*np.roll(p, -1)]).ravel()
            wall(self.granite, [(p, -2.5), (p, .6)])
            wall(self.glass, [(p, .6), (p, height)])
            ribs(self.silver, [(p, .6), (p, height)], len(p), .18, .48)
            brim = p + .44 * (p - p.mean()) / abs(p - p.mean())
            for y in np.arange(6, height, 6.):
                wall(self.silver, [(brim, y), (brim, y + .37), (p, y + .37)])
            roof(self.shadow, p, height)
            wall(self.bronze, [(brim, height - .7), (brim, height + 1.), (p, height + 1.), (p, height)])
            if footprint is west:
                # The gold envelope curls inwards over the roof with an arched cut
                # above the terrace. A planted courtyard sits behind the lip.
                arc = np.exp(-((p.real + 58) / 24)**2)
                sill = 7.2 + 21 * arc
                fold = p + 1.4 * (p - p.mean()) / abs(p - p.mean())
                wall(self.bronze, [(brim, sill), (fold, sill + .55), (fold, 30.),
                                   (p, 33.), (.91*p + .09*p.mean(), 35.),
                                   (.82*p + .18*p.mean(), 35.), (.76*p + .24*p.mean(), 32.)])
                self.green.add_box(-71, 32.35, -27, 28, .7, 18, uv_meter_tile=2.)
                for x in range(-81, -58, 6):
                    self.tree(x, -31, 32.7)
            else:
                self.glass.add_cylinder(34., 21., -32., 6., 5.5, 1.8, 20)
                self.silver.add_cylinder(34., 22.8, -32., 5.65, 5.65, .25, 20)

    def tree(self, x, z, y):
        self.bronze.add_cylinder(x, y, z, .19, .12, 3.4, 6)
        self.green.add_lathe(x, z, [(.22, y + 2), (1.8, y + 2.8), (2.1, y + 4.3),
                                    (1.3, y + 5.45), (.07, y + 5.8)],
                             segments=9, u_scale=6, v_scale=2, flip_winding=False)

    def entrance(self):
        # Recessed glazed vestibule and overhanging illuminated drop-off canopy.
        self.granite.add_box(0, -.86, 43.25, 24, 3.28, 6.5, uv_meter_tile=4)
        for i in range(4):
            self.granite.add_box(0, -.92 - i * .08, 46.7 + i * .36, 24, 3.08 - i * .16, .4)
        self.glass.add_box(0, 3.24, 42.3, 18, 4.92, 4)
        for x in np.arange(-9., 10., 1.5):
            self.silver.add_box(x, 3.24, 44.49, .12, 4.92, .42)
            if -8. < x < 8.:
                self.bronze.add_box(x + .16, 2.2, 44.4, .04, 1.28, .20)
        self.silver.add_box(0, 4.1, 44.49, 18.2, .22, .42)
        self.silver.add_box(0, 5.96, 45.2, 27, .55, 11.2, cap_bottom=True)
        for x in (-10.4, 10.4):
            self.silver.add_cylinder(x, .78, 45., .31, .26, 5, 10)
        for z in (45.7, 47.7, 49.7):
            self.lights.add_box(0, 5.67, z, 24, .08, .22, cap_bottom=True)
        # Ramp and handrails, parallel to the service drive south of the tower.
        for z in (43.5, 45.75):
            self.silver.add_tube((12, 1.78, z), (22, 1., z), .049)
            for x in np.linspace(12, 22, 6):
                self.silver.add_cylinder(x, .78 * (22-x) / 10., z, .042, .042, 1., 5)
        wall(self.granite, [(np.array([12+43.5j, 12+45.75j]), .78),
                            (np.array([22+43.5j, 22+45.75j]), 0)], closed=False, reverse=True)
        for z, reverse in [(45.75, True), (43.5, False)]:
            edge = np.array([12., 22.]) + 1j * z
            wall(self.granite, [(edge, -1.), (edge, [.78, 0])], closed=False, reverse=reverse)
        for x, z in [(-45, 37), (-37, 43), (-29, 46), (-21, 47), (26, 41), (34, 37), (42, 32)]:
            self.granite.add_cylinder(x, -1.7, z, 1.75, 1.75, 2.27, segments=12)
            self.tree(x, z, .57)
            self.silver.add_cylinder(x + 2.3, -.8, z, .11, .08, 5.15, segments=6)
            self.lights.add_cylinder(x + 2.3, 4.35, z, .32, .32, .57, segments=8)
            self.silver.add_cylinder(x + 2.3, 4.92, z, .41, .28, .11, segments=8)

    def build(self):
        self.envelope()
        self.crown()
        self.podium()
        self.entrance()
        return write_glb(OUTPUT, list(vars(self).values()), scene_name="Shanghai Tower")


if __name__ == "__main__":
    print(ShanghaiTower().build())
