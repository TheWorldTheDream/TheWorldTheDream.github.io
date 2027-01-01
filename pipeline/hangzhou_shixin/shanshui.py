"""Shanshui Times, individual tall apartment (A) and office (B) wings.

Keep the separately owned three-storey common podium. All tower geometry
below that roof is inset into the podium, including the foundation.
"""
import numpy as np
from shapely.geometry import Polygon

from hangzhou_west.geometry import lift, unit
from .profiles import (blades, ccw, close, finish, flat_jamb, miters, model,
                       right, strip)

# Hand-drawn centre lines for the four characters per parapet. These are
# dimensional channel letters on short supports, not a facade image.
STROKES = {
    '山': [[(1, 6), (1, 1), (9, 1), (9, 6)], [(5, 9), (5, 1)]],
    '水': [[(4.7, 9), (4.7, 1), (4.1, .5), (3, 1)],
          [(.4, 6), (3.5, 6), (2, 3.4), (.3, 1.7)],
          [(4.7, 7.8), (6, 4.9), (7.6, 3), (9.7, 1.7)], [(9, 7.4), (6, 4.9)]],
    '时': [[(.1, .9), (.1, 8), (3.5, 8), (3.5, 1), (.2, 1)],
          [(.1, 4.8), (3.5, 4.8)], [(4.1, 6.7), (9.8, 6.7)],
          [(8, 9.6), (8, .6), (6.4, .6)], [(4.8, 5.2), (6, 3.1)]],
    '代': [[(3.8, 9.3), (2.1, 6.2), (.5, 4.6)], [(2.5, 6.5), (2.5, .5)],
          [(3.6, 5.6), (9.8, 6.7)], [(5.5, 9.5), (6, 5), (6.8, 2.8), (8.7, .7), (9.6, 2)],
          [(7.5, 9), (9, 8)]],
    '置': [[(.9, 9.2), (.9, 7.6), (9.1, 7.6), (9.1, 9.2), (.9, 9.2)],
          [(3.6, 7.6), (3.6, 9.2)], [(6.4, 7.6), (6.4, 9.2)],
          [(.3, 6.3), (9.7, 6.3)], [(5, 7.5), (5, 5)],
          [(2, .5), (2, 5), (8, 5), (8, .5)], [(2, 3.5), (8, 3.5)],
          [(2, 2), (8, 2)], [(.3, .5), (9.7, .5)]],
    '业': [[(.4, 1), (9.6, 1)], [(3.6, 9.4), (3.6, 1)], [(6.5, 9.4), (6.5, 1)],
          [(.8, 6.9), (2.5, 3.3)], [(9.4, 6.8), (7.6, 3.3)]],
}


def lettering(a, p, r, y, apartment):
    # Read left to right from the outward, SW-facing side of the wall.
    normal = right(unit(p - r))
    side = unit(r - p)
    size = .42 if apartment else .32
    center = (p+r)*.5 + normal*.45 + side*(3 if apartment else -3.5)
    for j, letter in enumerate('山水时代' if apartment else '山水置业'):
        for line in STROKES[letter]:
            path = np.array([lift(center + side*((j-1.5)*13+x-5)*size, y+z*size)
                             for x, z in line])
            a['gold'].tube(path, .41*size, 4, phase=np.pi/4)
    for yy in (y+.6, y+2.8):
        a['rail'].beams(lift(center-side*size*26-normal*.21, yy),
                        lift(center+side*size*26-normal*.21, yy), .092)
    # Red accent to the outside of the sign, without reproducing a logo.
    offset = 31 if apartment else -31
    for i, h in enumerate((4, 7, 9, 7, 4)):
        mid = center + side*size*(offset+(i-2)*1.3)
        blades(a['red'], mid, normal, .88*size, .19, y, y+size*h)


def facade(a, p, r, count, lo, top, cap, mechanical, seed):
    """One face of the insulating glass system. Real fins, mullions and sills."""
    rng = np.random.default_rng(seed)
    axis = unit(r-p)
    normal = right(axis)
    y = np.linspace(lo, top, cap + 1)
    s = np.linspace(p, r, count+1)
    d = np.linalg.norm(r-p) / count
    n = len(y)-1
    start = np.tile(s[:-1], (n, 1))
    end = np.tile(s[1:], (n, 1))
    bottom = np.repeat(y[:-1], count)
    ceiling = np.repeat(y[1:], count)
    floors = np.arange(n)
    plant = np.repeat(np.isin(floors, mechanical), count)
    shade = rng.random((n, count//2+1)).repeat(2, 1)[:, :count].ravel()
    edge = normal*.34
    # A separate inner skin only at vent screens. The remaining area is
    # divided, not overpainted, into opaque aprons and glazed vision panels.
    apron = np.where(plant, .38, .95 if n > 45 else .84)
    flat_jamb(a['post'], start-edge, end-edge, bottom, bottom+apron)
    for key, mask in [('office', (shade < .12) & ~plant),
                      ('smoke', (shade >= .12) & (shade < .25) & ~plant),
                      ('glass', (shade >= .25) & ~plant),
                      ('shade', plant)]:
        flat_jamb(a[key], start[mask]-edge, end[mask]-edge,
                  bottom[mask]+apron[mask], ceiling[mask])
    # Recessed opening lights have a narrow silver head and deep reveals.
    mask = ((np.arange(len(start)) % 2) == 0) & ~plant
    sill = bottom[mask]+apron[mask]+.04
    upper = ceiling[mask]-.32
    proj = normal*.19
    v = start[mask]+.09*axis
    w = end[mask]-.09*axis
    flat_jamb(a['rib'], v-proj, w-proj, upper-.096, upper)
    flat_jamb(a['rail'], v-proj, v-edge, sill, upper)
    flat_jamb(a['rail'], w-edge, w-proj, sill, upper)
    # Recessed vents spanning entire service storeys.
    for j in mechanical:
        for h in np.arange(y[j]+.49, y[j+1]-.01, .39):
            flat_jamb(a['rail'], p-proj, r-proj, h, h+.12)
    for h in y[1:-1]:
        flat_jamb(a['rib'], p-normal*.22, r-normal*.22, h-.06, h+.06)
        flat_jamb(a['skin'], p-normal*.21, r-normal*.21, h+.73, h+.81)
    return s, normal, d


def build(q, wing):
    if wing not in ('A', 'B') or len(q) != 5:
        raise ValueError('Shanshui way changed or unidentified tower')
    a = model()
    apt = wing == 'A'
    finish(a, 'glass', (.72, .81, .78))
    finish(a, 'smoke', (.45, .55, .59))
    finish(a, 'skin', (.82, .80, .75))
    finish(a, 'post', (.42, .44, .44))
    finish(a, 'pearl', (.98, .94, .87))
    # The extra OSM point on each tower is a shallow inflection in a long
    # side. Retain it. Both south faces are identified in original way order.
    vertices = q[[0, 1, 2, 4]] if apt else q[[0, 2, 3, 4]]
    ring = ccw(q)
    inner = ring - miters(ring)*.72
    datum = 12.24 + 18 - (11.77 if apt else 12.44)
    peak = 248.9 if apt else 177.4
    top = peak - (14.3 if apt else 12.6)
    storeys = (56 if apt else 43)-3
    service = (10, 24, 39) if apt else (10, 25)
    axis = unit(vertices[1]-vertices[0])
    normal = right(axis)
    width = (vertices[1]-vertices[0]) @ axis
    depth = (vertices[3]-vertices[0]) @ normal

    def crown(points):
        x = np.clip((points-vertices[0]) @ axis / width, 0, 1)
        z = np.clip((points-vertices[0]) @ normal / depth, 0, 1)
        if apt:
            return peak - 1.82*(2*x-1)**2 - 7.6*z
        return peak - 6.1*x - 2.45*z + .68*np.sin(np.pi*x)

    a['shade'].slab(inner, -2.65, datum+.32)
    # Solid returns only within the existing podium. No tower wall is
    # coincident with the outer podium wall or its separate roof mesh.
    plinth = ring - .38*miters(ring)
    a['rail'].slab(plinth, datum+.26, datum+1.18)
    strip(a['rib'], ring, [datum+.42, datum+1.13], [-.09, -.09])
    # Surveyed inclinations determine the cap. The service enclosure stays
    # strictly below the lowest roof edge, including the second tower.
    a['rail'].wall(close(ring-miters(ring)*.57), datum+1.04, top+.02)
    a['road'].slab(inner, top-.18, peak-10.44)
    plant = Polygon(inner).buffer(-4.1, join_style=2)
    a['post'].slab(plant, peak-10.5, peak-9.81)
    a['skin'].slab(plant.buffer(-.44, join_style=2), peak-9.81, peak-9.55)

    for i, (p0, p1) in enumerate(zip(ring, np.roll(ring, -1, 0))):
        count = max(4, round(np.linalg.norm(p1-p0)/(1.53 if apt else 1.16)))
        p, r = p0-.42*unit(p0-p1), p1+.42*unit(p0-p1)
        bays, outward, d = facade(a, p, r, count, datum+1.13, top, storeys,
                                  service, seed=920617152+i+100*int(apt))
        # At the two slanted edges the glazing runs to a continuous
        # curved coping. A stepped cap would alias against the silhouette.
        span = np.vstack([p0, bays, p1])
        line = crown(span)
        # The long-edge coping mitres into the short end, including the
        # diagonal cut across the roof. Offset the intermediate stations
        # proportionally to keep them ordered on both sides of a corner.
        corner = miters(ring)[[i, (i+1) % len(ring)]]
        u = (span-p0) @ (p1-p0) / np.sum((p1-p0)**2)
        m = corner[0]+u[:, None]*(corner[1]-corner[0])
        a['smoke'].surface([lift(span-.35*m, top),
                            lift(span-.35*m, line-.32)], reverse=True)
        a['skin'].surface([lift(span-.44*m, line-.44),
                           lift(span+.18*m, line-.44),
                           lift(span+.18*m, line),
                           lift(span-.94*m, line)], reverse=True)
        # Interior face of the parapet. Keeps the roof closed in a dive.
        a['rail'].surface([lift(span-.94*m, peak-10.47),
                           lift(span-.94*m, line)], reverse=False)
        for h in np.arange(top+.47, peak-10.56, .53):
            flat_jamb(a['rail'], p-.30*outward, r-.30*outward, h, h+.12)
        # Projecting silver front and charcoal sides of each vertical fin.
        width_fin = .245 if apt else .218
        centers = bays[1:-1]
        heights = crown(centers)-.12
        blades(a['rib'], centers-.116*outward, outward, width_fin, .49,
               datum+.63, heights[:, None], cap=False)
        lip = centers+.157*outward
        half = unit(r-p)*width_fin*.54
        flat_jamb(a['pearl'], lip-half, lip+half, datum+.61, heights)
        # Cover the real corner with a folded anodised-metal post.
        joint = miters(ring)[i]
        blades(a['skin'], p0-.29*joint, unit(joint), .92, .72,
               datum+.39, crown(p0)-.31)
        # Ceilings and sills through the plant zones are deliberately dark.
        for row in service:
            h = datum+1.13 + (top-datum-1.13)*row/storeys
            flat_jamb(a['rib'], p-.14*outward, r-.14*outward, h-.18, h+.08)

    lettering(a, vertices[0], vertices[1], peak-(6.9 if apt else 6.7), apt)
    return a


def podium(q, towers):
    """Shared retail base, provisional. No separate tower or LoD3 credit."""
    a = model()
    ring = ccw(q)
    slab = Polygon(ring)
    for tower in towers:
        recess = Polygon(tower).buffer(-.54, join_style=2)
        if not slab.contains(recess):
            raise ValueError('Tower recess outside the shared Shanshui podium')
        slab = slab.difference(recess)
    a['road'].slab(slab, -2.62, .43)
    a['road'].slab(slab, 17.51, 18)
    for i in (0, 1, 2):
        h = .43+5.7*i
        strip(a['foyer' if i == 0 else 'glass'], ring,
              [h, h+5.7], [-.37, -.37])
        strip(a['post'], ring, [h+4.61, h+5.7], [-.25, -.25])
        strip(a['skin'], ring, [h+5.25, h+5.25, h+5.70], [-.44, .07, .07])
    strip(a['rib'], ring, [5.57, 5.57, 5.93, 5.93], [-.35, 2.86, 2.86, -.41])
    for p, r in zip(ring, np.roll(ring, -1, 0)):
        n = right(unit(r-p))
        count = max(2, round(np.linalg.norm(r-p)/2.6))
        centers = np.linspace(p, r, count, endpoint=False)
        blades(a['skin'], centers-.06*n, n, .34, .76, 5.9, 17.91)
        blades(a['post'], centers-.23*n, n, .20, .45, .39, 5.76)
        blades(a['rib'], centers[::2]+1.17*n, n, .11, 3.1, 5.3, 5.62)
    return a
