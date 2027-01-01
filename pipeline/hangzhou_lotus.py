"""Hangzhou Olympic Stadium. Parametric sections in its surveyed local axes.

The shell and grandstand dimensions are different: the 333 x 285 m envelope
covers the exterior concourse. The northern stands and secondary panel stop
short of the river-facing opening. See the Big Lotus dossier for the exterior,
competition and structural references and the limits of the reconstruction.
"""
import math

import numpy as np
from shapely.geometry import Polygon, box

from gltf_util import MeshBuilder
from build_hangzhou_landmarks import make_soccer_pitch_png, make_running_track_png


NORTH = -math.pi / 2
BAY = math.tau / 28
DECK = 6.2


class Stadium:
    def __init__(self, geo, outline):
        self.geo = geo
        x, z, X, Z = outline.bounds
        self.cx, self.cz = (x + X) / 2, (z + Z) / 2
        self.ring = np.linspace(NORTH, NORTH + math.tau, 169)

    def points(self, rx, rz, y, angles):
        return np.stack([self.cx + rx * np.cos(angles), np.full_like(angles, y),
                         self.cz + rz * np.sin(angles)], axis=-1)

    def strip(self, mat, profile, angles=None, inward=False):
        angles = self.ring if angles is None else angles
        grid = np.array([self.points(*p, angles) for p in profile])
        # Positive angles run clockwise from north on a Y-up plan.
        mat.add_grid_surface(grid, flip_winding=inward, u_scale=len(angles) / 2,
                             v_scale=max(1, math.dist(profile[0], profile[-1]) / 4))

    def track(self):
        # Keep the two original artwork resources. Bend the transverse lane
        # marks around two constant-radius curves and two parallel straights.
        # A rectangle under the stands would leave two bright ends in view.
        geo = self.geo
        track = MeshBuilder('olympic_running_track', base_color_png=make_running_track_png(),
                            metallic=0, roughness=.8)
        turf = MeshBuilder('fifa_soccer_pitch', base_color_png=make_soccer_pitch_png(),
                           metallic=0, roughness=.9)
        apron = MeshBuilder('olympic_track_apron', base_color=(.115, .235, .199, 1),
                            metallic=0, roughness=.92)
        geo.meshes.extend([track, turf, apron])
        x, z = self.cx, self.cz
        end = 42.195
        halves = [np.linspace(0, math.pi, 49), np.linspace(math.pi, math.tau, 49)]

        def capsule(r):
            pts = [self.points(r, r, .36, a) + [0, 0, dz]
                   for a, dz in zip(halves, (end, -end))]
            return np.vstack([*pts, pts[0][0]])

        inner, outer = capsule(36.5), capsule(36.5 + 9 * 1.22)
        track.add_grid_surface([inner, outer], flip_winding=True)
        track.uvs[-1][:, 1] = .25 + .7 * track.uvs[-1][:, 1]
        field = box(x - 34, z - 52.5, x + 34, z + 52.5)
        turf.add_quad((x-34, .36, z-52.5), (x-34, .36, z+52.5),
                      (x+34, .36, z+52.5), (x+34, .36, z-52.5))
        bowl = Polygon(self.points(58, 98, 0, self.ring)[:-1, (0, 2)])
        infield, oval = (Polygon(r[:-1, (0, 2)]) for r in (inner, outer))
        if np.ptp(outer[:, 1]) or not infield.covers(field) or not bowl.covers(oval):
            raise ValueError('Running track must be level and fit between the pitch and stands')
        geo.cap(apron, infield.difference(field), .36)
        geo.cap(apron, bowl.difference(oval), .36)

    def stands(self):
        geo = self.geo
        seats = MeshBuilder('olympic_seating_rows', use_vertex_color=True, metallic=.03, roughness=.85)
        geo.meshes.append(seats)
        # Surveyed envelope and elliptical aperture constrain these profiles.
        # Bands represent groups of seats. Their row count is illustrative.
        tiers = [
            ((58, 98, 1.2), (80, 114, 13.1), 23),
            ((78, 112, 17.1), (92, 122, 24.2), 13),
            ((90, 120, 28.1), (114, 137, 42.7), 23),
        ]
        for level, (front, back, n) in enumerate(tiers):
            # Leave ~40–60 m open in the two upper tiers towards the river.
            gap = .265 if level else 0
            angles = np.linspace(NORTH + gap, NORTH + math.tau - gap, 127 if level else 141)
            a, b = np.array(front), np.array(back)
            rows, colors = [], []
            for i in range(n + 1):
                rx, rz, h = a + (b - a) * i / n
                # Stepped treads face upwards, risers face the infield.
                if i:
                    rows.append(self.points(rx, rz, h - (b[2]-a[2])/n, angles))
                rows.append(self.points(rx, rz, h, angles))
                mosaic = (np.arange(len(angles)) * 29 + i * 17 + level * 5) % 23
                c = np.full((len(angles), 3), (.025, .24, .43))
                c[mosaic < 7] = (.05, .35, .55)
                c[mosaic < 2 + level * 2] = (.49, .045, .225)
                colors.extend([c] * (2 if i else 1))
            seats.add_grid_surface(rows, flip_winding=True, color=np.vstack(colors))
            # Separate the tinted blocks with narrow stair aisles and recessed
            # access portals. Keep the aisle within the seating sweep, following
            # the same riser heights, so it can never rise through the next deck.
            for j in range(3, len(angles)-2, 7):
                center = angles[j]
                stair = []
                for k, row in enumerate(rows):
                    pt = row[j]
                    r, s = (pt[[0, 2]] - [self.cx, self.cz])
                    scale = math.hypot(r, s)
                    tangent = np.array([-s, 0, r]) * (.84/scale)
                    offset = np.array([-r*.085/scale, .095, -s*.085/scale])
                    stair.append([pt-tangent+offset, pt+tangent+offset])
                geo.conc.add_grid_surface(stair, flip_winding=True, v_scale=5)
                if j % 14 == 3:
                    x, y, z = rows[2*(n//3)][j]
                    geo.dark.add_box(x, y+.76, z, 1.85, 2.48, 3.12, center)
                    geo.conc.add_box(x, y+2.08, z, 2.12, .21, 3.64, center)
            rx, rz, h = front
            self.strip(geo.conc, [(rx, rz, .34 if not level else h-1.4),
                                  (rx, rz, h+.20)], angles, True)
            self.strip(geo.dark, [(rx-.06, rz-.06, h-.55), (rx-.06, rz-.06, h-.16)], angles, True)
            if level:
                self.strip(geo.lights, [(rx-.08, rz-.08, h-.54),
                                        (rx-.08, rz-.08, h-.43)], angles, True)
                bx, bz, by = tiers[level-1][1]
                self.strip(geo.dark, [(bx, bz, by), (bx+1, bz+1, h-1.4)], angles, True)
                # Close the exposed ends by the northern viewing portal.
                for column in (0, -1):
                    v = np.array([r[column] for r in rows[::2]])
                    low = v.copy()
                    low[:, 1] = h-1.4
                    geo.conc.add_grid_surface([low, v], flip_winding=column == 0)
            rx, rz, h = back
            self.strip(geo.silver, [(rx, rz, h), (rx, rz, h+.48)], angles, True)
        # Keep the upper concourse in shade beneath the canopy.
        self.strip(geo.dark, [(114, 137, 42.7), (118, 141, 46.3)],
                   np.linspace(NORTH + .265, NORTH + math.tau - .265, 127), True)
        # Recessed steel box for the display visible above the end stand.
        geo.dark.add_box(self.cx, 45.6, self.cz+126, 23, 10.8, .7)
        geo.glassdark.add_box(self.cx, 45.6, self.cz+125.6, 22.2, 10, .15)
        for dx in (-8, 8):
            geo.dark.add_tube((self.cx+dx, 51., self.cz+126),
                              (self.cx+dx, 56.4, self.cz+126), .31, 6)

    def terrace(self):
        """Recess the lower arcade below a projecting granite concourse."""
        geo = self.geo
        for mat, lo, hi, rx, rz in (
            (geo.dark, -3, .10, 132, 155), (geo.glassdark, .10, 5.28, 132, 155),
        ):
            self.strip(mat, [(rx, rz, lo), (rx, rz, hi)])
        gate = np.linspace(NORTH + .25, NORTH + math.tau - .25, 154)
        self.strip(geo.glassdark, [(108, 132, DECK), (108, 132, 14.5)])
        self.strip(geo.dark, [(108, 132, 14.5), (108, 132, 36)], gate)
        for h in (10.1, 14.5, 18.8, 23.1, 27.4, 31.7):
            self.strip(geo.conc, [(109, 133, h-.62), (109, 133, h)], gate if h > 15 else self.ring)
        for angle in self.ring[:-1]:
            x, _, z = self.points(109, 133, 0, angle)
            height = 8.3 if math.sin(angle) < -.97 else 21
            geo.silver.add_box(x, DECK+height/2, z, .25, height, .30, angle)
            x, _, z = self.points(132.2, 155.2, 0, angle)
            geo.silver.add_box(x, 2.65, z, .28, 5.3, .21, angle)
        for angle in self.ring[:-1:3]:
            x, _, z = self.points(143, 166, 0, angle)
            geo.conc.add_box(x, 1.35, z, 1.6, 8.35, .95, angle)
            # Paired braces land underneath the terrace, not in its paving.
            for side in (-1, 1):
                geo.silver.add_tube((x, 2, z), self.points(147, 170, 5.34, angle + .026*side), .24, 5)
        # End the lower shopfronts at real ground level inside the overhang.
        self.strip(geo.plaza, [(131.9, 154.9, .125), (144, 167, .125)], inward=True)
        self.strip(geo.conc, [(144, 167, .125), (145.5, 168.5, -1.85)], inward=True)
        self.strip(geo.conc, [(132, 155, 5.27), (148, 171, 5.27)])
        self.strip(geo.plaza, [(104, 128, DECK), (125, 148, DECK)], inward=True)
        for r0, r1, mat in [(125, 125.45, geo.silver), (125.45, 132, geo.plaza),
                            (132, 132.5, geo.conc), (132.5, 141, geo.plaza),
                            (141, 141.6, geo.silver), (141.6, 148, geo.plaza)]:
            self.strip(mat, [(r0, r0+23, DECK), (r1, r1+23, DECK)], inward=True)

        # Broad access stairs with two landings, split handrails and closed
        # cheeks. There is no parapet across a staircase or hidden full disk.
        count = 168
        flights = {0, 21, 42, 63, 84, 105, 126, 147}
        for j in sorted(flights):
            arc = NORTH + np.arange(j-2, j+3)*math.tau/count
            steps = [(148, 171, DECK), (149, 172, DECK)]
            r, h = 149, DECK
            for k in range(42):
                h = DECK - (k+1) * 7.0/42
                steps.append((r, r+23, h))
                r += 1.28 if k in (13, 27) else .314
                steps.append((r, r+23, h))
            self.strip(geo.plaza, steps, arc, True)
            for ai, angle in enumerate(arc):
                nodes = self.points(149, 172, DECK+.92, angle)
                for t in (0, 7, 14, 21, 28, 35, 42):
                    rr, rz, y = steps[2*t+1]
                    base = self.points(rr, rz, y, angle)
                    rail = base + [0, .92, 0]
                    geo.silver.add_tube(base, rail, .055, 4)
                    if t:
                        geo.silver.add_tube(nodes, rail, .071, 4)
                    nodes = rail
                if ai in (0, len(arc)-1):
                    edge = np.array([self.points(*s, angle) for s in steps[1::2]])
                    low = edge.copy()
                    low[:, 1] = -2.6
                    geo.conc.add_grid_surface([low, edge], flip_winding=ai == 0)
            # Curved edge between this flight and the next, with a recessed
            # light line and a narrow, open guardrail.
            arc = NORTH + np.arange(j+2, j+20)*math.tau/count
            self.strip(geo.conc, [(148, 171, 5.27), (154, 177, 5.27)], arc)
            self.strip(geo.plaza, [(148, 171, DECK), (154, 177, DECK)], arc, True)
            self.strip(geo.silver, [(154, 177, 5.27), (154, 177, DECK+.18)], arc)
            self.strip(geo.warm, [(154.04, 177.04, 5.78), (154.04, 177.04, 5.91)], arc)
            for h in (DECK+.62, DECK+1.13):
                geo.silver.add_polyline_tube(self.points(153.8, 176.8, h, arc), .068, 4)
            for angle in arc:
                geo.silver.add_tube(self.points(153.8, 176.8, DECK, angle),
                                    self.points(153.8, 176.8, DECK+1.16, angle), .064, 4)

    def petals(self):
        geo = self.geo
        # (east radius, north radius, height, half-width as share of a bay).
        # The large blades have pointed feet, a belled shoulder and a rolled
        # lip. Smaller, recessed panels fill the interstices above the truss.
        stations = [
            (119., 142., DECK, .072), (122., 145., 8., .19),
            (126., 149., 11., .34), (130., 153., 14.7, .51),
            (133.7, 156.7, 19., .685), (136.5, 159.6, 24., .82),
            (138.6, 161.9, 29., .92), (139.7, 163.2, 34., .977),
            (140., 164., 39., .995), (139.6, 163.8, 43., .943),
            (138.2, 162.2, 47., .824), (135., 159., 50.7, .733),
            (130., 154., 53.7, .693), (123., 147., 55.4, .724),
            (114., 139., 56.8, .794), (104., 130., 57.25, .847),
            (94., 120., 57.35, .901), (85., 111., 57.1, .952),
            (78., 103.5, 56.55, .987), (73., 98., 55.6, .994),
        ]
        inset = MeshBuilder('mat_metal_anodized_silver', base_color=(.41, .49, .54, 1),
                            metallic=.45, roughness=.46, double_sided=True)
        geo.meshes.append(inset)
        for i in range(28):
            a = NORTH + BAY*(i+.5)
            grid, fill = [], []
            for j, (rx, rz, y, share) in enumerate(stations):
                f = j / (len(stations)-1)
                v = np.linspace(-1, 1, 11)
                # Flare towards the crown and roll the top face down at
                # each seam. Two flanking blades peel apart over the gate.
                opening = .115 * (1-f)**.72
                width = BAY - 2*opening/27
                center = a + opening * (1 - 2*i/27)
                angle = center + v*width*.5*share
                swell = 1 - v*v
                bulge = 2.5*math.sin(math.pi*min(1, f*1.16))*swell
                p = self.points(rx+bulge, rz+bulge, y, angle)
                p[:, 1] += min(2.05, (y-DECK)*.09) * swell * (1 if j < 17 else (20-j)/3)
                grid.append(p)
                if i < 27 and j >= 7:
                    # Match this interstice's two edges. The smallest
                    # cross-section is still non-zero at the crown.
                    angle = center + width*(.5 + np.linspace(-.5, .5, 6)*(1-share+.011))
                    fill.append(self.points(rx-.46, rz-.46, y-.36, angle))
            grid = np.array(grid)
            geo.shell.add_grid_surface(grid, u_scale=5, v_scale=12)
            if fill:
                inset.add_grid_surface(fill, u_scale=3, v_scale=9)
                for k in (2, 4):
                    geo.silver.add_polyline_tube(np.array(fill)[:, k], .079, 4)
                for band in fill[2:-1:2]:
                    geo.silver.add_tube(band[0], band[-1], .085, 4)
            # Paired edge members, cross ties and internal truss diagonals.
            inner = grid.copy()
            inner[:, :, (0, 2)] = (inner[:, :, (0, 2)] - [self.cx, self.cz]) * .992 + [self.cx, self.cz]
            inner[:, :, 1] -= np.linspace(.0, 2.3, len(grid))[:, None]
            for k in (0, -1):
                geo.silver.add_polyline_tube(grid[:, k], .116, 4)
                geo.silver.add_polyline_tube(inner[:, k], .235, 5)
                geo.lights.add_polyline_tube((grid[:10, k]+inner[:10, k])*.5, .058, 4)
            geo.dark.add_polyline_tube(inner[::2, 5], .21, 5)
            for j in range(1, len(inner)-1):
                p, q = inner[j], inner[j+1]
                geo.silver.add_tube(p[-(j%2)], q[-((j+1)%2)], .134, 4)
                if j%2:
                    geo.silver.add_tube(p[0], p[-1], .145, 4)
            geo.silver.add_polyline_tube(grid[-1], .2, 5)
            foot = grid[0, 5]
            geo.silver.add_box(foot[0], DECK+.14, foot[2], 2.1, .28, 2.58, a)
        for h, r, mat in [(55.5, .32, geo.silver), (54.8, .115, geo.lights),
                          (53.6, .34, geo.dark)]:
            mat.add_polyline_tube(self.points(73, 98, h, self.ring), r, 5)

    def build(self):
        self.track()
        self.stands()
        self.terrace()
        self.petals()
        return self.geo.meshes
