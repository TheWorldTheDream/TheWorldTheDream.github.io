"""Boya Times. The inner arch and the outer chamfer have different tapers.

The four faces are lofted in metre space, including glazing in the curved
returns. A 4.2 m office module begins above the double-height lobby.
"""
import numpy as np

from hangzhou_west.geometry import rounded_rect
from .profiles import finish, mapped, model, place, strip, unit, xyz

LOWER = 10.8
OFFICE = LOWER+np.arange(50)*4.2
CAP = 223.
SLOT = 42


def taper(y):
    # An almost straight shaft, a soft shoulder, then a sloped crown.
    t = np.maximum(np.asarray(y)-163, 0)
    return np.where(t < 19, .5*t*t/19, t-9.5)*.104


def inner(y):
    t = np.maximum(np.asarray(y)-132., 0)
    return np.where(t < 24, .5*t*t/24, t-12)*.165


def rib(skin, face, y, u, radius, inset, relief):
    """Folded channel following a three-dimensional centre line."""
    ll = u-radius
    rr = u+radius
    skin.surface(np.stack([face(ll, y, inset), face(ll, y, relief),
                           face(rr, y, relief), face(rr, y, inset)], -2))


def elevation(a, n, width, depth, face_id):
    # Width, depth = half spans at grade, before the crown contracts.
    def face(u, y, advance=0.):
        v = depth-taper(y)+advance
        return xyz(n[0]*v+n[1]*u, y, n[1]*v-n[0]*u)

    def extent(y):
        return width-taper(y)-1.63

    base, roof = OFFICE[0], OFFICE[-1]
    nx = 24
    x = np.linspace(-1, 1, nx+1)
    y = OFFICE[:, None]
    main = extent(y)*x
    bot = y[:-1]
    top = y[1:]
    height = top-.86
    u0 = main[:-1]
    u1 = extent(height)*x
    h0 = face(u0, bot, -.45)
    h1 = face(u1, height, -.45)
    left, right = h0[:, :-1], h0[:, 1:]
    left_up, right_up = h1[:, :-1], h1[:, 1:]
    i, j = np.indices(left.shape[:2])
    slot = (i == SLOT) & (j >= 7) & (j < 17)
    dark = np.isin(i, [11, 23, 35])
    code = (17*i + 13*j + face_id*29 + 7*i*j) % 83
    key = np.where(dark, 'cell', np.where(code < 6, 'office',
                   np.where((code > 57) | (i > 36), 'glass', 'smoke')))
    for k in np.unique(key):
        mask = (key == k) & ~slot
        # -Z normal corresponds to decreasing local X at positive u.
        a[k].panels(left[mask], right[mask], right_up[mask], left_up[mask])
    a['dusk'].surface(np.stack((h1, face(main[1:], top, -.45)), axis=1))
    # Continuous fine aluminum blades and individual floor slab edges.
    for row in (-.87, -.067):
        yb = top+row
        a['post'].surface(np.stack([
            face(extent(yb)*x, yb, -.49),
            face(extent(yb)*x, yb, -.236),
            face(extent(yb)*x, yb+.087, -.236)], axis=1))
    for sub in (slice(0, SLOT+1), slice(SLOT+1, None)):
        rib(a['post'], face, y[sub].T, main[sub].T, .041, -.49, -.235)
    # Recess the slot behind both columns. All four returns terminate
    # on the actual taper, avoiding a second skin behind the slot.
    h = OFFICE[SLOT]
    v = np.array([h, h+3.34])[:,None]
    opening = extent(v) * np.array([x[7], x[17]])
    for sub in (slice(0, 8), slice(17,None)):
        rib(a['post'], face, v.T, (extent(v)*x[sub]).T, .041, -.49, -.235)
    a['cell'].surface(face(opening, v, -1.92))
    for i in (0,1):
        a['rail'].surface([face(opening[i], v[i], rel) for rel in (-.45,-1.92)])
        a['rail'].surface([face(opening[:,i], v[:,0], rel) for rel in (-.45,-1.92)])
    # Three narrow service sills wrap the shaft below its shoulder.
    for level in [11, 23, 35]:
        h = OFFICE[level]
        for delta in (0., 1.08, 2.65, 3.38):
            a['rail'].surface([face(extent(h)*np.array([-1., 1.]), h+delta+j, r)
                               for j, r in [(0, -.44), (.02, -.118), (.13, -.118)]])
    heights = np.r_[0., 6., OFFICE, CAP]
    for s in (-1., 1.):
        broad = s*(extent(heights)-.96)
        rib(a['rail'], face, heights, broad, 1.18, -.43, -.068)
        rib(a['skin'], face, heights, broad, .916, -.082, .18)
        rib(a['pearl'], face, heights, broad-.73*s, .16, .155, .235)
        for z in heights[1:-1]:
            c = s*(extent(z)-.96)
            a['post'].panels(face(c-.83, z, .19), face(c+.83, z, .19),
                             face(c+.83, z+.144, .19), face(c-.83, z+.144, .19))
        h = np.r_[.12, OFFICE[:SLOT+1]]
        u = s*(width*.697-inner(h))
        rib(a['rail'], face, h, u, .42, -.469, -.075)
        rib(a['pearl'], face, h, u, .238, -.102, .165)
        rib(a['light'], face, h, u, .065, .143, .178)
        v = np.linspace(OFFICE[31], OFFICE[45], 15)
        rib(a['rail'], face, v, s*(extent(v)-3.96), .134, -.41, -.135)
    w = width*.697-inner(OFFICE[SLOT])
    h = OFFICE[SLOT]
    a['pearl'].surface([face(np.array([-w-.22,w+.22]), h+dy, rel)
                        for dy, rel in [(-.41, -.4), (-.31, .17), (.2, .17), (.21, -.22)]])
    # Inclined satin canopy and panel seams around the roof screen.
    for k, delta in [('skin', 0.), ('rib', .25), ('skin', .63)]:
        z = roof+delta
        hh = .25 if delta == 0 else .38 if delta == .25 else CAP-z
        a[k].surface([face(np.array([-1., 1.])*extent(b), b, -.03) for b in (z, z+hh)])
    for j in np.linspace(-.96, .96, 17):
        yy = np.array([roof+.1, CAP])
        rib(a['post'], face, yy, j*extent(yy), .04, -.05, .048)
    # Full-height foyer behind two silver legs. The actual main entrance
    # on the NE long face projects towards Shixin North Road.
    z = -1.28 if face_id == 0 else -.59
    edge = extent(base)
    a['foyer'].surface([face(np.array([-edge, edge]), h, z) for h in (-.15, base)])
    for u in (-edge, edge):
        a['post'].surface([face(u, level, np.array([z,-.45])) for level in (0.,base)])
    a['rail'].surface([face(np.array([-edge, edge]), base, b) for b in (z-.07, -.419)])
    for j in np.linspace(-edge, edge, 15):
        rib(a['rib'], face, np.array([0., base]), j, .089, z-.04, z+.24)
    for h in (3.9, 7.3, base-.26):
        a['post'].surface([face(np.array([-edge, edge]), h+dy, r)
                           for dy, r in [(0, z), (.07, -.29), (.2, -.29)]])
    if face_id == 0:
        u = np.array([-10.7, 10.7])
        a['glass'].surface([face(u, 5.8, r) for r in (-.75, 5.5)])
        a['skin'].surface([face(u, 5.8+h, r)
                           for h, r in [(.04, 5.48), (.04, 5.6), (-.41, 5.6), (-.41, 5.28)]])
        for j in np.linspace(-10.62, 10.62, 9):
            a['rib'].beams(face(j, 5.68, -.89), face(j, 5.68, 5.52), .15)
        for j in (-3.5, 0., 3.5):
            a['rail'].surface([face(j+np.array([-1.35, 1.35]), v, -.803) for v in (.09,3.97)])
            for side in (-1., 1.):
                rib(a['skin'], face, np.array([.08,4.]), j+1.35*side, .078, z, -.52)
    return a


def returns(a, w, d):
    for sx in (-1, 1):
        for sz in (-1, 1):
            def curve(y, r=1.18):
                t = np.linspace(0., np.pi/2, 7)
                return xyz(sx*(w-1.63-taper(y)+r*np.cos(t)), y,
                           sz*(d-1.63-taper(y)+r*np.sin(t)))
            h = np.r_[-.08, OFFICE][:, None]
            a['glass'].surface(curve(h), reverse=sx*sz < 0)
            a['post'].surface([curve(OFFICE[-1],1.6), curve(CAP,1.6)])
            for y in OFFICE:
                a['rail'].surface([curve(y-.32, 1.24), curve(y-.22, 1.39), curve(y, 1.39)])
            for j in [1, 3, 5]:
                a['post'].surface(np.stack([curve(h, radius)[:, j] for radius in (1.24,1.39)], 1))


def retail(a, w, d, length):
    """Separate glazed wing. Extend the two outer rails over the shop roof."""
    end = length-w-.16
    start = w+.056
    mid = (start+end)/2
    span = end-start
    a['cast'].box(mid, -1.16, 0, span-.02, 2.88, 2*d-.21)
    a['glass'].box(mid, 14.97, 0, span-.46, 29.91, 2*d-1.72)
    a['shade'].box(mid, 30.15, 0, span, .66, 2*d-.89)
    hx = np.linspace(start+.23, end-.23, 23)
    hy = np.linspace(5.3, 30.15, 7)
    for s in (-1.,1.):
        a['post'].box(hx, 15., s*(d-.79), .106, 30., .39)
        a['rib'].box(mid, hy, s*(d-.67), span-.15, .49, .45)
        a['rail'].box(mid, hy-.39, s*(d-.635), span-.12, .272, .5)
        # Continuous radiused transition to a cornice at the SE end.
        t = np.linspace(0, np.pi*.5, 13)
        x = np.r_[w+.192, w+4.2-4*np.cos(t), end-3.3, end-3.3+3.3*np.sin(t[1:]), end]
        y = np.r_[52., 36-4*np.sin(t), 32., 28.7+3.3*np.cos(t[1:]), 0.]
        q = np.stack((x,y),-1)
        v = unit(np.gradient(q, axis=0))
        mid_z = s*(d-2.59)
        for width, depth, key in [(1.79, .37, 'rib'), (1.53, .67, 'pearl')]:
            xx = x-v[:,1]*depth
            yy = y+v[:,0]*depth
            a[key].surface(np.stack([xyz(x,y,mid_z-width/2), xyz(xx,yy,mid_z-width/2),
                                     xyz(xx,yy,mid_z+width/2), xyz(x,y,mid_z+width/2)], 1))
    a['rib'].box(end-.17, hy, 0, .49, .43, 2*d-1.13)
    a['rail'].box(end-.1, 15., np.linspace(-d+.6,d-.6,19), .39, 30., .1)


def build(q):
    a = model()
    axis = unit(q[1]-q[0])
    w = .5*np.linalg.norm(q[1]-q[0])
    d = .5*np.linalg.norm(q[2]-q[1])
    wing = mapped(1020171732, 120.24941991861846, 30.23778945321284)
    length = np.ptp(wing @ axis)
    if not 80 < length < 86 or not 18 < d < w < 22:
        raise ValueError('Boya shaft or annex survey changed')
    finish(a, 'glass', (.51, .699, .76))
    finish(a, 'smoke', (.464, .637, .707))
    finish(a, 'office', (.56, .72, .83))
    finish(a, 'dusk', (.28, .395, .49))
    finish(a, 'skin', (.86, .859, .907))
    a['cast'].box(0, -1.18, 0, 2*w-.21, 2.84, 2*d-.22)
    for face_id, n in enumerate(((0,-1),(1,0),(0,1),(-1,0))):
        projection = (w,d) if n[0] == 0 else (d,w)
        elevation(a, n, *projection, face_id)
    returns(a,w,d)
    retail(a,w,d,length)
    lid = rounded_rect(w-taper(CAP)-.03, d-taper(CAP)-.03, 1.6, 6)[:-1]
    a['shade'].slab(lid, CAP-1., CAP-.62)
    strip(a['rib'], lid, [CAP-.4,CAP,CAP,CAP-.69], [.025,.025,-.245,-.245])
    return place(a, axis, q.mean(0))
