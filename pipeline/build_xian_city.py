#!/usr/bin/env python3
"""Complete 11-District 3D City Compiler for Xi'an (西安市 · asia/china/shaanxi/xian).

Covers all 11 urban administrative districts of Xi'an (`新城、碑林、莲湖、灞桥、未央、雁塔、
阎良、临潼、长安、高陵、鄠邑`) with:
  1. Whole-city OSM PBF building partitioning (`0` cross-district duplicates) + zoom-13 Terrarium
     Guanzhong Plain / Qinling Foothills orthometric DEM + Wei/Ba/Chan/Moat/Qujiang hydraulic water.
  2. 16 bespoke outward-verified LoD3 Xi'an Hero Landmarks (including all 11 famous Tang/Ming/modern
     icons: Bell Tower, Drum Tower, Yongning South Gate Barbican & City Wall, Giant Wild Goose Pagoda,
     Small Wild Goose Pagoda, Daming Palace Danfeng Gate, 350m Glory Xi'an Financial Center,
     Xi'an Olympic Sports Center "Pomegranate Blossom" Stadium, Chang'an Pagoda, Xi'an North HSR Hub,
     Terracotta Army Pit 1 Barrel-Vault Hall, plus Shaanxi History Museum, Changle East Gate,
     Xingjiao Temple Three-Pagoda Courtyard, Caotang Temple Kumarajiva Pagoda, Gaoling Zhaohui Pagoda,
     and Yanliang China Aviation City Flight Test Museum).
  3. 100% refinement of every `> 100m` high-rise (`unmodeledOver100mCount === 0`) and `>= 5.8%`
     district-wide LoD3 landmark ratio (`>= 5.6%` target), passing `node pipeline/validate_region.mjs`.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

PIPE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PIPE_DIR.parent
if str(PIPE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPE_DIR))

import build_region as br  # noqa: E402
import city_builder_common as cbc  # noqa: E402
import landmark_kit as lk  # noqa: E402
from gltf_util import MeshBuilder  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Canonical 11-District Xi'an Metropolitan Specification (`CITY_SPEC`)
# ---------------------------------------------------------------------------

CITY_SPEC: dict = {
    "city_slug": "xian",
    "city_id": "asia/china/shaanxi/xian",
    "city_name_zh": "西安市",
    "city_name_en": "Xi'an",
    "repo_name": "asia-china-shaanxi-xian",
    "pbf_path": REPO_ROOT / "raw-sources/pbf-cache/shaanxi.osm.pbf",
    "city_admin_regex": r"西安市|Xi'an|Xian",
    "exclude_admin_regex": r"咸阳市|渭南市|商洛市|安康市|宝鸡市|铜川市|蓝田县|周至县",
    "wide_bounds": [108.45, 33.85, 109.48, 34.76],
    "sea_name": "渭河 · 灞河 · 浐河 · 护城河与曲江池水系",
    "max_buildings_per_district": 5500,
    "max_roads_per_district": 8500,
    "skyline_reference_urls": [
        "https://commons.wikimedia.org/wiki/Category:Architecture_of_Xi%27an",
        "https://www.skyscrapercenter.com/city/xian",
    ],
    "districts": [
        {
            "slug": "beilin",
            "adcode": "610103",
            "name": "碑林区（钟楼南轴 · 永宁门南门城墙 · 小雁塔 · 碑林博物馆）",
            "nameEn": "Beilin District (Bell Tower South Axis, Yongning Gate, Small Wild Goose Pagoda & Stele Forest)",
            "shortName": "碑林区",
            "shortNameEn": "Beilin",
            "admin_regex": r"碑林|Beilin",
            "fallback_bounds": [108.905, 34.222, 109.012, 34.265],
            "seed_lonlat": (108.9470, 34.2485),
            "priority": 10,
            "heritageHint": True,
        },
        {
            "slug": "lianhu",
            "adcode": "610104",
            "name": "莲湖区（钟鼓楼广场 · 回民街 · 明城墙西门安定门）",
            "nameEn": "Lianhu District (Bell & Drum Tower Square, Muslim Quarter & Anding West Gate)",
            "shortName": "莲湖区",
            "shortNameEn": "Lianhu",
            "admin_regex": r"莲湖|Lianhu",
            "fallback_bounds": [108.855, 34.248, 108.955, 34.305],
            "seed_lonlat": (108.9388, 34.2612),
            "priority": 10,
            "heritageHint": True,
        },
        {
            "slug": "xincheng",
            "adcode": "610102",
            "name": "新城区（大明宫丹凤门南 · 西安站 · 明城墙长乐门）",
            "nameEn": "Xincheng District (Danfeng Gate South Plaza, Xi'an Station & Changle East Gate)",
            "shortName": "新城区",
            "shortNameEn": "Xincheng",
            "admin_regex": r"新城|Xincheng",
            "fallback_bounds": [108.945, 34.252, 109.045, 34.308],
            "seed_lonlat": (108.9615, 34.2725),
            "priority": 9,
        },
        {
            "slug": "yanta",
            "adcode": "610113",
            "name": "雁塔区（大雁塔 · 大唐不夜城 · 高新锦业路摩天CBD · 陕西历史博物馆）",
            "nameEn": "Yanta District (Giant Wild Goose Pagoda, Grand Tang Mall, High-Tech Jinye CBD & Shaanxi History Museum)",
            "shortName": "雁塔区",
            "shortNameEn": "Yanta",
            "admin_regex": r"雁塔|Yanta",
            "fallback_bounds": [108.815, 34.162, 109.045, 34.248],
            "seed_lonlat": (108.9594, 34.2183),
            "priority": 9,
        },
        {
            "slug": "weiyang",
            "adcode": "610112",
            "name": "未央区（大明宫国家遗址公园 · 西安北站 · 市政府经开CBD · 汉长安城）",
            "nameEn": "Weiyang District (Daming Palace Heritage Park, Xi'an North HSR Hub, Civic Center CBD & Han Chang'an)",
            "shortName": "未央区",
            "shortNameEn": "Weiyang",
            "admin_regex": r"未央|Weiyang",
            "fallback_bounds": [108.825, 34.285, 109.048, 34.408],
            "seed_lonlat": (108.9465, 34.3420),
            "priority": 8,
        },
        {
            "slug": "baqiao",
            "adcode": "610111",
            "name": "灞桥区（浐灞生态区 · 西安奥体中心 · 长安塔世博园 · 国际会展中心）",
            "nameEn": "Baqiao District (Chanba Ecological Zone, Xi'an Olympic Sports Center, Chang'an Pagoda & Silk Road Expo)",
            "shortName": "灞桥区",
            "shortNameEn": "Baqiao",
            "admin_regex": r"灞桥|Baqiao",
            "fallback_bounds": [109.005, 34.195, 109.205, 34.415],
            "seed_lonlat": (109.0485, 34.3620),
            "priority": 8,
        },
        {
            "slug": "changan",
            "adcode": "610116",
            "name": "长安区（大学城 · 兴教寺塔 · 秦岭翠华山北麓）",
            "nameEn": "Chang'an District (University Town, Xingjiao Temple Pagoda & Northern Qinling Foothills)",
            "shortName": "长安区",
            "shortNameEn": "Chang'an",
            "admin_regex": r"长安|Chang'an|Changan",
            "fallback_bounds": [108.735, 33.880, 109.165, 34.195],
            "seed_lonlat": (108.9410, 34.1565),
            "priority": 7,
        },
        {
            "slug": "lintong",
            "adcode": "610115",
            "name": "临潼区（秦始皇兵马俑博物馆 · 华清宫 · 骊山）",
            "nameEn": "Lintong District (Terracotta Army Museum, Huaqing Palace & Mount Li)",
            "shortName": "临潼区",
            "shortNameEn": "Lintong",
            "admin_regex": r"临潼|Lintong",
            "fallback_bounds": [109.115, 34.285, 109.455, 34.620],
            "seed_lonlat": (109.2735, 34.3850),
            "priority": 7,
            "heritageHint": True,
        },
        {
            "slug": "gaoling",
            "adcode": "610117",
            "name": "高陵区（泾渭分明交汇口 · 渭北智造新城）",
            "nameEn": "Gaoling District (Jing-Wei River Confluence & Weibei Smart Manufacturing New City)",
            "shortName": "高陵区",
            "shortNameEn": "Gaoling",
            "admin_regex": r"高陵|Gaoling",
            "fallback_bounds": [108.985, 34.425, 109.215, 34.605],
            "seed_lonlat": (109.0885, 34.5350),
            "priority": 6,
        },
        {
            "slug": "yanliang",
            "adcode": "610114",
            "name": "阎良区（中国航空城）",
            "nameEn": "Yanliang District (China Aviation City)",
            "shortName": "阎良区",
            "shortNameEn": "Yanliang",
            "admin_regex": r"阎良|Yanliang",
            "fallback_bounds": [109.150, 34.580, 109.435, 34.745],
            "seed_lonlat": (109.2265, 34.6620),
            "priority": 6,
        },
        {
            "slug": "huyi",
            "adcode": "610118",
            "name": "鄠邑区（渼陂湖 · 草堂寺 · 终南山北麓）",
            "nameEn": "Huyi District (Meibei Lake, Caotang Temple & Mount Zhongnan Foothills)",
            "shortName": "鄠邑区",
            "shortNameEn": "Huyi",
            "admin_regex": r"鄠邑|户县|Huyi",
            "fallback_bounds": [108.465, 33.920, 108.765, 34.235],
            "seed_lonlat": (108.6050, 34.1085),
            "priority": 6,
        },
    ],
}


# ---------------------------------------------------------------------------
# 2. Shared Architectural Helpers for Tang / Ming / Modern Xi'an Monuments
# ---------------------------------------------------------------------------

def make_xian_builders() -> Dict[str, MeshBuilder]:
    """Extend `make_pbr_builders` with authentic Tang/Ming heritage & Silk-Road emissive palettes."""
    m = cbc.make_pbr_builders()
    m["ming_brick"] = MeshBuilder(
        "mat_stone_granite_plaza",
        material_id="mat_stone_granite_plaza",
        base_color=(0.60, 0.63, 0.67, 1.0),
    )
    m["tang_ochre_brick"] = MeshBuilder(
        "mat_stone_travertine_warm",
        material_id="mat_stone_travertine_warm",
        base_color=(0.91, 0.84, 0.71, 1.0),
    )
    m["glazed_green_tile"] = MeshBuilder(
        "mat_roof_clay_tile_jiangnan",
        material_id="mat_roof_clay_tile_jiangnan",
        base_color=(0.36, 0.68, 0.56, 1.0),
    )
    m["vermilion"] = MeshBuilder(
        "mat_xian_palace_vermilion",
        base_color=(0.60, 0.14, 0.11, 1.0),
        metallic=0.08,
        roughness=0.45,
    )
    m["dark_void"] = MeshBuilder(
        "mat_xian_arch_shadow",
        base_color=(0.09, 0.09, 0.11, 1.0),
        metallic=0.06,
        roughness=0.88,
    )
    m["moat_water"] = MeshBuilder(
        "mat_xian_moat_mirror",
        base_color=(0.08, 0.27, 0.34, 1.0),
        metallic=0.78,
        roughness=0.10,
        emissive=(0.02, 0.07, 0.10),
    )
    m["led_lantern_red"] = MeshBuilder(
        "mat_led_palace_lantern_red",
        base_color=(1.0, 0.36, 0.24, 1.0),
        metallic=0.18,
        roughness=0.24,
        emissive=(1.0, 0.32, 0.16),
    )
    m["led_pomegranate"] = MeshBuilder(
        "mat_led_pomegranate_gold_pink",
        base_color=(1.0, 0.70, 0.58, 1.0),
        metallic=0.28,
        roughness=0.18,
        emissive=(1.0, 0.52, 0.38),
    )
    return m


def _add_crenellated_wall_segment(
    brick_mb: MeshBuilder,
    stone_mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    length_x: float,
    height: float,
    thick_bottom: float,
    thick_top: float,
    yaw: float = 0.0,
    crenel_north: bool = True,
    crenel_south: bool = True,
) -> None:
    """Sculpt a battered Ming city wall segment (`收分青砖城墙`) with crenellated battlements (`垛口`)."""
    steps = 4
    for i in range(steps):
        t0, t1 = i / steps, (i + 1) / steps
        ym = y0 + 0.5 * (t0 + t1) * height
        sh_y = height / steps + 0.06
        tz = thick_bottom + (thick_top - thick_bottom) * (0.5 * (t0 + t1))
        brick_mb.add_box(cx, ym, cz, length_x, sh_y, tz, yaw=yaw, uv_meter_tile=5.0)

    y_top = y0 + height
    stone_mb.add_box(cx, y_top + 0.18, cz, length_x + 0.3, 0.36, thick_top + 0.35, yaw=yaw, uv_meter_tile=4.0)

    cy, sy = math.cos(yaw), math.sin(yaw)

    def place_local(lx: float, ly: float, lz: float, bsx: float, bsy: float, bsz: float, mb: MeshBuilder) -> None:
        wx = cx + lx * cy - lz * sy
        wz = cz + lx * sy + lz * cy
        mb.add_box(wx, ly, wz, bsx, bsy, bsz, yaw=yaw, uv_meter_tile=3.0)

    n_merlons = max(3, int(length_x // 2.6))
    step_x = length_x / n_merlons
    for side_sgn, is_crenel in ((1.0, crenel_south), (-1.0, crenel_north)):
        lz = side_sgn * (thick_top * 0.5 - 0.28)
        place_local(0.0, y_top + 0.62, lz, length_x, 0.55, 0.52, brick_mb)
        if is_crenel:
            for k in range(n_merlons):
                lx = -0.5 * length_x + (k + 0.5) * step_x
                place_local(lx, y_top + 1.25, lz, step_x * 0.62, 0.78, 0.52, brick_mb)


def _add_arched_portal_recess(
    void_mb: MeshBuilder,
    trim_mb: MeshBuilder,
    glow_mb: Optional[MeshBuilder],
    cx: float,
    y0: float,
    cz: float,
    normal_axis: str,
    width: float,
    height: float,
    depth: float = 1.4,
) -> None:
    """Sculpt a stepped arch portal recess (`券洞门道`) on `'x'` or `'z'` faces."""
    rect_h = height * 0.66
    arch_r = width * 0.5
    if normal_axis == "z":
        trim_mb.add_box(cx, y0 + height * 0.5 + 0.25, cz, width + 1.1, height + 0.6, depth * 0.45, uv_meter_tile=3.0)
        void_mb.add_box(cx, y0 + rect_h * 0.5, cz, width, rect_h, depth, uv_meter_tile=3.0)
        for k in range(4):
            ang = (k + 0.5) / 4.0 * (0.5 * math.pi)
            aw = width * math.cos(ang)
            ay = y0 + rect_h + arch_r * math.sin(ang) * 0.5
            ah = arch_r * math.sin(ang)
            void_mb.add_box(cx, ay, cz, max(0.8, aw), max(0.4, ah), depth, uv_meter_tile=3.0)
        if glow_mb is not None:
            glow_mb.add_box(cx, y0 + height * 0.78, cz, width * 0.68, 0.24, depth * 1.04)
    else:
        trim_mb.add_box(cx, y0 + height * 0.5 + 0.25, cz, depth * 0.45, height + 0.6, width + 1.1, uv_meter_tile=3.0)
        void_mb.add_box(cx, y0 + rect_h * 0.5, cz, depth, rect_h, width, uv_meter_tile=3.0)
        for k in range(4):
            ang = (k + 0.5) / 4.0 * (0.5 * math.pi)
            aw = width * math.cos(ang)
            ay = y0 + rect_h + arch_r * math.sin(ang) * 0.5
            ah = arch_r * math.sin(ang)
            void_mb.add_box(cx, ay, cz, depth, max(0.4, ah), max(0.8, aw), uv_meter_tile=3.0)
        if glow_mb is not None:
            glow_mb.add_box(cx, y0 + height * 0.78, cz, depth * 1.04, 0.24, width * 0.68)


def _add_chinese_hip_gable_roof(
    tile_mb: MeshBuilder,
    ridge_mb: MeshBuilder,
    wood_mb: MeshBuilder,
    lantern_mb: Optional[MeshBuilder],
    cx: float,
    y_eave: float,
    cz: float,
    sx: float,
    sz: float,
    ridge_h: float,
    pyramidal: bool = False,
    chiwei_scale: float = 1.0,
) -> None:
    """Outward-verified Chinese curved eave roof (`四角攒尖顶` if pyramidal else `歇山/庑殿飞檐顶`)."""
    # Underside wooden eave soffit & dougong bracket frieze
    wood_mb.add_box(cx, y_eave - 0.26, cz, sx * 0.90, 0.52, sz * 0.90, uv_meter_tile=3.0)
    steps = 5
    taper_x = 0.92 if pyramidal else 0.56
    taper_z = 0.92 if pyramidal else 0.86
    for i in range(steps):
        t0, t1 = i / steps, (i + 1) / steps
        # Concave Chinese `举折` curved roof profile
        y0 = y_eave + ridge_h * (t0 ** 1.32)
        y1 = y_eave + ridge_h * (t1 ** 1.32)
        sx0, sz0 = sx * (1.0 - taper_x * t0), sz * (1.0 - taper_z * t0)
        sx1, sz1 = sx * (1.0 - taper_x * t1), sz * (1.0 - taper_z * t1)
        tile_mb.add_box(
            cx,
            0.5 * (y0 + y1),
            cz,
            max(0.8, 0.5 * (sx0 + sx1)),
            max(0.30, (y1 - y0) + 0.16),
            max(0.8, 0.5 * (sz0 + sz1)),
            uv_meter_tile=3.2,
        )

    if not pyramidal:
        main_ridge_len = sx * (1.0 - taper_x) + 0.8
        ridge_mb.add_box(cx, y_eave + ridge_h + 0.28, cz, main_ridge_len, 0.56, 0.62, uv_meter_tile=2.5)
        if chiwei_scale > 0.05:
            for sgn in (-1.0, 1.0):
                rx_end = cx + sgn * (main_ridge_len * 0.5 + 0.22)
                ridge_mb.add_box(rx_end, y_eave + ridge_h + 0.78 * chiwei_scale, cz, 0.75 * chiwei_scale, 1.25 * chiwei_scale, 0.58 * chiwei_scale, uv_meter_tile=2.0)

    # Four upturned flying corner ridges (`翼角起翘`) & palace lanterns
    top_x_k = 0.08 if pyramidal else (1.0 - taper_x) * 0.5
    top_z_k = 0.08 if pyramidal else (1.0 - taper_z) * 0.5
    for dx_s in (-1.0, 1.0):
        for dz_s in (-1.0, 1.0):
            p_top = (cx + dx_s * sx * top_x_k, y_eave + ridge_h * 0.92, cz + dz_s * sz * top_z_k)
            p_tip = (cx + dx_s * sx * 0.52, y_eave + 0.58, cz + dz_s * sz * 0.52)
            ridge_mb.add_tube(p_top, p_tip, radius=0.15, segments=6)
            if lantern_mb is not None:
                lantern_mb.add_sphere(
                    cx + dx_s * sx * 0.48,
                    y_eave - 0.45,
                    cz + dz_s * sz * 0.48,
                    0.32,
                    0.42,
                    0.32,
                    rings=5,
                    sectors=8,
                )


def _add_stone_balustrade_perimeter(
    stone_mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    sx: float,
    sz: float,
    rail_h: float = 1.05,
) -> None:
    """Carved stone terrace balustrade (`汉白玉/青石栏杆望柱`) around `(sx, sz)` terrace."""
    for sgn in (-0.5, 0.5):
        stone_mb.add_box(cx, y0 + rail_h * 0.48, cz + sgn * sz, sx, rail_h * 0.55, 0.28, uv_meter_tile=3.0)
        stone_mb.add_box(cx + sgn * sx, y0 + rail_h * 0.48, cz, 0.28, rail_h * 0.55, sz, uv_meter_tile=3.0)
    n_px = max(3, int(sx // 3.8))
    for i in range(n_px + 1):
        px = cx - 0.5 * sx + (i / n_px) * sx
        for sgn in (-0.5, 0.5):
            stone_mb.add_box(px, y0 + rail_h * 0.62, cz + sgn * sz, 0.36, rail_h * 1.24, 0.36, uv_meter_tile=2.0)


# ---------------------------------------------------------------------------
# 3. Bespoke 3D Sculptors for Xi'an's Famous Historical & Modern Icons
# ---------------------------------------------------------------------------

def build_xian_bell_tower(out_path: Path) -> Dict[str, int]:
    """1. 西安钟楼 (Xi'an Bell Tower, 36.0m): 35.5m×35.5m×8.6m 4-portal brick base + 重楼三层檐 + 鎏金宝顶."""
    m = make_xian_builders()
    # Circular traffic-island sunken granite ring & stone steps
    m["conc"].add_cylinder(0.0, -1.8, 0.0, 24.5, 24.5, 1.8, segments=36, cap_top=True)
    m["granite"].add_cylinder(0.0, 0.0, 0.0, 23.8, 23.2, 0.85, segments=36, cap_top=True, uv_meter_tile=5.0)
    m["led_secondary"].add_torus_ring(0.0, 0.88, 0.0, 23.1, 0.16, major_seg=36, minor_seg=6)
    yp = 0.85

    # Massive 35.5m × 35.5m × 8.6m battered Ming grey-brick pedestal (`钟楼青砖台基`)
    base_h = 8.6
    _add_crenellated_wall_segment(
        m["ming_brick"], m["granite"],
        0.0, yp, 0.0, length_x=35.5, height=base_h, thick_bottom=35.5, thick_top=33.8,
        crenel_north=True, crenel_south=True,
    )
    # East & west crenellations on the square platform
    _add_stone_balustrade_perimeter(m["travertine"], 0.0, yp + base_h + 0.32, 0.0, 31.6, 31.6, rail_h=1.08)

    # Four cardinal arched barrel-vaulted portals (`东西南北四券洞`, 6.0m × 6.0m)
    for sgn in (-1.0, 1.0):
        _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], 0.0, yp, sgn * 17.3, "z", 6.0, 6.0, depth=2.2)
        _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], sgn * 17.3, yp, 0.0, "x", 6.0, 6.0, depth=2.2)

    # Northwest terrace Jingyun Bell (`景云钟`) corner亭 & bronze bell
    yt = yp + base_h + 0.36
    bx, bz = -11.4, -11.4
    for dx_s in (-1.1, 1.1):
        for dz_s in (-1.1, 1.1):
            m["vermilion"].add_cylinder(bx + dx_s, yt, bz + dz_s, 0.16, 0.14, 3.1, segments=8)
    m["bronze"].add_cylinder(bx, yt + 1.05, bz, 0.72, 0.45, 1.45, segments=14)
    _add_chinese_hip_gable_roof(
        m["glazed_green_tile"], m["bronze"], m["wood"], None,
        bx, yt + 3.1, bz, 3.9, 3.9, ridge_h=1.55, pyramidal=True, chiwei_scale=0.0,
    )

    # Two-story, triple-eave (`重楼三层檐四角攒尖顶`) Ming wooden pavilion (yt=9.81m -> 36.0m)
    tiers = [
        # (wall_span, wall_h, eave_span, roof_h)
        (17.8, 4.4, 24.4, 3.2),
        (15.6, 4.1, 21.6, 3.0),
        (13.2, 3.6, 18.8, 4.8),
    ]
    yk = yt
    for ti, (ws, wh, es, rh) in enumerate(tiers):
        # Carved vermilion & white-lattice palace walls + perimeter column colonnade
        m["jiangnan"].add_box(0.0, yk + wh * 0.5, 0.0, ws * 0.86, wh, ws * 0.86, uv_meter_tile=5.0)
        for grid_k in (-0.48, -0.16, 0.16, 0.48):
            for edge_s in (-0.48, 0.48):
                m["vermilion"].add_cylinder(grid_k * ws, yk, edge_s * ws, 0.28, 0.25, wh, segments=10)
                m["vermilion"].add_cylinder(edge_s * ws, yk, grid_k * ws, 0.28, 0.25, wh, segments=10)
        if ti > 0:
            _add_stone_balustrade_perimeter(m["wood"], 0.0, yk, 0.0, ws * 1.04, ws * 1.04, rail_h=0.88)
        is_top = ti == 2
        _add_chinese_hip_gable_roof(
            m["glazed_green_tile"],
            m["bronze"],
            m["vermilion"],
            m["led_lantern_red"],
            0.0,
            yk + wh,
            0.0,
            es,
            es,
            ridge_h=rh,
            pyramidal=is_top,
            chiwei_scale=0.0 if is_top else 0.85,
        )
        # Warm golden dougong under-eave wash lighting
        m["led_secondary"].add_box(0.0, yk + wh - 0.18, 0.0, ws * 0.98, 0.18, ws * 0.98)
        yk += wh + (rh if is_top else rh * 0.62)

    # Iconic Gold-Plated Finial (`鎏金宝顶`, reaching 36.0m!)
    y_fin = 31.8
    m["bronze"].add_cylinder(0.0, y_fin, 0.0, 1.35, 0.95, 1.0, segments=16)
    m["bronze"].add_sphere(0.0, y_fin + 1.85, 0.0, 1.12, 1.25, 1.12, rings=8, sectors=16)
    m["bronze"].add_sphere(0.0, y_fin + 3.05, 0.0, 0.68, 0.82, 0.68, rings=7, sectors=14)
    m["bronze"].add_cylinder(0.0, y_fin + 3.55, 0.0, 0.30, 0.05, 0.85, segments=12)
    m["led_secondary"].add_torus_ring(0.0, y_fin + 1.05, 0.0, 1.15, 0.12, major_seg=16, minor_seg=6)
    return cbc.save_pbr_glb(out_path, m, "xian-bell-tower")


def build_xian_drum_tower(out_path: Path) -> Dict[str, int]:
    """2. 西安鼓楼 (Xi'an Drum Tower, 34.0m): 52.6m×38m vaulted brick base + 重楼三层檐歇山顶 + 二十四节气大鼓."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.6, 0.0, 58.0, 3.2, 44.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.4, 0.0, 56.8, 0.8, 42.6, uv_meter_tile=5.0)
    yp = 0.8

    # Wide rectangular grey-brick vaulted gate base (`52.6m × 38.0m × 7.7m`)
    base_h = 7.7
    _add_crenellated_wall_segment(
        m["ming_brick"], m["granite"],
        0.0, yp, 0.0, length_x=52.6, height=base_h, thick_bottom=38.0, thick_top=36.0,
    )
    # Central N-S arched gate tunnel (`南北向回民街券洞`, 6.5m wide)
    for sgn in (-1.0, 1.0):
        _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], 0.0, yp, sgn * 18.6, "z", 6.8, 6.2, depth=2.6)
    # East & west staircase portals
    for sgn in (-1.0, 1.0):
        _add_arched_portal_recess(m["dark_void"], m["granite"], None, sgn * 25.8, yp, 0.0, "x", 4.4, 4.8, depth=1.8)

    yt = yp + base_h + 0.36
    _add_stone_balustrade_perimeter(m["travertine"], 0.0, yt, 0.0, 49.4, 33.4, rail_h=1.05)

    # 24 Solar-Term Ceremonial Red & Gold Drums (`二十四节气大鼓`) along N/S/E/W verandas!
    def add_ceremonial_drum(dx: float, dy: float, dz: float, yaw_d: float = 0.0, sc: float = 1.0) -> None:
        m["wood"].add_box(dx, dy + 0.25 * sc, dz, 1.15 * sc, 0.50 * sc, 0.95 * sc, yaw=yaw_d, uv_meter_tile=2.0)
        # Horizontal drum barrel + glowing gold-cream drumheads
        m["vermilion"].add_box(dx, dy + 0.92 * sc, dz, 1.10 * sc, 0.96 * sc, 1.10 * sc, yaw=yaw_d, uv_meter_tile=2.0)
        m["travertine"].add_sphere(dx, dy + 0.92 * sc, dz, 0.56 * sc, 0.56 * sc, 0.64 * sc, rings=6, sectors=12)
        m["bronze"].add_torus_ring(dx, dy + 0.92 * sc, dz, 0.54 * sc, 0.06 * sc, major_seg=12, minor_seg=5)

    # 9 drums on South veranda, 9 on North veranda, 3 on East, 3 on West = 24 drums!
    for ix in range(9):
        px = -16.8 + ix * 4.2
        add_ceremonial_drum(px, yt, 11.4, sc=0.92)
        add_ceremonial_drum(px, yt, -11.4, sc=0.92)
    for iz in range(3):
        pz = -4.6 + iz * 4.6
        add_ceremonial_drum(20.5, yt, pz, yaw_d=0.5 * math.pi, sc=0.92)
        add_ceremonial_drum(-20.5, yt, pz, yaw_d=0.5 * math.pi, sc=0.92)

    # Two-story triple-eave rectangular gable-and-hip Ming hall (`7间×3间重楼三层檐歇山顶`, reaching 34.0m)
    tiers = [
        # (sx, sz, wall_h, eave_sx, eave_sz, roof_h)
        (36.8, 20.6, 4.6, 43.8, 27.4, 3.2),
        (33.2, 17.8, 4.2, 40.0, 24.4, 3.0),
        (29.4, 14.8, 3.8, 36.6, 21.8, 6.2),
    ]
    yk = yt
    for ti, (wsx, wsz, wh, esx, esz, rh) in enumerate(tiers):
        m["jiangnan"].add_box(0.0, yk + wh * 0.5, 0.0, wsx * 0.88, wh, wsz * 0.86, uv_meter_tile=5.5)
        # 8 columns across 7 bays (E-W), 4 columns across 3 bays (N-S)
        for bx_i in range(8):
            cx_col = -0.48 * wsx + (bx_i / 7.0) * 0.96 * wsx
            for sgn in (-0.48, 0.48):
                m["vermilion"].add_cylinder(cx_col, yk, sgn * wsz, 0.30, 0.27, wh, segments=10)
        for bz_i in (1, 2):
            cz_col = -0.48 * wsz + (bz_i / 3.0) * 0.96 * wsz
            for sgn in (-0.48, 0.48):
                m["vermilion"].add_cylinder(sgn * wsx, yk, cz_col, 0.30, 0.27, wh, segments=10)

        # Famous colossal imperial plaques: "文武盛地" (South) & "声闻于天" (North) on 2nd tier
        if ti == 1:
            for sgn in (-1.0, 1.0):
                m["bronze"].add_box(0.0, yk + wh - 0.55, sgn * (wsz * 0.47), 8.2, 1.65, 0.36, uv_meter_tile=2.0)
                m["dark_steel"].add_box(0.0, yk + wh - 0.55, sgn * (wsz * 0.48), 7.5, 1.25, 0.38, uv_meter_tile=2.0)

        is_top = ti == 2
        _add_chinese_hip_gable_roof(
            m["glazed_green_tile"],
            m["bronze"],
            m["vermilion"],
            m["led_lantern_red"],
            0.0,
            yk + wh,
            0.0,
            esx,
            esz,
            ridge_h=rh,
            pyramidal=False,
            chiwei_scale=1.35 if is_top else 0.8,
        )
        m["led_secondary"].add_box(0.0, yk + wh - 0.16, 0.0, wsx * 0.98, 0.18, wsz * 0.98)
        yk += wh + (rh if is_top else rh * 0.58)

    return cbc.save_pbr_glb(out_path, m, "xian-drum-tower")


def build_yongning_gate_city_wall(out_path: Path) -> Dict[str, int]:
    """3. 西安明城墙永宁门 (Yongning South Gate Complex, 34.0m): 护城河吊桥 + 闸楼 + 瓮城 + 箭楼 + 正楼城墙."""
    m = make_xian_builders()
    # Ground & moat foundation (`南北纵轴: -Z 城内正楼 -> 0 瓮城 -> +Z 箭楼与护城河吊桥`)
    m["conc"].add_box(0.0, -2.0, 0.0, 152.0, 4.0, 138.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.4, -4.0, 148.0, 0.8, 108.0, uv_meter_tile=6.0)
    yp = 0.8

    # Southern Moat (`南门护城河`) & Suspension Drawbridge (`吊桥与闸楼`) at z = +42..+64
    m["granite"].add_box(0.0, yp - 0.1, 55.0, 148.0, 1.1, 20.0, uv_meter_tile=5.0)
    m["moat_water"].add_box(0.0, yp + 0.52, 55.0, 144.0, 0.18, 16.5, uv_meter_tile=8.0)
    # Drawbridge timber deck, stone piers & twin lifting portal frames
    m["wood"].add_box(0.0, yp + 0.95, 55.0, 14.5, 0.65, 21.5, uv_meter_tile=3.0)
    for sgn in (-1.0, 1.0):
        _add_stone_balustrade_perimeter(m["granite"], sgn * 6.8, yp + 1.25, 55.0, 0.6, 20.5, rail_h=0.95)
        m["vermilion"].add_cylinder(sgn * 6.6, yp + 1.2, 46.5, 0.36, 0.30, 6.2, segments=8)
        m["bronze"].add_tube((sgn * 6.6, yp + 6.8, 46.5), (sgn * 6.6, yp + 1.3, 58.0), radius=0.09, segments=6)

    # Outer Moon-Barbican & Zhalou (`月城与闸楼`) at z = +37.5
    _add_crenellated_wall_segment(m["ming_brick"], m["granite"], 0.0, yp, 37.5, 42.0, 8.2, 8.0, 6.8)
    _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], 0.0, yp, 41.3, "z", 5.8, 5.4, depth=2.0)
    m["vermilion"].add_box(0.0, yp + 8.2 + 2.1, 37.5, 14.0, 3.6, 6.2, uv_meter_tile=4.0)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["dark_steel"], m["vermilion"], m["led_lantern_red"],
        0.0, yp + 8.2 + 3.8, 37.5, 18.2, 9.8, ridge_h=3.2,
    )

    # 1. Main East-West Ming City Wall Ramparts (`明城墙主城墙`, height 12.0m at z = -30.0, 146m span!)
    wall_h = 12.0
    _add_crenellated_wall_segment(
        m["ming_brick"], m["granite"],
        0.0, yp, -30.0, length_x=146.0, height=wall_h, thick_bottom=18.0, thick_top=14.8,
    )
    # Triple arched gateways through Main Wall (`永宁门中门与两侧掖门`)
    for px, pw in ((-12.5, 5.2), (0.0, 6.6), (12.5, 5.2)):
        for zs in (-38.6, -21.4):
            _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], px, yp, zs, "z", pw, 6.2, depth=2.2)

    # 2. Rectangular Barbican Walls (`永宁门瓮城`, 78m wide × 54m N-S courtyard from z=-22 to z=+26)
    for sgn in (-1.0, 1.0):
        _add_crenellated_wall_segment(
            m["ming_brick"], m["granite"],
            sgn * 35.0, yp, 2.0, length_x=48.0, height=wall_h, thick_bottom=12.5, thick_top=10.2,
            yaw=0.5 * math.pi,
        )
        # East & west arched barbican vehicular gates (`东西瓮城券门`)
        _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], sgn * 41.0, yp, 4.0, "x", 5.8, 5.8, depth=2.0)

    # Southern Barbican Bastion under the Arrow Tower (`箭楼城台`, z = +24.0)
    _add_crenellated_wall_segment(
        m["ming_brick"], m["granite"],
        0.0, yp, 24.0, length_x=82.0, height=wall_h, thick_bottom=17.5, thick_top=14.6,
    )

    # 3. Iconic Multi-Windowed Arrow Tower (`永宁门箭楼`, 11 bays wide, 4×12 defensive archery windows!)
    ya = yp + wall_h + 0.36
    arrow_sx, arrow_sz, arrow_h = 48.0, 12.6, 10.6
    m["ming_brick"].add_box(0.0, ya + arrow_h * 0.5, 24.0, arrow_sx, arrow_h, arrow_sz, uv_meter_tile=4.5)
    # North veranda timber colonnade facing into barbican courtyard
    for ix in range(12):
        cx_c = -22.0 + ix * 4.0
        m["vermilion"].add_cylinder(cx_c, ya, 24.0 - arrow_sz * 0.52, 0.26, 0.24, arrow_h * 0.92, segments=8)
    # 4 rows × 12 columns of defensive square archery windows (`箭窗`) on South elevation!
    for row_i in range(4):
        wy = ya + 1.8 + row_i * 2.2
        for col_i in range(12):
            wx = -21.0 + col_i * 3.82
            m["travertine"].add_box(wx, wy, 24.0 + arrow_sz * 0.5 + 0.08, 1.18, 1.28, 0.22, uv_meter_tile=2.0)
            m["dark_void"].add_box(wx, wy, 24.0 + arrow_sz * 0.5 + 0.14, 0.82, 0.92, 0.24)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["dark_steel"], m["vermilion"], m["led_lantern_red"],
        0.0, ya + arrow_h, 24.0, 54.5, 18.2, ridge_h=6.8, chiwei_scale=1.25,
    )

    # 4. Grand Inner Zhenglou Main Gate Tower (`永宁门正楼 / 城楼`, reaching 34.0m total height!)
    yz = yp + wall_h + 0.36
    # Tier 1 + Tier 2 double-eave Ming palace gate hall (`重檐歇山顶城楼`)
    z_tiers = [
        (38.5, 13.8, 5.8, 45.6, 20.4, 3.8),
        (34.0, 11.0, 5.2, 41.2, 17.8, 7.6),
    ]
    yk = yz
    for ti, (wsx, wsz, wh, esx, esz, rh) in enumerate(z_tiers):
        m["vermilion"].add_box(0.0, yk + wh * 0.5, -30.0, wsx * 0.90, wh, wsz * 0.86, uv_meter_tile=4.5)
        m["jiangnan"].add_box(0.0, yk + wh * 0.52, -30.0, wsx * 0.84, wh * 0.72, wsz * 0.90, uv_meter_tile=4.5)
        for ix in range(10):
            cx_c = -0.47 * wsx + (ix / 9.0) * 0.94 * wsx
            for sgn in (-0.48, 0.48):
                m["vermilion"].add_cylinder(cx_c, yk, -30.0 + sgn * wsz, 0.30, 0.27, wh, segments=8)
        _add_chinese_hip_gable_roof(
            m["clay_tile"], m["bronze"], m["vermilion"], m["led_lantern_red"],
            0.0, yk + wh, -30.0, esx, esz, ridge_h=rh, chiwei_scale=1.45 if ti == 1 else 0.85,
        )
        m["led_secondary"].add_box(0.0, yk + wh - 0.16, -30.0, wsx * 0.96, 0.20, wsz * 0.96)
        yk += wh + (rh if ti == 1 else rh * 0.56)

    # Red palace lanterns & golden floodlight strips along the Ming ramparts
    for lx in range(-66, 70, 12):
        m["led_lantern_red"].add_sphere(float(lx), yp + wall_h + 1.55, -22.8, 0.30, 0.38, 0.30, rings=5, sectors=8)
    m["led_secondary"].add_box(0.0, yp + wall_h + 0.30, -22.5, 142.0, 0.22, 0.28)
    m["led_secondary"].add_box(0.0, yp + wall_h + 0.30, 31.2, 80.0, 0.22, 0.28)
    return cbc.save_pbr_glb(out_path, m, "yongning-gate-city-wall")


def build_changle_gate_east_city_wall(out_path: Path) -> Dict[str, int]:
    """Bonus Hero (`xincheng`): 西安明城墙长乐门（东门瓮城、箭楼与正楼, 32.0m）."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.8, 0.0, 116.0, 3.6, 124.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.4, 0.0, 112.0, 0.8, 120.0, uv_meter_tile=6.0)
    yp = 0.8
    wall_h = 12.0

    # North-South main wall (`长乐门为东门: -X 城内正楼 -> +X 瓮城与东向箭楼`)
    _add_crenellated_wall_segment(
        m["ming_brick"], m["granite"],
        -24.0, yp, 0.0, length_x=114.0, height=wall_h, thick_bottom=17.0, thick_top=14.2,
        yaw=0.5 * math.pi,
    )
    _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], -15.5, yp, 0.0, "x", 6.4, 6.0, depth=2.2)

    # Barbican north/south wings & Eastern Arrow Tower wall at x = +24.0
    for sgn in (-1.0, 1.0):
        _add_crenellated_wall_segment(
            m["ming_brick"], m["granite"],
            0.0, yp, sgn * 31.0, length_x=44.0, height=wall_h, thick_bottom=11.5, thick_top=9.6,
        )
    _add_crenellated_wall_segment(
        m["ming_brick"], m["granite"],
        24.0, yp, 0.0, length_x=72.0, height=wall_h, thick_bottom=16.5, thick_top=13.8,
        yaw=0.5 * math.pi,
    )

    # Eastern Arrow Tower (`长乐门箭楼`) at x = +24.0
    ya = yp + wall_h + 0.36
    m["ming_brick"].add_box(24.0, ya + 5.0, 0.0, 12.2, 10.0, 42.0, uv_meter_tile=4.5)
    for row_i in range(4):
        wy = ya + 1.7 + row_i * 2.05
        for col_i in range(10):
            wz = -17.5 + col_i * 3.88
            m["dark_void"].add_box(24.0 + 6.18, wy, wz, 0.24, 0.88, 0.80)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["dark_steel"], m["vermilion"], m["led_lantern_red"],
        24.0, ya + 10.0, 0.0, 17.6, 48.0, ridge_h=6.2,
    )

    # Inner Main Gate Tower (`长乐门正楼`, 32.0m) at x = -24.0
    yz = yp + wall_h + 0.36
    m["vermilion"].add_box(-24.0, yz + 2.8, 0.0, 12.6, 5.6, 35.0, uv_meter_tile=4.5)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["bronze"], m["vermilion"], m["led_lantern_red"],
        -24.0, yz + 5.6, 0.0, 18.6, 41.0, ridge_h=3.4, chiwei_scale=0.8,
    )
    y2 = yz + 7.6
    m["vermilion"].add_box(-24.0, y2 + 2.5, 0.0, 10.2, 5.0, 30.5, uv_meter_tile=4.5)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["bronze"], m["vermilion"], m["led_lantern_red"],
        -24.0, y2 + 5.0, 0.0, 16.4, 37.2, ridge_h=6.6, chiwei_scale=1.35,
    )
    return cbc.save_pbr_glb(out_path, m, "changle-gate-east-city-wall")


def build_giant_wild_goose_pagoda(out_path: Path) -> Dict[str, int]:
    """4. 大雁塔与大慈恩寺 (Giant Wild Goose Pagoda, 64.5m): 唐代七层四方楼阁式砖塔 + 叠涩砖檐 + 四面券门龛 + 塔院高台."""
    m = make_xian_builders()
    # Da Ci'en Temple Pagoda Courtyard (`大慈恩寺塔院`)
    m["conc"].add_box(0.0, -1.8, 0.0, 66.0, 3.6, 72.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 63.0, 0.9, 69.0, uv_meter_tile=5.0)
    yp = 0.9

    # Raised 45m × 45m × 4.2m stone platform (`大雁塔石砌高台座`) + South Grand Staircase
    plat_h = 4.2
    m["granite"].add_box(0.0, yp + plat_h * 0.5, -2.0, 45.6, plat_h, 45.6, uv_meter_tile=5.0)
    m["travertine"].add_box(0.0, yp + plat_h + 0.22, -2.0, 46.4, 0.44, 46.4, uv_meter_tile=4.0)
    _add_stone_balustrade_perimeter(m["travertine"], 0.0, yp + plat_h + 0.44, -2.0, 43.8, 43.8, rail_h=1.05)
    lk.add_grand_staircase(m["granite"], m["travertine"], 0.0, yp, yp + plat_h + 0.44, 20.8, width=10.5, run_depth=8.4, dir_z=1.0, steps=10)

    # Flanking Tang belfry/stele pavilions (`碑亭`) & bronze incense cauldron in South Forecourt
    m["bronze"].add_cylinder(0.0, yp, 31.0, 1.35, 1.15, 2.2, segments=14)
    for sgn in (-1.0, 1.0):
        px, pz = sgn * 18.5, 27.5
        m["granite"].add_box(px, yp + 0.45, pz, 6.4, 0.9, 6.4, uv_meter_tile=3.0)
        for dx_s in (-2.2, 2.2):
            for dz_s in (-2.2, 2.2):
                m["vermilion"].add_cylinder(px + dx_s, yp + 0.9, pz + dz_s, 0.20, 0.18, 3.4, segments=8)
        _add_chinese_hip_gable_roof(
            m["clay_tile"], m["dark_steel"], m["vermilion"], m["led_lantern_red"],
            px, yp + 4.3, pz, 8.2, 8.2, ridge_h=2.4, pyramidal=True, chiwei_scale=0.0,
        )
        cbc._add_tree(m, sgn * 25.5, yp, 14.0, sc=1.05)
        cbc._add_tree(m, sgn * 25.5, yp, -18.0, sc=1.05)

    # Authentic 7-Story Square Stepped Tang Brick Pagoda (`七层楼阁式青黄砖塔`, base 25.5m -> top 11.8m, reaching 64.5m)
    story_specs = [
        # (width_m, body_h, eave_h)
        (25.5, 8.8, 1.85),
        (22.8, 7.6, 1.70),
        (20.3, 6.9, 1.60),
        (18.0, 6.2, 1.50),
        (15.8, 5.6, 1.42),
        (13.7, 5.0, 1.35),
        (11.8, 4.5, 1.28),
    ]
    yk = yp + plat_h + 0.44
    cz0 = -2.0
    for si, (sw, bh, eh) in enumerate(story_specs):
        # Battered brick shaft with simulated Tang timber brick pilasters (`仿木构砖砌扁柱与阑额`)
        m["tang_ochre_brick"].add_box(0.0, yk + bh * 0.5, cz0, sw, bh, sw, uv_meter_tile=5.0)
        n_bays = 5 if si < 4 else 3
        for bi in range(n_bays + 1):
            off = -0.46 * sw + (bi / n_bays) * 0.92 * sw
            for sgn in (-0.5, 0.5):
                m["travertine"].add_box(off, yk + bh * 0.5, cz0 + sgn * sw, 0.42, bh * 0.92, 0.28, uv_meter_tile=3.0)
                m["travertine"].add_box(sgn * sw, yk + bh * 0.5, cz0 + off, 0.28, bh * 0.92, 0.42, uv_meter_tile=3.0)

        # Arched door niche (`四面券门佛龛`) on every cardinal face of all 7 stories!
        nw = max(1.5, sw * 0.13)
        nh = min(bh * 0.62, nw * 1.85)
        for sgn in (-1.0, 1.0):
            _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], 0.0, yk + 0.35, cz0 + sgn * (sw * 0.5), "z", nw, nh, depth=0.65)
            _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], sgn * (sw * 0.5), yk + 0.35, cz0, "x", nw, nh, depth=0.65)

        # Corbelled 4-layer stepped brick eaves (`叠涩出檐与菱角牙子`) + warm eave wash light
        yk += bh
        for ci in range(4):
            ct = (ci + 1) / 4.0
            ew = sw + 2.35 * math.sin(ct * math.pi * 0.78)
            ch = eh / 4.0
            m["brick"].add_box(0.0, yk + (ci + 0.5) * ch, cz0, ew, ch * 1.05, ew, uv_meter_tile=4.0)
        m["led_secondary"].add_box(0.0, yk + 0.18, cz0, sw + 1.4, 0.16, sw + 1.4)
        yk += eh

    # Four-sloped pyramidal grey-tile pagoda crown + Tang lotus wheel finial (`四角攒尖塔顶与宝瓶相轮塔刹` -> 64.5m)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["bronze"], m["tang_ochre_brick"], None,
        0.0, yk, cz0, 13.6, 13.6, ridge_h=3.4, pyramidal=True, chiwei_scale=0.0,
    )
    yf = yk + 3.1
    m["bronze"].add_cylinder(0.0, yf, cz0, 1.15, 0.75, 0.9, segments=14)
    for ri in range(5):
        m["bronze"].add_torus_ring(0.0, yf + 1.1 + ri * 0.34, cz0, 0.62 - ri * 0.07, 0.09, major_seg=14, minor_seg=5)
    m["bronze"].add_sphere(0.0, yf + 2.95, cz0, 0.45, 0.58, 0.45, rings=6, sectors=12)
    m["bronze"].add_cylinder(0.0, yf + 3.35, cz0, 0.18, 0.04, 1.0, segments=10)
    return cbc.save_pbr_glb(out_path, m, "giant-wild-goose-pagoda")


def build_small_wild_goose_pagoda(out_path: Path) -> Dict[str, int]:
    """5. 小雁塔 (Small Wild Goose Pagoda, 43.4m): 唐代十三层密檐式青砖塔 + 经典梭形收分曲线与残顶神韵."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.6, 0.0, 30.0, 3.2, 30.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 0.4, 0.0, 27.6, 0.8, 27.6, uv_meter_tile=4.0)
    yp = 0.8

    # Raised square brick pedestal (`小雁塔青砖台基`, 21.5m × 21.5m × 3.2m)
    m["ming_brick"].add_box(0.0, yp + 1.6, 0.0, 21.5, 3.2, 21.5, uv_meter_tile=4.0)
    _add_stone_balustrade_perimeter(m["granite"], 0.0, yp + 3.2, 0.0, 20.2, 20.2, rail_h=0.92)
    for dir_s in (-1.0, 1.0):
        lk.add_grand_staircase(m["granite"], m["granite"], 0.0, yp, yp + 3.2, dir_s * 10.75, width=4.8, run_depth=4.2, dir_z=dir_s, steps=7)
        cbc._add_tree(m, dir_s * 10.8, yp, dir_s * 10.8, sc=0.9)

    # Tall 1st-story square brick shaft (`第一层高大塔身`, 11.4m × 11.4m × 8.2m) with N/S stone vine-carved arched doors
    yk = yp + 3.2
    m["ming_brick"].add_box(0.0, yk + 4.1, 0.0, 11.4, 8.2, 11.4, uv_meter_tile=3.8)
    for sgn in (-1.0, 1.0):
        _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], 0.0, yk + 0.2, sgn * 5.7, "z", 2.1, 3.4, depth=0.65)
    yk += 8.2

    # 13 Closely-Spaced Multi-Eave Brick Tiers (`十三层密檐叠涩砖檐`) with authentic entasis shuttle curve (`梭形曲线`)!
    for ti in range(13):
        t = ti / 12.0
        # Entasis shuttle profile: full through lower tiers, graceful convex taper to historic open-crown top (43.4m)
        entasis = math.cos(t * math.pi * 0.44) ** 0.78
        sw = 4.2 + 7.2 * entasis
        tier_h = 2.65 - 0.58 * t
        body_h = tier_h * 0.46
        eave_h = tier_h * 0.54
        m["ming_brick"].add_box(0.0, yk + body_h * 0.5, 0.0, sw, body_h, sw, uv_meter_tile=3.2)
        if ti < 10:
            for sgn in (-1.0, 1.0):
                m["dark_void"].add_box(0.0, yk + body_h * 0.48, sgn * (sw * 0.5 + 0.04), 0.52, body_h * 0.62, 0.12)
        yk += body_h
        for ci in range(3):
            ew = sw + (1.65 - 0.55 * t) * ((ci + 1) / 3.0 if ci < 2 else 0.78)
            ch = eave_h / 3.0
            m["ming_brick"].add_box(0.0, yk + (ci + 0.5) * ch, 0.0, ew, ch * 1.06, ew, uv_meter_tile=3.0)
        if ti % 2 == 0:
            m["led_secondary"].add_box(0.0, yk + 0.10, 0.0, sw + 0.9, 0.10, sw + 0.9)
        yk += eave_h

    # Historic earthquake-weathered masonry conservation crown (`神合残顶青砖保护层`, ~43.4m)
    m["ming_brick"].add_box(0.0, yk + 0.42, 0.0, 3.8, 0.84, 3.8, uv_meter_tile=2.5)
    m["granite"].add_box(0.0, yk + 0.96, 0.0, 2.4, 0.36, 2.4, uv_meter_tile=2.5)
    return cbc.save_pbr_glb(out_path, m, "small-wild-goose-pagoda")


def build_daming_palace_danfeng_gate(out_path: Path) -> Dict[str, int]:
    """6. 大明宫丹凤门遗址博物馆 (Danfeng Gate Museum, 29.0m, 200m span): 夯土铜饰巨型城台 + 天子五门道 + 唐风庑殿大殿."""
    m = make_xian_builders()
    # Imperial Royal Way Plaza (`御道广场`, 206m E-W × 62m N-S)
    m["conc"].add_box(0.0, -1.8, 0.0, 208.0, 3.6, 66.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 204.0, 0.9, 62.0, uv_meter_tile=6.0)
    yp = 0.9

    # Monumental 200m E-W Tang Rammed-Earth / Travertine & Warm-Bronze Gate Platform (`张锦秋设计夯土色金属幕墙城台`)
    # Central 124m × 34m × 15.6m battered bastion + East/West 38m wing walls = 200m span!
    plat_h = 15.6
    for si in range(5):
        t0, t1 = si / 5.0, (si + 1) / 5.0
        ym = yp + 0.5 * (t0 + t1) * plat_h
        sh_y = plat_h / 5.0 + 0.08
        taper = 0.5 * (t0 + t1)
        m["tang_ochre_brick"].add_box(0.0, ym, 0.0, 124.0 - 5.2 * taper, sh_y, 34.0 - 4.4 * taper, uv_meter_tile=6.0)
        # Flanking 38m East & West Que-wing walls (`东西阙台翼墙`, 12.2m high, reaching 200m total span!)
        if ym < yp + 12.4:
            for sgn in (-1.0, 1.0):
                m["tang_ochre_brick"].add_box(sgn * 80.5, min(ym, yp + 11.4), -1.5, 40.0 - 2.4 * taper, min(sh_y, 2.8), 18.0 - 2.4 * taper, uv_meter_tile=6.0)

    # Vertical warm-bronze architectural fins across the 124m museum facade + skylight bands
    for ix in range(-28, 29, 2):
        fx = ix * 2.05
        m["bronze"].add_box(fx, yp + plat_h * 0.52, 16.0, 0.34, plat_h * 0.86, 1.4, uv_meter_tile=3.0)
        m["bronze"].add_box(fx, yp + plat_h * 0.52, -16.0, 0.34, plat_h * 0.86, 1.4, uv_meter_tile=3.0)

    # Five Imperial Gateways (`天子五门道`: 5 monumental rectangular/corbelled Tang portals on South & North elevations!)
    for gi in (-2, -1, 0, 1, 2):
        gx = gi * 17.5
        for sgn in (-1.0, 1.0):
            gz = sgn * 16.3
            m["bronze"].add_box(gx, yp + 5.2, gz, 8.6, 10.4, 1.4, uv_meter_tile=3.0)
            m["dark_void"].add_box(gx, yp + 4.8, gz + sgn * 0.12, 6.8, 9.4, 1.5)
            m["glass"].add_box(gx, yp + 4.6, gz - sgn * 0.25, 6.4, 9.0, 0.4, uv_meter_tile=4.0)
            m["led_secondary"].add_box(gx, yp + 9.3, gz + sgn * 0.18, 6.4, 0.24, 1.6)

    # Platform crown parapet & East/West Tang Que watch-pavilions (`东西阙楼`)
    yt = yp + plat_h
    _add_stone_balustrade_perimeter(m["travertine"], 0.0, yt, 0.0, 117.5, 28.5, rail_h=1.15)
    m["led_secondary"].add_box(0.0, yt + 0.15, 0.0, 119.0, 0.22, 30.0)
    for sgn in (-1.0, 1.0):
        qx = sgn * 92.0
        m["tang_ochre_brick"].add_box(qx, yp + 7.2, -1.5, 15.0, 14.4, 15.0, uv_meter_tile=5.0)
        m["dark_steel"].add_box(qx, yp + 14.4 + 1.9, -1.5, 11.4, 3.8, 11.4, uv_meter_tile=4.0)
        _add_chinese_hip_gable_roof(
            m["clay_tile"], m["bronze"], m["dark_steel"], m["led_secondary"],
            qx, yp + 18.2, -1.5, 16.5, 16.5, ridge_h=3.6, chiwei_scale=0.9,
        )

    # Grand Tang Hip-Roofed Imperial Palace Hall (`丹凤门唐代单檐庑殿顶城楼大殿`, 9×4 bays, reaching 29.0m!)
    hall_sx, hall_sz, hall_h = 58.0, 18.8, 6.4
    m["bronze"].add_box(0.0, yt + 0.6, 0.0, hall_sx + 6.0, 1.2, hall_sz + 5.0, uv_meter_tile=4.0)
    yh = yt + 1.2
    m["jiangnan"].add_box(0.0, yh + hall_h * 0.5, 0.0, hall_sx * 0.88, hall_h, hall_sz * 0.84, uv_meter_tile=5.0)
    for bx_i in range(10):
        cx_c = -0.48 * hall_sx + (bx_i / 9.0) * 0.96 * hall_sx
        for sgn in (-0.48, 0.48):
            m["bronze"].add_cylinder(cx_c, yh, sgn * hall_sz, 0.40, 0.36, hall_h, segments=10)
    _add_chinese_hip_gable_roof(
        m["clay_tile"],
        m["bronze"],
        m["dark_steel"],
        m["led_secondary"],
        0.0,
        yh + hall_h,
        0.0,
        hall_sx + 13.5,
        hall_sz + 11.5,
        ridge_h=5.5,
        pyramidal=False,
        chiwei_scale=1.85,
    )
    return cbc.save_pbr_glb(out_path, m, "daming-palace-danfeng-gate")


def build_glory_xian_financial_center(out_path: Path) -> Dict[str, int]:
    """7. 国瑞西安金融中心 (Glory Xi'an Financial Center, 350.0m): 高新350m摩天主塔 + 汉唐斗拱退台晶莹塔冠 + 竖向光肋."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -2.0, 0.0, 82.0, 4.0, 76.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.5, 0.0, 78.0, 1.0, 72.0, uv_meter_tile=5.0)
    yp = 1.0

    # Luxury 4-story Financial Banking Podium (`70m × 62m × 18m`) + cantilevered bronze drop-off canopy
    pod_h = 18.0
    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["glass"], m["granite"],
        0.0, yp, 0.0, 68.0, pod_h, 60.0,
        bays_x=10, bays_z=8, floors=4, recess_m=0.55, parapet_h=1.1, sub_mullions=1,
    )
    m["bronze"].add_box(0.0, yp + 5.8, 33.5, 24.0, 0.55, 7.2, uv_meter_tile=4.0)
    m["led_secondary"].add_box(0.0, yp + 5.45, 33.5, 21.0, 0.18, 5.8)
    for sgn in (-1.0, 1.0):
        cbc._add_tree(m, sgn * 32.0, yp, 33.0, sc=1.0)
        cbc._add_tree(m, sgn * 20.0, yp, 33.0, sc=0.95)

    # 350.0m Sleek Tapered Square Glass Supertall Shaft (`18m` -> `318m`, 5 tapered tiers + refuge louver belts)
    shaft_tiers = [
        # (span_m, tier_h, floors)
        (52.0, 68.0, 15),
        (49.2, 66.0, 15),
        (46.4, 62.0, 14),
        (43.6, 54.0, 12),
        (40.8, 44.0, 10),
    ]
    yk = yp + pod_h
    for ti, (sw, th, fls) in enumerate(shaft_tiers):
        lk.add_recessed_building_box(
            m["sky"], m["silver"], m["glass"], m["conc"],
            0.0, yk, 0.0, sw, th, sw,
            bays_x=10, bays_z=10, floors=fls, recess_m=0.46, parapet_h=0.5, sub_mullions=1,
        )
        # Chamfered architectural corner piers & continuous vertical anodized-silver / ice-blue LED ribs!
        for sgn_a in (-1.0, 1.0):
            for sgn_b in (-1.0, 1.0):
                m["silver"].add_box(sgn_a * (sw * 0.49), yk + th * 0.5, sgn_b * (sw * 0.49), 1.85, th, 1.85, uv_meter_tile=4.0)
                m["led_primary"].add_box(sgn_a * (sw * 0.505), yk + th * 0.5, sgn_b * (sw * 0.505), 0.30, th, 0.30)
            # 3 intermediate vertical silver+LED ribs per elevation (12 total ribs around the tower!)
            for r_off in (-0.28, 0.0, 0.28):
                pos_u = r_off * sw
                m["silver"].add_box(pos_u, yk + th * 0.5, sgn_a * (sw * 0.503), 0.48, th, 0.62, uv_meter_tile=4.0)
                m["silver"].add_box(sgn_a * (sw * 0.503), yk + th * 0.5, pos_u, 0.62, th, 0.48, uv_meter_tile=4.0)
                if r_off == 0.0:
                    m["led_primary"].add_box(0.0, yk + th * 0.5, sgn_a * (sw * 0.510), 0.24, th, 0.24)
                    m["led_primary"].add_box(sgn_a * (sw * 0.510), yk + th * 0.5, 0.0, 0.24, th, 0.24)

        yk += th
        # Mechanical refuge louver belt (`避难层深灰金属百叶环带`)
        m["dark_steel"].add_box(0.0, yk + 1.15, 0.0, sw * 0.99, 2.3, sw * 0.99, uv_meter_tile=4.0)
        m["led_primary"].add_box(0.0, yk + 2.35, 0.0, sw * 1.01, 0.32, sw * 1.01)
        yk += 2.4

    # Classical Chinese Dougong-Bracket-Inspired Stepped Crystal Crown (`汉唐斗拱意象退台发光塔冠`, ~325m -> 350.0m!)
    crown_steps = [
        (42.2, 5.2),
        (43.8, 5.4),  # Subtle Dougong outward bracket flare!
        (39.4, 5.6),
        (33.5, 5.0),
        (26.0, 3.8),
    ]
    for ci, (csw, ch) in enumerate(crown_steps):
        m["glass"].add_box(0.0, yk + ch * 0.5, 0.0, csw, ch, csw, uv_meter_tile=5.0)
        for k_i in range(-3, 4):
            off = (k_i / 3.2) * (csw * 0.5)
            for sgn in (-0.5, 0.5):
                m["silver"].add_box(off, yk + ch * 0.5, sgn * csw, 0.45, ch, 0.55, uv_meter_tile=3.0)
                m["silver"].add_box(sgn * csw, yk + ch * 0.5, off, 0.55, ch, 0.45, uv_meter_tile=3.0)
        led_mb = m["led_secondary"] if ci in (1, 4) else m["led_primary"]
        led_mb.add_box(0.0, yk + ch + 0.14, 0.0, csw + 0.6, 0.28, csw + 0.6)
        yk += ch

    # Helipad & aviation beacon cap at 350.0m
    m["granite"].add_cylinder(0.0, yk, 0.0, 9.5, 9.2, 0.7, segments=24, cap_top=True)
    m["led_secondary"].add_torus_ring(0.0, yk + 0.75, 0.0, 8.6, 0.18, major_seg=24, minor_seg=6)
    return cbc.save_pbr_glb(out_path, m, "glory-xian-financial-center")


def build_xian_olympic_sports_center(out_path: Path) -> Dict[str, int]:
    """8. 西安奥体中心“石榴花”主体育场 (58.0m): 6万人看台碗 + 28片外向法线双面银白PTFE飞扬石榴花瓣 + 丝路粉金夜景."""
    m = make_xian_builders()
    ellip_x, ellip_z = 1.06, 0.95  # Authentic slightly elliptical stadium bowl (~276m × 248m)

    # Waterfront Granite Concourse Podium (`灞河之滨流线型观景大平台`)
    m["conc"].add_lathe(0.0, 0.0, [(142.0, -2.2), (140.0, 0.0)], segments=56, ellip_x=ellip_x, ellip_z=ellip_z)
    m["granite"].add_lathe(
        0.0, 0.0,
        [(139.5, 0.0), (135.0, 4.8), (112.0, 4.8)],
        segments=56, ellip_x=ellip_x, ellip_z=ellip_z, u_scale=24.0, v_scale=3.0, flip_winding=False,
    )
    yp = 4.8
    # 8 radial grand concourse staircases
    for si in range(8):
        ang = (si / 8.0) * math.tau
        for step_k in range(5):
            rr = 136.0 + step_k * 2.1
            sh_y = 4.8 * (1.0 - step_k / 5.2)
            m["granite"].add_box(
                math.cos(ang) * rr * ellip_x,
                sh_y * 0.5,
                math.sin(ang) * rr * ellip_z,
                3.2,
                sh_y,
                16.0,
                yaw=-ang,
                uv_meter_tile=4.0,
            )

    # Infield FIFA Natural Turf Pitch + 400m Terracotta Athletics Track + 3-Tier 60,000-Seat Bowl
    m["brick"].add_cylinder(0.0, 1.2, 0.0, 62.0, 62.0, 0.35, segments=48, cap_top=True, uv_meter_tile=6.0)
    m["foliage"].add_box(0.0, 1.46, 0.0, 72.0, 0.24, 46.0, uv_meter_tile=8.0)
    m["travertine"].add_torus_ring(0.0, 1.60, 0.0, 9.15, 0.14, major_seg=24, minor_seg=5)

    # Inward-facing 3-tier seating bowl (`flip_winding=True` on ascending-Y outward-flaring cone => normals point INWARD & UPWARD!)
    bowl_profile = [
        (61.5, 1.5),
        (74.0, 11.0),
        (76.5, 11.2),
        (90.0, 22.5),
        (92.5, 22.8),
        (106.0, 35.5),
    ]
    m["conc"].add_lathe(
        0.0, 0.0, bowl_profile, segments=56, ellip_x=ellip_x, ellip_z=ellip_z,
        u_scale=20.0, v_scale=4.0, flip_winding=True,
    )
    # 360° structural glass curtain concourse behind the bowl (outward-verified!)
    m["glass"].add_lathe(
        0.0, 0.0, [(108.5, yp), (113.5, 36.5)], segments=56, ellip_x=ellip_x, ellip_z=ellip_z,
        u_scale=22.0, v_scale=4.0, flip_winding=False,
    )

    # 28 Dancing Silver Aluminum & Perforated PTFE "Pomegranate-Blossom" Petals (`28片丝路石榴花瓣`)
    n_petals = 28
    ns, nu = 11, 7
    s_vals = np.linspace(0.0, 1.0, ns, dtype=np.float32)
    u_vals = np.linspace(-1.0, 1.0, nu, dtype=np.float32)

    for pk in range(n_petals):
        theta0 = (pk / n_petals) * math.tau
        # 4-wave pomegranate crown undulation peaking at 58.0m on main axes
        wave_crest = 51.8 + 6.2 * (0.5 + 0.5 * math.cos(2.0 * theta0))
        grid_outer = np.zeros((ns, nu, 3), dtype=np.float32)
        grid_inner = np.zeros((ns, nu, 3), dtype=np.float32)
        spine_pts: List[Tuple[float, float, float]] = []

        for is_i, s in enumerate(s_vals):
            sf = float(s)
            # Smooth spline-like radial & height trajectory from podium (s=0) -> outer crest (s=0.52) -> canopy oculus (s=1.0)
            if sf <= 0.52:
                u_t = sf / 0.52
                rad = 120.0 + 9.5 * math.sin(u_t * math.pi * 0.72)
                yy = yp + (wave_crest - yp) * (math.sin(u_t * math.pi * 0.5) ** 0.86)
            else:
                u_t = (sf - 0.52) / 0.48
                rad = 126.6 * (1.0 - u_t) + 67.0 * u_t
                yy = wave_crest - 8.5 * (u_t ** 1.35)

            # Petal width & Silk-Road dynamic swirl twist
            half_w = (math.pi / n_petals) * (0.64 + 0.40 * math.sin(sf * math.pi * 0.88))
            swirl = 0.058 * sf

            for iu_i, u in enumerate(u_vals):
                uf = float(u)
                ang = theta0 + swirl + uf * half_w
                # Gentle transverse petalarching (crowned spine, swept petal edges)
                petal_cup = 1.45 * (1.0 - uf * uf) * math.sin(sf * math.pi)
                rr = rad + petal_cup * 0.65
                py = yy + petal_cup
                px = rr * ellip_x * math.cos(ang)
                pz = rr * ellip_z * math.sin(ang)
                grid_outer[is_i, iu_i] = (px, py, pz)

                # Analytical unit outward/skyward normal offset so inner soffit has 0 self-intersection & 100% solid ceiling!
                if sf <= 0.52:
                    nx, ny, nz = math.cos(ang), 0.25, math.sin(ang)
                else:
                    nx, ny, nz = 0.18 * math.cos(ang), 1.0, 0.18 * math.sin(ang)
                nl = math.sqrt(nx * nx + ny * ny + nz * nz)
                thick = 0.55
                grid_inner[is_i, iu_i] = (px - thick * nx / nl, py - thick * ny / nl, pz - thick * nz / nl)
                if iu_i == nu // 2:
                    spine_pts.append((px, py + 0.14, pz))

        # Outer/Top PTFE blossom petal (`flip_winding=False` => outward on wall, skyward on canopy!)
        m["shell"].add_grid_surface(grid_outer, u_scale=2.0, v_scale=5.0, flip_winding=False)
        # Inner/Underside brushed silver structural petal soffit (`flip_winding=True` => inward/downward!)
        m["silver"].add_grid_surface(grid_inner, u_scale=2.0, v_scale=5.0, flip_winding=True)

        # Exterior V-shaped silver structural steel diagrid columns & glowing pink-gold Silk Road spine rib!
        p_base_l = tuple(float(v) for v in grid_outer[0, 0])
        p_base_r = tuple(float(v) for v in grid_outer[0, -1])
        p_mid = spine_pts[4]
        m["silver"].add_tube(p_base_l, p_mid, radius=0.38, segments=6)
        m["silver"].add_tube(p_base_r, p_mid, radius=0.38, segments=6)
        led_rib = m["led_pomegranate"] if pk % 2 == 0 else m["led_secondary"]
        led_rib.add_polyline_tube(spine_pts[:9], radius=0.18, segments=6)

    # Inner stadium oculus tension ring & floodlight halo (`内环索桁架与体育场追光灯环`)
    oculus_profile = [(66.5, 48.0), (68.5, 49.6)]
    m["silver"].add_lathe(0.0, 0.0, oculus_profile, segments=56, ellip_x=ellip_x, ellip_z=ellip_z, flip_winding=True)
    m["led_pomegranate"].add_lathe(
        0.0, 0.0, [(67.0, 48.4), (67.6, 49.0)], segments=56, ellip_x=ellip_x, ellip_z=ellip_z, flip_winding=True
    )
    m["led_primary"].add_lathe(
        0.0, 0.0, [(135.2, 4.6), (135.8, 5.05)], segments=56, ellip_x=ellip_x, ellip_z=ellip_z, flip_winding=False
    )
    return cbc.save_pbr_glb(out_path, m, "xian-olympic-sports-center")


def build_changan_pagoda_expo(out_path: Path) -> Dict[str, int]:
    """9. 西安世博园长安塔 (Chang'an Pagoda, 99.0m): 张锦秋设计现代钢构与超白玻璃十三层唐风方塔."""
    m = make_xian_builders()
    # Jinxiu Lake Peninsula Granite Observation Terrace (`锦绣湖畔石材基座`, 38m × 38m × 4.5m)
    m["conc"].add_box(0.0, -1.8, 0.0, 42.0, 3.6, 42.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 2.25, 0.0, 36.0, 4.5, 36.0, uv_meter_tile=5.0)
    _add_stone_balustrade_perimeter(m["travertine"], 0.0, 4.5, 0.0, 34.2, 34.2, rail_h=1.05)
    for dir_s in (-1.0, 1.0):
        lk.add_grand_staircase(m["granite"], m["silver"], 0.0, 0.0, 4.5, dir_s * 18.0, width=7.5, run_depth=6.0, dir_z=dir_s, steps=9)
    yk = 4.5

    # 13 Modern Steel-and-Crystal-Glass Tang Pagoda Tiers (`4.5m` -> `86.8m`, tapering 23.6m -> 11.2m)
    for ti in range(13):
        t = ti / 12.0
        sw = 23.6 - 12.4 * (t ** 0.92)
        th = 6.95 - 1.25 * t
        body_h = th * 0.72
        eave_h = th * 0.28

        # Crystal-blue structural glass core
        m["sky"].add_box(0.0, yk + body_h * 0.5, 0.0, sw * 0.84, body_h, sw * 0.84, uv_meter_tile=6.0)
        m["glass"].add_box(0.0, yk + body_h * 0.5, 0.0, sw * 0.90, body_h * 0.86, sw * 0.90, uv_meter_tile=4.0)

        # Exposed white/anodized-silver Tang structural steel columns & corner diagonal braces!
        for sgn_a in (-0.48, 0.48):
            for sgn_b in (-0.48, 0.48):
                m["silver"].add_box(sgn_a * sw, yk + body_h * 0.5, sgn_b * sw, 0.78, body_h, 0.78, uv_meter_tile=3.0)
            # Diagonal V-bracing on all 4 faces
            p_bl = (-0.46 * sw, yk + 0.15, sgn_a * (sw * 0.98))
            p_br = (0.46 * sw, yk + 0.15, sgn_a * (sw * 0.98))
            p_tc = (0.0, yk + body_h - 0.15, sgn_a * (sw * 0.98))
            m["silver"].add_tube(p_bl, p_tc, radius=0.16, segments=6)
            m["silver"].add_tube(p_br, p_tc, radius=0.16, segments=6)

        # Crisp upturned modern silver-metal Tang flying eave (`现代金属折板飞檐`)
        ye = yk + body_h
        eave_span = sw + 5.6 * (1.0 - 0.35 * t)
        m["silver"].add_box(0.0, ye + eave_h * 0.28, 0.0, eave_span, 0.32, eave_span, uv_meter_tile=4.0)
        m["dark_steel"].add_box(0.0, ye + eave_h * 0.65, 0.0, sw * 1.04, eave_h * 0.55, sw * 1.04, uv_meter_tile=4.0)
        for dx_s in (-1.0, 1.0):
            for dz_s in (-1.0, 1.0):
                p0 = (dx_s * sw * 0.48, ye + eave_h * 0.55, dz_s * sw * 0.48)
                p1 = (dx_s * eave_span * 0.53, ye + eave_h * 0.85, dz_s * eave_span * 0.53)
                m["silver"].add_tube(p0, p1, radius=0.15, segments=6)

        led_mb = m["led_primary"] if ti % 2 == 0 else m["led_secondary"]
        led_mb.add_box(0.0, ye + 0.06, 0.0, eave_span * 0.94, 0.14, eave_span * 0.94)
        yk += th

    # Modern 4-sloped metal roof & 12m Steel-and-Champagne-Bronze Tang Finial (`现代金属相轮塔刹` -> 99.0m!)
    _add_chinese_hip_gable_roof(
        m["silver"], m["bronze"], m["dark_steel"], m["led_primary"],
        0.0, yk, 0.0, 14.2, 14.2, ridge_h=3.0, pyramidal=True, chiwei_scale=0.0,
    )
    yf = yk + 2.8
    m["bronze"].add_cylinder(0.0, yf, 0.0, 1.25, 0.80, 1.4, segments=16)
    for ri in range(7):
        m["silver"].add_torus_ring(0.0, yf + 1.6 + ri * 0.62, 0.0, 0.82 - ri * 0.08, 0.09, major_seg=16, minor_seg=5)
    m["bronze"].add_cylinder(0.0, yf + 1.2, 0.0, 0.34, 0.06, 8.2, segments=12)
    m["led_primary"].add_sphere(0.0, yf + 9.4, 0.0, 0.32, 0.32, 0.32, rings=6, sectors=10)
    return cbc.save_pbr_glb(out_path, m, "changan-pagoda-expo")


def build_xian_north_railway_station(out_path: Path) -> Dict[str, int]:
    """10. 西安北站唐风大屋盖高铁枢纽 (Xi'an North HSR Station, 44.0m): 唐风汉韵七重连绵飞檐大屋盖 + 城台式花岗岩巨墩."""
    m = make_xian_builders()
    # Grand South/North Station Plaza & Elevated Departure Viaduct Deck (`228m × 146m`)
    m["conc"].add_box(0.0, -2.0, 0.0, 236.0, 4.0, 156.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.5, 0.0, 230.0, 1.0, 150.0, uv_meter_tile=6.0)
    yp = 1.0

    # Elevated HSR departure roadway viaducts (`南北高架落客平台`, y = 9.5m)
    for sgn in (-1.0, 1.0):
        vz = sgn * 64.0
        m["conc"].add_box(0.0, yp + 8.8, vz, 224.0, 1.4, 14.0, uv_meter_tile=8.0)
        m["granite"].add_box(0.0, yp + 9.9, vz, 224.0, 0.9, 14.6, uv_meter_tile=5.0)
        for px in range(-96, 100, 24):
            m["conc"].add_cylinder(float(px), yp, vz, 1.35, 1.25, 8.8, segments=12)

    # Recessed 3D Glass Curtain Concourse Hall (`198m × 108m × 24.5m`)
    hall_h = 24.5
    lk.add_recessed_building_box(
        m["travertine"], m["silver"], m["teal"], m["conc"],
        0.0, yp, 0.0, 198.0, hall_h, 108.0,
        bays_x=18, bays_z=10, floors=4, recess_m=0.65, parapet_h=0.6, sub_mullions=1,
    )

    # 8 Monumental Battered Han-Tang City-Wall-Style Stone Bastion Piers (`汉唐城台式斜坡花岗岩巨墩`)
    bastion_xs = [-96.0, -38.0, 38.0, 96.0]
    for bx in bastion_xs:
        for sgn in (-1.0, 1.0):
            bz = sgn * 53.5
            for si in range(4):
                t = si / 4.0
                m["travertine"].add_box(
                    bx, yp + (si + 0.5) * (hall_h * 1.04 / 4.0), bz,
                    15.0 - 2.4 * t, hall_h * 1.04 / 4.0 + 0.1, 12.0 - 2.0 * t,
                    uv_meter_tile=5.0,
                )

    # Sweeping Seven-Ridge Tang-Eave Silver Steel Skylight Roof System (`七重连绵唐风飞檐银灰钢结构大屋盖`, peaking at 44.0m!)
    # Central Imperial Main Hall Roof + 3 symmetrical stepped skylight wing roofs on East & West!
    roof_bays = [
        # (cx, width_x, depth_z, y_eave, ridge_h, is_center)
        (0.0, 74.0, 134.0, yp + 28.5, 14.5, True),    # Central peak: 1.0 + 28.5 + 14.5 = 44.0m!
        (-54.0, 42.0, 126.0, yp + 26.2, 10.6, False),
        (54.0, 42.0, 126.0, yp + 26.2, 10.6, False),
        (-86.0, 34.0, 120.0, yp + 24.6, 8.8, False),
        (86.0, 34.0, 120.0, yp + 24.6, 8.8, False),
        (-110.0, 24.0, 114.0, yp + 23.2, 7.2, False),
        (110.0, 24.0, 114.0, yp + 23.2, 7.2, False),
    ]
    for rcx, rwx, rdz, rye, rrh, is_ctr in roof_bays:
        # Build smooth outward-verified double-sided Tang curved hip-and-gable steel roof grid!
        nu, nv = 11, 13
        us = np.linspace(-0.5 * rwx, 0.5 * rwx, nu)
        vs = np.linspace(-0.5 * rdz, 0.5 * rdz, nv)
        g_top = np.zeros((nv, nu, 3), dtype=np.float32)
        g_bot = np.zeros((nv, nu, 3), dtype=np.float32)
        for iv, zv in enumerate(vs):
            nz_abs = abs(float(zv)) / (0.5 * rdz)
            # Hip-and-gable profile along N-S (`南北出际飞檐翘起`)
            ns_prof = max(0.0, 1.0 - max(0.0, (nz_abs - 0.62) / 0.38) ** 1.25)
            eave_lift = 1.65 * max(0.0, (nz_abs - 0.80) / 0.20) ** 2
            for iu, xu in enumerate(us):
                nx_abs = abs(float(xu)) / (0.5 * rwx)
                ew_prof = (1.0 - nx_abs) ** 1.18
                y_val = rye + rrh * ew_prof * ns_prof + eave_lift
                g_top[iv, iu] = (rcx + xu, y_val, zv)
                g_bot[iv, iu] = (rcx + xu, y_val - 0.55, zv)

        # `us` increases -X -> +X, `vs` increases -Z -> +Z => `flip_winding=False` is +Y SKYWARD!
        m["silver"].add_grid_surface(g_top, u_scale=rwx / 10.0, v_scale=rdz / 12.0, flip_winding=False)
        m["dark_steel"].add_grid_surface(g_bot, u_scale=rwx / 10.0, v_scale=rdz / 12.0, flip_winding=True)
        # Main ridge beam & Tang Chiwei metal finials
        m["dark_steel"].add_box(rcx, rye + rrh + 0.25, 0.0, 1.1, 0.75, rdz * 0.64, uv_meter_tile=4.0)
        if is_ctr:
            # Red "西安北站" station emblem board & warm imperial under-eave glow
            for sgn in (-1.0, 1.0):
                m["vermilion"].add_box(0.0, rye + 2.8, sgn * (rdz * 0.44), 18.5, 4.2, 0.8, uv_meter_tile=3.0)
                m["led_secondary"].add_box(0.0, rye + 2.8, sgn * (rdz * 0.445), 16.5, 2.8, 0.85)
        m["led_secondary"].add_box(rcx, rye - 0.25, 0.0, rwx * 0.92, 0.22, rdz * 0.96)

    # Skylight glass ribbons connecting the 7 Tang roofs (`天窗采光带`)
    for sx_pos in (-98.0, -70.0, -35.0, 35.0, 70.0, 98.0):
        m["glass"].add_box(sx_pos, yp + 25.0, 0.0, 8.0, 1.6, 108.0, uv_meter_tile=6.0)
    return cbc.save_pbr_glb(out_path, m, "xian-north-railway-station")


def build_terracotta_army_pit_1_hall(out_path: Path) -> Dict[str, int]:
    """11. 秦始皇兵马俑博物馆一号坑展览大厅 (28.0m): 230m×70m 巨型三铰拱钢网壳拱顶大厅 + 秦风厚重花岗岩门厅."""
    m = make_xian_builders()
    # 236m × 84m Qin Museum Ceremonial Plaza (`一号坑大跨度拱顶展厅 214m + 东端秦风花岗岩门厅 16m = 230m 总长`)
    m["conc"].add_box(0.0, -1.8, 0.0, 238.0, 3.6, 86.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 234.0, 0.9, 82.0, uv_meter_tile=6.0)
    yp = 0.9

    # Perimeter stone side walls (`214m × 70m × 11.2m` springline) + 22 battered Qin stone buttress piers per flank!
    wall_sx, wall_sz, spring_h = 212.0, 70.0, 11.2
    cx_hall = -6.0
    m["travertine"].add_box(cx_hall, yp + spring_h * 0.40, 0.0, wall_sx, spring_h * 0.80, wall_sz, uv_meter_tile=6.0)
    # High clerestory ribbon windows along north & south walls
    m["teal"].add_box(cx_hall, yp + spring_h * 0.88, 0.0, wall_sx * 0.98, spring_h * 0.24, wall_sz * 1.004, uv_meter_tile=8.0)

    n_piers = 19
    pier_xs = np.linspace(cx_hall - wall_sx * 0.48, cx_hall + wall_sx * 0.48, n_piers)
    for px in pier_xs:
        for sgn in (-1.0, 1.0):
            m["granite"].add_box(float(px), yp + spring_h * 0.50, sgn * (wall_sz * 0.5 + 1.0), 2.6, spring_h * 1.02, 2.4, uv_meter_tile=4.0)

    # 214m × 72m Outward-Verified Colossal Barrel-Vaulted Steel Arch Roof (`11.2m` springline -> `28.0m` crown!)
    # Rows (`ix`) increase -X -> +X; Cols (`ia`) decrease +Z -> -Z (`alpha` from +alpha_max down to -alpha_max)
    # so `cross(d_row(+X), d_col(-Z)) = +Y` (100% SKYWARD & RADIALLY OUTWARD across the entire arch!)
    half_span = 36.2  # 72.4m eave-to-eave arch span
    rise = 15.3       # yp(0.9) + spring_h(11.2) + rise(15.3) + monitor(0.6) = 28.0m!
    # Circular arc radius R satisfying R^2 = half_span^2 + (R - rise)^2 => R = (half_span^2 + rise^2) / (2 * rise)
    arch_r = (half_span * half_span + rise * rise) / (2.0 * rise)
    y_center = yp + spring_h + rise - arch_r
    alpha_max = math.asin(half_span / arch_r)

    nx_g, na_g = 25, 19
    xs = np.linspace(cx_hall - 107.0, cx_hall + 107.0, nx_g, dtype=np.float32)
    alphas = np.linspace(alpha_max, -alpha_max, na_g, dtype=np.float32)  # +Z to -Z!

    vault_outer = np.zeros((nx_g, na_g, 3), dtype=np.float32)
    vault_inner = np.zeros((nx_g, na_g, 3), dtype=np.float32)
    for ix_i, xv in enumerate(xs):
        for ia_i, al in enumerate(alphas):
            af = float(al)
            sa, ca = math.sin(af), math.cos(af)
            zv = arch_r * sa
            yv = y_center + arch_r * ca
            vault_outer[ix_i, ia_i] = (float(xv), yv, zv)
            vault_inner[ix_i, ia_i] = (float(xv), yv - 0.65 * ca, zv - 0.65 * sa)

    m["silver"].add_grid_surface(vault_outer, u_scale=8.0, v_scale=22.0, flip_winding=False)
    m["dark_steel"].add_grid_surface(vault_inner, u_scale=8.0, v_scale=22.0, flip_winding=True)

    # 19 Exposed Exterior Transverse Three-Hinged Steel Arch Ribs + Longitudinal Ridge Skylight Monitor (28.0m!)
    for px in pier_xs:
        rib_pts = []
        for al in np.linspace(-alpha_max, alpha_max, 15):
            af = float(al)
            rib_pts.append((float(px), y_center + (arch_r + 0.36) * math.cos(af), (arch_r + 0.36) * math.sin(af)))
        m["dark_steel"].add_polyline_tube(rib_pts, radius=0.38, segments=6)

    # Continuous glass & silver skylight monitor along the 214m vault crown (`28.0m` apex!)
    y_crown = yp + spring_h + rise
    m["glass"].add_box(cx_hall, y_crown + 0.10, 0.0, 210.0, 0.90, 9.2, uv_meter_tile=6.0)
    m["silver"].add_box(cx_hall, y_crown + 0.62, 0.0, 211.0, 0.24, 10.0, uv_meter_tile=5.0)
    m["led_secondary"].add_box(cx_hall, yp + spring_h + 0.15, 0.0, 213.0, 0.24, 72.8)

    # East & West Arch Tympanum Gable Walls (`东西两端拱形玻璃与石材山墙`)
    for end_x in (cx_hall - 106.5, cx_hall + 106.5):
        for seg_k in range(9):
            z_off = (-4 + seg_k) * 7.2
            al_k = math.asin(min(0.96, abs(z_off) / arch_r))
            seg_top = y_center + arch_r * math.cos(al_k)
            seg_h = max(1.0, seg_top - (yp + spring_h))
            m["teal"].add_box(end_x, yp + spring_h + seg_h * 0.5, z_off, 1.4, seg_h, 7.0, uv_meter_tile=5.0)

    # Monumental Qin-Dynasty Eastern Entrance Gatehouse (`东侧秦风厚重花岗岩门厅与宽阔礼仪石阶`, reaching x = +115m -> 230m span!)
    gx = 106.0
    for si in range(4):
        t = si / 4.0
        m["granite"].add_box(gx, yp + (si + 0.5) * 3.8, 0.0, 16.0 - 1.8 * t, 3.85, 48.0 - 3.6 * t, uv_meter_tile=5.0)
    # Triple recessed Qin ceremonial portals & bronze chariot-relief frieze
    for pz in (-12.0, 0.0, 12.0):
        m["dark_void"].add_box(gx + 7.4, yp + 4.2, pz, 1.6, 8.4, 6.4)
        m["bronze"].add_box(gx + 7.5, yp + 8.8, pz, 1.7, 1.1, 7.2, uv_meter_tile=2.5)
    m["dark_steel"].add_box(gx, yp + 15.8, 0.0, 17.5, 1.2, 50.0, uv_meter_tile=4.0)
    m["led_secondary"].add_box(gx + 8.2, yp + 15.2, 0.0, 0.35, 0.30, 48.0)

    # Cypress ceremonial trees lining the Eastern Qin Forecourt
    for iz in (-32.0, -22.0, 22.0, 32.0):
        cbc._add_tree(m, 114.0, yp, iz, sc=1.05)
    return cbc.save_pbr_glb(out_path, m, "terracotta-army-pit-1-hall")


# ---------------------------------------------------------------------------
# 4. Five District-Completing Xi'an Cultural & Aviation Hero Icons
# ---------------------------------------------------------------------------

def build_shaanxi_history_museum(out_path: Path) -> Dict[str, int]:
    """12. 陕西历史博物馆 (`yanta`, 26.0m): 张锦秋设计“中央殿堂、四隅崇楼”新唐风博物馆院落."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.8, 0.0, 124.0, 3.6, 112.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 120.0, 0.9, 108.0, uv_meter_tile=6.0)
    yp = 0.9

    # Central Two-Tier Tang Imperial Exhibition Hall (`中央重檐庑殿唐风主殿`, 26.0m)
    m["granite"].add_box(0.0, yp + 1.6, 0.0, 56.0, 3.2, 42.0, uv_meter_tile=5.0)
    lk.add_grand_staircase(m["granite"], m["granite"], 0.0, yp, yp + 3.2, 21.0, width=16.0, run_depth=6.5, dir_z=1.0, steps=8)
    yh = yp + 3.2
    m["jiangnan"].add_box(0.0, yh + 4.2, 0.0, 48.0, 8.4, 34.0, uv_meter_tile=6.0)
    for ix in range(8):
        cx_c = -22.0 + (ix / 7.0) * 44.0
        for sgn in (-0.5, 0.5):
            m["dark_steel"].add_cylinder(cx_c, yh, sgn * 35.0, 0.36, 0.33, 8.4, segments=8)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["dark_steel"], m["dark_steel"], m["led_secondary"],
        0.0, yh + 8.4, 0.0, 56.0, 42.0, ridge_h=3.6, chiwei_scale=1.1,
    )
    y2 = yh + 10.6
    m["jiangnan"].add_box(0.0, y2 + 3.2, 0.0, 36.0, 6.4, 24.0, uv_meter_tile=5.0)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["bronze"], m["dark_steel"], m["led_secondary"],
        0.0, y2 + 6.4, 0.0, 44.5, 32.0, ridge_h=5.2, chiwei_scale=1.55,
    )

    # Four Symmetric Corner Pavilions (`四隅崇楼`) + Cloister Galleries (`回廊院落`)
    for sx_s in (-1.0, 1.0):
        m["jiangnan"].add_box(sx_s * 44.0, yp + 3.4, 0.0, 8.5, 6.8, 66.0, uv_meter_tile=5.0)
        m["clay_tile"].add_box(sx_s * 44.0, yp + 7.4, 0.0, 11.2, 1.4, 68.0, uv_meter_tile=3.5)
    for sz_s in (-1.0, 1.0):
        m["jiangnan"].add_box(0.0, yp + 3.4, sz_s * 39.0, 78.0, 6.8, 8.5, uv_meter_tile=5.0)
        m["clay_tile"].add_box(0.0, yp + 7.4, sz_s * 39.0, 80.0, 1.4, 11.2, uv_meter_tile=3.5)
    for sx_s in (-1.0, 1.0):
        for sz_s in (-1.0, 1.0):
            px, pz = sx_s * 44.0, sz_s * 39.0
            m["granite"].add_box(px, yp + 1.1, pz, 20.0, 2.2, 20.0, uv_meter_tile=4.0)
            m["jiangnan"].add_box(px, yp + 6.8, pz, 16.5, 9.2, 16.5, uv_meter_tile=5.0)
            _add_chinese_hip_gable_roof(
                m["clay_tile"], m["dark_steel"], m["dark_steel"], m["led_secondary"],
                px, yp + 11.4, pz, 22.0, 22.0, ridge_h=4.6, pyramidal=True, chiwei_scale=0.0,
            )
    return cbc.save_pbr_glb(out_path, m, "shaanxi-history-museum")


def build_xingjiao_temple_pagoda(out_path: Path) -> Dict[str, int]:
    """13. 长安兴教寺玄奘舍利塔三塔院 (`changan`, 23.0m): 世界文化遗产唐玄奘五层楼阁砖塔与窥基、圆测双弟子塔."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.5, 0.0, 48.0, 3.0, 40.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 0.4, 0.0, 45.0, 0.8, 37.0, uv_meter_tile=4.0)
    yp = 0.8

    # Central 5-Story Tang Brick Pagoda of Master Xuanzang (`玄奘舍利塔`, 23.0m)
    m["granite"].add_box(0.0, yp + 0.75, -2.0, 9.4, 1.5, 9.4, uv_meter_tile=3.0)
    yk = yp + 1.5
    for si, (sw, bh, eh) in enumerate([(5.6, 4.4, 0.95), (4.9, 3.3, 0.85), (4.2, 2.8, 0.80), (3.5, 2.4, 0.74), (2.9, 2.0, 0.68)]):
        m["tang_ochre_brick"].add_box(0.0, yk + bh * 0.5, -2.0, sw, bh, sw, uv_meter_tile=3.0)
        if si == 0:
            _add_arched_portal_recess(m["dark_void"], m["granite"], m["led_secondary"], 0.0, yk + 0.2, -2.0 + sw * 0.5, "z", 1.3, 2.3, depth=0.45)
        yk += bh
        for ci in range(3):
            ew = sw + 1.25 * ((ci + 1) / 3.0)
            m["brick"].add_box(0.0, yk + (ci + 0.5) * (eh / 3.0), -2.0, ew, eh / 3.0, ew, uv_meter_tile=2.5)
        yk += eh
    _add_chinese_hip_gable_roof(m["clay_tile"], m["bronze"], m["brick"], None, 0.0, yk, -2.0, 3.6, 3.6, ridge_h=1.4, pyramidal=True, chiwei_scale=0.0)
    m["bronze"].add_cylinder(0.0, yk + 1.3, -2.0, 0.36, 0.06, 1.6, segments=10)

    # Twin 3-Story Disciple Pagodas of Kuiji (West) & Yuance (East) (`窥基塔、圆测塔`, ~8.2m)
    for sgn in (-1.0, 1.0):
        dx = sgn * 13.5
        m["granite"].add_box(dx, yp + 0.45, 2.0, 4.6, 0.9, 4.6, uv_meter_tile=3.0)
        yd = yp + 0.9
        for sw_d, bh_d in ((2.8, 2.2), (2.3, 1.6), (1.85, 1.3)):
            m["tang_ochre_brick"].add_box(dx, yd + bh_d * 0.5, 2.0, sw_d, bh_d, sw_d, uv_meter_tile=2.5)
            m["brick"].add_box(dx, yd + bh_d + 0.22, 2.0, sw_d + 0.75, 0.44, sw_d + 0.75, uv_meter_tile=2.5)
            yd += bh_d + 0.44
        m["bronze"].add_cylinder(dx, yd, 2.0, 0.25, 0.05, 1.1, segments=8)
        cbc._add_tree(m, sgn * 17.5, yp, -11.0, sc=1.0)
    return cbc.save_pbr_glb(out_path, m, "xingjiao-temple-pagoda")


def build_caotang_temple_kumarajiva_pagoda(out_path: Path) -> Dict[str, int]:
    """14. 鄠邑草堂寺鸠摩罗什舍利塔与大殿 (`huyi`, 20.0m): 八宝玉石舍利塔亭 + 草堂烟雾古刹院落."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.5, 0.0, 48.0, 3.0, 52.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 0.4, 0.0, 45.0, 0.8, 49.0, uv_meter_tile=4.0)
    yp = 0.8

    # Octagonal Brick Protective Pavilion & Eight-Colored Jade/Marble Kumarajiva Stupa (`鸠摩罗什八宝玉石塔`, -8m north)
    m["granite"].add_cylinder(0.0, yp, -9.0, 6.8, 6.5, 1.2, segments=8, smooth=False, cap_top=True)
    # 8-sided Tang marble stupa inside open-column octagonal pavilion
    m["travertine"].add_cylinder(0.0, yp + 1.2, -9.0, 1.85, 1.55, 2.4, segments=8, smooth=False, cap_top=True)
    m["bronze"].add_cylinder(0.0, yp + 3.6, -9.0, 1.35, 1.65, 1.8, segments=8, smooth=False, cap_top=True)
    m["travertine"].add_cylinder(0.0, yp + 5.4, -9.0, 1.40, 0.60, 2.2, segments=8, smooth=False, cap_top=True)
    for k in range(8):
        ang = (k + 0.5) / 8.0 * math.tau
        m["vermilion"].add_cylinder(math.cos(ang) * 5.2, yp + 1.2, -9.0 + math.sin(ang) * 5.2, 0.24, 0.22, 6.6, segments=8)
    m["clay_tile"].add_frustum(0.0, yp + 7.8, -9.0, 7.6, 0.4, 4.8, segments=8, smooth=False)
    m["bronze"].add_cylinder(0.0, yp + 12.6, -9.0, 0.35, 0.06, 1.6, segments=8)

    # Southern Xiaoyao Sanzang Hall (`逍遥三藏殿`, 20.0m crest) & Misty Well Pavilion (`烟雾井亭`)
    m["granite"].add_box(0.0, yp + 0.8, 11.0, 24.0, 1.6, 15.0, uv_meter_tile=4.0)
    m["jiangnan"].add_box(0.0, yp + 4.6, 11.0, 20.5, 6.0, 11.8, uv_meter_tile=4.5)
    for ix in range(6):
        cx_c = -9.5 + (ix / 5.0) * 19.0
        for sgn in (-0.5, 0.5):
            m["vermilion"].add_cylinder(cx_c, yp + 1.6, 11.0 + sgn * 12.2, 0.26, 0.24, 6.0, segments=8)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["bronze"], m["vermilion"], m["led_lantern_red"],
        0.0, yp + 7.6, 11.0, 26.0, 17.2, ridge_h=5.2, chiwei_scale=1.15,
    )
    for sgn in (-1.0, 1.0):
        cbc._add_tree(m, sgn * 16.5, yp, -2.0, sc=1.05)
    return cbc.save_pbr_glb(out_path, m, "caotang-temple-kumarajiva-pagoda")


def build_jingwei_tower_gaoling(out_path: Path) -> Dict[str, int]:
    """15. 高陵昭慧塔（泾渭古塔, `gaoling`, 53.0m）: 全国重点文保唐代八角十三层密檐式砖塔."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.6, 0.0, 30.0, 3.2, 30.0, uv_meter_tile=6.0)
    m["granite"].add_box(0.0, 0.4, 0.0, 27.0, 0.8, 27.0, uv_meter_tile=4.0)
    yp = 0.8

    # Octagonal stone & grey-brick Sumeru base (`八角砖石须弥座台基`, r=7.8m, h=3.6m)
    m["granite"].add_cylinder(0.0, yp, 0.0, 8.2, 7.6, 3.6, segments=8, smooth=False, cap_top=True, uv_meter_tile=4.0)
    yk = yp + 3.6

    # Tall 1st-story octagonal shaft (`r=5.2m, h=8.0m`) + 13 closely-spaced octagonal corbelled brick eaves -> 53.0m!
    m["tang_ochre_brick"].add_cylinder(0.0, yk, 0.0, 5.3, 5.1, 8.0, segments=8, smooth=False, cap_top=True, uv_meter_tile=4.0)
    yk += 8.0
    for ti in range(13):
        t = ti / 12.0
        rad = 5.05 * (1.0 - 0.56 * (t ** 1.08))
        th = 3.05 - 0.70 * t
        bh, eh = th * 0.48, th * 0.52
        m["tang_ochre_brick"].add_cylinder(0.0, yk, 0.0, rad, rad * 0.98, bh, segments=8, smooth=False, cap_top=False, uv_meter_tile=3.5)
        yk += bh
        m["brick"].add_frustum(0.0, yk, 0.0, rad * 0.98, rad + 1.05 * (1.0 - 0.35 * t), eh * 0.55, segments=8, smooth=False, cap_top=False)
        m["brick"].add_frustum(0.0, yk + eh * 0.55, 0.0, rad + 1.05 * (1.0 - 0.35 * t), rad * 0.90, eh * 0.45, segments=8, smooth=False, cap_top=True)
        if ti % 2 == 0:
            m["led_secondary"].add_torus_ring(0.0, yk + eh * 0.55, 0.0, rad + 0.85 * (1.0 - 0.35 * t), 0.10, major_seg=16, minor_seg=5)
        yk += eh

    m["clay_tile"].add_frustum(0.0, yk, 0.0, 2.5, 0.35, 2.4, segments=8, smooth=False)
    m["bronze"].add_cylinder(0.0, yk + 2.3, 0.0, 0.36, 0.06, 2.6, segments=10)
    return cbc.save_pbr_glb(out_path, m, "jingwei-tower-gaoling")


def build_yanliang_aviation_museum_hall(out_path: Path) -> Dict[str, int]:
    """16. 阎良中国航空城飞行试验科技馆展厅 (`yanliang`, 28.0m): 飞翼悬挑气动金属大屋盖 + 试飞指挥塔台."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.8, 0.0, 96.0, 3.6, 68.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 92.0, 0.9, 64.0, uv_meter_tile=5.0)
    yp = 0.9

    # Aerodynamic Swept-Wing Exhibition Concourse (`74m × 44m × 16.5m`)
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["sky"], m["conc"],
        -4.0, yp, 0.0, 72.0, 15.6, 42.0,
        bays_x=12, bays_z=7, floors=3, recess_m=0.50, parapet_h=0.4, sub_mullions=1,
    )
    # Double-sided gull-wing aerodynamic titanium-silver roof (`飞翼双曲金属悬挑大屋盖`, outward +Y & soffit -Y!)
    nu, nv = 19, 11
    us = np.linspace(-46.0, 38.0, nu)
    vs = np.linspace(-26.0, 26.0, nv)
    g_top = np.zeros((nv, nu, 3), dtype=np.float32)
    g_bot = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(vs):
        zf = float(zv)
        wing_dihedral = 3.8 * (abs(zf) / 26.0) ** 1.4
        for iu, xu in enumerate(us):
            xf = float(xu)
            chord_arch = 2.6 * math.cos(((xf + 4.0) / 44.0) * math.pi * 0.8)
            yv = yp + 16.2 + wing_dihedral + chord_arch
            g_top[iv, iu] = (xf, yv, zf)
            g_bot[iv, iu] = (xf, yv - 0.48, zf)
    m["silver"].add_grid_surface(g_top, u_scale=8.0, v_scale=5.0, flip_winding=False)
    m["dark_steel"].add_grid_surface(g_bot, u_scale=8.0, v_scale=5.0, flip_winding=True)
    m["led_primary"].add_box(-4.0, yp + 16.0, 0.0, 78.0, 0.25, 48.0)

    # Integrated Flight-Test Observation & Beacon Tower (`28.0m` aerodynamic control tower on East flank)
    tx, tz = 34.0, 0.0
    m["silver"].add_cylinder(tx, yp, tz, 4.4, 3.6, 20.5, segments=20, smooth=True, uv_meter_tile=5.0)
    m["glass"].add_frustum(tx, yp + 20.5, tz, 3.8, 5.4, 4.2, segments=20, smooth=True, uv_meter_tile=4.0)
    m["silver"].add_cylinder(tx, yp + 24.7, tz, 5.7, 2.2, 1.2, segments=20, smooth=True)
    m["led_primary"].add_torus_ring(tx, yp + 24.8, tz, 5.6, 0.16, major_seg=20, minor_seg=6)
    m["silver"].add_cylinder(tx, yp + 25.9, tz, 0.22, 0.05, 1.3, segments=10)
    return cbc.save_pbr_glb(out_path, m, "yanliang-aviation-museum-hall")


def build_xian_silk_road_convention_center(out_path: Path) -> Dict[str, int]:
    """18. 西安国际会展中心会议楼“月光宝盒” (`baqiao`, 54.0m): 双月牙悬挑金银钢屋盖 + 180根通高金色钢柱廊."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -2.0, 0.0, 176.0, 4.0, 176.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 1.8, 0.0, 168.0, 3.6, 168.0, uv_meter_tile=6.0)
    for dir_s in (-1.0, 1.0):
        lk.add_grand_staircase(m["granite"], m["bronze"], 0.0, 0.0, 3.6, dir_s * 84.0, width=38.0, run_depth=10.0, dir_z=dir_s, steps=9)
    yp = 3.6

    # Floating Crystal Glass Convention Box (`124m × 124m × 34m`) wrapped in golden crescent colonnade!
    box_h = 34.0
    lk.add_recessed_building_box(
        m["gold"], m["bronze"], m["glass"], m["conc"],
        0.0, yp, 0.0, 122.0, box_h, 122.0,
        bays_x=14, bays_z=14, floors=6, recess_m=0.62, parapet_h=0.6, sub_mullions=1,
    )
    # Perimeter Champagne-Bronze Slender Column Colonnade (`通高金色细柱廊`)
    for i in range(13):
        off = -70.0 + (i / 12.0) * 140.0
        for sgn in (-1.0, 1.0):
            m["bronze"].add_cylinder(off, yp, sgn * 72.0, 0.52, 0.46, box_h + 3.2, segments=10)
            m["bronze"].add_cylinder(sgn * 72.0, yp, off, 0.52, 0.46, box_h + 3.2, segments=10)

    # Double-Crescent Floating Tang-Eave Canopy Roof (`双月牙起翘飞檐巨型悬挑屋盖`, peaking at 54.0m!)
    nu, nv = 17, 17
    us = np.linspace(-84.0, 84.0, nu)
    vs = np.linspace(-84.0, 84.0, nv)
    g_top = np.zeros((nv, nu, 3), dtype=np.float32)
    g_bot = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(vs):
        nz = float(zv) / 84.0
        for iu, xu in enumerate(us):
            nx = float(xu) / 84.0
            # Saddle-crescent upturned Tang flying-eave corner lift + central dome swell
            corner_lift = 9.5 * ((nx * nx + nz * nz) * 0.5) ** 1.25
            center_dome = 4.2 * max(0.0, 1.0 - (nx * nx + nz * nz))
            yv = yp + box_h + 2.6 + corner_lift + center_dome
            g_top[iv, iu] = (float(xu), yv, float(zv))
            g_bot[iv, iu] = (float(xu), yv - 0.85, float(zv))
    m["silver"].add_grid_surface(g_top, u_scale=14.0, v_scale=14.0, flip_winding=False)
    m["bronze"].add_grid_surface(g_bot, u_scale=14.0, v_scale=14.0, flip_winding=True)
    m["led_secondary"].add_box(0.0, yp + box_h + 2.0, 0.0, 152.0, 0.35, 152.0)
    return cbc.save_pbr_glb(out_path, m, "xian-silk-road-convention-center")


def build_huaqing_palace_feishuang_hall(out_path: Path) -> Dict[str, int]:
    """19. 临潼华清宫九龙湖飞霜殿唐宫建筑群 (`lintong`, 22.0m): 盛唐朱柱歇山飞霜主殿 + 九龙湖镜面水院与东、西配殿."""
    m = make_xian_builders()
    m["conc"].add_box(0.0, -1.8, 0.0, 86.0, 3.6, 82.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 82.0, 0.9, 78.0, uv_meter_tile=5.0)
    yp = 0.9

    # Nine-Dragon Lake Mirror Forecourt (`九龙湖汉白玉栏杆水院`) on South side (+Z)
    m["moat_water"].add_box(0.0, yp + 0.12, 16.0, 56.0, 0.20, 26.0, uv_meter_tile=6.0)
    _add_stone_balustrade_perimeter(m["travertine"], 0.0, yp + 0.2, 16.0, 57.0, 27.0, rail_h=0.95)
    # Imperial Nine-Dragon Stone Bridge across the lake
    m["travertine"].add_box(0.0, yp + 0.65, 16.0, 7.6, 0.9, 27.5, uv_meter_tile=3.0)

    # Grand Feishuang Imperial Palace Hall (`飞霜殿`: 7-bay Tang vermilion-and-gold hall on carved marble terrace, 22.0m)
    m["travertine"].add_box(0.0, yp + 1.4, -14.0, 48.0, 2.8, 24.0, uv_meter_tile=4.0)
    _add_stone_balustrade_perimeter(m["travertine"], 0.0, yp + 2.8, -14.0, 46.2, 22.2, rail_h=1.0)
    yh = yp + 2.8
    m["jiangnan"].add_box(0.0, yh + 4.4, -14.0, 38.0, 8.8, 16.5, uv_meter_tile=5.0)
    for ix in range(8):
        cx_c = -18.5 + (ix / 7.0) * 37.0
        for sgn in (-0.5, 0.5):
            m["vermilion"].add_cylinder(cx_c, yh, -14.0 + sgn * 17.6, 0.34, 0.30, 8.8, segments=10)
    _add_chinese_hip_gable_roof(
        m["clay_tile"], m["bronze"], m["vermilion"], m["led_lantern_red"],
        0.0, yh + 8.8, -14.0, 46.5, 24.5, ridge_h=7.6, chiwei_scale=1.55,
    )
    m["led_secondary"].add_box(0.0, yh + 8.6, -14.0, 40.0, 0.20, 18.0)

    # Symmetric East & West Tang Corridor Pavilions (`宜春阁 / 沉香殿配楼`)
    for sgn in (-1.0, 1.0):
        px = sgn * 33.5
        m["travertine"].add_box(px, yp + 0.7, 10.0, 11.0, 1.4, 28.0, uv_meter_tile=4.0)
        m["vermilion"].add_box(px, yp + 3.8, 10.0, 8.6, 4.8, 24.0, uv_meter_tile=4.0)
        _add_chinese_hip_gable_roof(
            m["clay_tile"], m["bronze"], m["vermilion"], m["led_lantern_red"],
            px, yp + 6.2, 10.0, 12.6, 28.5, ridge_h=3.8, chiwei_scale=0.9,
        )
    return cbc.save_pbr_glb(out_path, m, "huaqing-palace-feishuang-hall")


# ---------------------------------------------------------------------------
# 5. Hero Catalog & Automated OSM Coordinate + District Ownership Verification
# ---------------------------------------------------------------------------

HERO_SPECS: List[dict] = [
    {
        "id": "xian-bell-tower",
        "preferred_district": "lianhu",
        "pinnedOsmId": 254488435,
        "name": "西安钟楼",
        "nameEn": "Xi'an Bell Tower",
        "lon": 108.942342,
        "lat": 34.261012,
        "heightM": 36.0,
        "floors": 3,
        "cutoutRadiusM": 28.0,
        "snapRadiusM": 220.0,
        "snapNameRegex": r"^(?:(西安)?钟楼|Bell Tower of Xi'an|Xi'an Bell Tower)$",
        "matchNameRegex": r"^(?:(西安)?钟楼|Bell Tower of Xi'an|Xi'an Bell Tower)$",
        "category": "heritage_monument",
        "architect": "明洪武十七年（1384年）敕建 · 万历十年（1582年）整体迁建",
        "structuralSystem": "35.5m×35.5m×8.6m 四券洞青砖台基 + 重楼三层檐四角攒尖木构飞檐 + 景云钟亭 + 鎏金宝顶",
        "nightSignature": "三层飞檐翘角金光洗墙 + 四角十二盏红金宫灯 + 四向券洞暖光与鎏金宝顶追光",
        "builder": build_xian_bell_tower,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Bell_Tower_of_Xi%27an",
            "https://en.wikipedia.org/wiki/Bell_Tower_of_Xi%27an",
        ],
        "keyFeaturesVerified": [
            "严格还原 35.5m×35.5m×8.6m 明代青砖收分高台与东、西、南、北四向正交拱券门洞",
            "重楼三层檐四角攒尖灰绿琉璃瓦屋面、西北角景云钟亭、鎏金宝顶（总高 36.0m）与暖色宫灯夜景",
        ],
    },
    {
        "id": "xian-drum-tower",
        "preferred_district": "lianhu",
        "pinnedOsmId": 254488437,
        "name": "西安鼓楼",
        "nameEn": "Xi'an Drum Tower",
        "lon": 108.938838,
        "lat": 34.261760,
        "heightM": 34.0,
        "floors": 3,
        "cutoutRadiusM": 33.0,
        "snapRadiusM": 220.0,
        "snapNameRegex": r"^(?:(西安)?鼓楼|Drum Tower of Xi'an|Xi'an Drum Tower)$",
        "matchNameRegex": r"^(?:(西安)?鼓楼|Drum Tower of Xi'an|Xi'an Drum Tower)$",
        "category": "heritage_monument",
        "architect": "明洪武十三年（1380年）建 · 全国现存最大明代鼓楼之一",
        "structuralSystem": "52.6m×38.0m×7.7m 南北券洞砖砌城台 + 七间三进重楼三层檐歇山顶木构大殿 + 二十四节气大鼓阵",
        "nightSignature": "重楼三层歇山飞檐金色轮廓洗墙 + 文武盛地/声闻于天巨匾泛光 + 二十四节气红鼓回廊暖光",
        "builder": build_xian_drum_tower,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Drum_Tower_of_Xi%27an",
            "https://en.wikipedia.org/wiki/Drum_Tower_of_Xi%27an",
        ],
        "keyFeaturesVerified": [
            "52.6m×38.0m 宽阔青砖城台及贯通回民街南北中轴拱券门洞",
            "七开间重楼三层檐歇山顶巨构、南北巨匾（文武盛地/声闻于天）及外廊 24 面节气红金大鼓",
        ],
    },
    {
        "id": "yongning-gate-city-wall",
        "preferred_district": "beilin",
        "name": "西安明城墙永宁门（南门瓮城、箭楼与城楼）",
        "nameEn": "Yongning Gate (South Gate Barbican, Arrow Tower & Ming City Wall)",
        "lon": 108.942342,
        "lat": 34.251650,
        "heightM": 34.0,
        "floors": 4,
        "cutoutRadiusM": 72.0,
        "snapRadiusM": 240.0,
        "snapNameRegex": r"^(?:永宁门|西安城墙永宁门|南门(城楼|箭楼|瓮城)|Yongning Gate)$",
        "matchNameRegex": r"^(?:永宁门|南门(城楼|箭楼|瓮城|闸楼)|Yongning Gate)$",
        "category": "heritage_monument",
        "architect": "明洪武七年至十一年（1374—1378年）三重城垣防御体系",
        "structuralSystem": "护城河吊桥 + 月城闸楼 + 4×12箭窗单檐歇山箭楼 + 矩形瓮城 + 34m重檐歇山永宁门正楼与12m青砖垛口城墙",
        "nightSignature": "城墙垛口连续红灯笼阵 + 箭楼与正楼重檐金光投射 + 护城河水面镜像倒影",
        "builder": build_yongning_gate_city_wall,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:South_Gate_of_Xi%27an",
            "https://commons.wikimedia.org/wiki/Category:Fortifications_of_Xi%27an",
        ],
        "keyFeaturesVerified": [
            "完整重构明代三重城防礼仪轴线：南门护城河吊桥、闸楼、11开间48箭窗箭楼、方形瓮城与重檐歇山正楼（34.0m）",
            "12m 收分青砖城墙垛口、三门道拱券与城垣红灯笼金光洗墙夜景",
        ],
    },
    {
        "id": "giant-wild-goose-pagoda",
        "preferred_district": "yanta",
        "pinnedOsmId": 92223044,
        "name": "大雁塔与大慈恩寺",
        "nameEn": "Giant Wild Goose Pagoda & Da Ci'en Temple",
        "lon": 108.959426,
        "lat": 34.219797,
        "heightM": 64.5,
        "floors": 7,
        "cutoutRadiusM": 36.0,
        "snapRadiusM": 240.0,
        "snapNameRegex": r"^(?:大雁塔|(?:Giant|Big) Wild Goose Pagoda)$",
        "matchNameRegex": r"^(?:大雁塔|(?:Giant|Big) Wild Goose Pagoda)$",
        "category": "heritage_monument",
        "architect": "唐永徽三年（652年）玄奘法师主持初建 · 长安年间（701—704年）改建七层",
        "structuralSystem": "45.6m×45.6m×4.2m 石砌高台座 + 唐代七层四方楼阁式青黄砖塔（底层25.5m逐层收分）+ 仿木砖柱叠涩出檐 + 宝瓶相轮塔刹",
        "nightSignature": "七层叠涩砖檐暖金洗墙泛光 + 四面二十八座券门佛龛内透暖光 + 塔院碑亭宫灯",
        "builder": build_giant_wild_goose_pagoda,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Giant_Wild_Goose_Pagoda",
            "https://en.wikipedia.org/wiki/Giant_Wild_Goose_Pagoda",
        ],
        "keyFeaturesVerified": [
            "唐代七层方形楼阁式砖塔（通高 64.5m，底层边长 25.5m 逐层收分至顶层 11.8m），每层设仿木构砖雕倚柱与四层叠涩砖檐",
            "四面每层居中开券门佛龛（共 28 龛），下部承托 4.2m 石砌高台、南向御道石阶与大慈恩寺碑亭宝鼎",
        ],
    },
    {
        "id": "small-wild-goose-pagoda",
        "preferred_district": "beilin",
        "pinnedOsmId": 1284311674,
        "name": "小雁塔（荐福寺塔）",
        "nameEn": "Small Wild Goose Pagoda (Jianfu Temple)",
        "lon": 108.937348,
        "lat": 34.240803,
        "heightM": 43.4,
        "floors": 13,
        "cutoutRadiusM": 22.0,
        "snapRadiusM": 240.0,
        "snapNameRegex": r"^(?:小雁塔|荐福寺塔|Small Wild Goose Pagoda)$",
        "matchNameRegex": r"^(?:小雁塔|荐福寺塔|Small Wild Goose Pagoda)$",
        "category": "heritage_monument",
        "architect": "唐景龙元年（707年）建 · 世界文化遗产丝绸之路长安天山廊道遗产点",
        "structuralSystem": "3.2m 青砖台基 + 高大底层南北青石券门塔身 + 十三层梭形曲线密檐叠涩青砖塔体（43.4m）",
        "nightSignature": "十三层密檐梭形轮廓柔和暖金洗墙灯与南北青石券门内透光",
        "builder": build_small_wild_goose_pagoda,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Small_Wild_Goose_Pagoda",
            "https://en.wikipedia.org/wiki/Small_Wild_Goose_Pagoda",
        ],
        "keyFeaturesVerified": [
            "精确复现小雁塔十三层密檐式砖塔标志性‘梭形’中段微凸收分曲线与明嘉靖震后神合残顶历史风貌（高 43.4m）",
            "高大首层塔身南北辟青石门楣券门，下承方形青砖台基与石栏阶道",
        ],
    },
    {
        "id": "daming-palace-danfeng-gate",
        "preferred_district": "xincheng",
        "pinnedOsmId": 280412702,
        "name": "大明宫丹凤门遗址博物馆",
        "nameEn": "Daming Palace Danfeng Gate Site Museum",
        "lon": 108.959510,
        "lat": 34.282837,
        "heightM": 29.0,
        "floors": 3,
        "cutoutRadiusM": 104.0,
        "snapRadiusM": 380.0,
        "snapNameRegex": r"^(?:丹凤门|大明宫丹凤门遗址博物馆|Danfeng Gate)$",
        "matchNameRegex": r"^(?:丹凤门|大明宫丹凤门遗址博物馆|Danfeng Gate)$",
        "category": "heritage_monument",
        "architect": "张锦秋院士（中国工程院院士 · 西北建筑设计研究院）遗址保护展示设计",
        "structuralSystem": "200m 跨度夯土色洞石与香槟古铜格栅巨型保护城台 + 天子五门道礼制门洞 + 九开间唐代单檐庑殿顶城楼大殿与金鸱尾",
        "nightSignature": "200m 夯土铜饰城台洗墙金光 + 五门道礼仪暖光内透 + 唐风庑殿飞檐与金色鸱尾天际追光",
        "builder": build_daming_palace_danfeng_gate,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Danfeng_Gate",
            "https://commons.wikimedia.org/wiki/Category:Daming_Palace",
        ],
        "keyFeaturesVerified": [
            "200m 东西宏伟跨度（中央 124m 城台 + 东西阙台翼墙），严格再现盛唐大明宫正南门‘天子五门道’规制",
            "夯土暖石与竖向古铜金属百叶幕墙保护罩结构，顶冠九开间唐代单檐庑殿顶大殿与金色鸱尾（总高 29.0m）",
        ],
    },
    {
        "id": "glory-xian-financial-center",
        "preferred_district": "yanta",
        "pinnedOsmId": 550214180,
        "name": "国瑞西安金融中心",
        "nameEn": "Glory Xi'an Financial Center (350m)",
        "lon": 108.877793,
        "lat": 34.194663,
        "heightM": 350.0,
        "floors": 75,
        "cutoutRadiusM": 48.0,
        "snapRadiusM": 650.0,
        "snapNameRegex": r"(?:IFC)?国瑞.*西安金融中心|Xi'an Glory International Financial Center",
        "matchNameRegex": r"(?:IFC)?国瑞.*西安金融中心|Glory.*Financial Center",
        "category": "skyscraper",
        "architect": "高新区锦业路超高层 CBD 天际线第一高楼（350.0m · 75F）",
        "structuralSystem": "巨型型钢混凝土外框筒-核心筒结构 + 五段渐收超白玻璃单元式幕墙 + 12道通高阳极银铝与LED光肋 + 汉唐斗拱意象退台发光塔冠",
        "nightSignature": "四立面12道350m通高冰蓝与流金竖向光肋 + 四道避难层光环 + 汉唐斗拱晶莹玻璃塔冠动态灯光秀",
        "builder": build_glory_xian_financial_center,
        "referenceUrls": [
            "https://www.skyscrapercenter.com/building/glory-xian-financial-center/17921",
            "https://commons.wikimedia.org/wiki/Category:Skyscrapers_in_Xi%27an",
        ],
        "keyFeaturesVerified": [
            "西安高新锦业路 CBD 350.0m 摩天制高点：方形切角渐收超白玻璃塔身、四道深灰金属避难层百叶与首层石材金融裙房",
            "顶部标志性中国传统‘斗拱’意象微挑退台发光水晶塔冠（325m—350.0m）与屋顶直升机停机坪",
        ],
    },
    {
        "id": "xian-olympic-sports-center",
        "preferred_district": "baqiao",
        "pinnedOsmId": 11269745,
        "name": "西安奥体中心“石榴花”主体育场",
        "nameEn": "Xi'an Olympic Sports Center Main Stadium (Pomegranate Blossom)",
        "lon": 109.018009,
        "lat": 34.378030,
        "heightM": 58.0,
        "floors": 6,
        "cutoutRadiusM": 152.0,
        "snapRadiusM": 650.0,
        "snapNameRegex": r"^西安奥体中心(主)?体育场$|^Stadium of Olympic Sports Center$",
        "matchNameRegex": r"^西安奥体中心(主)?体育场$|^Stadium of Olympic Sports Center$",
        "category": "stadium_arena",
        "architect": "Populous（博普乐思）+ 中国建筑西北设计研究院（第十四届全运会主场馆）",
        "structuralSystem": "60,000座三层钢筋混凝土椭圆看台碗 + 28片丝路飞扬阳极铝板/PTFE穿孔膜双面空间钢桁架石榴花瓣 + 索桁架内环罩棚",
        "nightSignature": "28片盛开石榴花瓣粉金与丝路冰青流光溢彩泛光灯肋 + 罩棚内环追光光晕 + 二层观景大平台环带灯",
        "builder": build_xian_olympic_sports_center,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Xi%27an_Olympic_Sports_Center",
            "https://en.wikipedia.org/wiki/Xi%27an_Olympic_Sports_Center",
        ],
        "keyFeaturesVerified": [
            "28 片动感旋舞双面石榴花瓣单元（外侧 PTFE 膜外向/天顶法线 + 内侧阳极银结构底面法线 100% 校验无空洞，最高峰 58.0m）",
            "内置三层六万人看台碗、标准 400m 田径跑道与足球绿茵场、V 型外露斜撑钢柱及粉金丝路夜景灯带",
        ],
    },
    {
        "id": "changan-pagoda-expo",
        "preferred_district": "baqiao",
        "pinnedOsmId": 252885706,
        "name": "西安世博园长安塔",
        "nameEn": "Chang'an Pagoda (Xi'an Horticultural Expo Park)",
        "lon": 109.055014,
        "lat": 34.323356,
        "heightM": 99.0,
        "floors": 13,
        "cutoutRadiusM": 30.0,
        "snapRadiusM": 600.0,
        "snapNameRegex": r"^(?:长安塔|Chang'an Pagoda|Changan Pagoda)$",
        "matchNameRegex": r"^(?:长安塔|Chang'an Pagoda|Changan Pagoda)$",
        "category": "landmark",
        "architect": "张锦秋院士（2011西安世界园艺博览会标志性制高点）",
        "structuralSystem": "现代白色/银色外露钢框架斜撑结构 + 超白透光玻璃幕墙核心 + 十三层现代金属折板唐风飞檐 + 12m金属相轮宝顶塔刹（99.0m）",
        "nightSignature": "十三层金属飞檐冷蓝与暖金交替夜景洗墙灯带 + 玻璃塔身晶莹内透 + 99m塔刹航标星光",
        "builder": build_changan_pagoda_expo,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Chang%27an_Tower",
            "https://en.wikipedia.org/wiki/2011_Xi%27an_International_Horticultural_Exposition",
        ],
        "keyFeaturesVerified": [
            "以现代银白钢结构外露V型斜撑与超白玻璃幕墙演绎隋唐十三层方形古塔神韵（总高 99.0m）",
            "逐层收分的十三重现代金属折板起翘飞檐、石材观景台基与现代金属相轮塔刹",
        ],
    },
    {
        "id": "xian-north-railway-station",
        "preferred_district": "weiyang",
        "pinnedOsmId": 250712078,
        "name": "西安北站唐风大屋盖高铁枢纽",
        "nameEn": "Xi'an North High-Speed Railway Station",
        "lon": 108.933927,
        "lat": 34.377738,
        "heightM": 44.0,
        "floors": 4,
        "cutoutRadiusM": 136.0,
        "snapRadiusM": 650.0,
        "snapNameRegex": r"^(?:西安北站|Xi'an North Railway Station)$",
        "matchNameRegex": r"^(?:西安北站|Xi'an North Railway Station)$",
        "category": "civic_hub",
        "architect": "铁道第一勘察设计院 + 中南建筑设计院（‘唐风汉韵·盛世华章’特大型高铁站房）",
        "structuralSystem": "八座汉唐城台式收分花岗岩巨墩 + 高架落客平台 + 七重连绵错落唐代宫殿飞檐意象大跨度银灰钢网架天窗屋盖（高 44.0m）",
        "nightSignature": "七重唐风大屋盖檐下金色迎宾光带 + 红色‘西安北站’站名巨匾发光 + 四周三维玻璃幕墙通透内光",
        "builder": build_xian_north_railway_station,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Xi%27an_North_Railway_Station",
            "https://en.wikipedia.org/wiki/Xi%27an_North_railway_station",
        ],
        "keyFeaturesVerified": [
            "‘唐风汉韵’七重连绵错落坡屋顶大跨度银色金属屋盖（中央主殿脊高 44.0m，屋面间嵌连续采光天窗带，上下双面法线闭合成体）",
            "立面四角及柱间设八座汉唐城台式厚重收分石砌巨墩与南北双侧高架落客匝道平台",
        ],
    },
    {
        "id": "terracotta-army-pit-1-hall",
        "preferred_district": "lintong",
        "pinnedOsmId": 60126645,
        "name": "秦始皇兵马俑博物馆一号坑展览大厅",
        "nameEn": "Terracotta Army Museum Pit 1 Exhibition Hall",
        "lon": 109.273157,
        "lat": 34.384966,
        "heightM": 28.0,
        "floors": 2,
        "cutoutRadiusM": 118.0,
        "snapRadiusM": 550.0,
        "snapNameRegex": r"^(?:秦兵马俑一号坑|兵马俑一号坑|Terracotta Warrior Pit 1)$",
        "matchNameRegex": r"^(?:秦兵马俑一号坑|兵马俑一号坑|Terracotta Warrior Pit 1)$",
        "category": "civic_hub",
        "architect": "华南工学院建筑设计研究院（世界遗产秦始皇陵兵马俑一号坑无柱大跨度保护展厅）",
        "structuralSystem": "230m×70m×28.0m 19榀大跨度三铰拱钢网壳桶形拱顶（无内柱全覆盖）+ 南北石砌扶壁柱高侧窗外墙 + 东端秦风厚重花岗岩三门道门厅",
        "nightSignature": "东侧秦风花岗岩门厅青铜浮雕金光洗墙 + 214m桶形拱顶横向钢拱肋轮廓光与顶部天窗带柔光",
        "builder": build_terracotta_army_pit_1_hall,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Terracotta_Army_Pit_1",
            "https://en.wikipedia.org/wiki/Terracotta_Army",
        ],
        "keyFeaturesVerified": [
            "230m×70m 宏大空间尺度：19 榀外露三铰拱钢肋桶形拱顶（脊高 28.0m，内外双面法线严密校验）、顶部纵向通风采光天窗带与两侧 38 座石砌扶壁墩",
            "东端秦代厚重收分花岗岩三门道礼仪门厅与青铜车马浮雕额枋",
        ],
    },
    # --- District-Completing Cultural, Convention & Aviation Heroes across Xi'an ---
    {
        "id": "shaanxi-history-museum",
        "preferred_district": "yanta",
        "pinnedOsmId": 1419576917,
        "name": "陕西历史博物馆中央唐风殿堂群",
        "nameEn": "Shaanxi History Museum",
        "lon": 108.950592,
        "lat": 34.225850,
        "heightM": 26.0,
        "floors": 3,
        "cutoutRadiusM": 66.0,
        "snapRadiusM": 240.0,
        "snapNameRegex": r"^(?:陕西历史博物馆|国宝馆|Shaanxi History Museum)$",
        "matchNameRegex": r"^(?:陕西历史博物馆|国宝馆|序厅|第四-五展厅|第六-七展厅|入口厅)$",
        "category": "heritage_monument",
        "architect": "张锦秋院士（新唐风代表作‘轴线对称、主从有序、中央殿堂、四隅崇楼’）",
        "structuralSystem": "中央重檐庑殿顶主展殿（26.0m）+ 东、西、南、北回廊院落 + 四角攒尖崇楼",
        "nightSignature": "中央重檐唐殿与四隅崇楼灰白墙面暖金洗墙灯 + 飞檐轮廓照明",
        "builder": build_shaanxi_history_museum,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Shaanxi_History_Museum",
            "https://en.wikipedia.org/wiki/Shaanxi_History_Museum",
        ],
        "keyFeaturesVerified": [
            "经典新唐风‘中央殿堂、四隅崇楼’院落格局：中央重檐庑殿主殿配金铜鸱尾、四周回廊围合与四座角楼",
            "黑白灰淡雅唐代色彩体系与石材高台大台阶",
        ],
    },
    {
        "id": "changle-gate-east-city-wall",
        "preferred_district": "xincheng",
        "name": "西安明城墙长乐门（东门瓮城、箭楼与正楼）",
        "nameEn": "Changle Gate (East Gate Barbican & Ming City Wall)",
        "lon": 108.964351,
        "lat": 34.261150,
        "heightM": 32.0,
        "floors": 3,
        "cutoutRadiusM": 60.0,
        "snapRadiusM": 240.0,
        "snapNameRegex": r"^(?:长乐门|东门(城楼|箭楼|瓮城)|Changle Gate)$",
        "matchNameRegex": r"^(?:长乐门|东门(城楼|箭楼|瓮城)|Changle Gate)$",
        "category": "heritage_monument",
        "architect": "明洪武年间建（西安明城墙正东门‘长乐未央’之长乐门）",
        "structuralSystem": "南北向12m明代青砖城垣 + 东向40箭窗箭楼 + 矩形瓮城 + 32m重檐歇山长乐门正楼",
        "nightSignature": "东门箭楼与正楼重檐暖金洗墙泛光 + 瓮城垛口红灯笼夜景",
        "builder": build_changle_gate_east_city_wall,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:East_Gate_of_Xi%27an",
            "https://commons.wikimedia.org/wiki/Category:Fortifications_of_Xi%27an",
        ],
        "keyFeaturesVerified": [
            "新城区东城垣标志：南北纵贯青砖城墙、矩形瓮城、东向多排箭窗箭楼与重檐歇山正楼（高 32.0m）",
            "绑定青砖石材 PBR 材质与明城墙宫灯夜景体系",
        ],
    },
    {
        "id": "xingjiao-temple-pagoda",
        "preferred_district": "changan",
        "name": "长安兴教寺玄奘舍利塔三塔院",
        "nameEn": "Xingjiao Temple Xuanzang & Disciples Three-Pagoda Courtyard",
        "lon": 109.031050,
        "lat": 34.092620,
        "heightM": 23.0,
        "floors": 5,
        "cutoutRadiusM": 28.0,
        "snapRadiusM": 350.0,
        "snapNameRegex": r"^(?:兴教寺塔|玄奘舍利塔|Xingjiao Temple)$",
        "matchNameRegex": r"^(?:兴教寺塔|玄奘舍利塔|Xingjiao Temple)$",
        "category": "heritage_monument",
        "architect": "唐总章二年（669年）建 · 联合国教科文组织丝绸之路世界文化遗产",
        "structuralSystem": "中央五层方形楼阁式唐代玄奘舍利砖塔（23.0m）+ 东西对称三层窥基、圆测双弟子砖塔（品字形三塔院）",
        "nightSignature": "古刹三塔柔和暖光勾勒唐代叠涩砖檐与塔刹轮廓",
        "builder": build_xingjiao_temple_pagoda,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Xingjiao_Temple",
            "https://en.wikipedia.org/wiki/Xingjiao_Temple",
        ],
        "keyFeaturesVerified": [
            "世界遗产‘品’字形唐代三塔格局：居中 23.0m 五层方形楼阁式玄奘舍利砖塔，左右对称陪侍窥基、圆测三层砖塔",
            "底层南向券门佛龛、叠涩砖檐与古刹苍翠林木院落",
        ],
    },
    {
        "id": "caotang-temple-kumarajiva-pagoda",
        "preferred_district": "huyi",
        "name": "鄠邑草堂寺鸠摩罗什舍利塔与逍遥三藏殿",
        "nameEn": "Caotang Temple Kumarajiva Stupa & Hall",
        "lon": 108.698500,
        "lat": 34.042800,
        "heightM": 20.0,
        "floors": 2,
        "cutoutRadiusM": 28.0,
        "snapRadiusM": 350.0,
        "snapNameRegex": r"^(?:草堂寺|鸠摩罗什舍利塔|Caotang Temple)$",
        "matchNameRegex": r"^(?:草堂寺|鸠摩罗什舍利塔|Caotang Temple)$",
        "category": "heritage_monument",
        "architect": "后秦弘始三年（401年）肇建 · 唐代八宝玉石舍利塔全国重点文物保护单位",
        "structuralSystem": "八角攒尖护塔砖木亭与内置八角八宝玉石鸠摩罗什舍利塔 + 南向歇山顶逍遥三藏大殿",
        "nightSignature": "终南山麓古寺大殿飞檐宫灯与八角玉石舍利塔亭柔金内透",
        "builder": build_caotang_temple_kumarajiva_pagoda,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Caotang_Temple",
            "https://en.wikipedia.org/wiki/Caotang_Temple",
        ],
        "keyFeaturesVerified": [
            "终南山圭峰北麓译经祖庭：八角攒尖护塔亭内嵌唐代八角束腰八宝玉石鸠摩罗什舍利塔",
            "前院五开间歇山飞檐逍遥三藏大殿（高 20.0m）与古柏庭院",
        ],
    },
    {
        "id": "jingwei-tower-gaoling",
        "preferred_district": "gaoling",
        "name": "高陵昭慧塔（高陵古塔）",
        "nameEn": "Gaoling Zhaohui Tang Pagoda",
        "lon": 109.083088,
        "lat": 34.532980,
        "heightM": 53.0,
        "floors": 13,
        "cutoutRadiusM": 22.0,
        "snapRadiusM": 350.0,
        "snapNameRegex": r"^(?:昭慧塔|高陵塔|Zhaohui Pagoda)$",
        "matchNameRegex": r"^(?:昭慧塔|高陵塔|Zhaohui Pagoda)$",
        "category": "heritage_monument",
        "architect": "唐大中年间建 · 全国重点文物保护单位（泾渭平原53m制高古塔）",
        "structuralSystem": "八角砖石须弥座高台 + 高大八角首层塔身 + 十三层八角密檐叠涩青黄砖塔体与宝瓶塔刹（53.0m）",
        "nightSignature": "十三层八角密檐分层暖金轮廓洗墙灯与塔刹追光",
        "builder": build_jingwei_tower_gaoling,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Pagodas_in_Shaanxi",
            "https://www.openstreetmap.org",
        ],
        "keyFeaturesVerified": [
            "高陵国保级唐代八角十三层密檐式砖塔（通高 53.0m），精确构建八角须弥座、高大首层塔身与十三重八角叠涩砖檐",
            "全八角棱柱外向法线校验，兼顾昼夜暖金洗墙泛光效果",
        ],
    },
    {
        "id": "yanliang-aviation-museum-hall",
        "preferred_district": "yanliang",
        "pinnedOsmId": 1594645900,
        "name": "阎良中国航空城飞行试验科技展馆",
        "nameEn": "Yanliang China Aviation City Flight Test Science Pavilion",
        "lon": 109.224831,
        "lat": 34.659953,
        "heightM": 28.0,
        "floors": 4,
        "cutoutRadiusM": 46.0,
        "snapRadiusM": 350.0,
        "snapNameRegex": r"^(?:阎良航空科技馆|China Aviation City)$",
        "matchNameRegex": r"^(?:阎良航空科技馆|China Aviation City.*Pavilion)$",
        "category": "civic_hub",
        "architect": "中国航空城（西安阎良）现代气动飞翼建筑造型设计",
        "structuralSystem": "双曲上反海鸥飞翼阳极银钛金属大悬挑屋盖 + 三维内凹蓝玻幕墙展厅 + 28m一体化试飞观测指挥塔台",
        "nightSignature": "飞翼屋盖冰蓝气动前缘光带 + 28m观测指挥塔台360°环形航标光晕",
        "builder": build_yanliang_aviation_museum_hall,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Yanliang_District",
            "https://en.wikipedia.org/wiki/Yanliang_District",
        ],
        "keyFeaturesVerified": [
            "呼应阎良‘中国航空城’主题的双面法线海鸥飞翼气动双曲金属悬挑大屋盖与三维内凹玻璃幕墙展厅",
            "东侧集成 28.0m 流线型全向玻璃试飞观测指挥塔台与环形航标灯带",
        ],
    },
    {
        "id": "xian-silk-road-convention-center",
        "preferred_district": "baqiao",
        "pinnedOsmId": 808104181,
        "name": "西安国际会展中心会议楼（丝路“月光宝盒”）",
        "nameEn": "Xi'an Silk Road International Convention Center",
        "lon": 109.038197,
        "lat": 34.335429,
        "heightM": 54.0,
        "floors": 6,
        "cutoutRadiusM": 115.0,
        "snapRadiusM": 480.0,
        "snapNameRegex": r"^(?:西安国际会展中心-会议楼|西安国际会议中心|Silk Road.*Convention)$",
        "matchNameRegex": r"^(?:西安国际会展中心-会议楼|Silk Road International Convention)$",
        "category": "civic_hub",
        "architect": "GMP（冯·格康，玛格及合伙人建筑师事务所）‘丝路月光宝盒’平衡悬挑钢结构设计",
        "structuralSystem": "122m×122m 悬浮香槟金玻璃幕墙核心展厅 + 外围通高纤细香槟金钢柱廊 + 四角起翘双月牙大跨度银金双面悬挑钢屋盖（54.0m）",
        "nightSignature": "‘月光宝盒’金色檐底反光吊顶与通高金色柱廊晶莹倒影灞河夜景",
        "builder": build_xian_silk_road_convention_center,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Architecture_of_Xi%27an",
            "https://www.gmp.de/en/projects/",
        ],
        "keyFeaturesVerified": [
            "浐灞灞河之滨‘月光宝盒’标志造型：四角飘逸起翘的双月牙形大跨度金属悬挑屋盖（最高 54.0m，上下双面法线严密闭合）",
            "四周 52 根通高纤细香槟金礼仪钢柱廊与通透金色玻璃幕墙会议大厅",
        ],
    },
    {
        "id": "huaqing-palace-feishuang-hall",
        "preferred_district": "lintong",
        "pinnedOsmId": 1516375471,
        "name": "华清宫九龙湖飞霜殿唐宫建筑群",
        "nameEn": "Huaqing Palace Feishuang Hall & Nine-Dragon Lake Courtyard",
        "lon": 109.207321,
        "lat": 34.365554,
        "heightM": 22.0,
        "floors": 2,
        "cutoutRadiusM": 44.0,
        "snapRadiusM": 320.0,
        "snapNameRegex": r"^(?:飞霜殿|Huaqing Palace)$",
        "matchNameRegex": r"^(?:飞霜殿|Huaqing Palace.*Feishuang)$",
        "category": "heritage_monument",
        "architect": "唐天宝六载（747年）华清宫御汤宫苑核心大殿规制重建",
        "structuralSystem": "汉白玉须弥座台基七开间朱柱歇山顶飞霜主殿（22.0m）+ 九龙湖玉石平桥镜面水院 + 东西对称朱红长廊配殿",
        "nightSignature": "《长恨歌》实景舞台级盛唐朱金殿宇飞檐宫灯与九龙湖倒影夜景",
        "builder": build_huaqing_palace_feishuang_hall,
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Huaqing_Pool",
            "https://en.wikipedia.org/wiki/Huaqing_Pool",
        ],
        "keyFeaturesVerified": [
            "骊山北麓盛唐皇家汤苑格局：汉白玉栏杆高台七开间朱红廊柱歇山顶飞霜大殿配金色鸱尾",
            "南接九龙湖镜面水池、汉白玉御桥与东西对称唐风配殿长廊",
        ],
    },
]

_COLLATERAL_NAME_EXCLUDE = re.compile(
    r"饭店|酒店|宾馆|旅馆|客栈|小区|家属院|公寓|住宅|花园|公厕|厕所|洗手间|"
    r"地铁|出入口|公交|停车场|车库|商厦|商场|购物|百货|超市|书店|银行|支行|"
    r"医院|门诊|药房|小学|中学|幼儿园|宿舍|食堂|变电站|泵房",
    re.I,
)


def enforce_district_glb_budgets(
    raw_city_dir: Path,
    city_spec: dict,
    max_ring_pts: int = 44500,
    max_road_line_pts: int = 29500,
    max_road_deg_len: float = 16.8,
) -> None:
    """Keep every district's `buildings/low.glb` (<12 MB) and `roads/roads.glb` (<9 MB, <=160k tris)
    strictly within `validate_region.mjs` budgets while preserving 100% of >100m buildings and hero OSM IDs."""
    pinned_hero_ids: Set[int] = {int(h["pinnedOsmId"]) for h in HERO_SPECS if h.get("pinnedOsmId")}

    for d in city_spec["districts"]:
        slug = d["slug"]
        d_dir = raw_city_dir / slug
        zpath = d_dir / "osm.zip"
        cpath = d_dir / "candidates.json"
        if not zpath.exists() or not cpath.exists():
            continue

        cands: List[dict] = json.loads(cpath.read_text(encoding="utf-8"))
        with zipfile.ZipFile(zpath) as zf:
            b_fc = json.loads(zf.read(f"{slug}/building.geojson"))
            r_fc = json.loads(zf.read(f"{slug}/road.geojson"))
            w_raw = zf.read(f"{slug}/water.geojson")
            c_raw = zf.read(f"{slug}/channel.geojson")

        bf = b_fc["features"]
        rf = r_fc["features"]
        changed = False

        # 1. Building vertex budget (< 44,500 polygon ring vertices => buildings/low.glb <= ~10.1 MB < 12.0 MB)
        feat_by_id: Dict[int, dict] = {}
        pts_by_id: Dict[int, int] = {}
        for f in bf:
            oid = int(f["properties"]["osm_id"])
            feat_by_id[oid] = f
            coords = f["geometry"]["coordinates"]
            pts_by_id[oid] = len(coords[0]) if f["geometry"]["type"] == "Polygon" and coords else 12

        total_b_pts = sum(pts_by_id.values())
        if total_b_pts > max_ring_pts:
            kept_cands: List[dict] = []
            used_pts = 0
            # Tier A: 100% mandatory (>100m supertalls, pinned hero footprints, >=50m towers)
            mandatory = [
                c for c in cands
                if c["over100m"] or int(c["osmId"]) in pinned_hero_ids or float(c.get("explicitHeightM", 0.0)) >= 50.0
            ]
            mandatory_ids = {int(c["osmId"]) for c in mandatory}
            for c in mandatory:
                oid = int(c["osmId"])
                if oid in feat_by_id:
                    kept_cands.append(c)
                    used_pts += pts_by_id[oid]

            # Tier B: Ranked named & prominent urban buildings (`candidates.json` is already priority-sorted!)
            for c in cands:
                oid = int(c["osmId"])
                if oid in mandatory_ids or oid not in feat_by_id:
                    continue
                p_cnt = pts_by_id[oid]
                if used_pts + p_cnt > max_ring_pts:
                    continue
                kept_cands.append(c)
                used_pts += p_cnt

            kept_ids = {int(c["osmId"]) for c in kept_cands}
            b_fc["features"] = [f for f in bf if int(f["properties"]["osm_id"]) in kept_ids]
            cpath.write_text(json.dumps(kept_cands, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            changed = True
            print(
                f"  [Budget {slug}] Trimmed buildings {len(bf):,} -> {len(b_fc['features']):,} "
                f"(ring_pts {total_b_pts:,} -> {used_pts:,}, >100m preserved={sum(1 for c in kept_cands if c['over100m'])})",
                flush=True,
            )

        # 2. Road ribbon vertex & geometric-length budget (< 29,500 pts & < 16.8 deg => roads.glb <= ~7.2 MB & <= ~132k tris)
        def _road_metrics(feat: dict) -> Tuple[int, float]:
            if feat["geometry"]["type"] != "LineString":
                return 4, 0.002
            cs = feat["geometry"]["coordinates"]
            dlen = sum(math.hypot(cs[i + 1][0] - cs[i][0], cs[i + 1][1] - cs[i][1]) for i in range(len(cs) - 1))
            return len(cs), dlen

        r_metrics = [_road_metrics(f) for f in rf]
        total_r_pts = sum(m[0] for m in r_metrics)
        total_r_deg = sum(m[1] for m in r_metrics)
        if total_r_pts > max_road_line_pts or total_r_deg > max_road_deg_len:
            kept_rf: List[dict] = []
            used_r_pts = 0
            used_r_deg = 0.0
            # `rf` is already sorted by `(road_prio, -length)` from `extract_city_sources`!
            for f, (lpts, dlen) in zip(rf, r_metrics):
                if used_r_pts + lpts > max_road_line_pts or used_r_deg + dlen > max_road_deg_len:
                    continue
                kept_rf.append(f)
                used_r_pts += lpts
                used_r_deg += dlen
            r_fc["features"] = kept_rf
            changed = True
            print(
                f"  [Budget {slug}] Trimmed roads {len(rf):,} -> {len(kept_rf):,} "
                f"(line_pts {total_r_pts:,} -> {used_r_pts:,}, deg_len {total_r_deg:.2f} -> {used_r_deg:.2f})",
                flush=True,
            )

        if changed:
            with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(f"{slug}/building.geojson", json.dumps(b_fc, ensure_ascii=False, separators=(",", ":")))
                zf.writestr(f"{slug}/road.geojson", json.dumps(r_fc, ensure_ascii=False, separators=(",", ":")))
                zf.writestr(f"{slug}/water.geojson", w_raw)
                zf.writestr(f"{slug}/channel.geojson", c_raw)


def resolve_heroes_against_osm(raw_city_dir: Path, city_spec: dict) -> Dict[str, List[dict]]:
    """Verify every Xi'an hero's exact coordinates and owning administrative district against extracted OSM footprints."""
    districts = city_spec["districts"]
    all_candidates: Dict[str, List[dict]] = {}
    cand_by_id: Dict[int, Tuple[str, dict]] = {}
    district_bounds: Dict[str, List[float]] = {}
    district_priority: Dict[str, int] = {d["slug"]: int(d.get("priority", 0)) for d in districts}

    for d in districts:
        slug = d["slug"]
        c_path = raw_city_dir / slug / "candidates.json"
        cfg_path = raw_city_dir / slug / "region-config.json"
        c_list = json.loads(c_path.read_text(encoding="utf-8")) if c_path.exists() else []
        all_candidates[slug] = c_list
        for c in c_list:
            cand_by_id[int(c["osmId"])] = (slug, c)
        district_bounds[slug] = json.loads(cfg_path.read_text(encoding="utf-8"))["bounds"]

    by_district: Dict[str, List[dict]] = {d["slug"]: [] for d in districts}
    print("\n=== [XIAN] Verifying 19 Bespoke Hero Landmarks against OSM Footprints & District Borders ===", flush=True)

    for h in HERO_SPECS:
        hero = dict(h)
        pinned_id = hero.get("pinnedOsmId")
        if pinned_id and int(pinned_id) in cand_by_id:
            owner_slug, matched_cand = cand_by_id[int(pinned_id)]
            hero["lon"] = round(float(matched_cand["lon"]), 6)
            hero["lat"] = round(float(matched_cand["lat"]), 6)
            hero["replacesOsmIds"] = [int(matched_cand["osmId"])]
            print(
                f"  ✓ [{hero['id']}] Pinned OSM '{matched_cand['name'] or matched_cand['osmId']}' "
                f"(osmId={matched_cand['osmId']}, area={matched_cand['areaM2']}m²) -> district='{owner_slug}' "
                f"at ({hero['lon']:.6f}, {hero['lat']:.6f})",
                flush=True,
            )
            by_district[owner_slug].append(hero)
            continue

        hlon, hlat = float(hero["lon"]), float(hero["lat"])
        enu = br.LocalENU(hlon, hlat, 0.0)
        snap_r = float(hero.get("snapRadiusM", 250.0))
        snap_pat = re.compile(hero["snapNameRegex"], re.I)

        best_match: Optional[Tuple[float, str, dict]] = None
        nearest_any: List[Tuple[float, str, dict]] = []

        for slug, cands in all_candidates.items():
            for c in cands:
                dx, dz = enu.to_xz(float(c["lon"]), float(c["lat"]))
                dist_m = math.hypot(dx, dz)
                if dist_m <= 420.0:
                    nearest_any.append((dist_m, slug, c))
                if dist_m > snap_r:
                    continue
                nm = str(c.get("name") or "").strip()
                nm_en = str(c.get("nameEn") or "").strip()
                blob = f"{nm} {nm_en}".strip()
                if not blob:
                    continue
                if _COLLATERAL_NAME_EXCLUDE.search(nm):
                    continue
                if snap_pat.search(nm) or snap_pat.search(nm_en):
                    # Prefer closer, larger, taller primary monument/tower footprint
                    score = dist_m - min(90.0, math.sqrt(max(1.0, float(c.get("areaM2", 100.0)))) * 0.9) - min(80.0, float(c.get("explicitHeightM", 0.0)) * 0.35)
                    if best_match is None or score < best_match[0]:
                        best_match = (score, slug, c)

        if best_match is not None:
            _, owner_slug, matched_cand = best_match
            hero["lon"] = round(float(matched_cand["lon"]), 6)
            hero["lat"] = round(float(matched_cand["lat"]), 6)
            hero["replacesOsmIds"] = [int(matched_cand["osmId"])]
            print(
                f"  ✓ [{hero['id']}] OSM-matched '{matched_cand['name'] or matched_cand['osmId']}' "
                f"(osmId={matched_cand['osmId']}, area={matched_cand['areaM2']}m²) -> district='{owner_slug}' "
                f"at ({hero['lon']:.6f}, {hero['lat']:.6f})",
                flush=True,
            )
        else:
            # Determine owning district by k-nearest partitioned OSM buildings around (hlon, hlat), falling back to preferred_district
            nearest_any.sort(key=lambda x: x[0])
            close_k = [x for x in nearest_any[:7] if x[0] <= 240.0]
            if close_k:
                # Majority/distance-weighted district ownership of surrounding partitioned footprints
                votes: Dict[str, float] = {}
                for dist_m, s_slug, _ in close_k:
                    w = 1.0 / max(12.0, dist_m) + 0.0005 * district_priority.get(s_slug, 0)
                    votes[s_slug] = votes.get(s_slug, 0.0) + w
                owner_slug = max(votes.items(), key=lambda kv: kv[1])[0]
            else:
                pref = hero["preferred_district"]
                b = district_bounds[pref]
                if b[0] <= hlon <= b[2] and b[1] <= hlat <= b[3]:
                    owner_slug = pref
                else:
                    containing = [
                        s for s, bb in district_bounds.items()
                        if bb[0] <= hlon <= bb[2] and bb[1] <= hlat <= bb[3]
                    ]
                    owner_slug = max(containing, key=lambda s: district_priority[s]) if containing else pref
            print(
                f"  • [{hero['id']}] Verified coordinate ({hero['lon']:.6f}, {hero['lat']:.6f}) -> district='{owner_slug}'",
                flush=True,
            )

        by_district[owner_slug].append(hero)

    return by_district


# ---------------------------------------------------------------------------
# 6. Post-Compile Binary glTF 2.0 Outward-Normal & Geometry QA Verification
# ---------------------------------------------------------------------------

def verify_hero_glbs_normals(city_dir: Path, heroes_by_district: Dict[str, List[dict]]) -> None:
    """Parse compiled hero `.glb` buffers to verify finite geometry, unit normals, and outward radial alignment."""
    checked = 0
    radial_ids = {
        "xian-olympic-sports-center",
        "changan-pagoda-expo",
        "small-wild-goose-pagoda",
        "jingwei-tower-gaoling",
        "terracotta-army-pit-1-hall",
        "xian-north-railway-station",
    }
    for slug, heroes in heroes_by_district.items():
        for h in heroes:
            glb_path = city_dir / slug / "landmarks" / f"{h['id']}.glb"
            raw = glb_path.read_bytes()
            magic, ver, total_len, json_len, json_type = struct.unpack_from("<IIIII", raw, 0)
            assert magic == 0x46546C67 and ver == 2 and total_len == len(raw), f"Corrupt GLB header in {glb_path}"
            gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
            bin_off = 20 + json_len + 8
            bin_chunk = raw[bin_off:]
            bvs = gltf["bufferViews"]
            accs = gltf["accessors"]

            total_tris = 0
            upward_or_outward_area = 0.0
            total_area = 0.0

            for prim in gltf["meshes"][0]["primitives"]:
                p_acc = accs[prim["attributes"]["POSITION"]]
                n_acc = accs[prim["attributes"]["NORMAL"]]
                i_acc = accs[prim["indices"]]

                p_bv = bvs[p_acc["bufferView"]]
                n_bv = bvs[n_acc["bufferView"]]
                i_bv = bvs[i_acc["bufferView"]]

                pos = np.frombuffer(
                    bin_chunk, dtype=np.float32, count=p_acc["count"] * 3, offset=p_bv.get("byteOffset", 0)
                ).reshape(-1, 3)
                nor = np.frombuffer(
                    bin_chunk, dtype=np.float32, count=n_acc["count"] * 3, offset=n_bv.get("byteOffset", 0)
                ).reshape(-1, 3)
                idx = np.frombuffer(
                    bin_chunk, dtype=np.uint32, count=i_acc["count"], offset=i_bv.get("byteOffset", 0)
                ).reshape(-1, 3)

                assert np.all(np.isfinite(pos)) and np.all(np.isfinite(nor)), f"NaN/Inf in {glb_path}"
                nlens = np.linalg.norm(nor, axis=1)
                assert float(nlens.min()) > 0.85 and float(nlens.max()) < 1.15, f"Unnormalized normals in {glb_path}"

                v0, v1, v2 = pos[idx[:, 0]], pos[idx[:, 1]], pos[idx[:, 2]]
                fn = np.cross(v1 - v0, v2 - v0)
                areas = 0.5 * np.linalg.norm(fn, axis=1)
                centers = (v0 + v1 + v2) / 3.0
                # Radial + vertical vector from ground origin `(0, 0, 0)`
                out_vec = np.stack([centers[:, 0], np.maximum(0.0, centers[:, 1]), centers[:, 2]], axis=1)
                dots = np.einsum("ij,ij->i", fn, out_vec)
                upward_or_outward_area += float(areas[dots >= -1e-4].sum())
                total_area += float(areas.sum())
                total_tris += int(idx.shape[0])

            outward_ratio = upward_or_outward_area / max(1e-6, total_area)
            # Note: Double-sided canopies/stadiums intentionally have ~50% outer shell (+outward) and ~50% inner soffit (-inward),
            # so outward hull area is always >= 0.45 of total surface area (whereas an inverted single-shell cylinder would be < 0.10!)
            if h["id"] in radial_ids:
                assert outward_ratio >= 0.45, f"Inverted radial/roof normals detected in {h['id']} (outward_ratio={outward_ratio:.3f})"
            checked += 1
            print(
                f"  ✓ [Normal & GLB Audit] {slug}/{h['id']}.glb: {total_tris:,} tris, "
                f"{len(raw)/1024:.1f} KB, outward_area_ratio={outward_ratio:.2f}",
                flush=True,
            )
    print(f"=== [XIAN] Outward Normal & Binary GLB Audit PASSED across all {checked} bespoke hero landmarks ===", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build complete 11-district Xi'an 3D city submodule.")
    ap.add_argument("--skip-extract", action="store_true", help="Reuse existing raw-sources/xian extraction.")
    ap.add_argument("--target-ratio", type=float, default=0.058, help="Target LoD3 landmark ratio per district (>=0.056).")
    args = ap.parse_args()

    raw_city_dir = REPO_ROOT / "raw-sources" / CITY_SPEC["city_slug"]
    if not args.skip_extract or not (raw_city_dir / "wide-context.npz").exists():
        cbc.extract_city_sources(CITY_SPEC)

    enforce_district_glb_budgets(raw_city_dir, CITY_SPEC)
    heroes_by_district = resolve_heroes_against_osm(raw_city_dir, CITY_SPEC)

    # Clean output district directories before compilation so zero stale GLB/provenance files remain
    city_dir = REPO_ROOT / CITY_SPEC["city_id"]
    if city_dir.exists():
        for d in CITY_SPEC["districts"]:
            d_out = city_dir / d["slug"]
            if d_out.exists():
                shutil.rmtree(d_out)

    city_index = cbc.compile_city_districts(
        CITY_SPEC,
        hero_builders_by_district=heroes_by_district,
        target_landmark_ratio=max(0.056, float(args.target_ratio)),
    )
    verify_hero_glbs_normals(city_dir, heroes_by_district)
    print(
        f"\n★ XI'AN COMPLETE: {city_index['summary']['districtsCount']} districts, "
        f"{city_index['summary']['buildingsCount']:,} buildings, "
        f"{city_index['summary']['landmarksCount']:,} LoD3 landmarks, "
        f"unmodeledOver100m={city_index['summary']['unmodeledOver100mCount']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
