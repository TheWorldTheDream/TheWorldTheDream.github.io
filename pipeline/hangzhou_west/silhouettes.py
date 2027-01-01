"""Small, independent fallbacks for an unbroken skyline during streaming.

Only a reviewed source replacement may suppress a low prism. An additional
asset from an architectural plan (Yunmen A–D) never removes an OSM building.
"""
import numpy as np
import shapely as sh

from . import efc, efc_live, efc_usa, forecourt, gate, roof, towers
from .geometry import V, ROTATE, Skin, lift, lin, xyz, rounded_rect
from .models import ASSETS, anchor

IVORY = (.79, .81, .82)
GLAZING = (.178, .30, .405)
SILVER = (.432, .51, .582)
DARK = (.071, .15, .236)
SLATE = (.235, .28, .33)


class Proxy(Skin):
    def __init__(self, key):
        super().__init__('landmark_proxy__'+ASSETS[key].slug, double_sided=True,
                         use_vertex_color=True, metallic=.08, roughness=.71)
        self.shade = IVORY

    def tint(self, colour):
        self.shade = colour
        return self

    def add_mesh(self, pos, idx, nor=None, uv=None, col=None):
        super().add_mesh(pos, idx, nor=nor, uv=uv, col=self.shade)

    def register(self, key, enu):
        az = efc.rotation(efc.SITES[key][2]) if key in efc.SITES else ROTATE
        lon, lat, y = anchor(key)
        x, z = enu.to_xz(lon, lat)
        self.positions = [(p @ az + [x, y, z]).astype('f') for p in self.positions]
        self.normals = [(n @ az).astype('f') for n in self.normals]


def terminal(m):
    m.tint(GLAZING).box(0., 18., 4., 193., 41., 295.)
    for s in (-1, 1):
        for t in (-1, 1):
            u = lin(0, 122.5, 10)
            z = lin(0, 1, 13)[:, None]*np.where(u > 104., 102., roof.extent(u, t))
            skin = xyz(u*s, roof.top(u, z*t), z*t)
            m.tint(IVORY).surface(skin, reverse=s*t>0)
            m.tint(SILVER).surface([skin[-1]-[0, 3, 0], skin[-1]], reverse=s*t>0)
            # Cruciform light and a separate deep-blue collector field.
            p = roof.ARM[::2]
            if p[-1, 0] != roof.EAST:
                p = np.vstack([p, roof.ARM[-1]])
            strips = lin(0., 1., 8)[:, None]
            arc = np.stack([p[:, 0]*s+strips*0, p[:, 1]*t*strips], axis=2)
            m.tint(GLAZING).surface(roof.point(arc, sky=True), reverse=s*t>0)
            pu = lin(26., 100., 7)
            pv = lin(22., 104., 7)[:, None]
            m.tint(DARK).surface(xyz(pu*s, roof.top(pu, pv*t)+1.25, pv*t), reverse=s*t>0)


def hub_part(key, m):
    if key == 'station':
        terminal(m)
    elif key == 'rail':
        for lo, hi in [(-121., -11.55), (11.55, 152.)]:
            m.tint(SLATE).box(0., 10.95, (lo+hi)/2, 456., 1.84, hi-lo)
        for z in lin(29.6, 145., 6):
            m.tint(DARK).box(0, 12.36, z-10., 585., .58, 5.2)
    elif key == 'apron':
        for sign in (-1, 1):
            for z, d in ((79.75, 117.5), (-67.55, 92.1)):
                m.tint(SILVER).box(167.*sign, 22., z, 119., 4.4, d+8.)
                m.tint(GLAZING).box(197.*sign, 33., z, 31., 18., d-8.)
                m.tint(IVORY).box(195.*sign, V([29.4, 35., 42.6]), z, 45., 1.24, d+2.)
    elif key == 'gate':
        cut = V(gate.SOUTH)
        contour = np.vstack([cut, [90., -2.53], [90., 79.9], [-90., 79.9], [-90., -2.53]])
        temp = Proxy('gate')
        temp.tint(SILVER).slab(contour, -30., 30.)
        # Extrusion axis along the line of sight through Cloud Gate.
        m.tint(SILVER)
        for p, idx in zip(temp.positions, temp.indices):
            m.add_mesh(p[:, [0, 2, 1]]*[1, 1, -1], idx-idx.min())
    elif key in ('A', 'B'):
        levels = [-2.67, 80., 180., 250., 280.] if key == 'A' else [-2.67, 88., 200., 270., 288., 298., 300.]
        rows = [towers.plan(key, y, 4, 2) for y in levels]
        m.tint(GLAZING).surface([lift(p, y) for y, p in zip(levels, rows)], True)
        m.tint(SLATE).slab(rows[-1], levels[-1]-.19, levels[-1], False)
        m.tint(SILVER).surface(np.stack([lift(V(rows)[:, ::3], V(levels)[:, None]),
                                        lift(V(rows)[:, ::3]*1.034, V(levels)[:, None])], axis=2)
                               .transpose(1, 0, 2, 3))
        for i in range(1, len(levels)-1):
            m.tint(SILVER).wall(rows[i]*1.01, levels[i]-.64, levels[i]+.64)
        if key == 'A':
            u = lin(0, np.pi, 19)
            s = np.sin(u)
            for z in (-1, 1):
                curve = xyz(21.*np.cos(u), 279.+36.8*s, z*(16.-7.*s))
                m.tint(SILVER).tube(curve, 4.18, 6, axis=V([0., 0., 1.]))
    elif key in ('C', 'D'):
        p = sh.Polygon(forecourt.flank_plan(key)).simplify(1.3)
        m.tint(DARK).slab(p, -2.68, 209., False)
        m.tint(SILVER).slab(p, 209., 213., False)
    else:
        for s in (-1, 1):
            m.tint(SILVER).box(133.*s, 9.3, 86., 52., 23.8, 89.)
            m.tint(GLAZING).box(104.*s, 7.1, 20., 24., 18.8, 68.)
            m.tint(GLAZING).box(167.*s, 7.1, 62., 75., 18.8, 21.)


def efc_part(key, m):
    if key == 'live':
        m.tint(SILVER).box(25., 10.81, 35., 86.2, 9.85, 31.6)
        m.tint(IVORY).box(25., 15.5, 40., 86.2, .75, 42.)
        m.tint(IVORY).slab(rounded_rect(48., 18.81, 17.9, 6, -126.23, 36.12), -2.5, 17.)
        for x, z, w, d in [(-156., -78., 49., 59.), (116., -66., 18., 112.),
                             (176., 53., 45., 24.), (87., -112., 44., 25.)]:
            m.tint(SILVER).box(x, 6., z, w, 17., d)
        return
    h = ASSETS[key].height
    if key == 'T8':
        w, d = efc_live.BLOCKS[key]
        m.tint(GLAZING).box(0., (h-2.6)*.5, 0., w, h+2.6, d)
        m.tint(SILVER).box(0., lin(12., h-2., 18), 0., w+.56, .41, d-.24)
        m.tint(GLAZING).box(-w*.5-1.77, 37.8, 0., 3.68, 35.1, d-2.98)
        m.tint(IVORY).box(V([-6.48,6.48]), 85., -d*.5-.26, 10.94, 130., .53)
        return
    if key in ('T1', 'T3'):
        w, d = efc_live.BLOCKS[key]
        m.tint(DARK).box(0., (h-2.6)*.5, 0., w, h+2.6, d)
        m.tint(GLAZING).box(0., 54., 0., w+.024, 82., d+.024)
        m.tint(SLATE).box(0., lin(15., 94., 13), 0., w+.73, .44, d+.73)
        m.tint(SILVER).box(w*.5+1.64, 8., 0., 6.1, .54, 15.9)
        return
    if key == 'T7':
        m.tint(GLAZING).slab(efc.T7_PLAN, -2.62, h, False)
        m.tint(IVORY).box(lin(-40.9, 40.9, 5), h/2, 0., 1.5, h, 26.4)
        m.tint(SILVER).box(0., lin(17., h-2, 20), 0., 84., .94, 24.99)
        return
    uk = key in ('T2', 'T6')
    base = efc.PLAN if uk else efc_usa.plan(key)
    cap = 19.2 if uk else 7.6
    m.tint(DARK).slab(base, -2.6, h-cap, False)
    m.tint(GLAZING).slab(base, h-cap, h, False)
    if uk:
        for s in (-1, 1):
            m.tint(IVORY).box(V([-21.9, 21.9]), h/2, s*21., 1.34, h, 1.45)
            m.tint(SILVER).box(s*27., h/2, V([-6., 6.]), 1.11, h, .66)
            m.tint(SILVER).box(0., lin(16., 201., 18), s*21.3, 42.7, .68, .76)


def fallback(enu, features):
    ids = {str(f['properties']['osm_id']).split('/')[-1] for f in features}
    replaced = {str(i) for a in ASSETS.values() for i in a.osm}
    # Both ensembles belong to the same full-region and tile inventory.
    # The outside-only context must not re-introduce district copies.
    if not ids.intersection(replaced):
        return None
    if not replaced <= ids:
        raise ValueError(f'Incomplete Hangzhou landmark tile, missing {sorted(replaced - ids)}')
    layers = []
    for key in ASSETS:
        layer = Proxy(key)
        (efc_part if key in efc.SITES else hub_part)(key, layer)
        layer.register(key, enu)
        layers.append(layer)
    return replaced, layers, max(a.height for a in ASSETS.values())
