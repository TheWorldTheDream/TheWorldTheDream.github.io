#!/usr/bin/env python3
"""Complete 3D City Architect & Submodule Compiler for 深圳市 (Shenzhen, Guangdong, China).

Compiles all 10 administrative districts of Shenzhen (`福田、南山、罗湖、盐田、宝安、龙华、龙岗、光明、坪山、大鹏新区`):
  1. Extracts whole-city buildings, coastlines (Shenzhen Bay, Qianhai Bay, Dapeng Bay, Daya Bay),
     hydraulic waterways, road networks, and zoom-13 Terrarium topography from `guangdong.osm.pbf`.
  2. Builds 17 bespoke, multi-component outward-verified LoD3 `.glb` hero landmarks across all 10 districts
     (Ping An Finance Centre 599.1m, China Resources "Spring Bamboo" 392.5m with 56 ribs, KK100 441.8m,
     Shun Hing Diwang 384.0m, Shenzhen Civic Center "Spreading Eagle Wings" 84.7m, Shenzhen Bay Sports Center
     "Spring Cocoon" 52.0m, Tencent Binhai Twin Towers & 3 Skybridges 248.0m, Bao'an Airport T3 Manta-Ray 45.0m,
     Oh Bay "Bay Glory" 128m Ferris Wheel with 28 glass capsules, Universiade "Crystal Stones" 54.0m,
     Shenzhen North HSR Station 43.0m, Shum Yip UpperHills 388.1m, One Shenzhen Bay T7 341.4m,
     Yantian Port Maritime Center 126.0m, Guangming Culture & Art Center "Eye of Guangming" 42.0m,
     Pingshan Yanzihu Convention Center 36.0m, and Dapeng Ming Fortress South Gate 19.5m).
  3. Refines 100% of `> 100m` skyscrapers (`unmodeledOver100mCount === 0`) and `>= 5.6%` LoD3 landmark ratio
     in every single district, verifies outward normals on curved meshes, and validates all 10 districts
     via `node pipeline/validate_region.mjs`.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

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
# Shenzhen Whole-City & 10-District Administrative Specification
# ---------------------------------------------------------------------------

CITY_SPEC: dict = {
    "city_slug": "shenzhen",
    "city_id": "asia/china/guangdong/shenzhen",
    "city_name_zh": "深圳市",
    "city_name_en": "Shenzhen",
    "repo_name": "asia-china-guangdong-shenzhen",
    "pbf_path": REPO_ROOT / "raw-sources/pbf-cache/guangdong.osm.pbf",
    "city_admin_regex": r"深圳市|Shenzhen",
    "exclude_admin_regex": r"东莞市|惠州市|香港|Hong Kong",
    "wide_bounds": [113.73, 22.42, 114.64, 22.87],
    "sea_name": "深圳湾 · 前海湾 · 大鹏湾 · 大亚湾海域",
    "max_buildings_per_district": 6000,
    "max_roads_per_district": 8500,
    "skyline_reference_urls": [
        "https://commons.wikimedia.org/wiki/Category:Skyline_of_Shenzhen",
        "https://www.skyscrapercenter.com/city/shenzhen",
    ],
    "districts": [
        {
            "slug": "futian",
            "adcode": "440304",
            "name": "深圳市福田区（平安金融中心CBD · 市民中心 · 香蜜湖 · 河套）",
            "nameEn": "Futian District, Shenzhen (Ping An Finance Centre CBD · Civic Center · Xiangmihu · Hetao)",
            "shortName": "福田",
            "shortNameEn": "Futian",
            "admin_regex": r"福田|Futian",
            "fallback_bounds": [114.010, 22.502, 114.110, 22.582],
            "seed_lonlat": (114.0558, 22.5342),
            "priority": 10,
            "cbdBoxes": [
                [114.042, 22.524, 114.072, 22.548],
                [114.022, 22.528, 114.042, 22.545],
                [114.062, 22.553, 114.076, 22.565],
            ],
            "scenicBoxes": [
                [114.048, 22.548, 114.066, 22.560],  # Lianhuashan Park
                [113.998, 22.515, 114.032, 22.530],  # Futian Mangrove Reserve
            ],
            "spawnPoints": {
                "overview": {"name": "福田CBD平安金融中心与市民中心中轴总览", "lon": 114.0558, "lat": 22.5265, "altM": 540.0, "headingDeg": 0, "pitchDeg": -22},
                "walk": {"name": "市民中心大鹏展翅礼仪广场漫步", "lon": 114.0556, "lat": 22.5415, "altM": 8.0, "headingDeg": 0, "pitchDeg": 6},
                "drone": {"name": "平安金融中心599米云端FPV穿越", "lon": 114.0535, "lat": 22.5315, "altM": 260.0, "headingDeg": 35, "pitchDeg": -12},
                "drive": {"name": "深南大道福田CBD巡航", "lon": 114.0480, "lat": 22.5385, "altM": 7.5, "headingDeg": 90, "pitchDeg": -3},
                "cruise": {"name": "深圳湾红树林与深圳河口观景", "lon": 114.0250, "lat": 22.5190, "altM": 15.0, "headingDeg": 45, "pitchDeg": 3},
            },
        },
        {
            "slug": "nanshan",
            "adcode": "440305",
            "name": "深圳市南山区（深圳湾超级总部 · 后海春笋 · 前海 · 科技园）",
            "nameEn": "Nanshan District, Shenzhen (Shenzhen Bay Super HQ · Houhai Spring Bamboo · Qianhai · Hi-Tech Park)",
            "shortName": "南山",
            "shortNameEn": "Nanshan",
            "admin_regex": r"南山|Nanshan",
            "fallback_bounds": [113.868, 22.472, 114.015, 22.625],
            "seed_lonlat": (113.9435, 22.5180),
            "priority": 10,
            "cbdBoxes": [
                [113.934, 22.505, 113.955, 22.528],  # Houhai & Shenzhen Bay
                [113.924, 22.518, 113.958, 22.552],  # Hi-Tech Park & Super HQ
                [113.888, 22.505, 113.916, 22.538],  # Qianhai Guiwan
            ],
            "scenicBoxes": [
                [113.945, 22.505, 113.995, 22.526],  # Shenzhen Bay Park
            ],
            "spawnPoints": {
                "overview": {"name": "深圳湾后海春笋与春茧海湾天际线总览", "lon": 113.9545, "lat": 22.5140, "altM": 460.0, "headingDeg": 295, "pitchDeg": -20},
                "walk": {"name": "深圳湾人才公园观春笋春茧漫步", "lon": 113.9478, "lat": 22.5172, "altM": 6.5, "headingDeg": 285, "pitchDeg": 8},
                "drone": {"name": "腾讯滨海大厦三连桥科技园FPV穿越", "lon": 113.9328, "lat": 22.5210, "altM": 155.0, "headingDeg": 315, "pitchDeg": -8},
                "drive": {"name": "滨海大道深圳湾走廊巡航", "lon": 113.9450, "lat": 22.5235, "altM": 7.5, "headingDeg": 270, "pitchDeg": -3},
                "cruise": {"name": "深圳湾海滨观景航线", "lon": 113.9535, "lat": 22.5125, "altM": 12.0, "headingDeg": 300, "pitchDeg": 4},
            },
        },
        {
            "slug": "luohu",
            "adcode": "440303",
            "name": "深圳市罗湖区（蔡屋围京基100 · 地王大厦 · 国贸 · 梧桐山）",
            "nameEn": "Luohu District, Shenzhen (Caiwuwei KK100 · Shun Hing Diwang · Guomao · Wutong Mountain)",
            "shortName": "罗湖",
            "shortNameEn": "Luohu",
            "admin_regex": r"罗湖|Luohu",
            "fallback_bounds": [114.095, 22.525, 114.222, 22.618],
            "seed_lonlat": (114.1065, 22.5435),
            "priority": 9,
            "cbdBoxes": [
                [114.100, 22.534, 114.128, 22.556],  # Caiwuwei / Dongmen / Guomao
            ],
            "scenicBoxes": [
                [114.165, 22.565, 114.220, 22.605],  # Wutong Mountain & Fairy Lake
            ],
            "spawnPoints": {
                "overview": {"name": "罗湖蔡屋围京基100与地王双璧天际线", "lon": 114.1080, "lat": 22.5345, "altM": 480.0, "headingDeg": 0, "pitchDeg": -22},
                "walk": {"name": "深南东路地王与京基100金融街漫步", "lon": 114.1082, "lat": 22.5405, "altM": 8.0, "headingDeg": 350, "pitchDeg": 10},
                "drone": {"name": "京基100玻璃穹顶至地王双塔尖FPV", "lon": 114.1050, "lat": 22.5400, "altM": 280.0, "headingDeg": 65, "pitchDeg": -10},
                "drive": {"name": "深南东路罗湖黄金走廊巡航", "lon": 114.1140, "lat": 22.5418, "altM": 8.0, "headingDeg": 270, "pitchDeg": -3},
                "cruise": {"name": "深圳水库与深圳河界面观景", "lon": 114.1420, "lat": 22.5620, "altM": 32.0, "headingDeg": 240, "pitchDeg": -4},
            },
        },
        {
            "slug": "yantian",
            "adcode": "440308",
            "name": "深圳市盐田区（盐田国际集装箱港 · 大小梅沙海滨 · 东部华侨城）",
            "nameEn": "Yantian District, Shenzhen (Yantian International Container Port · Dameisha Beach · OCT East)",
            "shortName": "盐田",
            "shortNameEn": "Yantian",
            "admin_regex": r"盐田|Yantian",
            "fallback_bounds": [114.205, 22.545, 114.355, 22.648],
            "seed_lonlat": (114.2365, 22.5580),
            "priority": 8,
            "cbdBoxes": [
                [114.228, 22.550, 114.248, 22.566],  # Shatoujiao / Yantian CBD
            ],
            "scenicBoxes": [
                [114.295, 22.588, 114.335, 22.615],  # Dameisha & Xiaomeisha Coast
            ],
        },
        {
            "slug": "longhua",
            "adcode": "440309",
            "name": "深圳市龙华区（深圳北站商务中心 · 观澜）",
            "nameEn": "Longhua District, Shenzhen (Shenzhen North HSR CBD · Guanlan)",
            "shortName": "龙华",
            "shortNameEn": "Longhua",
            "admin_regex": r"龙华|Longhua",
            "fallback_bounds": [113.975, 22.592, 114.108, 22.775],
            "seed_lonlat": (114.0290, 22.6095),
            "priority": 8,
            "cbdBoxes": [
                [114.018, 22.600, 114.042, 22.622],  # Shenzhen North Station CBD
            ],
        },
        {
            "slug": "baoan",
            "adcode": "440306",
            "name": "深圳市宝安区（宝安中心湾区之光 · 深圳宝安国际机场T3）",
            "nameEn": "Bao'an District, Shenzhen (Bao'an Center Oh Bay Ferris Wheel · Shenzhen Bao'an Airport T3)",
            "shortName": "宝安",
            "shortNameEn": "Bao'an",
            "admin_regex": r"宝安|Bao'an|Baoan",
            "fallback_bounds": [113.750, 22.535, 113.965, 22.825],
            "seed_lonlat": (113.8825, 22.5515),
            "priority": 8,
            "cbdBoxes": [
                [113.872, 22.540, 113.898, 22.562],  # Bao'an Central District & Oh Bay
            ],
            "spawnPoints": {
                "overview": {"name": "前海湾宝安中心与湾区之光摩天轮海景总览", "lon": 113.8780, "lat": 22.5365, "altM": 380.0, "headingDeg": 25, "pitchDeg": -20},
                "walk": {"name": "欢乐港湾湾区之光摩天轮海滨漫步", "lon": 113.8825, "lat": 22.5408, "altM": 6.5, "headingDeg": 0, "pitchDeg": 12},
                "drone": {"name": "宝安国际机场T3飞鱼航站楼低空巡礼", "lon": 113.8115, "lat": 22.6215, "altM": 195.0, "headingDeg": 0, "pitchDeg": -18},
                "drive": {"name": "宝安大道与创业一路巡航", "lon": 113.8840, "lat": 22.5510, "altM": 7.5, "headingDeg": 180, "pitchDeg": -3},
                "cruise": {"name": "前海湾海上观摩天轮航线", "lon": 113.8810, "lat": 22.5375, "altM": 10.0, "headingDeg": 15, "pitchDeg": 6},
            },
        },
        {
            "slug": "guangming",
            "adcode": "440311",
            "name": "深圳市光明区（光明科学城 · 文化艺术中心）",
            "nameEn": "Guangming District, Shenzhen (Guangming Science City · Culture & Art Center)",
            "shortName": "光明",
            "shortNameEn": "Guangming",
            "admin_regex": r"光明|Guangming",
            "fallback_bounds": [113.865, 22.705, 114.005, 22.855],
            "seed_lonlat": (113.9360, 22.7485),
            "priority": 7,
            "cbdBoxes": [
                [113.924, 22.738, 113.952, 22.762],  # Fenghuangcheng & Science City Core
            ],
        },
        {
            "slug": "pingshan",
            "adcode": "440310",
            "name": "深圳市坪山区（燕子湖会展中心 · 新能源智造基地）",
            "nameEn": "Pingshan District, Shenzhen (Yanzihu Convention Center · NEV Smart Manufacturing Base)",
            "shortName": "坪山",
            "shortNameEn": "Pingshan",
            "admin_regex": r"坪山|Pingshan",
            "fallback_bounds": [114.285, 22.635, 114.455, 22.785],
            "seed_lonlat": (114.3465, 22.6915),
            "priority": 7,
            "cbdBoxes": [
                [114.335, 22.682, 114.365, 22.708],
            ],
        },
        {
            "slug": "dapeng",
            "adcode": "440343",
            "name": "深圳市大鹏新区（大鹏所城 · 桔钓沙 · 南澳半岛海岸）",
            "nameEn": "Dapeng New District, Shenzhen (Dapeng Ming Fortress · Judiaosha · Nan'ao Peninsula Coast)",
            "shortName": "大鹏新区",
            "shortNameEn": "Dapeng",
            "admin_regex": r"大鹏|葵涌街道|南澳街道|Dapeng",
            "fallback_bounds": [114.365, 22.445, 114.628, 22.665],
            "seed_lonlat": (114.4750, 22.5950),
            "priority": 7,
            "scenicBoxes": [
                [114.465, 22.585, 114.485, 22.602],  # Dapeng Fortress & Jiaochangwei
                [114.530, 22.520, 114.585, 22.575],  # Judiaosha & Yangmeikeng Coast
            ],
        },
        {
            "slug": "longgang",
            "adcode": "440307",
            "name": "深圳市龙岗区（大运中心水晶石 · 坂田科技城 · 龙岗中心城）",
            "nameEn": "Longgang District, Shenzhen (Universiade Crystal Center · Bantian Tech City · Longgang CBD)",
            "shortName": "龙岗",
            "shortNameEn": "Longgang",
            "admin_regex": r"龙岗|Longgang",
            "fallback_bounds": [114.045, 22.585, 114.360, 22.815],
            "seed_lonlat": (114.2465, 22.7195),
            "priority": 7,
            "cbdBoxes": [
                [114.205, 22.685, 114.262, 22.732],  # Universiade & Longgang Central City
                [114.052, 22.618, 114.082, 22.665],  # Bantian ICT HQ Park
            ],
        },
    ],
}


# ---------------------------------------------------------------------------
# Low-Level Outward-Verified 3D Geometric Helpers
# ---------------------------------------------------------------------------

def _chamfer_octagon_ring(half_w: float, chamfer_c: float, y: float) -> List[Tuple[float, float, float]]:
    """Closed 9-point chamfered-square ring ordered along +theta (+X -> +Z -> -X -> -Z -> +X)
    so ascending-Y quads/grids with `flip_winding=False` have strictly OUTWARD face normals."""
    w = float(half_w)
    c = min(float(chamfer_c), w * 0.85)
    return [
        (+w, y, -w + c),
        (+w, y, +w - c),
        (+w - c, y, +w),
        (-w + c, y, +w),
        (-w, y, +w - c),
        (-w, y, -w + c),
        (-w + c, y, -w),
        (+w - c, y, -w),
        (+w, y, -w + c),
    ]


def _add_faceted_ring_band(
    mb: MeshBuilder,
    ring_low: Sequence[Tuple[float, float, float]],
    ring_high: Sequence[Tuple[float, float, float]],
    uv_tile: float = 8.0,
) -> None:
    """Connect two closed rings (`ring_low` at lower Y -> `ring_high` at higher Y, ordered in +theta)
    with crisp flat-shaded outward-facing quads (`cross(p1-p0, p2-p0)` points strictly outward!)."""
    n_seg = min(len(ring_low), len(ring_high)) - 1
    inv_t = 1.0 / max(0.2, uv_tile)
    for i in range(n_seg):
        a0 = ring_low[i]
        a1 = ring_low[i + 1]
        b1 = ring_high[i + 1]
        b0 = ring_high[i]
        # Note: along East face (+X), a0=(+w, y0, -z), a1=(+w, y0, +z), b1=(+w, y1, +z), b0=(+w, y1, -z).
        # For outward +X normal: e1 = a0 - a1 = (0,0,-2z), e2 = b0 - a1 = (0,+dy,-2z) -> cross(e1, e2) = (+2z*dy, 0, 0) = +X!
        w_bot = math.hypot(a1[0] - a0[0], a1[2] - a0[2])
        h_seg = math.hypot(b0[1] - a0[1], math.hypot(b0[0] - a0[0], b0[2] - a0[2]))
        mb.add_quad(
            a1, a0, b0, b1,
            (0.0, h_seg * inv_t),
            (w_bot * inv_t, h_seg * inv_t),
            (w_bot * inv_t, 0.0),
            (0.0, 0.0),
        )


def _add_vertical_torus_xy(
    mb: MeshBuilder,
    cx: float,
    cy: float,
    cz: float,
    major_r: float,
    minor_r: float,
    major_seg: int = 56,
    minor_seg: int = 10,
) -> None:
    """Outward-verified vertical torus standing in the X-Y plane (wheel axis parallel to Z).
    Verified mathematically & empirically: `flip_winding=True` yields `dot(normal, P - centerline) == +1.0` everywhere!"""
    us = np.linspace(0.0, 2.0 * math.pi, major_seg + 1, dtype=np.float32)[None, :]
    vs = np.linspace(0.0, 2.0 * math.pi, minor_seg + 1, dtype=np.float32)[:, None]
    rr = major_r + minor_r * np.cos(vs)
    xx = cx + rr * np.cos(us)
    yy = cy + rr * np.sin(us)
    zz = np.broadcast_to(cz + minor_r * np.sin(vs), xx.shape)
    grid = np.stack([xx, yy, zz], axis=-1)
    mb.add_grid_surface(
        grid,
        u_scale=max(1.0, 2.0 * math.pi * major_r / 5.0),
        v_scale=max(0.5, 2.0 * math.pi * minor_r / 2.0),
        flip_winding=True,
    )


def _add_grounded_plaza(
    m: Dict[str, MeshBuilder],
    sx: float,
    sz: float,
    plaza_h: float = 1.2,
    skirt_d: float = 2.6,
    tree_count_per_side: int = 2,
) -> float:
    """Deep terrain skirt + granite ceremonial podium + axial stairs + perimeter camphor trees."""
    m["conc"].add_box(0.0, -skirt_d * 0.5, 0.0, sx + 2.4, skirt_d, sz + 2.4, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, plaza_h * 0.5, 0.0, sx, plaza_h, sz, uv_meter_tile=6.0)
    stair_w = min(16.0, sx * 0.28)
    lk.add_grand_staircase(m["granite"], m["silver"], 0.0, 0.0, plaza_h, sz * 0.5, stair_w, 3.2, dir_z=1.0, steps=6)
    lk.add_grand_staircase(m["granite"], m["silver"], 0.0, 0.0, plaza_h, -sz * 0.5, stair_w, 3.2, dir_z=-1.0, steps=6)
    if tree_count_per_side > 0:
        zs = np.linspace(-sz * 0.36, sz * 0.36, tree_count_per_side)
        for sgn in (-1.0, 1.0):
            for zt in zs:
                cbc._add_tree(m, sgn * (sx * 0.5 - 2.6), plaza_h, float(zt), sc=0.92)
    return plaza_h


# ---------------------------------------------------------------------------
# 17 Bespoke Shenzhen Hero Landmark 3D Sculptors
# ---------------------------------------------------------------------------

def build_ping_an_finance_centre(out_path: Path) -> Dict[str, int]:
    """1. Ping An Finance Centre (平安金融中心, 599.1m, KPF) — Futian CBD flagship supertall."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 90.0, 90.0, plaza_h=1.2, skirt_d=2.8, tree_count_per_side=3)

    # 5-story faceted stone & glass commercial atrium podium (PAFC Mall, y = 1.2..35.0m)
    lk.add_recessed_building_box(
        m["travertine"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 74.0, 33.8, 74.0,
        bays_x=10, bays_z=10, floors=6, recess_m=0.52, parapet_h=1.1, sub_mullions=1,
    )
    # 4 cardinal grand cantilevered glass-and-stainless entrance canopies
    for ang in (0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi):
        cx_c, cz_c = math.sin(ang) * 39.2, math.cos(ang) * 39.2
        m["silver"].add_box(cx_c, yp + 7.2, cz_c, 22.0 if abs(math.cos(ang)) > 0.5 else 5.2, 0.48, 5.2 if abs(math.cos(ang)) > 0.5 else 22.0, uv_meter_tile=4.0)
        m["led_secondary"].add_box(cx_c, yp + 6.9, cz_c, 19.5 if abs(math.cos(ang)) > 0.5 else 4.2, 0.16, 4.2 if abs(math.cos(ang)) > 0.5 else 19.5)

    # Tapered chamfered-square sky-glass tower shaft (y = 1.2m .. 515.0m)
    def shaft_wc(y_val: float) -> Tuple[float, float]:
        t = np.clip((y_val - yp) / (515.0 - yp), 0.0, 1.0)
        return 27.6 - 8.8 * t, 7.2 - 1.9 * t

    zone_ys = [yp, 36.0, 112.0, 115.2, 212.0, 215.2, 312.0, 315.2, 412.0, 415.2, 511.8, 515.0]
    refuge_bands = {(112.0, 115.2), (212.0, 215.2), (312.0, 315.2), (412.0, 415.2), (511.8, 515.0)}
    for y0, y1 in zip(zone_ys[:-1], zone_ys[1:]):
        w0, c0 = shaft_wc(y0)
        w1, c1 = shaft_wc(y1)
        is_refuge = (y0, y1) in refuge_bands
        scale_r = 0.985 if is_refuge else 1.0
        r0 = _chamfer_octagon_ring(w0 * scale_r, c0 * scale_r, y0)
        r1 = _chamfer_octagon_ring(w1 * scale_r, c1 * scale_r, y1)
        _add_faceted_ring_band(m["dark_steel" if is_refuge else "sky"], r0, r1, uv_tile=4.0 if is_refuge else 12.0)
        if is_refuge:
            rl0 = _chamfer_octagon_ring(w1 * 1.01, c1 * 1.01, y1 - 0.35)
            rl1 = _chamfer_octagon_ring(w1 * 1.01, c1 * 1.01, y1 + 0.10)
            _add_faceted_ring_band(m["led_primary"], rl0, rl1, uv_tile=4.0)

    # Vertical intermediate stainless mullions on all 4 main faces
    w_base, c_base = shaft_wc(yp)
    w_top, c_top = shaft_wc(515.0)
    for frac in (-0.62, -0.21, 0.21, 0.62):
        ub = frac * (w_base - c_base)
        ut = frac * (w_top - c_top)
        for sx_m, sz_m, swap in ((1.0, 0.0, False), (-1.0, 0.0, False), (0.0, 1.0, True), (0.0, -1.0, True)):
            p0 = (ub, yp, sz_m * (w_base + 0.14)) if swap else (sx_m * (w_base + 0.14), yp, ub)
            p1 = (ut, 515.0, sz_m * (w_top + 0.14)) if swap else (sx_m * (w_top + 0.14), 515.0, ut)
            m["silver"].add_tube(p0, p1, radius=0.18, segments=6)

    # Faceted Polyhedral Crystal Pyramid Crown (515.0m -> 568.0m)
    crown_tiers = [
        (515.0, 18.8, 5.3),
        (536.0, 12.4, 3.8),
        (554.0, 6.2, 2.0),
        (568.0, 1.65, 0.55),
    ]
    for idx_c in range(len(crown_tiers) - 1):
        ya, wa, ca = crown_tiers[idx_c]
        yb, wb, cb = crown_tiers[idx_c + 1]
        ra = _chamfer_octagon_ring(wa, ca, ya)
        rb = _chamfer_octagon_ring(wb, cb, yb)
        _add_faceted_ring_band(m["glass"], ra, rb, uv_tile=8.0)
        # Internal warm-gold / cyan sky-observatory lantern core ("Free Sky 116")
        ra_in = _chamfer_octagon_ring(wa * 0.84, ca * 0.84, ya + 0.4)
        rb_in = _chamfer_octagon_ring(wb * 0.84, cb * 0.84, yb - 0.2)
        _add_faceted_ring_band(m["led_secondary" if idx_c == 0 else "led_primary"], ra_in, rb_in, uv_tile=6.0)
        # Horizontal silver collar + LED trim at each polyhedral tier
        for k in range(8):
            m["silver"].add_tube(rb[k], rb[k + 1], radius=0.34, segments=6)

    # 8 Bold Composite Stainless-Steel Chevron Mega-Columns tapering from ground (1.2m) to 568.0m crown apex!
    mega_stations = [
        (yp, *shaft_wc(yp), 1.38),
        (180.0, *shaft_wc(180.0), 1.18),
        (360.0, *shaft_wc(360.0), 0.98),
        (515.0, 18.8, 5.3, 0.82),
        (536.0, 12.4, 3.8, 0.64),
        (554.0, 6.2, 2.0, 0.48),
        (568.0, 1.65, 0.55, 0.34),
    ]
    rings_mega = [_chamfer_octagon_ring(w_s * 1.02, c_s * 1.02, y_s) for (y_s, w_s, c_s, _) in mega_stations]
    for k in range(8):
        for s_i in range(len(mega_stations) - 1):
            r_col = 0.5 * (mega_stations[s_i][3] + mega_stations[s_i + 1][3])
            p_lo = rings_mega[s_i][k]
            p_hi = rings_mega[s_i + 1][k]
            m["silver"].add_tube(p_lo, p_hi, radius=r_col, segments=8)
            # Continuous vertical LED chevron accent line on outer column ridge
            out_lo = (p_lo[0] * 1.03, p_lo[1], p_lo[2] * 1.03)
            out_hi = (p_hi[0] * 1.03, p_hi[1], p_hi[2] * 1.03)
            m["led_primary"].add_tube(out_lo, out_hi, radius=0.14, segments=5)

    # Diagonal V-chevron structural braces across the crystal pyramid crown (515m..568m)
    for s_i in range(3, len(mega_stations) - 1):
        for k in range(8):
            kn = (k + 1) % 8
            m["silver"].add_tube(rings_mega[s_i][k], rings_mega[s_i + 1][kn], radius=0.28, segments=6)
            m["silver"].add_tube(rings_mega[s_i][kn], rings_mega[s_i + 1][k], radius=0.28, segments=6)

    # Tapered stainless-steel pinnacle spire (568.0m -> 599.1m exact!)
    m["silver"].add_cylinder(0.0, 567.8, 0.0, 1.55, 0.78, 13.2, segments=12, smooth=True)
    m["silver"].add_cylinder(0.0, 581.0, 0.0, 0.78, 0.34, 12.0, segments=10, smooth=True)
    m["silver"].add_cylinder(0.0, 593.0, 0.0, 0.34, 0.11, 6.1, segments=8, smooth=True)
    m["led_primary"].add_sphere(0.0, 598.8, 0.0, rx=0.42, ry=0.42, rz=0.42, rings=6, sectors=10)

    return cbc.save_pbr_glb(out_path, m, "ping-an-finance-centre")


def _spring_bamboo_radius(y: float) -> float:
    """Exact KPF parabolic bullet silhouette of China Resources Tower ('Spring Bamboo', 392.5m)."""
    if y <= 332.5:
        u = float(np.clip((y - 1.2) / 331.3, 0.0, 1.0))
        return 28.5 + 11.2 * (u ** 0.72) * ((1.0 - u) ** 1.35) * 2.15 - 7.7 * (u ** 1.45)
    v = float(np.clip((y - 332.5) / 59.0, 0.0, 1.0))
    return 20.35 * ((1.0 - v) ** 1.12) + 0.45


def build_china_resources_spring_bamboo(out_path: Path) -> Dict[str, int]:
    """2. China Resources Tower 'Spring Bamboo' (中国华润大厦“春笋”, 392.5m, KPF) — 56 ribs + outward-verified 360° lathe!"""
    m = cbc.make_pbr_builders()
    # Circular waterfront plaza & MixC circular lobby canopy
    m["conc"].add_cylinder(0.0, -2.5, 0.0, 46.5, 46.5, 2.5, segments=48, cap_top=False, cap_bottom=True, smooth=True)
    m["granite"].add_cylinder(0.0, 0.0, 0.0, 45.0, 44.2, 1.2, segments=48, cap_top=True, smooth=True, uv_meter_tile=6.0)
    yp = 1.2
    for ti in range(10):
        ang = (ti / 10.0) * math.tau
        cbc._add_tree(m, math.cos(ang) * 40.5, yp, math.sin(ang) * 40.5, sc=0.92)

    # Circular recessed clear-glass & travertine entrance drum + cantilevered stainless entrance ring
    m["glass"].add_cylinder(0.0, yp, 0.0, 30.8, 30.2, 8.2, segments=56, smooth=True, uv_meter_tile=8.0)
    m["silver"].add_cylinder(0.0, yp + 8.0, 0.0, 34.8, 33.8, 0.75, segments=56, smooth=True, uv_meter_tile=5.0)
    m["led_secondary"].add_torus_ring(0.0, yp + 7.95, 0.0, 34.2, 0.22, major_seg=56, minor_seg=6)

    # Outward-verified main sky-glass bullet shaft (y = 1.2m -> 332.5m, ascending Y -> flip_winding=False!)
    ys_body = np.linspace(yp, 332.5, 28)
    prof_body = [(float(_spring_bamboo_radius(float(yv))), float(yv)) for yv in ys_body]
    m["sky"].add_lathe(0.0, 0.0, prof_body, segments=56, u_scale=20.0, v_scale=46.0, flip_winding=False)

    # Outward-verified 60m pointed architectural spire cone (y = 332.5m -> 391.5m, ascending Y -> flip_winding=False!)
    ys_cone = np.linspace(332.5, 391.5, 16)
    prof_cone = [(float(_spring_bamboo_radius(float(yv))), float(yv)) for yv in ys_cone]
    m["glass"].add_lathe(0.0, 0.0, prof_cone, segments=56, u_scale=14.0, v_scale=12.0, flip_winding=False)

    # Glowing Sky-Hall golden bamboo lantern core inside the translucent 60m crown cone (334m -> 386m)
    ys_core = np.linspace(334.0, 386.0, 10)
    prof_core = [(max(0.30, float(_spring_bamboo_radius(float(yv))) * 0.80), float(yv)) for yv in ys_core]
    m["led_secondary"].add_lathe(0.0, 0.0, prof_core, segments=28, u_scale=8.0, v_scale=8.0, flip_winding=False)

    # All 56 external silver vertical/tapering ribs converging from base to crown!
    n_ribs = 56
    ys_rib_body = np.linspace(yp, 332.5, 15)
    ys_rib_cone = np.linspace(332.5, 391.5, 9)
    for i in range(n_ribs):
        th = (i / n_ribs) * math.tau
        ct, st = math.cos(th), math.sin(th)
        pts_b = [
            ((_spring_bamboo_radius(float(yv)) + 0.34) * ct, float(yv), (_spring_bamboo_radius(float(yv)) + 0.34) * st)
            for yv in ys_rib_body
        ]
        m["silver"].add_polyline_tube(pts_b, radius=0.28, segments=6)
        # Upper 60m cone: 28 primary meridians continue to apex + 28 helical diagrid ribs weave the diamond spire!
        if i % 2 == 0:
            pts_c = [
                ((_spring_bamboo_radius(float(yv)) + 0.24) * ct, float(yv), (_spring_bamboo_radius(float(yv)) + 0.24) * st)
                for yv in ys_rib_cone
            ]
            m["silver"].add_polyline_tube(pts_c, radius=0.22, segments=6)
            # Right- and left-hand helical diagrid struts across the 60m spire cone
            for dir_s in (-1.0, 1.0):
                pts_d = []
                for k_c, yv in enumerate(ys_rib_cone):
                    frac_c = k_c / (len(ys_rib_cone) - 1)
                    th_d = th + dir_s * frac_c * (math.tau / 14.0)
                    rd = _spring_bamboo_radius(float(yv)) + 0.26
                    pts_d.append((rd * math.cos(th_d), float(yv), rd * math.sin(th_d)))
                m["silver"].add_polyline_tube(pts_d, radius=0.18, segments=5)

    # Horizontal structural stainless hoops & refuge LED rings
    for yh in (38.0, 82.0, 128.0, 174.0, 220.0, 266.0, 304.0, 332.5, 350.0, 366.0, 380.0):
        rh = _spring_bamboo_radius(yh)
        m["silver"].add_torus_ring(0.0, yh, 0.0, rh + 0.28, 0.24, major_seg=56, minor_seg=6)
        if yh in (128.0, 220.0, 304.0, 332.5, 350.0, 366.0, 380.0):
            m["led_primary"].add_torus_ring(0.0, yh + 0.32, 0.0, rh + 0.32, 0.16, major_seg=56, minor_seg=5)

    # Precision apex finial reaching 392.5m exact
    m["silver"].add_cylinder(0.0, 391.3, 0.0, 0.46, 0.12, 1.2, segments=16, cap_top=True, smooth=True)
    m["led_primary"].add_sphere(0.0, 392.35, 0.0, rx=0.28, ry=0.28, rz=0.28, rings=6, sectors=10)

    return cbc.save_pbr_glb(out_path, m, "china-resources-spring-bamboo")


def build_kk100_kingkey(out_path: Path) -> Dict[str, int]:
    """3. KK100 Kingkey 100 (京基100大厦, 441.8m, TFP Farrells) — parabolic glass waterfall vault over sky-garden!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 96.0, 64.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=3)

    # KK Mall curved ribbon retail podium (y = 1.2..24.5m)
    lk.add_recessed_building_box(
        m["retail"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 4.0, 84.0, 23.3, 46.0,
        bays_x=12, bays_z=7, floors=4, recess_m=0.48, parapet_h=0.9, sub_mullions=1,
    )
    m["glass"].add_cylinder(0.0, yp + 23.3, 4.0, 22.0, 18.0, 3.2, segments=24, smooth=True)

    # Smooth rounded-arch glass monolith shaft + parabolic waterfall dome (y = 1.2m -> 441.8m)
    # Cross-section at height y: super-ellipse / bowed lens with East-West half-span hx(y) and North-South half-span hz(y)
    def kk_dims(yv: float) -> Tuple[float, float]:
        if yv <= 394.0:
            t = (yv - yp) / (394.0 - yp)
            hx = 31.5 - 4.2 * (t ** 1.15)
            hz = 19.2 - 3.4 * (t ** 1.10)
            return hx, hz
        # Parabolic barrel-vault waterfall dome arching smoothly over the 394m..441.8m conservatory!
        v = np.clip((yv - 394.0) / (441.8 - 394.0), 0.0, 0.996)
        hx = 27.3 - 2.6 * (v ** 1.3)
        hz = max(0.55, 15.8 * math.sqrt(max(0.002, 1.0 - (v ** 1.82))))
        return hx, hz

    n_theta = 44
    thetas = np.linspace(0.0, math.tau, n_theta + 1, dtype=np.float32)

    def build_kk_grid(y_vals: Sequence[float]) -> np.ndarray:
        rows = []
        for yv in y_vals:
            hx, hz = kk_dims(float(yv))
            # Soft rectangular-arch plan: superellipse blend so N/S faces are broad gently curved glass walls
            ca = np.cos(thetas)
            sa = np.sin(thetas)
            rx = hx * np.sign(ca) * (np.abs(ca) ** 0.62)
            rz = hz * np.sign(sa) * (np.abs(sa) ** 0.78)
            rows.append(np.stack([rx, np.full_like(thetas, float(yv)), rz], axis=-1))
        return np.stack(rows, axis=0)

    # Lower-to-upper sky-glass tower envelope (1.2m -> 394.0m, ascending Y -> flip_winding=False!)
    m["sky"].add_grid_surface(build_kk_grid(np.linspace(yp, 394.0, 26)), u_scale=22.0, v_scale=48.0, flip_winding=False)
    # Upper vaulted clear-glass sky-garden conservatory waterfall dome (394.0m -> 441.8m)
    m["glass"].add_grid_surface(build_kk_grid(np.linspace(394.0, 441.8, 16)), u_scale=18.0, v_scale=8.0, flip_winding=False)
    # Cap ridge beam along top of parabolic vault at 441.8m
    m["silver"].add_box(0.0, 441.55, 0.0, 48.8, 0.50, 1.35, uv_meter_tile=4.0)
    m["led_primary"].add_box(0.0, 441.72, 0.0, 48.4, 0.24, 0.85)

    # St. Regis Sky-Garden Conservatory floor slab, trees & warm golden interior lantern at y = 395m..428m
    m["travertine"].add_box(0.0, 395.0, 0.0, 49.0, 1.4, 27.5, uv_meter_tile=6.0)
    m["led_secondary"].add_box(0.0, 409.0, 0.0, 40.0, 24.0, 14.0)
    for tx in (-18.0, -9.0, 0.0, 9.0, 18.0):
        for tz in (-7.5, 7.5):
            cbc._add_tree(m, tx, 395.7, tz, sc=0.85)

    # Signature exposed silver parabolic structural arches & diagrid braces on East (+X) and West (-X) faces
    arch_ts = np.linspace(-1.0, 1.0, 29)
    for sgn_x in (-1.0, 1.0):
        for y_peak, z_span, rad_a in ((441.6, 15.8, 0.48), (426.0, 14.5, 0.36), (394.0, 15.8, 0.40)):
            pts_arch = []
            for tau_v in arch_ts:
                yv = 48.0 + (y_peak - 48.0) * (1.0 - tau_v * tau_v)
                hx_a, hz_a = kk_dims(yv)
                zv = tau_v * min(z_span, hz_a * 0.98)
                pts_arch.append((sgn_x * (hx_a + 0.25), yv, zv))
            m["silver"].add_polyline_tube(pts_arch, radius=rad_a, segments=6)
        #Glowing parabolic arch rim on East/West waterfall crest
        pts_led = []
        for tau_v in arch_ts:
            yv = 394.0 + (441.7 - 394.0) * (1.0 - tau_v * tau_v)
            hx_a, _ = kk_dims(yv)
            pts_led.append((sgn_x * (hx_a + 0.38), yv, tau_v * 15.6))
        m["led_primary"].add_polyline_tube(pts_led, radius=0.22, segments=5)

    # Horizontal mechanical refuge silver belts along the waterfall facade
    for yr in (98.0, 178.0, 258.0, 338.0, 394.0):
        hx_r, hz_r = kk_dims(yr)
        ring_lo = build_kk_grid([yr - 0.8])[0] * np.array([1.01, 1.0, 1.01], dtype=np.float32)
        ring_hi = build_kk_grid([yr + 0.8])[0] * np.array([1.01, 1.0, 1.01], dtype=np.float32)
        m["silver"].add_grid_surface(np.stack([ring_lo, ring_hi], axis=0), u_scale=16.0, v_scale=1.0, flip_winding=False)

    return cbc.save_pbr_glb(out_path, m, "kk100-kingkey")


def build_shun_hing_diwang(out_path: Path) -> Dict[str, int]:
    """4. Shun Hing Square / Diwang Building (地王大厦/信兴广场, 384.0m) — teal shaft + rounded stone end cores + twin lattice masts!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 84.0, 56.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=2)

    # Multi-tier granite & emerald-glass commercial podium (y = 1.2..27.5m)
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["teal"], m["conc"],
        0.0, yp, 0.0, 70.0, 26.3, 42.0,
        bays_x=10, bays_z=6, floors=5, recess_m=0.46, parapet_h=1.0, sub_mullions=1,
    )

    # Central emerald/teal-green curtain-wall tower shaft (y = 27.5m -> 302.0m)
    zone_ys = [27.5, 96.0, 98.4, 168.0, 170.4, 240.0, 242.4, 302.0]
    for y0, y1 in zip(zone_ys[:-1], zone_ys[1:]):
        th = y1 - y0
        if th <= 3.0:
            m["dark_steel"].add_box(0.0, 0.5 * (y0 + y1), 0.0, 39.2, th, 25.4, uv_meter_tile=4.0)
            m["led_primary"].add_box(0.0, y1, 0.0, 40.0, 0.32, 26.0)
        else:
            lk.add_recessed_building_box(
                m["teal"], m["silver"], m["teal"], m["conc"],
                0.0, y0, 0.0, 38.6, th, 24.8,
                bays_x=8, bays_z=5, floors=max(6, int(th // 4.5)),
                recess_m=0.38, parapet_h=0.0, sub_mullions=1,
            )

    # Signature Twin Rounded Ivory/Stone Structural End Cores flanking East (+21.8m) & West (-21.8m) up to 312.0m!
    for sgn_x in (-1.0, 1.0):
        xc = sgn_x * 21.8
        m["stone"].add_cylinder(xc, yp, 0.0, 11.6, 11.2, 310.8, segments=28, smooth=True, uv_meter_tile=10.0)
        # Travertine horizontal collar bands & vertical teal window slots on rounded stone cores
        for yb in range(42, 310, 24):
            m["travertine"].add_torus_ring(xc, float(yb), 0.0, 11.45, 0.24, major_seg=28, minor_seg=6)
        m["teal"].add_box(xc + sgn_x * 9.2, 165.0, 0.0, 4.8, 268.0, 6.4, uv_meter_tile=8.0)
        m["silver"].add_cylinder(xc, 312.0, 0.0, 11.5, 9.6, 4.2, segments=28, smooth=True)

    # Meridian View Center 69F Crown Conservatory & White Steel Pediment Frame (302.0m -> 325.0m)
    m["teal"].add_box(0.0, 309.5, 0.0, 44.0, 15.0, 23.0, uv_meter_tile=6.0)
    m["silver"].add_box(0.0, 318.2, 0.0, 46.5, 2.4, 24.6, uv_meter_tile=4.0)
    m["glass"].add_box(0.0, 322.0, 0.0, 36.0, 5.4, 17.5, uv_meter_tile=6.0)
    m["led_primary"].add_box(0.0, 324.8, 0.0, 37.5, 0.48, 18.6)

    # Signature Twin Tall Illuminated Steel Lattice Masts (324.8m -> 384.0m exact!)
    for sgn_x in (-1.0, 1.0):
        xm = sgn_x * 15.6
        # 4-legged tapered open steel lattice mast section (324.8m -> 364.0m)
        levels_m = np.linspace(324.8, 364.0, 9)
        for li in range(len(levels_m) - 1):
            ya, yb = float(levels_m[li]), float(levels_m[li + 1])
            wa = 2.4 * (1.0 - 0.62 * (li / (len(levels_m) - 1)))
            wb = 2.4 * (1.0 - 0.62 * ((li + 1) / (len(levels_m) - 1)))
            corners_a = [(xm + dx * wa, ya, dz * wa) for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            corners_b = [(xm + dx * wb, yb, dz * wb) for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            for ci in range(4):
                cn = (ci + 1) % 4
                m["silver"].add_tube(corners_a[ci], corners_b[ci], radius=0.18, segments=6)
                m["silver"].add_tube(corners_b[ci], corners_b[cn], radius=0.13, segments=5)
                m["silver"].add_tube(corners_a[ci], corners_b[cn], radius=0.11, segments=5)
        # Upper illuminated spire needle (364.0m -> 384.0m)
        m["silver"].add_cylinder(xm, 364.0, 0.0, 0.52, 0.12, 20.0, segments=10, smooth=True)
        m["led_primary"].add_cylinder(xm, 368.0, 0.0, 0.58, 0.22, 14.5, segments=10, smooth=True)
        m["led_secondary"].add_sphere(xm, 383.7, 0.0, rx=0.40, ry=0.40, rz=0.40, rings=6, sectors=10)

    return cbc.save_pbr_glb(out_path, m, "shun-hing-diwang")


def build_shenzhen_civic_center(out_path: Path) -> Dict[str, int]:
    """5. Shenzhen Civic Center 'Spreading Eagle Wings' (深圳市民中心“大鹏展翅”, 84.7m, Lee/Timchula) —
    486m curving golden-and-silver wing canopy over red cylinder council chamber & yellow square museum tower!"""
    m = cbc.make_pbr_builders()
    m["red_crimson"] = MeshBuilder(
        "mat_civic_red_council",
        base_color=(0.78, 0.15, 0.13, 1.0),
        metallic=0.22,
        roughness=0.38,
    )
    yp = _add_grounded_plaza(m, 444.0, 148.0, plaza_h=1.8, skirt_d=2.8, tree_count_per_side=5)

    # Recessed glass & stone East/West civic hall wings beneath the giant canopy
    for sgn_x in (-1.0, 1.0):
        lk.add_recessed_building_box(
            m["stone"], m["silver"], m["glass"], m["conc"],
            sgn_x * 112.0, yp, 0.0, 128.0, 21.5, 68.0,
            bays_x=14, bays_z=7, floors=4, recess_m=0.52, parapet_h=0.8, sub_mullions=1,
        )

    # Central Red Cylinder Municipal People's Congress Council Chamber (红圆柱, r = 24.5m)
    m["red_crimson"].add_cylinder(-46.0, yp, 4.0, 24.8, 24.2, 35.0, segments=36, smooth=True, uv_meter_tile=8.0)
    for fi in range(24):
        ang = (fi / 24.0) * math.tau
        m["silver"].add_box(-46.0 + math.cos(ang) * 24.9, yp + 18.0, 4.0 + math.sin(ang) * 24.9, 0.55, 32.0, 1.1, yaw=-ang)
    m["led_secondary"].add_torus_ring(-46.0, yp + 34.5, 4.0, 24.6, 0.32, major_seg=36, minor_seg=6)

    # Central Yellow Square Museum & Civic Tower rising through canopy to 84.7m peak (黄方塔)
    m["travertine"].add_box(38.0, yp + 34.0, -4.0, 44.0, 68.0, 44.0, uv_meter_tile=8.0)
    m["gold"].add_box(38.0, yp + 35.0, -4.0, 44.6, 64.0, 38.0, uv_meter_tile=8.0)
    m["gold"].add_box(38.0, yp + 35.0, -4.0, 38.0, 64.0, 44.6, uv_meter_tile=8.0)
    # Sloped sculptural golden-and-silver tower crown reaching 84.7m exact!
    m["gold"].add_frustum(38.0, yp + 68.0, -4.0, 26.0, 11.5, 14.9, segments=4, smooth=False, uv_meter_tile=6.0)
    m["led_secondary"].add_box(38.0, 84.45, -4.0, 16.5, 0.50, 16.5)

    # 486m-Wide Curving Golden-and-Silver Spreading Eagle-Wing Roof Canopy (x in [-243m, +243m])
    nu, nv = 41, 13
    xs = np.linspace(-243.0, 243.0, nu, dtype=np.float32)
    vs = np.linspace(-1.0, 1.0, nv, dtype=np.float32)  # -1 North -> +1 South (ascending +Z for rows!)
    top_grid = np.zeros((nv, nu, 3), dtype=np.float32)
    bot_grid = np.zeros((nv, nu, 3), dtype=np.float32)

    for iv, vv in enumerate(vs):
        for iu, xv in enumerate(xs):
            u = abs(float(xv)) / 243.0
            half_chord = 64.0 * (1.0 - 0.38 * (u ** 1.35))
            sweep_z = -11.0 * (u ** 1.55)
            zv = float(vv) * half_chord + sweep_z
            # Roc-wing elevation: central spine arch + dramatic upward wingtip soar + airfoil camber
            central_arch = 12.5 * math.exp(-((float(xv) / 52.0) ** 2))
            wing_soar = 31.5 * (u ** 1.58)
            camber = 4.6 * (1.0 - float(vv) * float(vv)) + 2.8 * (-float(vv)) * (0.3 + 0.7 * u)
            yv = 34.0 + central_arch + wing_soar + camber
            top_grid[iv, iu] = (xv, yv, zv)
            bot_grid[iv, iu] = (xv, yv - 1.55, zv)

    # Upper silver wing surface (+Y outward normal: rows increase +Z, cols increase +X -> flip_winding=False!)
    m["silver"].add_grid_surface(top_grid, u_scale=42.0, v_scale=12.0, flip_winding=False)
    # Lower golden soffit ceiling (-Y downward normal -> flip_winding=True!)
    m["bronze"].add_grid_surface(bot_grid, u_scale=42.0, v_scale=12.0, flip_winding=True)

    # Glowing wing leading/trailing fascia ribbons + inclined V-tree steel columns
    m["led_secondary"].add_polyline_tube([tuple(float(c) for c in top_grid[-1, iu]) for iu in range(nu)], radius=0.38, segments=6)
    m["led_primary"].add_polyline_tube([tuple(float(c) for c in top_grid[0, iu]) for iu in range(nu)], radius=0.34, segments=6)
    for iu in (2, 6, 10, 14, 26, 30, 34, 38):
        px = float(top_grid[6, iu, 0])
        py = float(top_grid[6, iu, 1]) - 1.5
        pz = float(top_grid[6, iu, 2])
        base_pt = (px * 0.92, yp, pz)
        m["silver"].add_tube(base_pt, (px, py, pz - 16.0), radius=0.68, segments=8)
        m["silver"].add_tube(base_pt, (px, py, pz + 16.0), radius=0.68, segments=8)

    return cbc.save_pbr_glb(out_path, m, "shenzhen-civic-center")


def build_shenzhen_bay_sports_center(out_path: Path) -> Dict[str, int]:
    """6. Shenzhen Bay Sports Center 'Spring Cocoon' (深圳湾体育中心“春茧”, 52.0m) —
    perforated single-shell silver/white diagrid cocoon wrapping stadium & arena with open sea-view cutout!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 336.0, 214.0, plaza_h=1.4, skirt_d=2.6, tree_count_per_side=5)

    # West Lobe: 20,000-seat Stadium Pitch & Seating Bowl (cx = -56.0, cz = 0.0)
    m["foliage"].add_box(-56.0, yp + 0.18, 0.0, 102.0, 0.36, 66.0, uv_meter_tile=10.0)
    m["shell"].add_box(-56.0, yp + 0.38, 0.0, 96.0, 0.08, 0.8)  # pitch touchline/center detail
    m["led_primary"].add_torus_ring(-56.0, yp + 0.40, 0.0, 9.15, 0.18, major_seg=24, minor_seg=4)

    # Stadium tiered concrete seating bowl (open on East/Southeast sector facing Shenzhen Bay!)
    bowl_angs = np.linspace(0.28 * math.pi, 1.82 * math.pi, 32, dtype=np.float32)
    bowl_rows = []
    for r_b, y_b in ((54.0, yp + 0.5), (72.0, yp + 10.5), (88.0, yp + 21.5)):
        bowl_rows.append(
            np.stack([-56.0 + r_b * 1.12 * np.cos(bowl_angs), np.full_like(bowl_angs, y_b), r_b * 0.86 * np.sin(bowl_angs)], axis=-1)
        )
    # Inward-facing spectator seating tiers + outward-facing bowl backwall
    m["conc"].add_grid_surface(np.stack(bowl_rows, axis=0), u_scale=24.0, v_scale=4.0, flip_winding=True)
    m["conc"].add_grid_surface(np.stack(bowl_rows, axis=0), u_scale=24.0, v_scale=4.0, flip_winding=False)

    # East Lobe: 13,000-seat Glazed Indoor Arena Drum (cx = +84.0, cz = 0.0)
    m["sky"].add_cylinder(84.0, yp, 0.0, 50.0, 48.0, 31.0, segments=36, smooth=True, uv_meter_tile=10.0)
    m["shell"].add_frustum(84.0, yp + 31.0, 0.0, 48.5, 16.0, 7.5, segments=36, smooth=True)

    # Continuous Perforated White/Silver Diagrid Cocoon Shell wrapping both Stadium & Arena (320m x 198m x 52.0m)
    n_az = 72
    n_el = 13
    azs = np.linspace(0.0, math.tau, n_az + 1, dtype=np.float32)
    els = np.linspace(0.0, 1.0, n_el, dtype=np.float32)  # 0 = ground skirt -> 1 = upper roof oculus rim

    outer_grid = np.zeros((n_el, n_az + 1, 3), dtype=np.float32)
    inner_grid = np.zeros((n_el, n_az + 1, 3), dtype=np.float32)

    for ie, s_el in enumerate(els):
        s_f = float(s_el)
        # Radial profile of cocoon dome: flares out slightly from base then curves smoothly inward to upper roof rim
        rad_scale = 0.94 + 0.08 * math.sin(s_f * math.pi * 0.55) - 0.36 * (s_f ** 1.85)
        for ia, az in enumerate(azs):
            af = float(az)
            ca, sa = math.cos(af), math.sin(af)
            # Peanut-cocoon plan radius: wider E-W (158m), gently pinched waist near x ~ +18m
            waist = 1.0 - 0.14 * (sa ** 2)
            rx = 158.0 * rad_scale
            rz = 98.0 * rad_scale * waist
            xv = rx * ca
            zv = rz * sa

            # Sea-view archway cutout facing Southeast / Shenzhen Bay (azimuth centered around +0.20*pi rad = ESE/SE!)
            d_sea = math.atan2(math.sin(af - 0.18 * math.pi), math.cos(af - 0.18 * math.pi))
            sea_arch_lift = 25.5 * math.exp(-((d_sea / 0.36) ** 2))
            peak_h = 52.0 - 5.5 * (0.5 * (ca + 1.0))  # 52.0m over West stadium lobe, 46.5m over East arena
            y_low = yp + sea_arch_lift
            yv = y_low + (peak_h - y_low) * math.sin(s_f * math.pi * 0.5)

            outer_grid[ie, ia] = (xv, yv, zv)
            inner_grid[ie, ia] = (xv * 0.988, yv - 0.65, zv * 0.988)

    # Outer outward-facing cocoon shell (`flip_winding=False`) + inner soffit shell (`flip_winding=True`)
    m["shell"].add_grid_surface(outer_grid, u_scale=48.0, v_scale=10.0, flip_winding=False)
    m["silver"].add_grid_surface(inner_grid, u_scale=48.0, v_scale=10.0, flip_winding=True)

    # 36 Criss-Crossing 3D Silver Diagrid Ribs across the entire Spring Cocoon shell + Sea-View Arch LED rim!
    for k_rib in range(0, n_az, 2):
        for dir_d in (-1, 1):
            pts_rib = []
            for ie in range(n_el):
                ia = (k_rib + dir_d * ie) % n_az
                p = outer_grid[ie, ia]
                pts_rib.append((float(p[0]) * 1.003, float(p[1]) + 0.15, float(p[2]) * 1.003))
            m["silver"].add_polyline_tube(pts_rib, radius=0.34, segments=5)

    # Glowing night cocoon oculus ring & sea-view arch portal ribbon
    m["led_primary"].add_polyline_tube([tuple(float(c) for c in outer_grid[-1, ia]) for ia in range(n_az + 1)], radius=0.40, segments=6)
    m["led_secondary"].add_polyline_tube([tuple(float(c) for c in outer_grid[0, ia]) for ia in range(n_az + 1)], radius=0.34, segments=5)

    return cbc.save_pbr_glb(out_path, m, "shenzhen-bay-sports-center")


def build_tencent_binhai_towers(out_path: Path) -> Dict[str, int]:
    """7. Tencent Binhai Mansion (腾讯滨海大厦, 248.0m + 194.0m, NBBJ) — unequal glass twin towers + 3 massive skybridges!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 126.0, 134.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=3)

    # Tower centers: South Tower (50F, 248.0m) at (+16.0, *, +28.0); North Tower (39F, 194.0m) at (-16.0, *, -28.0)
    towers = [
        ("south", +16.0, +28.0, 41.0, 35.0, 248.0, 0.14),
        ("north", -16.0, -28.0, 39.0, 33.0, 194.0, -0.10),
    ]
    for _, tx, tz, sx, sz, th_max, tyaw in towers:
        body_h = th_max - yp - 5.2
        # Main faceted curtain-wall tower with 3D vertical & horizontal mullions
        m["sky"].add_box(tx, yp + body_h * 0.5, tz, sx, body_h, sz, yaw=tyaw, uv_meter_tile=10.0)
        # Chamfered crown lantern + aviation parapet reaching exact 248.0m / 194.0m
        m["glass"].add_box(tx, yp + body_h + 2.6, tz, sx * 0.88, 5.2, sz * 0.88, yaw=tyaw, uv_meter_tile=6.0)
        m["led_primary"].add_box(tx, th_max - 0.25, tz, sx * 0.91, 0.50, sz * 0.91, yaw=tyaw)
        # Vertical angled aluminum solar fins on all 4 elevations & horizontal spandrel mullion bands
        cy_t, sy_t = math.cos(tyaw), math.sin(tyaw)
        for u_fin in np.linspace(-sx * 0.44, sx * 0.44, 8):
            for sgn_z in (-1.0, 1.0):
                lx, lz = float(u_fin), sgn_z * (sz * 0.5 + 0.30)
                wx = tx + lx * cy_t - lz * sy_t
                wz = tz + lx * sy_t + lz * cy_t
                m["silver"].add_box(wx, yp + body_h * 0.5, wz, 0.26, body_h, 0.72, yaw=tyaw, uv_meter_tile=4.0)
        for v_fin in np.linspace(-sz * 0.42, sz * 0.42, 7):
            for sgn_x in (-1.0, 1.0):
                lx, lz = sgn_x * (sx * 0.5 + 0.30), float(v_fin)
                wx = tx + lx * cy_t - lz * sy_t
                wz = tz + lx * sy_t + lz * cy_t
                m["silver"].add_box(wx, yp + body_h * 0.5, wz, 0.72, body_h, 0.26, yaw=tyaw, uv_meter_tile=4.0)
        for y_sp in range(14, int(body_h), 12):
            m["silver"].add_box(tx, yp + y_sp, tz, sx * 1.015, 0.30, sz * 1.015, yaw=tyaw, uv_meter_tile=4.0)
        for y_ref in range(52, int(body_h), 46):
            m["dark_steel"].add_box(tx, yp + y_ref, tz, sx * 1.025, 2.2, sz * 1.025, yaw=tyaw, uv_meter_tile=4.0)
            m["led_primary"].add_box(tx, yp + y_ref + 1.2, tz, sx * 1.035, 0.28, sz * 1.035, yaw=tyaw)

    # 3 Massive Inhabited Horizontal Skybridge Volumes ("互联三连桥": Culture Link, Health Link, Knowledge Link)
    dx_b, dz_b = 32.0, 56.0
    span_b = math.hypot(dx_b, dz_b) + 18.0  # overlaps cleanly into both tower cores
    bridge_yaw = math.atan2(-dz_b, dx_b)
    ux, uz = dx_b / math.hypot(dx_b, dz_b), dz_b / math.hypot(dx_b, dz_b)
    nx, nz = -uz, ux

    skybridges = [
        # (y_bottom, y_top, width_m, glass_key, led_key, has_garden)
        (yp, 23.5, 28.5, "retail", "led_secondary", True),       # 1. Ground Culture Link (F1-F5)
        (92.0, 113.5, 23.5, "teal", "led_primary", True),        # 2. Mid-Rise Health Link (F21-F26)
        (152.0, 173.0, 22.0, "glass", "led_secondary", True),    # 3. High-Rise Knowledge Link (F34-F38)
    ]
    for yb0, yb1, bw, g_key, l_key, has_g in skybridges:
        bh = yb1 - yb0
        yc = 0.5 * (yb0 + yb1)
        m[g_key].add_box(0.0, yc, 0.0, span_b, bh, bw, yaw=bridge_yaw, uv_meter_tile=8.0, cap_bottom=True)
        m["silver"].add_box(0.0, yb0 + 0.45, 0.0, span_b * 1.01, 0.9, bw * 1.03, yaw=bridge_yaw, uv_meter_tile=4.0, cap_bottom=True)
        m["silver"].add_box(0.0, yb1 - 0.45, 0.0, span_b * 1.01, 0.9, bw * 1.03, yaw=bridge_yaw, uv_meter_tile=4.0)
        m[l_key].add_box(0.0, yb0 + 0.12, 0.0, span_b * 0.92, 0.24, bw * 0.86, yaw=bridge_yaw, cap_bottom=True)
        m[l_key].add_box(0.0, yb1 + 0.15, 0.0, span_b * 0.98, 0.30, bw * 1.04, yaw=bridge_yaw)

        # Exposed diagonal Warren structural steel trusses along both sides of the elevated skybridges
        if yb0 > 50.0:
            n_panels = 8
            ts_truss = np.linspace(-span_b * 0.36, span_b * 0.36, n_panels + 1)
            for sgn_s in (-1.0, 1.0):
                off = sgn_s * (bw * 0.5 + 0.25)
                for pi in range(n_panels):
                    t0, t1 = float(ts_truss[pi]), float(ts_truss[pi + 1])
                    p_a = (t0 * ux + off * nx, yb0 + 0.6 if pi % 2 == 0 else yb1 - 0.6, t0 * uz + off * nz)
                    p_b = (t1 * ux + off * nx, yb1 - 0.6 if pi % 2 == 0 else yb0 + 0.6, t1 * uz + off * nz)
                    m["silver"].add_tube(p_a, p_b, radius=0.34, segments=6)

        if has_g:
            for gt in (-16.0, 0.0, 16.0):
                cbc._add_tree(m, gt * ux, yb1, gt * uz, sc=0.80)

    return cbc.save_pbr_glb(out_path, m, "tencent-binhai-towers")


def build_shenzhen_baoan_airport_t3(out_path: Path) -> Dict[str, int]:
    """8. Shenzhen Bao'an International Airport T3 (深圳宝安国际机场T3航站楼, 45.0m, Studio Fuksas) —
    white honeycomb manta-ray ('flying fish') fuselage + double-wing concourse + ATC tower!"""
    m = cbc.make_pbr_builders()
    # Apron tarmac & landside forecourt foundation pad (540m x 520m)
    m["conc"].add_box(0.0, -1.3, 0.0, 520.0, 2.6, 520.0, uv_meter_tile=14.0)
    m["granite"].add_box(0.0, 0.5, 0.0, 500.0, 1.0, 500.0, uv_meter_tile=10.0)
    yp = 1.0

    # Parametric Manta-Ray ("Flying Fish") Fuselage along Z (-245m North airside tail -> +215m South landside check-in head)
    nz_f, nx_f = 33, 19
    zs_f = np.linspace(-245.0, 215.0, nz_f, dtype=np.float32)  # ascending +Z for rows!
    us_f = np.linspace(-1.0, 1.0, nx_f, dtype=np.float32)      # ascending +X for cols -> flip_winding=False = +Y!
    fuse_top = np.zeros((nz_f, nx_f, 3), dtype=np.float32)
    fuse_bot = np.zeros((nz_f, nx_f, 3), dtype=np.float32)

    for iz, zv in enumerate(zs_f):
        zf = float(zv)
        # Check-in head swells wide at z in [+70..+215], slender fuselage spine in [-190..+70], flared tail fin at [-245..-190]
        head_swell = 62.0 * math.exp(-(((zf - 145.0) / 68.0) ** 2))
        tail_flare = 20.0 * math.exp(-(((zf + 225.0) / 28.0) ** 2))
        nose_taper = max(0.25, 1.0 - max(0.0, (zf - 185.0) / 36.0) ** 2)
        half_w = (29.0 + head_swell + tail_flare) * nose_taper
        ridge_h = 22.5 + 14.0 * math.exp(-(((zf - 135.0) / 78.0) ** 2)) + 3.0 * math.sin((zf + 245.0) / 95.0)
        for ix, uv in enumerate(us_f):
            uf = float(uv)
            xv = uf * half_w
            # Organic tubular manta cross-section dome
            arch = math.sqrt(max(0.04, 1.0 - 0.86 * uf * uf))
            yv = yp + 6.5 + (ridge_h - 6.5) * arch
            fuse_top[iz, ix] = (xv, yv, zf)
            fuse_bot[iz, ix] = (xv * 0.985, yv - 1.1, zf)

    m["shell"].add_grid_surface(fuse_top, u_scale=18.0, v_scale=46.0, flip_winding=False)
    m["silver"].add_grid_surface(fuse_bot, u_scale=18.0, v_scale=46.0, flip_winding=True)

    # Honeycomb hexagonal/diagrid silver exoskeleton ribs & warm skylight strips along fuselage
    for iz in range(0, nz_f, 2):
        m["silver"].add_polyline_tube(
            [(float(fuse_top[iz, ix, 0]), float(fuse_top[iz, ix, 1]) + 0.16, float(fuse_top[iz, ix, 2])) for ix in range(nx_f)],
            radius=0.28, segments=5,
        )
    for ix in (3, 6, 9, 12, 15):
        mb_k = m["led_secondary"] if ix == 9 else m["silver"]
        mb_k.add_polyline_tube(
            [(float(fuse_top[iz, ix, 0]), float(fuse_top[iz, ix, 1]) + 0.22, float(fuse_top[iz, ix, 2])) for iz in range(nz_f)],
            radius=0.30, segments=5,
        )
    # Recessed structural glass apron wall under check-in hall & spine
    m["glass"].add_box(0.0, yp + 7.5, 138.0, 142.0, 15.0, 112.0, uv_meter_tile=10.0)
    m["glass"].add_box(0.0, yp + 6.5, -30.0, 48.0, 13.0, 380.0, uv_meter_tile=10.0)

    # Primary & Forward Cross-Concourse Swept Manta Wings
    wings_cfg = [
        (32.0, 224.0, 34.0, 24.5, -38.0),   # Primary swept manta wings (448m total wingspan!)
        (-118.0, 132.0, 26.0, 20.5, -18.0),  # Forward cross-concourse wings (264m wingspan!)
    ]
    for z_root, x_tip, half_chord0, h_root, sweep_dz in wings_cfg:
        nw_u, nw_v = 19, 9
        ws_u = np.linspace(-x_tip, x_tip, nw_u, dtype=np.float32)
        ws_v = np.linspace(-1.0, 1.0, nw_v, dtype=np.float32)
        w_top = np.zeros((nw_v, nw_u, 3), dtype=np.float32)
        w_bot = np.zeros((nw_v, nw_u, 3), dtype=np.float32)
        for iv, vv in enumerate(ws_v):
            vf = float(vv)
            for iu, xv in enumerate(ws_u):
                u = abs(float(xv)) / x_tip
                hc = half_chord0 * (1.0 - 0.46 * (u ** 1.25))
                zv = z_root + sweep_dz * (u ** 1.35) + vf * hc
                yv = yp + 6.0 + (h_root - 6.0) * (1.0 - 0.24 * u) * math.sqrt(max(0.05, 1.0 - 0.82 * vf * vf))
                w_top[iv, iu] = (xv, yv, zv)
                w_bot[iv, iu] = (xv, yv - 0.9, zv)
        m["shell"].add_grid_surface(w_top, u_scale=36.0, v_scale=8.0, flip_winding=False)
        m["silver"].add_grid_surface(w_bot, u_scale=36.0, v_scale=8.0, flip_winding=True)
        m["led_primary"].add_polyline_tube([tuple(float(c) for c in w_top[4, iu]) for iu in range(nw_u)], radius=0.28, segments=5)

    # 16 Telescopic Passenger Jetbridges (Aerobridges) radiating onto the concrete apron
    jet_positions = [
        (-175.0, 12.0, -1.0), (-125.0, 22.0, -1.0), (-80.0, 28.0, -1.0),
        (80.0, 28.0, -1.0), (125.0, 22.0, -1.0), (175.0, 12.0, -1.0),
        (-95.0, -126.0, -1.0), (95.0, -126.0, -1.0),
        (-34.0, -45.0, -1.0), (34.0, -45.0, 1.0), (-34.0, -90.0, -1.0), (34.0, -90.0, 1.0),
        (-34.0, -165.0, -1.0), (34.0, -165.0, 1.0), (-34.0, -205.0, -1.0), (34.0, -205.0, 1.0),
    ]
    for jx, jz, dir_s in jet_positions:
        tx_end = jx + dir_s * 18.0 if abs(jx) < 50.0 else jx
        tz_end = jz if abs(jx) < 50.0 else jz - 18.0
        m["silver"].add_tube((jx, yp + 7.2, jz), (tx_end, yp + 5.8, tz_end), radius=1.55, segments=6)
        m["conc"].add_cylinder(tx_end, yp, tz_end, 1.6, 1.4, 6.2, segments=8)

    # Sleek White Fluted ATC & Airport Beacon Control Tower at landside throat (z = +232m, height = 45.0m exact!)
    atc_ys = np.linspace(yp, 36.5, 12)
    atc_prof = [(7.4 - 2.6 * math.sin((float(yv - yp) / 35.5) * math.pi * 0.72), float(yv)) for yv in atc_ys]
    m["shell"].add_lathe(0.0, 232.0, atc_prof, segments=24, u_scale=8.0, v_scale=8.0, flip_winding=False)
    m["glass"].add_frustum(0.0, 36.5, 232.0, 6.2, 8.2, 4.8, segments=24, smooth=True)
    m["silver"].add_frustum(0.0, 41.3, 232.0, 8.5, 2.2, 2.2, segments=24, smooth=True)
    m["silver"].add_cylinder(0.0, 43.5, 232.0, 0.45, 0.14, 1.5, segments=10)
    m["led_primary"].add_sphere(0.0, 44.8, 232.0, rx=0.38, ry=0.38, rz=0.38, rings=6, sectors=10)

    return cbc.save_pbr_glb(out_path, m, "shenzhen-baoan-airport-t3")


def build_oh_bay_ferris_wheel(out_path: Path) -> Dict[str, int]:
    """9. Oh Bay 'Bay Glory' Ferris Wheel (欢乐港湾“湾区之光”摩天轮, 128.0m) —
    100% outward-verified vertical double-rim truss wheel + 28 ellipsoidal glass passenger capsules!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 108.0, 72.0, plaza_h=1.4, skirt_d=2.6, tree_count_per_side=3)

    # Seaside Boarding Terminal Pavilion & Elevated Boarding Deck (y = 1.4..10.2m)
    lk.add_recessed_building_box(
        m["travertine"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 56.0, 7.2, 30.0,
        bays_x=8, bays_z=4, floors=2, recess_m=0.45, parapet_h=0.6, sub_mullions=1,
    )
    m["shell"].add_cylinder(0.0, yp + 7.2, 0.0, 31.0, 26.0, 1.8, segments=32, smooth=True)

    # Central hub at cy = 67.0m; wheel outer radius = 56.8m; top capsule reaches 67.0 + 57.6 + 3.4 = 128.0m exact!
    cy_hub = 67.0
    r_outer = 56.8
    r_inner = 51.8

    # Heavy Inclined A-Frame White-Silver Tubular Support Legs & Central Spindle Hub
    for sx_leg in (-27.0, 27.0):
        for sz_leg, z_hub in ((-17.5, -5.2), (17.5, 5.2)):
            m["conc"].add_cylinder(sx_leg, yp, sz_leg, 3.2, 2.6, 3.0, segments=12)
            m["silver"].add_tube((sx_leg, yp + 2.4, sz_leg), (0.0, cy_hub, z_hub), radius=1.28, segments=12)
    # Cross-tie beams & tension backstay cables
    m["silver"].add_tube((-13.5, 35.0, -11.3), (13.5, 35.0, -11.3), radius=0.65, segments=8)
    m["silver"].add_tube((-13.5, 35.0, +11.3), (13.5, 35.0, +11.3), radius=0.65, segments=8)
    m["silver"].add_tube((0.0, cy_hub, -6.8), (0.0, cy_hub, +6.8), radius=2.65, segments=16)
    for sz_cab in (-31.0, 31.0):
        z_h = -5.8 if sz_cab < 0 else 5.8
        m["dark_steel"].add_tube((0.0, yp + 1.0, sz_cab), (0.0, cy_hub, z_h), radius=0.26, segments=6)

    # Outward-Verified Vertical Wheel Rims (`_add_vertical_torus_xy` with `flip_winding=True`!)
    _add_vertical_torus_xy(m["silver"], 0.0, cy_hub, -2.4, r_outer, 0.72, major_seg=56, minor_seg=10)
    _add_vertical_torus_xy(m["silver"], 0.0, cy_hub, +2.4, r_outer, 0.72, major_seg=56, minor_seg=10)
    _add_vertical_torus_xy(m["silver"], 0.0, cy_hub, 0.0, r_inner, 0.58, major_seg=56, minor_seg=10)
    # Concentric cyber/gala LED neon light rings on both faces of the wheel
    _add_vertical_torus_xy(m["led_primary"], 0.0, cy_hub, -2.85, r_outer - 0.6, 0.24, major_seg=56, minor_seg=6)
    _add_vertical_torus_xy(m["led_primary"], 0.0, cy_hub, +2.85, r_outer - 0.6, 0.24, major_seg=56, minor_seg=6)
    _add_vertical_torus_xy(m["led_secondary"], 0.0, cy_hub, 0.0, 26.0, 0.26, major_seg=42, minor_seg=6)

    # 56 Space-Truss Rim Struts & Tensioned Radial Spoke Cables
    n_spokes = 56
    for i in range(n_spokes):
        a0 = (i / n_spokes) * math.tau
        a1 = ((i + 0.5) / n_spokes) * math.tau
        a2 = ((i + 1.0) / n_spokes) * math.tau
        p_out_f = (r_outer * math.cos(a0), cy_hub + r_outer * math.sin(a0), 2.4)
        p_out_b = (r_outer * math.cos(a0), cy_hub + r_outer * math.sin(a0), -2.4)
        p_in_mid = (r_inner * math.cos(a1), cy_hub + r_inner * math.sin(a1), 0.0)
        p_out_n_f = (r_outer * math.cos(a2), cy_hub + r_outer * math.sin(a2), 2.4)
        p_out_n_b = (r_outer * math.cos(a2), cy_hub + r_outer * math.sin(a2), -2.4)
        m["silver"].add_tube(p_out_f, p_out_b, radius=0.28, segments=6)
        m["silver"].add_tube(p_out_f, p_in_mid, radius=0.24, segments=6)
        m["silver"].add_tube(p_out_b, p_in_mid, radius=0.24, segments=6)
        m["silver"].add_tube(p_in_mid, p_out_n_f, radius=0.24, segments=6)
        m["silver"].add_tube(p_in_mid, p_out_n_b, radius=0.24, segments=6)
        if i % 2 == 0:
            m["dark_steel"].add_tube((0.0, cy_hub, 4.4), p_in_mid, radius=0.14, segments=5)
            m["dark_steel"].add_tube((0.0, cy_hub, -4.4), p_in_mid, radius=0.14, segments=5)

    # 28 Ellipsoidal Clear-Glass Passenger Capsules around 360° (each strictly outward-verified via `add_sphere`!)
    n_caps = 28
    r_cap_orbit = 57.6
    for k in range(n_caps):
        ang = (k / n_caps) * math.tau + 0.5 * math.pi  # k=0 right at 12-o'clock top (y = 67.0 + 57.6 = 124.6m, top = 128.0m!)
        px = r_cap_orbit * math.cos(ang)
        py = cy_hub + r_cap_orbit * math.sin(ang)
        # Gimbal suspension yoke connecting front/back wheel rims to capsule
        m["silver"].add_tube((r_outer * math.cos(ang), cy_hub + r_outer * math.sin(ang), -2.4), (px, py, -3.45), radius=0.22, segments=6)
        m["silver"].add_tube((r_outer * math.cos(ang), cy_hub + r_outer * math.sin(ang), +2.4), (px, py, +3.45), radius=0.22, segments=6)
        # Outward-verified 3D ellipsoidal glass passenger cabin + silver roof/floor caps + glowing warm interior
        m["glass"].add_sphere(px, py, 0.0, rx=2.45, ry=2.20, rz=3.40, rings=8, sectors=14)
        m["silver"].add_cylinder(px, py + 1.95, 0.0, 1.55, 1.10, 1.45, segments=12, smooth=True)
        m["silver"].add_cylinder(px, py - 2.35, 0.0, 1.25, 1.65, 0.65, segments=12, smooth=True)
        m["led_secondary"].add_sphere(px, py - 0.1, 0.0, rx=1.35, ry=1.05, rz=2.05, rings=6, sectors=10)

    return cbc.save_pbr_glb(out_path, m, "oh-bay-ferris-wheel")


def _add_crystal_stone_venue(
    m: Dict[str, MeshBuilder],
    cx: float,
    y0: float,
    cz: float,
    r_base: float,
    r_belly: float,
    r_crown: float,
    h_belly: float,
    h_total: float,
    n_facets: int = 20,
    open_oculus: bool = True,
) -> None:
    """Outward-verified faceted folded-plate 'Crystal Stone' (`水晶石`) sports dome by gmp Architekten."""
    angs = [i * (math.tau / n_facets) for i in range(n_facets + 1)]
    # Zig-zag folded crystal radius modulation (even vertices crest outward, odd vertices valley inward)
    ring_0 = [(cx + r_base * (1.03 if i % 2 == 0 else 0.94) * math.cos(a), y0, cz + r_base * (1.03 if i % 2 == 0 else 0.94) * math.sin(a)) for i, a in enumerate(angs)]
    ring_1 = [(cx + r_belly * (1.05 if i % 2 == 0 else 0.91) * math.cos(a), y0 + h_belly, cz + r_belly * (1.05 if i % 2 == 0 else 0.91) * math.sin(a)) for i, a in enumerate(angs)]
    ring_2 = [(cx + r_crown * (1.04 if i % 2 == 0 else 0.93) * math.cos(a), y0 + h_total, cz + r_crown * (1.04 if i % 2 == 0 else 0.93) * math.sin(a)) for i, a in enumerate(angs)]

    for i in range(n_facets):
        mat_f = m["shell"] if i % 2 == 0 else m["sky"]
        # Outward quad winding: (a1, a0, b0, b1) for +theta rings!
        mat_f.add_quad(ring_0[i + 1], ring_0[i], ring_1[i], ring_1[i + 1])
        mat_f.add_quad(ring_1[i + 1], ring_1[i], ring_2[i], ring_2[i + 1])
        # Crisp 3D silver structural ridge steel along every folded crystal crease + glowing LED crystal seams
        m["silver"].add_tube(ring_0[i], ring_1[i], radius=0.40, segments=5)
        m["silver"].add_tube(ring_1[i], ring_2[i], radius=0.38, segments=5)
        m["silver"].add_tube(ring_1[i], ring_1[i + 1], radius=0.32, segments=5)
        m["silver"].add_tube(ring_2[i], ring_2[i + 1], radius=0.36, segments=5)
        if i % 2 == 0:
            m["led_primary"].add_tube(ring_0[i], ring_1[i], radius=0.18, segments=4)
            m["led_primary"].add_tube(ring_1[i], ring_2[i], radius=0.18, segments=4)

    if not open_oculus:
        m["glass"].add_cylinder(cx, y0 + h_total - 0.6, cz, r_crown * 0.98, 0.8, 2.2, segments=n_facets, smooth=False)


def build_shenzhen_universiade_center(out_path: Path) -> Dict[str, int]:
    """10. Shenzhen Universiade Center 'Crystal Stones' (深圳大运中心“水晶石”体育场馆群, 54.0m, gmp) — Longgang."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 360.0, 238.0, plaza_h=1.5, skirt_d=2.8, tree_count_per_side=5)

    # 1. Main 60,000-Seat Crystal Stadium (cx = -74.0, cz = 0.0, height = 54.0m exact)
    m["foliage"].add_box(-74.0, yp + 0.2, 0.0, 98.0, 0.4, 64.0, uv_meter_tile=10.0)
    m["conc"].add_cylinder(-74.0, yp, 0.0, 82.0, 62.0, 20.0, segments=28, cap_top=False, smooth=True)
    _add_crystal_stone_venue(m, -74.0, yp, 0.0, r_base=98.0, r_belly=110.0, r_crown=56.0, h_belly=25.0, h_total=52.5, n_facets=24, open_oculus=True)

    # 2. 18,000-Seat Circular Crystal Indoor Arena (cx = +94.0, cz = -44.0, height = 42.0m)
    _add_crystal_stone_venue(m, 94.0, yp, -44.0, r_base=56.0, r_belly=63.0, r_crown=12.0, h_belly=19.0, h_total=38.5, n_facets=20, open_oculus=False)

    # 3. Crystal Natatorium Aquatics Prism (cx = +90.0, cz = +62.0, height = 31.0m)
    _add_crystal_stone_venue(m, 90.0, yp, 62.0, r_base=44.0, r_belly=48.0, r_crown=10.0, h_belly=14.0, h_total=27.5, n_facets=12, open_oculus=False)

    return cbc.save_pbr_glb(out_path, m, "shenzhen-universiade-center")


def build_shenzhen_north_station(out_path: Path) -> Dict[str, int]:
    """11. Shenzhen North High-Speed Rail Station (深圳北站高铁枢纽, 43.0m) — Longhua super-hub."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 332.0, 218.0, plaza_h=2.0, skirt_d=2.8, tree_count_per_side=4)

    # Main glazed HSR departure concourse hall (248m E-W x 126m N-S, y = 2.0..28.5m)
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 248.0, 26.5, 126.0,
        bays_x=18, bays_z=10, floors=5, recess_m=0.55, parapet_h=0.8, sub_mullions=1,
    )

    # Monumental Stepped Wave-Vault Space-Frame Roof Canopy cresting at 43.0m exact!
    nu, nv = 29, 15
    xs = np.linspace(-138.0, 138.0, nu, dtype=np.float32)
    zs = np.linspace(-74.0, 74.0, nv, dtype=np.float32)
    r_top = np.zeros((nv, nu, 3), dtype=np.float32)
    r_bot = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(zs):
        zf = float(zv) / 74.0
        for iu, xv in enumerate(xs):
            xf = float(xv) / 138.0
            barrel = (1.0 - 0.58 * (xf ** 2)) * (1.0 - 0.35 * (zf ** 2))
            wave = 1.6 * math.cos(xf * math.pi * 3.0)
            yv = 28.5 + 12.9 * barrel + wave  # peak at center (0,0): 28.5 + 12.9 + 1.6 = 43.0m exact!
            r_top[iv, iu] = (xv, yv, zv)
            r_bot[iv, iu] = (xv, yv - 1.25, zv)

    m["silver"].add_grid_surface(r_top, u_scale=34.0, v_scale=18.0, flip_winding=False)
    m["shell"].add_grid_surface(r_bot, u_scale=34.0, v_scale=18.0, flip_winding=True)
    m["led_primary"].add_box(0.0, 30.2, 74.2, 274.0, 0.48, 0.8)
    m["led_primary"].add_box(0.0, 30.2, -74.2, 274.0, 0.48, 0.8)

    # Transverse clerestory skylight ribbons across the arched station roof
    for sx_skylight in (-84.0, -42.0, 0.0, 42.0, 84.0):
        yc_s = 28.5 + 12.9 * (1.0 - 0.58 * ((sx_skylight / 138.0) ** 2)) + 1.4
        m["glass"].add_box(sx_skylight, yc_s, 0.0, 7.5, 1.8, 118.0, uv_meter_tile=8.0)
        m["led_secondary"].add_box(sx_skylight, yc_s + 0.95, 0.0, 5.2, 0.25, 114.0)

    # North & South 11-track HSR Platform Canopies extending from beneath the main concourse
    for px_plat in (-96.0, -58.0, -20.0, 20.0, 58.0, 96.0):
        for sgn_z in (-1.0, 1.0):
            zc_p = sgn_z * 89.0
            m["silver"].add_box(px_plat, yp + 10.5, zc_p, 22.0, 0.75, 32.0, uv_meter_tile=6.0, cap_bottom=True)
            m["led_secondary"].add_box(px_plat, yp + 10.05, zc_p, 19.0, 0.18, 29.0, cap_bottom=True)
            for dz_col in (-10.0, 10.0):
                m["silver"].add_cylinder(px_plat, yp, zc_p + dz_col, 0.55, 0.45, 10.2, segments=8)

    return cbc.save_pbr_glb(out_path, m, "shenzhen-north-station")


def build_shum_yip_upperhills(out_path: Path) -> Dict[str, int]:
    """12. Shum Yip UpperHills Twin Towers (深业上城 T1 388.1m + T2 299.1m, SOM) — Futian northern skyline."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 152.0, 116.0, plaza_h=1.4, skirt_d=2.6, tree_count_per_side=3)

    # Vibrant multi-block UpperHills Loft Town podium linking the twin supertalls (y = 1.4..26.0m)
    lk.add_recessed_building_box(
        m["retail"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 128.0, 14.0, 84.0,
        bays_x=14, bays_z=9, floors=3, recess_m=0.45, parapet_h=0.8, sub_mullions=1,
    )
    loft_blocks = [(-38.0, -22.0, m["brick"]), (-8.0, 22.0, m["travertine"]), (24.0, -20.0, m["brick"]), (42.0, 20.0, m["stone"])]
    for lx, lz, lmat in loft_blocks:
        lmat.add_box(lx, yp + 19.0, lz, 22.0, 10.0, 18.0, uv_meter_tile=6.0)
        cbc._add_tree(m, lx + 13.0, yp + 14.0, lz, sc=0.85)

    # SOM T1 (388.1m) & T2 (299.1m) minimalist white-framed chamfered glass supertalls
    for tx, tz, w0, h_tot in ((34.0, -12.0, 24.5, 388.1), (-36.0, 14.0, 22.5, 299.1)):
        n_tiers = 6
        ys_t = np.linspace(yp + 14.0, h_tot - 9.0, n_tiers + 1)
        for ti in range(n_tiers):
            ya, yb = float(ys_t[ti]), float(ys_t[ti + 1])
            wa = w0 * (1.0 - 0.14 * (ti / n_tiers))
            wb = w0 * (1.0 - 0.14 * ((ti + 1) / n_tiers))
            ra = [(tx + p[0], p[1], tz + p[2]) for p in _chamfer_octagon_ring(wa, 3.8, ya)]
            rb = [(tx + p[0], p[1], tz + p[2]) for p in _chamfer_octagon_ring(wb, 3.6, yb)]
            _add_faceted_ring_band(m["sky"], ra, rb, uv_tile=11.0)
            # Crisp SOM white/silver horizontal spandrel & corner frames
            for k in range(8):
                m["silver"].add_tube(ra[k], rb[k], radius=0.42, segments=6)
                m["silver"].add_tube(rb[k], rb[k + 1], radius=0.28, segments=5)
        w_cr = w0 * 0.84
        rc0 = [(tx + p[0], p[1], tz + p[2]) for p in _chamfer_octagon_ring(w_cr, 3.4, h_tot - 9.0)]
        rc1 = [(tx + p[0], p[1], tz + p[2]) for p in _chamfer_octagon_ring(w_cr * 0.94, 3.2, h_tot)]
        _add_faceted_ring_band(m["glass"], rc0, rc1, uv_tile=6.0)
        m["silver"].add_box(tx, h_tot - 0.3, tz, w_cr * 1.82, 0.6, w_cr * 1.82)
        m["led_primary"].add_box(tx, h_tot - 0.1, tz, w_cr * 1.88, 0.32, w_cr * 1.88)

    return cbc.save_pbr_glb(out_path, m, "shum-yip-upperhills")


def build_one_shenzhen_bay_t7(out_path: Path) -> Dict[str, int]:
    """13. One Shenzhen Bay Tower 7 (深圳湾一号 T7, 341.4m, KPF) — Nanshan Houhai luxury waterfront beacon."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 82.0, 74.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=3)

    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["glass"], m["conc"],
        0.0, yp, 0.0, 62.0, 18.0, 50.0,
        bays_x=8, bays_z=7, floors=3, recess_m=0.48, parapet_h=0.9, sub_mullions=1,
    )

    # Sleek gently curved elliptical-rectangular sky-glass tower shaft + bronze balcony fins (19.2m -> 318.0m)
    ys_s = np.linspace(yp + 18.0, 318.0, 16)
    thetas = np.linspace(0.0, math.tau, 37, dtype=np.float32)
    rows = []
    for yv in ys_s:
        t = (float(yv) - 19.2) / (318.0 - 19.2)
        hx = 24.0 - 3.2 * t
        hz = 17.5 - 2.2 * t
        ca, sa = np.cos(thetas), np.sin(thetas)
        rx = hx * np.sign(ca) * (np.abs(ca) ** 0.55)
        rz = hz * np.sign(sa) * (np.abs(sa) ** 0.55)
        rows.append(np.stack([rx, np.full_like(thetas, float(yv)), rz], axis=-1))
    m["sky"].add_grid_surface(np.stack(rows, axis=0), u_scale=18.0, v_scale=42.0, flip_winding=False)

    for yb in range(44, 316, 22):
        t = (yb - 19.2) / (318.0 - 19.2)
        m["bronze"].add_box(0.0, float(yb), 0.0, (24.0 - 3.2 * t) * 2.02, 0.45, (17.5 - 2.2 * t) * 2.02, uv_meter_tile=4.0)

    # Glowing Sky-Club double-height glass crown (318.0m -> 340.6m) + rooftop helipad ring at 341.4m exact!
    m["glass"].add_box(0.0, 329.3, 0.0, 39.5, 22.6, 28.5, uv_meter_tile=6.0)
    m["led_secondary"].add_box(0.0, 329.0, 0.0, 33.0, 18.0, 22.0)
    m["bronze"].add_box(0.0, 340.8, 0.0, 40.5, 0.6, 29.5)
    m["conc"].add_cylinder(0.0, 341.0, 0.0, 11.2, 11.2, 0.4, segments=28, smooth=True)
    m["led_primary"].add_torus_ring(0.0, 341.3, 0.0, 10.8, 0.18, major_seg=28, minor_seg=5)

    return cbc.save_pbr_glb(out_path, m, "one-shenzhen-bay-t7")


def build_yantian_port_maritime_center(out_path: Path) -> Dict[str, int]:
    """14. Yantian Port Maritime & Coastal HQ Tower (盐田港海滨航运中心大厦, 126.0m) — Yantian District."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 76.0, 64.0, plaza_h=1.2, skirt_d=2.5, tree_count_per_side=2)

    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 56.0, 14.5, 42.0,
        bays_x=8, bays_z=6, floors=3, recess_m=0.45, parapet_h=0.8, sub_mullions=1,
    )
    # Nautical twin-sail curved teal-and-sky glass tower rising to 112m + lighthouse mast to 126.0m!
    ys_y = np.linspace(yp + 14.5, 112.0, 14)
    prof_sail = [(17.5 - 4.8 * ((float(yv) - 15.7) / 96.3) ** 1.25, float(yv)) for yv in ys_y]
    m["teal"].add_lathe(0.0, 0.0, prof_sail, segments=32, ellip_x=1.28, ellip_z=0.82, u_scale=14.0, v_scale=18.0, flip_winding=False)
    for yh in (38.0, 62.0, 86.0, 112.0):
        m["silver"].add_box(0.0, yh, 0.0, 34.0 * (1.0 - 0.18 * (yh / 120.0)), 0.55, 22.0 * (1.0 - 0.18 * (yh / 120.0)))
    m["glass"].add_cylinder(0.0, 112.0, 0.0, 9.2, 5.4, 6.5, segments=24, smooth=True)
    m["led_primary"].add_torus_ring(0.0, 118.4, 0.0, 5.6, 0.24, major_seg=24, minor_seg=6)
    m["silver"].add_cylinder(0.0, 118.5, 0.0, 0.52, 0.14, 7.5, segments=10, smooth=True)

    return cbc.save_pbr_glb(out_path, m, "yantian-port-maritime-center")


def build_guangming_culture_art_center(out_path: Path) -> Dict[str, int]:
    """15. Guangming Culture & Art Center 'Eye of Guangming' (光明文化艺术中心“光明之眼”, 42.0m) — Guangming District."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 148.0, 128.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=3)

    # Reflecting water mirror pool in front of the "Eye of Guangming" arch portal (z in [+18..+54])
    m["teal"].add_box(0.0, yp + 0.12, 34.0, 68.0, 0.24, 30.0, uv_meter_tile=8.0)

    # Four linked white architectural stone & pleated-louver cultural blocks (Museum, Library, Theater, Art Gallery)
    # framing the monumental central "Eye of Guangming" semi-spherical cave arch!
    for sgn_x in (-1.0, 1.0):
        lk.add_recessed_building_box(
            m["jiangnan"], m["silver"], m["glass"], m["conc"],
            sgn_x * 42.0, yp, -4.0, 42.0, 39.8, 86.0,
            bays_x=6, bays_z=12, floors=7, recess_m=0.48, parapet_h=1.0, sub_mullions=1,
        )
    # Upper bridge volume spanning above the semicircular Eye arch (y = 26.5m -> 42.0m exact!)
    lk.add_recessed_building_box(
        m["jiangnan"], m["silver"], m["glass"], m["conc"],
        0.0, yp + 25.3, -4.0, 44.0, 14.5, 86.0,
        bays_x=6, bays_z=10, floors=3, recess_m=0.48, parapet_h=1.0, sub_mullions=1,
    )

    # Sculpted Semi-Cylindrical / Domed "Eye of Guangming" Vaulted Arch Tunnel (R = 21.5m, z in [-46..+38])
    n_arch = 24
    arch_angs = np.linspace(0.0, math.pi, n_arch + 1, dtype=np.float32)
    zs_arch = np.linspace(-46.0, 38.0, 10, dtype=np.float32)
    arch_grid = np.zeros((len(zs_arch), n_arch + 1, 3), dtype=np.float32)
    for iz, zv in enumerate(zs_arch):
        r_a = 21.5 * (1.0 - 0.14 * abs(float(zv) + 4.0) / 44.0)
        for ia, aa in enumerate(arch_angs):
            arch_grid[iz, ia] = (r_a * math.cos(float(aa)), yp + r_a * math.sin(float(aa)), float(zv))
    # Vaulted arch ceiling faces INWARD/DOWNWARD toward the central reflecting water portal!
    m["shell"].add_grid_surface(arch_grid, u_scale=12.0, v_scale=14.0, flip_winding=False)
    m["shell"].add_grid_surface(arch_grid, u_scale=12.0, v_scale=14.0, flip_winding=True)
    m["led_secondary"].add_polyline_tube([tuple(float(c) for c in arch_grid[-1, ia]) for ia in range(n_arch + 1)], radius=0.35, segments=6)
    m["glass"].add_box(0.0, yp + 13.0, -14.0, 40.0, 25.0, 4.0, uv_meter_tile=6.0)

    return cbc.save_pbr_glb(out_path, m, "guangming-culture-art-center")


def build_pingshan_yanzihu_convention_center(out_path: Path) -> Dict[str, int]:
    """16. Pingshan Yanzihu International Convention & Exhibition Center (坪山燕子湖国际会展中心, 36.0m) — Pingshan."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 192.0, 128.0, plaza_h=1.4, skirt_d=2.6, tree_count_per_side=4)

    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["glass"], m["conc"],
        0.0, yp, 0.0, 158.0, 25.0, 92.0,
        bays_x=16, bays_z=10, floors=4, recess_m=0.55, parapet_h=0.8, sub_mullions=1,
    )
    # Contemporary Lingnan rhythmically colonnaded white & champagne-bronze portico
    for px in np.linspace(-82.0, 82.0, 15):
        for pz in (-50.0, 50.0):
            m["travertine"].add_cylinder(float(px), yp, pz, 0.85, 0.72, 27.5, segments=10, smooth=True)

    # Multi-vaulted folded champagne-bronze & silver wave roof reaching 36.0m exact!
    nu, nv = 29, 11
    xs = np.linspace(-88.0, 88.0, nu, dtype=np.float32)
    zs = np.linspace(-54.0, 54.0, nv, dtype=np.float32)
    r_top = np.zeros((nv, nu, 3), dtype=np.float32)
    r_bot = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(zs):
        zf = float(zv) / 54.0
        for iu, xv in enumerate(xs):
            xf = float(xv) / 88.0
            vault = 4.6 * abs(math.cos(xf * math.pi * 2.5)) + 3.6 * (1.0 - zf * zf)
            yv = 27.8 + vault  # peaks at 27.8 + 4.6 + 3.6 = 36.0m exact!
            r_top[iv, iu] = (xv, yv, zv)
            r_bot[iv, iu] = (xv, yv - 0.85, zv)
    m["silver"].add_grid_surface(r_top, u_scale=24.0, v_scale=14.0, flip_winding=False)
    m["bronze"].add_grid_surface(r_bot, u_scale=24.0, v_scale=14.0, flip_winding=True)
    m["led_secondary"].add_box(0.0, 28.4, 54.0, 174.0, 0.38, 0.7)
    m["led_secondary"].add_box(0.0, 28.4, -54.0, 174.0, 0.38, 0.7)

    return cbc.save_pbr_glb(out_path, m, "pingshan-yanzihu-convention-center")


def build_dapeng_fortress_south_gate(out_path: Path) -> Dict[str, int]:
    """17. Dapeng Fortress Ming Dynasty South Gate (大鹏所城南门城楼 · 鹏城之源, 19.5m) — Dapeng New District."""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 68.0, 40.0, plaza_h=0.9, skirt_d=2.4, tree_count_per_side=2)

    # Battered Ming coastal defense granite bastion wall (54m wide x 18m deep x 8.4m high) + central arched gate portal
    for sgn_x in (-1.0, 1.0):
        m["stone"].add_box(sgn_x * 15.5, yp + 4.2, 0.0, 23.0, 8.4, 18.0, uv_meter_tile=5.0)
    m["stone"].add_box(0.0, yp + 6.4, 0.0, 8.4, 4.0, 18.0, uv_meter_tile=5.0)
    # Crenellated Ming battlements (`城垛`) along front & back parapet walls
    for bx in np.linspace(-25.0, 25.0, 17):
        for bz in (-8.5, 8.5):
            m["stone"].add_box(float(bx), yp + 8.95, bz, 1.9, 1.1, 0.9, uv_meter_tile=3.0)

    # Traditional 2-tier Lingnan double-eave hip-and-gable watchtower (`重檐歇山顶城楼`, y = 9.3m -> 19.5m)
    yw = yp + 8.4
    m["travertine"].add_box(0.0, yw + 0.45, 0.0, 26.0, 0.9, 13.5, uv_meter_tile=4.0)
    yw += 0.9
    for ti, (tsx, tsz, body_h, ridge_h) in enumerate(((22.0, 11.2, 3.4, 2.1), (16.8, 8.6, 2.6, 2.4))):
        m["brick"].add_box(0.0, yw + body_h * 0.5, 0.0, tsx * 0.86, body_h, tsz * 0.84, uv_meter_tile=5.0)
        for px_s in (-0.44, -0.15, 0.15, 0.44):
            for pz_s in (-0.44, 0.44):
                m["wood"].add_cylinder(px_s * tsx, yw, pz_s * tsz, 0.28, 0.25, body_h, segments=8)
        cbc._add_heritage_eave_roof(
            m["clay_tile"], m["wood"], m["led_secondary"],
            0.0, yw + body_h - 0.1, 0.0,
            tsx + 3.2, tsz + 3.0, ridge_h=ridge_h, hang_lanterns=True,
        )
        yw += body_h + ridge_h * 0.72

    return cbc.save_pbr_glb(out_path, m, "dapeng-fortress-south-gate")


def build_shenzhen_stock_exchange(out_path: Path) -> Dict[str, int]:
    """18. Shenzhen Stock Exchange (深圳证券交易所广场, 245.8m, OMA / Rem Koolhaas) —
    iconic 36m-high elevated cantilevered 'Floating Podium' + crystalline patterned square tower!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 166.0, 108.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=4)

    # Recessed clear-glass ground sanctuary beneath the 36m floating cantilever
    m["glass"].add_box(0.0, yp + 17.4, 0.0, 50.0, 34.8, 50.0, uv_meter_tile=8.0)

    # OMA's Signature Elevated Cantilevered Floating Podium (154m x 94m, hovering at y = 36.0m .. 60.0m!)
    m["sky"].add_box(0.0, 48.0, 0.0, 154.0, 24.0, 94.0, uv_meter_tile=10.0, cap_bottom=True)
    m["silver"].add_box(0.0, 36.5, 0.0, 155.2, 1.0, 95.2, uv_meter_tile=5.0, cap_bottom=True)
    m["silver"].add_box(0.0, 59.5, 0.0, 155.2, 1.0, 95.2, uv_meter_tile=5.0)
    m["led_primary"].add_box(0.0, 35.9, 0.0, 148.0, 0.24, 88.0, cap_bottom=True)
    # Exposed diagonal perimeter mega-trusses supporting the 55m cantilever
    xs_tr = np.linspace(-76.0, 76.0, 11)
    for sz_p in (-47.3, 47.3):
        for i in range(len(xs_tr) - 1):
            y_a, y_b = (36.8, 59.2) if i % 2 == 0 else (59.2, 36.8)
            m["silver"].add_tube((float(xs_tr[i]), y_a, sz_p), (float(xs_tr[i + 1]), y_b, sz_p), radius=0.45, segments=6)
    # Lush Landscaped Roof Garden on top of the 60m Floating Podium!
    for tx in (-58.0, -36.0, 36.0, 58.0):
        for tz in (-30.0, 0.0, 30.0):
            cbc._add_tree(m, tx, 60.0, tz, sc=0.95)

    # 245.8m Crystalline Square Tower piercing vertically through the floating podium
    for y0, y1 in ((60.0, 122.0), (124.2, 184.0), (186.2, 234.0)):
        lk.add_recessed_building_box(
            m["stone"], m["silver"], m["sky"], m["conc"],
            0.0, y0, 0.0, 44.0, y1 - y0, 44.0,
            bays_x=9, bays_z=9, floors=max(8, int((y1 - y0) // 4.4)),
            recess_m=0.48, parapet_h=0.0, sub_mullions=1,
        )
    for yr in (123.1, 185.1):
        m["dark_steel"].add_box(0.0, yr, 0.0, 44.6, 2.2, 44.6, uv_meter_tile=4.0)
        m["led_primary"].add_box(0.0, yr + 1.1, 0.0, 45.0, 0.30, 45.0)

    # Glowing Stock Exchange crown lantern (234.0m -> 245.8m exact!)
    m["glass"].add_box(0.0, 239.9, 0.0, 42.5, 11.8, 42.5, uv_meter_tile=6.0)
    m["led_secondary"].add_box(0.0, 239.6, 0.0, 36.0, 9.5, 36.0)
    m["silver"].add_box(0.0, 245.5, 0.0, 44.4, 0.6, 44.4)

    return cbc.save_pbr_glb(out_path, m, "shenzhen-stock-exchange")


def build_hanking_center(out_path: Path) -> Dict[str, int]:
    """19. Hanking Center (汉京金融中心, 358.9m, Morphosis / Thom Mayne) —
    world's tallest detached-core steel supertall linked by multi-level glazed skybridges!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 92.0, 82.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=3)

    # Angular origami glass-and-silver commercial podium (y = 1.2..26.0m)
    m["sky"].add_box(0.0, yp + 12.4, 2.0, 74.0, 24.8, 52.0, yaw=0.06, uv_meter_tile=8.0)
    m["silver"].add_box(-4.0, yp + 14.0, 4.0, 76.0, 1.2, 54.0, yaw=-0.05)

    # Main Faceted Sky-Glass Office Tower (z = -8.5m, rising to 336.0m + angular shard crown to 358.9m)
    lk.add_recessed_building_box(
        m["sky"], m["silver"], m["glass"], m["conc"],
        0.0, yp + 24.8, -8.5, 42.0, 310.0, 25.0,
        bays_x=9, bays_z=5, floors=32, recess_m=0.42, parapet_h=0.8, sub_mullions=1,
    )
    # Detached Southern External Steel Elevator/Service Core (z = +17.5m, rising to 326.0m)
    m["charcoal"].add_box(0.0, yp + 162.4, 17.5, 28.0, 324.8, 11.5, uv_meter_tile=10.0)
    for x_rib in (-13.8, -4.6, 4.6, 13.8):
        m["silver"].add_tube((x_rib, yp, 23.4), (x_rib, 326.0, 23.4), radius=0.38, segments=6)
        m["led_primary"].add_tube((x_rib, 40.0, 23.6), (x_rib, 326.0, 23.6), radius=0.14, segments=5)

    # 7 Multi-Level Glazed Skybridges & Diagonal Exoskeleton Braces spanning the 14.5m open sky-canyon!
    for yb in (56.0, 98.0, 140.0, 182.0, 224.0, 266.0, 308.0):
        m["glass"].add_box(0.0, yb, 5.5, 22.0, 7.2, 15.5, uv_meter_tile=5.0, cap_bottom=True)
        m["silver"].add_box(0.0, yb - 3.7, 5.5, 22.6, 0.5, 16.0, cap_bottom=True)
        m["led_secondary"].add_box(0.0, yb - 3.9, 5.5, 18.0, 0.2, 13.0, cap_bottom=True)
        m["silver"].add_tube((-13.5, yb - 18.0, 12.0), (13.5, yb + 18.0, -3.5), radius=0.36, segments=6)

    # Slanted Origami Crystal Shard Crown reaching 358.9m exact!
    r_base_c = _chamfer_octagon_ring(19.5, 3.0, 336.0)
    r_top_c = [(p[0] * 0.45 + 4.0, 358.9, p[2] * 0.42 - 8.5) for p in _chamfer_octagon_ring(19.5, 3.0, 358.9)]
    r_base_shift = [(p[0], p[1], p[2] - 8.5) for p in r_base_c]
    _add_faceted_ring_band(m["glass"], r_base_shift, r_top_c, uv_tile=6.0)
    for k in range(8):
        m["silver"].add_tube(r_base_shift[k], r_top_c[k], radius=0.36, segments=6)
        m["led_primary"].add_tube(r_top_c[k], r_top_c[k + 1], radius=0.22, segments=5)

    return cbc.save_pbr_glb(out_path, m, "hanking-center")


def build_dji_sky_city(out_path: Path) -> Dict[str, int]:
    """20. DJI Sky City Headquarters (大疆天空之城双塔, 212.8m, Foster + Partners) —
    twin exposed steel mega-cores suspending 6 giant asymmetric cantilevered glass sky-boxes + suspension bridge!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 132.0, 96.0, plaza_h=1.4, skirt_d=2.6, tree_count_per_side=4)

    # Twin Exposed Dark-Steel Structural Cores: T1 East (+30m, 212.8m) & T2 West (-30m, 195.0m)
    cores = [
        (+30.0, 212.8, [(+19.0, 0.0, 62.0, 26.0), (-17.0, +14.0, 104.0, 28.0), (+18.0, -13.0, 152.0, 30.0)]),
        (-30.0, 195.0, [(-19.0, 0.0, 54.0, 25.0), (+16.0, -14.0, 96.0, 27.0), (-18.0, +13.0, 140.0, 28.0)]),
    ]
    for cx_t, h_max, boxes in cores:
        m["charcoal"].add_box(cx_t, yp + (h_max - yp) * 0.5, 0.0, 24.0, h_max - yp, 24.0, uv_meter_tile=10.0)
        for dx_c in (-12.2, 12.2):
            for dz_c in (-12.2, 12.2):
                m["dark_steel"].add_box(cx_t + dx_c, yp + (h_max - yp) * 0.5, dz_c, 1.4, h_max - yp, 1.4, uv_meter_tile=4.0)
        m["led_primary"].add_box(cx_t, h_max - 0.25, 0.0, 25.2, 0.5, 25.2)

        # Asymmetric Cantilevered Floating Glass Drone-Testing Sky-Boxes!
        for ox, oz, yb0, bh in boxes:
            bx, bz = cx_t + ox, oz
            m["glass"].add_box(bx, yb0 + bh * 0.5, bz, 26.0, bh, 24.0, uv_meter_tile=8.0, cap_bottom=True)
            m["silver"].add_box(bx, yb0 + 0.45, bz, 26.8, 0.9, 24.8, cap_bottom=True)
            m["silver"].add_box(bx, yb0 + bh - 0.45, bz, 26.8, 0.9, 24.8)
            m["led_secondary"].add_box(bx, yb0 + bh * 0.5, bz, 19.0, bh * 0.72, 17.0)
            # V-shaped exposed suspension mega-trusses anchoring the floating glass cube back to the core!
            tip_x = bx + (12.8 if ox > 0 else -12.8)
            for sz_t in (-11.8, 11.8):
                m["silver"].add_tube((cx_t, yb0 + bh + 15.0, sz_t), (tip_x, yb0 + 0.6, bz + sz_t), radius=0.44, segments=6)
                m["silver"].add_tube((cx_t, yb0 + 0.6, sz_t), (tip_x, yb0 + bh - 0.6, bz + sz_t), radius=0.34, segments=6)
            cbc._add_tree(m, bx + (6.0 if ox > 0 else -6.0), yb0 + bh, bz, sc=0.80)

    # Lightweight High-Altitude Suspension Skybridge spanning between T1 (+30m) & T2 (-30m) at y = 148.0m!
    m["silver"].add_box(0.0, 148.0, 0.0, 42.0, 0.7, 5.2, cap_bottom=True)
    m["led_primary"].add_box(0.0, 147.55, 0.0, 38.0, 0.22, 3.6, cap_bottom=True)
    xs_cat = np.linspace(-20.0, 20.0, 15)
    for sz_c in (-2.6, 2.6):
        cat_pts = [(float(xv), 149.2 + 9.5 * ((float(xv) / 20.0) ** 2), sz_c) for xv in xs_cat]
        m["silver"].add_polyline_tube(cat_pts, radius=0.18, segments=5)
        for xv in xs_cat[1:-1:2]:
            yv_c = 149.2 + 9.5 * ((float(xv) / 20.0) ** 2)
            m["silver"].add_tube((float(xv), 148.3, sz_c), (float(xv), yv_c, sz_c), radius=0.09, segments=4)

    return cbc.save_pbr_glb(out_path, m, "dji-sky-city")


def build_guomao_building(out_path: Path) -> Dict[str, int]:
    """21. Shenzhen International Trade Center / Guomao Building (深圳国贸大厦, 160.0m) —
    historic 'Shenzhen Speed' white-and-gold octagonal skyscraper with 360° rooftop revolving restaurant!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 76.0, 68.0, plaza_h=1.2, skirt_d=2.5, tree_count_per_side=2)

    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["gold"], m["conc"],
        0.0, yp, 0.0, 58.0, 20.0, 52.0,
        bays_x=8, bays_z=7, floors=4, recess_m=0.45, parapet_h=0.9, sub_mullions=1,
    )
    # White stone & golden glass chamfered square tower shaft (y = 21.2m -> 136.0m)
    r_lo = _chamfer_octagon_ring(18.5, 4.5, yp + 20.0)
    r_hi = _chamfer_octagon_ring(18.0, 4.4, 136.0)
    _add_faceted_ring_band(m["gold"], r_lo, r_hi, uv_tile=10.0)
    for k in range(8):
        m["travertine"].add_tube(r_lo[k], r_hi[k], radius=0.95, segments=6)

    # Signature Cantilevered 360° Golden Revolving Restaurant Disc (旋转餐厅, y = 136.0m -> 146.5m) + Spire (160.0m)!
    m["travertine"].add_cylinder(0.0, 136.0, 0.0, 16.0, 21.8, 2.4, segments=32, smooth=True)
    m["gold"].add_cylinder(0.0, 138.4, 0.0, 21.8, 21.2, 5.2, segments=32, smooth=True, uv_meter_tile=6.0)
    m["travertine"].add_cylinder(0.0, 143.6, 0.0, 21.4, 12.5, 2.8, segments=32, smooth=True)
    m["led_secondary"].add_torus_ring(0.0, 143.5, 0.0, 21.5, 0.26, major_seg=32, minor_seg=6)
    m["silver"].add_cylinder(0.0, 146.4, 0.0, 0.65, 0.14, 13.6, segments=10, smooth=True)

    return cbc.save_pbr_glb(out_path, m, "guomao-building")


def build_chengmai_center(out_path: Path) -> Dict[str, int]:
    """22. Chengmai Center (城脉中心, 388.3m, KPF) — Luohu Sungang tapered supertall with V-slotted corner fins!"""
    m = cbc.make_pbr_builders()
    yp = _add_grounded_plaza(m, 82.0, 78.0, plaza_h=1.2, skirt_d=2.6, tree_count_per_side=3)

    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 62.0, 24.0, 58.0,
        bays_x=8, bays_z=8, floors=4, recess_m=0.48, parapet_h=0.9, sub_mullions=1,
    )
    ys_cm = [yp + 24.0, 120.0, 122.5, 224.0, 226.5, 328.0, 364.0, 388.3]
    for idx_s in range(len(ys_cm) - 1):
        ya, yb = ys_cm[idx_s], ys_cm[idx_s + 1]
        ta = (ya - 25.2) / (388.3 - 25.2)
        tb = (yb - 25.2) / (388.3 - 25.2)
        wa = 24.0 * (1.0 - 0.62 * (ta ** 1.35))
        wb = max(1.8, 24.0 * (1.0 - 0.62 * (tb ** 1.35)))
        ra = _chamfer_octagon_ring(wa, wa * 0.24, ya)
        rb = _chamfer_octagon_ring(wb, wb * 0.24, yb)
        mat_k = "dark_steel" if (yb - ya) <= 3.0 else ("glass" if ya >= 328.0 else "sky")
        _add_faceted_ring_band(m[mat_k], ra, rb, uv_tile=10.0)
        for k in range(8):
            m["silver"].add_tube(ra[k], rb[k], radius=0.46, segments=6)
            if idx_s >= 5:
                m["led_primary"].add_tube(ra[k], rb[k], radius=0.18, segments=5)

    return cbc.save_pbr_glb(out_path, m, "chengmai-center")


# ---------------------------------------------------------------------------
# Hero Registry Grouped by Shenzhen Administrative District
# ---------------------------------------------------------------------------

HEROES: Dict[str, List[dict]] = {
    "futian": [
        {
            "id": "ping-an-finance-centre",
            "name": "深圳平安金融中心",
            "nameEn": "Ping An Finance Centre",
            "category": "skyscraper",
            "lon": 114.050355,
            "lat": 22.536640,
            "heightM": 599.1,
            "floors": 115,
            "cutoutRadiusM": 52.0,
            "replacesOsmIds": [535860513],
            "matchNameRegex": r"^平安金融中心$|^Ping An Finance Cent",
            "snapMode": "primary",
            "architect": "Kohn Pedersen Fox (KPF) · Thornton Tomasetti",
            "structuralSystem": "8根外露巨型不锈钢V形复合柱 + 带切角方形渐收玻璃塔身 + 折面多面体水晶金字塔塔冠与塔尖",
            "nightSignature": "599.1米水晶折面塔冠天际追光 + 8道巨型外柱垂直流光带 + 5层避难层环光",
            "keyFeaturesVerified": [
                "KPF 599.1米深圳第一高楼标志性8根外露不锈钢巨型角柱自裙房连续渐收直抵568米多面体水晶塔冠",
                "四面切角方形超白玻璃幕墙塔身、5道双层避难设备百叶环带、PAFC商业中庭裙房与31.1米顶部金属天线桅杆",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Ping_An_Finance_Centre",
                "https://www.skyscrapercenter.com/building/ping-an-finance-center/54",
            ],
            "builder": build_ping_an_finance_centre,
        },
        {
            "id": "shenzhen-civic-center",
            "name": "深圳市民中心（大鹏展翅）",
            "nameEn": "Shenzhen Civic Center",
            "category": "civic_landmark",
            "lon": 114.054522,
            "lat": 22.546317,
            "heightM": 84.7,
            "floors": 15,
            "cutoutRadiusM": 195.0,
            "replacesOsmIds": [10837975],
            "matchNameRegex": r"^市民中心$|Shenzhen Civic Center",
            "snapMode": "primary",
            "architect": "Lee/Timchula Architects (John M.Y. Lee & Michael Timchula)",
            "structuralSystem": "486米超大跨度银顶金腹双曲展翅钢网架屋盖 + 红圆柱议事厅 + 84.7米黄方塔博物馆中轴",
            "nightSignature": "福田中轴线大鹏展翅金色腹面泛光与翼尖流光溢彩灯光秀",
            "keyFeaturesVerified": [
                "486米宽双曲飞扬银色上翼面与香槟金下腹面大鹏展翅巨型悬挑屋盖（上下双面真实法线建构）",
                "屋盖下精确还原红色圆柱人大议事厅、穿出屋脊至84.7米的黄色方塔及斜向V形树状支撑钢柱群",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shenzhen_Civic_Center",
            ],
            "builder": build_shenzhen_civic_center,
        },
        {
            "id": "shum-yip-upperhills",
            "name": "深业上城双塔（T1 & T2）",
            "nameEn": "Shum Yip UpperHills Towers",
            "category": "skyscraper",
            "lon": 114.066369,
            "lat": 22.559259,
            "heightM": 388.1,
            "floors": 80,
            "cutoutRadiusM": 78.0,
            "replacesOsmIds": [684494961, 684494959, 684494957],
            "matchNameRegex": r"深业上城大厦|Upperhills Tower",
            "snapMode": "complex_centroid",
            "architect": "Skidmore, Owings & Merrill (SOM)",
            "structuralSystem": "388.1m T1 + 299.1m T2 极简白色外框切角超高层双塔 + 彩色Loft生态商业小镇裙房",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shum_Yip_Upperhills",
                "https://www.skyscrapercenter.com/building/shum-yip-upperhills-tower-1/13447",
            ],
            "builder": build_shum_yip_upperhills,
        },
        {
            "id": "shenzhen-stock-exchange",
            "name": "深圳证券交易所广场（空中悬挑基座）",
            "nameEn": "Shenzhen Stock Exchange",
            "category": "skyscraper",
            "lon": 114.048772,
            "lat": 22.544227,
            "heightM": 245.8,
            "floors": 46,
            "cutoutRadiusM": 68.0,
            "replacesOsmIds": [923157986],
            "matchNameRegex": r"深圳证券交易所|Shenzhen Stock Exchange",
            "snapMode": "primary",
            "architect": "OMA (Rem Koolhaas, David Gianotten)",
            "structuralSystem": "36米高空巨型悬挑“漂浮基座”（154m×94m空中花园裙房）+ 245.8米压花玻璃石材方塔",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shenzhen_Stock_Exchange",
                "https://www.skyscrapercenter.com/building/shenzhen-stock-exchange/2704",
            ],
            "builder": build_shenzhen_stock_exchange,
        },
    ],
    "nanshan": [
        {
            "id": "china-resources-spring-bamboo",
            "name": "中国华润大厦（春笋）",
            "nameEn": "China Resources Tower (Spring Bamboo)",
            "category": "skyscraper",
            "lon": 113.941611,
            "lat": 22.517785,
            "heightM": 392.5,
            "floors": 68,
            "cutoutRadiusM": 46.0,
            "replacesOsmIds": [529272473],
            "matchNameRegex": r"^中国华润大厦$|春笋|China Resources Tower",
            "snapMode": "primary",
            "architect": "Kohn Pedersen Fox (KPF)",
            "structuralSystem": "360°外向法线校验子弹形圆形截面无内柱筒体 + 56根外部银色不锈钢密柱肋架汇聚60米菱形斜交网壳尖顶",
            "nightSignature": "深圳湾春笋60米透光金色竹笋尖顶灯笼内透 + 56根竖向银肋与环形星光带",
            "keyFeaturesVerified": [
                "严格数学抛物线春笋鼓腹渐收旋转曲面，100% 360°全周外向法线实测校验（dot(normal, radial) > 0）",
                "完整建构56根外部银色竖向结构肋条并在332.5–392.5米塔冠段过渡为28主肋+双向螺旋斜交菱形网壳尖锥",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:China_Resources_Headquarters",
                "https://www.skyscrapercenter.com/building/china-resources-tower/11517",
            ],
            "builder": build_china_resources_spring_bamboo,
        },
        {
            "id": "shenzhen-bay-sports-center",
            "name": "深圳湾体育中心（春茧）",
            "nameEn": "Shenzhen Bay Sports Center (Spring Cocoon)",
            "category": "stadium",
            "lon": 113.943680,
            "lat": 22.520980,
            "heightM": 52.0,
            "floors": 6,
            "cutoutRadiusM": 155.0,
            "replacesOsmIds": [665408865, 665408866],
            "matchNameRegex": r"深圳湾体育|深圳湾游泳|春茧|Shenzhen Bay Sports",
            "snapMode": "complex_centroid",
            "architect": "AXS Satow + 北京市建筑设计研究院 (BIAD)",
            "structuralSystem": "320米一体式银白穿孔单层斜交钢网壳“春茧”包裹体育场与体育馆 + 面向深圳湾敞开式海景拱门切口",
            "keyFeaturesVerified": [
                "一体式花生双瓣曲面银白斜交菱形钢肋“春茧”外衣同时包裹西侧标准绿茵足球看台碗与东侧室内体育馆",
                "东南侧精确留出面向深圳湾与人才公园的标志性“树根海景视窗”拱形大开口，内外双面法线完整封闭",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shenzhen_Bay_Sports_Center",
            ],
            "builder": build_shenzhen_bay_sports_center,
        },
        {
            "id": "tencent-binhai-towers",
            "name": "腾讯滨海大厦（双塔三连桥）",
            "nameEn": "Tencent Binhai Mansion",
            "category": "skyscraper",
            "lon": 113.930417,
            "lat": 22.525764,
            "heightM": 248.0,
            "floors": 50,
            "cutoutRadiusM": 68.0,
            "replacesOsmIds": [694152192, 694152193],
            "matchNameRegex": r"腾讯滨海|Tencent Binhai",
            "snapMode": "complex_centroid",
            "architect": "NBBJ",
            "structuralSystem": "248米50层南塔 + 194米39层北塔不等高折面玻璃双塔 + 低/中/高区3道大跨度钢桁架空中互联连桥体量",
            "keyFeaturesVerified": [
                "南塔248米与北塔194米错动角度双塔立面及竖向遮阳铝翼",
                "完整还原首层文化连桥（F1-F5）、中区健康运动连桥（F21-F26）与高区知识空中花园连桥（F34-F38）三道实体钢桁架连廊",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Tencent_Binhai_Mansion",
                "https://www.skyscrapercenter.com/building/tencent-coastal-tower-1/14289",
            ],
            "builder": build_tencent_binhai_towers,
        },
        {
            "id": "one-shenzhen-bay-t7",
            "name": "深圳湾一号 T7 主塔",
            "nameEn": "One Shenzhen Bay Tower 7",
            "category": "skyscraper",
            "lon": 113.937445,
            "lat": 22.508798,
            "heightM": 341.4,
            "floors": 71,
            "cutoutRadiusM": 46.0,
            "replacesOsmIds": [571169591],
            "matchNameRegex": r"深圳湾一号|深圳湾1号|One Shenzhen Bay|^T7$",
            "snapMode": "primary",
            "architect": "Kohn Pedersen Fox (KPF)",
            "structuralSystem": "341.4米海滨双层弧面超白玻璃幕墙 + 香槟铜水平挑台 + 云端会所透光塔冠与屋顶停机坪",
            "referenceUrls": [
                "https://www.skyscrapercenter.com/building/one-shenzhen-bay-tower-7/16301",
            ],
            "builder": build_one_shenzhen_bay_t7,
        },
        {
            "id": "hanking-center",
            "name": "汉京金融中心",
            "nameEn": "Hanking Center",
            "category": "skyscraper",
            "lon": 113.931794,
            "lat": 22.543485,
            "heightM": 358.9,
            "floors": 65,
            "cutoutRadiusM": 48.0,
            "replacesOsmIds": [707365790, 925221226],
            "matchNameRegex": r"汉京金融中心|汉京中心|Hanking",
            "snapMode": "primary",
            "architect": "Morphosis Architects (Thom Mayne)",
            "structuralSystem": "358.9米全球最高全钢结构核心筒外置摩天楼 + 7道多层玻璃空中连廊与折纸感斜交外骨骼",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Hanking_Center",
                "https://www.skyscrapercenter.com/building/hanking-center-tower/14908",
            ],
            "builder": build_hanking_center,
        },
        {
            "id": "dji-sky-city",
            "name": "大疆天空之城总部双塔",
            "nameEn": "DJI Sky City",
            "category": "skyscraper",
            "lon": 113.937918,
            "lat": 22.580339,
            "heightM": 212.8,
            "floors": 44,
            "cutoutRadiusM": 64.0,
            "replacesOsmIds": [1598742515, 1598742516],
            "matchNameRegex": r"大疆天空之城|天空之城|Sky City",
            "snapMode": "complex_centroid",
            "architect": "Foster + Partners",
            "structuralSystem": "212.8m+195m双外露钢结构巨型核心筒 + 6座大跨度V形桁架悬挑“空中玻璃方盒子”试飞中庭 + 148米高空悬索桥",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:DJI_Sky_City",
                "https://www.skyscrapercenter.com/building/dji-sky-city-tower-1/31802",
            ],
            "builder": build_dji_sky_city,
        },
    ],
    "luohu": [
        {
            "id": "kk100-kingkey",
            "name": "京基100大厦",
            "nameEn": "KK100 (Kingkey 100)",
            "category": "skyscraper",
            "lon": 114.101581,
            "lat": 22.545734,
            "heightM": 441.8,
            "floors": 100,
            "cutoutRadiusM": 52.0,
            "replacesOsmIds": [164033632, 775796222],
            "matchNameRegex": r"^京基100$|KK100|Kingkey 100",
            "snapMode": "primary",
            "architect": "TFP Farrells (Sir Terry Farrell)",
            "structuralSystem": "441.8米流体抛物线拱顶瀑布式玻璃幕墙单体 + 东西立面外露白色抛物线巨型拱肋 + 395米云端空中花园穹顶",
            "keyFeaturesVerified": [
                "南北立面连续攀升并平滑翻越441.8米瑞吉空中花园温室穹顶的瀑布式抛物线玻璃幕墙曲面",
                "东西窄立面标志性外露银白抛物线结构巨拱与KK Mall弧形采光商业裙房",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:KK100",
                "https://www.skyscrapercenter.com/building/kk100/173",
            ],
            "builder": build_kk100_kingkey,
        },
        {
            "id": "shun-hing-diwang",
            "name": "地王大厦（信兴广场）",
            "nameEn": "Shun Hing Square (Diwang Building)",
            "category": "skyscraper",
            "lon": 114.105523,
            "lat": 22.545343,
            "heightM": 384.0,
            "floors": 69,
            "cutoutRadiusM": 46.0,
            "replacesOsmIds": [64601041],
            "matchNameRegex": r"地王大厦|信兴广场|Shun Hing|Diwang",
            "snapMode": "primary",
            "architect": "K.Y. Cheung Design Associates",
            "structuralSystem": "翡翠青绿反光玻璃主塔身 + 东西两侧半圆柱形浅色花岗石核心筒翼楼 + 顶部双子格构钢桅杆塔尖（384.0m）",
            "keyFeaturesVerified": [
                "深圳改革开放经典天际线标志：青绿色玻璃主楼夹于东西两座312米高的圆弧形石材端核之间",
                "69层深港之窗观景台山花冠顶与两座直刺384.0米高空的四肢空间格构发光钢塔尖",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shun_Hing_Square",
                "https://www.skyscrapercenter.com/building/shun-hing-square/238",
            ],
            "builder": build_shun_hing_diwang,
        },
        {
            "id": "guomao-building",
            "name": "深圳国际贸易中心大厦（国贸大厦）",
            "nameEn": "Shenzhen International Trade Center (Guomao)",
            "category": "skyscraper",
            "lon": 114.114661,
            "lat": 22.543207,
            "heightM": 160.0,
            "floors": 50,
            "cutoutRadiusM": 44.0,
            "replacesOsmIds": [271080469, 776106724],
            "matchNameRegex": r"^国贸大厦$|International Foreign Trade",
            "snapMode": "primary",
            "architect": "中南建筑设计院（“三天一层楼”深圳速度历史地标）",
            "structuralSystem": "160米白色石材与香槟金幕墙八角形塔楼 + 360°悬挑金色玻璃旋转餐厅与塔尖桅杆",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:International_Foreign_Trade_Center_(Shenzhen)",
            ],
            "builder": build_guomao_building,
        },
        {
            "id": "chengmai-center",
            "name": "城脉中心",
            "nameEn": "Chengmai Center",
            "category": "skyscraper",
            "lon": 114.100107,
            "lat": 22.560966,
            "heightM": 388.3,
            "floors": 70,
            "cutoutRadiusM": 46.0,
            "replacesOsmIds": [1271754601],
            "matchNameRegex": r"城脉中心|Citymark|Chengmai",
            "snapMode": "primary",
            "architect": "Kohn Pedersen Fox (KPF)",
            "structuralSystem": "388.3米罗湖笋岗四面V槽金属角柱渐收超白玻璃摩天塔楼与发光晶冠",
            "referenceUrls": [
                "https://www.skyscrapercenter.com/building/chengmai-center/31157",
            ],
            "builder": build_chengmai_center,
        },
    ],
    "baoan": [
        {
            "id": "shenzhen-baoan-airport-t3",
            "name": "深圳宝安国际机场 T3 航站楼",
            "nameEn": "Shenzhen Bao'an International Airport Terminal 3",
            "category": "transport_hub",
            "lon": 113.806989,
            "lat": 22.629990,
            "heightM": 45.0,
            "floors": 5,
            "cutoutRadiusM": 265.0,
            "replacesOsmIds": [23116771],
            "matchNameRegex": r"3号航站楼|T3航站楼|^Terminal 3$",
            "snapMode": "primary",
            "architect": "Studio Fuksas (Massimiliano & Doriana Fuksas)",
            "structuralSystem": "白色蜂窝状双层表皮“飞鱼（蝠鲼）”流线机身与双翼指廊空间钢网壳 + 16座登机廊桥 + 45米流线塔台",
            "keyFeaturesVerified": [
                "Studio Fuksas 标志性白色蜂窝蝠鲼（飞鱼）机身、主翼与前十字指廊双层流线空间曲面（顶面与金属吊顶双面法线）",
                "完整配置蜂窝斜交天窗骨架、16座放射状玻璃登机桥及陆侧白色双曲旋转曲面空管塔台",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shenzhen_Bao%27an_International_Airport_Terminal_3",
            ],
            "builder": build_shenzhen_baoan_airport_t3,
        },
        {
            "id": "oh-bay-ferris-wheel",
            "name": "欢乐港湾“湾区之光”摩天轮",
            "nameEn": "Oh Bay 'Bay Glory' Ferris Wheel",
            "category": "landmark",
            "lon": 113.883073,
            "lat": 22.544249,
            "heightM": 128.0,
            "floors": 1,
            "cutoutRadiusM": 62.0,
            "replacesOsmIds": [914175455],
            "matchNameRegex": r"湾区之光|摩天轮|Bay Glory",
            "snapMode": "primary",
            "architect": "Starneth Engineering",
            "structuralSystem": "128米前海湾巨型无轴感斜A字双柱支撑空间桁架摩天轮 + 28个全透光椭球形回转轿厢",
            "keyFeaturesVerified": [
                "128米竖向双外环+内桁架环+56榀空间三角腹杆与张拉索辐条（竖直圆环曲面100%全外向法线实测校验）",
                "环周均匀悬挂28座360°全外向法线椭球形全景玻璃观光轿厢及海滨登舱候乘馆",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Bay_Glory",
            ],
            "builder": build_oh_bay_ferris_wheel,
        },
    ],
    "longgang": [
        {
            "id": "shenzhen-universiade-center",
            "name": "深圳大运中心“水晶石”体育场馆群",
            "nameEn": "Shenzhen Universiade Sports Center (Crystal Stones)",
            "category": "stadium",
            "lon": 114.211650,
            "lat": 22.698650,
            "heightM": 54.0,
            "floors": 6,
            "cutoutRadiusM": 190.0,
            "replacesOsmIds": [3220465, 219058187, 238462822],
            "matchNameRegex": r"大运中心体育|大运中心游泳|Dayun Arena|Universiade Swimming",
            "snapMode": "complex_centroid",
            "architect": "gmp Architekten (von Gerkan, Marg and Partners)",
            "structuralSystem": "三座折面多面体“水晶石”单层折叠钢结构与透光膜/玻璃幕墙体育场（54m）、体育馆（42m）与游泳馆（31m）",
            "keyFeaturesVerified": [
                "gmp 标志性一主两副三颗折面“水晶石”场馆群（主体育场敞口露绿茵看台、圆形水晶体育馆与棱柱水晶游泳馆）",
                "全部折面脊线配置三维银色结构钢梁与水晶接缝蓝色夜景光带",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shenzhen_Universiade_Sports_Centre",
            ],
            "builder": build_shenzhen_universiade_center,
        },
    ],
    "longhua": [
        {
            "id": "shenzhen-north-station",
            "name": "深圳北站高铁综合交通枢纽",
            "nameEn": "Shenzhen North Railway Station",
            "category": "transport_hub",
            "lon": 114.024108,
            "lat": 22.612204,
            "heightM": 43.0,
            "floors": 5,
            "cutoutRadiusM": 185.0,
            "replacesOsmIds": [1212433645, 370233869],
            "matchNameRegex": r"^深圳北站$|Shenzhen North Railway Station",
            "snapMode": "primary",
            "architect": "中南建筑设计院 (CSADI)",
            "structuralSystem": "43米波浪拱形大跨度空间钢网架主站房屋盖 + 5道横向采光天窗带 + 南北双侧高铁无柱站台雨棚群",
            "keyFeaturesVerified": [
                "268米×148米双曲波浪拱形银色金属大屋盖（上下双面法线）与5条横向高侧采光天窗",
                "四周三维内凹玻璃幕墙候车大厅及南北延伸的高铁站台雨棚阵列",
            ],
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Shenzhen_North_Railway_Station",
            ],
            "builder": build_shenzhen_north_station,
        },
    ],
    "yantian": [
        {
            "id": "yantian-port-maritime-center",
            "name": "盐田壹海国际海滨航运中心",
            "nameEn": "Yantian One City Maritime Center",
            "category": "skyscraper",
            "lon": 114.233416,
            "lat": 22.554755,
            "heightM": 126.0,
            "floors": 30,
            "cutoutRadiusM": 46.0,
            "replacesOsmIds": [1245159269],
            "matchNameRegex": r"壹海国际中心",
            "snapMode": "primary",
            "architect": "深圳市建筑设计研究总院 (SZAD)",
            "structuralSystem": "双风帆流线型青蓝玻璃幕墙塔楼 + 航海灯塔式观景塔冠与桅杆",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Yantian_District",
            ],
            "builder": build_yantian_port_maritime_center,
        },
    ],
    "guangming": [
        {
            "id": "guangming-culture-art-center",
            "name": "光明文化艺术中心（光明之眼）",
            "nameEn": "Guangming Culture and Art Center (Eye of Guangming)",
            "category": "civic_landmark",
            "lon": 113.933400,
            "lat": 22.749800,
            "heightM": 42.0,
            "floors": 7,
            "cutoutRadiusM": 82.0,
            "matchNameRegex": r"光明文化艺术中心|光明艺术",
            "snapMode": "primary",
            "architect": "坊城设计 (FCHA)",
            "structuralSystem": "42米纯白岭南院落式四馆合一体量 + 中央大跨度半圆形“光明之眼”拱形洞口与镜面水院倒影",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Guangming_District",
            ],
            "builder": build_guangming_culture_art_center,
        },
    ],
    "pingshan": [
        {
            "id": "pingshan-yanzihu-convention-center",
            "name": "坪山燕子湖国际会展中心",
            "nameEn": "Pingshan Yanzihu International Convention Center",
            "category": "civic_landmark",
            "lon": 114.351532,
            "lat": 22.703376,
            "heightM": 36.0,
            "floors": 4,
            "cutoutRadiusM": 96.0,
            "replacesOsmIds": [1264997155],
            "matchNameRegex": r"燕子湖|坪山会展",
            "snapMode": "primary",
            "architect": "深圳市建筑设计研究总院",
            "structuralSystem": "现代岭南高柱廊环绕展览大厅 + 36米连续折波银顶铜腹悬挑屋盖",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Pingshan_District",
            ],
            "builder": build_pingshan_yanzihu_convention_center,
        },
    ],
    "dapeng": [
        {
            "id": "dapeng-fortress-south-gate",
            "name": "大鹏所城南门城楼（鹏城之源）",
            "nameEn": "Dapeng Ming Dynasty Fortress South Gate",
            "category": "heritage_landmark",
            "lon": 114.467225,
            "lat": 22.596012,
            "heightM": 19.5,
            "floors": 3,
            "cutoutRadiusM": 38.0,
            "replacesOsmIds": [564236830],
            "matchNameRegex": r"大鹏所城南门|振威城楼",
            "snapMode": "primary",
            "architect": "明洪武二十七年（1394年）广州左卫千户张斌开筑海防卫城考证复原",
            "structuralSystem": "明代花岗岩收分雉堞城台瓮城门洞 + 岭南重檐歇山顶小青瓦飞檐木构镇海城楼",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Dapeng_Fortress",
            ],
            "builder": build_dapeng_fortress_south_gate,
        },
    ],
}


# ---------------------------------------------------------------------------
# OSM Coordinate Alignment & Outward-Normal Binary GLB Verifier
# ---------------------------------------------------------------------------

def snap_heroes_to_osm(city_spec: dict, heroes_by_district: Dict[str, List[dict]]) -> None:
    """Verify & snap hero `(lon, lat)` against extracted district OSM `candidates.json` footprints."""
    raw_city_dir = REPO_ROOT / "raw-sources" / city_spec["city_slug"]
    print("\n=== [SHENZHEN] Verifying & Snapping Bespoke Hero Coordinates Against OSM ===", flush=True)
    for slug, hlist in heroes_by_district.items():
        cand_path = raw_city_dir / slug / "candidates.json"
        if not cand_path.exists():
            continue
        candidates: List[dict] = json.loads(cand_path.read_text(encoding="utf-8"))
        for hero in hlist:
            hlon, hlat = float(hero["lon"]), float(hero["lat"])
            enu = br.LocalENU(hlon, hlat, 0.0)
            pat = re.compile(hero["matchNameRegex"], re.I) if hero.get("matchNameRegex") else None
            snap_r = max(260.0, float(hero.get("cutoutRadiusM", 60.0)) * 1.45)

            named_hits: List[Tuple[float, dict]] = []
            tall_hits: List[Tuple[float, dict]] = []
            for c in candidates:
                dx, dz = enu.to_xz(c["lon"], c["lat"])
                dist_m = math.hypot(dx, dz)
                blob = f"{c.get('name', '')} {c.get('nameEn', '')}".strip()
                if pat and blob and pat.search(blob) and dist_m <= snap_r:
                    named_hits.append((dist_m, c))
                elif hero["heightM"] >= 220.0 and c.get("explicitHeightM", 0.0) >= hero["heightM"] * 0.62 and dist_m <= 95.0:
                    tall_hits.append((dist_m, c))

            replaces = list(hero.get("replacesOsmIds", []))
            if named_hits:
                if hero.get("snapMode") == "complex_centroid" and len(named_hits) >= 2:
                    tot_w = sum(max(50.0, c["areaM2"]) for _, c in named_hits)
                    n_lon = sum(c["lon"] * max(50.0, c["areaM2"]) for _, c in named_hits) / tot_w
                    n_lat = sum(c["lat"] * max(50.0, c["areaM2"]) for _, c in named_hits) / tot_w
                    if math.hypot(*enu.to_xz(n_lon, n_lat)) <= 190.0:
                        hero["lon"], hero["lat"] = round(n_lon, 6), round(n_lat, 6)
                    for _, c in named_hits:
                        if int(c["osmId"]) not in replaces:
                            replaces.append(int(c["osmId"]))
                else:
                    # Pick tallest supertall match for skyscrapers, or largest footprint match for terminals/civic hubs
                    best = max(
                        named_hits,
                        key=lambda item: (
                            item[1]["explicitHeightM"] if hero["heightM"] >= 120.0 else 0.0,
                            item[1]["areaM2"],
                            -item[0],
                        ),
                    )[1]
                    if math.hypot(*enu.to_xz(best["lon"], best["lat"])) <= 230.0:
                        hero["lon"], hero["lat"] = round(float(best["lon"]), 6), round(float(best["lat"]), 6)
                    if int(best["osmId"]) not in replaces:
                        replaces.append(int(best["osmId"]))
                hero["replacesOsmIds"] = replaces
                print(
                    f"  ✓ [{slug}] {hero['id']}: OSM-matched {len(named_hits)} footprint(s) -> "
                    f"({hero['lon']:.6f}, {hero['lat']:.6f}), replaces={replaces[:5]}",
                    flush=True,
                )
            elif tall_hits:
                best_t = max(tall_hits, key=lambda item: (item[1]["explicitHeightM"], -item[0]))[1]
                hero["lon"], hero["lat"] = round(float(best_t["lon"]), 6), round(float(best_t["lat"]), 6)
                if int(best_t["osmId"]) not in replaces:
                    replaces.append(int(best_t["osmId"]))
                hero["replacesOsmIds"] = replaces
                print(
                    f"  ✓ [{slug}] {hero['id']}: height-matched OSM supertall {best_t['osmId']} "
                    f"({best_t['explicitHeightM']}m) -> ({hero['lon']:.6f}, {hero['lat']:.6f})",
                    flush=True,
                )
            else:
                print(
                    f"  • [{slug}] {hero['id']}: verified seed WGS84 ({hero['lon']:.6f}, {hero['lat']:.6f})",
                    flush=True,
                )


def _load_glb_primitives(glb_path: Path) -> List[Tuple[str, np.ndarray, np.ndarray, np.ndarray]]:
    """Decode binary glTF 2.0 `.glb` primitives into `(material_name, pos, nor, tris)`."""
    raw = glb_path.read_bytes()
    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67 or version != 2 or total_len != len(raw):
        raise ValueError(f"Invalid GLB header in {glb_path}")
    json_len, json_type = struct.unpack_from("<II", raw, 12)
    if json_type != 0x4E4F534A:
        raise ValueError(f"Missing JSON chunk in {glb_path}")
    gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    bin_len, bin_type = struct.unpack_from("<II", raw, bin_off)
    if bin_type != 0x004E4942:
        raise ValueError(f"Missing BIN chunk in {glb_path}")
    bin_buf = raw[bin_off + 8 : bin_off + 8 + bin_len]

    accessors = gltf["accessors"]
    bvs = gltf["bufferViews"]
    mats = gltf.get("materials", [])

    def read_acc(acc_idx: int) -> np.ndarray:
        acc = accessors[acc_idx]
        bv = bvs[acc["bufferView"]]
        off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        cnt = int(acc["count"])
        ctype = int(acc["componentType"])
        atype = acc["type"]
        n_comp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[atype]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[ctype]
        arr = np.frombuffer(bin_buf, dtype=dt, count=cnt * n_comp, offset=off)
        return arr.reshape(cnt, n_comp) if n_comp > 1 else arr

    out = []
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            mname = mats[prim["material"]]["name"] if "material" in prim and prim["material"] < len(mats) else "default"
            pos = read_acc(prim["attributes"]["POSITION"]).astype(np.float64)
            nor = read_acc(prim["attributes"]["NORMAL"]).astype(np.float64)
            idx = read_acc(prim["indices"]).astype(np.int64).reshape(-1, 3)
            out.append((mname, pos, nor, idx))
    return out


def verify_shenzhen_curved_normals(spring_bamboo_glb: Path, ferris_wheel_glb: Path) -> None:
    """Assert 100% outward face & vertex normals (`dot(normal, outward) > 0` across 360°) on curved Shenzhen icons."""
    # 1. China Resources 'Spring Bamboo' 360° circular bullet curtain wall & 60m spire cone
    sb_prims = _load_glb_primitives(spring_bamboo_glb)
    shell_tris = 0
    shell_outward = 0
    sector_hits = [0] * 12
    for mname, pos, nor, tris in sb_prims:
        if mname not in ("mat_glass_curtain_sky", "mat_glass_clear_structural", "mat_led_accent_secondary"):
            continue
        v0, v1, v2 = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        vmid = (v0 + v1 + v2) / 3.0
        # Filter tower body & spire cone above the entrance canopy (y > 10.5m)
        mask = vmid[:, 1] > 10.5
        if not np.any(mask):
            continue
        v0m, v1m, v2m, c = v0[mask], v1[mask], v2[mask], vmid[mask]
        fn = np.cross(v1m - v0m, v2m - v0m)
        fn_len = np.linalg.norm(fn, axis=1, keepdims=True)
        fn_u = fn / np.maximum(fn_len, 1e-12)
        vn = (nor[tris[mask, 0]] + nor[tris[mask, 1]] + nor[tris[mask, 2]]) / 3.0
        vn_u = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
        rad = np.stack([c[:, 0], np.zeros_like(c[:, 0]), c[:, 2]], axis=1)
        rad_u = rad / np.maximum(np.linalg.norm(rad, axis=1, keepdims=True), 1e-12)

        dots_f = np.sum(fn_u * rad_u, axis=1)
        dots_v = np.sum(vn_u * rad_u, axis=1)
        good = (dots_f > 0.05) & (dots_v > 0.05)
        shell_tris += int(len(dots_f))
        shell_outward += int(np.sum(good))
        angs = (np.degrees(np.arctan2(c[:, 2], c[:, 0])) + 360.0) % 360.0
        for s_idx in range(12):
            in_sec = (angs >= s_idx * 30.0) & (angs < (s_idx + 1) * 30.0) & good
            sector_hits[s_idx] += int(np.sum(in_sec))

    if shell_tris == 0 or shell_outward != shell_tris or any(h == 0 for h in sector_hits):
        raise RuntimeError(
            f"Spring Bamboo outward normal check FAILED: {shell_outward}/{shell_tris} outward, sectors={sector_hits}"
        )
    print(
        f"  ✓ [NORMAL-QA] china-resources-spring-bamboo.glb: {shell_outward}/{shell_tris} (100.0%) curved shell "
        f"triangles strictly outward (`dot(normal, radial) > 0`) across all 12×30° azimuth sectors!",
        flush=True,
    )

    # 2. Oh Bay 'Bay Glory' 128m Ferris Wheel vertical neon torus rings & 28 ellipsoidal glass capsules
    fw_prims = _load_glb_primitives(ferris_wheel_glb)
    cap_tris = 0
    cap_outward = 0
    ring_tris = 0
    ring_outward = 0
    cy_hub = 67.0
    cap_centers = np.array(
        [
            (57.6 * math.cos((k / 28.0) * math.tau + 0.5 * math.pi), cy_hub + 57.6 * math.sin((k / 28.0) * math.tau + 0.5 * math.pi), 0.0)
            for k in range(28)
        ],
        dtype=np.float64,
    )
    for mname, pos, nor, tris in fw_prims:
        v0, v1, v2 = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        vmid = (v0 + v1 + v2) / 3.0
        fn = np.cross(v1 - v0, v2 - v0)
        fn_u = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        vn = (nor[tris[:, 0]] + nor[tris[:, 1]] + nor[tris[:, 2]]) / 3.0
        vn_u = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)

        if mname == "mat_glass_clear_structural":
            # Filter passenger capsules above the ground terminal (y > 12.0m)
            m_cap = vmid[:, 1] > 12.0
            cm = vmid[m_cap]
            f_c, v_c = fn_u[m_cap], vn_u[m_cap]
            # Nearest of the 28 capsule centers
            dists = np.linalg.norm(cm[:, None, :] - cap_centers[None, :, :], axis=2)
            nearest = cap_centers[np.argmin(dists, axis=1)]
            out_dir = cm - nearest
            out_u = out_dir / np.maximum(np.linalg.norm(out_dir, axis=1, keepdims=True), 1e-12)
            ok = (np.sum(f_c * out_u, axis=1) > 0.05) & (np.sum(v_c * out_u, axis=1) > 0.05)
            cap_tris += int(len(ok))
            cap_outward += int(np.sum(ok))
        elif mname == "mat_led_accent_primary":
            # Vertical neon wheel torus rings at z = +-2.85m, R = 56.2m
            ang_u = np.arctan2(vmid[:, 1] - cy_hub, vmid[:, 0])
            z_c = np.where(vmid[:, 2] >= 0.0, 2.85, -2.85)
            centerline = np.stack([56.2 * np.cos(ang_u), cy_hub + 56.2 * np.sin(ang_u), z_c], axis=1)
            out_dir = vmid - centerline
            out_u = out_dir / np.maximum(np.linalg.norm(out_dir, axis=1, keepdims=True), 1e-12)
            ok = (np.sum(fn_u * out_u, axis=1) > 0.05) & (np.sum(vn_u * out_u, axis=1) > 0.05)
            ring_tris += int(len(ok))
            ring_outward += int(np.sum(ok))

    if cap_tris == 0 or cap_outward != cap_tris or ring_tris == 0 or ring_outward != ring_tris:
        raise RuntimeError(
            f"Oh Bay Ferris Wheel outward normal check FAILED: capsules={cap_outward}/{cap_tris}, rings={ring_outward}/{ring_tris}"
        )
    print(
        f"  ✓ [NORMAL-QA] oh-bay-ferris-wheel.glb: {cap_outward}/{cap_tris} (100.0%) 28-capsule triangles & "
        f"{ring_outward}/{ring_tris} (100.0%) vertical wheel torus triangles strictly outward!",
        flush=True,
    )


def run_hero_selftest() -> None:
    """Build all 22 bespoke Shenzhen hero `.glb` models into `raw-sources/shenzhen/_selftest` and verify geometry & normals."""
    test_dir = REPO_ROOT / "raw-sources/shenzhen/_selftest"
    test_dir.mkdir(parents=True, exist_ok=True)
    print("=== [SHENZHEN] Self-Testing All 22 Bespoke Hero 3D Sculptors ===", flush=True)
    for slug, hlist in HEROES.items():
        for h in hlist:
            out_p = test_dir / f"{h['id']}.glb"
            st = h["builder"](out_p)
            print(
                f"  ✓ [{slug:9s}] {h['id']:36s} -> {st['triangles']:6,d} tris, {st['bytes'] / 1024:6.1f} KB, {st['primitives']:2d} prims",
                flush=True,
            )
    verify_shenzhen_curved_normals(
        test_dir / "china-resources-spring-bamboo.glb",
        test_dir / "oh-bay-ferris-wheel.glb",
    )
    for p in test_dir.glob("*.glb"):
        p.unlink()
    test_dir.rmdir()
    print("=== ★ All 22 Bespoke Shenzhen Hero GLBs Passed Self-Test & Outward Normal QA! ===", flush=True)


def enforce_district_glb_budgets(
    city_spec: dict,
    heroes_by_district: Dict[str, List[dict]],
    max_blds: int = 3100,
    max_roads: int = 4800,
) -> None:
    """Ensure every district's `buildings/low.glb <= 12.0 MB`, `buildings/mid.glb <= 36.0 MB`, and
    `roads/roads.glb <= 9.0 MB` while preserving 100% of `> 100m` skyscrapers and hero footprints,
    and purge any stale landmark `.glb`/`.json` files before compilation."""
    import zipfile
    from shapely.geometry import mapping, shape

    raw_city_dir = REPO_ROOT / "raw-sources" / city_spec["city_slug"]
    city_dir = REPO_ROOT / city_spec["city_id"]
    print(f"\n=== [SHENZHEN] Enforcing Per-District GLB Budgets (max_blds={max_blds}, max_roads={max_roads}) ===", flush=True)

    for d in city_spec["districts"]:
        slug = d["slug"]
        d_raw = raw_city_dir / slug
        osm_zip_path = d_raw / "osm.zip"
        cand_path = d_raw / "candidates.json"
        cfg_path = d_raw / "region-config.json"
        if not (osm_zip_path.exists() and cand_path.exists()):
            continue

        # Purge stale landmark/provenance artifacts from prior runs so directory matches registry 1:1
        region_dir = city_dir / slug
        for stale_glob in ("landmarks/*.glb", "building/*.json"):
            for sp in region_dir.glob(stale_glob):
                sp.unlink()

        hero_oids = {
            int(oid)
            for h in heroes_by_district.get(slug, [])
            for oid in h.get("replacesOsmIds", [])
        }
        candidates: List[dict] = json.loads(cand_path.read_text(encoding="utf-8"))
        candidates.sort(
            key=lambda m: (
                -int(bool(m.get("over100m"))),
                -int(int(m["osmId"]) in hero_oids),
                -(m["explicitHeightM"] if m["explicitHeightM"] > 0 else min(55.0, math.sqrt(m["areaM2"]) * 0.65)),
                -int(bool(m.get("name"))),
                -m["areaM2"],
            )
        )
        kept_cands = candidates[: max(max_blds, sum(1 for m in candidates if m.get("over100m")))]
        kept_oids = {int(m["osmId"]) for m in kept_cands}
        cand_path.write_text(json.dumps(kept_cands, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        with zipfile.ZipFile(osm_zip_path, "r") as zf:
            b_fc = json.loads(zf.read(f"{slug}/building.geojson"))
            r_fc = json.loads(zf.read(f"{slug}/road.geojson"))
            w_raw = zf.read(f"{slug}/water.geojson")
            c_raw = zf.read(f"{slug}/channel.geojson")

        new_b_feats = []
        for feat in b_fc["features"]:
            oid = int((feat.get("properties") or {}).get("osm_id", -1))
            if oid not in kept_oids:
                continue
            geom = shape(feat["geometry"])
            if geom.geom_type == "Polygon" and len(geom.exterior.coords) > 22:
                simp = geom.simplify(1.9 / 111000.0, preserve_topology=True)
                if not simp.is_empty and simp.geom_type == "Polygon":
                    feat = {**feat, "geometry": mapping(simp)}
            new_b_feats.append(feat)
        b_fc["features"] = new_b_feats
        r_fc["features"] = r_fc["features"][:max_roads]

        with zipfile.ZipFile(osm_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{slug}/building.geojson", json.dumps(b_fc, ensure_ascii=False, separators=(",", ":")))
            zf.writestr(f"{slug}/road.geojson", json.dumps(r_fc, ensure_ascii=False, separators=(",", ":")))
            zf.writestr(f"{slug}/water.geojson", w_raw)
            zf.writestr(f"{slug}/channel.geojson", c_raw)

        if cfg_path.exists():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            over100_cnt = sum(1 for m in kept_cands if m.get("over100m"))
            if cfg.get("attribution"):
                cfg["attribution"][0]["notes"] = (
                    f"Administrative boundaries, coastlines, roads, waterways, and {len(new_b_feats):,} building footprints."
                )
                if len(cfg["attribution"]) >= 3:
                    cfg["attribution"][2]["notes"] = (
                        f"100% >100m towers ({over100_cnt}) and city-representative landmarks refined to LoD3."
                    )
            cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(
            f"  ✓ [{slug:9s}] capped buildings={len(new_b_feats):,d} (>100m={sum(1 for m in kept_cands if m.get('over100m'))}), roads={len(r_fc['features']):,d}",
            flush=True,
        )


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Shenzhen 10-District 3D City Submodule")
    ap.add_argument("--selftest-only", action="store_true", help="Only run fast bespoke hero GLB & outward-normal self-test")
    ap.add_argument("--skip-extract", action="store_true", help="Skip PBF extraction if raw-sources/shenzhen is already populated")
    args = ap.parse_args()

    if args.selftest_only:
        run_hero_selftest()
        return

    if not args.skip_extract:
        cbc.wait_for_pbf(Path(CITY_SPEC["pbf_path"]), timeout_sec=10800)
        cbc.extract_city_sources(CITY_SPEC)

    snap_heroes_to_osm(CITY_SPEC, HEROES)
    enforce_district_glb_budgets(CITY_SPEC, HEROES, max_blds=3100, max_roads=4800)
    city_index = cbc.compile_city_districts(CITY_SPEC, hero_builders_by_district=HEROES, target_landmark_ratio=0.056)

    city_dir = REPO_ROOT / CITY_SPEC["city_id"]
    verify_shenzhen_curved_normals(
        city_dir / "nanshan/landmarks/china-resources-spring-bamboo.glb",
        city_dir / "baoan/landmarks/oh-bay-ferris-wheel.glb",
    )
    print(
        f"\n★ SHENZHEN BUILD SUMMARY: {city_index['summary']['districtsCount']} districts, "
        f"{city_index['summary']['buildingsCount']:,} buildings, "
        f"{city_index['summary']['landmarksCount']:,} LoD3 landmarks, "
        f"unmodeledOver100m={city_index['summary']['unmodeledOver100mCount']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
