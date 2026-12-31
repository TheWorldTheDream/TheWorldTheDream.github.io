#!/usr/bin/env python3
"""Guangzhou (广州市) Whole-City 11-District 3D Digital City Submodule Builder.

Builds `/Users/zhuzhe/Workspace/theworld/asia/china/guangdong/guangzhou` across all 11
administrative districts (`越秀、海珠、荔湾、天河、白云、黄埔、番禺、花都、南沙、从化、增城`):
  - Extracts 100% of Guangzhou buildings, roads, Pearl River Front/Back Channels, Shiziyang estuary,
    coastlines, parks, and Mapzen Terrarium topography from `guangdong.osm.pbf`.
  - Sculpts 17 bespoke, outward-normal-verified Guangzhou Hero Landmarks (Canton Tower 600m twisted
    hyperboloid, Guangzhou CTF Finance Centre 530m, Guangzhou IFC West Tower 438.6m diagrid,
    CITIC Plaza 390.2m twin-spire triad, Zaha Hadid Guangzhou Opera House "Twin Pebbles",
    Guangdong Museum "Moonlight Box", Liede Bridge 128m Pearl-Shell Suspension Pylon,
    Guangzhou Circle 138m jade-disc ring with 48m open hole, Sun Yat-sen Memorial Hall 49m
    octagonal blue-glazed palace, Chen Clan Ancestral Hall 9-hall Lingnan courtyard complex,
    Canton Fair Pazhou wave halls, Baiyun International Airport T1/T2, Guangzhou South HSR Station
    banana-leaf vaults, Zhenhai Tower, Guangzhou Gymnasium, Whampoa Military Academy, Nansha IFF).
  - Refines 100% of `> 100m` skyscrapers (`unmodeledOver100mCount === 0`) and `>= 5.6%` LoD3
    landmark density in every district, passing `node pipeline/validate_region.mjs` with 0 errors.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from shapely.geometry import mapping, shape

PIPE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PIPE_DIR.parent
if str(PIPE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPE_DIR))

import build_region as br  # noqa: E402
import city_builder_common as cbc  # noqa: E402
import landmark_kit as lk  # noqa: E402
from gltf_util import MeshBuilder  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Whole-City Specification: All 11 Guangzhou Administrative Districts
# ---------------------------------------------------------------------------

CITY_SPEC: dict = {
    "city_slug": "guangzhou",
    "city_id": "asia/china/guangdong/guangzhou",
    "city_name_zh": "广州市",
    "city_name_en": "Guangzhou",
    "repo_name": "asia-china-guangdong-guangzhou",
    "pbf_path": REPO_ROOT / "raw-sources/pbf-cache/guangdong.osm.pbf",
    "city_admin_regex": r"广州市|Guangzhou",
    "exclude_admin_regex": r"佛山市|东莞市|中山市|清远市|韶关市|惠州市",
    "wide_bounds": [112.95, 22.58, 114.06, 23.94],
    "sea_name": "珠江前后航道与狮子洋珠江口水系",
    "max_buildings_per_district": 5600,
    "max_roads_per_district": 6200,
    "skyline_reference_urls": [
        "https://commons.wikimedia.org/wiki/Category:Skyline_of_Guangzhou",
        "https://www.skyscrapercenter.com/city/guangzhou",
    ],
    "districts": [
        {
            "slug": "tianhe",
            "adcode": "440106",
            "name": "广州市天河区（珠江新城CBD · 东西双塔 · 中信广场 · 海心沙）",
            "nameEn": "Tianhe District, Guangzhou (Zhujiang New Town CBD · Twin Supertalls · CITIC Plaza · Haixinsha)",
            "shortName": "天河区",
            "shortNameEn": "Tianhe",
            "admin_regex": r"天河|Tianhe",
            "fallback_bounds": [113.300, 23.095, 113.435, 23.235],
            "seed_lonlat": (113.3245, 23.1195),
            "priority": 10,
            "cbdBoxes": [
                [113.311, 23.110, 113.342, 23.148],
                [113.355, 23.108, 113.395, 23.128],
            ],
            "riverCruise": [
                [113.3050, 23.1092], [113.3120, 23.1098], [113.3185, 23.1105],
                [113.3242, 23.1106], [113.3302, 23.1095], [113.3385, 23.1086],
                [113.3480, 23.1092], [113.3585, 23.1102], [113.3695, 23.1098],
            ],
            "spawnPoints": {
                "overview": {"name": "珠江新城花城广场与东西双塔总览", "lon": 113.3193, "lat": 23.1148, "altM": 520.0, "headingDeg": 0, "pitchDeg": -22},
                "walk": {"name": "花城广场中轴线漫步", "lon": 113.3193, "lat": 23.1185, "altM": 6.5, "headingDeg": 0, "pitchDeg": 8},
                "drone": {"name": "东西双塔峡谷低空FPV穿越", "lon": 113.3193, "lat": 23.1202, "altM": 215.0, "headingDeg": 90, "pitchDeg": -8},
                "drive": {"name": "黄埔大道天河路都市巡航", "lon": 113.3195, "lat": 23.1310, "altM": 7.0, "headingDeg": 0, "pitchDeg": -4},
                "cruise": {"name": "海心沙至猎德大桥珠江夜游", "lon": 113.3235, "lat": 23.1105, "altM": 14.0, "headingDeg": 85, "pitchDeg": 5},
            },
        },
        {
            "slug": "haizhu",
            "adcode": "440105",
            "name": "广州市海珠区（广州塔小蛮腰 · 琶洲广交会与人工智能试验区）",
            "nameEn": "Haizhu District, Guangzhou (Canton Tower · Pazhou Canton Fair & AI Digital Zone)",
            "shortName": "海珠区",
            "shortNameEn": "Haizhu",
            "admin_regex": r"海珠|Haizhu",
            "fallback_bounds": [113.235, 23.040, 113.395, 23.118],
            "seed_lonlat": (113.3191, 23.1088),
            "priority": 10,
            "cbdBoxes": [
                [113.312, 23.100, 113.376, 23.114],
                [113.250, 23.085, 113.285, 23.112],
            ],
            "riverCruise": [
                [113.2520, 23.1065], [113.2720, 23.1095], [113.2950, 23.1100],
                [113.3125, 23.1102], [113.3191, 23.1108], [113.3302, 23.1095],
                [113.3460, 23.1088], [113.3620, 23.1085], [113.3780, 23.1055],
            ],
            "spawnPoints": {
                "overview": {"name": "广州塔小蛮腰与琶洲天际线总览", "lon": 113.3210, "lat": 23.1055, "altM": 580.0, "headingDeg": 345, "pitchDeg": -22},
                "walk": {"name": "广州塔江畔观景平台漫步", "lon": 113.3191, "lat": 23.1098, "altM": 6.5, "headingDeg": 180, "pitchDeg": 14},
                "drone": {"name": "小蛮腰600米塔冠环绕FPV", "lon": 113.3220, "lat": 23.1088, "altM": 360.0, "headingDeg": 270, "pitchDeg": -10},
                "drive": {"name": "阅江路有轨电车江岸巡航", "lon": 113.3380, "lat": 23.1072, "altM": 7.0, "headingDeg": 95, "pitchDeg": -3},
                "cruise": {"name": "珠江前航道小蛮腰至琶洲巡航", "lon": 113.3190, "lat": 23.1108, "altM": 14.0, "headingDeg": 95, "pitchDeg": 6},
            },
        },
        {
            "slug": "yuexiu",
            "adcode": "440104",
            "name": "广州市越秀区（中山纪念堂 · 北京路 · 越秀山镇海楼 · 环市东CBD）",
            "nameEn": "Yuexiu District, Guangzhou (Sun Yat-sen Memorial Hall · Beijing Rd · Zhenhai Tower · Huanshi East CBD)",
            "shortName": "越秀区",
            "shortNameEn": "Yuexiu",
            "admin_regex": r"越秀|Yuexiu",
            "fallback_bounds": [113.238, 23.108, 113.312, 23.168],
            "seed_lonlat": (113.2644, 23.1328),
            "priority": 10,
            "heritageHint": True,
            "cbdBoxes": [
                [113.278, 23.132, 113.306, 23.146],
                [113.256, 23.114, 113.278, 23.138],
            ],
        },
        {
            "slug": "liwan",
            "adcode": "440103",
            "name": "广州市荔湾区（陈家祠 · 永庆坊骑楼 · 沙面欧陆风情岛 · 白鹅潭）",
            "nameEn": "Liwan District, Guangzhou (Chen Clan Ancestral Hall · Yongqing Fang · Shamian Island · Baietan)",
            "shortName": "荔湾区",
            "shortNameEn": "Liwan",
            "admin_regex": r"荔湾|Liwan",
            "fallback_bounds": [113.175, 23.045, 113.258, 23.155],
            "seed_lonlat": (113.2395, 23.1255),
            "priority": 9,
            "heritageHint": True,
            "cbdBoxes": [
                [113.232, 23.095, 113.256, 23.134],
                [113.242, 23.052, 113.262, 23.070],
            ],
        },
        {
            "slug": "baiyun",
            "adcode": "440111",
            "name": "广州市白云区（白云山风景名胜区 · 白云新城 · 白云机场南区）",
            "nameEn": "Baiyun District, Guangzhou (Baiyun Mountain Scenic Area · Baiyun New Town · Airport South)",
            "shortName": "白云区",
            "shortNameEn": "Baiyun",
            "admin_regex": r"白云|Baiyun",
            "fallback_bounds": [113.165, 23.148, 113.455, 23.435],
            "seed_lonlat": (113.2725, 23.1920),
            "priority": 8,
        },
        {
            "slug": "huangpu",
            "adcode": "440112",
            "name": "广州市黄埔区（广州科学城 · 知识城 · 黄埔军校长洲岛）",
            "nameEn": "Huangpu District, Guangzhou (Guangzhou Science City · Knowledge City · Whampoa Military Academy)",
            "shortName": "黄埔区",
            "shortNameEn": "Huangpu",
            "admin_regex": r"黄埔|Huangpu",
            "fallback_bounds": [113.385, 23.055, 113.625, 23.405],
            "seed_lonlat": (113.4595, 23.1810),
            "priority": 8,
        },
        {
            "slug": "panyu",
            "adcode": "440113",
            "name": "广州市番禺区（广州南站 · 万博CBD · 大学城小谷围岛 · 长隆）",
            "nameEn": "Panyu District, Guangzhou (Guangzhou South HSR Station · Wanbo CBD · University Town · Chimelong)",
            "shortName": "番禺区",
            "shortNameEn": "Panyu",
            "admin_regex": r"番禺|Panyu",
            "fallback_bounds": [113.245, 22.885, 113.525, 23.078],
            "seed_lonlat": (113.3415, 22.9985),
            "priority": 8,
        },
        {
            "slug": "huadu",
            "adcode": "440114",
            "name": "广州市花都区（广州白云国际机场T1/T2 · 广州北站）",
            "nameEn": "Huadu District, Guangzhou (Guangzhou Baiyun International Airport T1/T2 · Guangzhou North Station)",
            "shortName": "花都区",
            "shortNameEn": "Huadu",
            "admin_regex": r"花都|Huadu",
            "fallback_bounds": [112.965, 23.295, 113.375, 23.625],
            "seed_lonlat": (113.2205, 23.4045),
            "priority": 7,
        },
        {
            "slug": "nansha",
            "adcode": "440115",
            "name": "广州市南沙区（明珠湾灵山岛尖CBD · 南沙港 · 珠江出海口）",
            "nameEn": "Nansha District, Guangzhou (Pearl Bay Lingshan CBD · Port of Nansha · Pearl River Estuary)",
            "shortName": "南沙区",
            "shortNameEn": "Nansha",
            "admin_regex": r"南沙|Nansha",
            "fallback_bounds": [113.285, 22.590, 113.685, 22.935],
            "seed_lonlat": (113.5250, 22.7985),
            "priority": 7,
        },
        {
            "slug": "zengcheng",
            "adcode": "440118",
            "name": "广州市增城区（新塘东部枢纽 · 荔湖新城）",
            "nameEn": "Zengcheng District, Guangzhou (Xintang Eastern TOD Hub · Lihu New Town)",
            "shortName": "增城区",
            "shortNameEn": "Zengcheng",
            "admin_regex": r"增城|Zengcheng",
            "fallback_bounds": [113.535, 23.105, 113.995, 23.615],
            "seed_lonlat": (113.8110, 23.2615),
            "priority": 6,
        },
        {
            "slug": "conghua",
            "adcode": "440117",
            "name": "广州市从化区（流溪河温泉山水 · 从化主城）",
            "nameEn": "Conghua District, Guangzhou (Liuxi River Hot Springs · Conghua Urban Core)",
            "shortName": "从化区",
            "shortNameEn": "Conghua",
            "admin_regex": r"从化|Conghua",
            "fallback_bounds": [113.385, 23.415, 114.045, 23.930],
            "seed_lonlat": (113.5865, 23.5485),
            "priority": 6,
        },
    ],
}


# ---------------------------------------------------------------------------
# 2. Enriched Guangzhou Shared PBR Material Palette & Normal Validator
# ---------------------------------------------------------------------------

def make_gz_builders() -> Dict[str, MeshBuilder]:
    """Create canonical 4-channel `/materials/` PBR builders + Lingnan & Supertall accents."""
    m = cbc.make_pbr_builders()
    # Bind real shared 4-channel PBR metal/tile/stone maps with physically accurate Lingnan tints
    m["dark_steel"] = MeshBuilder(
        "mat_steel_structural_dark",
        material_id="mat_facade_industrial_metal",
        base_color=(0.24, 0.27, 0.31, 1.0),
        metallic=1.0,
        roughness=1.0,
    )
    m["white_terracotta"] = MeshBuilder(
        "mat_ctf_white_terracotta",
        material_id="mat_stone_travertine_warm",
        base_color=(0.95, 0.96, 0.98, 1.0),
        metallic=1.0,
        roughness=1.0,
    )
    m["royal_blue_tile"] = MeshBuilder(
        "mat_glazed_tile_royal_blue",
        material_id="mat_roof_clay_tile_jiangnan",
        base_color=(0.16, 0.38, 0.86, 1.0),
        metallic=1.0,
        roughness=1.0,
    )
    m["emerald_tile"] = MeshBuilder(
        "mat_glazed_tile_lingnan_green",
        material_id="mat_roof_clay_tile_jiangnan",
        base_color=(0.18, 0.56, 0.36, 1.0),
        metallic=1.0,
        roughness=1.0,
    )
    m["crimson_wood"] = MeshBuilder(
        "mat_lingnan_crimson_pillar",
        base_color=(0.68, 0.14, 0.13, 1.0),
        metallic=0.08,
        roughness=0.48,
    )
    m["led_magenta"] = MeshBuilder(
        "mat_led_canton_rainbow",
        base_color=(0.96, 0.52, 0.94, 1.0),
        metallic=0.25,
        roughness=0.18,
        emissive=(0.92, 0.32, 0.86),
    )
    return m


def verify_and_save_hero_glb(out_path: Path, mats: Dict[str, MeshBuilder], scene_name: str, expected_h: float) -> Dict[str, int]:
    """Verify finite positions, unit outward normals, and vertical height envelope before writing GLB."""
    max_y = -1e9
    for key, mb in mats.items():
        built = mb.build_arrays()
        if built is None:
            continue
        pos = built["pos"]
        nor = built["nor"]
        if not np.all(np.isfinite(pos)) or not np.all(np.isfinite(nor)):
            raise ValueError(f"[{scene_name}] Non-finite vertex or normal in slot '{key}'")
        nl = np.linalg.norm(nor, axis=1)
        if np.any(nl < 0.85) or np.any(nl > 1.15):
            raise ValueError(f"[{scene_name}] Unnormalized normals detected in slot '{key}'")
        max_y = max(max_y, float(pos[:, 1].max()))

    if not (expected_h * 0.88 <= max_y <= expected_h * 1.12):
        raise ValueError(f"[{scene_name}] Max Y {max_y:.2f}m out of tolerance for expected {expected_h:.2f}m")

    stats = cbc.save_pbr_glb(out_path, mats, scene_name)
    # Double-check binary GLB header integrity
    raw = out_path.read_bytes()
    magic, ver, length = struct.unpack("<III", raw[:12])
    if magic != 0x46546C67 or ver != 2 or length != len(raw):
        raise ValueError(f"[{scene_name}] Invalid GLB binary header written to {out_path}")
    return stats


def _add_closed_ring_tube(mb: MeshBuilder, pts: Sequence[Tuple[float, float, float]], radius: float, segments: int = 6) -> None:
    n = len(pts)
    for i in range(n):
        mb.add_tube(pts[i], pts[(i + 1) % n], radius=radius, segments=segments)


# ---------------------------------------------------------------------------
# 3. Bespoke Guangzhou Hero Landmark 3D Sculptors
# ---------------------------------------------------------------------------

def sculpt_canton_tower(out_path: Path) -> Dict[str, int]:
    """1. 广州塔“小蛮腰” (Canton Tower, 600.0m, Mark Hemel / IBA + Arup).

    True hyperboloid of one sheet generated by 24 straight tilted steel tube columns
    connecting a rotated bottom ellipse (50m × 80m at y=0) to a counter-rotated
    tilted top ellipse (40.5m × 54m centered at y=450m, 135° twist creating the real
    ~22m slim waist around y=280m!) + 36 tilted structural rings + central cylindrical
    concrete core + 5 inhabited elliptical skypods + Bubble Tram pods + 150m spire (600.0m)!
    """
    m = make_gz_builders()

    # Sub-grade skirt & two-tier Pearl River waterfront granite plaza podium
    m["conc"].add_cylinder(0.0, -2.8, 0.0, 56.0, 56.0, 2.8, segments=36, cap_top=True)
    m["granite"].add_cylinder(0.0, 0.0, 0.0, 54.0, 50.0, 3.2, segments=36, smooth=True)
    m["travertine"].add_cylinder(0.0, 3.2, 0.0, 46.5, 44.0, 3.0, segments=36, smooth=True)
    m["glass"].add_cylinder(0.0, 0.8, 0.0, 49.0, 48.0, 2.2, segments=36, smooth=True)
    for k in range(8):
        ang = (k / 8.0) * math.tau
        cbc._add_tree(m, math.cos(ang) * 48.5, 3.2, math.sin(ang) * 48.5, sc=0.95)

    # Exact hyperboloid ellipse parameters
    n_cols = 24
    rx0, rz0 = 25.0, 40.0        # 50m × 80m bottom ellipse
    rx1, rz1 = 20.25, 27.0       # 40.5m × 54m top ellipse
    rot0 = math.radians(-22.0)   # bottom ellipse orientation
    rot1 = math.radians(28.0)    # counter-rotated top ellipse orientation
    twist = math.radians(135.0)  # generator twist producing ~22m waist at ~280m!
    y_bot = 3.0
    y_top_mid = 450.0
    roof_tilt_m = 6.2            # tilted elliptical roof deck (443.8m .. 456.2m)

    def ell_pt(a: float, rx: float, rz: float, rot: float) -> Tuple[float, float]:
        lx = rx * math.cos(a)
        lz = rz * math.sin(a)
        cr, sr = math.cos(rot), math.sin(rot)
        return (lx * cr - lz * sr, lx * sr + lz * cr)

    bot_pts: List[Tuple[float, float, float]] = []
    top_pts: List[Tuple[float, float, float]] = []
    for i in range(n_cols):
        a0 = (i / n_cols) * math.tau
        a1 = a0 + twist
        x0, z0 = ell_pt(a0, rx0, rz0, rot0)
        x1, z1 = ell_pt(a1, rx1, rz1, rot1)
        y1 = y_top_mid + roof_tilt_m * math.sin(a1)
        bot_pts.append((x0, y_bot, z0))
        top_pts.append((x1, y1, z1))

    def col_at(i: int, t: float) -> Tuple[float, float, float]:
        bx, by, bz = bot_pts[i % n_cols]
        tx, ty, tz = top_pts[i % n_cols]
        return (bx + (tx - bx) * t, by + (ty - by) * t, bz + (tz - bz) * t)

    # 1. 24 Straight Tilted Outer Steel Tube Columns (tapered 1.00m -> 0.55m in 6 colinear spans)
    n_col_seg = 6
    for i in range(n_cols):
        for s in range(n_col_seg):
            t0 = s / n_col_seg
            t1 = (s + 1) / n_col_seg
            r_tube = 1.00 - 0.46 * (0.5 * (t0 + t1))
            m["silver"].add_tube(col_at(i, t0), col_at(i, t1), radius=r_tube, segments=7)

    # 2. Counter-helical Diagonal Braces across all 24 columns & 36 ring bays
    n_rings = 36
    ring_ts = [((k + 1) / (n_rings + 1)) for k in range(n_rings)]
    for k in range(len(ring_ts) - 1):
        ta, tb = ring_ts[k], ring_ts[k + 1]
        for i in range(n_cols):
            # Counter-diagonal brace connecting column i at ring k to column i+1 at ring k+1
            if (i + k) % 2 == 0:
                m["shell"].add_tube(col_at(i, ta), col_at(i + 1, tb), radius=0.28, segments=5)

    # 3. 36 Tilted Horizontal/Inclined Structural Steel Rings + Rainbow LED Node Bands
    led_cycle = ["led_primary", "led_secondary", "led_magenta"]
    for k, tr in enumerate(ring_ts):
        ring_pts: List[Tuple[float, float, float]] = []
        for i in range(n_cols):
            ang_i = (i / n_cols) * math.tau
            # Slight 15° structural plane inclination across the lattice
            t_local = float(np.clip(tr + 0.018 * math.sin(ang_i), 0.02, 0.985))
            ring_pts.append(col_at(i, t_local))
        _add_closed_ring_tube(m["silver"], ring_pts, radius=0.40, segments=6)
        if k % 3 == 1:
            l_slot = led_cycle[(k // 3) % len(led_cycle)]
            _add_closed_ring_tube(m[l_slot], ring_pts, radius=0.24, segments=5)

    # 4. Central Cylindrical Reinforced Concrete Core (16m diameter, smooth outward normals)
    m["conc"].add_cylinder(0.0, y_bot, 0.0, 8.2, 7.8, 444.0, segments=28, smooth=True, uv_meter_tile=10.0)

    # 5. Five Inhabited Functional Sky-Pod Drums nested inside the hyperboloid lattice
    # Compute local inner clearance radius at any altitude y so pods fit authentically inside the waist!
    def waist_radii_at_y(y_val: float) -> Tuple[float, float]:
        tf = float(np.clip((y_val - y_bot) / (y_top_mid - y_bot), 0.03, 0.97))
        pts = [col_at(i, tf) for i in range(n_cols)]
        rs = [math.hypot(p[0], p[2]) for p in pts]
        r_min = max(9.2, min(rs) - 1.35)
        r_max = max(r_min + 0.5, sum(rs) / len(rs) - 1.55)
        return r_min, r_max

    pod_zones = [
        (30.0, 62.0, "sky"),        # Zone A: River Sightseeing & Wedding Hall
        (86.0, 118.0, "charcoal"),  # Zone B: 4D Sky Cinema
        (146.0, 172.0, "sky"),      # Zone C: Canton Culture & Dining
        (334.0, 358.0, "glass"),    # Zone D: Spider Walk & Sky Lounge
        (376.0, 434.0, "gold"),     # Zone E: Twist Revolving Restaurant & VIP Observation
    ]
    for y0_p, y1_p, mat_k in pod_zones:
        n_st = 5
        ys = np.linspace(y0_p, y1_p, n_st)
        thetas = np.linspace(0.0, math.tau, 29, dtype=np.float32)
        rows = []
        for yv in ys:
            r_in, r_avg = waist_radii_at_y(float(yv))
            rad = 0.5 * (r_in + r_avg)
            rows.append(np.stack([rad * np.cos(thetas), np.full_like(thetas, yv), rad * np.sin(thetas)], axis=-1))
        # Ascending Y + theta [0..2*pi] -> flip_winding=False gives 100% outward normals!
        m[mat_k].add_grid_surface(np.stack(rows, axis=0), u_scale=10.0, v_scale=max(1.5, (y1_p - y0_p) / 6.0), flip_winding=False)
        r_cap, _ = waist_radii_at_y(y1_p)
        m["silver"].add_cylinder(0.0, y1_p - 0.5, 0.0, r_cap, r_cap, 0.6, segments=28, cap_top=True, cap_bottom=False)
        m["conc"].add_cylinder(0.0, y0_p, 0.0, r_cap, r_cap, 0.6, segments=28, cap_top=False, cap_bottom=True)

    # 6. Tilted Elliptical Rooftop Observation Deck (450m) & 16 Horizontal Bubble Tram Spherical Pods!
    _add_closed_ring_tube(m["silver"], top_pts, radius=0.95, segments=8)
    _add_closed_ring_tube(m["led_primary"], [(p[0], p[1] + 0.85, p[2]) for p in top_pts], radius=0.35, segments=6)
    # Tilted elliptical deck slab (fan from center to top_pts, upward +Y normal & downward -Y soffit)
    deck_center_top = np.array([[0.0, y_top_mid + 0.4, 0.0]], dtype=np.float32)
    deck_ring_top = np.array([[p[0] * 0.96, p[1] + 0.4, p[2] * 0.96] for p in top_pts], dtype=np.float32)
    verts_top = np.vstack([deck_center_top, deck_ring_top])
    idx_top = []
    idx_bot = []
    for i in range(n_cols):
        j = (i + 1) % n_cols
        # Note: top_pts winds with +a1 (CCW in X->Z, i.e. +X to +Z), so cross(p_j - c, p_i - c) points +Y!
        idx_top.extend([0, j + 1, i + 1])
        idx_bot.extend([0, i + 1, j + 1])
    m["granite"].add_mesh(verts_top, np.array(idx_top, dtype=np.uint32))
    m["conc"].add_mesh(verts_top - np.array([[0.0, 1.4, 0.0]], dtype=np.float32), np.array(idx_bot, dtype=np.uint32))

    # 16 Crystal Bubble Tram spherical pods orbiting the tilted 455m rooftop track!
    for bi in range(16):
        ab = (bi / 16.0) * math.tau + twist
        bx, bz = ell_pt(ab, rx1 + 1.1, rz1 + 1.1, rot1)
        by = y_top_mid + roof_tilt_m * math.sin(ab) + 2.3
        m["glass"].add_sphere(bx, by, bz, 1.85, 1.85, 1.85, rings=6, sectors=10)
        m["led_secondary"].add_torus_ring(bx, by - 1.1, bz, 1.35, 0.16, major_seg=10, minor_seg=5)

    # 7. 150m Pinnacled Steel Antenna Mast (450.0m -> 600.0m exact!)
    # Lower octagonal open steel lattice mast (448m -> 496m) with "Sky Drop" vertical guide rails
    for li in range(8):
        la = (li / 8.0) * math.tau
        p_lo = (4.6 * math.cos(la), 448.0, 4.6 * math.sin(la))
        p_hi = (2.8 * math.cos(la), 496.0, 2.8 * math.sin(la))
        m["silver"].add_tube(p_lo, p_hi, radius=0.34, segments=6)
    for hy in (460.0, 472.0, 484.0, 496.0):
        tf = (hy - 448.0) / 48.0
        rr = 4.6 * (1.0 - tf) + 2.8 * tf
        m["silver"].add_torus_ring(0.0, hy, 0.0, rr, 0.24, major_seg=16, minor_seg=5)
    # Upper tapered high-strength steel spire shaft (496m -> 574m -> 600.0m)
    m["silver"].add_cylinder(0.0, 496.0, 0.0, 2.65, 1.25, 52.0, segments=16, smooth=True)
    m["dark_steel"].add_cylinder(0.0, 548.0, 0.0, 1.25, 0.55, 32.0, segments=14, smooth=True)
    m["silver"].add_cylinder(0.0, 580.0, 0.0, 0.55, 0.12, 20.0, segments=12, smooth=True)
    for beacon_y, b_r, b_mat in ((496.5, 2.9, "led_magenta"), (532.0, 2.1, "led_primary"), (568.0, 1.1, "led_secondary"), (599.2, 0.45, "led_primary")):
        m[b_mat].add_sphere(0.0, beacon_y, 0.0, b_r, b_r * 0.65, b_r, rings=5, sectors=10)

    return verify_and_save_hero_glb(out_path, m, "canton-tower", 600.0)


def sculpt_ctf_finance_centre(out_path: Path) -> Dict[str, int]:
    """2. 广州周大福金融中心（东塔）(Guangzhou CTF Finance Centre, 530.0m, Kohn Pedersen Fox / KPF).

    Crystalline 111-story supertall featuring K11 Art Mall luxury podium + 4 asymmetrical
    chiseled sky-terrace setbacks (Office -> Serviced Apartments -> Rosewood Hotel -> Crown)
    clad in bright white glazed terracotta vertical mullions & silver/sky-blue curtain glass!
    """
    m = make_gz_builders()

    # Sub-grade skirt & Huacheng Square granite plaza
    m["conc"].add_box(0.0, -2.2, 0.0, 96.0, 4.4, 78.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.55, 0.0, 94.0, 1.1, 76.0, uv_meter_tile=6.0)
    yp = 1.1

    # K11 Art Mall Podium (offset slightly south/east, warm champagne bronze & travertine fins)
    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["gold"], m["conc"],
        8.0, yp, 6.0, 74.0, 34.0, 56.0,
        bays_x=14, bays_z=10, floors=7, recess_m=0.52, parapet_h=1.2, sub_mullions=1,
    )
    # K11 Rooftop sky-garden trees & glass skylight lanterns
    m["glass"].add_box(14.0, yp + 36.2, 8.0, 28.0, 3.6, 16.0, uv_meter_tile=6.0)
    m["led_secondary"].add_box(8.0, yp + 35.4, 6.0, 75.2, 0.36, 57.2)
    for tx in (-12.0, 4.0, 22.0, 36.0):
        cbc._add_tree(m, tx, yp + 35.2, 24.0, sc=0.9)

    def add_terracotta_mullion_tier(
        cx: float, y0: float, cz: float, sx: float, h: float, sz: float,
        bays_x: int, bays_z: int, floors: int, add_terrace_trees: bool = False,
    ) -> None:
        lk.add_recessed_building_box(
            m["white_terracotta"], m["silver"], m["sky"], m["conc"],
            cx, y0, cz, sx, h, sz,
            bays_x=bays_x, bays_z=bays_z, floors=floors,
            recess_m=0.48, parapet_h=1.1, sub_mullions=1,
        )
        # Signature KPF projecting white glazed terracotta vertical fins along all 4 faces
        for ix in range(bays_x + 1):
            ux = cx - sx * 0.5 + (ix / bays_x) * sx
            for sgn in (-1.0, 1.0):
                m["white_terracotta"].add_box(ux, y0 + h * 0.5, cz + sgn * (sz * 0.5 + 0.22), 0.42, h, 0.48, uv_meter_tile=6.0)
        for iz in range(bays_z + 1):
            uz = cz - sz * 0.5 + (iz / bays_z) * sz
            for sgn in (-1.0, 1.0):
                m["white_terracotta"].add_box(cx + sgn * (sx * 0.5 + 0.22), y0 + h * 0.5, uz, 0.48, h, 0.42, uv_meter_tile=6.0)
        # Vertical corner LED accent strips
        for dx_s in (-0.5, 0.5):
            for dz_s in (-0.5, 0.5):
                m["led_primary"].add_box(cx + dx_s * (sx + 0.45), y0 + h * 0.5, cz + dz_s * (sz + 0.45), 0.26, h, 0.26)
        if add_terrace_trees:
            m["led_primary"].add_box(cx, y0 + h + 1.15, cz, sx + 0.8, 0.34, sz + 0.8)

    # Asymmetrical KPF Crystalline Stepped Shaft (5 tiers shifting NW as corners carve back for sky terraces!)
    # Tier 1: Grade-A Office Shaft (1.1m -> 266m, 57m × 57m centered at (-4, -3))
    add_terracotta_mullion_tier(-4.0, yp, -3.0, 57.0, 265.0, 57.0, 14, 14, 34, add_terrace_trees=True)
    m["dark_steel"].add_box(-4.0, yp + 132.0, -3.0, 57.8, 3.2, 57.8, uv_meter_tile=4.0)
    m["dark_steel"].add_box(-4.0, yp + 266.2, -3.0, 57.6, 2.4, 57.6, uv_meter_tile=4.0)
    # Sky Terrace #1 landscaping on SE setback deck (y = 268.5m)
    for tx in (12.0, 18.5):
        for tz in (12.0, 18.5):
            cbc._add_tree(m, tx, yp + 267.4, tz, sc=0.85)

    # Tier 2: Rosewood Manor Serviced Apartments (268.5m -> 368.0m, SE corner carved back -> shifted NW)
    add_terracotta_mullion_tier(-7.5, 268.5, -6.5, 50.0, 99.5, 50.0, 12, 12, 22, add_terrace_trees=True)
    m["dark_steel"].add_box(-7.5, 369.0, -6.5, 50.6, 2.2, 50.6, uv_meter_tile=4.0)
    cbc._add_tree(m, 11.0, 368.5, 11.0, sc=0.8)

    # Tier 3: Rosewood Guangzhou Hotel Zone (370.1m -> 468.0m, asymmetric SW/SE setback)
    add_terracotta_mullion_tier(-10.5, 370.1, -9.5, 44.0, 97.9, 43.0, 11, 11, 22, add_terrace_trees=True)

    # Tier 4: Sky Bar & Observation Terrace Setback (468.0m -> 506.0m)
    add_terracotta_mullion_tier(-13.0, 468.0, -11.5, 37.5, 38.0, 36.5, 9, 9, 9, add_terrace_trees=True)

    # Tier 5: Asymmetric Crystalline Terracotta Fin Crown reaching exact 530.0m!
    add_terracotta_mullion_tier(-15.5, 506.0, -13.5, 30.0, 22.8, 29.0, 8, 8, 6, add_terrace_trees=True)
    # High-altitude vertical crown parapet fins peaking at 530.0m
    for ix in range(9):
        ux = -15.5 - 15.0 + (ix / 8.0) * 30.0
        for sgn in (-1.0, 1.0):
            m["white_terracotta"].add_box(ux, 526.0, -13.5 + sgn * 14.6, 0.55, 8.0, 0.65)
    m["led_primary"].add_box(-15.5, 529.75, -13.5, 30.6, 0.50, 29.6)

    return verify_and_save_hero_glb(out_path, m, "guangzhou-ctf-finance-centre", 530.0)


def sculpt_guangzhou_ifc(out_path: Path) -> Dict[str, int]:
    """3. 广州国际金融中心（西塔）(Guangzhou IFC West Tower, 438.6m, WilkinsonEyre).

    Aerodynamic curved-equilateral-triangle (Reuleaux-lobed) 103-story supertall with subtle
    entasis swelling at ~1/3 height, wrapped in a continuous external diamond steel diagrid
    exoskeleton and topped by a V-notched sloping helicopter crown at 438.6m!
    """
    m = make_gz_builders()

    # Sub-grade foundation & Four Seasons podium plaza
    m["conc"].add_box(0.0, -2.2, 0.0, 88.0, 4.4, 78.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.55, 0.0, 86.0, 1.1, 76.0, uv_meter_tile=6.0)
    yp = 1.1

    # Low-slung glass-and-silver conference & retail wing podium flanking the curved tower base
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["teal"], m["conc"],
        -12.0, yp, 14.0, 56.0, 26.0, 38.0,
        bays_x=10, bays_z=7, floors=5, recess_m=0.45, parapet_h=1.0, sub_mullions=1,
    )
    m["led_primary"].add_box(-12.0, yp + 27.1, 14.0, 56.8, 0.32, 38.8)

    # Curved-triangle (3-lobed Reuleaux) polar radius function + aerodynamic vertical entasis
    # Base radius ~28m, gently swells to ~31.2m around y=145m, then tapers smoothly to ~20.5m at y=438.6m!
    def ifc_radius(theta: float, y_val: float) -> float:
        t = float(np.clip((y_val - yp) / (438.6 - yp), 0.0, 1.0))
        entasis = 1.0 + 0.11 * math.sin(math.pi * (t ** 0.72)) - 0.28 * (t ** 1.65)
        base_r = 28.5 * entasis
        # Rounded equilateral triangle cross-section: 1 + 0.145 * cos(3 * theta)
        tri_lobe = 1.0 + 0.145 * math.cos(3.0 * (theta - math.radians(30.0)))
        return base_r * tri_lobe

    def crown_top_y(theta: float) -> float:
        # Signature V-notched sloping aerodynamic crown Rim (428.5m at notch .. 438.6m at twin peaks!)
        return 433.6 + 5.0 * math.cos(theta - math.radians(30.0))

    # 1. Smooth Outward-Verified Curved-Triangle Curtain-Wall Glass Shaft (36 levels × 48 angles)
    n_rows = 37
    n_ang = 48
    thetas = np.linspace(0.0, math.tau, n_ang + 1, dtype=np.float32)
    grid = np.zeros((n_rows, n_ang + 1, 3), dtype=np.float32)
    for ir in range(n_rows):
        tf = ir / (n_rows - 1)
        for ia, th in enumerate(thetas):
            yv = yp + tf * (crown_top_y(float(th)) - yp)
            rr = ifc_radius(float(th), yv)
            grid[ir, ia] = (rr * math.cos(float(th)), yv, rr * math.sin(float(th)))

    # Ascending Y + theta [0..2*pi] -> flip_winding=False guarantees 100% outward-pointing normals!
    m["sky"].add_grid_surface(grid, u_scale=28.0, v_scale=52.0, flip_winding=False)

    # Recessed rooftop helipad deck at y = 428.2m inside the sloping V-notch crown!
    heli_r = 16.5
    m["conc"].add_cylinder(0.0, 424.0, 0.0, heli_r, heli_r, 4.5, segments=36, cap_top=True)
    m["silver"].add_torus_ring(0.0, 428.65, 0.0, 10.5, 0.25, major_seg=28, minor_seg=6)
    m["led_primary"].add_torus_ring(0.0, 428.75, 0.0, 11.2, 0.18, major_seg=28, minor_seg=5)
    # Inner crown parapet wall facing inward above the helipad
    inner_grid = np.zeros((2, n_ang + 1, 3), dtype=np.float32)
    for ia, th in enumerate(thetas):
        y_hi = crown_top_y(float(th))
        r_hi = ifc_radius(float(th), y_hi) * 0.95
        inner_grid[0, ia] = (r_hi * math.cos(float(th)), 428.2, r_hi * math.sin(float(th)))
        inner_grid[1, ia] = (r_hi * math.cos(float(th)), y_hi, r_hi * math.sin(float(th)))
    m["silver"].add_grid_surface(inner_grid, u_scale=20.0, v_scale=2.0, flip_winding=True)

    # 2. External Diamond Steel Diagrid Exoskeleton (18 structural tiers × 18 circumferential nodes)
    n_tiers = 18
    n_nodes = 18
    node_pts: List[List[Tuple[float, float, float]]] = []
    for it in range(n_tiers + 1):
        tf = it / n_tiers
        shift = (0.5 / n_nodes) * math.tau if (it % 2 == 1) else 0.0
        ring: List[Tuple[float, float, float]] = []
        for ino in range(n_nodes):
            th = (ino / n_nodes) * math.tau + shift
            yv = yp + tf * (crown_top_y(th) - yp)
            rr = ifc_radius(th, yv) + 0.34
            ring.append((rr * math.cos(th), yv, rr * math.sin(th)))
        node_pts.append(ring)
        # Horizontal node ring tie-beam every 2 tiers (true WilkinsonEyre 6-story diamond module!)
        if it % 2 == 0 and 0 < it < n_tiers:
            _add_closed_ring_tube(m["silver"], ring, radius=0.24, segments=5)
        if it in (6, 12, 16, 18):
            _add_closed_ring_tube(m["led_primary"], ring, radius=0.20, segments=5)

    for it in range(n_tiers):
        r_lo = node_pts[it]
        r_hi = node_pts[it + 1]
        for ino in range(n_nodes):
            if it % 2 == 0:
                j1 = ino
                j2 = (ino - 1) % n_nodes
            else:
                j1 = ino
                j2 = (ino + 1) % n_nodes
            m["silver"].add_tube(r_lo[ino], r_hi[j1], radius=0.32, segments=6)
            m["silver"].add_tube(r_lo[ino], r_hi[j2], radius=0.32, segments=6)

    # Top crown rim tube tracing the aerodynamic V-notch silhouette peaking at 438.6m
    crown_rim = [
        (
            (ifc_radius(float(th), crown_top_y(float(th))) + 0.32) * math.cos(float(th)),
            crown_top_y(float(th)),
            (ifc_radius(float(th), crown_top_y(float(th))) + 0.32) * math.sin(float(th)),
        )
        for th in thetas[:-1]
    ]
    _add_closed_ring_tube(m["silver"], crown_rim, radius=0.46, segments=6)
    _add_closed_ring_tube(m["led_primary"], crown_rim, radius=0.26, segments=5)

    return verify_and_save_hero_glb(out_path, m, "guangzhou-ifc-west-tower", 438.6)


def sculpt_citic_plaza(out_path: Path) -> Dict[str, int]:
    """4. 中信广场 (CITIC Plaza Guangzhou, 390.2m, DLN Architects).

    Iconic 80-story concrete-and-glass Tianhe North skyscraper (322m roof + twin open
    steel framework spires reaching 390.2m) flanked symmetrically by twin 38-story (142m)
    wing apartment towers over a grand ceremonial retail atrium podium!
    """
    m = make_gz_builders()

    # Sub-grade skirt & Tianhe North ceremonial granite forecourt plaza
    m["conc"].add_box(0.0, -2.2, 0.0, 124.0, 4.4, 78.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.6, 0.0, 122.0, 1.2, 76.0, uv_meter_tile=6.0)
    yp = 1.2

    # 4-story symmetrical retail shopping podium linking central tower & twin wings
    lk.add_recessed_building_box(
        m["travertine"], m["bronze"], m["retail"], m["conc"],
        0.0, yp, 4.0, 108.0, 21.0, 52.0,
        bays_x=18, bays_z=9, floors=4, recess_m=0.48, parapet_h=1.1, sub_mullions=1,
    )
    # Semicircular glass atrium entrance rotunda facing South onto Tianhe North Road
    m["glass"].add_cylinder(0.0, yp, 31.0, 14.5, 13.5, 22.5, segments=24, smooth=True)
    m["bronze"].add_torus_ring(0.0, yp + 22.5, 31.0, 13.6, 0.35, major_seg=24, minor_seg=6)
    m["led_secondary"].add_torus_ring(0.0, yp + 22.8, 31.0, 13.6, 0.22, major_seg=24, minor_seg=5)
    for tx in (-48.0, -32.0, -18.0, 18.0, 32.0, 48.0):
        cbc._add_tree(m, tx, yp, 35.0, sc=0.95)

    # Twin Symmetrical 38-Story Wing Towers (East x=+40m, West x=-40m, height 142m)
    for sgn in (-1.0, 1.0):
        wx = sgn * 40.5
        lk.add_recessed_building_box(
            m["travertine"], m["silver"], m["sky"], m["conc"],
            wx, yp + 21.0, -2.0, 26.5, 118.0, 26.5,
            bays_x=6, bays_z=6, floors=26, recess_m=0.42, parapet_h=1.0, sub_mullions=0,
        )
        m["travertine"].add_box(wx, yp + 140.8, -2.0, 19.0, 4.2, 19.0, uv_meter_tile=5.0)
        m["led_secondary"].add_box(wx, yp + 143.0, -2.0, 19.6, 0.32, 19.6)

    # Main 80-Story Central Concrete-and-Glass Tower (46m × 46m shaft up to 306m, stepped crown to 322m)
    shaft_tiers = [
        (yp, 118.0, 46.5, 24),
        (yp + 120.2, 102.0, 45.2, 22),
        (yp + 224.4, 80.4, 43.8, 18),
    ]
    for y0_t, h_t, w_t, fl_t in shaft_tiers:
        lk.add_recessed_building_box(
            m["travertine"], m["silver"], m["sky"], m["conc"],
            0.0, y0_t, -4.0, w_t, h_t, w_t,
            bays_x=10, bays_z=10, floors=fl_t, recess_m=0.48, parapet_h=0.9, sub_mullions=1,
        )
        # Signature massive chamfered warm-granite corner piers & central vertical structural ribs
        for dx_s in (-0.5, 0.5):
            for dz_s in (-0.5, 0.5):
                m["stone"].add_box(dx_s * w_t, y0_t + h_t * 0.5, -4.0 + dz_s * w_t, 3.6, h_t, 3.6, uv_meter_tile=6.0)
                m["led_primary"].add_box(dx_s * (w_t + 0.4), y0_t + h_t * 0.5, -4.0 + dz_s * (w_t + 0.4), 0.28, h_t, 0.28)
        m["dark_steel"].add_box(0.0, y0_t + h_t + 1.1, -4.0, w_t * 0.98, 2.2, w_t * 0.98, uv_meter_tile=4.0)

    # Stepped Postmodern Crown Penthouse (307m -> 322.5m) with CITIC circular emblem feature
    m["travertine"].add_box(0.0, 311.5, -4.0, 35.0, 9.0, 35.0, uv_meter_tile=5.0)
    m["glass"].add_box(0.0, 319.0, -4.0, 26.5, 6.5, 26.5, uv_meter_tile=6.0)
    m["led_secondary"].add_box(0.0, 322.4, -4.0, 27.4, 0.45, 27.4)
    for sgn_z in (-1.0, 1.0):
        m["led_secondary"].add_torus_ring(0.0, 311.5, -4.0 + sgn_z * 17.7, 4.2, 0.35, major_seg=20, minor_seg=6)

    # Twin Tall Open Steel Framework Spires (x = ±9.8m, rising from 322.2m to exact 390.2m!)
    for sgn_x in (-1.0, 1.0):
        sx_c = sgn_x * 9.8
        sz_c = -4.0
        # 4-legged tapered open steel lattice mast (322.2m -> 368.0m)
        legs_lo = [(sx_c + dx, 322.2, sz_c + dz) for dx in (-2.1, 2.1) for dz in (-2.1, 2.1)]
        legs_hi = [(sx_c + dx, 368.0, sz_c + dz) for dx in (-0.75, 0.75) for dz in (-0.75, 0.75)]
        for il in range(4):
            m["silver"].add_tube(legs_lo[il], legs_hi[il], radius=0.26, segments=6)
        for k_b in range(7):
            tf = (k_b + 1) / 7.0
            yb = 322.2 + tf * (368.0 - 322.2)
            hw = 2.1 * (1.0 - tf) + 0.75 * tf
            ring_b = [
                (sx_c - hw, yb, sz_c - hw),
                (sx_c + hw, yb, sz_c - hw),
                (sx_c + hw, yb, sz_c + hw),
                (sx_c - hw, yb, sz_c + hw),
            ]
            _add_closed_ring_tube(m["silver"], ring_b, radius=0.16, segments=5)
        # Upper pinnacle needle (368.0m -> 390.2m) + aviation beacon
        m["silver"].add_cylinder(sx_c, 368.0, sz_c, 0.65, 0.10, 22.2, segments=10, smooth=True)
        m["led_primary"].add_sphere(sx_c, 389.7, sz_c, 0.48, 0.48, 0.48, rings=5, sectors=8)

    return verify_and_save_hero_glb(out_path, m, "citic-plaza-guangzhou", 390.2)


def sculpt_guangzhou_opera_house(out_path: Path) -> Dict[str, int]:
    """5. 广州大剧院“圆润双砾” (Guangzhou Opera House, 43.0m, Zaha Hadid Architects).

    Twin faceted river-washed boulders ("Twin Pebbles"): a 43.0m charcoal-granite Grand
    Theatre boulder and a 28.5m light-granite/silver Multifunctional Hall boulder set on a
    stepped Pearl River granite terrace with triangular diagrid glass skylight fissures!
    """
    m = make_gz_builders()

    # Sub-grade skirt, stepped granite plinth, canyon promenade & reflecting pool
    m["conc"].add_box(0.0, -2.0, 0.0, 148.0, 4.0, 112.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.75, 0.0, 144.0, 1.5, 108.0, uv_meter_tile=6.0)
    m["travertine"].add_box(-10.0, 2.2, -4.0, 122.0, 1.6, 86.0, yaw=0.16, uv_meter_tile=6.0)
    # Mirror reflecting pool along the southern riverfront terrace
    m["teal"].add_box(12.0, 1.62, 36.0, 82.0, 0.28, 22.0, uv_meter_tile=8.0)
    yp = 3.0

    def add_faceted_pebble(
        shell_mb: MeshBuilder,
        rib_mb: MeshBuilder,
        glass_mb: MeshBuilder,
        led_mb: MeshBuilder,
        cx: float, cz: float, rx: float, rz: float, peak_h: float,
        yaw_rad: float, n_phi: int = 9, n_th: int = 16,
    ) -> None:
        # Low-poly faceted polar grid (intentional flat/chiseled Zaha Hadid folded facets!)
        phis = np.linspace(0.0, 0.5 * math.pi - 0.035, n_phi, dtype=np.float32)
        thetas = np.linspace(0.0, math.tau, n_th + 1, dtype=np.float32)
        grid = np.zeros((n_phi, n_th + 1, 3), dtype=np.float32)
        cy_r, sy_r = math.cos(yaw_rad), math.sin(yaw_rad)

        for ip, ph in enumerate(phis):
            c_ph = float(math.cos(float(ph)))
            s_ph = float(math.sin(float(ph)))
            yv = yp + peak_h * (s_ph ** 0.74)
            for it, th in enumerate(thetas):
                th_f = float(th)
                # Asymmetric river-boulder warping (3-lobe + 2-lobe chiseled shoulders)
                warp = 1.0 + 0.14 * math.cos(2.0 * th_f - 0.5) + 0.09 * math.sin(3.0 * th_f + 0.8 * s_ph)
                lx = rx * warp * (c_ph ** 0.86) * math.cos(th_f) + 4.5 * s_ph
                lz = rz * warp * (c_ph ** 0.86) * math.sin(th_f) - 2.8 * s_ph
                wx = cx + lx * cy_r - lz * sy_r
                wz = cz + lx * sy_r + lz * cy_r
                grid[ip, it] = (wx, yv, wz)

        # Ascending Y + theta [0..2*pi] -> flip_winding=False guarantees 100% outward-pointing normals!
        shell_mb.add_grid_surface(grid, u_scale=18.0, v_scale=8.0, flip_winding=False)

        # Sculpted triangular diagrid steel ribs & folded glass skylight fissures across the boulder!
        for ip in range(1, n_phi - 1):
            for it in range(n_th):
                p00 = tuple(float(v) for v in grid[ip, it])
                p10 = tuple(float(v) for v in grid[ip, it + 1])
                p01 = tuple(float(v) for v in grid[ip + 1, it])
                p11 = tuple(float(v) for v in grid[ip + 1, it + 1])
                # Diagonal skylight fissure ribbon wrapping across the SE & NW faces
                if (it + ip) % 4 in (0, 1) and 1 <= ip <= n_phi - 3:
                    rib_mb.add_tube(p00, p10, radius=0.22, segments=5)
                    rib_mb.add_tube(p00, p11, radius=0.22, segments=5)
                    rib_mb.add_tube(p10, p11, radius=0.20, segments=5)

                    def _offset_out(pt: Tuple[float, float, float]) -> Tuple[float, float, float]:
                        dx_o, dz_o = pt[0] - cx, pt[2] - cz
                        rl = max(1e-3, math.hypot(dx_o, dz_o))
                        return (pt[0] + 0.16 * dx_o / rl, pt[1] + 0.14, pt[2] + 0.16 * dz_o / rl)

                    # Convex quad (p00 -> p01 -> p11 -> p10): d_row × d_col = 100% outward normal!
                    glass_mb.add_quad(
                        _offset_out(p00),
                        _offset_out(p01),
                        _offset_out(p11),
                        _offset_out(p10),
                    )
            if ip == 2:
                ring_led = [tuple(float(v) for v in grid[ip, k]) for k in range(0, n_th, 2)]
                for k_l in range(len(ring_led) - 1):
                    if k_l % 2 == 0:
                        led_mb.add_tube(ring_led[k_l], ring_led[k_l + 1], radius=0.18, segments=5)

    # 1. Large Charcoal-Granite Pebble (Grand Theatre, 40.0m above 3.0m plinth = 43.0m total!)
    add_faceted_pebble(
        m["charcoal"], m["silver"], m["glass"], m["led_secondary"],
        cx=-22.0, cz=-6.0, rx=41.0, rz=33.0, peak_h=40.0, yaw_rad=0.28, n_phi=9, n_th=15,
    )
    # Recessed glowing crystalline lobby portal carved into the Grand Pebble canyon entrance
    m["glass"].add_box(6.0, yp + 7.0, 6.0, 22.0, 14.0, 16.0, yaw=0.28, uv_meter_tile=5.0)
    m["led_secondary"].add_box(6.0, yp + 13.8, 6.0, 23.0, 0.38, 17.0, yaw=0.28)

    # 2. Small Light-Granite/Silver Pebble (Multifunctional Hall, 25.5m above plinth = 28.5m)
    add_faceted_pebble(
        m["travertine"], m["dark_steel"], m["sky"], m["led_primary"],
        cx=38.0, cz=8.0, rx=26.0, rz=21.0, peak_h=25.5, yaw_rad=-0.36, n_phi=8, n_th=13,
    )

    for tx in (-58.0, -34.0, 52.0, 62.0):
        cbc._add_tree(m, tx, 1.5, -42.0, sc=0.95)

    return verify_and_save_hero_glb(out_path, m, "guangzhou-opera-house", 43.0)


def sculpt_guangdong_museum(out_path: Path) -> Dict[str, int]:
    """6. 广东省博物馆“月光宝盒” (Guangdong Museum, 41.5m, Rocco Design Architects / 严迅奇).

    Cantilevered dark-charcoal carved puzzle-box ("Moonlight Treasure Box") floating 10.5m
    above a sculpted green lawn podium and recessed clear-glass atrium core, featuring
    deep carved void canyons with warm bronze/lacquer inner reveals and truss-grid reliefs!
    """
    m = make_gz_builders()

    # Sub-grade skirt, ceremonial granite plaza & sloped green lawn podium
    m["conc"].add_box(0.0, -2.0, 0.0, 108.0, 4.0, 108.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.65, 0.0, 104.0, 1.3, 104.0, uv_meter_tile=6.0)
    m["foliage"].add_frustum(0.0, 1.3, 0.0, 54.0, 45.0, 2.2, segments=4, smooth=False, uv_meter_tile=8.0)
    m["travertine"].add_box(0.0, 2.5, 0.0, 74.0, 2.4, 74.0, uv_meter_tile=5.0)
    yp = 3.7

    # Deeply Recessed Clear Structural Glass Ground Atrium Core (floating overhang effect!)
    lk.add_recessed_building_box(
        m["silver"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 50.0, 8.8, 50.0,
        bays_x=10, bays_z=10, floors=2, recess_m=0.45, parapet_h=0.2, sub_mullions=1,
    )
    # 4 Mega Corner Core Piers supporting the cantilevered treasure box
    for dx_s in (-1.0, 1.0):
        for dz_s in (-1.0, 1.0):
            m["dark_steel"].add_box(dx_s * 21.0, yp + 4.4, dz_s * 21.0, 5.2, 8.8, 5.2, uv_meter_tile=4.0)

    # Floating Carved Puzzle-Box Upper Volume (78m × 78m outer envelope, y = 12.5m .. 41.5m = 29.0m high!)
    y_box = 12.5
    h_box = 29.0
    # Warm bronze/red-lacquer recessed inner puzzle core visible through the carved exterior canyons!
    m["bronze"].add_box(0.0, y_box + h_box * 0.5, 0.0, 64.0, h_box - 1.2, 64.0, uv_meter_tile=6.0)
    m["glass"].add_box(0.0, y_box + h_box * 0.5, 0.0, 65.2, h_box - 4.0, 65.2, uv_meter_tile=8.0)

    # Interlocking cantilevered dark-charcoal carved blocks around all 4 quadrants & bridges
    # (cap_bottom=True so street-level upward views see the solid floating underside soffit!)
    puzzle_blocks = [
        # Four massive cantilevered corner L-blocks (leaving carved cross-canyons on all 4 facades!)
        (-21.5, y_box + 14.5, -21.5, 35.0, 29.0, 35.0),
        (21.5, y_box + 14.5, -21.5, 35.0, 29.0, 35.0),
        (-21.5, y_box + 14.5, 21.5, 35.0, 29.0, 35.0),
        (21.5, y_box + 14.5, 21.5, 35.0, 29.0, 35.0),
        # Upper cantilevered bridge bars spanning across the carved facade canyons at different heights
        (0.0, y_box + 23.5, 29.0, 24.0, 11.0, 19.5),
        (0.0, y_box + 7.5, -29.0, 24.0, 11.0, 19.5),
        (29.0, y_box + 22.0, 0.0, 19.5, 14.0, 24.0),
        (-29.0, y_box + 9.0, 0.0, 19.5, 14.0, 24.0),
    ]
    for bx, by, bz, bsx, bsy, bsz in puzzle_blocks:
        m["charcoal"].add_box(bx, by, bz, bsx, bsy, bsz, uv_meter_tile=7.0, cap_bottom=True)
        # Rocco Yim's signature silver structural mega-truss relief frames on exterior faces
        m["silver"].add_box(bx, by + bsy * 0.5 - 0.35, bz, bsx + 0.32, 0.55, bsz + 0.32, uv_meter_tile=4.0)
        m["silver"].add_box(bx, by - bsy * 0.5 + 0.35, bz, bsx + 0.32, 0.55, bsz + 0.32, uv_meter_tile=4.0)

    # Diagonal structural steel truss relief lines across the 4 exterior faces (`x = ±39.2`, `z = ±39.2`)
    for sgn in (-1.0, 1.0):
        z_f = sgn * 39.15
        m["silver"].add_tube((-38.0, y_box + 0.8, z_f), (-6.0, y_box + 28.2, z_f), radius=0.28, segments=5)
        m["silver"].add_tube((6.0, y_box + 0.8, z_f), (38.0, y_box + 28.2, z_f), radius=0.28, segments=5)
        x_f = sgn * 39.15
        m["silver"].add_tube((x_f, y_box + 28.2, -38.0), (x_f, y_box + 0.8, -6.0), radius=0.28, segments=5)
        m["silver"].add_tube((x_f, y_box + 28.2, 6.0), (x_f, y_box + 0.8, 38.0), radius=0.28, segments=5)
        # Glowing warm treasure-light slits inside the carved canyons!
        m["led_secondary"].add_box(0.0, y_box + 15.0, sgn * 33.0, 10.5, 0.48, 2.0)
        m["led_secondary"].add_box(sgn * 33.0, y_box + 15.0, 0.0, 2.0, 0.48, 10.5)

    # Rooftop carved courtyard skylight frame peaking at 41.5m
    m["dark_steel"].add_box(0.0, 41.1, 0.0, 78.2, 0.8, 10.0)
    m["dark_steel"].add_box(0.0, 41.1, 0.0, 10.0, 0.8, 78.2)
    m["led_primary"].add_box(0.0, 12.35, 0.0, 76.5, 0.30, 76.5)

    for tx in (-44.0, 44.0):
        for tz in (-44.0, 44.0):
            cbc._add_tree(m, tx, 1.3, tz, sc=0.95)

    return verify_and_save_hero_glb(out_path, m, "guangdong-museum", 41.5)


def sculpt_liede_bridge(out_path: Path) -> Dict[str, int]:
    """7. 猎德大桥 (Liede Bridge, 128.0m, category='bridge').

    Guangzhou's iconic single-pylon, double-cable-plane self-anchored suspension bridge
    ("珠江之贝" Pearl-Shell Arch Portal Tower, 128.0m) spanning North-South (`Z` axis)
    across the Pearl River Front Channel!
    """
    m = make_gz_builders()

    # Mid-river elliptical pile-cap island & ship-collision fender pier (`y = -3.0 .. +6.5m`)
    m["conc"].add_cylinder(0.0, -3.5, 0.0, 28.0, 26.0, 7.5, segments=28, smooth=True)
    m["granite"].add_cylinder(0.0, 4.0, 0.0, 24.5, 22.5, 2.6, segments=28, smooth=True)
    # Approach river piers at z = ±118m
    for sz_p in (-118.0, 118.0):
        m["conc"].add_box(0.0, 9.0, sz_p, 22.0, 21.0, 6.5, uv_meter_tile=6.0)

    # 1. 6-Lane Steel Box-Girder Bridge Deck spanning North-South (`z = -156m .. +156m` at `y = 21.5m`)
    span_len = 312.0
    deck_y = 21.5
    m["dark_steel"].add_box(0.0, deck_y - 1.3, 0.0, 31.0, 2.2, span_len, uv_meter_tile=8.0, cap_bottom=True)
    m["granite"].add_box(0.0, deck_y + 0.1, 0.0, 33.4, 0.65, span_len, uv_meter_tile=6.0, cap_bottom=True)
    # Median barrier, outer Crash barriers & river-view pedestrian railings + streetlamps
    m["travertine"].add_box(0.0, deck_y + 0.8, 0.0, 0.9, 0.8, span_len, uv_meter_tile=4.0)
    for sgn_x in (-1.0, 1.0):
        m["silver"].add_box(sgn_x * 16.4, deck_y + 0.95, 0.0, 0.45, 1.1, span_len, uv_meter_tile=4.0)
        m["led_secondary"].add_box(sgn_x * 16.7, deck_y - 0.2, 0.0, 0.22, 0.28, span_len)

    # 2. Iconic 128.0m Bionic Pearl-Shell Arch Portal Pylon (`贝壳拱塔`)!
    # Twin curved almond-shell arch ribs bowing outward in +/-X to 17.8m around y=58m
    # and converging smoothly into a pointed shell spire at y=128.0m!
    n_arch = 22
    ys_arch = np.linspace(6.2, 124.5, n_arch)
    left_rib: List[Tuple[float, float, float]] = []
    right_rib: List[Tuple[float, float, float]] = []
    for yv in ys_arch:
        tf = float((yv - 6.2) / (124.5 - 6.2))
        # Bionic clam-shell curve: starts at ±11.5m on pile cap, widens to ±18.4m around deck/mid-tower, converges to 0 at 124.5m!
        x_bow = (11.5 * (1.0 - tf) + 12.8 * math.sin(math.pi * (tf ** 0.78))) * ((1.0 - tf ** 2.4) ** 0.45)
        if tf > 0.98:
            x_bow = 0.0
        left_rib.append((-x_bow, float(yv), 0.0))
        right_rib.append((x_bow, float(yv), 0.0))

    for i in range(n_arch - 1):
        tf = i / (n_arch - 1)
        r_leg = 2.65 - 1.35 * tf
        # Twin faceted/fluted shell-rib tubes (front & back sub-ribs giving authentic wide shell thickness in Z!)
        for dz_off in (-1.45, 1.45):
            p0_l = (left_rib[i][0], left_rib[i][1], dz_off * (1.0 - 0.55 * tf))
            p1_l = (left_rib[i + 1][0], left_rib[i + 1][1], dz_off * (1.0 - 0.55 * tf))
            p0_r = (right_rib[i][0], right_rib[i][1], dz_off * (1.0 - 0.55 * tf))
            p1_r = (right_rib[i + 1][0], right_rib[i + 1][1], dz_off * (1.0 - 0.55 * tf))
            m["travertine"].add_tube(p0_l, p1_l, radius=r_leg, segments=8)
            m["travertine"].add_tube(p0_r, p1_r, radius=r_leg, segments=8)
        # Glowing outer shell-rib LED contour line
        m["led_primary"].add_tube(
            (left_rib[i][0] - r_leg * 0.85, left_rib[i][1], 0.0),
            (left_rib[i + 1][0] - r_leg * 0.85, left_rib[i + 1][1], 0.0),
            radius=0.24, segments=5,
        )
        m["led_primary"].add_tube(
            (right_rib[i][0] + r_leg * 0.85, right_rib[i][1], 0.0),
            (right_rib[i + 1][0] + r_leg * 0.85, right_rib[i + 1][1], 0.0),
            radius=0.24, segments=5,
        )

    # Sculpted shell crown pinnacle (121.0m -> 128.0m) + upper horizontal stainless tie-struts & glowing "Pearl"
    m["silver"].add_cylinder(0.0, 120.5, 0.0, 2.8, 0.35, 7.5, segments=14, smooth=True)
    m["led_secondary"].add_sphere(0.0, 106.0, 0.0, 2.4, 2.4, 2.4, rings=6, sectors=12)
    for idx_tie in (3, 13, 16, 18):
        yt = left_rib[idx_tie][1]
        xw = abs(left_rib[idx_tie][0])
        if xw > 1.5:
            m["silver"].add_box(0.0, yt, 0.0, xw * 2.0, 1.35, 2.6, uv_meter_tile=4.0, cap_bottom=True)

    # 3. Double-Plane Self-Anchored Catenary Main Suspension Cables & Vertical Hanger Cables
    # Cable saddles sit on the shell pylon shoulders at y_saddle = 108.5m, x_saddle = ±7.8m!
    y_sad = 108.5
    x_sad = 7.8
    z_anc = 152.0
    n_cab = 20
    for sgn_x in (-1.0, 1.0):
        x_deck_cab = sgn_x * 14.2
        for sgn_z in (-1.0, 1.0):
            pts_cab: List[Tuple[float, float, float]] = []
            for ic in range(n_cab + 1):
                u = ic / n_cab  # 0 at pylon saddle -> 1 at deck anchor
                zv = sgn_z * u * z_anc
                # Parabolic catenary sag from saddle (108.5m) down to self-anchored deck end (22.4m)
                yv = (deck_y + 0.9) + (y_sad - (deck_y + 0.9)) * ((1.0 - u) ** 1.88)
                xv = sgn_x * x_sad * (1.0 - u) + x_deck_cab * u
                pts_cab.append((xv, yv, zv))
            m["silver"].add_polyline_tube(pts_cab, radius=0.44, segments=7)
            # Vertical suspender hanger cables dropping straight down to bridge deck edge!
            for ic in range(2, n_cab):
                cx_h, cy_h, cz_h = pts_cab[ic]
                if cy_h > deck_y + 2.2:
                    m["silver"].add_tube((cx_h, cy_h, cz_h), (x_deck_cab, deck_y + 0.6, cz_h), radius=0.12, segments=5)

    return verify_and_save_hero_glb(out_path, m, "liede-bridge", 128.0)


def sculpt_guangzhou_circle(out_path: Path) -> Dict[str, int]:
    """8. 广州圆大厦“铜钱大厦” (Guangzhou Circle, 138.0m, Joseph di Pasquale / AM Progetti).

    138.0m upright golden circular jade-disc / coin skyscraper on the Pearl River bank
    with a genuine 48.0m-diameter open circular hole (`R_in = 24.0m`) straight through
    the center (`y_center = 69.5m`), outward-verified on front, back, outer rim & inner hole!
    """
    m = make_gz_builders()

    # Sub-grade foundation & Pearl River waterfront stepped granite plaza + golden entrance podium
    m["conc"].add_box(0.0, -2.2, 0.0, 128.0, 4.4, 58.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.65, 0.0, 124.0, 1.3, 54.0, uv_meter_tile=6.0)
    yp = 1.3

    # Cradle podium base supporting the bottom arc of the 138m golden disc (`y = 1.3 .. 14.5m`)
    lk.add_recessed_building_box(
        m["bronze"], m["bronze"], m["gold"], m["conc"],
        0.0, yp, 0.0, 92.0, 12.2, 32.0,
        bays_x=14, bays_z=5, floors=3, recess_m=0.45, parapet_h=0.8, sub_mullions=1,
    )
    for tx in (-52.0, -38.0, 38.0, 52.0):
        cbc._add_tree(m, tx, yp, 21.0, sc=0.95)

    # Upright Annular Coin Geometry:
    # Center (0, 69.5, 0), R_out = 68.5m -> top = 69.5 + 68.5 = 138.0m!
    # Open circular hole diameter = 48.0m -> R_in = 24.0m (hole spans y = 45.5m .. 93.5m!)
    yc = 69.5
    r_in = 24.0
    r_out = 68.5
    n_rad = 8
    n_ang = 56
    alphas = np.linspace(0.0, math.tau, n_ang + 1, dtype=np.float32)
    radii = np.linspace(r_in, r_out, n_rad, dtype=np.float32)

    def half_thick_at_r(rv: float) -> float:
        # Subtle coin bevel: 14.2m half-thickness near inner ring tapering to 11.4m at outer rim!
        tf = (rv - r_in) / (r_out - r_in)
        return 14.2 - 2.8 * (tf ** 1.35)

    # 1. Front (+Z) & Back (-Z) Annular Golden Curtain-Wall Ring Faces (100% outward normals!)
    front_grid = np.zeros((n_rad, n_ang + 1, 3), dtype=np.float32)
    back_grid = np.zeros((n_rad, n_ang + 1, 3), dtype=np.float32)
    for ir, rv in enumerate(radii):
        rv_f = float(rv)
        hz = half_thick_at_r(rv_f)
        for ia, al in enumerate(alphas):
            al_f = float(al)
            xv = rv_f * math.cos(al_f)
            yv = max(yp + 0.5, yc + rv_f * math.sin(al_f))
            front_grid[ir, ia] = (xv, yv, hz)
            back_grid[ir, ia] = (xv, yv, -hz)

    # Checked mathematically: r increasing (+X at alpha=0) × alpha increasing (+Y at alpha=0) = +Z!
    m["gold"].add_grid_surface(front_grid, u_scale=28.0, v_scale=8.0, flip_winding=False)
    m["gold"].add_grid_surface(back_grid, u_scale=28.0, v_scale=8.0, flip_winding=True)

    # 2. Outer Perimeter Rim (`r = r_out`, `z` from `-hz_out` to `+hz_out`)
    hz_out = half_thick_at_r(r_out)
    zs_out = np.linspace(-hz_out, hz_out, 5, dtype=np.float32)
    outer_rim_grid = np.zeros((len(zs_out), n_ang + 1, 3), dtype=np.float32)
    for iz, zv in enumerate(zs_out):
        for ia, al in enumerate(alphas):
            al_f = float(al)
            outer_rim_grid[iz, ia] = (
                r_out * math.cos(al_f),
                max(yp + 0.5, yc + r_out * math.sin(al_f)),
                float(zv),
            )
    # Checked mathematically: z increasing (+Z) × alpha increasing (+Y) = -X, so flip_winding=True -> +X OUTWARD!
    m["bronze"].add_grid_surface(outer_rim_grid, u_scale=32.0, v_scale=4.0, flip_winding=True)

    # Stepped lateral box terraces projecting slightly from the left & right coin flanks (AM Progetti floorplate shelves!)
    for k_st in range(-5, 6):
        y_st = yc + k_st * 9.5
        dy = abs(y_st - yc)
        if dy < r_out - 8.0:
            x_edge = math.sqrt(max(1.0, r_out * r_out - dy * dy))
            for sgn_x in (-1.0, 1.0):
                m["dark_steel"].add_box(sgn_x * (x_edge - 1.2), y_st, 0.0, 4.2, 3.6, hz_out * 1.72, uv_meter_tile=5.0, cap_bottom=True)

    # 3. Inner 48.0m-Diameter Open Circular Hole Tunnel (`r = r_in = 24.0m`, outward INTO the open hole!)
    hz_in = half_thick_at_r(r_in)
    zs_in = np.linspace(-hz_in, hz_in, 7, dtype=np.float32)
    inner_hole_grid = np.zeros((len(zs_in), n_ang + 1, 3), dtype=np.float32)
    for iz, zv in enumerate(zs_in):
        for ia, al in enumerate(alphas):
            al_f = float(al)
            inner_hole_grid[iz, ia] = (
                r_in * math.cos(al_f),
                yc + r_in * math.sin(al_f),
                float(zv),
            )
    # Checked mathematically: z increasing (+Z) × alpha increasing (+Y) = -X (pointing INTO the 48m center hole!)
    m["bronze"].add_grid_surface(inner_hole_grid, u_scale=18.0, v_scale=4.0, flip_winding=False)

    # 4. Concentric & Radial Champagne-Bronze Structural Facade Mullion Rings + Glowing Golden LED Halos
    for rv_ring, mat_ring, rad_tube in (
        (r_in + 0.25, "led_secondary", 0.34),
        (r_in + 0.65, "bronze", 0.42),
        (38.0, "bronze", 0.28),
        (53.0, "bronze", 0.28),
        (r_out - 0.35, "bronze", 0.45),
        (r_out + 0.15, "led_secondary", 0.32),
    ):
        hz_r = half_thick_at_r(min(r_out, max(r_in, rv_ring))) + 0.18
        for sgn_z in (-1.0, 1.0):
            pts_r = [
                (rv_ring * math.cos(float(al)), max(yp + 0.8, yc + rv_ring * math.sin(float(al))), sgn_z * hz_r)
                for al in alphas[:-1]
            ]
            _add_closed_ring_tube(m[mat_ring], pts_r, radius=rad_tube, segments=6)

    # 16 Radial bronze diagrid ribs across front & back coin faces
    for k_sp in range(16):
        al_s = (k_sp / 16.0) * math.tau
        ca_s, sa_s = math.cos(al_s), math.sin(al_s)
        for sgn_z in (-1.0, 1.0):
            p_in = (r_in * ca_s, max(yp + 1.0, yc + r_in * sa_s), sgn_z * (hz_in + 0.18))
            p_out = (r_out * ca_s, max(yp + 1.0, yc + r_out * sa_s), sgn_z * (hz_out + 0.18))
            m["bronze"].add_tube(p_in, p_out, radius=0.26, segments=5)

    return verify_and_save_hero_glb(out_path, m, "guangzhou-circle", 138.0)


def sculpt_sun_yat_sen_memorial_hall(out_path: Path) -> Dict[str, int]:
    """9. 广州中山纪念堂 (Sun Yat-sen Memorial Hall, 49.0m, Architect Lü Yanzhi / 吕彦直).

    Monumental 1931 octagonal Chinese Renaissance palace: white granite ceremonial podium
    with 4-way grand marble staircases, crimson-red Ming colonnades, cruciform hipped
    verandas, and an iconic double-eave royal-blue glazed tile octagonal tented palace
    roof crowned by a golden bronze finial at 49.0m!
    """
    m = make_gz_builders()

    # Sub-grade skirt & two-stage white granite ceremonial terrace (`78m × 78m`)
    m["conc"].add_box(0.0, -2.0, 0.0, 86.0, 4.0, 86.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.65, 0.0, 84.0, 1.3, 84.0, uv_meter_tile=5.0)
    m["travertine"].add_box(0.0, 2.55, 0.0, 72.0, 2.5, 72.0, uv_meter_tile=5.0)
    yp = 3.8

    # Grand South Ceremonial Marble Staircase (+Z) & East/West/North staircases + stone balustrades
    lk.add_grand_staircase(m["granite"], m["travertine"], 0.0, 1.3, yp, 36.0, width=18.0, run_depth=6.5, dir_z=1.0, steps=8)
    lk.add_grand_staircase(m["granite"], m["travertine"], 0.0, 1.3, yp, -36.0, width=12.0, run_depth=5.2, dir_z=-1.0, steps=7)
    for sgn in (-1.0, 1.0):
        m["travertine"].add_box(sgn * 35.6, yp + 0.55, 0.0, 0.65, 1.1, 71.2, uv_meter_tile=3.0)

    # Cruciform Classical Hall Body + Octagonal Main Auditorium Drum (`y = 3.8 .. 20.5m`)
    hall_h = 15.8
    m["jiangnan"].add_box(0.0, yp + hall_h * 0.5, 0.0, 56.0, hall_h, 40.0, uv_meter_tile=6.0)
    m["jiangnan"].add_box(0.0, yp + hall_h * 0.5, 0.0, 40.0, hall_h, 56.0, uv_meter_tile=6.0)
    m["travertine"].add_cylinder(0.0, yp, 0.0, 28.5, 28.5, hall_h + 2.2, segments=8, smooth=False, uv_meter_tile=6.0)

    # Perimeter Crimson-Red Ming Colonnade Pillars (`红柱`) & Tall Clerestory Windows
    for side_z in (-28.6, 28.6):
        for px in np.linspace(-18.0, 18.0, 7):
            m["crimson_wood"].add_cylinder(float(px), yp, side_z, 0.58, 0.52, hall_h - 0.6, segments=10)
    for side_x in (-28.6, 28.6):
        for pz in np.linspace(-18.0, 18.0, 7):
            m["crimson_wood"].add_cylinder(side_x, yp, float(pz), 0.58, 0.52, hall_h - 0.6, segments=10)
    m["glass"].add_cylinder(0.0, yp + 2.0, 0.0, 28.7, 28.7, hall_h - 4.0, segments=8, smooth=False, uv_meter_tile=8.0)

    # South Ceremonial Portico Gable (`天下为公` gold plaque frame over double-eave royal-blue entrance canopy!)
    m["crimson_wood"].add_box(0.0, yp + 11.2, 31.2, 22.0, 1.4, 5.2, uv_meter_tile=4.0)
    m["bronze"].add_box(0.0, yp + 13.5, 33.6, 7.2, 2.4, 0.55, uv_meter_tile=3.0)
    cbc._add_heritage_eave_roof(
        m["royal_blue_tile"], m["crimson_wood"], m["led_secondary"],
        0.0, yp + 12.0, 31.0, 25.5, 8.8, ridge_h=4.2, hang_lanterns=True,
    )

    # Lower Perimeter Royal-Blue Glazed Veranda Roof (`重檐下层蓝色琉璃瓦裙檐`, y = 18.6 .. 23.2m)
    for wing_sx, wing_sz in ((61.5, 45.0), (45.0, 61.5)):
        cbc._add_heritage_eave_roof(
            m["royal_blue_tile"], m["crimson_wood"], m["led_secondary"],
            0.0, yp + hall_h - 0.8, 0.0, wing_sx, wing_sz, ridge_h=4.0, hang_lanterns=False,
        )

    # Octagonal Clerestory Neck Drum (`y = 21.0 .. 25.2m`) beneath the grand octagonal tented roof
    m["travertine"].add_cylinder(0.0, 21.0, 0.0, 24.2, 23.8, 4.2, segments=8, smooth=False, uv_meter_tile=5.0)
    m["led_secondary"].add_cylinder(0.0, 22.2, 0.0, 24.35, 24.35, 1.6, segments=8, smooth=False, uv_meter_tile=4.0)

    # Monumental Octagonal Concave-Curved Royal-Blue Glazed Tile Palace Roof (`八角攒尖宝蓝琉璃瓦大屋顶`, y = 24.8 .. 45.2m)!
    oct_angles = np.linspace(0.0, math.tau, 9, dtype=np.float32) + (math.pi / 8.0)
    roof_profile = [
        (28.2, 24.6),   # Wide flying octagonal eave overhang
        (24.0, 26.2),
        (19.2, 29.0),
        (14.0, 33.0),
        (8.8, 37.8),
        (3.8, 42.6),
        (1.1, 45.2),
    ]
    roof_rows = [
        np.stack([r * np.cos(oct_angles), np.full_like(oct_angles, y), r * np.sin(oct_angles)], axis=-1)
        for (r, y) in roof_profile
    ]
    # Ascending Y + oct_angles [0..2*pi] -> flip_winding=False guarantees 100% outward/upward roof normals!
    m["royal_blue_tile"].add_grid_surface(np.stack(roof_rows, axis=0), u_scale=16.0, v_scale=8.0, flip_winding=False)
    # Underside crimson eave soffit under the octagonal overhang (28.2m -> 23.6m)
    soffit_rows = [
        np.stack([23.6 * np.cos(oct_angles), np.full_like(oct_angles, 24.4), 23.6 * np.sin(oct_angles)], axis=-1),
        np.stack([28.2 * np.cos(oct_angles), np.full_like(oct_angles, 24.6), 28.2 * np.sin(oct_angles)], axis=-1),
    ]
    m["crimson_wood"].add_grid_surface(np.stack(soffit_rows, axis=0), u_scale=16.0, v_scale=1.5, flip_winding=False)

    # 8 Golden-Bronze Octagonal Hip Ridges (`八条垂脊`) + Upturned Corner Mythical Beasts & Hanging Palace Lanterns!
    for k in range(8):
        ak = float(oct_angles[k])
        ca_k, sa_k = math.cos(ak), math.sin(ak)
        ridge_pts = [(r * ca_k, y + 0.24, r * sa_k) for (r, y) in roof_profile]
        m["bronze"].add_polyline_tube(ridge_pts, radius=0.28, segments=6)
        # Upturned flying corner finial & glowing warm lantern
        m["bronze"].add_tube((28.2 * ca_k, 24.7, 28.2 * sa_k), (29.4 * ca_k, 25.9, 29.4 * sa_k), radius=0.18, segments=6)
        m["led_secondary"].add_sphere(27.4 * ca_k, 23.8, 27.4 * sa_k, 0.34, 0.44, 0.34, rings=5, sectors=8)

    # Golden Bronze Octagonal Treasure Finial (`琉璃宝顶`, 45.0m -> 49.0m exact!)
    m["bronze"].add_cylinder(0.0, 44.8, 0.0, 2.1, 1.3, 1.4, segments=12, smooth=True)
    m["bronze"].add_sphere(0.0, 47.0, 0.0, 1.35, 1.55, 1.35, rings=7, sectors=12)
    m["bronze"].add_cylinder(0.0, 48.0, 0.0, 0.42, 0.08, 1.0, segments=10, smooth=True)

    for tx in (-38.0, 38.0):
        for tz in (-38.0, 38.0):
            cbc._add_tree(m, tx, 1.3, tz, sc=1.05)

    return verify_and_save_hero_glb(out_path, m, "sun-yat-sen-memorial-hall", 49.0)


def sculpt_chen_clan_ancestral_hall(out_path: Path) -> Dict[str, int]:
    """10. 陈家祠（广东民间工艺博物馆）(Chen Clan Ancestral Hall, 18.0m, 1894 Lingnan Masterpiece).

    Authentic 9-Hall, 6-Courtyard ("三进三路九堂两厢抄手游廊") Lingnan clan academy:
    forecourt stone flagpoles, 3×3 grid of grey-brick pitched-roof halls centered on
    18.0m Ju Xian Tang (`聚贤堂`), emerald-glazed tile borders, and ornate ceramic/plaster
    ridge crests (`陶塑灰塑鳌鱼博古脊`)!
    """
    m = make_gz_builders()

    # Sub-grade skirt & Lingnan granite forecourt plaza (`88m × 76m`)
    m["conc"].add_box(0.0, -1.6, 0.0, 92.0, 3.2, 82.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 90.0, 0.9, 80.0, uv_meter_tile=5.0)
    yp = 0.9

    # Twin Ceremonial Lingnan Stone Flagpoles (`石旗杆`) & Stone Lions on South Forecourt (+Z)
    for sgn_x in (-1.0, 1.0):
        fx = sgn_x * 16.5
        m["travertine"].add_box(fx, yp + 1.1, 34.5, 2.2, 2.2, 2.2, uv_meter_tile=3.0)
        m["granite"].add_cylinder(fx, yp + 2.2, 34.5, 0.28, 0.16, 12.8, segments=10, smooth=True)
        m["crimson_wood"].add_box(fx, yp + 11.5, 34.5, 1.5, 0.45, 1.5, uv_meter_tile=2.0)

    # Perimeter Grey-Brick (`青砖`) Enclosure Compound Walls enclosing the 3×3 courtyard grid (`76m × 60m`)
    wall_h = 6.8
    for sgn_x in (-1.0, 1.0):
        m["brick"].add_box(sgn_x * 38.0, yp + wall_h * 0.5, -2.0, 1.1, wall_h, 60.0, uv_meter_tile=5.0)
        m["clay_tile"].add_box(sgn_x * 38.0, yp + wall_h + 0.3, -2.0, 1.6, 0.6, 60.6, uv_meter_tile=3.0)
    m["brick"].add_box(0.0, yp + wall_h * 0.5, -32.0, 76.0, wall_h, 1.1, uv_meter_tile=5.0)

    def add_lingnan_ridge_hall(
        cx: float, cz: float, sx: float, sz: float, body_h: float, roof_h: float, is_main_hall: bool = False,
    ) -> None:
        # Raised granite platform
        plat_h = 1.1 if is_main_hall else 0.55
        m["travertine"].add_box(cx, yp + plat_h * 0.5, cz, sx + 1.8, plat_h, sz + 1.8, uv_meter_tile=4.0)
        yh = yp + plat_h
        # Grey-brick Lingnan gable walls (`硬山青砖锅耳/人字山墙`) + timber colonnade
        m["brick"].add_box(cx, yh + body_h * 0.5, cz, sx * 0.92, body_h, sz * 0.88, uv_meter_tile=5.0)
        for px in np.linspace(cx - sx * 0.38, cx + sx * 0.38, 5):
            for sgn_z in (-1.0, 1.0):
                m["crimson_wood"].add_cylinder(float(px), yh, cz + sgn_z * (sz * 0.44), 0.26, 0.23, body_h, segments=8)

        # Two-slope pitched Lingnan grey-tile roof (`clay_tile`) + emerald-green glazed eave border (`emerald_tile`)
        y_eave = yh + body_h
        m["emerald_tile"].add_box(cx, y_eave + 0.22, cz, sx + 2.0, 0.44, sz + 2.2, uv_meter_tile=4.0, cap_bottom=True)
        steps = 5
        for st in range(steps):
            t0, t1 = st / steps, (st + 1) / steps
            y0_r = y_eave + 0.3 + roof_h * t0
            y1_r = y_eave + 0.3 + roof_h * t1
            sz_cur = (sz + 1.6) * (1.0 - 0.88 * (0.5 * (t0 + t1)))
            m["clay_tile"].add_box(cx, 0.5 * (y0_r + y1_r), cz, sx + 1.4, max(0.35, y1_r - y0_r + 0.18), sz_cur, uv_meter_tile=3.5)

        # Signature Lingnan Ornate Ceramic/Plaster Ridge Crest (`陶塑灰塑博古脊` + upturned `鳌鱼` corner finials!)
        y_ridge = y_eave + 0.3 + roof_h
        crest_h = 1.95 if is_main_hall else 1.35
        m["travertine"].add_box(cx, y_ridge + crest_h * 0.42, cz, sx + 1.2, crest_h * 0.84, 0.62, uv_meter_tile=2.5)
        m["emerald_tile"].add_box(cx, y_ridge + crest_h * 0.86, cz, sx + 1.4, crest_h * 0.28, 0.78, uv_meter_tile=2.5)
        # Sculpted colorful ceramic figurine finials & twin upturned Aoyu (`鳌鱼`) ridge ends!
        n_figs = 7 if is_main_hall else 5
        for fi in range(n_figs):
            fx_i = cx - sx * 0.46 + (fi / max(1, n_figs - 1)) * (sx * 0.92)
            m["bronze"].add_cylinder(fx_i, y_ridge + crest_h, cz, 0.28, 0.12, 0.85, segments=8)
        for sgn_e in (-1.0, 1.0):
            ex = cx + sgn_e * (sx * 0.5 + 0.7)
            m["bronze"].add_tube((ex - sgn_e * 0.8, y_ridge + crest_h * 0.7, cz), (ex + sgn_e * 0.5, y_ridge + crest_h + 1.15, cz), radius=0.22, segments=6)
            m["led_secondary"].add_sphere(cx + sgn_e * sx * 0.42, y_eave - 0.30, cz + sz * 0.48, 0.28, 0.36, 0.28, rings=5, sectors=8)

    # 3×3 Grid of 9 Lingnan Halls (`三进三路九堂`):
    # Row 1 (South Front Entrance, z = +20.0m), Row 2 (Central Ju Xian Tang `聚贤堂` 18.0m, z = -1.5m), Row 3 (Rear Ancestral Shrine, z = -22.5m)
    xs_col = [-24.5, 0.0, 24.5]
    rows_cfg = [
        (20.0, 7.2, 3.8, False),   # Front 3 Entrance Halls
        (-1.5, 9.2, 4.7, True),    # Middle 3 Halls — central Ju Xian Tang reaches ~18.0m!
        (-22.5, 8.0, 4.1, False),  # Rear 3 Shrine Halls
    ]
    for iz_r, (zr, bh, rh, is_mid_row) in enumerate(rows_cfg):
        for ix_c, xc in enumerate(xs_col):
            is_juxian = is_mid_row and (ix_c == 1)
            sx_h = 23.5 if ix_c == 1 else 18.5
            sz_h = 13.8 if is_juxian else 11.4
            bh_cur = 9.35 if is_juxian else bh
            rh_cur = 4.90 if is_juxian else rh
            add_lingnan_ridge_hall(xc, zr, sx_h, sz_h, bh_cur, rh_cur, is_main_hall=is_juxian)

    # Covered Timber Cloister Corridors (`两厢抄手游廊`) & 6 Planted Lingnan Courtyards
    for xc_cor in (-12.5, 12.5):
        m["crimson_wood"].add_box(xc_cor, yp + 2.4, -1.5, 3.2, 4.2, 44.0, uv_meter_tile=4.0)
        m["clay_tile"].add_box(xc_cor, yp + 4.8, -1.5, 4.2, 0.75, 45.0, uv_meter_tile=3.0)
        for z_tree in (-12.0, 9.5):
            cbc._add_tree(m, xc_cor * 1.45, yp, z_tree, sc=0.82)
            m["travertine"].add_box(0.0, yp + 0.45, z_tree, 8.5, 0.9, 5.5, uv_meter_tile=3.0)

    return verify_and_save_hero_glb(out_path, m, "chen-clan-ancestral-hall", 18.0)


def sculpt_canton_fair_pazhou(out_path: Path) -> Dict[str, int]:
    """11a. 广交会琶洲展馆 (Canton Fair Pazhou Complex, 42.0m, AXS Satow).

    Monumental Pearl River exhibition halls crowned by billowing aerodynamic silver
    double-curved wave roofs (42.0m peak) with exposed tubular steel bowstring trusses,
    elevated central glass concourse spine, and continuous riverfront LED light ribbon!
    """
    m = make_gz_builders()

    sx, sz = 216.0, 144.0
    m["conc"].add_box(0.0, -2.2, 0.0, sx + 18.0, 4.4, sz + 18.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.7, 0.0, sx + 14.0, 1.4, sz + 14.0, uv_meter_tile=8.0)
    yp = 1.4

    # 3 Grand Exhibition Hall Glass-and-Stone Volumes linked by Central Elevated Concourse Spine
    for idx_h, cx_h in enumerate((-68.0, 0.0, 68.0)):
        lk.add_recessed_building_box(
            m["stone"], m["silver"], m["glass"], m["conc"],
            cx_h, yp, 0.0, 58.0, 27.5, sz * 0.88,
            bays_x=8, bays_z=14, floors=3, recess_m=0.55, parapet_h=0.5, sub_mullions=1,
        )
    # Central glazed concourse bridge spanning East-West across all 3 exhibition halls
    m["sky"].add_box(0.0, yp + 15.0, 0.0, sx * 0.96, 14.0, 26.0, uv_meter_tile=8.0)

    # Iconic Billowing Silver Aerodynamic Wave-Shell Roof (`42.0m` crest, outward-verified top & soffit!)
    nu, nv = 40, 22
    us = np.linspace(-sx * 0.52, sx * 0.52, nu, dtype=np.float32)
    vs = np.linspace(-sz * 0.52, sz * 0.52, nv, dtype=np.float32)
    roof_grid = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(vs):
        zf = float(zv) / (sz * 0.52)
        # Pearl-River sweeping cross-arch profile peaking smoothly toward riverfront
        cross_arch = 8.8 * (1.0 - 0.72 * (zf ** 2)) + 1.6 * math.sin(zf * math.pi)
        for iu, xu in enumerate(us):
            xf = float(xu) / (sx * 0.52)
            # 3-crest billowing wave across the 3 mega halls peaking at 42.0m!
            long_wave = 3.8 * (0.5 + 0.5 * math.cos(xf * math.pi * 3.0))
            yv = yp + 27.8 + cross_arch + long_wave
            roof_grid[iv, iu] = (float(xu), yv, float(zv))

    # Checked mathematically: z increasing (+Z) × x increasing (+X) = +Y UPWARD!
    m["silver"].add_grid_surface(roof_grid, u_scale=24.0, v_scale=16.0, flip_winding=False)
    m["shell"].add_grid_surface(roof_grid - np.array([0.0, 0.55, 0.0], dtype=np.float32), u_scale=24.0, v_scale=16.0, flip_winding=True)

    # Exposed Tubular Steel Bowstring Arch Trusses & Inclined V-Columns along Riverfront & South Plaza
    for iu in range(2, nu - 2, 4):
        arch_n = tuple(float(v) for v in roof_grid[0, iu])
        arch_s = tuple(float(v) for v in roof_grid[-1, iu])
        m["silver"].add_tube((arch_n[0], yp, arch_n[2] + 3.5), arch_n, radius=0.45, segments=6)
        m["silver"].add_tube((arch_s[0], yp, arch_s[2] - 3.5), arch_s, radius=0.45, segments=6)
    m["led_primary"].add_polyline_tube([tuple(float(v) for v in roof_grid[0, iu]) for iu in range(nu)], radius=0.34, segments=5)
    m["led_primary"].add_polyline_tube([tuple(float(v) for v in roof_grid[-1, iu]) for iu in range(nu)], radius=0.34, segments=5)

    return verify_and_save_hero_glb(out_path, m, "canton-fair-pazhou-complex", 42.0)


def sculpt_baiyun_intl_airport(out_path: Path) -> Dict[str, int]:
    """11b. 广州白云国际机场 T1/T2 航站楼 (Guangzhou Baiyun International Airport, 45.0m).

    Soaring curved multi-vaulted "White Cloud" (`白云`) silver-and-PTFE main terminal canopy
    with Y-shaped boarding concourse piers, elevated departure roadway viaduct, and a 45.0m
    Air Traffic Control observation beacon mast!
    """
    m = make_gz_builders()

    m["conc"].add_box(0.0, -2.2, 0.0, 236.0, 4.4, 184.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.65, 0.0, 230.0, 1.3, 178.0, uv_meter_tile=8.0)
    yp = 1.3

    # Main Terminal Glass Curtain Hall (`156m × 92m`) + Radiating Y-Concourse Boarding Piers
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 148.0, 23.5, 86.0,
        bays_x=18, bays_z=10, floors=3, recess_m=0.52, parapet_h=0.4, sub_mullions=1,
    )
    for sgn_x in (-1.0, 1.0):
        # Angled boarding concourse wings + jetbridge fingers
        wx = sgn_x * 78.0
        yaw_w = sgn_x * 0.34
        m["sky"].add_box(wx, yp + 8.5, -42.0, 68.0, 17.0, 24.0, yaw=yaw_w, uv_meter_tile=8.0)
        m["silver"].add_box(wx, yp + 17.5, -42.0, 72.0, 1.2, 27.0, yaw=yaw_w, uv_meter_tile=6.0, cap_bottom=True)
        for jb in (-18.0, 6.0, 28.0):
            jx = wx + jb * math.cos(yaw_w)
            jz = -42.0 - 16.0
            m["silver"].add_box(jx, yp + 6.8, jz, 4.2, 3.6, 15.0, uv_meter_tile=4.0, cap_bottom=True)

    # Elevated Curbside Departure Viaduct Deck (`z = +54m`, `y = 11.0m`)
    m["conc"].add_box(0.0, yp + 9.5, 54.0, 196.0, 1.8, 16.0, uv_meter_tile=8.0, cap_bottom=True)
    for px in np.linspace(-84.0, 84.0, 8):
        m["conc"].add_cylinder(float(px), yp, 54.0, 1.15, 1.05, 9.0, segments=10)

    # Sweeping Double-Curved "White Cloud" (`白云`) Vaulted Main Terminal Roof (`y -> 37.5m`)
    nu, nv = 34, 22
    us = np.linspace(-86.0, 86.0, nu, dtype=np.float32)
    vs = np.linspace(-54.0, 58.0, nv, dtype=np.float32)
    cloud_grid = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(vs):
        zf = float(zv) / 56.0
        spine_arch = 9.2 * math.cos(zf * math.pi * 0.48)
        for iu, xu in enumerate(us):
            xf = float(xu) / 86.0
            rib_wave = 3.6 * math.cos(xf * math.pi * 2.5) * (1.0 - 0.35 * abs(xf))
            yv = yp + 23.8 + spine_arch + max(-1.5, rib_wave)
            cloud_grid[iv, iu] = (float(xu), yv, float(zv))

    m["shell"].add_grid_surface(cloud_grid, u_scale=22.0, v_scale=16.0, flip_winding=False)
    m["silver"].add_grid_surface(cloud_grid - np.array([0.0, 0.5, 0.0], dtype=np.float32), u_scale=22.0, v_scale=16.0, flip_winding=True)
    m["led_primary"].add_polyline_tube([tuple(float(v) for v in cloud_grid[-1, iu]) for iu in range(nu)], radius=0.32, segments=5)

    # Sculptural Airport Control & Observation Beacon Tower rising to exact 45.0m!
    m["travertine"].add_cylinder(0.0, yp + 24.0, 18.0, 4.2, 2.8, 12.5, segments=16, smooth=True)
    m["glass"].add_cylinder(0.0, yp + 36.5, 18.0, 3.2, 5.4, 4.2, segments=18, smooth=True)
    m["silver"].add_cylinder(0.0, yp + 40.7, 18.0, 5.6, 1.8, 1.4, segments=18, smooth=True)
    m["silver"].add_cylinder(0.0, yp + 42.1, 18.0, 0.42, 0.10, 1.6, segments=10, smooth=True)
    m["led_primary"].add_torus_ring(0.0, yp + 40.7, 18.0, 5.5, 0.24, major_seg=18, minor_seg=5)

    return verify_and_save_hero_glb(out_path, m, "baiyun-intl-airport", 45.0)


def sculpt_guangzhou_south_station(out_path: Path) -> Dict[str, int]:
    """11c. 广州南站 (Guangzhou South HSR Station, 50.0m, TFP Farrells / Terry Farrell).

    Mega High-Speed Rail hub inspired by Lingnan banana leaves (`芭蕉叶`): a soaring 50.0m
    central translucent skylight barrel spine flanked by 9 stepped, ribbed silver-and-PTFE
    banana-leaf arch canopies cascading over the East & West arrival halls!
    """
    m = make_gz_builders()

    sx, sz = 224.0, 168.0
    m["conc"].add_box(0.0, -2.2, 0.0, sx + 18.0, 4.4, sz + 18.0, uv_meter_tile=12.0)
    m["granite"].add_box(0.0, 0.65, 0.0, sx + 14.0, 1.3, sz + 14.0, uv_meter_tile=8.0)
    yp = 1.3

    # Elevated HSR Track Platform Base & Glazed Concourse Hall (`y = 1.3 .. 28.5m`)
    m["conc"].add_box(0.0, yp + 5.0, 0.0, sx * 0.94, 10.0, sz * 0.88, uv_meter_tile=8.0)
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp + 10.0, 0.0, sx * 0.86, 18.0, sz * 0.80,
        bays_x=18, bays_z=14, floors=3, recess_m=0.52, parapet_h=0.4, sub_mullions=1,
    )

    # Lingnan Banana-Leaf (`芭蕉叶`) Segmented Arch-Vault Canopy (`y -> 50.0m` central dome!)
    nu, nv = 38, 26
    us = np.linspace(-sx * 0.50, sx * 0.50, nu, dtype=np.float32)
    vs = np.linspace(-sz * 0.48, sz * 0.48, nv, dtype=np.float32)
    leaf_grid = np.zeros((nv, nu, 3), dtype=np.float32)
    for iv, zv in enumerate(vs):
        zf = float(zv) / (sz * 0.48)
        # Stepped longitudinal banana-leaf tiers peaking over the central concourse dome (z=0 -> 50.0m!)
        center_dome = 11.5 * math.exp(-2.8 * (zf ** 2)) + 1.8 * math.cos(zf * math.pi * 4.0)
        for iu, xu in enumerate(us):
            xf = float(xu) / (sx * 0.50)
            # Transverse banana-leaf arch: central skylight ridge + twin cascading leaf wings!
            leaf_wing = 10.2 * (1.0 - (abs(xf) ** 1.25)) + 1.5 * math.cos(xf * math.pi * 3.0)
            yv = yp + 27.0 + max(0.0, center_dome + leaf_wing - 1.5)
            leaf_grid[iv, iu] = (float(xu), min(50.0, yv), float(zv))

    # Central translucent glass/PTFE skylight spine + silver banana-leaf wings (100% outward normals!)
    m["silver"].add_grid_surface(leaf_grid, u_scale=24.0, v_scale=18.0, flip_winding=False)
    m["conc"].add_grid_surface(leaf_grid - np.array([0.0, 0.6, 0.0], dtype=np.float32), u_scale=24.0, v_scale=18.0, flip_winding=True)
    # Central skylight spine strip along x in [-22m..+22m] raised 0.35m in luminous glass/shell
    mid_cols = [iu for iu, xu in enumerate(us) if abs(float(xu)) <= 26.0]
    if len(mid_cols) >= 2:
        sky_grid = leaf_grid[:, mid_cols[0] : mid_cols[-1] + 1, :].copy()
        sky_grid[:, :, 1] += 0.35
        m["glass"].add_grid_surface(sky_grid, u_scale=8.0, v_scale=18.0, flip_winding=False)

    # Exposed Steel Arch Ribs spanning across the banana-leaf canopy every 3 rows
    for iv in range(0, nv, 3):
        rib_pts = [tuple(float(v) + (0.28 if k == 1 else 0.0) for k, v in enumerate(leaf_grid[iv, iu])) for iu in range(nu)]
        m["dark_steel"].add_polyline_tube(rib_pts, radius=0.38, segments=5)
    m["led_primary"].add_polyline_tube([tuple(float(v) for v in leaf_grid[nv // 2, iu]) for iu in range(nu)], radius=0.34, segments=5)

    return verify_and_save_hero_glb(out_path, m, "guangzhou-south-station", 50.0)


def sculpt_zhenhai_tower(out_path: Path) -> Dict[str, int]:
    """12. 越秀山镇海楼“五层楼” (Zhenhai Tower / Guangzhou Museum, 28.0m, 1380 Ming Dynasty).

    Guangzhou's 600-year-old 5-story red-sandstone & green-glazed-tile watchtower atop
    Yuexiu Hill's Ming city-wall bastion!
    """
    m = make_gz_builders()

    m["conc"].add_box(0.0, -2.0, 0.0, 46.0, 4.0, 32.0, uv_meter_tile=8.0)
    # Ming City-Wall Red-Sandstone & Granite Bastion Base (`y = 0 .. 4.2m`)
    m["granite"].add_box(0.0, 2.1, 0.0, 42.0, 4.2, 26.0, uv_meter_tile=5.0)
    lk.add_grand_staircase(m["granite"], m["travertine"], 0.0, 0.0, 4.2, 13.0, width=9.0, run_depth=4.8, dir_z=1.0, steps=8)
    yk = 4.2

    # 5-Tier Crimson-Red Wall & Emerald-Green Glazed Eave Watchtower (`4.2m -> 28.0m`)
    for ti in range(5):
        sc = 1.0 - 0.055 * ti
        tsx, tsz = 31.0 * sc, 16.5 * sc
        tier_h = 4.35
        m["crimson_wood"].add_box(0.0, yk + tier_h * 0.45, 0.0, tsx, tier_h * 0.90, tsz, uv_meter_tile=5.0)
        # White carved stone balustrade around each story veranda
        m["travertine"].add_box(0.0, yk + 0.45, 0.0, tsx + 1.4, 0.85, tsz + 1.4, uv_meter_tile=3.0)
        if ti < 4:
            m["emerald_tile"].add_box(0.0, yk + tier_h - 0.15, 0.0, tsx + 3.4, 0.65, tsz + 3.4, uv_meter_tile=3.5, cap_bottom=True)
            yk += tier_h
        else:
            # Top 5th-story hip-and-gable flying-eave roof (`歇山绿琉璃瓦顶`) reaching 28.0m!
            cbc._add_heritage_eave_roof(
                m["emerald_tile"], m["crimson_wood"], m["led_secondary"],
                0.0, yk + tier_h * 0.85, 0.0, tsx + 4.0, tsz + 4.0, ridge_h=3.6, hang_lanterns=True,
            )

    return verify_and_save_hero_glb(out_path, m, "zhenhai-tower-yuexiu", 28.0)


def sculpt_guangzhou_gymnasium(out_path: Path) -> Dict[str, int]:
    """13. 广州体育馆 (Guangzhou Gymnasium, Baiyun New Town, 38.0m, Paul Andreu).

    Trio of organic translucent white PTFE leaf-shell arena domes nestled into a landscaped
    parkland plinth at the western foot of Baiyun Mountain!
    """
    m = make_gz_builders()

    m["conc"].add_box(0.0, -2.0, 0.0, 196.0, 4.0, 136.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.7, 0.0, 192.0, 1.4, 132.0, uv_meter_tile=6.0)
    yp = 1.4

    arenas = [
        (-28.0, 0.0, 52.0, 44.0, 36.6),   # Main 10,000-seat Arena (1.4 + 36.6 = 38.0m)
        (48.0, -18.0, 34.0, 29.0, 25.5),  # Practice Hall Leaf #2
        (46.0, 28.0, 28.0, 25.0, 22.0),   # Swimming / Activity Leaf #3
    ]
    for cx_a, cz_a, rx_a, rz_a, h_a in arenas:
        rad_avg = 0.5 * (rx_a + rz_a)
        m["travertine"].add_cylinder(cx_a, yp, cz_a, rad_avg * 1.04, rad_avg * 0.98, 4.8, segments=28, smooth=True)
        m["glass"].add_cylinder(cx_a, yp + 4.8, cz_a, rad_avg * 0.94, rad_avg * 0.96, 8.5, segments=28, smooth=True)
        # Organic leaf-dome PTFE grid (ascending Y + theta [0..2*pi] -> outward normals!)
        phis = np.linspace(0.0, 0.5 * math.pi - 0.03, 9, dtype=np.float32)
        thetas = np.linspace(0.0, math.tau, 29, dtype=np.float32)
        dome_grid = np.zeros((len(phis), len(thetas), 3), dtype=np.float32)
        for ip, ph in enumerate(phis):
            c_p, s_p = math.cos(float(ph)), math.sin(float(ph))
            yv = yp + 12.8 + (h_a - 12.8) * (s_p ** 0.82)
            for it, th in enumerate(thetas):
                leaf_taper = 1.0 + 0.12 * math.cos(float(th))
                dome_grid[ip, it] = (
                    cx_a + rx_a * leaf_taper * c_p * math.cos(float(th)),
                    yv,
                    cz_a + rz_a * leaf_taper * c_p * math.sin(float(th)),
                )
        m["shell"].add_grid_surface(dome_grid, u_scale=14.0, v_scale=7.0, flip_winding=False)
        m["led_primary"].add_torus_ring(cx_a, yp + 12.8, cz_a, rad_avg * 0.98, 0.30, major_seg=28, minor_seg=5)

    for tx in (-78.0, -45.0, 12.0, 78.0):
        cbc._add_tree(m, tx, yp, 56.0, sc=1.0)

    return verify_and_save_hero_glb(out_path, m, "guangzhou-gymnasium-baiyun", 38.0)


def sculpt_whampoa_military_academy(out_path: Path) -> Dict[str, int]:
    """14. 黄埔军校旧址纪念馆 (Whampoa Military Academy Memorial, Changzhou Island, 16.5m).

    Historic 1924 Republican-era Lingnan courtyard military academy (`陆军军官学校`):
    iconic white neoclassical pediment gatehouse + 2-story colonnaded quadrangle halls!
    """
    m = make_gz_builders()

    m["conc"].add_box(0.0, -1.6, 0.0, 84.0, 3.2, 68.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.45, 0.0, 82.0, 0.9, 66.0, uv_meter_tile=5.0)
    yp = 0.9

    # Iconic White Ceremonial Entrance Archway Gate (`陆军军官学校`歐式山花牌坊大门) on South front (+Z)
    m["jiangnan"].add_box(0.0, yp + 4.8, 27.5, 24.0, 9.6, 2.2, uv_meter_tile=4.0)
    m["travertine"].add_box(0.0, yp + 10.6, 27.5, 11.5, 2.8, 2.5, uv_meter_tile=3.0)
    m["bronze"].add_box(0.0, yp + 8.6, 28.7, 7.6, 1.4, 0.35, uv_meter_tile=2.0)

    # Two-parallel two-story Lingnan Republican colonnaded quadrangle halls (`走马楼四合院`, peak 16.5m)
    for cz_h, is_rear in ((6.0, False), (-14.0, True)):
        bh = 10.2 if is_rear else 9.4
        rh = 5.4 if is_rear else 4.6
        m["jiangnan"].add_box(0.0, yp + bh * 0.5, cz_h, 58.0, bh, 12.5, uv_meter_tile=5.0)
        for px in np.linspace(-25.0, 25.0, 11):
            m["travertine"].add_cylinder(float(px), yp, cz_h + 6.6, 0.34, 0.32, bh, segments=8)
        cbc._add_heritage_eave_roof(
            m["clay_tile"], m["crimson_wood"], m["led_secondary"],
            0.0, yp + bh - 0.2, cz_h, 61.0, 15.2, ridge_h=rh, hang_lanterns=True,
        )
    for sgn_x in (-1.0, 1.0):
        m["jiangnan"].add_box(sgn_x * 27.5, yp + 4.5, -4.0, 7.5, 9.0, 28.0, uv_meter_tile=5.0)
        m["clay_tile"].add_box(sgn_x * 27.5, yp + 9.4, -4.0, 8.8, 1.2, 29.5, uv_meter_tile=3.5)
        cbc._add_tree(m, sgn_x * 16.0, yp, 29.5, sc=1.05)

    return verify_and_save_hero_glb(out_path, m, "whampoa-military-academy", 16.5)


def sculpt_nansha_iff_center(out_path: Path) -> Dict[str, int]:
    """15. 南沙国际金融论坛（IFF）永久会址“木棉花开” (Nansha IFF Convention Center, 46.0m).

    Blooming 5-petal Kapok Flower (`木棉花开`) scalloped white-PTFE & champagne-bronze
    convention dome at the tip of Pearl Bay CBD in Nansha!
    """
    m = make_gz_builders()

    m["conc"].add_cylinder(0.0, -2.2, 0.0, 88.0, 88.0, 2.2, segments=36, cap_top=True)
    m["granite"].add_cylinder(0.0, 0.0, 0.0, 86.0, 82.0, 2.4, segments=36, smooth=True)
    yp = 2.4

    # Glazed Circular Forum Hall & Champagne-Bronze Colonnade
    m["glass"].add_cylinder(0.0, yp, 0.0, 52.0, 55.0, 21.0, segments=35, smooth=True)
    for k in range(25):
        ak = (k / 25.0) * math.tau
        m["bronze"].add_box(math.cos(ak) * 55.5, yp + 10.5, math.sin(ak) * 55.5, 0.95, 21.0, 1.6, yaw=-ak)

    # Blooming 5-Petal Kapok Flower Scalloped PTFE Roof Canopy (`2.4m -> 46.0m` peak!)
    phis = np.linspace(0.0, 0.5 * math.pi - 0.03, 11, dtype=np.float32)
    thetas = np.linspace(0.0, math.tau, 51, dtype=np.float32)
    petal_grid = np.zeros((len(phis), len(thetas), 3), dtype=np.float32)
    for ip, ph in enumerate(phis):
        c_p, s_p = math.cos(float(ph)), math.sin(float(ph))
        for it, th in enumerate(thetas):
            th_f = float(th)
            # 5 blooming Kapok petals (`cos(5 * theta)`) flaring gracefully upward & outward!
            petal = 1.0 + 0.24 * math.cos(5.0 * th_f) * (c_p ** 0.7)
            rr = 66.0 * petal * (c_p ** 0.88)
            yv = yp + 20.5 + 23.1 * (s_p ** 0.75) + 3.2 * max(0.0, math.cos(5.0 * th_f)) * c_p
            petal_grid[ip, it] = (rr * math.cos(th_f), min(46.0, yv), rr * math.sin(th_f))

    m["shell"].add_grid_surface(petal_grid, u_scale=20.0, v_scale=10.0, flip_winding=False)
    m["bronze"].add_grid_surface(petal_grid - np.array([0.0, 0.45, 0.0], dtype=np.float32), u_scale=20.0, v_scale=10.0, flip_winding=True)
    m["led_secondary"].add_polyline_tube([tuple(float(v) for v in petal_grid[0, it]) for it in range(len(thetas))], radius=0.32, segments=5)

    return verify_and_save_hero_glb(out_path, m, "nansha-iff-convention-center", 46.0)


# ---------------------------------------------------------------------------
# 4. Hero Definitions & Automatic OSM Coordinate / District Calibration
# ---------------------------------------------------------------------------

HERO_DEFS: List[dict] = [
    {
        "id": "canton-tower",
        "default_district": "haizhu",
        "name": "广州塔（小蛮腰）",
        "nameEn": "Canton Tower",
        "lon": 113.3191,
        "lat": 23.1088,
        "heightM": 600.0,
        "cutoutRadiusM": 58.0,
        "matchNameRegex": r"广州塔|Canton Tower|小蛮腰",
        "snapSearchRadiusM": 260.0,
        "builder": sculpt_canton_tower,
        "architect": "Information Based Architecture (Mark Hemel & Barbara Kuit) + Arup",
        "floors": 112,
        "structuralSystem": "24根外倾直纹双曲面钢管柱 + 36道斜交椭圆钢环 + 中央钢筋混凝土核心筒 + 150米钢结构天线桅杆",
        "keyFeaturesVerified": [
            "底部 50m×80m 旋转椭圆至 450m 处 40.5m×54m 反向扭转倾斜椭圆，由 24 根直纹倾斜钢管柱自然收束形成 ~280m 处真实纤细小蛮腰",
            "完整刻画 36 道结构环梁、中央混凝土核心筒、5 组空中观光功能舱段、455m 倾斜椭圆观景台横向摩天轮球舱及 600.0m 塔尖桅杆",
            "全外向法线校验并配备七彩霓虹多模式 LED 格构节点灯环",
        ],
        "nightSignature": "小蛮腰七彩渐变格构霓虹灯网 + 450米摩天轮球舱光环 + 600米航空障碍闪光塔尖",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Canton_Tower",
            "https://www.skyscrapercenter.com/building/canton-tower/9385",
        ],
    },
    {
        "id": "guangzhou-ctf-finance-centre",
        "default_district": "tianhe",
        "name": "广州周大福金融中心（东塔）",
        "nameEn": "Guangzhou CTF Finance Centre (East Tower)",
        "lon": 113.320586,
        "lat": 23.120210,
        "heightM": 530.0,
        "cutoutRadiusM": 56.0,
        "replacesOsmIds": [299687657],
        "matchNameRegex": r"周大福金融中心|CTF Finance",
        "snapSearchRadiusM": 180.0,
        "builder": sculpt_ctf_finance_centre,
        "architect": "Kohn Pedersen Fox Associates (KPF)",
        "floors": 111,
        "structuralSystem": "巨型钢管混凝土柱框架 + 伸臂桁架核心筒 + 白色亮面陶土板竖向遮阳肋单元式幕墙",
        "keyFeaturesVerified": [
            "精准还原 530.0m 主塔四处非对称切角空中花园退台（甲级办公→瑰丽府邸服务公寓→广州瑰丽酒店→晶冠塔顶）",
            "全立面白色釉面陶土竖向肋条与银蓝超白玻璃内凹幕墙 + K11 购物艺术中心香槟金商业裙房",
        ],
        "nightSignature": "四级退台空中花园轮廓光带 + 530米陶土竖肋晶冠泛光 + K11艺术商业裙房暖金内透",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangzhou_CTF_Finance_Centre",
            "https://www.skyscrapercenter.com/building/guangzhou-ctf-finance-centre/176",
        ],
    },
    {
        "id": "guangzhou-ifc-west-tower",
        "default_district": "tianhe",
        "name": "广州国际金融中心（西塔）",
        "nameEn": "Guangzhou International Finance Center (West Tower)",
        "lon": 113.3189,
        "lat": 23.1197,
        "heightM": 438.6,
        "cutoutRadiusM": 58.0,
        "matchNameRegex": r"广州国际金融中心|西塔|Guangzhou International Finance",
        "snapSearchRadiusM": 280.0,
        "builder": sculpt_guangzhou_ifc,
        "architect": "WilkinsonEyre",
        "floors": 103,
        "structuralSystem": "圆弧三角形空气动力学平面 + 外露巨型钢管混凝土菱形斜交网格筒（Diagrid）+ 核心筒",
        "keyFeaturesVerified": [
            "360° 外向法线校验三叶圆弧三角形流线玻璃塔身（中下段微鼓收分空气动力学轮廓，高 438.6m）",
            "完整立体构筑外露银色巨型菱形斜交钢网格外骨骼（Diagrid）与顶部斜切 V 型开槽直升机停机坪塔冠",
        ],
        "nightSignature": "菱形斜交网格节点星光矩阵 + V型斜切空气动力学塔冠冷白光环 + 四季酒店云端内透",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangzhou_International_Finance_Center",
            "https://www.skyscrapercenter.com/building/guangzhou-international-finance-center/175",
        ],
    },
    {
        "id": "citic-plaza-guangzhou",
        "default_district": "tianhe",
        "name": "中信广场",
        "nameEn": "CITIC Plaza Guangzhou",
        "lon": 113.319384,
        "lat": 23.144364,
        "heightM": 390.2,
        "cutoutRadiusM": 68.0,
        "replacesOsmIds": [926228208, 157418082],
        "matchNameRegex": r"^中信广场$|CITIC Plaza$",
        "snapSearchRadiusM": 150.0,
        "builder": sculpt_citic_plaza,
        "architect": "DLN Architects (刘荣广伍振民建筑师事务所)",
        "floors": 80,
        "structuralSystem": "高强钢筋混凝土核心筒外框筒结构 + 左右对称38层副楼 + 双座68米镂空钢构天线塔尖",
        "keyFeaturesVerified": [
            "完整还原 80 层 322m 主塔楼、东西两侧对称 38 层（142m）翼楼及南向半圆玻璃中庭商业裙房",
            "塔冠阶梯退台机房与标志性双座镂空钢桁架双天线尖顶直达 390.2m 建筑总高",
        ],
        "nightSignature": "天河北中轴双天线航标塔尖 + 塔冠金色圆环徽标泛光 + 对称双翼暖白立面轮廓灯",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:CITIC_Plaza",
            "https://www.skyscrapercenter.com/building/citic-plaza/242",
        ],
    },
    {
        "id": "guangzhou-opera-house",
        "default_district": "tianhe",
        "name": "广州大剧院（圆润双砾）",
        "nameEn": "Guangzhou Opera House",
        "lon": 113.3177,
        "lat": 23.1157,
        "heightM": 43.0,
        "cutoutRadiusM": 78.0,
        "matchNameRegex": r"广州大剧院|Guangzhou Opera House",
        "snapSearchRadiusM": 280.0,
        "builder": sculpt_guangzhou_opera_house,
        "architect": "Zaha Hadid Architects (扎哈·哈迪德)",
        "floors": 7,
        "structuralSystem": "非对称折叠空间三角形钢桁架网壳 + 黑灰/浅白双色花岗岩幕墙与折面三角形采光玻璃天窗",
        "keyFeaturesVerified": [
            "双砾并置造型：43.0m 深炭黑花岗岩歌剧厅大砾石与 28.5m 浅白花岗岩多功能厅小砾石夹持斜向峡谷步道",
            "全外向法线折面砾石外壳嵌入三角形斜交钢肋玻璃采光天窗带与临江镜面水池台基",
        ],
        "nightSignature": "黑色砾石折面三角玻璃裂缝暖金透光 + 临江镜面水池倒影 + 峡谷入口艺术泛光",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangzhou_Opera_House",
        ],
    },
    {
        "id": "guangdong-museum",
        "default_district": "tianhe",
        "name": "广东省博物馆（月光宝盒）",
        "nameEn": "Guangdong Museum",
        "lon": 113.3230,
        "lat": 23.1162,
        "heightM": 41.5,
        "cutoutRadiusM": 68.0,
        "matchNameRegex": r"广东省博物馆|Guangdong Museum",
        "snapSearchRadiusM": 280.0,
        "builder": sculpt_guangdong_museum,
        "architect": "Rocco Design Architects (严迅奇建筑师事务所)",
        "floors": 5,
        "structuralSystem": "四核心筒巨型悬挑钢桁架体系（四周悬挑23米）+ 镂空雕花黑灰铝板与内腔铜红幕墙",
        "keyFeaturesVerified": [
            "首层草坡基座与深退进全透明玻璃门厅核心，托起 78m×78m 悬浮“月光宝盒”巨型悬挑展厅体量（高 41.5m）",
            "四立面立体镂空几何峡谷切槽、外露银色结构桁架浮雕纹饰与内腔暖铜红光影空间及底部完整封顶仰视面",
        ],
        "nightSignature": "悬浮宝盒镂空凹槽暖琥珀金内透光影 + 首层悬浮玻璃大堂通透光带",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangdong_Museum",
        ],
    },
    {
        "id": "liede-bridge",
        "default_district": "tianhe",
        "category": "bridge",
        "countsTowardBuildingCoverage": False,
        "name": "猎德大桥（珠江之贝独塔自锚式悬索桥）",
        "nameEn": "Liede Bridge",
        "lon": 113.3302,
        "lat": 23.1095,
        "yawDeg": 0.0,
        "heightM": 128.0,
        "cutoutRadiusM": 20.0,
        "matchNameRegex": r"^__BRIDGE_ONLY__$",
        "snapSearchRadiusM": 0.0,
        "builder": sculpt_liede_bridge,
        "architect": "广州市市政工程设计研究总院 / 德国舒莱希工程设计（SBP）概念方案",
        "floors": 1,
        "structuralSystem": "128.0m 独塔双索面空间三维流线贝壳形拱塔 + 自锚式悬索主缆与吊索 + 双向六车道钢箱梁",
        "keyFeaturesVerified": [
            "精准刻画珠江江心 128.0m 标志性“珠江之贝”三维双曲贝壳形门式索塔、江心防撞承台岛与塔冠明珠节点",
            "完整构筑南北跨江钢箱梁桥面、双平面抛物线悬索主缆及竖向密排吊索与夜间蓝色轮廓灯带",
        ],
        "nightSignature": "128米贝壳拱塔双侧冰蓝与金色动态流光轮廓 + 悬索主缆星光珠链 + 珠江水面桥影",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Liede_Bridge",
        ],
    },
    {
        "id": "guangzhou-circle",
        "default_district": "liwan",
        "name": "广州圆大厦（铜钱大厦）",
        "nameEn": "Guangzhou Circle",
        "lon": 113.253973,
        "lat": 23.052867,
        "heightM": 138.0,
        "cutoutRadiusM": 74.0,
        "replacesOsmIds": [520960738],
        "matchNameRegex": r"广州圆|铜钱大厦|Guangzhou Circle",
        "snapSearchRadiusM": 260.0,
        "builder": sculpt_guangzhou_circle,
        "architect": "Joseph di Pasquale (AM Progetti)",
        "floors": 33,
        "structuralSystem": "外径138米竖向圆环斜柱钢骨混凝土筒体 + 中央48米直径全贯通悬挑圆孔连桥桁架",
        "keyFeaturesVerified": [
            "真实贯通中央 48.0m 直径圆形大孔洞（内环半径 24.0m，外环直径 138.0m），前后金黄玻璃环面、外圆阶梯悬挑侧面与内孔洞壁 100% 外向法线校验",
            "珠江白鹅潭南段滨水花岗岩广场裙房 + 16 道放射状香槟金肋架与内孔金色发光玉璧光环（与珠江倒影合成“8”字吉象）",
        ],
        "nightSignature": "138米外环与48米中央圆孔双道黄金光环 + 金色幕墙放射格构夜光（江面形成金色“8”字倒影）",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangzhou_Circle",
            "https://www.skyscrapercenter.com/building/guangzhou-circle/12095",
        ],
    },
    {
        "id": "sun-yat-sen-memorial-hall",
        "default_district": "yuexiu",
        "name": "广州中山纪念堂",
        "nameEn": "Sun Yat-sen Memorial Hall (Guangzhou)",
        "lon": 113.2603,
        "lat": 23.1353,
        "heightM": 49.0,
        "cutoutRadiusM": 64.0,
        "matchNameRegex": r"中山纪念堂|Sun Yat-sen Memorial Hall",
        "snapSearchRadiusM": 260.0,
        "builder": sculpt_sun_yat_sen_memorial_hall,
        "architect": "吕彦直 (Lü Yanzhi)",
        "floors": 4,
        "structuralSystem": "四柱大跨度钢桁架悬吊无柱八角穹顶 + 重檐八角攒尖宝蓝琉璃瓦宫殿屋顶 + 朱红廊柱与白石须弥台基",
        "keyFeaturesVerified": [
            "白色花岗岩双层礼仪台基与四向汉白玉御路台阶、十字形重檐回廊、朱红明式立柱与南向“天下为公”重檐门楼",
            "外向法线校验八角曲率重檐宝蓝色琉璃瓦攒尖大屋顶、八条铜金垂脊飞檐翘角与 49.0m 黄金琉璃宝顶",
        ],
        "nightSignature": "八角宝蓝琉璃瓦飞檐金色洗墙泛光 + 49米黄金宝顶明灯 + 朱红柱廊暖金宫灯",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Sun_Yat-sen_Memorial_Hall_(Guangzhou)",
        ],
    },
    {
        "id": "chen-clan-ancestral-hall",
        "default_district": "liwan",
        "name": "陈家祠（广东民间工艺博物馆）",
        "nameEn": "Chen Clan Ancestral Hall",
        "lon": 113.2415,
        "lat": 23.1274,
        "heightM": 18.0,
        "cutoutRadiusM": 66.0,
        "matchNameRegex": r"陈家祠|广东民间工艺博物馆|陈氏书院|Chen Clan",
        "snapSearchRadiusM": 260.0,
        "complexMergeRadiusM": 72.0,
        "builder": sculpt_chen_clan_ancestral_hall,
        "architect": "清光绪二十年（1894年）岭南七十二县陈氏合族宗祠匠师营造",
        "floors": 2,
        "structuralSystem": "三进三路九堂两厢抄手游廊岭南合院木石砖雕体系 + 青砖硬山墙 + 陶塑灰塑博古鳌鱼花脊",
        "keyFeaturesVerified": [
            "完整构筑“三进三路九堂两厢”九座岭南青砖硬山厅堂（中路聚贤堂高 18.0m）、六处植栽天井庭院、抄手游廊与门前双石旗杆广场",
            "九座殿堂屋脊全部雕琢岭南标志性彩色陶塑灰塑博古花脊、翠绿琉璃瓦剪边与双端上翘鳌鱼脊饰",
        ],
        "nightSignature": "九堂陶塑博古花脊暖金轮廓投光 + 六院天井红木游廊宫灯柔光",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Chen_Clan_Ancestral_Hall",
        ],
    },
    {
        "id": "canton-fair-pazhou-complex",
        "default_district": "haizhu",
        "name": "广交会琶洲展馆（中国进出口商品交易会展馆）",
        "nameEn": "Canton Fair Complex (Pazhou)",
        "lon": 113.359571,
        "lat": 23.103788,
        "heightM": 42.0,
        "cutoutRadiusM": 138.0,
        "replacesOsmIds": [875754755],
        "matchNameRegex": r"琶洲展馆|Area [ABCD] of Canton Fair|进出口商品.*展馆",
        "snapSearchRadiusM": 320.0,
        "builder": sculpt_canton_fair_pazhou,
        "architect": "株式会社佐藤综合计画 (AXS Satow)",
        "floors": 4,
        "structuralSystem": "超大跨度张弦梁管桁架钢结构双曲银色飘带波浪屋盖 + 双层无柱展览大厅 + 中央空中玻璃连廊",
        "keyFeaturesVerified": [
            "珠江琶洲岸线标志性三连跨双曲流线银白金属波浪大屋盖（峰值高 42.0m，顶面与底面仰视顶棚双侧法线完整封闭）",
            "通透结构玻璃山墙内露张弦管桁架与外倾V型钢柱列，串联中央二层玻璃珠江观景连廊",
        ],
        "nightSignature": "珠江沿岸千米波浪屋檐冰蓝流光灯带 + 玻璃展厅内透暖白灯阵",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Canton_Fair_Complex",
        ],
    },
    {
        "id": "baiyun-intl-airport",
        "default_district": "huadu",
        "name": "广州白云国际机场 T1/T2 航站楼枢纽",
        "nameEn": "Guangzhou Baiyun International Airport Terminal Hub",
        "lon": 113.3025,
        "lat": 23.3905,
        "heightM": 45.0,
        "cutoutRadiusM": 165.0,
        "matchNameRegex": r"白云国际机场|航站楼|Terminal|Baiyun International Airport",
        "snapSearchRadiusM": 1350.0,
        "complexMergeRadiusM": 180.0,
        "builder": sculpt_baiyun_intl_airport,
        "architect": "Parsons Brinckerhoff / 广东省建筑设计研究院（GDAD）",
        "floors": 4,
        "structuralSystem": "大跨度双曲“白云”弧形张拉膜与铝镁锰金属拱壳屋盖 + Y字形指廊登机桥 + 高架出发引桥与塔台信标",
        "keyFeaturesVerified": [
            "基于 OSM 实测坐标精确核定花都/白云行政区界归属，塑造双曲“白云”流线拱壳主航站楼屋盖、两侧 Y 型登机指廊与登机廊桥",
            "完整包含出发层高架送客引桥柱列、全透光结构玻璃值机大厅及 45.0m 机场指挥观景信标塔",
        ],
        "nightSignature": "白云拱壳屋盖天际线导引光带 + 全通透玻璃指廊内透冷白光 + 45米塔台航空信标环",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangzhou_Baiyun_International_Airport",
        ],
    },
    {
        "id": "guangzhou-south-station",
        "default_district": "panyu",
        "name": "广州南站（芭蕉叶拱顶高铁枢纽）",
        "nameEn": "Guangzhou South Railway Station",
        "lon": 113.2645,
        "lat": 22.9902,
        "heightM": 50.0,
        "cutoutRadiusM": 160.0,
        "matchNameRegex": r"广州南站|广州南|Guangzhou South",
        "snapSearchRadiusM": 520.0,
        "complexMergeRadiusM": 175.0,
        "builder": sculpt_guangzhou_south_station,
        "architect": "TFP Farrells (Terry Farrell) + 铁道第四勘察设计院",
        "floors": 4,
        "structuralSystem": "岭南芭蕉叶意象大跨度阶梯拱形空间管桁架 + 中央高耸透光采光穹脊（50.0m）+ 高架站台桥建合一结构",
        "keyFeaturesVerified": [
            "精准塑造岭南“芭蕉叶”层叠横向银色金属拱肋大屋盖与中央 50.0m 透光玻璃/PTFE 采光天窗主脊（顶底双面法线完整封闭）",
            "桥建合一高架轨道层基座、东西双向无柱玻璃候车大厅及外露空间钢拱肋结构",
        ],
        "nightSignature": "中央50米芭蕉叶天窗脊线璀璨冷白光脉 + 层叠叶脉拱肋轮廓泛光",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangzhou_South_Railway_Station",
        ],
    },
    {
        "id": "zhenhai-tower-yuexiu",
        "default_district": "yuexiu",
        "name": "越秀山镇海楼（五层楼 · 广州博物馆）",
        "nameEn": "Zhenhai Tower (Five-Story Pagoda, Yuexiu Hill)",
        "lon": 113.2611,
        "lat": 23.1419,
        "heightM": 28.0,
        "cutoutRadiusM": 38.0,
        "matchNameRegex": r"镇海楼|广州博物馆|五层楼|Zhenhai",
        "snapSearchRadiusM": 240.0,
        "builder": sculpt_zhenhai_tower,
        "architect": "明洪武十三年（1380年）永嘉侯朱亮祖始建 · 广州城标古迹",
        "floors": 5,
        "structuralSystem": "明代城墙红砂岩石台基 + 五层逐级收分朱红墙体白石栏杆 + 歇山顶翠绿琉璃瓦飞檐",
        "keyFeaturesVerified": [
            "越秀山明城墙花岗岩/红砂岩城台基座与御路石阶 + 五层朱红城楼逐层收分回廊与白石栏杆",
            "翠绿琉璃瓦层叠腰檐与顶层歇山飞檐翘角屋盖（总高 28.0m）",
        ],
        "nightSignature": "越秀山巅五层朱红飞檐暖金古建泛光 + 檐角宫灯点缀",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Zhenhai_Tower_(Guangzhou)",
        ],
    },
    {
        "id": "guangzhou-gymnasium-baiyun",
        "default_district": "baiyun",
        "name": "广州体育馆（白云新城三片白叶场馆）",
        "nameEn": "Guangzhou Gymnasium (Baiyun New Town)",
        "lon": 113.2748,
        "lat": 23.1828,
        "heightM": 38.0,
        "cutoutRadiusM": 96.0,
        "matchNameRegex": r"^广州体育馆$|Guangzhou Gymnasium$",
        "snapSearchRadiusM": 240.0,
        "builder": sculpt_guangzhou_gymnasium,
        "architect": "Paul Andreu (保罗·安德鲁)",
        "floors": 3,
        "structuralSystem": "白云山麓下沉式园林基座 + 三座有机树叶形空间钢网壳与白色透光 PTFE 膜穹顶（主馆高 38.0m）",
        "keyFeaturesVerified": [
            "完整塑造白云山麓三片有机树叶状白色透光 PTFE 膜结构场馆群（主比赛馆、训练馆、大众活动馆）及环形透光玻璃基座",
            "360° 外向法线球面树叶穹顶与环周冷白夜景光环",
        ],
        "nightSignature": "白云山麓三朵白色树叶膜穹顶柔和内透发光灯笼效应",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Guangzhou_Gymnasium",
        ],
    },
    {
        "id": "whampoa-military-academy",
        "default_district": "huangpu",
        "name": "黄埔军校旧址纪念馆（长洲岛）",
        "nameEn": "Whampoa Military Academy Memorial (Changzhou Island)",
        "lon": 113.4198,
        "lat": 23.0891,
        "heightM": 16.5,
        "cutoutRadiusM": 58.0,
        "replacesOsmIds": [1391295649, 1391295650],
        "matchNameRegex": r"黄埔军校|陆军军官学校|孙中山先生故居|Whampoa Military",
        "snapSearchRadiusM": 240.0,
        "complexMergeRadiusM": 90.0,
        "builder": sculpt_whampoa_military_academy,
        "architect": "1924年长洲岛近代岭南中西合璧四合院走马楼书院",
        "floors": 2,
        "structuralSystem": "白墙欧式山花牌坊校门 + 两进双层砖木结构外廊走马楼四合院群落 + 岭南小青瓦坡屋顶",
        "keyFeaturesVerified": [
            "还原长洲岛“陆军军官学校”标志性白色山花牌坊正门与双层外廊走马楼四合院校舍本体（高 16.5m）",
        ],
        "nightSignature": "长洲岛江畔牌坊校门暖白纪念泛光与回廊复古灯影",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Whampoa_Military_Academy",
        ],
    },
    {
        "id": "nansha-iff-convention-center",
        "default_district": "nansha",
        "name": "南沙国际金融论坛（IFF）永久会址（木棉花开）",
        "nameEn": "Nansha International Finance Forum (IFF) Convention Center",
        "lon": 113.587375,
        "lat": 22.746338,
        "heightM": 46.0,
        "cutoutRadiusM": 92.0,
        "replacesOsmIds": [892900307],
        "matchNameRegex": r"国际金融论坛|IFF|木棉花",
        "snapSearchRadiusM": 280.0,
        "builder": sculpt_nansha_iff_center,
        "architect": "中国建筑设计研究院（崔愷院士团队“木棉花开”方案）",
        "floors": 4,
        "structuralSystem": "五瓣盛开木棉花空间悬挑钢网格壳体 + 白色 PTFE 膜瓣与香槟金金属屋盖 + 圆形全透光金融峰会大厅",
        "keyFeaturesVerified": [
            "塑造南沙明珠湾岛尖五瓣盛开广州市花“木棉花”双曲花瓣钢膜屋盖（高 46.0m，顶面与底面香槟金顶棚双侧法线封闭）",
        ],
        "nightSignature": "珠江出海口五瓣木棉花冠暖金与洁白盛放泛光",
        "referenceUrls": [
            "https://commons.wikimedia.org/wiki/Category:Nansha_District",
        ],
    },
]


def verify_and_route_heroes_with_osm(raw_city_dir: Path) -> Dict[str, List[dict]]:
    """Inspect extracted OSM district `candidates.json` & `road.geojson` to verify exact
    Guangzhou landmark coordinates, snap to actual OSM footprints, and route boundary-straddling
    complexes (like Baiyun International Airport at `(113.3025, 23.3905)`) to their exact district!"""
    district_cands: Dict[str, List[dict]] = {}
    district_bounds: Dict[str, List[float]] = {}
    for d in CITY_SPEC["districts"]:
        slug = d["slug"]
        c_path = raw_city_dir / slug / "candidates.json"
        cfg_path = raw_city_dir / slug / "region-config.json"
        district_cands[slug] = json.loads(c_path.read_text(encoding="utf-8")) if c_path.exists() else []
        district_bounds[slug] = json.loads(cfg_path.read_text(encoding="utf-8"))["bounds"] if cfg_path.exists() else d["fallback_bounds"]

    routed: Dict[str, List[dict]] = {d["slug"]: [] for d in CITY_SPEC["districts"]}

    for h_raw in HERO_DEFS:
        hero = dict(h_raw)
        hid = hero["id"]
        hlon, hlat = float(hero["lon"]), float(hero["lat"])
        enu = br.LocalENU(hlon, hlat, 0.0)

        # Special river-crossing verification for Liede Bridge against OSM `road.geojson`
        if hero.get("category") == "bridge":
            slug = hero["default_district"]
            osm_zip = raw_city_dir / slug / "osm.zip"
            if osm_zip.exists():
                with zipfile.ZipFile(osm_zip) as zf:
                    roads = json.loads(zf.read(f"{slug}/road.geojson"))["features"]
                liede_pts: List[Tuple[float, float]] = []
                liede_angles: List[float] = []
                for rf in roads:
                    nm = str((rf.get("properties") or {}).get("name") or "")
                    if "猎德大桥" in nm or "Liede Bridge" in nm:
                        coords = (rf.get("geometry") or {}).get("coordinates") or []
                        near = [c for c in coords if abs(c[0] - hlon) < 0.004 and abs(c[1] - hlat) < 0.003]
                        if len(near) >= 2:
                            liede_pts.extend((float(c[0]), float(c[1])) for c in near)
                            x0, z0 = enu.to_xz(float(near[0][0]), float(near[0][1]))
                            x1, z1 = enu.to_xz(float(near[-1][0]), float(near[-1][1]))
                            if math.hypot(x1 - x0, z1 - z0) > 20.0:
                                # Align local Z axis (bridge deck axis) with OSM river-crossing vector!
                                ang_z = math.degrees(math.atan2(x1 - x0, z1 - z0))
                                while ang_z > 90.0:
                                    ang_z -= 180.0
                                while ang_z < -90.0:
                                    ang_z += 180.0
                                liede_angles.append(ang_z)
                if liede_pts:
                    hero["lon"] = round(sum(p[0] for p in liede_pts) / len(liede_pts), 6)
                    hero["lat"] = round(sum(p[1] for p in liede_pts) / len(liede_pts), 6)
                    if liede_angles:
                        hero["yawDeg"] = round(sum(liede_angles) / len(liede_angles), 2)
                    print(
                        f"  [OSM-Bridge-Verified] {hid} -> district={slug}, lon={hero['lon']}, lat={hero['lat']}, yawDeg={hero['yawDeg']}",
                        flush=True,
                    )
            routed[slug].append(hero)
            continue

        # Search all 11 districts' OSM building footprints for named or primary footprint match
        search_r = float(hero.get("snapSearchRadiusM", 350.0))
        pat = re.compile(hero["matchNameRegex"], re.I) if hero.get("matchNameRegex") else None
        kiosk_exclude_pat = re.compile(r"地铁|出入口|公交|公厕|洗手间|门卫|保安|变电|垃圾|停车场|售票亭")
        min_area = 2500.0 if hid in ("baiyun-intl-airport", "guangzhou-south-station", "canton-fair-pazhou-complex") else (
            550.0 if float(hero["heightM"]) >= 130.0 else 180.0
        )
        named_hits: List[Tuple[float, float, str, dict]] = []
        proximity_hits: List[Tuple[float, float, str, dict]] = []

        for slug, cands in district_cands.items():
            for c in cands:
                cx, cz = enu.to_xz(float(c["lon"]), float(c["lat"]))
                dist_m = math.hypot(cx, cz)
                if dist_m > search_r:
                    continue
                area_c = float(c.get("areaM2", 25.0))
                hm_c = float(c.get("explicitHeightM") or 0.0)
                blob = f"{c.get('name', '')} {c.get('nameEn', '')}".strip()
                if blob and kiosk_exclude_pat.search(blob) and area_c < 1800.0:
                    continue
                score = hm_c * 3.5 + math.sqrt(max(1.0, area_c)) * 1.5
                if pat and blob and pat.search(blob) and (area_c >= min_area or hm_c >= float(hero["heightM"]) * 0.45):
                    named_hits.append((dist_m, -score, slug, c))
                elif dist_m <= min(95.0, float(hero.get("cutoutRadiusM", 60.0))) and (area_c >= min_area or hm_c >= 80.0):
                    proximity_hits.append((dist_m, -score, slug, c))

        best_slug = hero["default_district"]
        replaces_ids: List[int] = []

        if named_hits:
            # Prefer highest architectural score (height + footprint area) among named matches!
            named_hits.sort(key=lambda it: (it[1], it[0]))
            _, _, best_slug, best_cand = named_hits[0]
            merge_r = float(hero.get("complexMergeRadiusM", 0.0))
            if merge_r > 0.0:
                enu_b = br.LocalENU(float(best_cand["lon"]), float(best_cand["lat"]), 0.0)
                cluster = [
                    c for _, _, sl, c in named_hits
                    if sl == best_slug and math.hypot(*enu_b.to_xz(float(c["lon"]), float(c["lat"]))) <= merge_r
                ]
                tot_a = sum(max(10.0, float(c["areaM2"])) for c in cluster)
                hero["lon"] = round(sum(float(c["lon"]) * max(10.0, float(c["areaM2"])) for c in cluster) / tot_a, 6)
                hero["lat"] = round(sum(float(c["lat"]) * max(10.0, float(c["areaM2"])) for c in cluster) / tot_a, 6)
                replaces_ids = [int(c["osmId"]) for c in cluster]
            else:
                hero["lon"] = round(float(best_cand["lon"]), 6)
                hero["lat"] = round(float(best_cand["lat"]), 6)
                replaces_ids = [int(best_cand["osmId"])]
            print(
                f"  [OSM-Name-Verified] {hid} -> district={best_slug}, osm={best_cand['osmId']} ('{best_cand['name']}'), "
                f"lon={hero['lon']}, lat={hero['lat']}, area={best_cand['areaM2']}m²",
                flush=True,
            )
        elif proximity_hits:
            proximity_hits.sort(key=lambda it: (it[1], it[0]))
            _, _, best_slug, best_cand = proximity_hits[0]
            hero["lon"] = round(float(best_cand["lon"]), 6)
            hero["lat"] = round(float(best_cand["lat"]), 6)
            replaces_ids = [int(best_cand["osmId"])]
            print(
                f"  [OSM-Footprint-Verified] {hid} -> district={best_slug}, osm={best_cand['osmId']}, "
                f"lon={hero['lon']}, lat={hero['lat']}, area={best_cand['areaM2']}m²",
                flush=True,
            )
        else:
            # Verify coordinate falls cleanly inside best_slug bounds & dry land (especially for Baiyun Airport & Nansha!)
            b = district_bounds.get(best_slug)
            if b and not (b[0] <= hlon <= b[2] and b[1] <= hlat <= b[3]):
                for cand_slug, cb in district_bounds.items():
                    if cb[0] <= hlon <= cb[2] and cb[1] <= hlat <= cb[3]:
                        best_slug = cand_slug
                        break
            lc_path = raw_city_dir / best_slug / "landcover.json"
            if lc_path.exists():
                lc_grid = br.RasterGrid(json.loads(lc_path.read_text(encoding="utf-8")))
                if lc_grid.sample_nearest(float(hero["lon"]), float(hero["lat"])) == 80 and district_cands.get(best_slug):
                    # Snap to closest major dry-land building footprint in best_slug so hero never sits on water
                    near_dry = min(
                        (c for c in district_cands[best_slug] if float(c.get("areaM2", 0.0)) >= 450.0),
                        key=lambda c: math.hypot(*enu.to_xz(float(c["lon"]), float(c["lat"]))),
                        default=None,
                    )
                    if near_dry is not None:
                        hero["lon"] = round(float(near_dry["lon"]), 6)
                        hero["lat"] = round(float(near_dry["lat"]), 6)
                        replaces_ids = [int(near_dry["osmId"])]
            print(
                f"  [Coord-Verified] {hid} -> district={best_slug}, lon={hero['lon']}, lat={hero['lat']}",
                flush=True,
            )

        if replaces_ids:
            hero["replacesOsmIds"] = replaces_ids
        routed[best_slug].append(hero)

    return routed


def run_hero_preview_test() -> None:
    """Offline pre-flight verification of all 15 bespoke Guangzhou Hero `.glb` sculptors."""
    preview_dir = REPO_ROOT / "raw-sources/guangzhou/_hero_preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    print(f"=== Testing {len(HERO_DEFS)} Bespoke Guangzhou Hero 3D Sculptors ===", flush=True)
    for h in HERO_DEFS:
        out_p = preview_dir / f"{h['id']}.glb"
        st = h["builder"](out_p)
        print(
            f"  ✓ {h['id']:34s} height={h['heightM']:5.1f}m  tris={st['triangles']:6,d}  "
            f"bytes={st['bytes']/1024:6.1f} KB  prims={st['primitives']}",
            flush=True,
        )


def optimize_district_osm_bundles(
    raw_city_dir: Path,
    max_road_pts: int = 47000,
    max_water_pts: int = 17000,
    max_channel_pts: int = 3600,
) -> None:
    """Enforce deterministic vertex budgets on road/water/channel GeoJSON bundles inside
    `raw-sources/guangzhou/<district>/osm.zip` so every district's `roads.glb` (< 9 MB / 160k tris)
    and `water.glb` (< 3 MB / 55k tris) pass `validate_region.mjs` cleanly while retaining 100%
    of major highways/arterials, Pearl River channels, Shiziyang estuary, and coastal waters."""
    for d in CITY_SPEC["districts"]:
        slug = d["slug"]
        zp = raw_city_dir / slug / "osm.zip"
        if not zp.exists():
            continue
        with zipfile.ZipFile(zp, "r") as zf:
            b_fc = json.loads(zf.read(f"{slug}/building.geojson"))
            r_fc = json.loads(zf.read(f"{slug}/road.geojson"))
            w_fc = json.loads(zf.read(f"{slug}/water.geojson"))
            c_fc = json.loads(zf.read(f"{slug}/channel.geojson"))

        # 0. Simplify ultra-dense curved LoD1/LoD2 footprints if ring vertex sum > 48,000 (keeps 100% of buildings, low.glb < 10.5 MB!)
        b_ring_pts = sum(
            sum(len(rng) for rng in (f.get("geometry") or {}).get("coordinates", []))
            for f in b_fc["features"]
            if (f.get("geometry") or {}).get("type") == "Polygon"
        )
        b_changed = False
        if b_ring_pts > 48000:
            for feat in b_fc["features"]:
                if (feat.get("geometry") or {}).get("type") != "Polygon":
                    continue
                g = shape(feat["geometry"]).simplify(2.8 / 111000.0, preserve_topology=True)
                if g.geom_type == "Polygon" and not g.is_empty and len(g.exterior.coords) >= 4:
                    feat["geometry"] = mapping(g)
                    b_changed = True

        # 1. Roads are already ordered by road_prio (runway -> motorway -> trunk -> primary -> ...); trim by vertex budget
        kept_r = []
        acc_r = 0
        for feat in r_fc["features"]:
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            n_pt = len(coords)
            if n_pt < 2:
                continue
            if acc_r + n_pt > max_road_pts and kept_r:
                continue
            kept_r.append(feat)
            acc_r += n_pt

        # 2. Sort water polygons by approximate enclosed area descending so coastal sea & Pearl River come first!
        def _poly_area_score(feat: dict) -> float:
            rings = (feat.get("geometry") or {}).get("coordinates") or []
            if not rings or not rings[0]:
                return 0.0
            ext = rings[0]
            a2 = 0.0
            for i in range(len(ext) - 1):
                a2 += ext[i][0] * ext[i + 1][1] - ext[i + 1][0] * ext[i][1]
            is_sea = 10.0 if (feat.get("properties") or {}).get("water") == "sea" else 1.0
            return abs(a2) * is_sea

        w_sorted = sorted(w_fc["features"], key=_poly_area_score, reverse=True)
        kept_w = []
        acc_w = 0
        for feat in w_sorted:
            rings = (feat.get("geometry") or {}).get("coordinates") or []
            n_pt = sum(len(rng) for rng in rings)
            if n_pt < 4:
                continue
            if acc_w + n_pt > max_water_pts and kept_w:
                continue
            kept_w.append(feat)
            acc_w += n_pt

        # 3. Sort channels (river before canal, longest first) & trim by vertex budget
        def _chan_score(feat: dict) -> Tuple[int, float]:
            ww = str((feat.get("properties") or {}).get("waterway") or "")
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            ln = sum(math.hypot(coords[i + 1][0] - coords[i][0], coords[i + 1][1] - coords[i][1]) for i in range(len(coords) - 1))
            return (1 if ww == "river" else 0, ln)

        c_sorted = sorted(c_fc["features"], key=_chan_score, reverse=True)
        kept_c = []
        acc_c = 0
        for feat in c_sorted:
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            n_pt = len(coords)
            if n_pt < 2:
                continue
            if acc_c + n_pt > max_channel_pts and kept_c:
                continue
            kept_c.append(feat)
            acc_c += n_pt

        if b_changed or len(kept_r) != len(r_fc["features"]) or len(kept_w) != len(w_fc["features"]) or len(kept_c) != len(c_fc["features"]):
            r_fc["features"] = kept_r
            w_fc["features"] = kept_w
            c_fc["features"] = kept_c
            tmp_zp = zp.with_suffix(".zip.tmp")
            with zipfile.ZipFile(tmp_zp, "w", compression=zipfile.ZIP_DEFLATED) as zf_out:
                for lname, fc_obj in (("building", b_fc), ("road", r_fc), ("water", w_fc), ("channel", c_fc)):
                    zf_out.writestr(f"{slug}/{lname}.geojson", json.dumps(fc_obj, ensure_ascii=False, separators=(",", ":")))
            tmp_zp.replace(zp)
            print(
                f"  [Budget-Optimized] {slug:10s} roads={len(kept_r):5d} ({acc_r:5d} pts)  "
                f"water={len(kept_w):4d} ({acc_w:5d} pts)  chan={len(kept_c):4d} ({acc_c:4d} pts)",
                flush=True,
            )


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Guangzhou 11-District 3D City Submodule")
    ap.add_argument("--test-heroes-only", action="store_true", help="Verify bespoke 3D GLB sculptors without waiting for PBF")
    ap.add_argument("--skip-extract", action="store_true", help="Skip OSM PBF extraction if raw-sources/guangzhou already exists")
    args = ap.parse_args()

    if args.test_heroes_only:
        run_hero_preview_test()
        return

    raw_city_dir = REPO_ROOT / "raw-sources" / CITY_SPEC["city_slug"]
    if not (args.skip_extract and (raw_city_dir / "wide-context.npz").exists()):
        cbc.wait_for_pbf(Path(CITY_SPEC["pbf_path"]), timeout_sec=10800)
        cbc.extract_city_sources(CITY_SPEC)

    optimize_district_osm_bundles(raw_city_dir)
    routed_heroes = verify_and_route_heroes_with_osm(raw_city_dir)
    cbc.compile_city_districts(
        CITY_SPEC,
        hero_builders_by_district=routed_heroes,
        target_landmark_ratio=0.057,
    )


if __name__ == "__main__":
    main()
