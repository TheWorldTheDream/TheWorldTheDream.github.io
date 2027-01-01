"""Litai Centre, two separate buildings set back from the Feihong Road junction.

The long edges of the OSM ways supply the axes. A single two-storey retail
link runs between (not through) the towers. The silver service screen on
the end wall stops below the topmost uninterrupted band of glazing.
"""
import numpy as np

from .curtain import aperture, panes, terrace
from .profiles import (
    blades, finish, flat_jamb, in_parent, lift, miters, model, place, right,
    soften, strip, unit,
)

NW, SE = 1089987752, 1089987753
WIDTH, DEPTH = 15.91, 10.0  # half spans, including projecting ribs
RADIUS = 0.76
BASE, SHOP, SILL = 0.31, 6.61, 12.43
DECK = SILL + 20 * 4.2
CAP = 103.0
NORTH = np.array([0., -1.])
SOUTH, EAST = -NORTH, np.array([1., 0.])
LEVELS = np.linspace(SILL, DECK, 21)
# Centres of the wider aluminium belts, traced from the roof down.
BELTS = CAP - np.arange(7, 0, -1) * 12.6


def frame(q):
    u = unit(q[1] - q[0])
    return q.mean(0), np.stack((u, -right(u)))


def plan(x, z, w, d):
    return np.array([[x-w, z-d], [x+w, z-d], [x+w, z+d], [x-w, z+d]])


def commercial(q):
    c, axes = frame(q)
    x, z = (in_parent(q, NW, SE)[0].mean(0)-c) @ axes.T
    gap = x - 2*WIDTH
    if not (36 < gap < 42 and 2 < z < 5):
        raise ValueError('Recheck the connecting gallery and both corners')
    return plan(x/2, z/2, gap/2-.072, 6.18)


def proxy(m, q, west):
    c, axes = frame(q)
    m.orient(c, axes[0])
    r = soften(plan(0, 0, WIDTH, DEPTH), [RADIUS]*4, [2]*4)
    m.tint((.118, .165, .201)).slab(r, -2.65, SILL, False)
    m.tint((.096, .183, .269)).slab(r, SILL, CAP, False)
    if west:
        m.tint((.129, .178, .218)).slab(commercial(q), -2.65, SILL, False)


def materials():
    a = model()
    for key, tone in {
        'glass': (.60, .77, .92), 'smoke': (.47, .58, .7), 'dusk': (.355, .476, .62),
        'office': (.51, .65, .82), 'foyer': (.403, .548, .615), 'cast': (.5, .503, .512),
        'paving': (.65, .66, .664), 'shade': (.127, .14, .163),
        'cell': (.35, .389, .451), 'post': (.174, .201, .259),
        'rail': (.071, .085, .116), 'rib': (.426, .486, .548), 'skin': (.788, .827, .862),
        'light': (1., .947, .879), 'sand': (.557, .484, .419),
        'travertine': (.693, .618, .545),
    }.items():
        finish(a, key, tone)
    for key, gain in (('foyer', 3.15), ('office', 3.3), ('light', 1.345)):
        a[key].night_gain = gain
    # Closely spaced silver fins keep a readable grey value at a distance.
    a['cell'].metallic, a['skin'].metallic = .13, .34
    return a


def grid(inset):
    """Twenty-two flat panes on a long side, fourteen on each return."""
    box = plan(0, 0, WIDTH-inset, DEPTH-inset)
    rim = soften(box, [RADIUS]*4, [6]*4)
    faces, path = [], []
    for i, count in enumerate((22, 14, 22, 14)):
        # Keep the curved corner as one piece of glass. Only the two
        # tangent joints, not the corner tessellation, have vertical posts.
        r = rim[i*7:(i+1)*7]
        p = np.linspace(r[-1], rim[((i+1)*7) % len(rim)], count+1)
        faces.append((p, right(unit(p[-1] - p[0]))))
        path.extend([r[:-1], p[:-1]])
    return rim, np.vstack(path), faces


def fins(a, p, n, lo, hi):
    """Folded section. The silver nose is narrower than its attachment."""
    station = p[:, None, :]
    # Each line is a continuous extrusion with two differently lit faces.
    profile = np.array([[-.097, -.012], [-.095, .079], [-.061, .28],
                        [-.048, .329], [.04, .329], [.073, .283],
                        [.092, .083], [.092, -.012]])
    points = station + profile[:, :1] * right(n) + profile[:, 1:] * n
    for key, r in (('post', points[:, :2]), ('rib', points[:, 1:3]),
                   ('skin', points[:, 2:6]), ('rib', points[:, 5:7]),
                   ('post', points[:, 6:])):
        a[key].surface(np.stack((lift(r, lo), lift(r, hi)), axis=1))
    for y in (lo, hi):
        for j in range(3):
            a['rib'].panels(*(lift(points[:, i], y) for i in (j, j+1, -2-j, -1-j)))


def screen(a, p, n):
    """Four bays of inset service glazing under a pale outer lattice."""
    centre = p[7]
    u = right(n)
    w = np.linalg.norm(p[9]-p[5])
    end = BELTS[-1]
    # Mid-grey return behind the blades keeps the contrast modest when
    # several louvres fit in a single pixel. Nothing crosses the last belt.
    flat_jamb(a['cell'], p[5]+n*.033, p[9]+n*.033, BELTS[0], end-.078)
    for y in np.arange(end, SILL+4.2, -4.2):
        blades(a['rib'], centre + .127*n, n, w-.19, .253, y-1.035, y-.011)
        blades(a['skin'], centre + .243*n, n, w-.235, .101, y-.187, y-.003)
        # Four lights between deep covers. The grille itself is slightly
        # angled, with a folded front hem, not a striped colour texture.
        centres = (p[5:9]+p[6:10])*.5
        starts = (centres[:, None, :] + np.linspace(-.452, .452, 5)[:, None]*u).reshape(-1, 2)
        profile = np.array([[-.033, .017], [-.038, .102], [-.031, .127],
                            [.041, .126], [.041, .029]])
        pts = starts[:, None, :] + profile[:, :1]*u + profile[:, 1:]*n
        a['cell'].surface(np.stack((lift(pts, y-4.183), lift(pts, y-1.029)), axis=1))
    blades(a['skin'], p[[5, 9]]+n*.313, n, .158, .124, SILL, end+.09)


def wall(a, west):
    rim, path, faces = grid(.312)
    keys = np.full((20, len(path)), 'glass', dtype='<U6')
    rng = np.random.default_rng(NW if west else SE)
    j = 0
    for i, (p, n) in enumerate(faces):
        j += 6
        count = len(p)-1
        for s in range(count):
            if s%3 == 0:
                lit = rng.random(20) < np.r_[np.full(4, .34), np.full(16, .195)]
                dark = rng.random(20) < .237
            keys[dark, j+s] = 'smoke'
            keys[lit, j+s] = 'office'
        if i%2:
            keys[:19, j+5:j+9] = 'dusk'
            screen(a, p, n)
        j += count
        fins(a, p, n, SILL-.038, CAP-.073)
        # Small top-hung ventilators, grouped in pairs below the transoms.
        mask = [k for k in range(count) if k%5 in (1, 2) and not (i%2 and 5 <= k <= 8)]
        starts = p[mask]
        unit_width = np.linalg.norm(p[1]-p[0])
        for lo in LEVELS[:-1]:
            mids = starts + .053*n - .5*unit_width*right(n)
            blades(a['post'], mids, n, unit_width-.144, .121, lo+2.38, lo+2.445)
            blades(a['rail'], mids + .034*n, n, unit_width-.124, .094, lo+.044, lo+.121)
    panes(a, path, LEVELS, keys, .612, seam=None)
    for y in LEVELS[1:]:
        strip(a['post'], rim, [y-.657, y-.641, y-.569, y-.553], [-.011, .076, .076, -.011])
    for y in BELTS:
        strip(a['rib'], rim, [y-.127, y-.085, y+.087, y+.113],
              [-.017, .346, .346, -.025])
        strip(a['skin'], rim, [y-.079, y-.071, y+.047, y+.071], [.303, .368, .368, .304])
    return rim


def crown(a, rim, west):
    # A deep perimeter screen surrounds a lower walking surface. The roof
    # centre, the strips of tilted panels and the narrow returns are open
    # to the sky. No buried full-height box is placed underneath.
    a['shade'].slab(rim-.109*miters(rim), DECK-.283, DECK)
    strip(a['smoke'], rim, [DECK, CAP-.842, CAP-.842, DECK-.09], [0., 0., -.224, -.224])
    strip(a['post'], rim, [CAP-.856, CAP-.602, CAP-.591, CAP-.856],
          [.019, .019, -.263, -.263])
    strip(a['rib'], rim, [CAP-.684, CAP-.608, CAP-.59, CAP-.48, CAP-.476, CAP-.591],
          [-.336, -.308, .346, .346, -.366, -.366])
    # The posts run just beyond the upstand. Include a continuous head rail.
    strip(a['post'], rim, [CAP-.137, CAP-.046, CAP-.042, CAP-.105],
          [.022, .021, -.082, -.082])
    core = plan(-.37, .14, 9.52, 2.425)
    a['cast'].slab(core, DECK-.110, CAP-1.953, bottom=False)
    terrace(a, core+.028*miters(core), CAP-1.038, .155, 'rib')
    for x in (-6.82, 6.19):
        box = plan(x, -.05, 1.584, 1.218)
        a['rib'].slab(box, CAP-2.021, CAP-.244, bottom=False)
        a['skin'].slab(box+.142*miters(box), CAP-.271, CAP, bottom=False)
        for n in (NORTH, SOUTH):
            p = n*1.257 + [x, -.05]
            blades(a['rail'], p, n, 2.406, .112, CAP-1.816, CAP-.436)
            for y in np.linspace(CAP-1.711, CAP-.547, 8):
                blades(a['post'], p+.065*n, n, 2.38, .154, y-.051, y+.039)
    for s, n in enumerate((NORTH, SOUTH)):
        cf = core[0 if s == 0 else 2, 1]
        for x in (-6.87, 4.16):
            p = np.array([x, cf])
            blades(a['post'], p, n, 2.41, .181, DECK, DECK+2.834)
            blades(a['skin'], p+n*.089, n, .083, .118, DECK, DECK+2.719)
        # The earlier oblique only resolves the two dark rows and their
        # breaks. Panel joints and supporting bearers are approximations.
        stations = np.linspace(-12., 12., 19)
        if s == int(west):
            stations = stations[2:-1]
        t = np.stack((stations, np.full(len(stations), n[1]*6.287)), axis=1)
        for dy, z in ((.713, -1.047), (.334, 1.047)):
            blades(a['post'], t+n*z, n, .08, .097, DECK-.045, DECK+dy)
        a['dusk'].panels(lift(t-.64*EAST-1.22*n, DECK+.726),
                         lift(t+.64*EAST-1.22*n, DECK+.726),
                         lift(t+.64*EAST+1.22*n, DECK+.285),
                         lift(t-.64*EAST+1.22*n, DECK+.285))


def entrance(a, p, n, span, top, canopy, grade):
    """Pair of centre doors flanked by fixed glass under the suspended canopy."""
    u = right(n)
    aperture(a, p, n, span, top-grade, canopy, grade, 'sand')
    centres = p + np.array([-.145, .145])[:, None]*u*span
    # Short returns through the rails and a recessed frame at each leaf.
    for distance in (-.138, .138):
        blades(a['sand'], centres + u*distance*span + n*.306,
               n, .064, .061, grade+.057, grade+3.65)
    for y in (.042, .316, 2.968, 3.594):
        blades(a['rib'], centres+n*.308, n, span*.268, .057, grade+y-.031, grade+y+.031)
    pull = p + np.array([-.251, .251])[:, None]*u + n*.47
    a['skin'].beams(lift(pull, grade+.746), lift(pull, grade+2.034), .043, 8)
    for y in (.891, 1.892):
        a['sand'].beams(lift(pull-n*.184, grade+y), lift(pull, grade+y), .044, 6)
    # A limited landing follows the threshold only. Leave the rest of the
    # site at its mapped height. The sides of each step meet the ground.
    for i in range(3):
        d = canopy + .328*i
        r = plan(*(p+n*(d*.5-.317)), span*.678 + .271*i, d*.5+.17+.01*i)
        a['paving'].slab(r, -.68-i*.069, grade-.029-.092*i, bottom=False)


def base(a, rim, path, faces, west):
    a['paving'].slab(rim+.143*miters(rim), -2.65, BASE)
    keys = np.full((2, len(path)), 'glass', dtype='<U6')
    keys[0, :] = 'foyer'
    keys[1, np.arange(len(path)) % 11 < 4] = 'foyer'
    panes(a, path, np.array([BASE, SHOP, SILL]), keys, 1.055, seam='rail')
    for i, (p, n) in enumerate(faces):
        span = np.linalg.norm(p[1]-p[0])
        blades(a['rail'], p+.064*n, n, .108, .182, BASE, SILL-.05)
        blades(a['sand'], p+.173*n, n, .062, .104, BASE, SILL-.163)
        # The short sides at the low link meet its closed end walls.
        if i == (1 if west else 3):
            continue
        blades(a['skin'], p[::2]+.238*n, n, .153, .312, SHOP+.081, SILL-.192)
        for y in (3.627, 9.456):
            blades(a['rib'], p[:-1]-right(n)*span/2+.056*n, n, span-.079, .142, y-.044, y+.046)
        if not i%2:
            centre = p[11]
            for e in (-1, 1):
                c = centre + e*5.121*right(n) + .218*n
                blades(a['travertine'], c, n, .816, .567, BASE, SHOP-.159)
                blades(a['sand'], c+.302*n, n, .524, .141, BASE+.04, SHOP-.284)
                blades(a['light'], c+.378*n, n, .061, .041, BASE+.528, SHOP-.728)
            entrance(a, centre+n*.324, n, 7.319, SHOP-.425, 3.61 if i == 0 else 2.534, BASE)
    strip(a['sand'], rim, [SHOP-.657, SHOP-.614, SHOP-.052, SHOP+.026],
          [-.041, .381, .382, -.03])
    strip(a['skin'], rim, [SILL-.55, SILL-.444, SILL-.235, SILL-.141],
          [-.039, .478, .478, -.024])
    # First office bay is set forward. Fold the underside back to the lobby.
    strip(a['post'], rim, [SILL-.164, SILL-.063, SILL-.063, SILL+.009],
          [0., .179, .568, .563])


def gallery(a, q):
    r = commercial(q)
    a['cast'].slab(r, -2.654, BASE-.015)
    for i, n in enumerate((NORTH, SOUTH)):
        p, t = r[2*i], r[2*i+1]
        width = np.linalg.norm(p-t)
        mid = (p+t)*.5
        bays = np.linspace(p+.214*EAST, t-.214*EAST, 23) if not i else np.linspace(
            p-.214*EAST, t+.214*EAST, 23)
        for lo, hi, key in ((BASE-.016, SHOP, 'foyer'), (SHOP, SILL-.98, 'glass')):
            flat_jamb(a[key], p, t, lo, hi)
            blades(a['post'], bays+.097*n, n, .118, .251, lo+.018, hi-.012)
            blades(a['rail'], mid+n*.09, n, width-.021, .212, hi-1.12, hi-.026)
            blades(a['rib'], mid+n*.17, n, width-.02, .201, lo+3.613, lo+3.714)
        for b in (SHOP, SILL-.855):
            blades(a['skin'], mid+n*.384, n, width-.171, .869, b-.679, b+.135)
            blades(a['sand'], mid+n*.834, n, width-.214, .128, b-.621, b-.432)
            blades(a['light'], mid+n*.667, n, width-.283, .125, b-.742, b-.664)
        for j in (2, 6, 16, 20):
            blades(a['travertine'], bays[j]+n*.334, n, .702, .735, BASE-.03, SHOP-.62)
            blades(a['sand'], bays[j]+n*.678, n, .521, .114, BASE-.01, SHOP-.76)
        entrance(a, mid+.186*n, n, 8.831, 5.937, 3.731, BASE-.024)
    for j in (1, 3):
        flat_jamb(a['shade'], r[j], r[(j+1)%4], BASE-.025, SILL-.997)
    terrace(a, r, SILL, .252, 'post', 'rib')


def build(q, west):
    c, axes = frame(q)
    a = materials()
    base(a, *grid(.827), west)
    rim = wall(a, west)
    crown(a, rim, west)
    if west:
        gallery(a, q)
    return place(a, axes[0], c)
