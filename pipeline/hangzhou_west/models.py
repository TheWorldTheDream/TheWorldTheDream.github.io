"""One key per physical building, or a non-counting supporting component."""
from dataclasses import dataclass

from . import efc, efc_live, efc_north, efc_usa, efc_wecan, forecourt, gate, station, towers, apron, rail
from .geometry import wgs, CENTRES, GATE_Z, DATUM


@dataclass(frozen=True)
class Asset:
    slug: str
    cn: str
    en: str
    category: str
    height: float
    floors: int | None
    osm: tuple
    # Distance, pitch and orbit from the south. The registry stores degrees.
    view: tuple
    counts: bool = True


ASSETS = {
    'station': Asset('hangzhou-west-station', '杭州西站', 'Hangzhou West Railway Station',
                     'station', 57.06, None, (1006124832, 1084433425), (698, 53, 143)),
    'apron': Asset('hangzhou-west-station-approach', '杭州西站 · 高架落客与站侧楼',
                   'West Station elevated forecourt and side pavilions',
                   'transport', 47.86, None, (1084433402, 1084433404, 1084433405, 1084433406,
                                            1084433417, 1084433418, 1084433419), (784, 39, 119), False),
    'rail': Asset('hangzhou-west-platforms', '杭州西站 · 高架站场', 'West Station viaduct and platforms',
                  'bridge', 22.51, None, (), (975, 27, 64), False),
    'gate': Asset('hangzhou-west-cloud-gate', '杭州西站 · 云门', 'Hangzhou West Cloud Gate',
                  'commercial', 80., 14, (1070123393,), (335, 14, 6)),
    'A': Asset('yunmen-centre-tower-a', '云门中心 A 塔（金手指）', 'Yunmen Centre A',
               'tower', 320., 61, (), (705, 9, 356)),
    'B': Asset('yunmen-centre-tower-b', '云门中心 B 塔', 'Yunmen Centre B',
               'tower', 300., 68, (), (704, 12, 12)),
    'C': Asset('yunmen-centre-tower-c', '云门中心 C 塔', 'Yunmen Centre C',
               'tower', 213., 49, (), (444, 19, 327)),
    'D': Asset('yunmen-centre-tower-d', '云门中心 D 塔', 'Yunmen Centre D',
               'tower', 213., 49, (), (444, 19, 31)),
    'plaza': Asset('yunmen-centre-terraces', '云门中心 · 南广场与裙楼', 'Yunmen Centre south plaza',
                   'commercial', 23.48, 4, (), (545, 44, 20), False),
    # Retain the original public anchor. T6 is the west tower, on plot 84.
    'T6': Asset('efc-british-centre-source-tower', '欧美金融城 · 英国中心西座 T6',
                'EFC UK Centre West T6', 'tower', 220., 46, (641923497,), (533, 14, 328)),
    'T2': Asset('efc-uk-centre-t2', '欧美金融城 · 英国中心东座 T2',
                'EFC UK Centre East T2', 'tower', 220., 46, (641923475,), (431, 13, 0)),
    'T7': Asset('efc-australia-centre-t7', '欧美金融城 · 澳洲中心南楼 T7',
                'EFC Australia Centre South T7', 'tower', efc.T7_H, 43, (641923496,), (413, 17, 324)),
    'T8': Asset('efc-australia-centre-t8', '欧美金融城 · 澳洲中心北楼 T8',
                'EFC Australia Centre North T8', 'tower', efc_north.HEIGHT, 33, (1527147976,), (267, 19, 236)),
    'T4': Asset('efc-us-centre-t4', '欧美金融城 · 美国中心 T4',
                'EFC US Centre T4', 'tower', 182., 42, (641923474,), (345, 23, 258)),
    'T5': Asset('efc-us-centre-t5', '欧美金融城 · 美国中心 T5',
                'EFC US Centre T5', 'tower', 108., 25, (641923473,), (206, 22, 205)),
    'T1': Asset('efc-wecan-t1', '欧美金融城 · 万创国际 T1',
                'EFC WECAN T1', 'tower', 100., 26, (641923484,), (224, 17, 32)),
    'T3': Asset('efc-wecan-t3', '欧美金融城 · 万创国际 T3',
                'EFC WECAN T3', 'tower', 100., 26, (641923476,), (202, 42, 64)),
    'live': Asset('efc-live-galleries', '欧美金融城 · 欧美广场与景兴路连廊',
                  'EFC LIVE and Jingxing Road galleries', 'commercial', 21.56, None,
                  (20827685, 1527147973, 1449306779), (170, 22, 17), False),
}

RANKED = ('A', 'B', 'AUX', 'T6', 'T2', 'C', 'D', 'T4', 'T5', 'T1', 'T3')


def anchor(key):
    if key in efc.SITES:
        return *efc.wgs(key), efc.DATUM
    x, z = CENTRES.get(key, (0, 0))
    if key not in {'station', 'apron', 'rail'}:
        z += GATE_Z
    return *wgs(x, z), DATUM


def build(key):
    if key in ('A', 'B'):
        return towers.principal(key)
    if key in ('C', 'D'):
        return forecourt.wing(key)
    if key in ('T2', 'T6'):
        return efc.twin(key)
    if key in ('T4', 'T5'):
        return efc_usa.office(key)
    if key in ('T1', 'T3'):
        return efc_wecan.apartment(key)
    return {'station': station.station, 'apron': apron.apron, 'rail': rail.field,
            'plaza': forecourt.forecourt, 'gate': gate.gate, 'T7': efc.australia,
            'T8': efc_north.north, 'live': efc_live.mall}[key]()
