"""New World Guili Center. Keep both surveyed ways independently selectable.

The three shallow bowed faces end in continuous, slender glass returns.
Fins turn with the local tangent. The change in apparent spacing is a
parallax effect, not a white gradient or a self-illuminating curtain wall.
"""
import numpy as np
from shapely.geometry import Polygon

from hangzhou_west.geometry import at, cumulative, lift, unit
from .profiles import (blades, ccw, finish, flat_jamb, miters, model, right,
                       soften, strip)


def curved_triangle(q, bays=34):
    if len(q) != 12:
        raise ValueError('Guili requires the three original groups of four chords')
    faces = []
    ring = ccw(q)
    for first in [2, 6, 10]:
        # Fit one shallow quadratic to the surveyed intermediate stations,
        # with interpolation constraints at the two sharp corners. Resample
        # by arc length so the vertical blades have a uniform physical pitch.
        p = ring[(first+np.arange(5)) % 12]
        t = cumulative(p)[:, None]
        t /= t[-1]
        weights = 2*t*(1-t)
        target = p - (1-t)**2*p[0] - t**2*p[-1]
        control = (weights * target).sum(0) / (weights**2).sum()
        v = np.linspace(0, 1, 121)[:, None]
        curve = (1-v)**2*p[0]+2*v*(1-v)*control+v**2*p[-1]
        if np.max(np.abs((1-t)**2*p[0]+weights*control+t**2*p[-1]-p)) > 1.6:
            raise ValueError('Guili control vertices no longer fit the OSM chords')
        faces.append(at(curve, np.linspace(0, cumulative(curve)[-1], bays+1))[:-1])
    return np.vstack(faces)


def common_hotel(a):
    """Approximate T3 between the two surveyed ways, owned by the north asset.

    This is not another tower, or another cutout. The on-site photograph
    shows a bronze-framed low link in the gap. Its rear is not surveyed.
    The east return is kept back inside the commercial parcel (604013273).
    """
    # Axes relative to the north tower. The south tower centre is at
    # (-2.24,132.92). Leave breathing room to each projecting glass corner.
    q = np.array([[-16, 34], [28, 34], [31, 42], [29, 80], [23, 97], [-17, 97.]])
    p = soften(q, [3, 3, 4, 3, 3, 2], [4]*6)
    a['paving'].slab(p, -2.6, .35)
    a['shade'].slab(p-1.1*miters(p), .34, 49.3)
    strip(a['foyer'], p, [.35, 7.1], [-.74]*2)
    strip(a['sand'], p, [6.72, 6.72, 7.22, 7.22], [-.91, 1.2, 1.2, -.51])
    for y in np.linspace(7.22, 47.82, 11, endpoint=False):
        strip(a['smoke'], p, [y, y+3.70], [-.35]*2)
        strip(a['post'], p, [y, y+.57], [-.24]*2)
    # The photographed hotel facade has a deep lintel, two broad flanking
    # stone piers and a fan of bright diagonal blades across its recessed bay.
    for i, v in enumerate(q):
        w = q[(i+1) % len(q)]
        length = np.linalg.norm(w-v)
        if length < 15:
            continue
        d = unit(w-v)
        normal = right(d)
        cols = np.linspace(v+3.5*d, w-3.5*d, round((length-7)/1.42)+1)
        blades(a['rib'], cols-.22*normal, normal, .10, .35, 7.22, 48)
        blades(a['skin'], cols[::2]-.36*normal, normal, .31, 1.28, .33, 6.82)
        blades(a['sand'], cols[[0,-1]]+.07*normal, normal, 2.10, 1.62, .32, 51.02)
        if length > 35:
            pts = np.linspace(cols[0]+1.14*d, cols[-1]-1.14*d, 13)
            a['skin'].beams(lift(pts+.12*normal, 8.1),
                            lift(pts*.82+.18*pts[-1]+normal*.12, 47.64), .155)
    strip(a['sand'], p, [47.53, 47.53, 50.92, 50.92, 49.29],
          [-.65, .57, .57, -1.43, -1.43])
    strip(a['rail'], p, [47.5, 48.06], [.62, .62])


def build(q, wing):
    if wing not in ('north', 'south'):
        raise ValueError(wing)
    a = model()
    for key, tint in {
        'glass': (.36, 1., .59), 'smoke': (.27, .77, .51),
        'office': (.32, .88, .52), 'sky': (.44, 1., .72),
        'post': (.18, .38, .38), 'rib': (.64, .71, .76),
        'skin': (.89, .94, .92), 'pearl': (.98, .99, 1.)
    }.items():
        finish(a, key, tint)
    bays = 34
    p = curved_triangle(q, bays)
    n = miters(p)
    corners = np.arange(len(p)) % bays == 0
    local = np.arange(len(p)) % bays
    rng = np.random.default_rng(1089987750 if wing == 'north' else 1089987749)
    glass = p - .34*n
    a['paving'].slab(p, -2.65, .43)
    # Six-metre clear ground-floor lobby behind a colonnade. Stepped
    # transom and backpan have their own reveals below the upper curtain.
    inner = p - n*1.28
    a['shade'].slab(inner, .42, 7.45)
    for offset, low, high, key in [(-.92, .43, 4.12, 'foyer'),
                                    (-.92, 4.12, 7.12, 'smoke'),
                                    (-.79, 4.06, 4.21, 'skin')]:
        strip(a[key], p, [low, high], [offset, offset])
    for i in (0, 1):
        mask = local % 2 == i
        blades(a['pearl' if i == 0 else 'rib'], p[mask]-.62*n[mask],
               unit(n[mask]), .35 if not i else .13, .71, .42, 7.22)
    strip(a['rib'], p, [7.11, 7.11, 7.52, 7.52], [-1.14, .06, .06, -.36])

    y = np.linspace(7.52, 244.4, 59)
    count = len(y)-1
    p1, p2 = (np.tile(x, (count, 1)) for x in (glass, np.roll(glass, -1, 0)))
    h1 = np.repeat(y[:-1], len(p))
    h2 = np.repeat(y[1:], len(p))
    index = np.tile(local, count)
    service = np.repeat(np.isin(np.arange(count), [8, 21, 33, 46]), len(p))
    opaque = service & (index > 2) & (index < bays-3)
    value = rng.random((count, len(p)//2)).repeat(2, axis=1).ravel()
    edge = np.tile((local < 2) | (local >= bays-2), count)
    # Cut the actual panel array at the interrupted silver air intakes.
    # Even the two units at the point of the triangle stay glass.
    upstand = np.where(opaque, .18, .77)
    flat_jamb(a['smoke'], p1, p2, h1, h1+upstand)
    for key, mask in [('skin', opaque), ('glass', ~opaque & ((value >= .28) | edge)),
                      ('office', ~opaque & (value < .18) & ~edge),
                      ('sky', ~opaque & (value >= .18) & (value < .28) & ~edge)]:
        flat_jamb(a[key], p1[mask], p2[mask], h1[mask]+upstand[mask], h2[mask])
    # A horizontal gasket and an inset, projecting opening light. Preserve
    # the fine turquoise joint visible behind the cream-coloured fin noses.
    opening = ~opaque & (index % 2 == 0) & ~edge
    direction = unit(p2[opening]-p1[opening])
    out = right(direction)
    bottom, head = h1[opening]+.80, h2[opening]-.22
    v, w = p1[opening]+direction*.10, p2[opening]-direction*.10
    flat_jamb(a['post'], v, v+out*.10, bottom, head)
    flat_jamb(a['post'], w+out*.10, w, bottom, head)
    flat_jamb(a['post'], v+.10*out, w+.10*out, head-.07, head)
    for h in y[1:]:
        strip(a['post'], p, [h-.055, h+.052], [-.295, -.295])
    for k in [8, 21, 33, 46]:
        for face in range(3):
            ids = np.arange(face*bays+3, (face+1)*bays-2)
            intake = p[ids]-.26*n[ids]
            for h in np.arange(y[k]+.39, y[k+1]-.06, .33):
                a['pearl'].wall(intake, h, h+.105)
    strip(a['glass'], p, [244.4, 249.72], [-.34, -.34])
    # Silver side and pearl front of a real, narrow rounded fin profile.
    m = unit(n[~corners])
    q0 = p[~corners]
    z = right(m)
    path = [(-.172, -.36), (-.157, .136), (-.10, .246),
            (0., .281), (.10, .246), (.157, .136), (.172, -.36)]
    profile = np.stack([q0+m*d+z*u for u, d in path], axis=1)
    for key, ids in [('skin', [0, 1, 2]), ('pearl', [2, 3, 4]),
                     ('skin', [4, 5, 6])]:
        curve = profile[:, ids]
        a[key].surface(np.stack([lift(curve, 7.26), lift(curve, 249.74)], axis=1))
    blades(a['post'], p[corners]-.245*n[corners], unit(n[corners]),
           .22, .40, 7.3, 249.71)
    # Closed, recessed rooftop services and a narrow triangular light well.
    core = Polygon(p).buffer(-3.2, join_style=2)
    a['road'].slab(p-n*.57, 243.96, 246.24)
    a['rail'].slab(core, 246.23, 247.38)
    a['rib'].slab(core.buffer(-.39), 247.36, 247.58)
    a['post'].slab(core.buffer(-5.5), 247.57, 247.9)
    strip(a['rib'], p, [246.18, 249.72], [-.91, -.91])
    strip(a['pearl'], p, [249.66, 249.66, 250, 250, 249.67],
          [-.51, .31, .31, -.96, -.96])
    if wing == 'north':
        common_hotel(a)
    return a
