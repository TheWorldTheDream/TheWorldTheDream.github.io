"""Hangzhou SKP, surveyed construction stage from November–December 2026.

Four *different* high-rise buildings. One shared retail shell with a clear
opening for B. C and D are the two narrow plates on the Hongning Road side.
Model the frame where construction photos show open floor plates. Cladding
below it is split up by actual storey and bay, never mapped on a closed box.
"""
import numpy as np
from shapely.geometry import Polygon

from hangzhou_west.geometry import at, cumulative, lift, unit
from .profiles import (blades, ccw, close, finish, flat_jamb, miters, model, right,
                       soften, strip)


# Nominal top, storeys, first open level, completed facade zones, plant levels.
# Where the screens obscure floors, distribute slabs by the visible datum lines.
TOWERS = {
    'E': (230., 44, 1, [(2, 15), (18, 23), (25, 30)], [15, 24, 33]),
    'D': (204.05, 49, 1, [(1, 10), (11, 20)], [10, 20, 32]),
    'C': (204.05, 49, 1, [(1, 10), (11, 19)], [10, 20, 32]),
    'B': (215., 41, 5, [(7, 13), (14, 22)], [13, 26, 35]),
}
MALL_ROOF = 28.6
# B is independently anchored in the registry, the mall retains its old pivot.
B_TO_MALL = np.array([10.86, -35.44])


def lower_shell(p, kind):
    """Offset actual structure below the transfer level, never share a face."""
    return p-miters(p)*1.18 if kind == 'B' else p


def structure(kind):
    a = model()
    for key, tint in {
        'glass': (.69, .86, .97), 'smoke': (.39, .52, .63),
        'dusk': (.30, .40, .49), 'post': (.24, .25, .29),
        'cast': (.58, .53, .49), 'paving': (.44, .41, .40),
        'road': (.27, .26, .28), 'sand': (.84, .145, .065),
        'cell': (.046, .35, .62), 'skin': (.98, .95, .88)
    }.items():
        finish(a, key, tint)
    if kind in ('C', 'D'):
        finish(a, 'glass', (.44, .60, .76))
    return a


def floor_plate(q, kind):
    if kind == 'B' and len(q) == 8:
        return soften(q, [1.15]*8, [2]*8)
    if len(q) != 4 or kind not in TOWERS:
        raise ValueError('Unexpected SKP tower or source ring')
    # E, unlike B, has smooth radiused corners right up through the steel cap.
    r, steps = (4.65, 6) if kind == 'E' else (1.47, 4)
    return soften(q, [r]*4, [steps]*4)


def curtain(a, p, levels, covered, kind):
    """Joined transparent-looking blue glass modules and a solid silver spandrel."""
    office = kind in ('C', 'D')
    # Corners are short glazing lites, while long runs are divided at mullions.
    pieces = []
    for v, w in zip(p, np.roll(p, -1, 0)):
        count = max(1, round(np.linalg.norm(w-v)/(1.77 if office else 1.61)))
        pieces.extend(np.linspace(v, w, count, endpoint=False))
    nodes = np.asarray(pieces)
    normals = miters(nodes)
    line = nodes+.16*normals
    for first, last in covered:
        rng = np.random.default_rng(710*ord(kind)+first)
        for i in range(first, last):
            lo, hi = levels[i], levels[i+1]
            width = (.44 if office else .62) + (.14 if i == first else 0)
            strip(a['post' if office else 'skin'], p,
                  [lo-.18, lo-.18, lo+width, lo+width],
                  [-.27, .33, .33, .14])
            choice = rng.uniform(size=len(nodes))
            for key, mask in [('glass', choice > .29), ('smoke', choice <= .29)]:
                flat_jamb(a[key], line[mask], np.roll(line, -1, 0)[mask],
                          lo+width, hi-.18)
            if office:
                # Dark spines around the group of tall, staggered two-storey lights.
                strip(a['rail'], p, [lo+width+.02, lo+width+.21], [.24, .24])
        low, high = levels[first]-.17, levels[last]-.17
        blades(a['post' if office else 'rib'], nodes+.246*normals, unit(normals),
               .126 if office else .076, .238, low, high, cap=False)
        if office:
            for start in range(first, last, 2):
                off = start % 3
                centers = nodes[off::4]
                blades(a['rail'], centers+.33*normals[off::4],
                       unit(normals[off::4]), .276, .235,
                       levels[start], levels[min(last, start+2)], cap=False)
        else:
            strip(a['pearl'], p, [high-.21, high, high], [.26, .26, -.29])
        # The glass shell shields the intermediate slabs. Keep its lower
        # reveal closed and properly separated from the open floor above.
        strip(a['road'], p, [low-1.20, low-.02], [-.78, -.78])


def open_frame(a, ring, levels, kind, start, covered, plant):
    """Deep frames cast their own shadows through the unfinished storeys."""
    office = kind in ('C', 'D')
    perimeter = close(ring)
    total = cumulative(perimeter)[-1]
    count = 24 if office else 26
    pts = at(perimeter, np.arange(count) * total/count)
    normals = unit(miters(pts))
    exposed = set(range(start, len(levels)-1))
    for low, high in covered:
        exposed.difference_update(range(low, high))

    # Visible, recessed concrete core. Its head stops under the roof slab.
    inner = Polygon(ring).buffer(-6.67 if office else -11.1, join_style=2)
    a['road'].slab(inner, levels[start]-.24, levels[-1]-.17)
    for i in sorted(exposed):
        low, high = levels[i], levels[i+1]
        mechanical = i in plant
        depth = 1.12 if mechanical else .41
        # Reveal the underside at the last closed plate too. Keep the entire
        # plate inside the tower envelope at the glass/open frame transition.
        a['cast'].slab(ring, low-depth+.16, low+.16)
        if i+1 not in exposed:
            a['road'].slab(ring-miters(ring)*.06, high-.48, high-.19)
        if mechanical:
            strip(a['rib'], ring, [low+.10, low+.10, low+.51, low+.51],
                  [-.4, .17, .17, -.5])
        # Set the outer columns back behind the structural nosing. Short
        # secondary members have a distinct darker, recessed soffit.
        blades(a['cast'], pts-normals*.91, normals, 1.04 if office else 1.13,
               1.20, low+.13, high-.15, cap=False)
        # Deep floor beams between the perimeter columns and the core.
        # Their shadows should be visible in the still unglazed storeys.
        pos = pts[::2]
        center = np.asarray(inner.centroid.coords[0])
        a['paving'].beams(lift(pos - normals[::2]*.69, high-.46),
                          lift(pos*.34+center*.66, high-.46), .346)
        inner_nodes = ring-miters(ring)*.79
        strip(a['paving'], inner_nodes, [high-.67, high-.25], [0, 0])
        # Red edge protection is visible on the dated frames, not a night light.
        strip(a['sand'], ring, [low+1.01, low+1.11], [-.18, -.18])
        strip(a['sand'], ring, [low+.17, low+.32], [-.10, -.10])
        blades(a['rail'], pts-normals*.18, normals, .078, .08,
               low+.16, low+1.12, cap=False)
    # A concrete cap below the free-standing upper rail.
    a['road'].slab(ring, levels[-1]-.15, levels[-1]+.09)


def cap(a, p, base, height, kind):
    if kind == 'B':
        # Blue climbing screen on the octagonal hotel tower. Open central
        # space on the top, with a rail and short steel posts at the rim.
        low = height-18.3
        strip(a['cell'], p, [low, low, height-.52, height-.52, height-1.8],
              [-.32, .54, .54, -.41, -.41])
        for y in np.linspace(low+.08, height-.7, 6):
            strip(a['post'], p, [y, y+.12], [.64, .64])
        strip(a['rib'], p, [height-.63, height], [0, 0])
        return
    # Rounded steel crown open to the sky. No speculative penthouse box.
    ring = close(p)
    pts = at(ring, np.linspace(0, cumulative(ring)[-1], 28, endpoint=False))
    n = unit(miters(pts))
    blades(a['skin'], pts-.60*n, n, .47, .82, base, height-.12, cap=False)
    for h in (base+.35, base+(height-base)*.5, height-.55):
        strip(a['skin'], p, [h, h, h+.55, h+.55],
              [-.93, -.06, -.06, -.93])
    # Recessed diagonal links only inside the upper crown frame.
    a['rib'].beams(lift(pts[::2]-.67*n[::2], base+.55),
                   lift(pts[1::2]-.67*n[1::2], height-.54), .159)


def build(q, kind):
    peak, count, first, covered, plant = TOWERS[kind]
    p = floor_plate(q, kind)
    a = structure(kind)
    foot = MALL_ROOF+.23 if kind == 'B' else .34
    top = peak - (10.3 if kind == 'E' else 7.23)
    levels = np.linspace(foot, top, count-first+2)
    # Place the slab datums at index 1 .. count, plus the crown base.
    levels = np.r_[np.zeros(first), levels]
    if kind != 'B':
        levels[2:-1] += np.linspace(2.61, 0, count-1)
    a['paving'].slab(lower_shell(p, kind), -2.66, foot-.25)
    open_frame(a, p, levels, kind, first, covered, plant)
    curtain(a, p, levels, covered, kind)
    cap(a, p, top, peak, kind)
    return a


def mall(q, tower):
    """Separate existing A-block OSM way. Model the site, not the proposal."""
    if len(q) != 12:
        raise ValueError('Inspect the updated mall perimeter')
    a = structure('A')
    # The B tower and A mall share a long edge on the east. Keep the
    # opening inside the slab boundary, allowing for ENU pivot rounding.
    b = Polygon(lower_shell(floor_plate(tower, 'B'), 'B')+B_TO_MALL)
    envelope = Polygon(q)
    opening = b.buffer(.16, join_style=2)
    if not envelope.contains(opening):
        raise ValueError('Mall opening is no longer inside way 1444652623')
    deck = envelope.difference(opening)
    a['road'].slab(deck, -2.67, .26)
    for y in np.linspace(.35, MALL_ROOF, 5)[1:]:
        a['cast'].slab(deck, y-.57, y)
    # Temporary blue screens along Shixin Road. Individual vertical joins
    # and a gap at each storey expose the concrete edges between nets.
    p = ccw(q)
    for y in np.linspace(.35, MALL_ROOF, 5)[:-1]:
        strip(a['cell'], p, [y, y+6.64], [.13, .13])
        strip(a['post'], p, [y-.18, y+.19], [.21, .21])
    for v, w in zip(p, np.roll(p, -1, 0)):
        count = max(2, round(np.linalg.norm(w-v)/6.03))
        outward = right(unit(w-v))
        supports = np.linspace(v, w, count, endpoint=False)
        blades(a['post'], supports+.164*outward, outward, .102, .148, .12,
               MALL_ROOF, cap=False)
        core = supports-1.1*outward
        blades(a['cast'], core, outward, .84, 1.2, .20, MALL_ROOF+1.2)
    # South-east service zone is further along. December images show
    # pale insulation and dark slab edges. Only one ribbed test panel has
    # been hung; do not fill in the eventual stone facade across the mall.
    short = q[2]-q[3]
    run = unit(q[2]-q[1])
    east = ccw(np.vstack([q[2]-run*55, q[2:6], q[5]-run*55]))
    if abs(np.linalg.norm(short)-18.2) > 2 or Polygon(east).intersects(opening):
        raise ValueError('Unexpected service volume at the podium')
    a['paving'].slab(east, MALL_ROOF-.12, 44.81)
    for j in (0, 1, 2):
        h = MALL_ROOF+j*5.4
        strip(a['cast'], east, [h-.1, h+4.3], [.26, .26])
        strip(a['post'], east, [h+4.3, h+4.66], [.13, .13])
    # Turndown over the lower net at the short end only.
    for idx in (0, 2, 3, 4, 5):
        start, end = east[idx-1], east[idx]
        normal = right(unit(end-start))
        for h in np.linspace(.35, MALL_ROOF, 5)[:-1]:
            flat_jamb(a['cast'], start+.42*normal, end+.42*normal, h, h+5.82)
            flat_jamb(a['road'], start+.39*normal, end+.39*normal, h+5.82, h+7.06)
        supports = np.linspace(start, end, max(3, round(np.linalg.norm(end-start)/3.1)))
        blades(a['skin'], supports+.42*normal, normal, .065, .10, .34, 44.74)
    # Fluting on the isolated sample, not a replicated whole-building motif.
    face = unit(q[4]-q[3])
    normal = -right(face)
    for d in np.linspace(-2.7, 2.7, 23):
        pts = []
        for yy in np.linspace(4.46, 17.86, 17):
            u = d+.34*np.cos(yy*.60+d*.34)
            pts.append(lift(q[4]-face*(23+u)+.64*normal, yy))
        a['pearl'].tube(np.array(pts), .139, n=4, phase=np.pi/4)
    return a
