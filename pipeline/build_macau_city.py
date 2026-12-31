#!/usr/bin/env python3
"""Macau SAR (澳门特别行政区) Whole-City 8-Parish 3D Digital Twin & LoD3 Landmark Builder.

Compiles all 8 administrative parishes / zones (`精确到区/堂区`) of Macau SAR into
`/Users/zhuzhe/Workspace/theworld/asia/china/macau/macau`:
  1. `nossa-senhora-de-fatima` (820001 · 花地玛堂区：关闸 · 青洲 · 黑沙环 · 港珠澳口岸)
  2. `santo-antonio`           (820002 · 圣安多尼堂区/花王堂区：大三巴 · 大炮台 · 新桥)
  3. `sao-lazaro`              (820003 · 望德堂区：东望洋山 · 塔石广场 · 荷兰园)
  4. `se`                      (820004 · 大堂区：新葡京 · 南湾湖 · 澳门旅游塔 · 科学馆 · 外港)
  5. `sao-lourenco`            (820005 · 风顺堂区：妈阁庙 · 西湾湖 · 主教山)
  6. `taipa`                   (820006 · 嘉模堂区：氹仔官也街 · 龙环葡韵 · 澳门国际机场)
  7. `cotai`                   (820007 · 路氹填海区：金光大道 · 威尼斯人 · 巴黎人 · 摩珀斯 · 银河)
  8. `coloane`                 (820008 · 圣方济各堂区：路环市区 · 黑沙海滩 · 叠石塘山)

Includes 15 bespoke Macau architectural hero landmarks (including all 10 iconic Macau skyline,
UNESCO heritage, resort, airport, and bridge landmarks at OSM-verified WGS84 coordinates),
100% >100m tower LoD3 refinement (`unmodeledOver100mCount === 0`), outward-verified cylindrical
and conical normals (`dot(normal, radial) > 0`), and >= 6.0% LoD3 landmark ratio per parish.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

PIPE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PIPE_DIR.parent
if str(PIPE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPE_DIR))

import city_builder_common as cbc  # noqa: E402
import landmark_kit as lk  # noqa: E402
from gltf_util import MeshBuilder  # noqa: E402


CITY_SPEC: dict = {
    "city_slug": "macau",
    "city_id": "asia/china/macau/macau",
    "city_name_zh": "澳门特别行政区",
    "city_name_en": "Macau SAR",
    "repo_name": "asia-china-macau-macau",
    "pbf_path": REPO_ROOT / "raw-sources/pbf-cache/macau.osm.pbf",
    "wide_bounds": [113.515, 22.100, 113.615, 22.225],
    "sea_name": "南海 · 濠江与珠江口海域",
    "max_buildings_per_district": 6500,
    "skyline_reference_urls": [
        "https://commons.wikimedia.org/wiki/Category:Skyline_of_Macau",
        "https://www.skyscrapercenter.com/city/macau",
    ],
    "districts": [
        {
            "slug": "nossa-senhora-de-fatima",
            "adcode": "820001",
            "name": "花地玛堂区（关闸 · 青洲 · 黑沙环 · 港珠澳口岸）",
            "nameEn": "Nossa Senhora de Fátima Parish (Portas do Cerco · Ilha Verde · Areia Preta · HZMB Port)",
            "shortName": "花地玛堂区",
            "shortNameEn": "Fátima Parish",
            "admin_regex": r"花地瑪|花地玛|Fátima|Fatima",
            "fallback_bounds": [113.533, 22.199, 113.585, 22.220],
            "seed_lonlat": (113.5515, 22.2082),
            "priority": 5,
            "description": "澳门半岛北部花地玛堂区三维数字孪生：涵盖历史悠久的1871关闸拱门、黑沙环超高层滨海住宅天际线、青洲山与港珠澳大桥澳门口岸人工岛。",
        },
        {
            "slug": "santo-antonio",
            "adcode": "820002",
            "name": "圣安多尼堂区/花王堂区（大三巴 · 大炮台 · 新桥）",
            "nameEn": "Santo António Parish (Ruins of St. Paul's · Monte Fort · Patane)",
            "shortName": "圣安多尼堂区",
            "shortNameEn": "Santo António",
            "admin_regex": r"花王|聖安多尼|圣安多尼|Santo António|Santo Antonio",
            "fallback_bounds": [113.534, 22.195, 113.549, 22.207],
            "seed_lonlat": (113.5408, 22.1982),
            "priority": 8,
            "heritageHint": True,
            "description": "世界文化遗产核心圣安多尼堂区（花王堂区）：涵盖大三巴牌坊68级花岗岩阶梯与五层巴洛克石雕立面、大炮台、哪吒庙、白鸽巢与内港海擎天超高层群。",
        },
        {
            "slug": "sao-lazaro",
            "adcode": "820003",
            "name": "望德堂区（东望洋山 · 塔石广场 · 荷兰园）",
            "nameEn": "São Lázaro Parish (Guia Hill & Lighthouse · Tap Seac Square · Flora)",
            "shortName": "望德堂区",
            "shortNameEn": "São Lázaro",
            "admin_regex": r"望德|São Lázaro|Sao Lazaro",
            "fallback_bounds": [113.543, 22.195, 113.554, 22.203],
            "seed_lonlat": (113.5488, 22.1985),
            "priority": 9,
            "heritageHint": True,
            "description": "中西建筑交融的望德堂历史片区：坐拥中国沿海最古老现代灯塔——东望洋炮台及灯塔与圣母雪地殿圣堂、塔石广场葡式新古典建筑群及荷兰园街区。",
        },
        {
            "slug": "se",
            "adcode": "820004",
            "name": "大堂区（新葡京 · 南湾湖 · 澳门旅游塔 · 科学馆 · 外港）",
            "nameEn": "Sé Parish (Grand Lisboa · Nam Van Lake · Macau Tower · Macao Science Center · Outer Harbour)",
            "shortName": "大堂区",
            "shortNameEn": "Sé Parish",
            "admin_regex": r"大堂|Sé\b",
            "fallback_bounds": [113.532, 22.174, 113.565, 22.198],
            "seed_lonlat": (113.5445, 22.1875),
            "priority": 6,
            "bridges": [
                {"lon": 113.53674, "lat": 22.17128, "yawDeg": 24.93, "halfSpanM": 680.0, "deckY": 26.0}
            ],
            "description": "澳门现代金融与天际线地标核心大堂区：汇聚338米澳门旅游塔、261米金色莲花新葡京酒店、贝聿铭设计的斜锥体澳门科学馆、双层斜拉西湾大桥、南湾湖及外港商务建筑群。",
        },
        {
            "slug": "sao-lourenco",
            "adcode": "820005",
            "name": "风顺堂区（妈阁庙 · 西湾湖 · 主教山）",
            "nameEn": "São Lourenço Parish (A-Ma Temple · Sai Van Lake · Penha Hill)",
            "shortName": "风顺堂区",
            "shortNameEn": "São Lourenço",
            "admin_regex": r"風順|风顺|São Lourenço|Sao Lourenco",
            "fallback_bounds": [113.528, 22.180, 113.541, 22.196],
            "seed_lonlat": (113.5342, 22.1878),
            "priority": 8,
            "heritageHint": True,
            "description": "澳门名称发源地与山海历史风貌风顺堂区：包含1488年妈阁庙摩崖古刹建筑群、西望洋山顶哥特尖塔主教山小堂、西湾湖畔与南欧风情历史官邸街区。",
        },
        {
            "slug": "taipa",
            "adcode": "820006",
            "name": "嘉模堂区（氹仔官也街 · 龙环葡韵 · 澳门国际机场）",
            "nameEn": "Nossa Senhora do Carmo / Taipa Parish (Cunha Street · Taipa Houses · Macau International Airport)",
            "shortName": "嘉模堂区",
            "shortNameEn": "Taipa / Carmo",
            "admin_regex": r"嘉模|氹仔|Carmo|Taipa",
            "fallback_bounds": [113.536, 22.149, 113.600, 22.175],
            "seed_lonlat": (113.5585, 22.1595),
            "priority": 5,
            "description": "离岛枢纽嘉模堂区（氹仔）：涵盖海上人工跑道与澳门国际机场航站楼及控制塔台、官也街与龙环葡韵葡式聚落、氹仔中心区超高层住宅群及澳门大学。",
        },
        {
            "slug": "cotai",
            "adcode": "820007",
            "name": "路氹填海区（金光大道 · 威尼斯人 · 巴黎人 · 摩珀斯 · 银河）",
            "nameEn": "Cotai Reclamation Zone (Cotai Strip · The Venetian · The Parisian · Morpheus · Galaxy Macau)",
            "shortName": "路氹城",
            "shortNameEn": "Cotai Strip",
            "admin_regex": r"路氹|Cotai",
            "fallback_bounds": [113.550, 22.133, 113.588, 22.154],
            "seed_lonlat": (113.5662, 22.1465),
            "priority": 10,
            "description": "世界级综合度假建筑博览区路氹填海区（金光大道）：精雕威尼斯人圣马可钟楼与Y形酒店巨构、巴黎人162米半比例埃菲尔铁塔、扎哈·哈迪德自由外骨骼摩珀斯酒店及金顶澳门银河。",
        },
        {
            "slug": "coloane",
            "adcode": "820008",
            "name": "圣方济各堂区（路环市区 · 黑沙海滩 · 叠石塘山）",
            "nameEn": "São Francisco Xavier / Coloane Parish (Coloane Village · Hac Sa Beach · Alto de Coloane)",
            "shortName": "圣方济各堂区",
            "shortNameEn": "Coloane",
            "admin_regex": r"聖方濟各|圣方济各|路環|路环|Coloane|Francisco Xavier",
            "fallback_bounds": [113.548, 22.108, 113.595, 22.136],
            "seed_lonlat": (113.5645, 22.1230),
            "priority": 7,
            "description": "澳门南端山海生态绿肺圣方济各堂区（路环）：包含1928年葡式巴洛克路环圣方济各圣堂与马忌士前地、叠石塘山、黑沙海滩、竹湾与石排湾现代社区。",
        },
    ],
}


# ---------------------------------------------------------------------------
# Outward-Verified Macau Bespoke Hero Landmark 3D Sculptors
# ---------------------------------------------------------------------------

def _add_palm_tree(m: Dict[str, MeshBuilder], x: float, y: float, z: float, h: float = 7.5) -> None:
    """Tropical South China Sea palm tree with tapered trunk & 6 arching fronds."""
    m["travertine"].add_cylinder(x, y, z, 0.72, 0.68, 0.36, segments=8, smooth=True)
    m["wood"].add_cylinder(x, y + 0.30, z, 0.24, 0.14, h, segments=8, smooth=True)
    crown_y = y + 0.30 + h
    for k in range(6):
        ang = k * (math.tau / 6.0)
        ca, sa = math.cos(ang), math.sin(ang)
        m["foliage"].add_box(
            x + ca * 1.45, crown_y - 0.15, z + sa * 1.45,
            2.7, 0.22, 0.75, yaw=-ang, uv_meter_tile=3.0,
        )
    m["foliage"].add_sphere(x, crown_y + 0.25, z, 0.85, 0.62, 0.85, rings=4, sectors=8)


def build_macau_tower(out_path: Path) -> Dict[str, int]:
    """1. 澳门旅游塔及会展娱乐中心 (Macau Tower, 338.0m, 100% outward radial normals)."""
    m = cbc.make_pbr_builders()

    # Deep coastal foundation skirt & terraced circular arrival plaza
    m["conc"].add_cylinder(0.0, -3.5, 0.0, 34.0, 34.0, 3.6, segments=36, smooth=True, cap_top=True)
    m["granite"].add_cylinder(0.0, 0.0, 0.0, 31.5, 30.2, 1.4, segments=36, smooth=True, cap_top=True)
    m["travertine"].add_cylinder(0.0, 1.4, 0.0, 23.0, 21.8, 1.2, segments=36, smooth=True, cap_top=True)
    yp = 2.6

    # Circular glazed base rotunda & radial structural buttress collar (y=2.6..20m)
    m["glass"].add_cylinder(0.0, yp, 0.0, 18.2, 15.8, 9.4, segments=36, smooth=True, cap_top=True)
    m["silver"].add_cylinder(0.0, yp + 9.4, 0.0, 16.4, 13.0, 2.2, segments=36, smooth=True, cap_top=True)
    m["led_primary"].add_cylinder(0.0, yp + 9.2, 0.0, 16.65, 16.55, 0.45, segments=36, smooth=True, cap_top=True)

    # 12 sloped architectural concrete base buttresses (0..54m) + 3 external glass elevator guide ribs (0..210m)
    for bi in range(12):
        ang = bi * (math.tau / 12.0)
        ca, sa = math.cos(ang), math.sin(ang)
        m["conc"].add_tube(
            (ca * 13.5, yp + 2.0, sa * 13.5),
            (ca * 7.8, 56.0, sa * 7.8),
            radius=0.82, segments=8,
        )
    for ei in range(3):
        ang = ei * (math.tau / 3.0) + 0.35
        ca, sa = math.cos(ang), math.sin(ang)
        m["silver"].add_tube((ca * 8.5, yp + 8.0, sa * 8.5), (ca * 7.05, 210.0, sa * 7.05), radius=0.95, segments=10)
        m["sky"].add_tube((ca * 9.05, yp + 10.0, sa * 9.05), (ca * 7.55, 208.0, sa * 7.55), radius=0.62, segments=8)

    # Slender reinforced concrete main tower shaft (2.6m -> 208.0m, outward-verified smooth lathe)
    shaft_profile: List[Tuple[float, float]] = [
        (9.6, yp),
        (8.6, 36.0),
        (8.0, 92.0),
        (7.4, 152.0),
        (6.9, 204.0),
        (8.6, 209.5),
    ]
    m["conc"].add_lathe(0.0, 0.0, shaft_profile, segments=40, u_scale=8.0, v_scale=28.0)

    # Intermediate structural concrete collar bands along the shaft
    for cy_band, rb in ((68.0, 8.35), (118.0, 7.85), (168.0, 7.35), (196.0, 7.15)):
        m["silver"].add_cylinder(0.0, cy_band, 0.0, rb, rb - 0.05, 1.6, segments=36, smooth=True, cap_top=True, cap_bottom=True)

    # 223m Multi-Level Observation Pod (Levels 58-61: Lounge, 360° Cafe, Skywalk X Deck & Outdoor Adventure Deck)
    # 1) Lower flared metallic structural soffit cone (209.5m -> 217.5m)
    m["silver"].add_lathe(
        0.0, 0.0,
        [(8.6, 209.5), (12.8, 213.2), (16.8, 216.8), (17.6, 218.0)],
        segments=44, u_scale=12.0, v_scale=3.0,
    )
    # 2) Skywalk X exterior cantilevered thrill walkway rim & overhead safety rail ring at 218.2m
    m["dark_steel"].add_cylinder(0.0, 218.0, 0.0, 18.6, 18.6, 0.55, segments=44, smooth=True, cap_top=True, cap_bottom=True)
    m["led_secondary"].add_cylinder(0.0, 218.55, 0.0, 18.72, 18.65, 0.35, segments=44, smooth=True, cap_top=True)
    m["silver"].add_cylinder(0.0, 221.6, 0.0, 18.35, 18.30, 0.24, segments=44, smooth=True, cap_top=True, cap_bottom=True)

    # 3) Main 4-level inclined clear-structural & sky-curtain glass observation pod (218.6m -> 234.5m)
    m["glass"].add_lathe(
        0.0, 0.0,
        [(16.8, 218.6), (18.1, 223.2), (18.5, 227.8), (17.4, 231.8), (15.8, 234.6)],
        segments=44, u_scale=16.0, v_scale=4.0,
    )
    # Floor divider rings & 24 inclined structural silver mullions around observation pod
    for fy, fr in ((223.0, 18.22), (227.6, 18.62), (231.6, 17.55), (234.6, 16.0)):
        m["silver"].add_cylinder(0.0, fy, 0.0, fr, fr - 0.04, 0.52, segments=44, smooth=True, cap_top=True, cap_bottom=True)
    m["led_primary"].add_cylinder(0.0, 227.9, 0.0, 18.70, 18.66, 0.38, segments=44, smooth=True, cap_top=True)
    m["led_primary"].add_cylinder(0.0, 234.9, 0.0, 16.08, 15.98, 0.40, segments=44, smooth=True, cap_top=True)

    for mi in range(24):
        ang = mi * (math.tau / 24.0)
        ca, sa = math.cos(ang), math.sin(ang)
        m["silver"].add_tube(
            (ca * 16.9, 218.6, sa * 16.9),
            (ca * 15.9, 234.6, sa * 15.9),
            radius=0.22, segments=6,
        )

    # 4) Upper mechanical & telecom turret collar (235.1m -> 248.0m)
    m["silver"].add_lathe(
        0.0, 0.0,
        [(15.6, 235.1), (12.4, 238.5), (7.6, 242.5), (5.2, 248.0)],
        segments=36, u_scale=10.0, v_scale=3.0,
    )
    m["conc"].add_cylinder(0.0, 248.0, 0.0, 5.2, 3.6, 6.0, segments=28, smooth=True, cap_top=True)

    # 5) 90m Red/White-Accented Steel Telecom Mast (248m -> 338.0m exact summit!)
    # Alternating anodized silver (white-silver) and crimson-bronze/warm-beacon bands
    mast_stages = [
        (254.0, 272.0, 3.10, 2.35, "silver"),
        (272.0, 286.0, 2.35, 1.85, "bronze"),
        (286.0, 300.0, 1.85, 1.40, "silver"),
        (300.0, 314.0, 1.40, 1.00, "bronze"),
        (314.0, 326.0, 1.00, 0.66, "silver"),
        (326.0, 335.5, 0.66, 0.34, "bronze"),
        (335.5, 338.0, 0.34, 0.12, "led_secondary"),
    ]
    for y0_m, y1_m, r0_m, r1_m, mat_k in mast_stages:
        m[mat_k].add_cylinder(0.0, y0_m, 0.0, r0_m, r1_m, y1_m - y0_m, segments=20, smooth=True, cap_top=True)
    # Aviation warning strobe collars along mast
    for sy_b, sr_b in ((272.0, 2.48), (300.0, 1.52), (326.0, 0.78), (337.4, 0.42)):
        m["led_secondary"].add_cylinder(0.0, sy_b, 0.0, sr_b, sr_b * 0.96, 0.55, segments=18, smooth=True, cap_top=True, cap_bottom=True)

    # 6) Adjacent Macau Tower Convention & Entertainment Centre Wing (centered at +66m East, -16m North)
    cx_c, cz_c = 66.0, -16.0
    m["conc"].add_box(cx_c, -1.8, cz_c, 92.0, 3.8, 52.0, uv_meter_tile=8.0)
    m["granite"].add_box(cx_c, 0.7, cz_c, 90.0, 1.4, 50.0, uv_meter_tile=6.0)
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["sky"], m["conc"],
        cx_c, 1.4, cz_c, 84.0, 21.0, 44.0,
        bays_x=12, bays_z=7, floors=4, recess_m=0.50, parapet_h=1.1, sub_mullions=1,
    )
    # Glazed link gallery connecting tower base rotunda to convention wing
    lk.add_recessed_building_box(
        m["silver"], m["silver"], m["glass"], m["conc"],
        22.0, 1.4, -7.5, 22.0, 10.5, 16.0,
        bays_x=4, bays_z=3, floors=2, recess_m=0.40, parapet_h=0.8, sub_mullions=1,
    )
    # Cantilevered silver wave canopy over waterfront convention promenade
    m["shell"].add_box(cx_c, 23.2, cz_c + 2.0, 88.0, 1.1, 48.0, uv_meter_tile=8.0)
    m["led_primary"].add_box(cx_c, 23.9, cz_c + 2.0, 88.6, 0.35, 48.6)

    for px in (-22.0, -12.0, 12.0, 24.0, 48.0, 84.0):
        _add_palm_tree(m, px, 1.4, 24.0, h=6.8)

    return cbc.save_pbr_glb(out_path, m, "macau-tower")


def build_grand_lisboa(out_path: Path) -> Dict[str, int]:
    """2. 新葡京酒店 (Grand Lisboa, 261.0m): Fabergé golden egg dome podium + blossoming golden lotus tower."""
    m = cbc.make_pbr_builders()

    # Urban plaza & multi-tier classical stone-and-bronze casino podium base (88m x 82m)
    m["conc"].add_box(0.0, -2.0, 0.0, 92.0, 4.0, 86.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.75, 0.0, 88.0, 1.5, 82.0, uv_meter_tile=5.0)
    yp = 1.5

    # Stepped chamfered travertine & champagne-bronze classical arcade plinth (y=1.5..16.5m)
    m["travertine"].add_box(0.0, yp + 4.5, 2.0, 80.0, 9.0, 74.0, uv_meter_tile=6.0)
    m["retail"].add_box(0.0, yp + 11.5, 2.0, 72.0, 5.5, 66.0, uv_meter_tile=6.0)
    m["bronze"].add_box(0.0, yp + 14.5, 2.0, 74.5, 0.9, 68.5, uv_meter_tile=4.0)
    m["led_secondary"].add_box(0.0, yp + 15.1, 2.0, 75.0, 0.36, 69.0)

    # Grand golden porte-cochère entrance canopy on South avenue (+Z)
    m["bronze"].add_box(0.0, yp + 7.2, 42.5, 28.0, 1.2, 9.5, uv_meter_tile=4.0)
    m["led_secondary"].add_box(0.0, yp + 6.5, 42.5, 26.0, 0.35, 8.2)
    for cx_col in (-11.0, -4.0, 4.0, 11.0):
        m["bronze"].add_cylinder(cx_col, yp, 46.0, 0.65, 0.58, 6.8, segments=12, smooth=True)

    # Iconic Giant Golden Sphere / "Fabergé Egg" Podium Dome (centered at z=+10m, y=14..52m)
    egg_cy, egg_cz = 29.0, 10.5
    egg_rx, egg_ry, egg_rz = 31.0, 21.5, 24.5
    m["gold"].add_sphere(egg_cx := 0.0, egg_cy, egg_cz, egg_rx, egg_ry, egg_rz, rings=16, sectors=32)
    # Intersecting champagne-bronze geodesic diagrid ribs & LED jewel ribs over the golden egg
    for ri in range(16):
        ang = ri * (math.tau / 16.0)
        pts = []
        for st in range(11):
            phi = -0.18 * math.pi + (st / 10.0) * 0.66 * math.pi
            th = ang + (st / 10.0) * 0.55
            pts.append((
                egg_cx + (egg_rx + 0.32) * math.cos(phi) * math.cos(th),
                egg_cy + (egg_ry + 0.32) * math.sin(phi),
                egg_cz + (egg_rz + 0.32) * math.cos(phi) * math.sin(th),
            ))
        m["bronze"].add_polyline_tube(pts, radius=0.30, segments=6)
    for lat_phi in (0.05, 0.28, 0.52):
        r_ring_x = (egg_rx + 0.36) * math.cos(lat_phi)
        r_ring_z = (egg_rz + 0.36) * math.cos(lat_phi)
        ry_h = egg_cy + egg_ry * math.sin(lat_phi)
        m["led_secondary"].add_lathe(
            0.0, egg_cz,
            [(0.98, ry_h - 0.22), (1.0, ry_h), (0.98, ry_h + 0.22)],
            segments=32, ellip_x=r_ring_x, ellip_z=r_ring_z, u_scale=12.0, v_scale=1.0,
        )

    # Flaring Golden Lotus Petals Tower Shaft (centered at z=-5.5m, rising from y=46m to 261.0m)
    tz = -5.5
    # 1) Narrow waist / golden stem (y=42..76m)
    m["gold"].add_lathe(
        0.0, tz,
        [(16.5, 42.0), (14.2, 58.0), (15.8, 74.0), (19.5, 86.0)],
        segments=28, ellip_x=1.32, ellip_z=0.78, u_scale=10.0, v_scale=8.0,
    )

    # 2) Outer lower calyx ring of 12 flaring golden lotus tips around the waist (y=62..106m)
    for pi in range(12):
        ang = pi * (math.tau / 12.0)
        ca, sa = math.cos(ang), math.sin(ang)
        bx0, bz0 = ca * 14.5 * 1.28, tz + sa * 14.5 * 0.80
        bx1, bz1 = ca * 26.5 * 1.32, tz + sa * 26.5 * 0.86
        tip_y = 102.0 + (pi % 3) * 5.5
        m["bronze"].add_tube((bx0, 62.0, bz0), (bx1, tip_y, bz1), radius=2.3, segments=6)
        m["gold"].add_tube((bx0 * 0.94, 64.0, tz + (bz0 - tz) * 0.94), (bx1 * 0.95, tip_y - 1.5, tz + (bz1 - tz) * 0.95), radius=1.95, segments=6)
        m["led_secondary"].add_tube((bx1 * 0.88, tip_y - 10.0, tz + (bz1 - tz) * 0.88), (bx1 * 1.02, tip_y + 2.2, tz + (bz1 - tz) * 1.02), radius=0.35, segments=6)

    # 3) Main Blossoming Lotus Petals Hotel Tower Body (y=76..212m)
    # Central elliptical golden curtain shaft flaring upward then tapering toward crown
    lotus_profile = [
        (16.0, 76.0),
        (20.5, 98.0),
        (24.8, 128.0),
        (26.6, 158.0),
        (25.2, 186.0),
        (21.4, 210.0),
        (14.0, 226.0),
    ]
    m["gold"].add_lathe(0.0, tz, lotus_profile, segments=36, ellip_x=1.36, ellip_z=0.68, u_scale=16.0, v_scale=24.0)

    # 8 Sculpted Overlapping Golden Lotus Petal Fins blossoming along the tower & rising into pointed crown blades!
    petal_configs = [
        # (angle_deg, radial_scale, base_y, peak_y, width_m, depth_m)
        (0.0, 1.02, 78.0, 236.0, 9.5, 5.2),
        (180.0, 1.02, 78.0, 236.0, 9.5, 5.2),
        (36.0, 0.98, 82.0, 246.0, 10.5, 5.6),
        (144.0, 0.98, 82.0, 246.0, 10.5, 5.6),
        (216.0, 0.98, 82.0, 242.0, 10.5, 5.6),
        (324.0, 0.98, 82.0, 242.0, 10.5, 5.6),
        (90.0, 0.94, 86.0, 252.0, 11.2, 5.4),
        (270.0, 0.94, 86.0, 250.0, 11.2, 5.4),
    ]
    for ang_deg, r_sc, py0, py1, pw, pd in petal_configs:
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        n_seg = 7
        for si in range(n_seg):
            t0, t1 = si / n_seg, (si + 1) / n_seg
            tm = 0.5 * (t0 + t1)
            yy0 = py0 + (py1 - py0) * t0
            yy1 = py0 + (py1 - py0) * t1
            flare = math.sin(min(1.0, tm * 1.15) * math.pi * 0.78)
            rad_x = (15.5 + 11.8 * flare) * 1.36 * r_sc
            rad_z = (15.5 + 11.8 * flare) * 0.68 * r_sc
            taper = max(0.22, 1.0 - (tm ** 2.4) * 0.82)
            px_c = ca * rad_x
            pz_c = tz + sa * rad_z
            seg_h = yy1 - yy0 + 0.4
            m["gold"].add_box(px_c, 0.5 * (yy0 + yy1), pz_c, pw * taper, seg_h, pd * taper, yaw=-ang, uv_meter_tile=8.0)
            m["bronze"].add_box(
                px_c * 1.03, 0.5 * (yy0 + yy1), tz + (pz_c - tz) * 1.03,
                1.15 * taper + 0.25, seg_h, pd * taper * 1.06, yaw=-ang, uv_meter_tile=4.0,
            )
        # Pointed golden crown blade pinnacle & glowing amber contour spine
        tip_rx = 15.2 * 1.36 * r_sc * ca
        tip_rz = tz + 15.2 * 0.68 * r_sc * sa
        m["bronze"].add_cylinder(tip_rx * 0.78, py1 - 4.0, tz + (tip_rz - tz) * 0.78, 1.8, 0.18, 10.5, segments=8, smooth=True)
        m["led_secondary"].add_tube(
            (ca * 24.5 * 1.36, 155.0, tz + sa * 24.5 * 0.68),
            (tip_rx * 0.78, py1 + 6.2, tz + (tip_rz - tz) * 0.78),
            radius=0.28, segments=6,
        )

    # Horizontal golden structural refuge & lighting belts across the lotus tower
    for by, br_s in ((105.0, 21.8), (138.0, 25.8), (170.0, 26.5), (200.0, 23.4), (222.0, 16.0)):
        m["bronze"].add_lathe(
            0.0, tz,
            [(br_s * 0.99, by - 0.5), (br_s * 1.015, by), (br_s * 0.99, by + 0.5)],
            segments=36, ellip_x=1.37, ellip_z=0.69, u_scale=14.0, v_scale=1.0,
        )
        m["led_secondary"].add_lathe(
            0.0, tz,
            [(br_s * 1.012, by + 0.5), (br_s * 1.02, by + 0.85)],
            segments=36, ellip_x=1.37, ellip_z=0.69, u_scale=14.0, v_scale=0.5,
        )

    # Central Golden Crown Lantern & 261.0m Pinnacle Spire
    m["gold"].add_cylinder(0.0, 224.0, tz, 9.2, 4.2, 18.0, segments=20, smooth=True, cap_top=True)
    m["bronze"].add_cylinder(0.0, 242.0, tz, 3.6, 0.85, 11.5, segments=16, smooth=True, cap_top=True)
    m["led_secondary"].add_cylinder(0.0, 253.5, tz, 0.82, 0.14, 7.5, segments=12, smooth=True, cap_top=True)

    for px in (-36.0, -24.0, 24.0, 36.0):
        _add_palm_tree(m, px, yp, 43.0, h=6.5)

    return cbc.save_pbr_glb(out_path, m, "grand-lisboa")


def build_ruins_of_st_pauls(out_path: Path) -> Dict[str, int]:
    """3. 大三巴牌坊 (Ruins of St. Paul's, 27.5m): 68-step granite staircase + 5-tier carved Baroque facade."""
    m = cbc.make_pbr_builders()

    # Hilltop church terrace at y = 0..4.8m, 68-step grand granite staircase descending South (+Z) to y = -0.2m
    terrace_y = 4.8
    m["conc"].add_box(0.0, -1.8, 8.0, 30.0, 3.8, 42.0, uv_meter_tile=8.0)
    # Upper terrace platform around the facade (z = -12m .. +3.5m)
    m["granite"].add_box(0.0, terrace_y * 0.5, -4.2, 26.8, terrace_y, 15.8, uv_meter_tile=4.0)
    # Lower forecourt landing at bottom of 68 steps (z = +22.5m .. +28.5m)
    m["granite"].add_box(0.0, 0.25, 25.5, 26.8, 0.5, 6.4, uv_meter_tile=4.0)

    # 68-step grand granite staircase (z = +3.7m down to +22.5m, grouped into 34 crisp 2-riser granite flights + 3 landings)
    n_visual_steps = 34
    z_top, z_bot = 3.7, 22.5
    for si in range(n_visual_steps):
        t0, t1 = si / n_visual_steps, (si + 1) / n_visual_steps
        sz0 = z_top + (z_bot - z_top) * t0
        sz1 = z_top + (z_bot - z_top) * t1
        sy_top = terrace_y * (1.0 - t0)
        stair_w = 18.4 + 3.2 * t0
        m["granite"].add_box(0.0, sy_top * 0.5, 0.5 * (sz0 + sz1), stair_w, max(0.32, sy_top), (sz1 - sz0) + 0.12, uv_meter_tile=3.5)

    # Sloped carved granite staircase balustrades & square finial newel posts on East & West flanks
    for sgn in (-1.0, 1.0):
        m["travertine"].add_tube(
            (sgn * 9.5, terrace_y + 0.95, z_top),
            (sgn * 11.1, 1.15, z_bot),
            radius=0.38, segments=8,
        )
        m["granite"].add_tube(
            (sgn * 9.5, terrace_y * 0.65, z_top),
            (sgn * 11.1, 0.55, z_bot),
            radius=0.52, segments=6,
        )
        for frac in (0.0, 0.33, 0.67, 1.0):
            px = sgn * (9.5 + 1.6 * frac)
            pz = z_top + (z_bot - z_top) * frac
            py = terrace_y * (1.0 - frac)
            m["travertine"].add_box(px, py + 0.75, pz, 0.92, 1.5, 0.92, uv_meter_tile=2.0)
            m["bronze"].add_sphere(px, py + 1.62, pz, 0.24, 0.28, 0.24, rings=6, sectors=10)

    # -----------------------------------------------------------------------
    # 5-Tier Carved Baroque Granite Church Facade (centered at z = 0.0, y = 4.8m .. 27.5m)
    # Note: overall height above ground forecourt = 27.5m (facade crest 25.4m + 2.1m bronze cross)
    # -----------------------------------------------------------------------
    y0 = terrace_y
    wall_d = 2.25

    # TIER 1 (Ground Colonnade & 3 Portals: y = 4.8 .. 10.6m, width = 23.4m)
    t1_h = 5.8
    # Solid flanking piers & lintels leaving 3 deep recessed portals!
    m["granite"].add_box(0.0, y0 + t1_h * 0.5, 0.0, 23.4, t1_h, wall_d, uv_meter_tile=4.0)
    # 3 recessed dark portal openings (central MATER DEI portal + 2 side IHS portals)
    for px_p, pw_p, ph_p in ((0.0, 3.3, 4.35), (-6.4, 2.35, 3.65), (6.4, 2.35, 3.65)):
        m["dark_steel"].add_box(px_p, y0 + ph_p * 0.5, 0.42, pw_p, ph_p, wall_d * 0.76, uv_meter_tile=3.0)
        m["travertine"].add_box(px_p, y0 + ph_p + 0.34, 1.08, pw_p + 0.75, 0.62, 0.45, uv_meter_tile=2.5)
    # 10 Engaged Ionic Granite Columns on South (+Z) face
    t1_cols_x = (-10.8, -8.5, -5.0, -2.5, -1.85, 1.85, 2.5, 5.0, 8.5, 10.8)
    for cx_c in t1_cols_x:
        m["travertine"].add_box(cx_c, y0 + 0.45, 1.18, 0.78, 0.9, 0.65, uv_meter_tile=2.0)
        m["granite"].add_cylinder(cx_c, y0 + 0.9, 1.24, 0.31, 0.28, t1_h - 1.45, segments=12, smooth=True)
        m["travertine"].add_box(cx_c, y0 + t1_h - 0.35, 1.20, 0.76, 0.45, 0.62, uv_meter_tile=2.0)
    # Tier 1 projecting Baroque entablature cornice
    y1 = y0 + t1_h
    m["travertine"].add_box(0.0, y1 + 0.38, 0.18, 24.4, 0.76, wall_d + 0.85, uv_meter_tile=4.0)
    m["led_secondary"].add_box(0.0, y1 + 0.05, 1.48, 23.6, 0.14, 0.18)

    # TIER 2 (10 Corinthian Pilasters & 3 Arched Jesuit Saint Window Niches: y = 11.36 .. 16.36m, width = 22.0m)
    y2_0 = y1 + 0.76
    t2_h = 5.0
    m["granite"].add_box(0.0, y2_0 + t2_h * 0.5, 0.0, 21.6, t2_h, wall_d * 0.92, uv_meter_tile=4.0)
    for nx_n, nw_n, nh_n in ((0.0, 2.5, 3.5), (-6.1, 2.0, 3.1), (6.1, 2.0, 3.1)):
        m["dark_steel"].add_box(nx_n, y2_0 + 0.4 + nh_n * 0.5, 0.36, nw_n, nh_n, wall_d * 0.72, uv_meter_tile=3.0)
        # Bronze Jesuit Saint statue inside arched niche
        m["bronze"].add_cylinder(nx_n, y2_0 + 0.55, 0.95, 0.34, 0.24, 1.85, segments=10, smooth=True)
        m["bronze"].add_sphere(nx_n, y2_0 + 2.58, 0.95, 0.20, 0.23, 0.20, rings=5, sectors=8)
    for cx_c in (-10.1, -8.0, -4.8, -2.3, -1.65, 1.65, 2.3, 4.8, 8.0, 10.1):
        m["travertine"].add_cylinder(cx_c, y2_0 + 0.2, 1.12, 0.27, 0.24, t2_h - 0.55, segments=12, smooth=True)
    # Outer obelisk pinnacles on Tier 1 cornice corners
    for sgn in (-1.0, 1.0):
        m["granite"].add_cylinder(sgn * 11.4, y2_0, 0.4, 0.46, 0.12, 2.8, segments=6, smooth=False)
    y2 = y2_0 + t2_h
    m["travertine"].add_box(0.0, y2 + 0.34, 0.15, 22.4, 0.68, wall_d + 0.72, uv_meter_tile=4.0)

    # TIER 3 (Central Virgin Mary Shrine, 6 Columns, Scroll Volutes & Obelisks: y = 17.04 .. 21.34m)
    y3_0 = y2 + 0.68
    t3_h = 4.3
    m["granite"].add_box(0.0, y3_0 + t3_h * 0.5, 0.0, 14.4, t3_h, wall_d * 0.86, uv_meter_tile=3.5)
    # Sweeping Baroque scroll volute buttresses on left & right wings
    for sgn in (-1.0, 1.0):
        m["travertine"].add_tube(
            (sgn * 10.0, y3_0 + 0.25, 0.0),
            (sgn * 7.1, y3_0 + t3_h - 0.3, 0.0),
            radius=0.75, segments=8,
        )
        m["granite"].add_cylinder(sgn * 9.8, y3_0, 0.35, 0.42, 0.10, 2.6, segments=6, smooth=False)
        m["granite"].add_cylinder(sgn * 8.1, y3_0, 0.35, 0.38, 0.10, 2.3, segments=6, smooth=False)
    # Central Marian niche & bronze Assumption Virgin statue
    m["dark_steel"].add_box(0.0, y3_0 + 2.0, 0.34, 2.3, 3.0, wall_d * 0.68, uv_meter_tile=3.0)
    m["bronze"].add_cylinder(0.0, y3_0 + 0.75, 0.88, 0.38, 0.25, 1.95, segments=10, smooth=True)
    m["bronze"].add_sphere(0.0, y3_0 + 2.88, 0.88, 0.22, 0.24, 0.22, rings=5, sectors=8)
    m["led_secondary"].add_box(0.0, y3_0 + 0.55, 1.15, 2.2, 0.14, 0.20)
    for cx_c in (-6.4, -4.3, -1.55, 1.55, 4.3, 6.4):
        m["travertine"].add_cylinder(cx_c, y3_0 + 0.2, 1.02, 0.24, 0.21, t3_h - 0.5, segments=10, smooth=True)
    y3 = y3_0 + t3_h
    m["travertine"].add_box(0.0, y3 + 0.30, 0.12, 15.2, 0.60, wall_d + 0.60, uv_meter_tile=3.5)

    # TIER 4 (Jesus Infant Niche & 4 Columns: y = 21.94 .. 24.44m)
    y4_0 = y3 + 0.60
    t4_h = 2.5
    m["granite"].add_box(0.0, y4_0 + t4_h * 0.5, 0.0, 8.2, t4_h, wall_d * 0.80, uv_meter_tile=3.0)
    m["dark_steel"].add_box(0.0, y4_0 + 1.25, 0.30, 1.55, 1.75, wall_d * 0.62, uv_meter_tile=2.5)
    m["bronze"].add_cylinder(0.0, y4_0 + 0.55, 0.82, 0.26, 0.18, 1.15, segments=8, smooth=True)
    for sgn in (-1.0, 1.0):
        m["travertine"].add_tube((sgn * 6.5, y4_0 + 0.2, 0.0), (sgn * 4.0, y4_0 + t4_h - 0.2, 0.0), radius=0.58, segments=8)
        m["granite"].add_cylinder(sgn * 6.6, y4_0, 0.3, 0.34, 0.09, 2.0, segments=6, smooth=False)
    for cx_c in (-3.5, -1.25, 1.25, 3.5):
        m["travertine"].add_cylinder(cx_c, y4_0 + 0.15, 0.94, 0.20, 0.18, t4_h - 0.35, segments=10, smooth=True)
    y4 = y4_0 + t4_h
    m["travertine"].add_box(0.0, y4 + 0.22, 0.10, 8.8, 0.44, wall_d + 0.48, uv_meter_tile=3.0)

    # TIER 5 (Triangular Baroque Pediment & Bronze Jerusalem Cross reaching 27.5m!)
    y5_0 = y4 + 0.44
    for pi in range(5):
        t = pi / 5.0
        pw_s = 7.8 * (1.0 - t * 0.82)
        m["granite"].add_box(0.0, y5_0 + 0.18 + pi * 0.28, 0.0, pw_s, 0.34, wall_d * 0.74, uv_meter_tile=3.0)
    m["bronze"].add_sphere(0.0, y5_0 + 0.75, 0.88, 0.42, 0.28, 0.18, rings=5, sectors=8)
    # Bronze Cross at summit (y = 26.2m .. 27.5m)
    y_ped_top = y5_0 + 1.55
    m["travertine"].add_box(0.0, y_ped_top + 0.22, 0.0, 1.15, 0.44, 0.95, uv_meter_tile=2.0)
    m["bronze"].add_box(0.0, y_ped_top + 1.10, 0.0, 0.22, 1.55, 0.22, uv_meter_tile=1.0)
    m["bronze"].add_box(0.0, y_ped_top + 1.38, 0.0, 1.05, 0.20, 0.20, uv_meter_tile=1.0)

    # Rear Structural Steel Heritage Viewing Catwalk & Former Nave Foundation Stones (-Z)
    m["dark_steel"].add_box(0.0, y1 + 0.15, -1.85, 14.5, 0.26, 2.2, uv_meter_tile=3.0)
    for sx_st in (-5.5, 0.0, 5.5):
        m["dark_steel"].add_cylinder(sx_st, y0, -2.5, 0.16, 0.16, t1_h + 0.2, segments=8)
    m["dark_steel"].add_tube((-5.5, y0 + 0.2, -5.2), (-2.2, y1 + 0.2, -2.0), radius=0.42, segments=6)
    # Outlined granite nave foundation walls & glass crypt skylight behind facade
    for sgn in (-1.0, 1.0):
        m["granite"].add_box(sgn * 10.6, y0 + 0.35, -6.5, 1.1, 0.7, 10.5, uv_meter_tile=3.0)
    m["glass"].add_box(0.0, y0 + 0.18, -8.5, 5.6, 0.36, 4.4, uv_meter_tile=4.0)

    return cbc.save_pbr_glb(out_path, m, "ruins-of-st-pauls")


def build_macao_science_center(out_path: Path) -> Dict[str, int]:
    """4. 澳门科学馆 (Macao Science Center, 58.0m, I.M. Pei): tilted silver cone + planetarium dome + rhomboid wings.
    100% outward-verified smooth conical & hemispherical radial normals (`dot(normal, radial) > 0`)."""
    m = cbc.make_pbr_builders()

    # Waterfront granite seawall & geometric travertine promenade platform
    m["conc"].add_box(-16.0, -2.2, 0.0, 198.0, 4.4, 88.0, uv_meter_tile=10.0)
    m["granite"].add_box(-16.0, 0.65, 0.0, 192.0, 1.3, 82.0, uv_meter_tile=6.0)
    yp = 1.3

    # 1) I.M. Pei's Iconic Asymmetrical Tilted Silver Conical Exhibition Center (centered at (0,0), y=1.3..58.0m)
    # Notice: slice centers shift smoothly (0,0) -> (+6.2m, +1.8m) while radius tapers 26.8m -> 11.4m.
    # Because hypot(6.2, 1.8) = 6.45m < 11.4m, (0,0) remains strictly inside EVERY horizontal cross-section,
    # guaranteeing dot(normal, radial) > 0 everywhere!
    n_rows, n_cols = 22, 48
    angles = np.linspace(0.0, 2.0 * math.pi, n_cols + 1, dtype=np.float32)
    ca, sa = np.cos(angles), np.sin(angles)
    cone_grid = np.zeros((n_rows, n_cols + 1, 3), dtype=np.float32)
    cone_y0, cone_y1 = yp, 54.5
    for ri in range(n_rows):
        t = ri / (n_rows - 1)
        yy = cone_y0 + (cone_y1 - cone_y0) * t
        rr = 26.8 * (1.0 - 0.56 * (t ** 0.92))
        cx_s = 4.6 * (t ** 1.05)
        cz_s = 1.4 * (t ** 1.05)
        cone_grid[ri, :, 0] = cx_s + rr * ca
        cone_grid[ri, :, 1] = yy
        cone_grid[ri, :, 2] = cz_s + rr * sa
    # Ascending Y + [0..2*pi] (cos, sin) -> flip_winding=False produces 100% outward normals!
    m["silver"].add_grid_surface(cone_grid, u_scale=18.0, v_scale=10.0, flip_winding=False)

    # Diagonal bevelled structural-glass skylight crown at summit (y=54.5..58.0m)
    crown_grid = np.zeros((4, n_cols + 1, 3), dtype=np.float32)
    for ri in range(4):
        t = ri / 3.0
        rr = 11.79 * (1.0 - 0.36 * t)
        cx_s = 4.6 + 0.5 * t
        cz_s = 1.4 + 0.15 * t
        # Slanted skylight crest peaking at exact 58.0m on +X seaside while strictly increasing in t!
        base_y = 54.5 + 2.6 * t
        slant = (0.9 * t) * (0.5 + 0.5 * ca)
        crown_grid[ri, :, 0] = cx_s + rr * ca
        crown_grid[ri, :, 1] = base_y + slant
        crown_grid[ri, :, 2] = cz_s + rr * sa
    m["glass"].add_grid_surface(crown_grid, u_scale=10.0, v_scale=2.0, flip_winding=False)
    m["silver"].add_cylinder(5.1, 56.6, 1.55, 7.2, 7.0, 1.4, segments=32, smooth=True, cap_top=True)
    m["led_primary"].add_cylinder(4.6, 54.3, 1.4, 11.95, 11.88, 0.38, segments=40, smooth=True, cap_top=True)

    # Continuous 3D Spiral Exterior Panoramic Walkway Ramp & Cantilevered Sea-View Glass Gallery
    ramp_pts_outer: List[Tuple[float, float, float]] = []
    ramp_pts_glass: List[Tuple[float, float, float]] = []
    n_ramp = 44
    for ki in range(n_ramp):
        u = ki / (n_ramp - 1)
        ang = -0.35 * math.pi + u * 2.35 * math.pi
        t_h = 0.08 + 0.74 * u
        yy = cone_y0 + (cone_y1 - cone_y0) * t_h
        rr = 26.8 * (1.0 - 0.56 * (t_h ** 0.92)) + 1.55
        cx_s = 4.6 * (t_h ** 1.05)
        cz_s = 1.4 * (t_h ** 1.05)
        ramp_pts_outer.append((cx_s + rr * math.cos(ang), yy, cz_s + rr * math.sin(ang)))
        ramp_pts_glass.append((cx_s + (rr + 0.15) * math.cos(ang), yy + 1.35, cz_s + (rr + 0.15) * math.sin(ang)))
    m["silver"].add_polyline_tube(ramp_pts_outer, radius=1.35, segments=8)
    m["sky"].add_polyline_tube(ramp_pts_glass, radius=0.92, segments=8)
    m["led_primary"].add_polyline_tube(
        [(p[0], p[1] - 0.75, p[2]) for p in ramp_pts_outer[::2]],
        radius=0.22, segments=6,
    )

    # Upper cantilevered panoramic observation belvedere box slicing out toward the sea (+X) at y=41.5m
    m["silver"].add_box(20.5, 41.5, 2.0, 12.0, 4.6, 11.5, yaw=-0.12, uv_meter_tile=5.0)
    m["glass"].add_box(21.2, 41.6, 2.0, 11.2, 3.4, 10.6, yaw=-0.12, uv_meter_tile=5.0)

    # 2) Hemispherical Planetarium Dome & Cylindrical Silver Courtyard Drum (at x=-46.0m, z=+4.0m)
    px_d, pz_d = -46.0, 4.0
    m["silver"].add_cylinder(px_d, yp, pz_d, 17.8, 17.4, 10.5, segments=36, smooth=True, cap_top=True)
    # Outward-verified upper hemisphere grid (phi in [0.02 .. pi/2 - 0.01]) so 100% outward normals!
    dome_rings, dome_secs = 12, 36
    d_phis = np.linspace(0.02, 0.5 * math.pi - 2e-3, dome_rings, dtype=np.float32)[:, None]
    d_ths = np.linspace(0.0, 2.0 * math.pi, dome_secs + 1, dtype=np.float32)[None, :]
    d_r = 14.8
    d_xx = px_d + d_r * np.cos(d_phis) * np.cos(d_ths)
    d_yy = np.broadcast_to(yp + 9.8 + d_r * 0.92 * np.sin(d_phis), d_xx.shape)
    d_zz = pz_d + d_r * np.cos(d_phis) * np.sin(d_ths)
    m["bronze"].add_grid_surface(np.stack([d_xx, d_yy, d_zz], axis=-1), u_scale=12.0, v_scale=5.0, flip_winding=False)
    m["led_secondary"].add_cylinder(px_d, yp + 10.3, pz_d, 17.55, 17.48, 0.35, segments=36, smooth=True, cap_top=True)

    # 3) Waterfront Rhomboid Convention & Exhibition Atrium Wings (I.M. Pei signature diamond geometry)
    # West Convention Rhomboid Wing (x=-84m, z=-4m) & East Link Pavilion (x=+46m, z=-8m)
    lk.add_recessed_building_box(
        m["silver"], m["silver"], m["sky"], m["conc"],
        -82.0, yp, -3.0, 44.0, 16.5, 36.0,
        bays_x=7, bays_z=6, floors=3, recess_m=0.48, parapet_h=1.0, sub_mullions=1,
    )
    m["silver"].add_box(-24.0, yp + 6.2, 1.0, 26.0, 12.4, 24.0, yaw=0.35, uv_meter_tile=6.0)
    m["glass"].add_box(-24.0, yp + 13.5, 1.0, 16.0, 3.2, 16.0, yaw=0.35, uv_meter_tile=5.0)
    m["silver"].add_box(45.0, yp + 7.0, -6.0, 36.0, 14.0, 28.0, yaw=0.52, uv_meter_tile=6.0)
    m["glass"].add_cylinder(45.0, yp + 14.0, -6.0, 9.5, 0.4, 5.2, segments=4, smooth=False, cap_top=True)

    for tx in (-96.0, -64.0, -28.0, 28.0, 58.0):
        _add_palm_tree(m, tx, yp, 32.0, h=6.5)

    return cbc.save_pbr_glb(out_path, m, "macao-science-center")


def build_guia_lighthouse(out_path: Path) -> Dict[str, int]:
    """5. 东望洋炮台及灯塔 (Guia Fortress, Chapel & 1865 Lighthouse, 24.0m, 100% outward radial normals)."""
    m = cbc.make_pbr_builders()

    # Hilltop bedrock & battered (sloped) 17th-century granite fortress bastion walls (y = -3.0..7.2m)
    bastion_h = 7.2
    m["conc"].add_cylinder(0.0, -3.5, 0.0, 27.0, 26.0, 3.6, segments=24, smooth=True, cap_top=True)
    # Outward-verified octagonal/polygonal sloped granite fortress rampart
    m["granite"].add_cylinder(0.0, 0.0, 0.0, 25.5, 22.8, bastion_h, segments=16, smooth=True, cap_top=True)
    m["travertine"].add_cylinder(0.0, bastion_h, 0.0, 22.6, 22.6, 0.35, segments=16, smooth=True, cap_top=True)
    yb = bastion_h + 0.35

    # Fortress stone parapet merlons & 4 historic bronze coastal cannons around bastion perimeter
    for mi in range(16):
        ang = mi * (math.tau / 16.0)
        ca, sa = math.cos(ang), math.sin(ang)
        m["granite"].add_box(ca * 22.1, yb + 0.55, sa * 22.1, 1.1, 1.1, 3.6, yaw=-ang, uv_meter_tile=2.5)
        if mi % 4 == 1:
            # Cast-bronze cannon barrel on timber carriage
            m["wood"].add_box(ca * 19.8, yb + 0.42, sa * 19.8, 1.8, 0.84, 1.1, yaw=-ang, uv_meter_tile=2.0)
            m["bronze"].add_tube(
                (ca * 18.8, yb + 0.95, sa * 18.8),
                (ca * 22.6, yb + 1.12, sa * 22.6),
                radius=0.26, segments=10,
            )
    # Corner stone sentry bartizan watchtower turret
    m["granite"].add_cylinder(16.5, yb - 1.2, 14.5, 2.0, 1.85, 3.6, segments=12, smooth=True, cap_top=True)
    m["clay_tile"].add_cylinder(16.5, yb + 2.4, 14.5, 2.1, 0.15, 1.6, segments=12, smooth=True, cap_top=True)

    # -----------------------------------------------------------------------
    # 1865 Guia Lighthouse (东望洋灯塔, rising from bastion terrace yb=7.55m to 24.0m!)
    # Centered at (lx=+3.2m, lz=+6.8m) matching OSM way/230576208 relative to Chapel way/230576209!
    # -----------------------------------------------------------------------
    lx, lz = 3.2, 6.8
    # Octagonal golden-trimmed plinth base (y = 7.55 .. 9.6m)
    m["travertine"].add_cylinder(lx, yb, lz, 4.65, 4.35, 2.05, segments=16, smooth=True, cap_top=True)
    m["bronze"].add_cylinder(lx, yb + 1.85, lz, 4.50, 4.45, 0.30, segments=24, smooth=True, cap_top=True)

    # Smooth whitewashed classical tapered cylindrical shaft (y = 9.6 .. 19.4m, outward-verified!)
    m["shell"].add_lathe(
        lx, lz,
        [(3.75, yb + 2.05), (3.48, yb + 5.6), (3.22, yb + 9.2), (3.02, yb + 11.8)],
        segments=36, u_scale=8.0, v_scale=4.0,
    )
    # Warm golden-ochre classical cornice mouldings & base/capital trim rings
    for cy_r, rr_r in ((yb + 5.5, 3.58), (yb + 9.1, 3.32), (yb + 11.6, 3.25)):
        m["bronze"].add_cylinder(lx, cy_r, lz, rr_r, rr_r - 0.03, 0.36, segments=36, smooth=True, cap_top=True, cap_bottom=True)

    # Observation Gallery Balcony Deck & Wrought-Iron Railing (y = 19.35 .. 20.45m)
    gy = yb + 11.8
    m["travertine"].add_cylinder(lx, gy, lz, 3.35, 3.85, 0.48, segments=36, smooth=True, cap_top=True, cap_bottom=True)
    m["dark_steel"].add_cylinder(lx, gy + 0.48, lz, 3.78, 3.78, 0.12, segments=36, smooth=True, cap_top=True)
    m["dark_steel"].add_cylinder(lx, gy + 1.32, lz, 3.78, 3.78, 0.10, segments=36, smooth=True, cap_top=True, cap_bottom=True)
    for ri in range(18):
        ang = ri * (math.tau / 18.0)
        m["dark_steel"].add_cylinder(lx + 3.72 * math.cos(ang), gy + 0.48, lz + 3.72 * math.sin(ang), 0.05, 0.05, 0.86, segments=6)

    # Rotating Glass Lantern Room + Glowing Fresnel Beacon + Red-Domed Cupola & Spire (y = 19.83 .. 24.0m)
    ly0 = gy + 0.48
    m["bronze"].add_cylinder(lx, ly0, lz, 2.48, 2.42, 0.72, segments=28, smooth=True, cap_top=True)
    m["glass"].add_cylinder(lx, ly0 + 0.72, lz, 2.34, 2.30, 2.05, segments=28, smooth=True, cap_top=True)
    # Glowing rotating warm golden lighthouse optic inside glass lantern!
    m["led_secondary"].add_cylinder(lx, ly0 + 1.05, lz, 1.35, 1.35, 1.35, segments=24, smooth=True, cap_top=True, cap_bottom=True)
    # Hemispherical cupola dome (outward-verified upper hemisphere) + weathervane spire to 24.0m
    cup_y = ly0 + 2.77
    m["bronze"].add_cylinder(lx, cup_y, lz, 2.52, 2.38, 0.28, segments=28, smooth=True, cap_top=True, cap_bottom=True)
    c_phis = np.linspace(0.04, 0.5 * math.pi - 2e-3, 9, dtype=np.float32)[:, None]
    c_ths = np.linspace(0.0, 2.0 * math.pi, 29, dtype=np.float32)[None, :]
    c_xx = lx + 2.36 * np.cos(c_phis) * np.cos(c_ths)
    c_yy = np.broadcast_to(cup_y + 0.24 + 1.65 * np.sin(c_phis), c_xx.shape)
    c_zz = lz + 2.36 * np.cos(c_phis) * np.sin(c_ths)
    m["clay_tile"].add_grid_surface(np.stack([c_xx, c_yy, c_zz], axis=-1), u_scale=5.0, v_scale=2.0, flip_winding=False)
    m["bronze"].add_sphere(lx, cup_y + 1.98, lz, 0.34, 0.34, 0.34, rings=6, sectors=12)
    m["bronze"].add_cylinder(lx, cup_y + 2.20, lz, 0.09, 0.03, max(0.6, 24.0 - (cup_y + 2.20)), segments=8, smooth=True)

    # -----------------------------------------------------------------------
    # 1622 Chapel of Nossa Senhora da Guia (圣母雪地殿圣堂, at cx=-4.2m, cz=-6.2m on bastion terrace)
    # -----------------------------------------------------------------------
    cx_ch, cz_ch = -4.2, -6.2
    m["shell"].add_box(cx_ch, yb + 2.9, cz_ch, 10.2, 5.8, 16.4, uv_meter_tile=5.0)
    # Golden-ochre Portuguese corner quoins & arched timber portal
    for dx_q in (-5.05, 5.05):
        for dz_q in (-8.15, 8.15):
            m["bronze"].add_box(cx_ch + dx_q, yb + 2.9, cz_ch + dz_q, 0.65, 5.85, 0.65, uv_meter_tile=2.0)
    m["wood"].add_box(cx_ch, yb + 1.75, cz_ch + 8.22, 2.2, 3.5, 0.35, uv_meter_tile=2.5)
    m["bronze"].add_box(cx_ch, yb + 5.75, cz_ch, 10.8, 0.42, 17.0, uv_meter_tile=4.0)
    # Terracotta pitched gable roof over Chapel nave
    for ri in range(5):
        t = ri / 5.0
        m["clay_tile"].add_box(cx_ch, yb + 6.1 + ri * 0.46, cz_ch, 11.2 * (1.0 - 0.78 * t), 0.52, 17.2, uv_meter_tile=4.0)
    # Side Baroque bell-gable belfry with bronze bell
    m["shell"].add_box(cx_ch + 6.0, yb + 4.4, cz_ch + 6.8, 2.4, 8.8, 1.5, uv_meter_tile=3.0)
    m["bronze"].add_cylinder(cx_ch + 6.0, yb + 6.8, cz_ch + 6.8, 0.42, 0.24, 0.75, segments=10, smooth=True)
    m["bronze"].add_box(cx_ch + 6.0, yb + 9.3, cz_ch + 6.8, 0.14, 1.0, 0.14, uv_meter_tile=1.0)
    m["bronze"].add_box(cx_ch + 6.0, yb + 9.5, cz_ch + 6.8, 0.65, 0.14, 0.14, uv_meter_tile=1.0)

    for px_t, pz_t in ((-15.5, 6.0), (-14.5, -12.0), (14.5, -10.5)):
        cbc._add_tree(m, px_t, yb, pz_t, sc=0.95)

    return cbc.save_pbr_glb(out_path, m, "guia-lighthouse")


def build_venetian_macao(out_path: Path) -> Dict[str, int]:
    """6. 澳门威尼斯人度假村 (The Venetian Macao, 152.0m): Renaissance colonnade, Campanile, Y-wing suite tower & Cotai Arena."""
    m = cbc.make_pbr_builders()

    # Resort island plinth & waterfront lagoon basin fronting Estrada do Istmo (+X)
    m["conc"].add_box(0.0, -2.2, 0.0, 290.0, 4.4, 250.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.75, 0.0, 282.0, 1.5, 242.0, uv_meter_tile=8.0)
    yp = 1.5

    # Outdoor Venetian Lagoon reflecting water channel & covered Rialto Bridge (+X waterfront)
    m["teal"].add_box(112.0, yp + 0.18, 0.0, 34.0, 0.36, 168.0, uv_meter_tile=12.0)
    m["travertine"].add_box(112.0, yp + 4.8, 12.0, 38.0, 5.2, 16.0, uv_meter_tile=5.0)
    m["clay_tile"].add_box(112.0, yp + 8.2, 12.0, 36.0, 2.0, 14.5, uv_meter_tile=5.0)

    # Doge's Palace Two-Tier Gothic-Renaissance Waterfront Colonnade & Grand Canal Shoppes Podium (y=1.5..31.5m)
    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["gold"], m["conc"],
        12.0, yp, 0.0, 158.0, 27.5, 178.0,
        bays_x=16, bays_z=18, floors=5, recess_m=0.55, parapet_h=1.4, sub_mullions=1,
    )
    # Doge's Palace sculpted façade loggia facing Cotai Strip (+X = +94m)
    m["travertine"].add_box(93.5, yp + 8.5, 0.0, 8.0, 17.0, 156.0, uv_meter_tile=6.0)
    for az in range(-68, 72, 10):
        m["shell"].add_cylinder(98.0, yp, float(az), 0.75, 0.68, 15.5, segments=10, smooth=True)
    m["clay_tile"].add_box(93.5, yp + 18.0, 0.0, 9.2, 2.2, 158.0, uv_meter_tile=6.0)
    m["led_secondary"].add_box(93.5, yp + 17.1, 0.0, 9.5, 0.35, 158.5)

    # Soaring 98.0m St. Mark's Campanile Bell Tower (圣马可钟楼) at waterfront plaza (x=+104m, z=-44m)
    bx_c, bz_c = 104.0, -44.0
    m["travertine"].add_box(bx_c, yp + 4.0, bz_c, 13.5, 8.0, 13.5, uv_meter_tile=4.0)
    m["brick"].add_box(bx_c, yp + 34.0, bz_c, 11.4, 52.0, 11.4, uv_meter_tile=6.0)
    # Vertical flutes on Campanile brick shaft
    for f_off in (-3.6, 0.0, 3.6):
        m["travertine"].add_box(bx_c + f_off, yp + 34.0, bz_c, 0.75, 52.0, 11.8, uv_meter_tile=5.0)
        m["travertine"].add_box(bx_c, yp + 34.0, bz_c + f_off, 11.8, 52.0, 0.75, uv_meter_tile=5.0)
    # White marble belfry loggia, attic & pyramidal spire reaching 98.0m
    m["shell"].add_box(bx_c, yp + 65.5, bz_c, 12.4, 11.0, 12.4, uv_meter_tile=4.0)
    m["glass"].add_box(bx_c, yp + 65.5, bz_c, 9.8, 7.6, 9.8, uv_meter_tile=4.0)
    m["led_secondary"].add_box(bx_c, yp + 71.2, bz_c, 12.8, 0.42, 12.8)
    m["travertine"].add_box(bx_c, yp + 74.8, bz_c, 11.6, 6.8, 11.6, uv_meter_tile=4.0)
    m["bronze"].add_cylinder(bx_c, yp + 78.2, bz_c, 7.8, 0.35, 16.5, segments=4, smooth=False, cap_top=True)
    m["led_secondary"].add_sphere(bx_c, yp + 95.8, bz_c, 0.85, 1.45, 0.85, rings=6, sectors=10)

    # Sweeping Multi-Wing Y / Pinwheel-Plan Golden-Stone All-Suite Hotel Tower (y=29m .. 152.0m)
    tx_h, tz_h = 8.0, 2.0
    y_pod = yp + 27.5
    tower_body_h = 106.0  # y = 29.0 .. 135.0m
    # Central octagonal hotel core
    m["travertine"].add_cylinder(tx_h, y_pod, tz_h, 24.0, 22.5, tower_body_h + 7.5, segments=16, smooth=True, cap_top=True)
    # 4 Radiating Venetian Hotel Suite Wings (pinwheel/Y-plan at 35°, 145°, 215°, 325°)
    for wang_deg in (35.0, 145.0, 215.0, 325.0):
        ang = math.radians(wang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        wx = tx_h + ca * 44.0
        wz = tz_h + sa * 44.0
        m["travertine"].add_box(wx, y_pod + tower_body_h * 0.5, wz, 72.0, tower_body_h, 24.5, yaw=-ang, uv_meter_tile=10.0)
        m["gold"].add_box(wx, y_pod + tower_body_h * 0.5, wz, 68.0, tower_body_h - 4.0, 25.3, yaw=-ang, uv_meter_tile=12.0)
        # Classical stone vertical pilasters & warm horizontal cornice belts along each suite wing
        for hb in (0.25, 0.50, 0.75, 0.98):
            by_w = y_pod + tower_body_h * hb
            m["travertine"].add_box(wx, by_w, wz, 73.2, 1.3, 25.8, yaw=-ang, uv_meter_tile=5.0)
        m["led_secondary"].add_box(wx, y_pod + tower_body_h + 0.4, wz, 73.6, 0.45, 26.0, yaw=-ang)
        # Classical pitched terracotta-and-bronze mansard roof along each wing
        m["clay_tile"].add_box(wx, y_pod + tower_body_h + 3.2, wz, 69.0, 5.2, 19.5, yaw=-ang, uv_meter_tile=6.0)
        # End-pavilion Renaissance belvedere turrets
        ex, ez = tx_h + ca * 76.0, tz_h + sa * 76.0
        m["travertine"].add_box(ex, y_pod + tower_body_h + 4.5, ez, 16.0, 9.0, 25.5, yaw=-ang, uv_meter_tile=5.0)
        m["clay_tile"].add_cylinder(ex, y_pod + tower_body_h + 9.0, ez, 11.0, 0.6, 6.2, segments=4, smooth=False, cap_top=True)

    # Central Grand Venetian Belvedere Crown & Spire reaching 152.0m
    yc_top = y_pod + tower_body_h + 7.5  # 142.5m
    m["travertine"].add_cylinder(tx_h, yc_top, tz_h, 16.5, 14.5, 5.0, segments=16, smooth=True, cap_top=True)
    m["clay_tile"].add_cylinder(tx_h, yc_top + 5.0, tz_h, 15.0, 1.2, 3.6, segments=16, smooth=True, cap_top=True)
    m["led_secondary"].add_cylinder(tx_h, yc_top + 4.7, tz_h, 15.3, 15.2, 0.42, segments=24, smooth=True, cap_top=True)
    m["bronze"].add_cylinder(tx_h, yc_top + 8.6, tz_h, 0.75, 0.15, 0.9, segments=10, smooth=True)

    # Cotai Arena (威尼斯人综艺馆, elliptical 15,000-seat domed arena on West flank at x=-96m, z=-18m)
    ax_c, az_c = -96.0, -18.0
    m["travertine"].add_lathe(
        ax_c, az_c,
        [(1.0, yp), (0.98, yp + 18.5), (0.92, yp + 22.0)],
        segments=36, ellip_x=54.0, ellip_z=45.0, u_scale=20.0, v_scale=4.0,
    )
    m["shell"].add_lathe(
        ax_c, az_c,
        [(0.92, yp + 22.0), (0.72, yp + 27.5), (0.38, yp + 31.0), (0.04, yp + 32.5)],
        segments=36, ellip_x=54.0, ellip_z=45.0, u_scale=16.0, v_scale=4.0,
    )
    m["led_secondary"].add_lathe(
        ax_c, az_c,
        [(0.93, yp + 21.8), (0.935, yp + 22.3)],
        segments=36, ellip_x=54.0, ellip_z=45.0, u_scale=18.0, v_scale=0.5,
    )

    for pz_t in range(-90, 95, 26):
        _add_palm_tree(m, 132.0, yp, float(pz_t), h=7.2)

    return cbc.save_pbr_glb(out_path, m, "venetian-macao")


def build_parisian_eiffel_tower(out_path: Path) -> Dict[str, int]:
    """7. 澳门巴黎人铁塔与酒店 (The Parisian Macao & Half-Scale 162.0m Eiffel Tower)."""
    m = cbc.make_pbr_builders()

    # Shared Parisian resort terrace & formal Versailles parterre garden plinth (248m x 165m)
    m["conc"].add_box(0.0, -2.2, 0.0, 252.0, 4.4, 172.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.70, 0.0, 246.0, 1.4, 166.0, uv_meter_tile=6.0)
    yp = 1.4

    # -----------------------------------------------------------------------
    # Half-Scale 162.0m Lattice Steel Eiffel Tower (at exact OSM East offset ex=+88.0m, ez=+5.0m)
    # -----------------------------------------------------------------------
    ex, ez = 88.0, 5.0
    m["travertine"].add_cylinder(ex, yp, ez, 34.0, 32.5, 1.2, segments=28, smooth=True, cap_top=True)
    yt = yp + 1.2  # 2.6m tower plaza datum

    def leg_offset(y_rel: float) -> float:
        """Parabolic inward curve of the 4 Eiffel Tower corner legs from +-19.5m at base to +-1.8m at 134m."""
        t = min(1.0, max(0.0, y_rel / 134.0))
        return 1.8 + 17.7 * ((1.0 - t) ** 1.78)

    # 4 Stone masonry corner foundation piers
    for sx_s in (-1.0, 1.0):
        for sz_s in (-1.0, 1.0):
            b_off = leg_offset(0.0)
            m["travertine"].add_box(ex + sx_s * b_off, yt + 2.4, ez + sz_s * b_off, 7.6, 4.8, 7.6, uv_meter_tile=3.0)

    # 4 Semicircular Base Decorative Arches spanning between the 4 corner legs
    arch_r = 14.2
    for face_axis in ("x_pos", "x_neg", "z_pos", "z_neg"):
        arch_pts = []
        for ai in range(17):
            th = (ai / 16.0) * math.pi
            u = arch_r * math.cos(th)
            vy = yt + 3.2 + arch_r * 1.12 * math.sin(th)
            d_plane = leg_offset(vy - yt)
            if face_axis == "x_pos":
                arch_pts.append((ex + d_plane, vy, ez + u))
            elif face_axis == "x_neg":
                arch_pts.append((ex - d_plane, vy, ez + u))
            elif face_axis == "z_pos":
                arch_pts.append((ex + u, vy, ez + d_plane))
            else:
                arch_pts.append((ex + u, vy, ez - d_plane))
        m["bronze"].add_polyline_tube(arch_pts, radius=0.52, segments=8)

    # Multi-tier 4-leg parabolic steel lattice truss with X-bracing from y_rel=0 to 134m
    y_bands = [0.0, 10.0, 20.0, 29.5, 41.0, 52.0, 61.5, 76.0, 91.0, 106.0, 120.0, 134.0]
    for bi in range(len(y_bands) - 1):
        yr0, yr1 = y_bands[bi], y_bands[bi + 1]
        off0, off1 = leg_offset(yr0), leg_offset(yr1)
        leg_w0 = max(1.1, 4.4 * (1.0 - yr0 / 155.0))
        leg_w1 = max(0.95, 4.4 * (1.0 - yr1 / 155.0))
        col_r = 0.24 * (leg_w0 + leg_w1)

        # 4 Curved corner box-truss legs (outer & inner chord tubes + golden night spine)
        for sx_s in (-1.0, 1.0):
            for sz_s in (-1.0, 1.0):
                p0 = (ex + sx_s * off0, yt + yr0, ez + sz_s * off0)
                p1 = (ex + sx_s * off1, yt + yr1, ez + sz_s * off1)
                m["bronze"].add_tube(p0, p1, radius=col_r, segments=8)
                p0_in = (ex + sx_s * max(0.7, off0 - leg_w0 * 0.72), yt + yr0, ez + sz_s * max(0.7, off0 - leg_w0 * 0.72))
                p1_in = (ex + sx_s * max(0.6, off1 - leg_w1 * 0.72), yt + yr1, ez + sz_s * max(0.6, off1 - leg_w1 * 0.72))
                m["dark_steel"].add_tube(p0_in, p1_in, radius=col_r * 0.62, segments=6)
                m["led_secondary"].add_tube(
                    (p0[0] + sx_s * 0.22, p0[1], p0[2] + sz_s * 0.22),
                    (p1[0] + sx_s * 0.22, p1[1], p1[2] + sz_s * 0.22),
                    radius=0.14, segments=5,
                )

        # Horizontal perimeter girder ring & full X-diagonal lattice bracing above 1st deck (or spandrel above arches)
        if yr0 >= 20.0:
            corners0 = [
                (ex - off0, yt + yr0, ez - off0),
                (ex + off0, yt + yr0, ez - off0),
                (ex + off0, yt + yr0, ez + off0),
                (ex - off0, yt + yr0, ez + off0),
            ]
            corners1 = [
                (ex - off1, yt + yr1, ez - off1),
                (ex + off1, yt + yr1, ez - off1),
                (ex + off1, yt + yr1, ez + off1),
                (ex - off1, yt + yr1, ez + off1),
            ]
            strut_r = max(0.18, 0.36 * (1.0 - yr0 / 165.0))
            for ci in range(4):
                cj = (ci + 1) % 4
                m["dark_steel"].add_tube(corners1[ci], corners1[cj], radius=strut_r * 1.1, segments=6)
                m["bronze"].add_tube(corners0[ci], corners1[cj], radius=strut_r, segments=6)
                m["bronze"].add_tube(corners0[cj], corners1[ci], radius=strut_r, segments=6)

    # 3 Observation Decks on the Macau Eiffel Tower:
    # Deck 1 (y_rel = 29.5m, La Chine panoramic restaurant pavilion + skybridge to Parisian Hotel)
    m["bronze"].add_box(ex, yt + 30.8, ez, 29.5, 3.8, 29.5, uv_meter_tile=5.0)
    m["glass"].add_box(ex, yt + 31.0, ez, 27.6, 2.4, 27.6, uv_meter_tile=5.0)
    m["led_secondary"].add_box(ex, yt + 32.85, ez, 30.2, 0.38, 30.2)
    # Deck 2 (y_rel = 61.5m, double-tier observation gallery)
    m["bronze"].add_box(ex, yt + 62.6, ez, 18.8, 3.2, 18.8, uv_meter_tile=4.0)
    m["glass"].add_box(ex, yt + 64.9, ez, 15.2, 2.0, 15.2, uv_meter_tile=4.0)
    m["led_secondary"].add_box(ex, yt + 64.3, ez, 19.4, 0.34, 19.4)
    # Deck 3 (37th-floor Summit Observation Cupola at y_rel = 134..144m + Broadcast Spire to 162.0m)
    m["bronze"].add_cylinder(ex, yt + 134.0, ez, 4.6, 4.4, 3.2, segments=20, smooth=True, cap_top=True, cap_bottom=True)
    m["glass"].add_cylinder(ex, yt + 137.2, ez, 3.9, 3.5, 3.6, segments=20, smooth=True, cap_top=True)
    m["bronze"].add_cylinder(ex, yt + 140.8, ez, 3.6, 1.4, 4.2, segments=16, smooth=True, cap_top=True)
    m["led_secondary"].add_cylinder(ex, yt + 137.0, ez, 4.72, 4.68, 0.36, segments=20, smooth=True, cap_top=True)
    # Summit lattice antenna spire reaching exact 162.0m total height!
    spire_h = 162.0 - (yt + 145.0)
    m["silver"].add_cylinder(ex, yt + 145.0, ez, 1.05, 0.16, spire_h, segments=12, smooth=True, cap_top=True)
    m["led_secondary"].add_sphere(ex, 161.6, ez, 0.48, 0.48, 0.48, rings=6, sectors=12)

    # -----------------------------------------------------------------------
    # The Parisian Macao Beaux-Arts Mansard-Roofed Hotel Wings & Rotunda Podium (at hx=-68.0m, hz=-4.0m)
    # -----------------------------------------------------------------------
    hx, hz = -68.0, -4.0
    # Haussmannian stone & glass retail/casino podium + Place Vendôme gilded dome rotunda
    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["gold"], m["conc"],
        hx + 16.0, yp, hz, 132.0, 26.5, 118.0,
        bays_x=14, bays_z=12, floors=5, recess_m=0.50, parapet_h=1.3, sub_mullions=1,
    )
    m["charcoal"].add_box(hx + 16.0, yp + 29.0, hz, 126.0, 4.6, 112.0, uv_meter_tile=8.0)
    # Gilded Beaux-Arts central entrance dome facing the Eiffel Tower
    m["travertine"].add_cylinder(hx + 74.0, yp + 26.5, hz + 6.0, 14.5, 13.8, 7.5, segments=24, smooth=True, cap_top=True)
    m["gold"].add_sphere(hx + 74.0, yp + 34.0, hz + 6.0, 13.2, 10.5, 13.2, rings=10, sectors=24)

    # Glazed Skywalk Bridge connecting Hotel Podium to Eiffel Tower 1st Observation Deck
    m["silver"].add_box(28.0, yp + 26.5, 1.0, 76.0, 4.8, 9.5, yaw=-0.08, uv_meter_tile=6.0)
    m["glass"].add_box(28.0, yp + 26.8, 1.0, 74.0, 3.4, 10.1, yaw=-0.08, uv_meter_tile=6.0)

    # 150.0m X-Plan Parisian Luxury Hotel Wings with French Charcoal Mansard Roofs & Dormers
    hy0 = yp + 26.5
    wing_h = 109.0  # y = 27.9 .. 136.9m + 13.1m steep French mansard crown = 150.0m
    m["travertine"].add_cylinder(hx, hy0, hz, 20.0, 19.2, wing_h + 6.0, segments=16, smooth=True, cap_top=True)
    for wang_deg in (38.0, 142.0, 218.0, 322.0):
        ang = math.radians(wang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        wx, wz = hx + ca * 38.0, hz + sa * 38.0
        m["travertine"].add_box(wx, hy0 + wing_h * 0.5, wz, 64.0, wing_h, 22.0, yaw=-ang, uv_meter_tile=9.0)
        m["sky"].add_box(wx, hy0 + wing_h * 0.5, wz, 60.0, wing_h - 4.0, 22.7, yaw=-ang, uv_meter_tile=11.0)
        m["travertine"].add_box(wx, hy0 + wing_h + 0.6, wz, 65.4, 1.4, 23.2, yaw=-ang, uv_meter_tile=4.0)
        m["led_secondary"].add_box(wx, hy0 + wing_h + 1.5, wz, 65.8, 0.38, 23.5, yaw=-ang)
        # Steep French Haussmannian charcoal-slate Mansard roof + bronze ridge cresting
        for mi in range(4):
            tm = mi / 4.0
            m["charcoal"].add_box(
                wx, hy0 + wing_h + 2.8 + mi * 2.1, wz,
                63.5 * (1.0 - 0.14 * tm), 2.3, 21.8 * (1.0 - 0.44 * tm),
                yaw=-ang, uv_meter_tile=6.0,
            )
        m["bronze"].add_box(wx, hy0 + wing_h + 10.6, wz, 54.0, 0.75, 1.4, yaw=-ang, uv_meter_tile=3.0)

    # Central Parisian Hotel Beaux-Arts Mansard Cupola (150.0m)
    m["charcoal"].add_cylinder(hx, hy0 + wing_h + 6.0, hz, 16.0, 8.5, 8.5, segments=16, smooth=True, cap_top=True)
    m["bronze"].add_cylinder(hx, hy0 + wing_h + 14.5, hz, 1.2, 0.18, 7.6, segments=10, smooth=True)

    # Formal French parterre lawn panels in forecourt between hotel & Eiffel Tower
    for gz in (-34.0, 38.0):
        m["foliage"].add_box(36.0, yp + 0.25, gz, 42.0, 0.5, 24.0, uv_meter_tile=6.0)

    return cbc.save_pbr_glb(out_path, m, "parisian-eiffel-tower")


def build_morpheus_city_of_dreams(out_path: Path) -> Dict[str, int]:
    """8. 摩珀斯酒店 (Morpheus at City of Dreams, 160.0m, Zaha Hadid Architects):
    Rectangular glass monolith carved by 3 fluid organic central voids & wrapped in 3D silver exoskeleton diagrid."""
    m = cbc.make_pbr_builders()

    sx, sz = 96.0, 36.0
    total_h = 160.0
    m["conc"].add_box(0.0, -2.0, 0.0, sx + 12.0, 4.0, sz + 12.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.70, 0.0, sx + 8.0, 1.4, sz + 8.0, uv_meter_tile=5.0)
    yp = 1.4

    # Sculptural podium lobby (y = 1.4 .. 28.0m) with sweeping silver canopy
    pod_h = 26.6
    lk.add_recessed_building_box(
        m["silver"], m["silver"], m["teal"], m["conc"],
        0.0, yp, 0.0, sx + 2.0, pod_h, sz + 3.0,
        bays_x=14, bays_z=6, floors=5, recess_m=0.45, parapet_h=0.8, sub_mullions=1,
    )
    m["shell"].add_box(0.0, yp + 7.5, sz * 0.5 + 4.8, 34.0, 1.4, 7.5, uv_meter_tile=5.0)
    m["led_primary"].add_box(0.0, yp + 6.7, sz * 0.5 + 4.8, 32.0, 0.32, 6.4)

    # Monolith body (y = 28.0 .. 157.5m) with Twin Structural Tower Cores (x = +-31.0m)
    # framing 3 fluid organic central voids at y = [38..68m], [82..106m], [120..140m]!
    y_b0 = yp + pod_h  # 28.0m
    y_b1 = 157.5
    body_h = y_b1 - y_b0

    # Left & Right Tower Pillars (`x = -31.0m` and `x = +31.0m`, `width = 33.5m` each -> outer span 95.5m)
    for sgn in (-1.0, 1.0):
        lk.add_recessed_building_box(
            m["teal"], m["silver"], m["sky"], m["conc"],
            sgn * 31.0, y_b0, 0.0, 33.5, body_h, sz,
            bays_x=6, bays_z=6, floors=28, recess_m=0.38, parapet_h=1.1, sub_mullions=1,
        )

    # Connecting Bridges & Roof Crown between Twin Towers that carve the 3 Fluid Organic Central Voids!
    # Bridge 0 (Lower Atrium Base Saddle: y = 28.0 .. 38.5m)
    m["teal"].add_box(0.0, 33.25, 0.0, 30.0, 10.5, sz * 0.94, uv_meter_tile=8.0)
    # Organic Void #1: y = 38.5 .. 68.5m (30m tall sculpted portal void!)
    # Bridge 1 (Fluid Sculptural Skybridge #1: y = 68.5 .. 82.0m, pinched waist z*0.76)
    for si in range(-5, 6):
        u = si / 5.0
        arch_y = 75.2 + 2.4 * (u * u)
        waist_z = sz * (0.68 + 0.24 * (u * u))
        m["teal"].add_box(u * 14.5, arch_y, 0.0, 4.2, 12.6 - 2.2 * (u * u), waist_z, uv_meter_tile=6.0)
        m["silver"].add_box(u * 14.5, arch_y + 6.3 - 1.1 * (u * u), 0.0, 4.4, 0.75, waist_z + 0.8, uv_meter_tile=4.0)
        m["silver"].add_box(u * 14.5, arch_y - 6.3 + 1.1 * (u * u), 0.0, 4.4, 0.75, waist_z + 0.8, uv_meter_tile=4.0)
    # Organic Void #2: y = 82.0 .. 107.0m
    # Bridge 2 (Fluid Sculptural Skybridge #2: y = 107.0 .. 119.5m, twisted sculptural saddle)
    for si in range(-5, 6):
        u = si / 5.0
        arch_y = 113.2 - 1.8 * (u * u)
        waist_z = sz * (0.64 + 0.28 * (u * u))
        m["sky"].add_box(u * 14.5, arch_y, u * 1.4, 4.2, 11.4 - 1.8 * (u * u), waist_z, uv_meter_tile=6.0)
        m["silver"].add_box(u * 14.5, arch_y + 5.7, u * 1.4, 4.4, 0.72, waist_z + 0.8, uv_meter_tile=4.0)
        m["silver"].add_box(u * 14.5, arch_y - 5.7, u * 1.4, 4.4, 0.72, waist_z + 0.8, uv_meter_tile=4.0)
    # Organic Void #3: y = 119.5 .. 140.5m
    # Upper Sky-Pool Roof Bridge Monolith (y = 140.5 .. 157.5m) + Exoskeleton Crown Frame to 160.0m!
    lk.add_recessed_building_box(
        m["sky"], m["silver"], m["glass"], m["conc"],
        0.0, 140.5, 0.0, 31.0, 17.0, sz * 0.96,
        bays_x=5, bays_z=5, floors=4, recess_m=0.38, parapet_h=1.0, sub_mullions=1,
    )

    # -----------------------------------------------------------------------
    # 3D Free-Form Anodized Silver Exoskeleton Diagrid Lattice Wrapping All 4 Faces & Voids!
    # -----------------------------------------------------------------------
    void_centers = [(0.0, 53.5, 13.8, 14.8), (0.0, 94.5, 13.2, 12.2), (0.0, 130.0, 12.8, 10.2)]

    def in_void(x_pt: float, y_pt: float) -> bool:
        for vx, vy, rx_v, ry_v in void_centers:
            if ((x_pt - vx) / rx_v) ** 2 + ((y_pt - vy) / ry_v) ** 2 < 0.92:
                return True
        return False

    # Front (+Z) and Back (-Z) 3D diagrid exoskeleton struts
    nx_d, ny_d = 12, 16
    xs_d = np.linspace(-sx * 0.5, sx * 0.5, nx_d + 1)
    ys_d = np.linspace(yp, y_b1, ny_d + 1)
    for z_sgn in (-1.0, 1.0):
        zf = z_sgn * (sz * 0.5 + 0.55)
        # Perimeter megacolumn frame up to 160.0m
        m["silver"].add_box(0.0, 158.75, z_sgn * (sz * 0.5 + 0.35), sx + 1.8, 2.5, 1.1, uv_meter_tile=5.0)
        m["led_primary"].add_box(0.0, 159.8, z_sgn * (sz * 0.5 + 0.45), sx + 2.0, 0.40, 0.45)
        for ix in range(nx_d):
            x0, x1 = float(xs_d[ix]), float(xs_d[ix + 1])
            xm = 0.5 * (x0 + x1)
            for iy in range(ny_d):
                y0_g, y1_g = float(ys_d[iy]), float(ys_d[iy + 1])
                ym = 0.5 * (y0_g + y1_g)
                if in_void(xm, ym):
                    continue
                m["silver"].add_tube((x0, y0_g, zf), (x1, y1_g, zf), radius=0.38, segments=6)
                m["silver"].add_tube((x1, y0_g, zf), (x0, y1_g, zf), radius=0.38, segments=6)
                if iy % 3 == 0:
                    m["silver"].add_tube((x0, y0_g, zf), (x1, y0_g, zf), radius=0.30, segments=6)

    # East (+X) and West (-X) side exoskeleton diagrid + vertical LED edge blades
    nz_d = 4
    zs_d = np.linspace(-sz * 0.5, sz * 0.5, nz_d + 1)
    for x_sgn in (-1.0, 1.0):
        xf = x_sgn * (sx * 0.5 + 0.55)
        m["silver"].add_box(x_sgn * (sx * 0.5 + 0.35), 158.75, 0.0, 1.1, 2.5, sz + 1.8, uv_meter_tile=5.0)
        for z_sgn in (-1.0, 1.0):
            m["silver"].add_box(xf, total_h * 0.5, z_sgn * (sz * 0.5 + 0.45), 1.25, total_h, 1.25, uv_meter_tile=5.0)
            m["led_primary"].add_box(xf + x_sgn * 0.2, total_h * 0.5, z_sgn * (sz * 0.5 + 0.65), 0.28, total_h, 0.28)
        for iz in range(nz_d):
            z0, z1 = float(zs_d[iz]), float(zs_d[iz + 1])
            for iy in range(ny_d):
                y0_g, y1_g = float(ys_d[iy]), float(ys_d[iy + 1])
                m["silver"].add_tube((xf, y0_g, z0), (xf, y1_g, z1), radius=0.36, segments=6)
                m["silver"].add_tube((xf, y0_g, z1), (xf, y1_g, z0), radius=0.36, segments=6)

    # Sculpted Organic Exoskeleton Portal Rings & Interior Curved Lattice Ribs lining all 3 Central Voids!
    for vx, vy, rx_v, ry_v in void_centers:
        ring_front = []
        ring_back = []
        n_vp = 24
        for vi in range(n_vp + 1):
            ang = (vi / n_vp) * math.tau
            px_v = vx + rx_v * math.cos(ang)
            py_v = vy + ry_v * math.sin(ang)
            ring_front.append((px_v, py_v, sz * 0.5 + 0.65))
            ring_back.append((px_v, py_v, -sz * 0.5 - 0.65))
            if vi < n_vp and vi % 2 == 0:
                # Diagonal through-void tunnel exoskeleton ribs connecting +Z and -Z faces!
                ang_next = ((vi + 1) / n_vp) * math.tau
                px_n = vx + rx_v * math.cos(ang_next)
                py_n = vy + ry_v * math.sin(ang_next)
                m["silver"].add_tube((px_v, py_v, sz * 0.5 + 0.4), (px_n, py_n, -sz * 0.5 - 0.4), radius=0.34, segments=6)
        m["silver"].add_polyline_tube(ring_front, radius=0.62, segments=8)
        m["silver"].add_polyline_tube(ring_back, radius=0.62, segments=8)
        m["led_primary"].add_polyline_tube(
            [(p[0] * 0.97, p[1], p[2] * 0.98) for p in ring_front],
            radius=0.22, segments=6,
        )
        m["led_primary"].add_polyline_tube(
            [(p[0] * 0.97, p[1], p[2] * 0.98) for p in ring_back],
            radius=0.22, segments=6,
        )

    return cbc.save_pbr_glb(out_path, m, "morpheus-city-of-dreams")


def build_macau_intl_airport_terminal(out_path: Path) -> Dict[str, int]:
    """9. 澳门国际机场客运大楼及控制塔台 (Macau International Airport Terminal & 46.0m ATC Control Tower)."""
    m = cbc.make_pbr_builders()

    # Terminal apron & curbside viaduct plinth (268m x 108m)
    m["conc"].add_box(0.0, -2.0, 0.0, 272.0, 4.0, 114.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.60, 0.0, 266.0, 1.2, 108.0, uv_meter_tile=8.0)
    yp = 1.2

    # Main Passenger Terminal Hall (236m x 62m x 20.5m) with true 3D recessed curtain walls
    hall_sx, hall_sz, hall_h = 236.0, 62.0, 19.5
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["sky"], m["conc"],
        0.0, yp, 0.0, hall_sx, hall_h, hall_sz,
        bays_x=18, bays_z=8, floors=4, recess_m=0.52, parapet_h=0.9, sub_mullions=1,
    )

    # Sweeping Arched Anodized-Silver & PTFE Barrel-Vault Terminal Roof (y = 20.7 .. 27.2m)
    nu, nv = 24, 11
    us = np.linspace(-hall_sx * 0.52, hall_sx * 0.52, nu)
    vs = np.linspace(-hall_sz * 0.58, hall_sz * 0.58, nv)
    roof_grid = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(vs):
        zn = zv / (hall_sz * 0.58)
        vault = (1.0 - zn * zn) * 5.6
        for iu, xu in enumerate(us):
            xn = xu / (hall_sx * 0.52)
            wave = 1.2 * math.cos(xn * math.pi * 2.0)
            roof_grid[iv, iu] = (xu, yp + hall_h + 0.5 + vault + wave, zv)
    m["shell"].add_grid_surface(roof_grid, u_scale=20.0, v_scale=8.0, flip_winding=False)
    m["silver"].add_grid_surface(
        roof_grid - np.array([0.0, 0.36, 0.0], dtype=np.float32),
        u_scale=20.0, v_scale=8.0, flip_winding=True,
    )
    m["led_primary"].add_box(0.0, yp + hall_h + 0.5, 0.0, hall_sx * 1.03, 0.38, hall_sz * 1.08)

    # Landside (-Z) Elevated Departure Drop-Off Viaduct Deck & Cantilevered Glass Canopy
    m["conc"].add_box(0.0, yp + 7.2, -hall_sz * 0.5 - 10.5, 224.0, 1.3, 14.5, uv_meter_tile=8.0)
    m["glass"].add_box(0.0, yp + 13.5, -hall_sz * 0.5 - 7.5, 196.0, 0.45, 12.0, uv_meter_tile=6.0)
    for vx in range(-96, 100, 24):
        m["conc"].add_cylinder(float(vx), yp, -hall_sz * 0.5 - 10.5, 0.95, 0.90, 6.8, segments=12, smooth=True)

    # Airside (+Z) 7 Glazed Passenger Boarding Aerobridges & Gate Rotundas extending onto the apron
    for gx in range(-96, 104, 32):
        m["silver"].add_cylinder(float(gx), yp, hall_sz * 0.5 + 3.5, 3.8, 3.8, 12.5, segments=14, smooth=True, cap_top=True)
        m["silver"].add_box(float(gx) + 3.2, yp + 8.8, hall_sz * 0.5 + 15.5, 3.4, 3.2, 22.0, yaw=0.16, uv_meter_tile=4.0)
        m["sky"].add_box(float(gx) + 3.2, yp + 8.9, hall_sz * 0.5 + 15.5, 3.6, 1.8, 20.0, yaw=0.16, uv_meter_tile=4.0)
        m["dark_steel"].add_cylinder(float(gx) + 5.0, yp, hall_sz * 0.5 + 25.0, 0.55, 0.55, 7.5, segments=10)

    # -----------------------------------------------------------------------
    # 46.0m Macau Airport Air Traffic Control Tower ("一粒米" Elliptical Sculpted ATC Tower)
    # Placed at South-East apron flank (tx=+114.0m, tz=+18.0m)
    # -----------------------------------------------------------------------
    tx_a, tz_a = 114.0, 18.0
    m["travertine"].add_cylinder(tx_a, yp, tz_a, 11.5, 10.8, 6.0, segments=24, smooth=True, cap_top=True)
    # Slender "grain-of-rice" curved concrete-and-silver shaft (y = 7.2 .. 34.5m)
    m["conc"].add_lathe(
        tx_a, tz_a,
        [(4.6, yp + 6.0), (5.2, 18.0), (4.8, 28.0), (4.2, 33.8), (6.8, 36.2)],
        segments=28, ellip_x=1.18, ellip_z=0.88, u_scale=8.0, v_scale=6.0,
    )
    # 360° Outward-Inclined Clear Structural Glass ATC Cab (y = 36.2 .. 40.6m)
    m["silver"].add_cylinder(tx_a, 35.8, tz_a, 6.6, 7.4, 0.65, segments=28, smooth=True, cap_top=True, cap_bottom=True)
    m["glass"].add_cylinder(tx_a, 36.45, tz_a, 7.1, 8.2, 3.6, segments=28, smooth=True, cap_top=True)
    m["silver"].add_cylinder(tx_a, 40.05, tz_a, 8.5, 6.2, 1.35, segments=28, smooth=True, cap_top=True, cap_bottom=True)
    m["led_primary"].add_cylinder(tx_a, 40.25, tz_a, 8.58, 8.52, 0.32, segments=28, smooth=True, cap_top=True)
    # Surface Movement Radar Radome & Aviation Strobe Mast reaching exact 46.0m!
    m["shell"].add_sphere(tx_a, 42.6, tz_a, 2.35, 2.15, 2.35, rings=8, sectors=18)
    m["silver"].add_cylinder(tx_a, 44.5, tz_a, 0.25, 0.08, 1.5, segments=10, smooth=True, cap_top=True)
    m["led_secondary"].add_sphere(tx_a, 45.85, tz_a, 0.28, 0.28, 0.28, rings=5, sectors=10)

    return cbc.save_pbr_glb(out_path, m, "macau-intl-airport-terminal")


def build_sai_van_bridge(out_path: Path) -> Dict[str, int]:
    """10. 西湾大桥 (Sai Van Bridge, 88.0m, category='bridge'):
    Macau's signature double-deck concrete cable-stayed sea bridge with twin M-arch 88m pylons."""
    m = cbc.make_pbr_builders()

    # Span along local X axis (-300m .. +300m), width along local Z (-15.5m .. +15.5m)
    span_len = 600.0
    deck_w = 29.5
    lower_y = 19.8  # Typhoon-enclosed LRT & emergency highway box-girder lower deck
    upper_y = 26.2  # 6-lane open sea-crossing upper highway deck

    # Continuous double-deck concrete box-girder superstructure (enclosed lower tunnel + cantilevered upper wings)
    m["conc"].add_box(0.0, 0.5 * (lower_y + upper_y), 0.0, span_len, upper_y - lower_y, 20.6, uv_meter_tile=10.0)
    m["conc"].add_box(0.0, upper_y + 0.65, 0.0, span_len, 1.3, deck_w, uv_meter_tile=10.0)
    m["charcoal"].add_box(0.0, upper_y + 1.36, 0.0, span_len, 0.14, deck_w - 2.4, uv_meter_tile=12.0)

    # Lower typhoon-proof deck side ventilation louver windows & LED marine navigation contour strip
    for sgn_z in (-1.0, 1.0):
        m["dark_steel"].add_box(0.0, lower_y + 3.2, sgn_z * 10.38, span_len - 8.0, 2.2, 0.25, uv_meter_tile=8.0)
        m["silver"].add_box(0.0, upper_y + 1.85, sgn_z * (deck_w * 0.5 - 0.35), span_len, 0.95, 0.45, uv_meter_tile=6.0)
        m["led_secondary"].add_box(0.0, upper_y + 0.85, sgn_z * (deck_w * 0.5 + 0.08), span_len, 0.32, 0.22)

    # Approach marine viaduct piers in sea water (y = -5.5m .. lower_y)
    for px_pier in (-265.0, -205.0, -148.0, 148.0, 205.0, 265.0):
        m["granite"].add_cylinder(px_pier, -5.5, 0.0, 8.5, 7.8, 7.8, segments=16, smooth=True, cap_top=True)
        for sz_p in (-6.2, 6.2):
            m["conc"].add_box(px_pier, 0.5 * (2.0 + lower_y), sz_p, 4.4, lower_y - 2.0, 3.8, uv_meter_tile=6.0)
        m["conc"].add_box(px_pier, lower_y - 1.2, 0.0, 5.2, 2.4, 20.2, uv_meter_tile=6.0)

    # Twin 88.0m Sculpted "M"-Arch Double-Portal Concrete Cable-Stayed Pylons at x = -90m and x = +90m!
    for px_t in (-90.0, 90.0):
        # Anti-ship-collision elliptical granite & concrete pile cap dolphin in the channel
        m["granite"].add_lathe(
            px_t, 0.0,
            [(1.0, -6.0), (1.0, 2.8), (0.86, 4.2)],
            segments=24, ellip_x=15.0, ellip_z=23.5, u_scale=10.0, v_scale=3.0,
        )
        m["conc"].add_cylinder(px_t, 4.0, 0.0, 12.5, 11.8, 0.6, segments=20, smooth=True, cap_top=True)

        # Outer & central M-arch tower legs rising to 88.0m
        for sz_leg in (-15.8, 15.8):
            m["conc"].add_tube((px_t, 3.5, sz_leg * 1.05), (px_t, 56.0, sz_leg * 0.92), radius=2.65, segments=10)
            m["conc"].add_tube((px_t, 56.0, sz_leg * 0.92), (px_t, 84.5, sz_leg * 0.52), radius=2.25, segments=10)
        # Central spine pier rising up between the twin decks and forming the iconic "M" arch crown (y = 3.5..88.0m)!
        m["conc"].add_box(px_t, 44.0, 0.0, 5.6, 81.0, 3.8, uv_meter_tile=8.0)
        # Double arched "M" crown portals joining outer legs to the central 88.0m spire crest
        for sgn_m in (-1.0, 1.0):
            m["conc"].add_tube((px_t, 76.0, sgn_m * 10.2), (px_t, 86.2, sgn_m * 4.5), radius=2.1, segments=8)
            m["conc"].add_tube((px_t, 86.2, sgn_m * 4.5), (px_t, 82.0, 0.0), radius=2.0, segments=8)
            m["led_primary"].add_tube((px_t, 30.0, sgn_m * 14.8), (px_t, 84.5, sgn_m * 8.2), radius=0.26, segments=6)
        # Cross portal beams below lower deck, between decks, and upper tie beam
        m["conc"].add_box(px_t, 17.6, 0.0, 5.4, 3.2, 33.0, uv_meter_tile=6.0)
        m["conc"].add_box(px_t, 54.0, 0.0, 4.6, 3.0, 29.5, uv_meter_tile=6.0)
        m["conc"].add_box(px_t, 86.8, 0.0, 4.8, 2.4, 10.8, uv_meter_tile=4.0)
        m["led_secondary"].add_sphere(px_t, 87.75, 0.0, 0.45, 0.45, 0.45, rings=6, sectors=10)

        # Dual-plane semi-harp stay cables fanning symmetrically from central & outer pylon anchorages!
        for ci in range(1, 9):
            anchor_y = 52.0 + ci * 4.0
            span_dx = 16.0 + ci * 10.2
            for dir_x in (-1.0, 1.0):
                dx_end = px_t + dir_x * span_dx
                if abs(dx_end) > span_len * 0.49:
                    continue
                for sz_cab in (-14.6, 14.6):
                    top_z = sz_cab * (0.90 - 0.04 * ci)
                    m["silver"].add_tube(
                        (px_t, anchor_y, top_z),
                        (dx_end, upper_y + 1.3, sz_cab),
                        radius=0.17, segments=6,
                    )

    # Median highway lighting poles along upper deck
    for lx_p in range(-270, 275, 36):
        if abs(abs(lx_p) - 90) < 10:
            continue
        m["silver"].add_cylinder(float(lx_p), upper_y + 1.3, 0.0, 0.16, 0.11, 9.5, segments=6)
        m["led_secondary"].add_box(float(lx_p), upper_y + 10.8, 0.0, 0.45, 0.24, 3.2)

    return cbc.save_pbr_glb(out_path, m, "sai-van-bridge")


def build_a_ma_temple(out_path: Path) -> Dict[str, int]:
    """11. 妈阁庙 (A-Ma Temple, 18.5m, UNESCO World Heritage in的风顺堂区/São Lourenço)."""
    m = cbc.make_pbr_builders()

    m["conc"].add_box(0.0, -2.0, 0.0, 42.0, 4.0, 34.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 0.55, 2.0, 38.0, 1.1, 30.0, uv_meter_tile=4.0)
    yp = 1.1

    # Carved Granite Memorial Archway (妈阁庙石牌坊) & Gate Pavilion on Barra Square (-X waterfront)
    for pz_g in (-4.8, -1.8, 1.8, 4.8):
        h_p = 7.4 if abs(pz_g) < 2.5 else 6.0
        m["granite"].add_box(-15.5, yp + h_p * 0.5, pz_g, 0.72, h_p, 0.72, uv_meter_tile=2.0)
    cbc._add_heritage_eave_roof(m["clay_tile"], m["wood"], m["led_secondary"], -15.5, yp + 7.2, 0.0, 3.2, 5.4, ridge_h=1.8)
    cbc._add_heritage_eave_roof(m["clay_tile"], m["wood"], m["led_secondary"], -15.5, yp + 5.8, -3.4, 2.8, 4.0, ridge_h=1.4)
    cbc._add_heritage_eave_roof(m["clay_tile"], m["wood"], m["led_secondary"], -15.5, yp + 5.8, 3.4, 2.8, 4.0, ridge_h=1.4)

    # Zhengjiao Chanlin Hall (正觉禅林, y = 1.1..10.8m)
    m["travertine"].add_box(-3.0, yp + 0.6, -5.0, 15.0, 1.2, 12.5, uv_meter_tile=4.0)
    m["jiangnan"].add_box(-3.0, yp + 3.8, -5.0, 13.2, 5.2, 10.6, uv_meter_tile=5.0)
    for px_c in (-8.5, -5.0, -1.0, 2.5):
        m["wood"].add_cylinder(px_c, yp + 1.2, 0.5, 0.26, 0.24, 5.0, segments=8)
    cbc._add_heritage_eave_roof(m["clay_tile"], m["wood"], m["led_secondary"], -3.0, yp + 6.3, -5.0, 16.4, 13.8, ridge_h=3.1)

    # Tiered Barra Hill cliffside granite terraces, boulder carvings & upper Hongren / Guanyin Pavilions (up to 18.5m!)
    m["granite"].add_box(8.5, yp + 3.2, 2.5, 18.5, 6.4, 22.0, uv_meter_tile=4.0)
    # Stone cliff steps ascending East (+X)
    for si in range(10):
        m["granite"].add_box(-1.5 + si * 0.9, yp + 0.35 + si * 0.6, 5.5, 1.1, 0.7, 4.2, uv_meter_tile=2.5)
    # Upper Hongren Hall & Cliffside Guanyin Pavilion
    hy_u = yp + 6.4
    m["brick"].add_box(9.0, hy_u + 2.6, 3.0, 11.5, 5.2, 9.5, uv_meter_tile=4.0)
    cbc._add_heritage_eave_roof(m["clay_tile"], m["wood"], m["led_secondary"], 9.0, hy_u + 5.1, 3.0, 14.5, 12.2, ridge_h=3.2)
    m["granite"].add_box(12.5, hy_u + 4.8, -5.5, 8.5, 3.8, 8.0, uv_meter_tile=3.0)
    m["jiangnan"].add_box(12.5, hy_u + 8.3, -5.5, 6.8, 3.4, 6.4, uv_meter_tile=4.0)
    cbc._add_heritage_eave_roof(m["clay_tile"], m["wood"], m["led_secondary"], 12.5, hy_u + 9.9, -5.5, 9.4, 8.8, ridge_h=2.5)

    # Bronze incense burner鼎 & ancient cliff banyan trees
    m["bronze"].add_cylinder(-9.5, yp, 3.2, 0.95, 1.15, 1.8, segments=12, smooth=True, cap_top=True)
    for tx_b, ty_b, tz_b in ((-11.0, yp, 10.5), (3.5, hy_u, 10.5), (14.0, hy_u, 8.5)):
        cbc._add_tree(m, tx_b, ty_b, tz_b, sc=1.15)

    return cbc.save_pbr_glb(out_path, m, "a-ma-temple")


def build_penha_chapel(out_path: Path) -> Dict[str, int]:
    """12. 主教山小堂 (Chapel of Our Lady of Penha, 26.0m): Gothic hilltop stone sanctuary & belvedere terrace."""
    m = cbc.make_pbr_builders()

    m["conc"].add_box(0.0, -2.5, 0.0, 44.0, 5.0, 38.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 1.1, 0.0, 40.0, 2.2, 34.0, uv_meter_tile=4.0)
    yp = 2.2

    # Scenic Sai Van Lake Belvedere Courtyard & White Marble Virgin Mary Statue Pedestal (+Z south overlook)
    m["travertine"].add_cylinder(0.0, yp, 11.5, 3.2, 2.8, 1.4, segments=16, smooth=True, cap_top=True)
    m["shell"].add_cylinder(0.0, yp + 1.4, 11.5, 0.95, 0.82, 2.8, segments=12, smooth=True, cap_top=True)
    m["shell"].add_cylinder(0.0, yp + 4.2, 11.5, 0.46, 0.32, 2.4, segments=12, smooth=True, cap_top=True)
    m["shell"].add_sphere(0.0, yp + 6.8, 11.5, 0.25, 0.28, 0.25, rings=5, sectors=10)

    # Stone Chapel Nave with Arched Cloister Veranda & Pitched Terracotta Roof
    m["stone"].add_box(-2.5, yp + 5.2, -2.5, 14.8, 10.4, 21.0, uv_meter_tile=5.0)
    for vz in range(-10, 8, 4):
        m["granite"].add_box(-10.1, yp + 5.0, float(vz), 0.85, 10.0, 0.95, uv_meter_tile=3.0)
        m["granite"].add_box(5.1, yp + 5.0, float(vz), 0.85, 10.0, 0.95, uv_meter_tile=3.0)
    for ri in range(5):
        t = ri / 5.0
        m["clay_tile"].add_box(-2.5, yp + 10.7 + ri * 0.65, -2.5, 15.6 * (1.0 - 0.80 * t), 0.72, 21.8, uv_meter_tile=4.0)

    # Soaring Pointed Neo-Gothic Stone Bell-Tower Spire (reaching 26.0m) on South-East Corner
    bx_t, bz_t = 6.2, 5.2
    m["stone"].add_box(bx_t, yp + 7.8, bz_t, 6.4, 15.6, 6.4, uv_meter_tile=4.0)
    m["dark_steel"].add_box(bx_t, yp + 12.8, bz_t, 3.2, 3.8, 6.6, uv_meter_tile=3.0)
    m["dark_steel"].add_box(bx_t, yp + 12.8, bz_t, 6.6, 3.8, 3.2, uv_meter_tile=3.0)
    # Octagonal Gothic stone spire & cross reaching 26.0m
    m["granite"].add_cylinder(bx_t, yp + 15.6, bz_t, 3.6, 0.28, 7.0, segments=8, smooth=False, cap_top=True)
    m["led_secondary"].add_box(bx_t, yp + 15.5, bz_t, 6.8, 0.30, 6.8)
    m["bronze"].add_box(bx_t, yp + 23.2, bz_t, 0.16, 1.2, 0.16, uv_meter_tile=1.0)
    m["bronze"].add_box(bx_t, yp + 23.4, bz_t, 0.76, 0.16, 0.16, uv_meter_tile=1.0)

    return cbc.save_pbr_glb(out_path, m, "penha-chapel")


def build_galaxy_macau(out_path: Path) -> Dict[str, int]:
    """13. 澳门银河综合度假城 (Galaxy Macau, 158.0m): Royal golden-travertine palace towers & 24k gold cupolas."""
    m = cbc.make_pbr_builders()

    m["conc"].add_box(0.0, -2.2, 0.0, 238.0, 4.4, 186.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.75, 0.0, 232.0, 1.5, 180.0, uv_meter_tile=8.0)
    yp = 1.5

    # Palatial Podium & Elevated Grand Resort Deck Sky-Wave Pool Garden (y = 1.5..28.5m)
    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["gold"], m["conc"],
        0.0, yp, 0.0, 204.0, 25.0, 146.0,
        bays_x=18, bays_z=14, floors=5, recess_m=0.52, parapet_h=1.4, sub_mullions=1,
    )
    # Grand Resort Deck wave pool & tropical sky garden on podium roof
    m["teal"].add_box(0.0, yp + 25.4, 12.0, 118.0, 0.5, 48.0, uv_meter_tile=10.0)
    for gx in range(-60, 65, 24):
        _add_palm_tree(m, float(gx), yp + 25.2, 38.0, h=6.5)

    # Twin Royal Palatial Towers (at x = -54m and x = +54m) crowned with signature 24k Golden Cupolas & Spires (158.0m)
    y_pod = yp + 25.0  # 26.5m
    shaft_h = 98.5     # y = 26.5 .. 125.0m
    for tx_g in (-54.0, 54.0):
        lk.add_recessed_building_box(
            m["travertine"], m["bronze"], m["gold"], m["conc"],
            tx_g, y_pod, -16.0, 66.0, shaft_h, 34.0,
            bays_x=10, bays_z=6, floors=24, recess_m=0.45, parapet_h=1.2, sub_mullions=1,
        )
        # 4 Corner golden minarets around each tower roof
        yc = y_pod + shaft_h
        m["led_secondary"].add_box(tx_g, yc + 1.4, -16.0, 68.0, 0.45, 36.0)
        for dx_m in (-28.5, 28.5):
            for dz_m in (-13.5, 13.5):
                m["travertine"].add_cylinder(tx_g + dx_m, yc, -16.0 + dz_m, 2.8, 2.5, 8.5, segments=12, smooth=True, cap_top=True)
                m["gold"].add_sphere(tx_g + dx_m, yc + 9.8, -16.0 + dz_m, 3.0, 3.6, 3.0, rings=7, sectors=14)
                m["bronze"].add_cylinder(tx_g + dx_m, yc + 13.0, -16.0 + dz_m, 0.35, 0.08, 5.5, segments=8, smooth=True)

        # Central 24k Golden Drum, Ribbed Lotus-Onion Cupola & Laser Spire reaching 158.0m!
        m["travertine"].add_cylinder(tx_g, yc, -16.0, 12.8, 11.8, 9.5, segments=24, smooth=True, cap_top=True)
        m["gold"].add_lathe(
            tx_g, -16.0,
            [(10.2, yc + 9.5), (13.4, yc + 14.5), (11.2, yc + 19.5), (4.5, yc + 23.8), (1.4, yc + 26.2)],
            segments=28, u_scale=12.0, v_scale=5.0,
        )
        m["led_secondary"].add_cylinder(tx_g, yc + 9.3, -16.0, 12.1, 12.0, 0.45, segments=24, smooth=True, cap_top=True)
        m["bronze"].add_cylinder(tx_g, yc + 26.2, -16.0, 1.15, 0.14, 6.8, segments=12, smooth=True, cap_top=True)

    # Central Diamond Atrium Rotunda Cupola at entrance forecourt (+Z)
    m["travertine"].add_cylinder(0.0, yp, 62.0, 20.0, 18.8, 22.0, segments=24, smooth=True, cap_top=True)
    m["gold"].add_lathe(
        0.0, 62.0,
        [(16.5, yp + 22.0), (18.8, yp + 27.5), (12.0, yp + 34.0), (2.2, yp + 39.5)],
        segments=28, u_scale=12.0, v_scale=4.0,
    )
    m["led_secondary"].add_cylinder(0.0, yp + 39.5, 62.0, 1.4, 0.18, 7.5, segments=10, smooth=True)

    return cbc.save_pbr_glb(out_path, m, "galaxy-macau")


def build_portas_do_cerco(out_path: Path) -> Dict[str, int]:
    """14. 关闸拱门及纪念广场 (Portas do Cerco 1871 Historic Border Gate Arch, 22.0m, 花地玛堂区)."""
    m = cbc.make_pbr_builders()

    m["conc"].add_box(0.0, -1.8, 0.0, 42.0, 3.6, 30.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 0.50, 0.0, 38.0, 1.0, 26.0, uv_meter_tile=4.0)
    yp = 1.0

    # 1871 Yellow-Ochre & White Neoclassical Triumphal Border Gate Arch
    # 4 massive piers framing central carriage archway & 2 side pedestrian archways
    for px_p, pw_p in ((-8.2, 3.0), (-3.4, 2.8), (3.4, 2.8), (8.2, 3.0)):
        m["travertine"].add_box(px_p, yp + 5.6, 0.0, pw_p, 11.2, 5.4, uv_meter_tile=3.0)
        m["shell"].add_box(px_p, yp + 5.6, 0.0, pw_p * 0.55, 10.6, 5.65, uv_meter_tile=3.0)
    # Upper entablature frieze, inscribed attic story & neoclassical cornice (y = 12.2 .. 22.0m)
    m["travertine"].add_box(0.0, yp + 12.8, 0.0, 20.2, 3.4, 5.6, uv_meter_tile=4.0)
    m["shell"].add_box(0.0, yp + 14.7, 0.0, 21.2, 0.65, 6.2, uv_meter_tile=3.0)
    m["travertine"].add_box(0.0, yp + 17.2, 0.0, 12.8, 4.4, 4.6, uv_meter_tile=3.5)
    m["shell"].add_box(0.0, yp + 17.2, 0.0, 8.6, 2.6, 4.85, uv_meter_tile=3.0)
    m["shell"].add_box(0.0, yp + 19.6, 0.0, 13.6, 0.62, 5.2, uv_meter_tile=3.0)
    m["led_secondary"].add_box(0.0, yp + 14.3, 0.0, 20.8, 0.24, 5.9)
    # Twin classical stone globe finials & central crest reaching 22.0m
    for sgn in (-1.0, 1.0):
        m["shell"].add_sphere(sgn * 5.8, yp + 20.4, 0.0, 0.58, 0.58, 0.58, rings=6, sectors=12)
    m["bronze"].add_cylinder(0.0, yp + 19.9, 0.0, 0.55, 0.14, 1.1, segments=10, smooth=True)

    # Reflecting fountain strip & palms in Border Gate Square (+Z south plaza)
    m["teal"].add_box(0.0, yp + 0.18, 8.2, 16.0, 0.36, 4.5, uv_meter_tile=4.0)
    for sx_p in (-14.5, 14.5):
        _add_palm_tree(m, sx_p, yp, 7.5, h=6.2)

    return cbc.save_pbr_glb(out_path, m, "portas-do-cerco")


def build_chapel_st_francis_coloane(out_path: Path) -> Dict[str, int]:
    """15. 路环圣方济各圣堂及前地 (Chapel of St. Francis Xavier, 16.5m, 1928 Portuguese Baroque in Coloane)."""
    m = cbc.make_pbr_builders()

    m["conc"].add_box(0.0, -1.6, 0.0, 28.0, 3.2, 30.0, uv_meter_tile=5.0)
    # Black-and-white Portuguese wave mosaic plaza (Largo Eduardo Marques)
    m["granite"].add_box(0.0, 0.45, 0.0, 24.5, 0.9, 26.5, uv_meter_tile=3.5)
    yp = 0.9

    # Cream-yellow & white Portuguese Baroque Chapel Nave (z = -10.5..+3.5m)
    m["travertine"].add_box(0.0, yp + 4.4, -3.2, 11.4, 8.8, 15.2, uv_meter_tile=4.0)
    # White classical pilasters, arched blue/wood portal & signature oval window trim on front (+Z) facade
    for px_c in (-5.3, -2.4, 2.4, 5.3):
        m["shell"].add_box(px_c, yp + 4.5, 4.45, 0.72, 9.0, 0.35, uv_meter_tile=2.5)
    m["wood"].add_box(0.0, yp + 1.9, 4.48, 2.3, 3.8, 0.32, uv_meter_tile=2.0)
    m["shell"].add_cylinder(0.0, yp + 6.4, 4.45, 1.15, 1.15, 0.35, segments=16, smooth=True, cap_top=True)
    m["sky"].add_cylinder(0.0, yp + 6.45, 4.55, 0.85, 0.85, 0.30, segments=16, smooth=True, cap_top=True)

    # Terracotta pitched roof + Baroque curved belfry gable with bronze bell & cross reaching 16.5m
    for ri in range(5):
        t = ri / 5.0
        m["clay_tile"].add_box(0.0, yp + 9.1 + ri * 0.48, -3.2, 12.2 * (1.0 - 0.80 * t), 0.54, 15.8, uv_meter_tile=3.5)
    m["travertine"].add_box(0.0, yp + 11.2, 4.15, 5.2, 4.4, 1.1, uv_meter_tile=2.5)
    m["shell"].add_box(0.0, yp + 13.5, 4.15, 5.6, 0.45, 1.3, uv_meter_tile=2.0)
    m["bronze"].add_cylinder(0.0, yp + 11.4, 4.2, 0.42, 0.24, 0.8, segments=10, smooth=True)
    m["bronze"].add_box(0.0, yp + 14.7, 4.15, 0.16, 1.8, 0.16, uv_meter_tile=1.0)
    m["bronze"].add_box(0.0, yp + 15.1, 4.15, 1.0, 0.16, 0.16, uv_meter_tile=1.0)
    m["led_secondary"].add_box(0.0, yp + 8.9, 4.55, 11.6, 0.20, 0.24)

    # Largo Eduardo Marques 1910 stone monument obelisk in front of the chapel (+Z = +9.8m)
    m["granite"].add_box(0.0, yp + 0.55, 9.8, 2.8, 1.1, 2.8, uv_meter_tile=2.0)
    m["granite"].add_cylinder(0.0, yp + 1.1, 9.8, 0.72, 0.20, 4.6, segments=4, smooth=False, cap_top=True)

    return cbc.save_pbr_glb(out_path, m, "chapel-of-st-francis-coloane")


HEROES_BY_DISTRICT: Dict[str, List[dict]] = {
    "nossa-senhora-de-fatima": [
        {
            "id": "portas-do-cerco",
            "name": "关闸拱门（1871历史纪念拱门及广场）",
            "nameEn": "Portas do Cerco (1871 Historic Border Gate Arch)",
            "lon": 113.54920,
            "lat": 22.21594,
            "heightM": 22.0,
            "cutoutRadiusM": 22.0,
            "replacesOsmIds": [173864406],
            "matchNameRegex": r"關閘拱門|Portas do Cerco$",
            "architect": "葡萄牙驻澳工程兵团新古典凯旋拱门设计 (1871)",
            "floors": 2,
            "structuralSystem": "葡式新古典米黄粉刷三拱凯旋门石砌结构 + 铭文阁楼层 + 双石球冠顶",
            "keyFeaturesVerified": [
                "三孔凯旋门拱券立面（中央高拱主门 + 两侧行人边拱 + 白色古典壁柱与檐口）",
                "顶部历史铭文牌楼与双石球装饰冠顶及关闸前地水景棕榈广场",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Portas_do_Cerco",
                "https://www.openstreetmap.org/way/173864406",
            ],
            "builder": build_portas_do_cerco,
        },
    ],
    "santo-antonio": [
        {
            "id": "ruins-of-st-pauls",
            "name": "大三巴牌坊（圣保禄大教堂遗址）",
            "nameEn": "Ruins of St. Paul's (Mater Dei Facade)",
            "lon": 113.54086,
            "lat": 22.19746,
            "heightM": 27.5,
            "cutoutRadiusM": 18.0,
            "replacesOsmIds": [192183185],
            "matchNameRegex": r"^大三巴牌坊|Ruínas de São Paulo",
            "architect": "Carlo Spinola S.J. (1602–1640 · UNESCO 澳门历史城区)",
            "floors": 5,
            "structuralSystem": "68级花岗岩礼仪大阶梯 + 五层巴洛克花岗岩石雕立面（10根爱奥尼/科林斯壁柱、三拱圣像壁龛、涡卷山花与青铜十字架）+ 背侧钢构观景廊",
            "keyFeaturesVerified": [
                "南向68级花岗岩大阶梯及石雕栏河，精准衔接耶稣会纪念广场地形高差",
                "五层巴洛克花岗岩立面：首层三座深凹石门（MATER DEI / IHS）与10根爱奥尼柱、二至四层科林斯柱与圣像拱龛、两侧涡卷扶壁及方尖碑、五层三角山花与27.5米青铜十字架",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Ruins_of_St._Paul%27s",
                "https://www.openstreetmap.org/way/192183185",
            ],
            "builder": build_ruins_of_st_pauls,
        },
    ],
    "sao-lazaro": [
        {
            "id": "guia-lighthouse",
            "name": "东望洋炮台、灯塔及圣母雪地殿圣堂",
            "nameEn": "Guia Fortress, Chapel & 1865 Guia Lighthouse",
            "lon": 113.54969,
            "lat": 22.19651,
            "heightM": 24.0,
            "cutoutRadiusM": 32.0,
            "replacesOsmIds": [230576208, 230576209, 230576210, 643625401, 1046208156, 755265986],
            "matchNameRegex": r"東望洋燈塔|東望洋炮台|聖母雪地殿|Farol da Guia",
            "architect": "Carlos Vicente da Rocha (1865 灯塔) / 1622 炮台与圣堂 · UNESCO 世界遗产",
            "floors": 4,
            "structuralSystem": "17世纪花岗岩斜坡棱堡城墙与古铜火炮 + 100%外向法线纯白镶金古典圆柱灯塔与旋转玻璃灯笼穹顶 + 1622年红瓦坡顶圣母雪地殿圣堂",
            "keyFeaturesVerified": [
                "1865年中国沿海首座现代灯塔：纯白渐收圆柱塔身、暖金古典线脚环箍、铁艺观景环廊、透明玻璃灯室与发光旋转航标灯芯",
                "东望洋花岗岩斜坡炮台雉堞城墙、转角哨亭、青铜古炮及毗邻圣母雪地殿圣堂钟楼（圆柱/穹顶100%外向法线校验通过）",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Guia_Lighthouse",
                "https://www.openstreetmap.org/way/230576208",
            ],
            "builder": build_guia_lighthouse,
        },
    ],
    "se": [
        {
            "id": "macau-tower",
            "name": "澳门旅游塔及会展娱乐中心",
            "nameEn": "Macau Tower Convention & Entertainment Centre",
            "lon": 113.53680,
            "lat": 22.17981,
            "heightM": 338.0,
            "cutoutRadiusM": 52.0,
            "replacesOsmIds": [21176879, 10366309, 848977875, 848977878, 848977879, 848977880, 470233572],
            "matchNameRegex": r"^澳門旅遊塔|Macau Tower",
            "architect": "Craig Craig Moller (Gordon Moller · 2001)",
            "floors": 63,
            "structuralSystem": "338米钢筋混凝土渐收核心筒（12榀底部扶壁肋 + 3道外挂观光电梯导轨）+ 223米多层外倾结构玻璃观景舱与Skywalk空中漫步环廊 + 90米红白航标钢桅杆 + 滨海会展中心",
            "keyFeaturesVerified": [
                "338.0米精确高度：纤细混凝土主轴 + 216–235米四层全周外倾结构玻璃观光舱与Skywalk X外挑空中漫步平台 + 90米分段钢通讯桅杆",
                "全塔筒、观光舱与天线桅杆圆柱/圆台曲面通过 100% 外向径向法线校验（dot(normal, radial) > 0），并整合东翼滨海会展娱乐中心",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Macau_Tower",
                "https://www.skyscrapercenter.com/building/macau-tower/9271",
            ],
            "builder": build_macau_tower,
        },
        {
            "id": "grand-lisboa",
            "name": "新葡京酒店",
            "nameEn": "Grand Lisboa Macau",
            "lon": 113.54337,
            "lat": 22.19090,
            "heightM": 261.0,
            "cutoutRadiusM": 55.0,
            "replacesOsmIds": [192182404, 192182405],
            "matchNameRegex": r"^新葡京|Hotel Grand Lisboa",
            "architect": "DLN Architects (刘荣广伍振民建筑师事务所 · 2008)",
            "floors": 52,
            "structuralSystem": "巨型金色斜交网格球形“法贝热彩蛋”裙房穹顶 + 盛放金色莲花瓣渐变双曲玻璃幕墙摩天塔楼 + 不对称高低错落金色尖瓣塔冠（261.0m）",
            "keyFeaturesVerified": [
                "首层巨型金色万花筒蛋形穹顶裙房（香槟金斜交菱形钢网肋 + 鎏金玻璃幕墙 + 礼仪门廊）",
                "束腰收分后向上盛放的8片叠层金色莲花瓣主塔楼与腰部12枚外展金莲花萼，顶部收束为错落尖刺花瓣冠顶与261米金尖塔",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Grand_Lisboa",
                "https://www.skyscrapercenter.com/building/grand-lisboa/909",
            ],
            "builder": build_grand_lisboa,
        },
        {
            "id": "macao-science-center",
            "name": "澳门科学馆",
            "nameEn": "Macao Science Center",
            "lon": 113.55708,
            "lat": 22.18624,
            "yawDeg": -35.0,
            "heightM": 58.0,
            "cutoutRadiusM": 112.0,
            "replacesOsmIds": [2590433],
            "matchNameRegex": r"澳門科學館|Macau Science Cent",
            "architect": "Pei Partnership Architects & I.M. Pei (贝聿铭建筑师事务所 · 2009)",
            "floors": 6,
            "structuralSystem": "贝聿铭标志性非对称斜圆锥银色阳极氧化铝板主展馆（外绕螺旋观景长廊与挑空海景玻璃舱）+ 半球形天文馆穹顶 + 菱形几何会议翼楼",
            "keyFeaturesVerified": [
                "58.0米倾斜银色金属非对称圆锥体展览中心，外绕三维螺旋上升玻璃观海坡道与顶部斜切玻璃采光天窗",
                "毗邻半球形金属穹顶天文馆与菱形几何会议展览翼楼，斜圆锥与半球穹顶 100% 通过外向径向法线校验（dot(normal, radial) > 0）",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Macau_Science_Center",
                "https://www.openstreetmap.org/relation/2590433",
            ],
            "builder": build_macao_science_center,
        },
        {
            "id": "sai-van-bridge",
            "name": "西湾大桥",
            "nameEn": "Sai Van Bridge",
            "category": "bridge",
            "countsTowardBuildingCoverage": False,
            "lon": 113.53674,
            "lat": 22.17128,
            "yawDeg": -65.07,
            "heightM": 88.0,
            "cutoutRadiusM": 18.0,
            "replacesOsmIds": [],
            "architect": "中铁大桥勘测设计院 / 澳门双层跨海斜拉桥工程 (2004)",
            "floors": 2,
            "structuralSystem": "双塔双索面“M”形混凝土拱门主塔（高88.0米）+ 上下双层混凝土箱梁（上层双向六车道跨海公路 + 下层全封闭防台风轻轨及应急通道）",
            "keyFeaturesVerified": [
                "两座88.0米标志性“M”字双拱门造型钢筋混凝土索塔与防撞椭圆形海中承台",
                "上下双层箱梁桥面（上层开敞公路桥面 + 下层台风全天候轻轨箱梁通道）及对称扇形双索面斜拉钢索",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Sai_Van_Bridge",
                "https://www.openstreetmap.org/way/46510094",
            ],
            "builder": build_sai_van_bridge,
        },
    ],
    "sao-lourenco": [
        {
            "id": "a-ma-temple",
            "name": "妈阁庙",
            "nameEn": "A-Ma Temple (Templo de A-Má)",
            "lon": 113.53127,
            "lat": 22.18608,
            "heightM": 18.5,
            "cutoutRadiusM": 22.0,
            "replacesOsmIds": [192187333],
            "matchNameRegex": r"^媽閣廟|Templo de A-Ma",
            "architect": "明成化二十四年（1488年）闽南摩崖古刹群 · UNESCO 澳门历史城区",
            "floors": 3,
            "structuralSystem": "花岗岩四柱三间石牌坊与山门 + 正觉禅林琉璃飞檐歇山殿宇 + 依山摩崖石阶与弘仁殿/观音阁多重院落",
            "keyFeaturesVerified": [
                "妈阁庙前地花岗岩石雕牌坊、正觉禅林飞檐翘角琉璃瓦殿宇与庭院青铜香炉古榕",
                "依妈阁山崖层叠而上的花岗岩石阶、弘仁殿与山顶观音阁院落群",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:A-Ma_Temple",
                "https://www.openstreetmap.org/way/192187333",
            ],
            "builder": build_a_ma_temple,
        },
        {
            "id": "penha-chapel",
            "name": "主教山小堂（西望洋圣堂）",
            "nameEn": "Chapel of Our Lady of Penha",
            "lon": 113.53512,
            "lat": 22.18684,
            "heightM": 26.0,
            "cutoutRadiusM": 24.0,
            "replacesOsmIds": [655240811, 655240802],
            "matchNameRegex": r"主教山小堂|主教山教堂|Ermida.*Penha",
            "architect": "西望洋山顶新哥特式石砌圣堂 (1622始建 / 1935重建)",
            "floors": 3,
            "structuralSystem": "山顶花岗岩观景台基与大理石圣母像 + 拱廊石砌礼拜堂与红瓦坡顶 + 26米哥特式八角尖顶钟楼",
            "keyFeaturesVerified": [
                "西望洋山巅俯瞰西湾湖的花岗岩眺望露台与洁白大理石圣母立像基座",
                "石砌拱廊礼拜堂与标志性高耸哥特尖锥钟楼及十字架冠顶",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Chapel_of_Our_Lady_of_Penha_(Macau)",
                "https://www.openstreetmap.org/way/655240811",
            ],
            "builder": build_penha_chapel,
        },
    ],
    "taipa": [
        {
            "id": "macau-intl-airport-terminal",
            "name": "澳门国际机场客运大楼及控制塔台",
            "nameEn": "Macau International Airport Passenger Terminal & ATC Tower",
            "lon": 113.57442,
            "lat": 22.15760,
            "yawDeg": 128.8,
            "heightM": 46.0,
            "cutoutRadiusM": 135.0,
            "replacesOsmIds": [138258237, 499890162, 728804049, 289161784],
            "matchNameRegex": r"澳門國際機場客運大樓|空中交通控制塔",
            "architect": "澳门国际机场专营股份公司 (CAM · 1995)",
            "floors": 5,
            "structuralSystem": "大跨度弧形银色金属拱壳航站主楼 + 陆侧双层高架送客引桥雨棚 + 空侧7座玻璃登机廊桥 + 46.0米“一粒米”椭圆形空管控制塔台",
            "keyFeaturesVerified": [
                "236米弧形拱顶银色航站客运主楼、双层出发高架落客平台及空侧7条透明玻璃登机廊桥",
                "46.0米椭圆形流线混凝土与360°外倾玻璃空管控制塔台（俗称“一粒米”）及顶部场面监视雷达罩",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Macau_International_Airport",
                "https://www.openstreetmap.org/way/138258237",
            ],
            "builder": build_macau_intl_airport_terminal,
        },
    ],
    "cotai": [
        {
            "id": "venetian-macao",
            "name": "澳门威尼斯人度假村",
            "nameEn": "The Venetian Macao Resort Hotel",
            "lon": 113.56084,
            "lat": 22.14820,
            "heightM": 152.0,
            "cutoutRadiusM": 175.0,
            "replacesOsmIds": [192095915, 192095917, 192095888, 424248207],
            "matchNameRegex": r"澳門威尼斯人|威尼斯人綜藝館|威尼斯人劇場",
            "architect": "Aedas & HKS Architects (2007)",
            "floors": 39,
            "structuralSystem": "威尼斯总督宫双层文艺复兴拱廊与里亚托桥水景裙房 + 98米圣马可砖石钟楼 + 152米四翼风车/Y形暖金石材套房主塔楼 + 椭圆形穹顶威尼斯人综艺馆",
            "keyFeaturesVerified": [
                "金光大道前庭户外人工泻湖、里亚托廊桥、总督宫哥特文艺复兴双层柱廊及98米高圣马可钟楼尖塔",
                "152.0米多翼风车形暖金洞石与金色幕墙全套房酒店巨构（含红瓦坡顶阁楼塔冠）及西翼椭圆形穹顶威尼斯人综艺馆",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:The_Venetian_Macao",
                "https://www.skyscrapercenter.com/building/the-venetian/1472",
            ],
            "builder": build_venetian_macao,
        },
        {
            "id": "parisian-eiffel-tower",
            "name": "澳门巴黎人铁塔与酒店",
            "nameEn": "The Parisian Macao & Macau Eiffel Tower",
            "lon": 113.56195,
            "lat": 22.14363,
            "heightM": 162.0,
            "cutoutRadiusM": 125.0,
            "replacesOsmIds": [442462674, 442462676, 442462677],
            "matchNameRegex": r"澳門巴黎人|澳門巴黎鐵塔|Macau Eiffel Tower",
            "architect": " Bergman Walls & Associates (2016)",
            "floors": 38,
            "structuralSystem": "162.0米半比例抛物线四腿镂空钢桁架埃菲尔铁塔（底部四座半圆装饰钢拱 + 三层观景台 + 玻璃空中连廊）+ 150米法式孟莎斜坡灰岩屋顶X翼酒店与鎏金圆顶中庭",
            "keyFeaturesVerified": [
                "162.0米半比例澳门巴黎铁塔：四根抛物线内收钢格构角柱、底部半圆花式拱门、X形交叉斜撑桁架、1/2/37层三座观景台及塔尖航标",
                "西侧150米法式奥斯曼古典石材X形四翼酒店大楼（深灰孟莎陡坡屋顶与铜饰屋脊、鎏金圆顶入口大厅及凡尔赛几何园林）",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:The_Parisian_Macao",
                "https://www.openstreetmap.org/way/442462677",
            ],
            "builder": build_parisian_eiffel_tower,
        },
        {
            "id": "morpheus-city-of-dreams",
            "name": "摩珀斯酒店（新濠天地）",
            "nameEn": "Morpheus Hotel at City of Dreams",
            "lon": 113.56659,
            "lat": 22.14983,
            "heightM": 160.0,
            "cutoutRadiusM": 54.0,
            "replacesOsmIds": [609387455],
            "matchNameRegex": r"摩珀斯|Morpheus",
            "architect": "Zaha Hadid Architects (扎哈·哈迪德建筑事务所 · 2018)",
            "floors": 42,
            "structuralSystem": "全球首座自由形态高空外骨骼钢网结构摩天大楼：矩形蓝青色玻璃巨构中央镂空三座流体有机洞口，全立面及洞口包裹三维银色铝板斜交外骨骼网架（160.0m）",
            "keyFeaturesVerified": [
                "160.0米矩形雕塑感双塔连通玻璃单体，中央自下而上贯穿三座流体自由曲面镂空洞口与两道扭转空中连桥",
                "全四面幕墙及三座中央洞口内外完整包裹三维银色自由外骨骼斜交网格钢架（Exoskeleton Diagrid）及青白轮廓夜景灯效",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Morpheus_Macau",
                "https://www.skyscrapercenter.com/building/city-of-dreams-tower-5/16429",
            ],
            "builder": build_morpheus_city_of_dreams,
        },
        {
            "id": "galaxy-macau",
            "name": "澳门银河综合度假城",
            "nameEn": "Galaxy Macau Integrated Resort",
            "lon": 113.55468,
            "lat": 22.14765,
            "heightM": 158.0,
            "cutoutRadiusM": 145.0,
            "replacesOsmIds": [378848867, 1136872236],
            "matchNameRegex": r"^澳門銀河|Galaxy Macau",
            "architect": "Gary Goddard Entertainment / Wong & Ouyang (2011–2023)",
            "floors": 38,
            "structuralSystem": "皇家金色宫殿式双子超高层酒店塔楼 + 24K鎏金莲花洋葱形大穹顶与四角金宣礼塔冠（158.0m）+ 天浪淘园空中冲浪池花园裙房",
            "keyFeaturesVerified": [
                "两座158.0米宫殿式暖金洞石与金幕墙酒店主塔，屋顶饰有标志性24K鎏金棱纹大穹顶、四角金顶小塔及激光塔尖",
                "裙房屋顶天浪淘园（Grand Resort Deck）空中碧波冲浪池、热带棕榈花园及正门钻石大厅鎏金穹顶",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Galaxy_Macau",
                "https://www.openstreetmap.org/way/378848867",
            ],
            "builder": build_galaxy_macau,
        },
    ],
    "coloane": [
        {
            "id": "chapel-of-st-francis-coloane",
            "name": "路环圣方济各圣堂及前地",
            "nameEn": "Chapel of St. Francis Xavier, Coloane",
            "lon": 113.55147,
            "lat": 22.11692,
            "heightM": 16.5,
            "cutoutRadiusM": 16.0,
            "replacesOsmIds": [229184934],
            "matchNameRegex": r"路環聖方濟各聖堂|Chapel of Saint Francis Xavier",
            "architect": "路环市区1928年葡式巴洛克海滨圣堂",
            "floors": 2,
            "structuralSystem": "奶油黄与纯白壁柱葡式巴洛克立面 + 椭圆形彩窗与双层山花钟楼 + 红陶瓦坡屋顶 + 马忌士前地葡式碎石广场与纪念碑",
            "keyFeaturesVerified": [
                "1928年葡式巴洛克奶油黄立面、白色古典壁柱、椭圆形高窗、山花钟楼铜钟及十字架",
                "圣堂前马忌士前地广场与1910年花岗岩方尖纪念碑",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Chapel_of_St._Francis_Xavier_(Coloane)",
                "https://www.openstreetmap.org/way/229184934",
            ],
            "builder": build_chapel_st_francis_coloane,
        },
    ],
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Macau SAR 8-parish 3D city submodule.")
    parser.add_argument("--skip-extract", action="store_true", help="Skip OSM PBF extraction if raw-sources/macau is ready.")
    parser.add_argument("--ratio", type=float, default=0.060, help="Target LoD3 landmark ratio per parish (>=0.056).")
    args = parser.parse_args()

    if not args.skip_extract:
        cbc.extract_city_sources(CITY_SPEC)

    cbc.compile_city_districts(
        CITY_SPEC,
        hero_builders_by_district=HEROES_BY_DISTRICT,
        target_landmark_ratio=max(0.056, float(args.ratio)),
    )


if __name__ == "__main__":
    main()
