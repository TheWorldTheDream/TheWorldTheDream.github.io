"""EFC level-2 portico, curved crossing, west end and eastern retail streets.

Separate the built volumes of OSM relation 20827685 from its open forecourts
and the two carriageways. Plan is on the common EFC site grid. The mapped
apartment slabs keep their individual footprints.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from .efc import PLAN, T7_PLAN, Building, Face, place, rotation
from .geometry import V, lin, xyz, lift, at, cumulative, rounded_rect, catmull, unit, UP

# Offsets from the same OSM rectangles used by the building layer.
BLOCKS = {'T1': (50.06, 22.813), 'T3': (55.985, 26.16), 'T4': (35.679, 55.147),
          'T5': (43.191, 29.125), 'T8': (24.071, 65.597)}


def holes():
    for name in ('T6', 'T2', 'T7', *BLOCKS):
        if name in BLOCKS:
            w, d = BLOCKS[name]
            ring = V(sh.box(-w/2, -d/2, w/2, d/2).exterior.coords)
        else:
            ring = T7_PLAN if name == 'T7' else PLAN
        yield Polygon(place(name, ring)).buffer(.06, join_style='mitre')


COLUMNS = V([-14.2, -4., 6.2, 16.4, 26.5, 55.6, 65.85])


def portico(a):
    # The through-road is entirely below this deck, with no opaque
    # plinth or dropped lift core across either lane.
    x = COLUMNS
    a['cast'].box(25., 5.96, 35.4, 86.27, 1.07, 31.4)
    a['rail'].box(25., 6.58, 35.4, 86.45, .26, 31.74)
    a['skin'].box(25., 15.29, 39.75, 86.41, .75, 42.9)
    a['rail'].box(25., 14.96, 39.75, 86.61, .26, 43.08)
    a['rib'].box(25., 15.68, 39.75, 86.41, .12, 42.69)
    a['cast'].box(25., 5.35, lin(20.34, 50.38, 16), 86., .29, .4)
    for z in (20.75, 49., 59.93):
        outer = z > 56
        a['skin'].box(x, 6.33, z, 1.06, 17.66, 1.06)
        a['pearl'].box(x, 7.46, z+.53, .85, 14.65, .052)
        a['post'].box(x, .46, z, 1.18, .6, 1.18)
        a['rib'].box(25., 14.51, z, 86.21, .68, 1.027)
        if outer:
            continue
        a['foyer'].box(25., 10.69, z, 86.2, 8.43, .15)
        a['post'].box(lin(-17.9, 67.9, 57), 10.75, z, .097, 8.55, .37)
        a['rib'].box(25., V([7.37, 10.16, 13.81]), z, 86.15, .092, .4)
        a['light'].box(25., 14.14, z+.4, 86.07, .095, .13)
    # Transverse roof outriggers, underside lighting and a shallow edge.
    a['skin'].box(lin(-17., 67., 29), 14.51, 55.19, .271, .78, 12.06)
    a['pearl'].box(25., 15.23, 61.27, 86.56, .54, .19)
    a['light'].box(lin(-15., 65., 13), 14.81, 54.31, .25, .091, 8.86)
    a['sky'].box(23., 15.83, 36., 57., .22, 16.)
    a['rib'].box(lin(-5.5, 51.5, 20), 15.99, 36., .132, .19, 16.29)
    a['post'].box(23., 16., lin(28., 44., 7), 57.29, .18, .151)
    # West stair to the public gallery and the three free-standing letters.
    t = np.arange(34)/33
    a['cast'].box(9., .15+3.23*t, 62.77-11.6*t, 5., .76+6.45*t, .37)
    for s in (-1, 1):
        x = 9.+s*2.59
        a['glass'].panels(xyz(x, .3, 62.9), xyz(x, 6.68, 51.17),
                          xyz(x, 7.81, 51.17), xyz(x, 1.43, 62.9))
        a['rib'].beams(xyz(x, 1.43, 62.9), xyz(x, 7.81, 51.17), .082, 6)
    a['paving'].box(-.6, -.87, 61.98, 11.61, 2.34, 1.92)
    for j in range(3):
        x = -4.2+j*3.59
        a['pearl'].box(x-1.26, 1.8, 62.3, .58, 3., .63)
        for k in (-1, 0, 1):
            if (j == 1 and k == -1) or (j == 2 and k == 0):
                continue
            a['pearl'].box(x+.23, 1.8+1.2*k, 62.3, 2.49, .54, .63)
    # Wide plaza slabs stop clear of the active road on both sides.
    for l, r, z in ((-91., 27., 65.), (55., 140., 66.7)):
        a['paving'].box((l+r)*.5, -1.27, z, r-l, 2.72, 12.8)
        a['cast'].box(lin(l+.55, r-.55, 20), .099, z, .048, .036, 12.68)


def back_gallery(a):
    """Bowed northern walkway seen from the park, with glazed side truss."""
    path = catmull([[-22., 11.2], [-4., 13.9], [18., 12.85], [37., 9.4], [53., 2.4],
                    [63., -8.], [70., -23.], [73., -37.]], 6)
    n = unit(np.gradient(path, axis=0))[:, ::-1]*[-1, 1]
    inner, outer = path+8*n, path-7*n
    ring = Polygon(np.vstack([inner, outer[::-1]]))
    a['post'].slab(ring, 5.72, 6.63)
    a['rib'].slab(ring, 12.1, 12.42)
    a['glass'].slab(ring, 12.42, 12.53, bottom=False)
    for p in [inner, outer]:
        a['foyer'].wall(p, 6.52, 12.12)
        a['smoke'].wall(p, 12.52, 13.8)
        a['rail'].tube(lift(p, 13.83), .074, axis=UP)
        a['light'].tube(lift(p, 5.7), .082, axis=UP)
        line = at(p, lin(0, cumulative(p)[-1], 64))
        a['post'].beams(lift(line, 6.5), lift(line, 13.82), .096)
        q = at(p, lin(0, cumulative(p)[-1], 14))
        a['skin'].tube(lift(q, np.where(np.arange(len(q))%2, 6.75, 11.91)), .24, axis=UP)
    a['rib'].beams(lift(inner[::2], 12.55), lift(outer[::2], 12.55), .146)
    for p in [inner, outer]:
        piers = p[[2, 11, 26, 36, 40]]
        a['cast'].beams(lift(piers, -2.54), lift(piers, 5.85), .78, 12)
    # Visible stair on the western approach. Its low end is well outside
    # the road and the glazing follows the actual rise of the steps.
    t = np.arange(33)/32.
    a['cast'].box(3.-13.1*t, .35+2.97*t, 3.52, .426, .74+5.94*t, 3.74)
    for z in (1.6, 5.45):
        a['post'].beams(xyz(3.15, 1.64, z), xyz(-10.15, 7.68, z), .109)
        a['glass'].panels(xyz(3.15, .52, z), xyz(-10.15, 6.56, z),
                          xyz(-10.15, 7.68, z), xyz(3.15, 1.64, z))

def arcade(a, ring, lo, hi, pitch, finish='post', radius=.124):
    u = at(ring, np.arange(0., cumulative(ring)[-1]-.2, pitch))
    a[finish].beams(lift(u, lo), lift(u, hi), radius)


def canopy(a, polygon, silver=False, top=15.1):
    """Base is split by shop windows. Upper façade follows the plan tangent."""
    a['paving'].slab(polygon, -2.72, .34)
    a['post'].slab(polygon, 5.84, 6.32)
    a['rib'].slab(polygon, top-.62, top)
    p = V(polygon.exterior.coords)
    a['foyer'].wall(p, .29, 5.93)
    a['glass'].wall(p, 6.31, top-.49)
    arcade(a, p, .25, 5.95, 1.7, radius=.094)
    arcade(a, p, 6.27, top-.43, 1.61, 'skin' if silver else 'rib', .106)
    a['rail'].tube(lift(p, top*.7), .158, axis=UP)
    a['light'].tube(lift(p, 5.72), .081, axis=UP)
    for hole in polygon.interiors:
        r = V(hole.coords)
        a['shade'].wall(r, .32, top-.46)
    # Raised glass safety railing.
    a['smoke'].wall(p, top, top+1.17)
    a['skin'].tube(lift(p, top+1.2), .067, axis=UP)


def northwest(a):
    """Street shops and the double-height fluted veil along T8.

    The northern bay bows out twice. The first row of glass is set back
    from the upper arcade, leaving a covered pavement on the corner.
    """
    # Exterior edge of way 1449306779, excluding way 1527147976. Both
    # ends of the spline return to the long straight west side of T8.
    contour = catmull([[-128.96, -109.82], [-140.87, -108.65], [-149.52, -110.05],
                       [-160.42, -110.82], [-172.53, -109.54], [-179.05, -106.01],
                       [-182.41, -97.19], [-181.14, -86.19], [-182.06, -77.64],
                       [-182.04, -64.83], [-178.82, -53.83], [-170.7, -45.65],
                       [-156.44, -43.54], [-141.03, -44.43], [-127.58, -45.11]], 8)
    curve = contour[::-1].copy()
    roof = Polygon(curve)
    ground = roof.buffer(-2.68, quad_segs=6)
    p = V(ground.exterior.coords)
    a['paving'].slab(roof, -2.73, .21)
    a['foyer'].wall(p, .17, 5.84)
    arcade(a, p, .19, 5.81, 1.58, 'post', .084)
    a['rail'].tube(lift(p, 4.26), .097, axis=UP)
    a['rib'].tube(lift(p, .32), .125, axis=UP)
    # Glazed shop entries set into the two long, nearly straight bays.
    # Follow the tangent of the lower wall independently of the upper fins.
    for x, z in [(-147., -108.), (-181., -74.), (-168., -47.)]:
        dist = ground.exterior.project(sh.Point(x,z))
        r = at(p, dist+lin(-2.66, 2.66, 5))
        v = unit(np.gradient(r, axis=0))
        norm = v[:, ::-1]*[-1, 1]
        face = r+norm*.29
        a['smoke'].wall(face, .28, 3.87)
        a['sand'].beams(lift(face, .27), lift(face, 3.92), .081)
        a['rib'].tube(lift(face, 3.83), .143, axis=UP)
        a['light'].tube(lift(r+norm*.51, 3.81), .055, axis=UP)
        mid = r[2]+norm[2]*.44
        for q in (mid-v[2]*.17, mid+v[2]*.17):
            a['sand'].beams(lift(q, 1.08), lift(q, 2.37), .047, 6)
    a['skin'].slab(roof, 5.77, 6.14)
    a['glass'].wall(V(roof.exterior.coords), 6.07, 18.11)
    a['rib'].slab(roof, 17.9, 18.53)
    a['skin'].wall(curve, 18.51, 19.79)
    a['pearl'].tube(lift(curve, 19.79), .126, axis=UP)
    a['light'].tube(lift(curve, 5.94), .086, axis=UP)
    # Each fin projects at right angles to the glazing. The short blue
    # lights form a band part way up the wave, with the roofline unlit.
    s = np.arange(.91, cumulative(curve)[-1]-.87, .81)
    centres = at(curve, s)
    u = unit(np.gradient(centres, axis=0))
    n = u[:, ::-1]*[1, -1]
    root, tip = centres-.03*n, centres+.72*n
    flank = np.stack([root, tip], axis=1)
    a['skin'].surface(np.stack([lift(flank, 6.04), lift(flank, 19.84)], axis=1))
    a['pearl'].beams(lift(tip, 6.02), lift(tip, 19.81), .151)
    bulge = 2.8+1.04*np.cos(s*.108)+.54*np.sin(s*.169)
    light = tip+.124*n
    a['blue'].beams(lift(light, 12.26-bulge), lift(light, 12.26+bulge), .16)
    # Recess for the corner media display. Blank reflective face, no ads.
    idx = np.argmin(np.linalg.norm(centres-[-180., -104.], axis=1))
    section = slice(idx-8, idx+9)
    panel = centres[section]+n[section]*1.18
    a['rail'].wall(panel, 8.18, 15.82)
    a['smoke'].wall(panel+n[section]*.047, 8.41, 15.61)
    for height in (8.22, 15.8):
        a['skin'].tube(lift(panel, height), .137, axis=UP)
    for end in [panel[0],panel[-1]]:
        a['rib'].beams(lift(end, 8.21), lift(end, 15.81), .148)
    for y in (6.25, 11.72, 16.77):
        a['post'].tube(lift(curve, y), .111, axis=UP)
    for q in centres[5:-2:10]:
        a['sand'].beams(lift(q, .15), lift(q, 5.8), .291, 8)
    # Recessed service court behind the flutes, open at the top.
    plant = rounded_rect(12.6, 8.04, .73, 3, -155., -79.3)
    a['rail'].slab(plant, 18.5, 19.22)
    for distance in [0., .27]:
        a['rib'].wall(rounded_rect(12.6-distance, 8.04-distance, .68, 3, -155., -79.3),
                      18.9, 21.49)
    a['skin'].tube(lift(rounded_rect(12.46, 7.9, .68, 3, -155., -79.3), 21.41), .143, axis=UP)
    a['post'].box(lin(-165.53, -144.39, 17), 19.62, -79.3, .53, .79, 12.)


def west(a):
    # Curved western projection in the photographs. The glass strip below
    # the broad white nose steps in at the lowest storefront.
    ring = rounded_rect(47.92, 18.35, 17.83, 14, -126.23, 36.12)
    canopy(a, Polygon(ring), silver=True, top=15.87)
    a['skin'].slab(rounded_rect(48.46, 18.87, 17.98, 16, -126.23, 36.12), 10.43, 10.96)
    a['pearl'].slab(rounded_rect(50.8, 19.21, 18.91, 16, -128.4, 36.12), 10.91, 11.46)
    outer = rounded_rect(50.63, 19.07, 18.81, 16, -128.4, 36.12)
    a['sky'].wall(outer, 11.4, 16.85)
    a['skin'].slab(outer, 16.85, 17.14)
    a['light'].tube(lift(outer, 11.49), .091, axis=UP)
    arcade(a, ring, 6.27, 10.48, 1.21, 'pearl', .354)
    # Tall, well spaced vertical blades on the convex corner.
    f = at(outer, np.arange(.3, cumulative(outer)[-1], .93))
    edge = unit(np.roll(f, -1, axis=0)-np.roll(f, 1, axis=0))
    out = edge[:, ::-1]*[1, -1]
    path = np.stack([f-.14*out, f+.5*out], axis=1)
    a['pearl'].surface(np.stack([lift(path, 11.45), lift(path, 16.9)], axis=1))
    a['pearl'].beams(lift(path[:, 1], 11.4), lift(path[:, 1], 16.9), .17)
    for c in [-148, -100.5]:
        p = rounded_rect(9.14, 6.61, 2.41, 4, c, 35.)
        a['rib'].slab(p, 17.08, 17.97)
        a['rail'].box(lin(c-6.86, c+6.86, 8), 18.16, 35., .72, .73, 8.94)

    northwest(a)
    # Low connector running back to the front of T6.
    link = Polygon([[-178., -9.], [-174., -10.], [-83., -11.5], [-47., -11.5],
                    [-33., -9.], [-17., -5.], [-13., 17.1], [-73., 19.],
                    [-76., 36.], [-106., 34.], [-108., 12.], [-173., 17.]])
    core = link.difference(sh.union_all([*holes(), Polygon(ring).buffer(.06)]))
    for chunk in sh.get_parts(core):
        if chunk.area < 6:
            continue
        canopy(a, chunk, top=10.68)


# The oblique storefront (way 1527147973) is a child of the commercial
# relation. Keep one ground volume, including where it touches the arcade.
PAVILION = rounded_rect(22.8, 12.18, 2.33, 9)
FRONT_AXIS = rotation(-4.31)
ORIGIN = xyz(176.38, 0., 53.36)


def shopfront(a):
    """Build on its own rotated frontage before adding the rest of the mall."""
    assert not a.layers
    a['paving'].slab(PAVILION, -2.63, .37)
    a['glass'].wall(PAVILION, .32, 1.87)
    a['glass'].wall(PAVILION, 4.91, 6.67)
    a['foyer'].wall(PAVILION, 1.87, 4.91)
    arcade(a, PAVILION, .29, 6.74, 1.42, 'post', .079)
    for y in [1.82, 4.89, 6.57]:
        a['rail'].tube(lift(PAVILION, y), .096, axis=UP)
    for s in (-1, 1):
        f = Face(a, True, s, 22.8)
        f.bar('post', 0., 4.06, .41, 8., .22, 1.24)
        f.bar('sand', lin(-3.9, 3.9, 6), 2.19, .18, .125, 3.71, .232)
        f.bar('smoke', 0., 2.2, .063, 7.8, 3.61, .113)
        f.bar('light', 0., 4., 1.009, 7.98, .102, .081)
    # Aluminium folds alternate a broad panel and a narrow return. A second
    # metal lip follows the outside corner without crossing the shop glazing.
    inner = rounded_rect(23.85, 13.25, 3.42, 11)
    outer = rounded_rect(24.73, 14.13, 4.3, 11)
    a['rib'].slab(outer, 6.61, 6.94)
    a['rail'].wall(inner, 6.92, 17.47)
    a['skin'].slab(outer, 17.43, 17.78)
    a['light'].tube(lift(outer, 6.79), .082, axis=UP)
    count = 128
    phase = np.arange(count+1)/count
    p = at(inner, phase*cumulative(inner)[-1])
    q = at(outer, phase*cumulative(outer)[-1])
    folds = np.stack([p[:-1], q[1:], p[1:]], axis=1)
    a['pearl'].surface(np.stack([lift(folds, 6.89), lift(folds, 17.54)], axis=1))
    a['sand'].beams(lift(q[:-1], 6.9), lift(q[:-1], 17.5), .039)
    for y in [7., 12.14, 17.37]:
        a['skin'].tube(lift(q, y), .165, axis=UP)
    # Recess the light strips between the pleats. The fabricator's corner
    # photograph shows a pink/blue wash, confined to the upper two bands.
    for lo, hi, offset in [(7.1, 11.99, 0), (12.29, 17.26, 7)]:
        mix = (np.arange(count)+offset)%23
        for key, indices in [('rose', mix < 10), ('sky', mix >= 10)]:
            fold = q[1:]*.965+p[:-1]*.035
            c = fold[indices]
            b = (.67*q[1:]+.33*p[:-1])[indices]
            n = unit((q[1:]-p[1:])[indices])*.029
            a[key].panels(lift(b+n, lo), lift(c+n, lo), lift(c+n, hi), lift(b+n, hi))
    # The raised EFC letters face the side road on the east.
    e = Face(a, True, 1, 24.73)
    e.bar('rail', 0., V([13.61, 16.07]), .074, 11.8, .18, .21)
    e.sign(0., 14.81, .297, 3.03)
    edge = rounded_rect(24.16, 13.53, 3.73, 11)
    a['post'].wall(edge, 17.74, 18.14)
    a['skin'].tube(lift(edge, 18.13), .115, axis=UP)
    # Vent screens and a maintenance path are kept below the adjacent bays.
    for s in (-1, 1):
        a['rib'].box(s*10., 18.39, -2.56, 8.94, 1.28, 5.26)
        a['post'].box(s*10.+lin(-3.98, 3.98, 15), 19.1, -2.56, .24, .31, 4.86)
    a['rib'].box(0., 17.87, 5.5, 32., .16, 1.45)
    for part in a.layers.values():
        part.positions = [p @ FRONT_AXIS + ORIGIN for p in part.positions]
        part.normals = [n @ FRONT_AXIS for n in part.normals]



def east(a):
    # The roof centres on a single elliptical opening, with the outer
    # occupied edge set back from Jingxing Road and Xiangwang Street.
    hull = Polygon([[59., -112.], [60., -127.], [69., -134.], [85., -134.],
                    [110., -124.], [155., -122.], [153., -90.], [167., -58.],
                    [171., -34.], [148., -26.], [145., 12.], [186., 21.],
                    [187., 43.], [199., 45.], [197., 65.8], [155., 63.],
                    [151., 58.], [122., 57.], [116., 27.], [71., 19.],
                    [69., -4.], [66., -41.]])
    oval = rounded_rect(14., 14.91, 13.89, 13, 115.8, -27.31)
    block = hull.buffer(-3.7, quad_segs=4).buffer(3.7, quad_segs=4)
    pavilion = Polygon((lift(PAVILION, 0.) @ FRONT_AXIS + ORIGIN)[:, [0, 2]])
    block = block.difference(sh.union_all([*holes(), Polygon(oval), pavilion.buffer(.035)]))
    for chunk in sh.get_parts(block):
        if chunk.area < 5:
            continue
        canopy(a, chunk, top=11.27)
    # Upper shopping wings curve inwards around the light well.
    street = catmull([[62., -121.], [60.8, -107.], [64.2, -68.],
                      [63.1, -37.], [56.5, -13.3], [43., 1.4],
                      [18.6, 8.6], [-2., 9.], [-18., 5.1]], 9)
    # Support the glazed walk with an actual floor and soffit, including
    # under the three separate curved lanterns behind the north parapet.
    normals = unit(np.gradient(street, axis=0))[:, ::-1]*[1., -1.]
    inside = street + 5.14*normals
    ribbon = Polygon(np.vstack([street, inside[::-1]]))
    a['post'].slab(ribbon, 11.12, 12.39)
    a['skin'].slab(ribbon, 15.85, 16.11)
    a['foyer'].wall(inside, 12.38, 15.96)
    arcade(a, inside, 12.24, 15.96, 1.61)
    a['glass'].wall(street, 12.38, 15.89)
    arcade(a, street, 12.38, 15.87, 1.54, radius=.099)
    for y in (12.27, 15.95):
        a['sand'].tube(lift(street, y), .241, 6, axis=UP)
    a['light'].tube(lift(street, 12.12), .091, 6, axis=UP)
    # Radial frame and shallow lens. The real sunken floor is below the
    # continuous ground mesh, so only the visible well is modelled.
    ctr = V([115.8, -27.31])
    profile = lin(0, 1., 9)
    dome = np.stack([lift(ctr+(oval-ctr)*(.03+.97*t), 11.78+3.21*(1-t*t))
                     for t in profile])
    a['sky'].surface(dome, reverse=True)
    a['post'].tube(dome.transpose(1, 0, 2)[::2], .082, axis=V([1., 0., 0.]))
    a['rib'].tube(dome[1::2], .106, axis=UP)
    a['skin'].slab(oval, 11.26, 11.81)
    a['skin'].box(115.8, 14.998, -27.31, 1., .15, 1.15)
    # Above the gallery, three elongated glass enclosures follow the
    # axis of the crossing. Roof ends are rolled back into the side frames.
    for x, z, angle in [(-8., 14.15, -.11), (16.6, 13.18, .11), (40.3, 8.59, .36)]:
        c, s = np.cos(angle), np.sin(angle)
        def xyz_local(u, y, v):
            return xyz(x+c*u+s*v, y, z-s*u+c*v)
        t = lin(0., np.pi, 13)
        u = np.cos(t)*10.82
        y = 12.51+6.34*np.maximum(0., np.sin(t))**.435
        shell = V([xyz_local(u, y, d) for d in [-3.86, 3.86]])
        a['sky'].surface(shell)
        for d in (-3.86, 3.86):
            a['pearl'].tube(xyz_local(u, y, d), .23, axis=V([s, 0, c]))
            a['foyer'].surface([xyz_local(u[1:-1], y[1:-1], d), xyz_local(u[1:-1], 12.41, d)])
            a['post'].beams(xyz_local(u[1:-1], 12.51, d), xyz_local(u[1:-1], y[1:-1], d), .082)
        a['rib'].beams(shell[0, 1:-1], shell[1, 1:-1], .085)
    # The commercial corner projects from the north entrance to T4/T5.
    # A high folded screen wraps the rounded junction of the two streets.
    edge = catmull([(59.7, -98.), (57.92, -113.), (57.92, -125.), (60., -131.),
                    (66., -135.6), (79., -137.2), (98., -132.9), (115., -128.8),
                    (126.32, -127.53)], 6)
    l = cumulative(edge)
    base = Polygon(np.vstack([edge, [124., -111.], [103.51, -98.54], [86., -98.02]]))
    a['post'].slab(base, 6.02, 6.58)
    a['rib'].slab(base, 18.22, 18.71)
    a['rail'].wall(edge, 6.58, 18.27)
    arc = at(edge, lin(.13, l[-1]-.13, 83))
    dr = unit(np.gradient(arc, axis=0))
    outer = arc + dr[:, ::-1]*[1, -1]*.94
    a['pearl'].surface(np.stack([
        np.stack([lift(arc[:-1], h), lift(outer[:-1], h), lift(arc[1:], h)], axis=1)
        for h in [6.52, 18.28]], axis=1))
    a['sand'].beams(lift(outer, 6.68), lift(outer, 18.16), .075)
    a['light'].tube(lift(edge, 6.01), .126, axis=UP)
    for y in (6.46, 14.42):
        a['skin'].tube(lift(outer, y), .23, axis=UP)
    # Recessed glazed plaque, letters following the curved north frontage.
    p = at(edge, lin(33., 52., 19))
    u = unit(np.gradient(p, axis=0))
    out = u[:, ::-1]*[1, -1]
    a['rib'].wall(p + out*1.01, 14.48, 18.22)
    for j in range(3):
        k = 5+j*4
        center = p[k]+out[k]*1.28
        def pt(x, y):
            return lift(center+u[k]*x, y+16.46)
        a['light'].beams(pt(-1.44, -1.39), pt(-1.44, 1.39), .34)
        for q in (-1, 0, 1):
            if (j == 1 and q == -1) or (j == 2 and q == 0):
                continue
            a['light'].beams(pt(-1.68, 1.16*q), pt(1.5 if q else 1., 1.16*q), .34)
    a['glass'].wall(edge, .35, 6.02)
    arcade(a, edge, -.35, 6.04, 1.6, 'rail', .125)
    a['paving'].slab(base, -2.61, .42)
    b = V(base.exterior.coords)[len(edge)-1:]
    a['smoke'].wall(b, 11.14, 18.32)


def mall():
    a = Building('live')
    shopfront(a)
    portico(a)
    back_gallery(a)
    west(a)
    east(a)
    return a
