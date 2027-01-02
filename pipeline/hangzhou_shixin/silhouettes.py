"""Share the measured assemblies' plans with the textureless streaming layer.

Keep a vertex-colour mesh per independently streamed GLB so the viewer
can retire each proxy when its corresponding hero arrives.
A secondary footprint under a shop or a needle on a roof must not turn a
whole complex into a prism with the height of its highest point.
"""
import json
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapely as sh
from hangzhou_west.geometry import Skin, lift
from shapely.geometry import Polygon

from . import (
    agriculture,
    baosheng,
    ganghui,
    hemeijia,
    jiajing,
    kaiyuan,
    lvdu,
    mingcheng,
    minshang,
    tailong,
    wanhe_residence,
    yunzhen,
)
from .profiles import close, in_parent, mapped
from .sites import SITES


class Skyline(Skin):
    def __init__(self, slug):
        super().__init__('landmark_proxy__'+slug, double_sided=True,
                         use_vertex_color=True, metallic=.08, roughness=.71)

    def orient(self, origin, u, mirror_width=None):
        x, z = u
        self.delta = self.anchor + lift(origin, 0.)
        self.rotation = np.array([[x, 0., z], [0., 1., 0.], [-z, 0., x]])
        self.flip = mirror_width is not None
        if self.flip:
            self.delta += mirror_width*self.rotation[0]
            self.rotation[0] *= -1.

    def tint(self, colour):
        self.shade = colour
        return self

    def add_mesh(self, pos, idx, nor=None, uv=None, col=None):
        if self.flip:
            idx = np.asarray(idx).reshape(-1, 3)[:, ::-1]
        if nor is not None:
            nor = nor @ self.rotation
        super().add_mesh(pos @ self.rotation + self.delta, idx, nor=nor, col=self.shade)


def hotel(m, q):
    center, axis, g = kaiyuan.frame(q)
    m.orient(center, axis)
    outline, _ = kaiyuan.courtyard(g)
    m.tint((.384, .248, .17)).slab(Polygon(outline).simplify(.48), -2.58, kaiyuan.PODIUM, False)
    h = kaiyuan.LEVELS[-1]
    ring = kaiyuan.boxring(kaiyuan.WIDTH/2, kaiyuan.DEPTH/2)
    m.tint((.594, .489, .364)).slab(ring, kaiyuan.PODIUM, h, False)
    # Preserve the rear lift banks and the shadow gaps seen from the river.
    m.tint((.117, .137, .138))
    m.box(np.array([-4.52, 4.52]), 76.95, 22., 6.8, 111.5, 5.61)
    m.box(0., np.array([kaiyuan.LEVELS[11], kaiyuan.LEVELS[26]])-1.9, 0.,
          kaiyuan.WIDTH+.29, 3.5, kaiyuan.DEPTH+.29)
    m.tint((.728, .455, .137))
    for lo, hi, base, inner, outer in kaiyuan.crown_steps():
        m.surface([lift(close(kaiyuan.boxring(*ext)), y)
                   for y, ext in [(lo, base), (hi, outer), (hi, inner)]], reverse=True)
    m.box(0., 206.74, 0., 3.42, .33, 3.42)
    m.box(0., (206.9+kaiyuan.HEIGHT)/2, 0., .58, kaiyuan.HEIGHT-206.9, .58)


def world_trade(m, q, west):
    origin, axis, w, d, back, depth = lvdu.frame(q, west)
    ring, _, _ = lvdu.elevations(w, d, back, depth)
    m.orient(origin, axis, w if west else None)
    outline = Polygon(ring).simplify(.78)
    m.tint((.239, .258, .242)).slab(outline, -2.58, lvdu.LEVELS[3], False)
    m.tint((.16, .431, .345)).slab(outline, lvdu.LEVELS[3], 98.26, False)
    m.tint((.505, .564, .543))
    ends = np.array([16., w-1.8])
    m.box(ends.mean(), 103.8, 5.68, np.ptp(ends)+5.93, .84, 9.34)
    m.box(ends.mean(), 103.78, -.55, np.ptp(ends), 1.89, 1.94)
    m.box(ends, 101., 4.32, 2.72, 6., 3.14)
    m.box(ends, 101.72, -.55, 3.46, 8.4, 3.46)
    m.box(ends, (105.92+lvdu.HEIGHT)/2, -.55, .57, lvdu.HEIGHT-105.92, .57)
    if not west:
        arcade, _, heel = lvdu.arcade_plan(q, origin, axis)
        m.tint((.314, .228, .18)).slab(Polygon(arcade).simplify(.56), -2.6, 17.94, False)
        m.slab(heel, -2.56, 14.33, False)


def pierce(m, q, height, parent, *children):
    """Use the same cut-outs in a textureless tile as in the physical podium."""
    m.orient(np.zeros(2),(1.,0.))
    removed = sh.union_all([Polygon(p) for p in in_parent(q,parent,*children)])
    base = Polygon(q).difference(removed.buffer(.095,join_style='mitre'))
    for part in sh.get_parts(base):
        if part.area>1:
            m.tint((.35,.322,.27)).slab(part,-2.6,height,False)


def blossom(m, q):
    m.orient(np.zeros(2),(1.,0.))
    ring = np.vstack([arc[:-1] for arc,_ in baosheng.edges(q)])
    m.tint((.427,.362,.274)).slab(ring,-2.62,baosheng.PUBLIC,False)
    m.tint((.314,.353,.392)).slab(ring,baosheng.PUBLIC,baosheng.SCREEN,False)
    crown = Polygon(ring).buffer(-.493)
    m.tint((.184,.23,.294)).slab(crown,baosheng.SCREEN,baosheng.CAP,False)


def bank(m, q):
    m.orient(np.zeros(2),(1.,0.))
    rect = tailong.plan(q)
    levels = [-2.63,0.,tailong.BASE,tailong.LEVELS[11],tailong.LEVELS[12],
              tailong.LEVELS[27],tailong.LEVELS[28],158.,tailong.PLANT,tailong.HEIGHT-.16]
    low = tailong.ring(rect,0.)
    for start, end in pairwise(levels):
        high = tailong.ring(rect,end)
        vent = start in tailong.LEVELS[np.array(tailong.REFUGE)-1]
        m.tint((.081,.117,.156) if vent else (.151,.284,.369))
        m.surface([lift(close(low),start),lift(close(high),end)],reverse=True)
        low = high
    m.tint((.122,.139,.178)).slab(low,levels[-1],tailong.HEIGHT,False)


def hemeijia_one(m, q):
    """Both OSM wings of the bent slab stream and retire as one unit."""
    from .residence import frame
    west, = in_parent(q, hemeijia.EAST_WING, hemeijia.WEST_WING)
    h = hemeijia.height(26)
    m.orient(np.zeros(2),(1.,0.))
    m.tint((.243,.216,.186)).slab(hemeijia.hinge(q,west),-2.61,h-1.98,False)
    for part in (q,west):
        center, u, w, d = frame(part,1)
        m.orient(center,u)
        r = h-hemeijia.HEAD
        m.tint((.122,.191,.239)).box(0.,(r-2.6)/2,0.,2*w-.33,r+2.6,2*d-.48)
        m.tint((.625,.547,.43))
        m.box(np.linspace(-w+.42,w-.42,9),r/2,0.,.923,r,2*d)
        m.box(np.array([-w+.33,w-.33]),r/2,0.,.671,r,2*d-.154)
        m.box(0.,h-hemeijia.HEAD/2,0.,2*w-.112,hemeijia.HEAD,2*d-.294)
        m.tint((.38,.32,.272))
        m.box(0.,np.linspace(hemeijia.LOBBY,r,36)[::2]-.215,0.,2*w+.08,.434,2*d-.169)


def exchange(m, q):
    m.orient(np.zeros(2),(1.,0.))
    m.tint((.327,.351,.368)).slab(q,-2.63,ganghui.BASE_TOP,False)
    cuts=ganghui.SECTION[[0,7,8,20,21,-1]]
    for i, (a, b) in enumerate(pairwise(cuts)):
        m.tint((.073,.111,.142) if i%2 else (.099,.192,.272)).slab(q,a,b,False)
    # A shaft with a clearly separate screen does not need a full-height
    # second box while streaming.
    m.tint((.106,.141,.167)).slab(Polygon(q).buffer(-.12,join_style='mitre'),
                                  ganghui.DECK,ganghui.CAP,False)


PLANS = {
    **{name: ((str(k),), jiajing.proxy, (k,)) for k, name in jiajing.HOUSES.items()},
    mingcheng.GOLD_ID: ((str(mingcheng.GOLD),), mingcheng.gold_proxy, ()),
    **{row[0]: ((str(k),), mingcheng.slab_proxy, (k,)) for k, row in mingcheng.SLABS.items()},
    agriculture.PODIUM: ((str(agriculture.BASE),), agriculture.proxy, (agriculture.BASE,)),
    **{name: ((str(k),), agriculture.proxy, (k,)) for k, name in agriculture.NAMES.items()},
    'wanhe-residence-court': (('581869876',), wanhe_residence.proxy, (76,)),
    'wanhe-residence-east': (('581869877',), wanhe_residence.proxy, (77,)),
    'wanhe-residence-north': (('581869878',), wanhe_residence.proxy, (78,)),
    'yunzhen-northwest': ((str(yunzhen.NW),), yunzhen.proxy, (True,)),
    'yunzhen-southeast': ((str(yunzhen.SE),), yunzhen.proxy, (False,)),
    minshang.SLUG: ((str(minshang.SOURCE),), minshang.proxy, ()),
    'hz-tall-xiaoshan-116-605017672': (('605017672',), exchange, ()),
    'hz-tall-xiaoshan-020-605017674': (('605017674',), exchange, ()),
    'ganghui-retail': (('605017675',),pierce,(float(ganghui.BASE_TOP), ganghui.BASE,
                                            ganghui.NORTH, ganghui.SOUTH)),
    hemeijia.identity(26): ((str(hemeijia.EAST_WING), str(hemeijia.WEST_WING)), hemeijia_one, ()),
    'hz-xs-refined-416-605026697': (('605026697',), bank, ()),
    'tailong-bank-base': (('1019977194',), pierce, (tailong.BASE,tailong.ANNEX,tailong.BANK)),
    'hz-xs-refined-406-605026698': (('605026698',), blossom, ()),
    'hz-tall-xiaoshan-348-605026699': (('605026699',), pierce,
                                    (23.,baosheng.BASE,baosheng.MAIN,baosheng.ANNEX)),
    'new-century-grand-hotel': (('544319782',), hotel, ()),
    'lvdu-world-trade-west': (('1010851633',), world_trade, (True,)),
    'lvdu-world-trade-east': (('1010851634', '1010851635'), world_trade, (False,)),
}


def tile_sites(bounds):
    w, s, e, n = bounds
    return [k for k, site in SITES.items()
            if w <= site.pivot[0] < e and s <= site.pivot[1] < n]


def fallback(enu, features, registry=None, *, district=False, tile_bounds=None):
    ids = {str(f['properties']['osm_id']).split('/')[-1] for f in features}
    hits = [key for key, (ways, _, _) in PLANS.items() if ids.intersection(ways)]
    supplemental = list(SITES) if district else (tile_sites(tile_bounds) if tile_bounds else [])
    if not hits and not supplemental:
        return None
    metro = registry is None
    if registry is None:
        path = Path('asia/china/zhejiang/hangzhou/xiaoshan/landmarks/registry.json')
        registry = json.loads(path.read_text(encoding='utf-8'))
    rows = {r['id']: r for r in registry['landmarks']}
    replaced, layers = set(), []
    for key in hits:
        ways, build, args = PLANS[key]
        row = rows[key]
        if (set(ways) != set(row['replacesOsmIds']) or not ids.issuperset(ways)
                or replaced.intersection(ways)):
            raise ValueError(f'Incomplete or ambiguous silhouette sources for {key}')
        replaced.update(ways)
        x, z = enu.to_xz(row['lon'], row['lat'])
        m = Skyline(key)
        grade = row.get('metroBaseAltM', row['baseAltM']) if metro else row['baseAltM']
        m.anchor = np.array([x, grade, z])
        build(m, mapped(ways[0], row['lon'], row['lat']), *args)
        layers.append(m)
    if supplemental:
        from .hangfachang import skyline
        for key in supplemental:
            if key not in rows:
                continue
            row = rows[key]
            if row['replacesOsmIds'] or row.get('footprintSource') != 'photo-estimate':
                raise ValueError(f'{key}: review new source ownership')
            x, z = enu.to_xz(row['lon'], row['lat'])
            m = Skyline(key)
            m.anchor = np.array([x, row['metroBaseAltM' if metro else 'baseAltM'], z])
            skyline(m, key, SITES[key], metro=metro)
            hits.append(key)
            layers.append(m)
    return (replaced, layers, max(rows[key]['heightM'] for key in hits)) if hits else None
