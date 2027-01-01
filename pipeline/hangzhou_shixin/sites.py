"""Georeference photographed buildings absent from the ground-level extract.

The dimensions in this file are estimates in the corridor's local grid. A
mapped retail or residential tract is a control, never a building footprint.
Do not add these polygons to OSM, infer a cutout or use them as surveyed
scale drawings. Keep the district and unified-city terrain datums separate.
"""

from dataclasses import dataclass

import numpy as np
import shapely as sh
from shapely.geometry import Polygon, shape, mapping

from build_region import LocalENU

GRID = LocalENU(120.25, 30.18)


@dataclass(frozen=True)
class Site:
    x: float
    z: float
    azimuth: float  # degrees north of east for local +X
    bounds: tuple  # extents in the building frame, relative to tower
    plot: int
    controls: tuple
    grade: float  # ground under district terrain-mid, metres
    city_grade: float  # same location on metro terrain-mid
    low_grade: float  # minimum sampled over the standalone district's coarse mesh
    note: str

    @property
    def axis(self):
        a = np.radians(self.azimuth)
        return np.array([np.cos(a), -np.sin(a)])

    @property
    def pivot(self):
        return (
            round(GRID.lon0 + self.x / GRID.m_per_lon, 9),
            round(GRID.lat0 - self.z / GRID.m_per_lat, 9),
        )

    @property
    def ring(self):
        x, z = self.axis
        l, n, r, s = self.bounds
        return np.array([[l, n], [r, n], [r, s], [l, s]]) @ np.array([[x, z], [-z, x]])

    @property
    def polygon(self):
        return Polygon(self.ring + [self.x, self.z])

    @property
    def envelope(self):
        local = LocalENU(*self.pivot)
        ring = np.round(self.ring / [local.m_per_lon, -local.m_per_lat] + self.pivot, 9)
        return mapping(Polygon(ring))

    @property
    def urls(self):
        return [f'https://www.openstreetmap.org/way/{n}' for n in (self.plot, *self.controls)]

    @property
    def audit(self):
        return dict(
            method='按市心中路走向、地块界线、地铁出入口和街面照片估算平面。'
            '没有可替换的 OSM 地上楼体，不把杭发厂地下车站或整个地块当成建筑。'
            '半径 0.25 米仅作登记提示。',
            controls=self.urls,
            observation=self.note,
            envelopeType='estimated-envelope',
            envelopeWGS84=self.envelope,
            localOriginWGS84=[GRID.lon0, GRID.lat0],
            axisNorthOfEastDeg=self.azimuth,
            dimensionsM=np.round(np.subtract(self.bounds[2:], self.bounds[:2]), 2).tolist(),
            metroBaseAltM=self.city_grade,
            groundMethod='分别读取原区块和连片城市中景地形的地坪高度，保留两套高程和原有地形。',
        )


ALIGNED = (
    '以商场西面大板分缝、A 座格栅的三角点、南端橱窗转角和 B 座女儿墙为同名点，'
    '比对沿市心中路拍摄的五个机位。结合 C1、C2 口及北侧车道约束估计比例，'
    '平面位置和高度均可能相差数米。A、B 座之间保留通道，共享中庭由 A 座提供。'
)

SITES = {
    'inlong-tower-a': Site(
        1343.0,
        678.0,
        1.7,
        (-62.0, -22.3, 45.0, 44.8),
        875625697,
        (1027019550, 1027019547),
        8.2,
        12.73,
        4.9,
        ALIGNED,
    ),
    'inlong-tower-b': Site(
        1333.4,
        793.18,
        1.7,
        (-51.0, -56.35, 56.0, 13.2),
        875625697,
        (1027019549, 1027019550),
        11.05,
        13.08,
        5.4,
        ALIGNED,
    ),
    'wangjiaocheng-gold': Site(
        1117.0,
        816.0,
        1.7,
        (-23.8, -10.3, 32.0, 44.9),
        618130960,
        (1027019548, 1027019558),
        6.65,
        12.56,
        4.9,
        '以东侧街拍的 27 毫米等效焦距、B 口、路缘和临街约 56 米宽的影院立面'
        '估算内退塔楼位置。照片使用基站定位，只取作视点近似值。',
    ),
}


def validate_sites(buildings, roads, sites):
    """A later OSM import must not silently add a second copy of the building."""
    if not sites:
        return
    plans = [(slug, SITES[slug].polygon) for slug in sites]
    for i, (key, p) in enumerate(plans):
        if not p.is_valid or any(p.intersects(q) for _, q in plans[:i]):
            raise ValueError(f'Overlapping or invalid supplemental envelope for {key}')
    lookup = sh.STRtree([p for _, p in plans])
    for layer, features in [('road', roads), ('building', buildings)]:
        for f in features:
            props = f['properties']
            # Only skip unambiguous underground sources. Invalid or
            # multi-valued metadata must not suppress the overlap check.
            depth = str(props.get('layer', '')).strip()
            if depth.startswith('-') and depth[1:].isdigit() and int(depth) < 0:
                continue
            if layer == 'road' and props.get('highway') in ('footway', 'path', 'steps'):
                continue
            g = sh.transform(
                shape(f['geometry']),
                lambda a: (a - [GRID.lon0, GRID.lat0]) * [GRID.m_per_lon, -GRID.m_per_lat],
            )
            for j in lookup.query(g, predicate='dwithin', distance=3.0 if layer == 'road' else 0.25):
                raise ValueError(f'{plans[j][0]} conflicts with {layer} {props.get("osm_id")}')
