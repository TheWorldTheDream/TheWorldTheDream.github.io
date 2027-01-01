"""Four stepped over-track pavilions and the high-level set-down loop."""
import json
from zipfile import ZipFile

import numpy as np

from .geometry import (ROOT, DATUM, GRID, S, C, Assembly, V, UP, xyz, lift, lin, unit, at,
                       cumulative, rounded_rect, catmull, wgs)

# The only links sharing the set-down deck. A single longitudinal profile is
# used by the city's road compiler and by the adjoining station parapets.
LINKS = {1055890324, 1055890325, 1055890326, 1055890327, 1055890328, 1055890329,
         1055890330, 1055890332, 1055890333, 1055890334, 1055890336, 1070123394,
         1070123395, 1188577165, 1465544266, 1570965846, 1570965847}
SOURCE = 'https://zjnews.zjol.com.cn/zjnews/hznews/202104/t20210404_22341877.shtml'
DECK = 24.10


def links(roads):
    for road in roads:
        ident = str(road['properties'].get('osm_id', '')).split('/')[-1]
        if not ident.isdigit() or int(ident) not in LINKS:
            continue
        xy = V([GRID.to_xz(*p[:2]) for p in road['geometry']['coordinates']]) @ [[C, S], [-S, C]] + [-2., 10.4]
        # Common horizontal setting at the four corners; the ramp grade
        # beyond the station footprint is interpolated, not survey data.
        h = np.interp(abs(xy[:, 0]), [0., 275., 320., 607., 666.],
                      [DATUM+DECK-.01, DATUM+DECK-.01, DATUM+DECK-1., 12.3, 11.1])
        if int(ident) == 1055890328:
            # The southeast turn crosses below the tracks. Match both nodes.
            h = np.interp(cumulative(xy), [0., 25., 251., 292., 360.], [DATUM+DECK-.01, 29., 12., 10., 7.])
        yield ident, xy, h


def road_settings(roads):
    return {'roadDecks': {ident: {'source': SOURCE,
        'polylineSamples': [[*wgs(*p), round(float(alt), 4)] for p, alt in zip(xy, h)]}
        for ident, xy, h in links(roads)}}


def piers(m):
    with ZipFile(ROOT/'raw-sources/hangzhou/metro/osm.zip') as f:
        roads = json.loads(f.read('hangzhou/road.geojson'))['features']
    for ident, p, alt in links(roads):
        # Only the edge spans: the centre already has a full deck below.
        d = cumulative(p)
        stations = np.unique(np.r_[d, np.arange(0., d[-1], 16.)])
        pts = at(p, stations)
        y = np.interp(stations, d, alt)-DATUM
        can = (np.abs(pts[:, 0])>244.) & (np.abs(pts[:, 0])<680.) & (y>3.)
        for idx in np.split(np.arange(len(pts)), np.flatnonzero(np.diff(can))+1):
            if len(idx)<2 or not can[idx[0]]:
                continue
            path = pts[idx]
            n = unit(np.gradient(path, axis=0)[:, ::-1]*[-1., 1.])
            h = y[idx]-.045
            # Tapered beam with a recessed dark web under the road ribbon.
            sections = [lift(path+a*n, h+b) for a,b in [(-3.33, 0.),(-3.33, -.5),(-2.24, -.92),
                                                         (-2.24, -1.62),(2.24, -1.62),(2.24, -.92),
                                                         (3.33, -.5),(3.33, 0.)]]
            m['cast'].surface(sections)
            supports = np.arange(6., cumulative(path)[-1], 29.)
            if not len(supports):
                continue
            col = at(path, supports)
            y1 = np.interp(supports, cumulative(path), h)-1.31
            m['cast'].beams(lift(col, -2.56), lift(col, y1), .93, 8)
            m['cast'].box(col[:, 0], y1-.22, col[:, 1], 2.6, .94, 3.62)


def pavilion(m, sx, sz):
    """A set-back podium, recessed dark ribbon and two cantilevered storeys."""
    start, end = (21., 138.5) if sz>0 else (21.5, 113.6)
    z = .5*(start+end)*sz
    x = 197.*sx
    length = end-start
    m['rail'].box(x, 26.71, z, 31.2, 5.22, length-9.)
    m['foyer'].box(x, 26.82, z, 32.8, 4.98, length-10.2)
    m['pearl'].box(193.8*sx, 29.45, z, 47.1, .83, length+1.5)
    m['light'].box(sx*170.18, 29.38, z, .12, .18, length)
    colz = lin(start+5., end-5., 10)*sz
    m['pearl'].box(sx*173.32, 26.8, colz, .69, 5.35, .69)
    m['skin'].box(sx*170.72, 30.59, colz, .089, 1.68, .074)
    m['rib'].box(sx*170.72, 31.35, z, .11, .126, length)
    m['rail'].box(x, 36., z, 30.4, 13.3, length-8.47)
    for k, (h, height, width, dz, trim) in enumerate([(29.96, 3.23, 34.1, 1.45, 6.),
        (33.57, 5.12, 36.4, 2.30, 5.8), (39.04, 6.70, 36.85, -.53, .2)]):
        cx, cz = x+(k-1)*sx*.36, z+sz*dz
        size = length-trim
        mid = h+height*.5
        m['glass' if k!=1 else 'smoke'].box(cx, mid, cz, width, height, size)
        m['post'].box(cx, h-.17, cz, width-.76, .31, size-.69)
        m['skin'].box(cx, h+.089, cz, width+.32, .154, size+.32)
        m['skin'].box(cx, h+height-.075, cz, width+.30, .15, size+.30)
        for side in (-1., 1.):
            for front, span, offset in [(True, size, width), (False, width, size)]:
                bay = lin(-span*.5+.17, span*.5-.17, round(span/1.92)+1)
                # Recessed façade and folded, bright blades. The upper and
                # lower storeys have distinct glazing and reveal depths.
                def pt(u, dy, depth):
                    return xyz(cx+side*(offset*.5+depth), h+dy, cz+u) if front else xyz(
                        cx+u, h+dy, cz+side*(offset*.5+depth))
                base = [pt(bay-.074, .06, -.04), pt(bay-.074, .06, .34),
                        pt(bay+.076, .06, .45), pt(bay+.076, .06, -.04)]
                blades = np.stack(base, axis=1)
                m['rib'].surface(np.stack([blades, blades+(height-.19)*UP], axis=1))
                if k:
                    m['pearl'].panels(pt(bay[::4]-.112, .04, .464), pt(bay[::4]+.112, .04, .464),
                        pt(bay[::4]+.112, height-.04, .464), pt(bay[::4]-.112, height-.04, .464))
                    for dy in [height*.32, height*.70]:
                        m['post'].panels(pt(-span/2, dy, .064), pt(span/2, dy, .064),
                                          pt(span/2, dy+.07, .064), pt(-span/2, dy+.07, .064))
    # Inset plant screen, ribbed louvres and roof-edge parapet.
    m['post'].box(x, 45.81, z, 35.56, .26, length-1.58)
    for side in [-1., 1.]:
        m['pearl'].box(x+side*18.17, 46.03, z, .35, .94, length+.5)
        m['pearl'].box(x, 46.03, z+side*length*.5, 36.83, .94, .37)
    # Setbacks vary with the unequal widths of the two platform fields.
    m['rail'].box(x, 46.48, z+sz*.13*length, 28.3, 1.34, .58*length)
    m['skin'].box(x+lin(-13.7, 13.7, 43), 47.43, z+sz*.13*length, .36, .86, .56*length)
    m['pearl'].box(x, 47.41, z+sz*lin(-.14*length, .4*length, 9), 28.4, .28, .39)
    m['cast'].box(x, 46.07, z-sz*.286*length, 25., .43, .19*length)
    m['glass'].box(x, 46.31, z-sz*.286*length, 23.3, .17, .177*length)
    m['skin'].box(x+lin(-11., 11., 13), 46.45, z-sz*.286*length, .16, .2, .179*length)
    for side in (-1., 1.):
        m['rib'].box(x+side*15.27, 46.46, z+sz*lin(-.425*length, -.14*length, 6), 2.21, 1.14, 2.47)


def ramp(m, sx, sz):
    east = sx>0
    # Centre of the pair of OSM one-way slipways, widening into the
    # six-lane set-down zone in the building section.
    rx = 140.3 if east else 136.65
    end_x = 263. if east else 269.
    cz = ((176. if east else 179.) if sz>0 else (142. if east else 131.))
    r = 39. if sz>0 else 36.
    z0 = cz-r
    # Deck and operating field have separate levels.
    zlo = 11.35
    zhi = 152. if sz>0 else 121.
    mid = sz*(zlo+zhi)*.5
    m['paving'].box(sx*161.40, 23.15, mid, 133.94, 1.9, zhi-zlo)
    m['cast'].box(sx*224.88, 22.42, mid, 7.2, .68, zhi-zlo)
    m['pearl'].box(sx*228.35, 23.51, mid, .54, 1.52, zhi-zlo)
    m['rib'].box(sx*228.42, 24.75, mid, .17, .16, zhi-zlo)
    m['skin'].box(sx*228.42, 24.42, sz*lin(zlo, zhi, 39), .085, .8, .082)
    a = lin(0., np.pi/2, 26)
    arc = np.vstack([[[rx, 0.],[rx, z0-38.],[rx, z0-14.]],
                     np.c_[rx+r*(1.-np.cos(a)), z0+r*np.sin(a)],
                     [[rx+r+26., cz], [end_x-19., cz], [end_x, cz]]])
    p = arc*[sx, sz]
    n = unit(np.gradient(arc, axis=0)[:, ::-1]*[1., -1.])*[sx, sz]
    wide = np.r_[19.75, 19.75, 18.8, 18.5-8.8*np.sin(a)**1.3, 9.4, 8.9, 8.35]
    if sx<0:
        wide -= np.r_[0., 0., 0., 4.1*np.sin(a)**2, 4., 4., 4.]
    elif sz>0:
        # Hold the inside edge and pull the parapet in as the lanes merge
        # past tower A. Both OSM lane centrelines remain on the pavement.
        pull = 1.88*np.exp(-((arc[:,0]-167.)/23.)**4)
        wide -= pull
        p += n*pull[:,None]
    def edge(w):
        return p+n*np.asarray(w)[..., None]
    # The road ribbon lies inside the structural slab at high detail.
    m['road'].surface([lift(edge(-wide), 24.186), lift(edge(wide), 24.186)], sx*sz<0)
    m['cast'].surface([lift(edge(-wide-.12), 22.14), lift(edge(wide+.12), 22.14)], sx*sz>0)
    for s in (-1., 1.):
        e = edge(s*(wide+.11))
        m['cast'].wall(e[2:], 22.14, 24.17)
        m['pearl'].wall(e[5:], 24.17, 24.97)
        m['rib'].tube(lift(e[5:], 24.97), .112, 4, axis=UP)
        m['skin'].tube(lift(e[5:], 25.36), .067, 4, axis=UP)
        m['post'].beams(lift(e[5:], 24.94), lift(e[5:], 25.36), .073)
        m['pearl'].surface([lift(edge(s*(wide-.46)), 24.21), lift(edge(s*(wide-.28)), 24.21)])
        for k in (1, 2, 3, 4):
            line = edge(s*wide*(k-.5)/5.)
            d = np.arange(.44, cumulative(line)[-1]-2.4, 6.6)
            a0, b0 = at(line, d), at(line, d+2.4)
            perp = unit((b0-a0)[:, ::-1]*[-1., 1.])*.084
            m['pearl'].panels(lift(a0-perp, 24.219), lift(a0+perp, 24.219),
                              lift(b0+perp, 24.219), lift(b0-perp, 24.219))
    # Cross girders, lamp brackets, topped columns.
    beams = p[[18, 25, 29, 30]]
    m['cast'].beams(lift(beams, -2.68), lift(beams, 22.51), 1.27, 10)
    m['cast'].box(beams[:,0], 21.78, beams[:,1], 3.4, 1.02, 5.45)
    lamp = edge(-wide-.08)[9:-1:6]
    m['skin'].beams(lift(lamp, 24.7), lift(lamp, 31.36), .097, 6)
    m['light'].box(lamp[:,0], 31.4, lamp[:,1], 1.04, .17, .25)
    # Two slender drop-off canopies, chamfered tips, glazed centre strips.
    for j, cx in enumerate([rx, rx+17.76]):
        lo, hi = 12.36, z0-(16. if j==0 else 10.)
        centre = sx*cx
        locations = [(-4.0, 30.07), (-4.3, 30.37), (-4.22, 30.78), (-1.56, 30.88),
                     (1.56, 30.88), (4.22, 30.78), (4.30, 30.37), (4., 30.07),
                     (.84, 29.12), (-.84, 29.12), (-4., 30.07)]
        cap = V(locations)
        for dd in (lo, hi):
            width = 1. if dd==lo else .61
            q = xyz(centre+width*cap[:,0], cap[:,1], sz*dd)
            end_point = xyz(centre, 30., sz*dd)
            cap_faces = np.c_[np.arange(len(q)-1), np.arange(1, len(q)), np.full(len(q)-1, len(q))]
            m['skin'].add_mesh(np.vstack([q, end_point]), cap_faces)
        end = xyz(centre+.61*cap[:, 0], cap[:, 1], sz*hi)
        body = xyz(centre+cap[:, 0], cap[:, 1], sz*(hi-4.))
        start = xyz(centre+cap[:, 0], cap[:, 1], sz*lo)
        for label, i, k in [('pearl', 0, 3), ('glass', 3, 4), ('pearl', 4, 7), ('skin', 7, 10)]:
            m[label].surface([v[i:k+1] for v in (start, body, end)])
        posts = sz*lin(lo+3., hi-4., 7)
        m['skin'].box(centre, 26.76, posts, .53, 5.34, .61)
        m['light'].box(centre-4.25, 30.48, sz*(lo+hi-4.)*.5, .18, .09, hi-lo-4.)
        m['paving'].box(centre, 24.27, sz*(lo+hi)*.5, 2.8, .25, hi-lo)
    z = 38.25*sz
    m['pearl'].box(140.4*sx, 31., z, 47.8, .76, 14.2)
    m['sky'].box(140.4*sx, 31.42, z, 44.1, .13, 8.65)
    m['pearl'].box(lin(119., 161., 12)*sx, 31.55, z, .18, .19, 9.46)
    # Exterior terraces facing the exposed tracks.
    z = (zhi-2.1)*sz
    m['pearl'].box(199.*sx, 24.28, z, 58., 1., .29)
    m['skin'].box(199.*sx, 25.08, z, 58., .15, .15)
    m['skin'].box(lin(170., 228., 24)*sx, 24.85, z, .12, .51, .12)
    m['glass'].box(220.35*sx, 26.9, sz*23.6, 6.27, 5.8, 21.5)
    m['pearl'].box(220.5*sx, 29.86, sz*23.6, 7.1, .49, 22.1)
    m['rib'].box(223.56*sx, 26.91, sz*lin(13.2, 33.9, 11), .22, 5.6, .14)


def apron():
    m = Assembly()
    for sx in (-1, 1):
        for sz in (-1, 1):
            pavilion(m, sx, sz)
            ramp(m, sx, sz)
    piers(m)
    return m
