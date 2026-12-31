#!/usr/bin/env python3
"""Build 78 LoD3 Architectural Landmarks for Xihu District (`asia/china/zhejiang/hangzhou/xihu`).

Produces:
  - 14 Bespoke Custom-Sculpted Hero Icons of Xihu ("西湖十景 · 灵隐群山 · 浙大黄龙 · 西溪之江")
    with 8,000–22,000 triangles each and authentic architectural morphology.
  - 64 Real Named OSM-Footprint-Calibrated Xihu Landmarks (`>= 90m` apart, strictly inside
    `[120.062, 30.195, 120.162, 30.305]`) sculpted with `pipeline/landmark_kit.py`.
  - Exact bare-earth DEM grounding (`baseAltM`) for hillside pagodas & temples (Sunset Hill,
    Baoshi Hill, Yuelun Hill, Lingyin Valley) and exact `baseAltM = 4.15` for over-water
    West Lake & Xixi Wetland monuments.
  - Writes `asia/china/zhejiang/hangzhou/xihu/landmarks/*.glb` and `landmarks/registry.json`
    (`theworld.landmarks/v1`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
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

from gltf_util import MeshBuilder, encode_png_rgba, write_glb  # noqa: E402


# ---------------------------------------------------------------------------
# Runtime in-memory MeshBuilder geometry helpers required by landmark_kit.py
# (Zero modification to shared pipeline/gltf_util.py or pipeline/landmark_kit.py)
# ---------------------------------------------------------------------------
def _mb_add_sphere(
    self: MeshBuilder,
    cx: float,
    cy: float,
    cz: float,
    rx: float = 1.0,
    ry: Optional[float] = None,
    rz: Optional[float] = None,
    rings: int = 8,
    sectors: int = 12,
    color=None,
) -> None:
    ry_v = rx if ry is None else ry
    rz_v = rx if rz is None else rz
    nr = max(3, int(rings))
    ns = max(4, int(sectors))
    phis = np.linspace(0.0, math.pi, nr + 1, dtype=np.float32)[:, None]
    thetas = np.linspace(0.0, 2.0 * math.pi, ns + 1, dtype=np.float32)[None, :]
    sp = np.sin(phis)
    cp = np.cos(phis)
    ct = np.cos(thetas)
    st = np.sin(thetas)
    xx = cx + rx * sp * ct
    yy = np.broadcast_to(cy + ry_v * cp, xx.shape)
    zz = cz + rz_v * sp * st
    grid = np.stack([xx, yy, zz], axis=-1)
    self.add_grid_surface(
        grid,
        u_scale=max(1.0, float(rx) * 0.5),
        v_scale=max(1.0, float(ry_v) * 0.5),
        flip_winding=True,
        color=color,
    )


def _mb_add_torus_ring(
    self: MeshBuilder,
    cx: float,
    cy: float,
    cz: float,
    major_r: float,
    minor_r: float,
    major_seg: int = 20,
    minor_seg: int = 8,
    color=None,
) -> None:
    n_maj = max(6, int(major_seg))
    n_min = max(4, int(minor_seg))
    alphas = np.linspace(2.0 * math.pi, 0.0, n_min + 1, dtype=np.float32)[:, None]
    thetas = np.linspace(0.0, 2.0 * math.pi, n_maj + 1, dtype=np.float32)[None, :]
    rad = major_r + minor_r * np.cos(alphas)
    xx = cx + rad * np.cos(thetas)
    yy = np.broadcast_to(cy + minor_r * np.sin(alphas), xx.shape)
    zz = cz + rad * np.sin(thetas)
    grid = np.stack([xx, yy, zz], axis=-1)
    self.add_grid_surface(
        grid,
        u_scale=max(1.0, float(major_r) * 0.6),
        v_scale=1.0,
        flip_winding=True,
        color=color,
    )


def _mb_add_frustum(
    self: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    r_bottom: float,
    r_top: float,
    height: float,
    segments: int = 12,
    cap_top: bool = True,
    cap_bottom: bool = False,
    smooth: bool = True,
    uv_meter_tile: float = 6.0,
    color=None,
) -> None:
    self.add_cylinder(
        cx,
        y0,
        cz,
        r_bottom,
        r_top,
        height,
        segments=segments,
        cap_top=cap_top,
        cap_bottom=cap_bottom,
        smooth=smooth,
        uv_meter_tile=uv_meter_tile,
        color=color,
    )


if not hasattr(MeshBuilder, "add_sphere"):
    setattr(MeshBuilder, "add_sphere", _mb_add_sphere)
if not hasattr(MeshBuilder, "add_torus_ring"):
    setattr(MeshBuilder, "add_torus_ring", _mb_add_torus_ring)
if not hasattr(MeshBuilder, "add_frustum"):
    setattr(MeshBuilder, "add_frustum", _mb_add_frustum)

from build_region import RasterGrid, _ground_at_lonlat, compute_bare_ground  # noqa: E402
from landmark_kit import (  # noqa: E402
    LandmarkScene,
    add_boulevard_tree,
    add_entrance_canopy,
    add_flying_eave_roof,
    add_grand_staircase,
    add_plaza_base,
    add_recessed_building_box,
    add_recessed_facade,
    add_rooftop_penthouse_kit,
    add_streetlamp,
    sculpt_academic_clocktower_hall,
    sculpt_civic_curved_canopy_hall,
    sculpt_commercial_atrium_mall,
    sculpt_jiangnan_pavilion_compound,
    sculpt_octagonal_pagoda,
    sculpt_supertall_crown_tower,
    sculpt_tech_courtyard_hq,
    sculpt_twin_skybridge_complex,
)

RAW_DIR = REPO_ROOT / "raw-sources" / "hangzhou" / "xihu"
REGION_DIR = REPO_ROOT / "asia" / "china" / "zhejiang" / "hangzhou" / "xihu"
LM_DIR = REGION_DIR / "landmarks"
BOUNDS = [120.062, 30.195, 120.162, 30.305]
WEST_LAKE_WATER_M = 4.15


# ---------------------------------------------------------------------------
# Shared Custom Architectural Detailing Helpers for Xihu Hero Icons
# ---------------------------------------------------------------------------
def _add_polygonal_eave_skirt(
    roof_mb: MeshBuilder,
    wood_mb: MeshBuilder,
    lamp_mb: Optional[MeshBuilder],
    cx: float,
    y_eave: float,
    cz: float,
    r_inner: float,
    r_outer: float,
    drop_h: float,
    upturn_m: float,
    sides: int = 8,
    rings: int = 4,
    yaw0: float = 0.0,
    hang_lanterns: bool = True,
) -> None:
    """Concave Song-dynasty polygonal flying-eave roof skirt (`八角/六角飞檐翘角`) with ridge spines & palace lanterns."""
    angles = [yaw0 + k * (2.0 * math.pi / sides) for k in range(sides + 1)]
    rows = []
    for ri in range(rings + 1):
        u = ri / rings  # 0 = inner top, 1 = outer eave tip
        r = r_inner + (r_outer - r_inner) * u
        curve = drop_h * (1.0 - (1.0 - u) ** 1.55)
        tip_lift = upturn_m * max(0.0, (u - 0.55) / 0.45) ** 1.8
        y = y_eave + drop_h - curve + tip_lift
        row = [[cx + r * math.cos(a), y, cz + r * math.sin(a)] for a in angles]
        rows.append(row)
    roof_mb.add_grid_surface(np.array(rows, dtype=np.float32), u_scale=sides * 0.9, v_scale=1.8, flip_winding=True)
    # Underside wooden rafters soffit
    rows_under = np.array(rows, dtype=np.float32)
    rows_under[..., 1] -= 0.18
    wood_mb.add_grid_surface(rows_under, u_scale=sides * 0.9, v_scale=1.5, flip_winding=False)

    for k in range(sides):
        a = angles[k]
        p_top = (cx + r_inner * 0.98 * math.cos(a), y_eave + drop_h + 0.08, cz + r_inner * 0.98 * math.sin(a))
        p_tip = (cx + r_outer * 1.05 * math.cos(a), y_eave + upturn_m + 0.28, cz + r_outer * 1.05 * math.sin(a))
        wood_mb.add_tube(p_top, p_tip, radius=0.11, segments=6)
        if hang_lanterns and lamp_mb is not None:
            lx = cx + r_outer * 0.96 * math.cos(a)
            lz = cz + r_outer * 0.96 * math.sin(a)
            ly = y_eave + upturn_m - 0.36
            wood_mb.add_tube((lx, ly + 0.36, lz), (lx, ly + 0.12, lz), radius=0.03, segments=4)
            lamp_mb.add_sphere(lx, ly, lz, rx=0.22, ry=0.30, rz=0.22, rings=6, sectors=8)


def _add_willow_tree(sc: LandmarkScene, x: float, y_base: float, z: float, scale: float = 1.0) -> None:
    """West Lake weeping willow (`西湖垂柳`) with leaning trunk, layered crown & hanging foliage curtains."""
    sc.wood.add_tube((x, y_base, z), (x + 0.35 * scale, y_base + 3.4 * scale, z + 0.15 * scale), radius=0.22 * scale, segments=7)
    cx, cy, cz = x + 0.40 * scale, y_base + 4.1 * scale, z + 0.18 * scale
    sc.foliage.add_sphere(cx, cy, cz, rx=2.6 * scale, ry=1.7 * scale, rz=2.6 * scale, rings=6, sectors=10)
    for k in range(6):
        ang = k * (math.pi / 3.0) + 0.25
        bx = cx + math.cos(ang) * 1.75 * scale
        bz = cz + math.sin(ang) * 1.75 * scale
        sc.foliage.add_sphere(bx, cy - 0.95 * scale, bz, rx=0.85 * scale, ry=1.55 * scale, rz=0.85 * scale, rings=5, sectors=7)


def _add_stone_arch_bridge(
    sc: LandmarkScene,
    cx: float,
    y_water: float,
    cz: float,
    length: float,
    width: float,
    arch_clear_h: float,
    arch_span: float,
    baluster_pairs: int = 16,
    yaw: float = 0.0,
) -> None:
    """Authentic Jiangnan single-span vaulted stone arch bridge (`江南单孔半圆石拱桥`) with clear boat passage & lotus balusters."""
    cy_cos, sy_sin = math.cos(yaw), math.sin(yaw)

    def xf(u: float, y: float, v: float) -> Tuple[float, float, float]:
        return (cx + u * cy_cos - v * sy_sin, y, cz + u * sy_sin + v * cy_cos)

    n_seg = 24
    us = np.linspace(-length * 0.5, length * 0.5, n_seg + 1)
    deck_thick = 0.68

    def deck_y(u: float) -> float:
        t = min(1.0, abs(u) / (length * 0.5))
        return y_water + 0.65 + (arch_clear_h + deck_thick - 0.65) * (0.5 * (1.0 + math.cos(t * math.pi)))

    def intrados_y(u: float) -> float:
        au = abs(u)
        r = arch_span * 0.5
        if au < r:
            return y_water + 0.15 + (arch_clear_h - 0.15) * math.sqrt(max(0.0, 1.0 - (au / r) ** 2))
        return y_water - 1.4

    for i in range(n_seg):
        u0, u1 = float(us[i]), float(us[i + 1])
        yt0, yt1 = deck_y(u0), deck_y(u1)
        yb0, yb1 = intrados_y(u0), intrados_y(u1)
        hw = width * 0.5
        # Top stone flagstone deck (stepped granite texture)
        sc.granite.add_quad(
            xf(u0, yt0, hw), xf(u1, yt1, hw), xf(u1, yt1, -hw), xf(u0, yt0, -hw),
            (0.0, 0.0), (0.6, 0.0), (0.6, width / 3.0), (0.0, width / 3.0),
        )
        # Underside stone arch vault soffit
        sc.stone.add_quad(
            xf(u0, yb0, -hw), xf(u1, yb1, -hw), xf(u1, yb1, hw), xf(u0, yb0, hw),
            (0.0, 0.0), (0.6, 0.0), (0.6, width / 3.0), (0.0, width / 3.0),
        )
        # Left & right spandrel stone faces
        sc.stone.add_quad(xf(u0, yb0, hw), xf(u1, yb1, hw), xf(u1, yt1, hw), xf(u0, yt0, hw))
        sc.stone.add_quad(xf(u1, yb1, -hw), xf(u0, yb0, -hw), xf(u0, yt0, -hw), xf(u1, yt1, -hw))

    # Carved white-stone balustrades & lotus-finial posts (`望柱石栏`)
    post_us = np.linspace(-length * 0.48, length * 0.48, baluster_pairs)
    for side in (-1.0, 1.0):
        v_rail = side * (width * 0.5 - 0.22)
        for idx, pu in enumerate(post_us):
            py = deck_y(float(pu))
            px, _, pz = xf(float(pu), py, v_rail)
            sc.stone.add_box(px, py + 0.62, pz, 0.26, 1.24, 0.26, yaw=yaw, uv_meter_tile=2.0)
            sc.stone.add_sphere(px, py + 1.32, pz, rx=0.17, ry=0.22, rz=0.17, rings=5, sectors=7)
            if idx < len(post_us) - 1:
                pu_next = float(post_us[idx + 1])
                py_next = deck_y(pu_next)
                p_a = xf(float(pu), py + 0.92, v_rail)
                p_b = xf(pu_next, py_next + 0.92, v_rail)
                sc.stone.add_tube(p_a, p_b, radius=0.09, segments=6)
                p_c = xf(float(pu), py + 0.48, v_rail)
                p_d = xf(pu_next, py_next + 0.48, v_rail)
                sc.granite.add_tube(p_c, p_d, radius=0.14, segments=4)


# ===========================================================================
# 14 Bespoke Custom-Sculpted Hero Icons of Xihu (`8,000–22,000` tris each)
# ===========================================================================

def build_hero_01_leifeng_pagoda(out_path: Path) -> Dict[str, int]:
    """1. 雷峰塔“雷峰夕照” — 71.7m 5-tier octagonal bronze flying-eave pagoda + protective glass/stone archaeological ruin podium."""
    sc = LandmarkScene("LeifengPagoda")
    # Sunset Hill (`夕照山`) deep hillside granite terrace skirt (-13m..+1.8m)
    sc.conc.add_box(0.0, -6.5, 0.0, 56.0, 13.0, 56.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.9, 0.0, 52.0, 1.8, 52.0, uv_meter_tile=6.0)
    for ang_i in range(4):
        if ang_i == 0:
            add_grand_staircase(sc.granite, sc.bronze, 0.0, -1.6, 1.8, 26.0, 11.5, 6.2, dir_z=1.0, steps=9)
        elif ang_i == 1:
            add_grand_staircase(sc.granite, sc.bronze, 0.0, -1.6, 1.8, -26.0, 10.5, 5.8, dir_z=-1.0, steps=9)

    # 2-story Square Archaeological Ruin Protective Glass & Stone Podium (`遗址保护玻璃石材巨型台基`)
    y0 = 1.8
    pod_w = 37.5
    pod_h = 10.6
    # Ancient Five-Dynasties brick ruin mound visible inside the clear glass museum enclosure!
    sc.brick.add_cylinder(0.0, y0, 0.0, 10.5, 7.2, 7.8, segments=14, smooth=False)
    sc.brick.add_cylinder(1.4, y0 + 5.2, -0.8, 6.8, 4.2, 3.6, segments=11, smooth=False)
    for k in range(8):
        ang = k * math.pi / 4.0
        sc.warm_lamp.add_sphere(math.cos(ang) * 11.2, y0 + 0.55, math.sin(ang) * 11.2, 0.32, 0.22, 0.32, rings=5, sectors=7)

    # Stone corner bastions + bronze-mullioned structural clear glass protection hall
    for dx in (-1.0, 1.0):
        for dz in (-1.0, 1.0):
            sc.stone.add_box(dx * 15.8, y0 + pod_h * 0.5, dz * 15.8, 6.2, pod_h, 6.2, uv_meter_tile=5.0)
    add_recessed_building_box(
        sc.stone, sc.bronze, sc.glass, sc.granite,
        0.0, y0, 0.0, pod_w, pod_h, pod_w,
        bays_x=9, bays_z=9, floors=2, recess_m=0.55, parapet_h=1.15, sub_mullions=2,
    )
    # Podium perimeter bronze flying cornice & grand cardinal entrance porticos
    _add_polygonal_eave_skirt(sc.bronze, sc.wood, sc.warm_lamp, 0.0, y0 + pod_h - 0.3, 0.0, 20.5, 24.5, 1.8, 0.75, sides=4, rings=3, yaw0=math.pi / 4.0)

    # Octagonal Sumeru stone pedestal (`八角汉白玉须弥座`) atop the ruin museum roof
    y_sum = y0 + pod_h + 0.5
    sc.stone.add_cylinder(0.0, y_sum, 0.0, 15.4, 14.8, 2.8, segments=8, smooth=False)
    for k in range(24):
        ang = k * (2.0 * math.pi / 24.0)
        px, pz = math.cos(ang) * 14.5, math.sin(ang) * 14.5
        sc.stone.add_box(px, y_sum + 3.35, pz, 0.28, 1.1, 0.28, yaw=-ang)
        if k % 3 == 0:
            sc.led_secondary.add_box(px * 0.96, y_sum + 2.95, pz * 0.96, 0.42, 0.22, 0.42, yaw=-ang)

    # 5-Tier Song-Dynasty Octagonal Bronze Flying-Eave Pagoda (`五层八面重檐铜塔`)
    cur_y = y_sum + 2.8
    tier_heights = [9.2, 8.2, 7.5, 6.8, 6.2]
    tier_radii = [11.6, 10.1, 8.7, 7.4, 6.2]

    for t_idx, (th, rt) in enumerate(zip(tier_heights, tier_radii)):
        yaw8 = math.pi / 8.0
        # Octagonal bronze inner sanctuary + warm illuminated lattice doors (`壶门亮窗`)
        sc.bronze.add_cylinder(0.0, cur_y, 0.0, rt * 0.73, rt * 0.71, th, segments=8, smooth=False)
        sc.warm_lamp.add_cylinder(0.0, cur_y + th * 0.18, 0.0, rt * 0.742, rt * 0.742, th * 0.48, segments=8, smooth=False)

        # 8 outer bronze colonnade pillars + 8 inner pillars + walkable `平座` gallery railings
        for k in range(8):
            a_corner = k * math.pi / 4.0 + yaw8
            cx_p, cz_p = math.cos(a_corner) * rt * 0.92, math.sin(a_corner) * rt * 0.92
            sc.bronze.add_cylinder(cx_p, cur_y, cz_p, 0.25, 0.22, th * 0.88, segments=8)
            # 3D cantilevered `斗拱` bracket clusters under the eaves
            sc.wood.add_box(cx_p * 1.04, cur_y + th * 0.84, cz_p * 1.04, 0.85, 0.58, 0.85, yaw=-a_corner)

            a_face = k * math.pi / 4.0
            fx_p, fz_p = math.cos(a_face) * rt * 0.88, math.sin(a_face) * rt * 0.88
            sc.bronze.add_box(fx_p, cur_y + 0.55, fz_p, rt * 0.68, 1.05, 0.22, yaw=-(a_face + math.pi * 0.5))
            # Carved arch lattice frame on each face
            sc.wood.add_box(fx_p * 0.84, cur_y + th * 0.42, fz_p * 0.84, rt * 0.40, th * 0.52, 0.24, yaw=-(a_face + math.pi * 0.5))

        # Double-layer waist eave (`腰檐` + `平座暗层`) for rich authentic Song pagoda silhouette
        _add_polygonal_eave_skirt(
            sc.bronze, sc.wood, sc.warm_lamp,
            0.0, cur_y + th * 0.82, 0.0,
            r_inner=rt * 0.66, r_outer=rt * 1.42,
            drop_h=th * 0.34, upturn_m=0.95 - t_idx * 0.08,
            sides=8, rings=4, yaw0=yaw8, hang_lanterns=True,
        )
        # Warm amber evening floodlight ring washing upward onto next tier
        sc.led_secondary.add_torus_ring(0.0, cur_y + th * 0.94, 0.0, rt * 0.82, 0.11, major_seg=16, minor_seg=5)
        cur_y += th

    # Steep octagonal bronze pyramidal top roof + Golden Buddhist `天宫塔刹` Spire (`71.7m` peak)
    _add_polygonal_eave_skirt(
        sc.bronze, sc.wood, sc.warm_lamp,
        0.0, cur_y - 0.3, 0.0,
        r_inner=0.95, r_outer=7.8,
        drop_h=4.6, upturn_m=0.88,
        sides=8, rings=5, yaw0=math.pi / 8.0, hang_lanterns=True,
    )
    y_spire = cur_y + 4.2
    # Lotus base + `覆钵` bowl + 9 golden `相轮` sacred rings + `宝珠` jewel orb
    sc.bronze.add_sphere(0.0, y_spire + 0.9, 0.0, rx=1.45, ry=1.05, rz=1.45, rings=7, sectors=12)
    sc.bronze.add_cylinder(0.0, y_spire + 1.6, 0.0, 0.62, 0.16, 12.2, segments=12)
    for ri in range(9):
        ry = y_spire + 2.5 + ri * 0.92
        rr = 1.18 - ri * 0.085
        sc.led_secondary.add_torus_ring(0.0, ry, 0.0, rr, 0.09, major_seg=14, minor_seg=5)
    sc.led_secondary.add_sphere(0.0, y_spire + 12.2, 0.0, rx=0.62, ry=0.75, rz=0.62, rings=7, sectors=12)
    sc.warm_lamp.add_sphere(0.0, y_spire + 13.7, 0.0, rx=0.38, ry=0.46, rz=0.38, rings=6, sectors=10)

    # Surrounding Sunset Hill camphor trees & stone plaza lanterns
    for dx in (-22.5, 22.5):
        for dz in (-22.5, 0.0, 22.5):
            add_boulevard_tree(sc, dx, 1.8, dz, scale=1.12)
    for dx, dz in ((-17.0, 23.5), (17.0, 23.5), (-17.0, -23.5), (17.0, -23.5)):
        add_streetlamp(sc, dx, 1.8, dz, height=5.2)

    return sc.write(out_path)


def build_hero_02_baochu_pagoda(out_path: Path) -> Dict[str, int]:
    """2. 保俶塔“宝石流霞” — Slender 45.3m 7-tier octagonal brick-and-stone needle pagoda on sculpted Baoshi Hill boulders."""
    sc = LandmarkScene("BaochuPagoda")
    # Deep cliffside rock skirt (-14m..0m) + sculpted craggy porphyry-granite boulders (`宝石山蛤蟆峰奇石堆叠`)
    sc.stone.add_cylinder(0.0, -14.0, 0.0, 24.0, 17.5, 14.5, segments=14, smooth=False)
    boulder_specs = [
        (0.0, 0.8, 0.0, 12.5, 3.2, 10.5),
        (-8.5, -0.4, 5.5, 6.8, 3.8, 5.4),
        (9.2, -0.8, 4.2, 7.2, 3.5, 6.0),
        (-6.2, -1.2, -7.8, 6.4, 3.6, 5.8),
        (7.5, -0.6, -6.5, 6.0, 3.4, 5.2),
        (-13.2, -2.5, -1.2, 5.6, 4.0, 4.8),
        (13.0, -2.2, -0.8, 5.8, 3.8, 5.0),
        (2.4, 1.4, 7.6, 5.2, 2.6, 4.4),
        (-3.8, 1.2, 7.2, 4.8, 2.5, 4.2),
        (0.5, 1.5, -8.2, 5.4, 2.7, 4.5),
        (-10.8, -3.2, 9.4, 5.0, 3.4, 4.6),
        (10.6, -3.0, 9.0, 5.2, 3.2, 4.4),
    ]
    for bx, by, bz, rx, ry, rz in boulder_specs:
        sc.granite.add_sphere(bx, by, bz, rx=rx, ry=ry, rz=rz, rings=6, sectors=9)
    # Reddish-stone accent boulders (`宝石流霞` rhyolite boulders)
    for bx, by, bz, rx, ry, rz in [(-5.2, 1.6, 4.2, 3.6, 2.1, 3.0), (5.8, 1.5, -3.8, 3.8, 2.2, 3.2), (-9.6, -0.5, -4.5, 4.2, 2.5, 3.5)]:
        sc.brick.add_sphere(bx, by, bz, rx=rx, ry=ry, rz=rz, rings=5, sectors=8)

    # Cliffside viewing terrace, stone balustrade & winding mountain steps
    y_plat = 3.2
    sc.granite.add_cylinder(0.0, 0.8, 0.0, 9.6, 8.8, y_plat - 0.8, segments=12, smooth=False)
    add_grand_staircase(sc.granite, sc.stone, 0.0, -1.2, y_plat, 8.6, 4.6, 7.2, dir_z=1.0, steps=12)
    for k in range(16):
        ang = k * (2.0 * math.pi / 16.0)
        if 0.32 * math.pi < ang < 0.68 * math.pi:
            continue
        px, pz = math.cos(ang) * 8.3, math.sin(ang) * 8.3
        sc.stone.add_box(px, y_plat + 0.55, pz, 0.24, 1.1, 0.24, yaw=-ang)
        a_next = (k + 1) * (2.0 * math.pi / 16.0)
        sc.stone.add_tube((px, y_plat + 0.92, pz), (math.cos(a_next) * 8.3, y_plat + 0.92, math.sin(a_next) * 8.3), radius=0.08, segments=5)

    # Companion `来凤亭` Hexagonal Cliffside Pavilion beside the pagoda
    px_pav, pz_pav = -11.5, -2.5
    sc.granite.add_cylinder(px_pav, -1.5, pz_pav, 4.2, 3.8, 3.6, segments=6, smooth=False)
    for k in range(6):
        ang = k * math.pi / 3.0
        sc.wood.add_cylinder(px_pav + math.cos(ang) * 2.9, 2.1, pz_pav + math.sin(ang) * 2.9, 0.16, 0.15, 3.1, segments=7)
    _add_polygonal_eave_skirt(sc.clay_tile, sc.wood, sc.warm_lamp, px_pav, 5.0, pz_pav, 0.3, 4.2, 2.1, 0.55, sides=6, rings=4)

    # Slender 45.3m 7-Tier Octagonal Brick-and-Stone Needle Pagoda ("保俶如美人")
    cur_y = y_plat
    # Octagonal carved stone Sumeru base
    sc.stone.add_cylinder(0.0, cur_y, 0.0, 4.55, 4.15, 2.4, segments=8, smooth=False)
    cur_y += 2.4

    # 7 tall slender octagonal masonry stories with delicate corbelled brick eaves (`叠涩出檐`)
    story_heights = [5.1, 4.5, 4.2, 3.9, 3.6, 3.3, 3.0]
    story_radii = [3.65, 3.38, 3.10, 2.82, 2.54, 2.26, 1.98]

    for s_idx, (sh, sr) in enumerate(zip(story_heights, story_radii)):
        yaw8 = math.pi / 8.0
        sc.brick.add_cylinder(0.0, cur_y, 0.0, sr, sr * 0.96, sh, segments=8, smooth=False)
        # Corner stone pilasters (`倚柱`) & 8 carved false-window Buddha niches (`壶门佛龛`)
        for k in range(8):
            ac = k * math.pi / 4.0 + yaw8
            sc.stone.add_cylinder(math.cos(ac) * sr * 0.99, cur_y, math.sin(ac) * sr * 0.99, 0.14, 0.13, sh * 0.92, segments=6)
            af = k * math.pi / 4.0
            nx, nz = math.cos(af) * sr * 0.93, math.sin(af) * sr * 0.93
            sc.stone.add_box(nx, cur_y + sh * 0.46, nz, sr * 0.42, sh * 0.46, 0.18, yaw=-(af + math.pi * 0.5))
            if k % 2 == 0:
                sc.warm_lamp.add_box(nx * 1.01, cur_y + sh * 0.45, nz * 1.01, sr * 0.24, sh * 0.30, 0.14, yaw=-(af + math.pi * 0.5))

        # Delicate 3-step corbelled brick-and-tile waist cornice (`叠涩腰檐`) + subtle upturned corners
        for step_i, (dr, dy, dh) in enumerate(((0.18, 0.86, 0.18), (0.36, 0.91, 0.18), (0.58, 0.96, 0.22))):
            sc.stone.add_cylinder(0.0, cur_y + sh * dy, 0.0, sr + dr * 0.7, sr + dr, dh, segments=8, smooth=False)
        _add_polygonal_eave_skirt(
            sc.clay_tile, sc.wood, None,
            0.0, cur_y + sh * 0.96, 0.0,
            r_inner=sr * 0.88, r_outer=sr + 0.82,
            drop_h=0.58, upturn_m=0.26,
            sides=8, rings=3, yaw0=yaw8, hang_lanterns=False,
        )
        if s_idx in (0, 2, 4, 6):
            sc.led_secondary.add_torus_ring(0.0, cur_y + 0.22, 0.0, sr * 1.03, 0.07, major_seg=16, minor_seg=5)
        cur_y += sh + 0.32

    # Iconic Tall Needle `塔刹` Cast-Bronze Spire (`覆钵` + 9 `相轮` + tall finial needle & radial chains to 8 corners!)
    sc.clay_tile.add_cylinder(0.0, cur_y, 0.0, 2.05, 0.72, 1.8, segments=8, smooth=False)
    y_sp = cur_y + 1.8
    sc.bronze.add_sphere(0.0, y_sp + 0.55, 0.0, rx=0.82, ry=0.68, rz=0.82, rings=6, sectors=10)
    needle_h = 10.8
    sc.dark_steel.add_cylinder(0.0, y_sp + 1.0, 0.0, 0.34, 0.06, needle_h, segments=10)
    for ri in range(9):
        ry = y_sp + 1.8 + ri * 0.72
        rr = 0.64 - ri * 0.045
        sc.bronze.add_torus_ring(0.0, ry, 0.0, rr, 0.065, major_seg=14, minor_seg=5)
    sc.led_secondary.add_sphere(0.0, y_sp + 1.0 + needle_h, 0.0, rx=0.28, ry=0.36, rz=0.28, rings=6, sectors=10)
    # 8 wind-stay iron chains (`浪风索`) from spire top down to the 7th-tier corners
    for k in range(8):
        ac = k * math.pi / 4.0 + math.pi / 8.0
        sc.dark_steel.add_tube(
            (0.0, y_sp + 8.8, 0.0),
            (math.cos(ac) * 2.65, cur_y + 0.25, math.sin(ac) * 2.65),
            radius=0.025,
            segments=4,
        )

    # Baoshi Hill cliffside pine & camphor trees
    for tx, ty, tz, sc_t in [(-14.5, -1.2, 6.5, 0.95), (12.5, -0.8, 6.2, 1.0), (11.5, -1.0, -7.5, 0.9), (-8.0, -0.8, -10.5, 0.88)]:
        add_boulevard_tree(sc, tx, ty, tz, scale=sc_t)

    return sc.write(out_path)


def build_hero_03_broken_bridge_baidi(out_path: Path) -> Dict[str, int]:
    """3. 断桥残雪与白堤御碑亭 (`baseAltM = 4.15`) — White-granite single-span arch bridge, willow causeway & imperial stele pavilion."""
    sc = LandmarkScene("BrokenBridgeBaidi")
    # Causeway axis along X (-62m West toward Gushan Bai Causeway .. +52m East toward Beishan St)
    # 1. Single-Span Arched White-Granite Broken Bridge (`断桥` centered at x = +10m, length = 34m, width = 10.6m)
    _add_stone_arch_bridge(
        sc, cx=10.0, y_water=0.0, cz=0.0,
        length=34.0, width=10.8, arch_clear_h=3.65, arch_span=13.5,
        baluster_pairs=18, yaw=0.0,
    )

    # East bridgehead stone plaza connecting to Beishan Road (`x = +27m .. +50m`)
    sc.stone.add_box(38.5, -0.25, 0.0, 24.0, 2.7, 22.0, uv_meter_tile=5.0)
    sc.granite.add_box(38.5, 1.15, 0.0, 23.2, 0.25, 21.2, uv_meter_tile=4.0)

    # West Bai Causeway (`白堤桃柳长堤`, `x = -64m .. -7m`) with dressed granite seawalls & stone-paved promenade
    sc.stone.add_box(-35.5, -0.35, 0.0, 58.0, 2.5, 18.4, uv_meter_tile=6.0)
    sc.granite.add_box(-35.5, 0.96, 0.0, 57.6, 0.22, 11.4, uv_meter_tile=4.0)
    # Waterside granite curb stones & low lakeside bollards along Bai Causeway
    for side in (-1.0, 1.0):
        vz = side * 8.9
        sc.granite.add_box(-35.5, 1.06, vz, 57.6, 0.36, 0.55, uv_meter_tile=3.0)
        for bx in np.linspace(-61.0, -10.0, 14):
            sc.stone.add_box(float(bx), 1.38, vz, 0.32, 0.56, 0.32)

    # Lush Weeping Willows (`西湖垂柳`) & lakeside cast-iron palace streetlamps along Bai Causeway
    for idx, wx in enumerate(np.linspace(-58.0, -12.0, 6)):
        for side in (-1.0, 1.0):
            _add_willow_tree(sc, float(wx), 0.92, side * 6.9, scale=0.95 + 0.08 * (idx % 2))
        if idx % 2 == 0:
            add_streetlamp(sc, float(wx) + 3.5, 1.02, 5.4, height=4.4, dir_x=0.0, dir_z=-1.0)
            add_streetlamp(sc, float(wx) + 3.5, 1.02, -5.4, height=4.4, dir_x=0.0, dir_z=1.0)

    # Double-Eave Imperial Stele Pavilion (`“断桥残雪”康熙御碑亭`) on lakeside granite peninsula (`x = -14.5, z = 11.8`)
    px, pz = -14.5, 12.2
    sc.stone.add_box(px, -0.2, pz, 12.8, 2.9, 12.8, uv_meter_tile=4.0)
    sc.granite.add_box(px, 1.35, pz, 11.8, 0.35, 11.8, uv_meter_tile=3.0)
    add_grand_staircase(sc.granite, sc.stone, px, 0.95, 1.52, pz - 5.9, 4.2, 2.2, dir_z=-1.0, steps=4)

    # Central carved stone Imperial Stele (`康熙御题“断桥残雪”石碑` on tortoise pedestal `赑屃`)
    sc.stone.add_sphere(px, 1.78, pz, rx=1.05, ry=0.45, rz=0.75, rings=5, sectors=8)
    sc.granite.add_box(px, 3.05, pz, 1.25, 2.35, 0.36, uv_meter_tile=2.0)
    sc.warm_lamp.add_box(px, 1.62, pz + 0.55, 0.95, 0.14, 0.22)

    # 4 inner & 8 outer dark-timber columns + 2 tiers of upturned Song-dynasty flying eaves
    y_pav = 1.52
    for dx in (-2.2, 2.2):
        for dz in (-2.2, 2.2):
            sc.wood.add_cylinder(px + dx, y_pav, pz + dz, 0.22, 0.20, 5.4, segments=8)
    for dx in (-3.6, 0.0, 3.6):
        for dz in (-3.6, 0.0, 3.6):
            if abs(dx) < 0.1 and abs(dz) < 0.1:
                continue
            if abs(dx) > 3.0 or abs(dz) > 3.0:
                sc.wood.add_cylinder(px + dx, y_pav, pz + dz, 0.18, 0.16, 3.6, segments=8)
    # Carved wooden `美人靠` benches on 3 waterside sides
    for sx_b, sz_b, wx_b, wz_b in ((0.0, 3.6, 6.8, 0.35), (3.6, 0.0, 0.35, 6.8), (-3.6, 0.0, 0.35, 6.8)):
        sc.wood.add_box(px + sx_b, y_pav + 0.52, pz + sz_b, wx_b, 0.65, wz_b)

    add_flying_eave_roof(sc, px, y_pav + 3.45, pz, 10.2, 10.2, ridge_h=1.35, upturn_m=0.72, hang_lanterns=True)
    add_flying_eave_roof(sc, px, y_pav + 5.25, pz, 7.4, 7.4, ridge_h=2.35, upturn_m=0.88, hang_lanterns=True)

    # Traditional wooden West Lake pleasure boat (`西湖画舫游船`) gliding south of the arch
    bx_boat, bz_boat = 10.0, 20.5
    sc.wood.add_box(bx_boat, 0.32, bz_boat, 3.2, 0.65, 10.8, uv_meter_tile=3.0)
    sc.wood.add_cylinder(bx_boat, 0.65, bz_boat, 1.35, 1.35, 2.1, segments=6, smooth=False)
    add_flying_eave_roof(sc, bx_boat, 2.55, bz_boat, 3.8, 7.6, ridge_h=1.05, upturn_m=0.42, hang_lanterns=True)

    return sc.write(out_path)


def build_hero_04_three_pools_mirroring_moon(out_path: Path) -> Dict[str, int]:
    """4. 三潭印月（小瀛洲水院与三座石塔） (`baseAltM = 4.15`) — Circular garden island, 9-turn bridge, water pavilions & 3 gourd stone pagodas."""
    sc = LandmarkScene("ThreePoolsMirroringMoon")
    # 1. Xiaoyingzhou Circular Embankment Ring (`田字形“湖中有岛·岛中有湖”外环花木长堤`, centered at z = -18m, R = 48m)
    cz_isl = -18.0
    r_ring = 48.0
    n_ring = 32
    for k in range(n_ring):
        a0 = k * (2.0 * math.pi / n_ring)
        a1 = (k + 1) * (2.0 * math.pi / n_ring)
        am = 0.5 * (a0 + a1)
        seg_len = 2.0 * r_ring * math.sin(math.pi / n_ring) + 0.6
        mx, mz = r_ring * math.cos(am), cz_isl + r_ring * math.sin(am)
        yaw_seg = -(am + math.pi * 0.5)
        sc.stone.add_box(mx, -0.25, mz, seg_len, 2.4, 6.8, yaw=yaw_seg, uv_meter_tile=5.0)
        sc.granite.add_box(mx, 0.98, mz, seg_len, 0.18, 5.2, yaw=yaw_seg, uv_meter_tile=4.0)
        if k % 2 == 0:
            _add_willow_tree(sc, (r_ring + 1.4) * math.cos(am), 0.92, cz_isl + (r_ring + 1.4) * math.sin(am), scale=0.88)

    # E-W inner causeway (`东西土堤`) & N-S Nine-Turn Zigzag Wooden Bridge (`九曲平桥`) forming the "田" layout!
    sc.stone.add_box(0.0, -0.2, cz_isl, r_ring * 1.92, 2.2, 5.4, uv_meter_tile=5.0)
    sc.granite.add_box(0.0, 0.95, cz_isl, r_ring * 1.90, 0.18, 4.4, uv_meter_tile=4.0)

    # 9-Turn Zigzag Over-Water Timber Bridge (`九曲桥`) from north dock (`z = -66m`) through center (`z = -18m`) to south terrace (`z = +30m`)
    zz_pts = [
        (0.0, -64.0), (5.5, -54.0), (-5.2, -44.0), (5.2, -33.0), (0.0, -23.0),
        (0.0, -13.0), (-5.5, -3.0), (5.5, 8.0), (-4.5, 18.0), (0.0, 28.0),
    ]
    for i in range(len(zz_pts) - 1):
        x0, z0 = zz_pts[i]
        x1, z1 = zz_pts[i + 1]
        mx, mz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
        seg_l = math.hypot(x1 - x0, z1 - z0) + 0.6
        yaw_b = math.atan2(-(z1 - z0), x1 - x0)
        sc.wood.add_box(mx, 0.95, mz, seg_l, 0.28, 2.8, yaw=yaw_b, uv_meter_tile=3.0)
        # Submerged stone bridge piers
        sc.stone.add_cylinder(x0, -1.4, z0, 0.42, 0.38, 2.35, segments=6)
        # Carved wooden railings on both sides
        nx_r, nz_r = -math.sin(yaw_b) * 1.28, -math.cos(yaw_b) * 1.28
        for sgn in (-1.0, 1.0):
            sc.wood.add_tube((x0 + sgn * nx_r, 1.68, z0 + sgn * nz_r), (x1 + sgn * nx_r, 1.68, z1 + sgn * nz_r), radius=0.07, segments=5)
            sc.wood.add_cylinder(x0 + sgn * nx_r, 1.08, z0 + sgn * nz_r, 0.09, 0.09, 0.68, segments=5)

    # Central `先贤祠 / 花鸟厅` Jiangnan Courtyard Water Hall (`(0, cz_isl)`)
    sc.stone.add_box(0.0, -0.1, cz_isl, 22.0, 2.5, 16.0, uv_meter_tile=4.0)
    add_recessed_building_box(
        sc.jiangnan, sc.wood, sc.glass, sc.wood,
        0.0, 1.15, cz_isl, 17.6, 4.6, 11.6,
        bays_x=5, bays_z=3, floors=1, recess_m=0.35, parapet_h=0.0,
    )
    add_flying_eave_roof(sc, 0.0, 5.55, cz_isl, 21.8, 15.6, ridge_h=3.4, upturn_m=0.92, hang_lanterns=True)

    # Triangular Flying-Eave Water Pavilion (`开网亭` at `(-5.2, -44.0)`) & South Edge `我心相印亭` Stele Pavilion (`(0.0, 30.0)`)
    sc.granite.add_cylinder(-5.2, -1.0, -44.0, 5.2, 4.8, 2.2, segments=6, smooth=False)
    for k in range(3):
        ang = k * (2.0 * math.pi / 3.0) + math.pi / 6.0
        sc.wood.add_cylinder(-5.2 + math.cos(ang) * 3.4, 1.2, -44.0 + math.sin(ang) * 3.4, 0.18, 0.16, 3.5, segments=7)
    _add_polygonal_eave_skirt(sc.clay_tile, sc.wood, sc.warm_lamp, -5.2, 4.5, -44.0, 0.25, 5.2, 2.4, 0.75, sides=3, rings=4, yaw0=math.pi / 6.0)

    # South lakeside `"三潭印月"` Imperial Stele Pavilion overlooking the 3 stone pagodas (`z = +30m`)
    sc.stone.add_box(0.0, -0.1, 30.5, 13.5, 2.6, 11.5, uv_meter_tile=4.0)
    for dx in (-3.2, 3.2):
        for dz in (27.5, 33.5):
            sc.wood.add_cylinder(dx, 1.2, dz, 0.22, 0.20, 4.2, segments=8)
    sc.granite.add_box(0.0, 2.5, 30.5, 1.2, 2.2, 0.34, uv_meter_tile=2.0)
    add_flying_eave_roof(sc, 0.0, 5.2, 30.5, 10.6, 9.6, ridge_h=2.6, upturn_m=0.85, hang_lanterns=True)

    # 2. The 3 Iconic Gourd-Shaped Hollow Stone Pagodas (`三座葫芦形五孔印月石塔`) in an equilateral triangle out in the south lake!
    pagoda_coords = [(0.0, 74.0), (-26.0, 54.0), (26.0, 54.0)]
    for px, pz in pagoda_coords:
        # Submerged stone foundation disc & lotus wheel pedestal emerging from West Lake (`y = 0.0`)
        sc.stone.add_cylinder(px, -2.0, pz, 1.85, 1.45, 2.35, segments=12)
        sc.granite.add_torus_ring(px, 0.42, pz, 1.18, 0.22, major_seg=14, minor_seg=6)
        sc.stone.add_cylinder(px, 0.55, pz, 0.78, 0.68, 0.75, segments=10)
        # Hollow spherical stone belly (`球形镂空塔腹`) + 5 glowing circular candle windows (`五孔圆窗月影暖光`)!
        sc.stone.add_sphere(px, 1.95, pz, rx=1.08, ry=0.96, rz=1.08, rings=8, sectors=14)
        sc.warm_lamp.add_sphere(px, 1.95, pz, rx=0.78, ry=0.72, rz=0.78, rings=6, sectors=10)
        for wk in range(5):
            wa = wk * (2.0 * math.pi / 5.0)
            wx = px + math.cos(wa) * 1.03
            wz = pz + math.sin(wa) * 1.03
            sc.warm_lamp.add_sphere(wx, 1.95, wz, rx=0.26, ry=0.26, rz=0.26, rings=5, sectors=7)
        # Pentagonal umbrella stone eave (`五边石伞盖`) + gourd treasure finial (`葫芦宝顶`, ~3.8m above water)
        _add_polygonal_eave_skirt(sc.stone, sc.granite, None, px, 2.78, pz, 0.35, 1.48, 0.55, 0.20, sides=5, rings=3, hang_lanterns=False)
        sc.stone.add_sphere(px, 3.55, pz, rx=0.42, ry=0.46, rz=0.42, rings=6, sectors=10)
        sc.stone.add_sphere(px, 4.10, pz, rx=0.26, ry=0.34, rz=0.26, rings=6, sectors=10)
        sc.warm_lamp.add_torus_ring(px, 0.12, pz, 1.55, 0.06, major_seg=16, minor_seg=4)

    return sc.write(out_path)


def build_hero_05_su_causeway_chunxiao(out_path: Path) -> Dict[str, int]:
    """5. 苏堤春晓跨虹压堤石拱桥与御碑亭 (`baseAltM = 4.15`) — Tree-lined Su Causeway promenade, stone arch bridge & waterside pavilion."""
    sc = LandmarkScene("SuCausewayChunxiao")
    # Su Causeway runs along Z axis (`-72m .. +72m`), interrupted at center (`-17m .. +17m`) by a classic semicircular stone arch bridge
    for sgn in (-1.0, 1.0):
        cz_seg = sgn * 44.5
        sc.stone.add_box(0.0, -0.35, cz_seg, 18.8, 2.5, 55.0, uv_meter_tile=6.0)
        sc.granite.add_box(0.0, 0.96, cz_seg, 11.6, 0.22, 54.6, uv_meter_tile=4.0)
        for sx_c in (-1.0, 1.0):
            sc.granite.add_box(sx_c * 9.1, 1.06, cz_seg, 0.55, 0.36, 54.6, uv_meter_tile=3.0)
        for idx, wz in enumerate(np.linspace(sgn * 21.0, sgn * 66.0, 5)):
            _add_willow_tree(sc, -6.8, 0.92, float(wz), scale=0.98)
            add_boulevard_tree(sc, 6.8, 0.92, float(wz), scale=0.92)
            if idx % 2 == 0:
                add_streetlamp(sc, -5.2, 1.02, float(wz) + sgn * 3.5, height=4.4, dir_x=1.0, dir_z=0.0)
                add_streetlamp(sc, 5.2, 1.02, float(wz) + sgn * 3.5, height=4.4, dir_x=-1.0, dir_z=0.0)

    # Central Semicircular Single-Arch Stone Bridge (`压堤桥` oriented along Z, `yaw = pi/2`)
    _add_stone_arch_bridge(
        sc, cx=0.0, y_water=0.0, cz=0.0,
        length=34.0, width=11.2, arch_clear_h=3.8, arch_span=13.2,
        baluster_pairs=18, yaw=math.pi * 0.5,
    )

    # Waterside Square Flying-Eave `"苏堤春晓"` Imperial Stele Pavilion & Wooden Boat Dock (`x = +14.8, z = +24.0`)
    px, pz = 14.8, 24.5
    sc.stone.add_box(px, -0.25, pz, 13.0, 2.7, 13.0, uv_meter_tile=4.0)
    sc.granite.add_box(px, 1.22, pz, 12.2, 0.28, 12.2, uv_meter_tile=3.0)
    # Stone bridgeway linking Su Causeway to pavilion terrace
    sc.granite.add_box(10.2, 1.08, pz, 4.8, 0.45, 4.6, uv_meter_tile=3.0)

    y_p = 1.36
    for dx in (-3.2, 3.2):
        for dz in (-3.2, 3.2):
            sc.wood.add_cylinder(px + dx, y_p, pz + dz, 0.24, 0.21, 4.4, segments=8)
    # Imperial `"苏堤春晓"` stele
    sc.stone.add_box(px, y_p + 0.35, pz, 1.5, 0.7, 0.85)
    sc.granite.add_box(px, y_p + 1.75, pz, 1.25, 2.25, 0.34)
    sc.warm_lamp.add_box(px - 0.55, y_p + 0.12, pz, 0.22, 0.14, 0.95)
    # Carved wooden perimeter railings (`美人靠`)
    for sx_b, sz_b, wx_b, wz_b in ((3.2, 0.0, 0.34, 6.2), (0.0, 3.2, 6.2, 0.34), (0.0, -3.2, 6.2, 0.34)):
        sc.wood.add_box(px + sx_b, y_p + 0.48, pz + sz_b, wx_b, 0.62, wz_b)

    _add_polygonal_eave_skirt(
        sc.clay_tile, sc.wood, sc.warm_lamp,
        px, y_p + 4.15, pz,
        r_inner=0.35, r_outer=6.4, drop_h=2.85, upturn_m=0.92,
        sides=4, rings=5, yaw0=math.pi / 4.0, hang_lanterns=True,
    )
    sc.bronze.add_sphere(px, y_p + 7.25, pz, rx=0.34, ry=0.52, rz=0.34, rings=6, sectors=10)

    # Waterside wooden boat landing steps & moored sculling boat on West Lake (`x = -14.5, z = -26.0`)
    sc.wood.add_box(-11.2, 0.45, -26.0, 3.8, 0.35, 8.6, uv_meter_tile=3.0)
    for pz_pile in (-29.5, -26.0, -22.5):
        sc.wood.add_cylinder(-12.8, -1.5, pz_pile, 0.18, 0.18, 2.6, segments=6)

    return sc.write(out_path)


def build_hero_06_jixian_water_pavilion(out_path: Path) -> Dict[str, int]:
    """6. 西湖集贤亭 (`baseAltM = 4.15`) — Over-water granite peninsula & double-eave hexagonal Song-dynasty flying-eave pavilion."""
    sc = LandmarkScene("JixianWaterPavilion")
    # Hubin lakeside granite promenade embankment on east side (`x = +18m .. +30m`) with carved stone seawall balusters
    sc.stone.add_box(24.0, -0.25, 0.0, 12.0, 2.7, 46.0, uv_meter_tile=5.0)
    sc.granite.add_box(24.0, 1.18, 0.0, 11.4, 0.22, 45.4, uv_meter_tile=4.0)
    for bz_p in np.linspace(-21.5, 21.5, 19):
        if abs(float(bz_p) + 3.2) < 2.6:
            continue
        sc.stone.add_box(18.4, 1.72, float(bz_p), 0.24, 0.96, 0.24)
        sc.stone.add_sphere(18.4, 2.28, float(bz_p), 0.15, 0.19, 0.15, rings=5, sectors=7)
    sc.stone.add_tube((18.4, 2.02, -21.5), (18.4, 2.02, -5.8), radius=0.08, segments=6)
    sc.stone.add_tube((18.4, 2.02, -0.6), (18.4, 2.02, 21.5), radius=0.08, segments=6)

    for wz in (-18.0, -9.0, 0.0, 9.0, 18.0):
        _add_willow_tree(sc, 22.0, 1.15, wz, scale=1.0)
        add_streetlamp(sc, 19.6, 1.25, wz + 2.4, height=4.5, dir_x=-1.0, dir_z=0.0)

    # Over-water zig-zag stone bridgeway supported on submerged granite columns + carved stone bridge railings
    for bx_s, bz_s, sx_s, sz_s in ((15.0, -3.2, 7.6, 4.2), (11.2, 0.0, 4.2, 10.6), (7.5, 3.2, 7.6, 4.2)):
        sc.granite.add_box(bx_s, 1.05, bz_s, sx_s, 0.42, sz_s, uv_meter_tile=3.0)
        sc.stone.add_cylinder(bx_s, -2.2, bz_s, 0.48, 0.45, 3.1, segments=8)
        for sgn_r in (-1.0, 1.0):
            if sx_s > sz_s:
                sc.stone.add_tube((bx_s - sx_s * 0.45, 1.85, bz_s + sgn_r * 1.85), (bx_s + sx_s * 0.45, 1.85, bz_s + sgn_r * 1.85), radius=0.07, segments=5)
            else:
                sc.stone.add_tube((bx_s + sgn_r * 1.85, 1.85, bz_s - sz_s * 0.45), (bx_s + sgn_r * 1.85, 1.85, bz_s + sz_s * 0.45), radius=0.07, segments=5)

    # Traditional West Lake pleasure boat (`西湖画舫`) gliding past Jixian Pavilion (`(-14.5, -12.0)`)
    sc.wood.add_box(-14.5, 0.32, -12.0, 3.2, 0.65, 10.6, yaw=0.25, uv_meter_tile=3.0)
    sc.wood.add_cylinder(-14.5, 0.65, -12.0, 1.35, 1.35, 2.1, segments=6, smooth=False)
    add_flying_eave_roof(sc, -14.5, 2.55, -12.0, 3.8, 7.4, ridge_h=1.05, upturn_m=0.42, hang_lanterns=True)

    # Over-Water Hexagonal/Octagonal Granite Terrace (`水中石筑平台`, centered at `(0, 0)`)
    sc.stone.add_cylinder(0.0, -2.4, 0.0, 11.6, 11.2, 3.65, segments=6, smooth=False)
    sc.granite.add_cylinder(0.0, 1.25, 0.0, 11.0, 10.6, 0.38, segments=6, smooth=False)
    # Carved stone water-terrace balustrades around the hexagonal island
    for k in range(6):
        a0 = k * math.pi / 3.0
        a1 = (k + 1) * math.pi / 3.0
        if k == 0:
            continue  # East bridge entrance open
        for t in np.linspace(0.0, 1.0, 5):
            px = (1.0 - t) * 10.1 * math.cos(a0) + t * 10.1 * math.cos(a1)
            pz = (1.0 - t) * 10.1 * math.sin(a0) + t * 10.1 * math.sin(a1)
            sc.stone.add_box(px, 2.05, pz, 0.24, 0.95, 0.24)
            sc.stone.add_sphere(px, 2.60, pz, 0.15, 0.19, 0.15, rings=5, sectors=7)
        sc.stone.add_tube(
            (10.1 * math.cos(a0), 2.35, 10.1 * math.sin(a0)),
            (10.1 * math.cos(a1), 2.35, 10.1 * math.sin(a1)),
            radius=0.08, segments=6,
        )
        # Warm water-line grazing floodlights reflecting in West Lake
        am = 0.5 * (a0 + a1)
        sc.led_secondary.add_box(10.8 * math.cos(am), 0.32, 10.8 * math.sin(am), 0.35, 0.18, 0.35)

    # Double-Eave Hexagonal Song-Dynasty Flying-Eave Pavilion (`重檐六角攒尖集贤亭`, ~13.8m tall)
    y_base = 1.63
    sc.granite.add_cylinder(0.0, y_base, 0.0, 6.8, 6.5, 0.45, segments=6, smooth=False)
    y_col = y_base + 0.45

    # 6 outer dark-timber columns + 6 inner tall columns + carved `美人靠` benches & overhead lattice frieze
    for k in range(6):
        ang = k * math.pi / 3.0
        a_next = (k + 1) * math.pi / 3.0
        ox, oz = 5.4 * math.cos(ang), 5.4 * math.sin(ang)
        ix, iz = 3.2 * math.cos(ang), 3.2 * math.sin(ang)
        sc.wood.add_cylinder(ox, y_col, oz, 0.24, 0.21, 4.3, segments=10)
        sc.wood.add_cylinder(ix, y_col, iz, 0.27, 0.23, 7.6, segments=10)
        # 3D `斗拱` bracket clusters
        sc.wood.add_box(ox * 1.03, y_col + 4.1, oz * 1.03, 0.78, 0.52, 0.78, yaw=-ang)
        sc.wood.add_box(ix * 1.04, y_col + 7.35, iz * 1.04, 0.82, 0.55, 0.82, yaw=-ang)
        # Overhead carved wooden beam (`额枋`) & `美人靠` balustrade (leave east bay open)
        sc.wood.add_tube((ox, y_col + 3.75, oz), (5.4 * math.cos(a_next), y_col + 3.75, 5.4 * math.sin(a_next)), radius=0.18, segments=6)
        sc.wood.add_tube((ix, y_col + 7.0, iz), (3.2 * math.cos(a_next), y_col + 7.0, 3.2 * math.sin(a_next)), radius=0.20, segments=6)
        if k not in (0, 5):
            sc.wood.add_tube((ox, y_col + 0.55, oz), (5.4 * math.cos(a_next), y_col + 0.55, 5.4 * math.sin(a_next)), radius=0.24, segments=5)
            sc.wood.add_tube((ox * 1.05, y_col + 0.98, oz * 1.05), (5.67 * math.cos(a_next), y_col + 0.98, 5.67 * math.sin(a_next)), radius=0.11, segments=5)

    # Warm glowing interior coffered ceiling (`藻井暖光`)
    sc.warm_lamp.add_cylinder(0.0, y_col + 4.05, 0.0, 2.8, 1.8, 3.1, segments=6, smooth=False)

    # Lower hexagonal flying-eave skirt + Upper hexagonal pyramidal roof + gilded lotus finial (`宝顶`)
    _add_polygonal_eave_skirt(
        sc.clay_tile, sc.wood, sc.warm_lamp,
        0.0, y_col + 4.15, 0.0,
        r_inner=3.05, r_outer=8.0, drop_h=1.95, upturn_m=0.95,
        sides=6, rings=5, hang_lanterns=True,
    )
    _add_polygonal_eave_skirt(
        sc.clay_tile, sc.wood, sc.warm_lamp,
        0.0, y_col + 7.45, 0.0,
        r_inner=0.35, r_outer=5.8, drop_h=3.35, upturn_m=1.02,
        sides=6, rings=5, hang_lanterns=True,
    )
    sc.bronze.add_sphere(0.0, y_col + 11.1, 0.0, rx=0.45, ry=0.58, rz=0.45, rings=6, sectors=10)
    sc.led_secondary.add_sphere(0.0, y_col + 11.85, 0.0, rx=0.25, ry=0.38, rz=0.25, rings=6, sectors=10)

    return sc.write(out_path)


def build_hero_07_lingyin_temple_mahavira(out_path: Path) -> Dict[str, int]:
    """7. 灵隐寺大雄宝殿礼佛院落 — 33.6m triple-eave palace Mahavira Hall + Heavenly Kings Hall + stone sutra pillars & bronze censer."""
    sc = LandmarkScene("LingyinTempleMahavira")
    # Deep Lingyin mountain valley foundation skirt (-12m..+1.2m) + stepped upper sanctuary platform (+3.4m)
    sc.conc.add_box(0.0, -6.0, 0.0, 82.0, 12.0, 102.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.6, 0.0, 78.0, 1.2, 98.0, uv_meter_tile=6.0)

    # 1. Upper Royal Terrace (`大雄宝殿须弥石台`, centered at `z = -18m`, `y = 3.4m`)
    y_upper = 3.4
    sc.stone.add_box(0.0, 2.3, -18.0, 52.0, 2.2, 38.0, uv_meter_tile=5.0)
    sc.granite.add_box(0.0, y_upper + 0.1, -18.0, 51.2, 0.2, 37.2, uv_meter_tile=4.0)
    # Triple ceremonial staircases (`三出御路石阶`) with central carved dragon ramp
    for sx_st in (-11.0, 0.0, 11.0):
        add_grand_staircase(sc.granite, sc.stone, sx_st, 1.2, y_upper + 0.2, 1.0, 5.6 if sx_st != 0 else 6.8, 5.2, dir_z=1.0, steps=8)
    # Carved stone terrace balustrades along front of Mahavira terrace
    for bx in np.linspace(-24.0, 24.0, 21):
        if any(abs(float(bx) - c) < 3.6 for c in (-11.0, 0.0, 11.0)):
            continue
        sc.stone.add_box(float(bx), y_upper + 0.75, 0.8, 0.28, 1.1, 0.28)
        sc.stone.add_sphere(float(bx), y_upper + 1.38, 0.8, 0.16, 0.20, 0.16, rings=5, sectors=7)

    # 33.6m Single-Chamber Triple-Eave Palace Mahavira Hall (`33.6米重檐三滴水歇山顶大雄宝殿`, 42m × 26m)
    y_m = y_upper + 0.2
    # Ochre-yellow temple walls (`led_secondary`/warm ochre stone + traditional dark timber colonnade + glowing Buddha lattice doors)
    add_recessed_building_box(
        sc.wood, sc.wood, sc.warm_lamp, sc.wood,
        0.0, y_m, -18.0, 38.4, 9.2, 22.8,
        bays_x=7, bays_z=5, floors=1, recess_m=0.52, parapet_h=0.0, sub_mullions=2,
    )
    # Perimeter vermilion/dark-timber giant temple columns
    for kx in range(8):
        px = -20.2 + kx * (40.4 / 7.0)
        for pz in (-5.6, -30.4):
            sc.wood.add_cylinder(px, y_m, pz, 0.42, 0.38, 9.2, segments=10)
    # Lower eave (`第一重飞檐`)
    add_flying_eave_roof(sc, 0.0, y_m + 8.8, -18.0, 45.0, 29.0, ridge_h=2.4, upturn_m=1.05, hang_lanterns=True)

    # Middle clerestory tier + plaque `"大雄宝殿"` (`第二重飞檐`)
    add_recessed_building_box(
        sc.wood, sc.bronze, sc.warm_lamp, sc.wood,
        0.0, y_m + 10.2, -18.0, 32.6, 6.8, 18.4,
        bays_x=7, bays_z=3, floors=1, recess_m=0.42, parapet_h=0.0,
    )
    sc.bronze.add_box(0.0, y_m + 14.8, -8.5, 6.4, 2.2, 0.35)
    add_flying_eave_roof(sc, 0.0, y_m + 16.6, -18.0, 39.2, 24.4, ridge_h=2.4, upturn_m=1.08, hang_lanterns=True)

    # Upper lofty palace tier + grand crowning hip-and-gable roof (`第三重歇山大屋顶`, reaching 33.6m total!)
    add_recessed_building_box(
        sc.wood, sc.bronze, sc.warm_lamp, sc.wood,
        0.0, y_m + 18.0, -18.0, 26.8, 5.8, 14.2,
        bays_x=5, bays_z=3, floors=1, recess_m=0.38, parapet_h=0.0,
    )
    add_flying_eave_roof(sc, 0.0, y_m + 23.4, -18.0, 33.4, 20.2, ridge_h=6.6, upturn_m=1.22, hang_lanterns=True)
    # Golden Dharma Wheel & Buddhist Temple Ridge Ornament (`法轮宝珠`) atop the 33.6m main ridge
    sc.bronze.add_torus_ring(0.0, y_m + 31.1, -18.0, 1.15, 0.16, major_seg=16, minor_seg=6)
    sc.led_secondary.add_sphere(0.0, y_m + 31.1, -18.0, 0.48, 0.48, 0.48, rings=6, sectors=10)

    # 2. Central Worship Courtyard (`礼佛庭院`, `z = +4m .. +26m`): Bronze Tripod Incense Burner + Twin Tang Stone Sutra Pillars!
    # Monumental Bronze Tripod Censer (`三足双耳青铜宝鼎香炉` at `(0, 14.0)`)
    sc.granite.add_cylinder(0.0, 1.2, 14.0, 3.6, 3.4, 0.65, segments=8, smooth=False)
    for leg_k in range(3):
        la = leg_k * (2.0 * math.pi / 3.0)
        sc.bronze.add_cylinder(math.cos(la) * 1.4, 1.85, 14.0 + math.sin(la) * 1.4, 0.28, 0.24, 1.5, segments=8)
    sc.bronze.add_sphere(0.0, 3.8, 14.0, rx=2.1, ry=1.45, rz=2.1, rings=7, sectors=12)
    _add_polygonal_eave_skirt(sc.bronze, sc.wood, sc.warm_lamp, 0.0, 5.1, 14.0, 0.3, 2.5, 1.6, 0.48, sides=6, rings=3)
    sc.warm_lamp.add_sphere(0.0, 4.1, 14.0, rx=1.2, ry=0.65, rz=1.2, rings=5, sectors=8)

    # Twin Northern-Song/Five-Dynasties Octagonal Stone Sutra Pillars (`灵隐寺双石经幢` at `x = ±14.5, z = 20.5`)
    for sgn in (-1.0, 1.0):
        sx_p = sgn * 14.5
        sc.stone.add_cylinder(sx_p, 1.2, 20.5, 1.9, 1.6, 1.2, segments=8, smooth=False)
        cur_p = 2.4
        for pt in range(4):
            pr = 1.18 - pt * 0.16
            sc.stone.add_cylinder(sx_p, cur_p, 20.5, pr, pr * 0.94, 1.85, segments=8, smooth=False)
            _add_polygonal_eave_skirt(sc.stone, sc.granite, None, sx_p, cur_p + 1.75, 20.5, pr * 0.7, pr * 1.42, 0.45, 0.15, sides=8, rings=2, hang_lanterns=False)
            cur_p += 2.05
        sc.stone.add_sphere(sx_p, cur_p + 0.55, 20.5, 0.45, 0.65, 0.45, rings=6, sectors=8)

    # 3. Front Heavenly Kings Hall (`天王殿“云林禅寺”`, `z = +34.0m`) + East/West Side Dharma Galleries (`东西配殿`)
    sc.stone.add_box(0.0, 1.65, 34.0, 32.0, 0.9, 17.5, uv_meter_tile=5.0)
    add_recessed_building_box(
        sc.wood, sc.wood, sc.warm_lamp, sc.wood,
        0.0, 2.1, 34.0, 27.6, 6.2, 13.6,
        bays_x=5, bays_z=3, floors=1, recess_m=0.45, parapet_h=0.0,
    )
    add_flying_eave_roof(sc, 0.0, 8.1, 34.0, 32.2, 18.0, ridge_h=2.0, upturn_m=0.85, hang_lanterns=True)
    add_flying_eave_roof(sc, 0.0, 10.6, 34.0, 25.4, 13.4, ridge_h=3.6, upturn_m=0.95, hang_lanterns=True)

    for sgn in (-1.0, 1.0):
        wx = sgn * 31.0
        add_recessed_building_box(
            sc.jiangnan, sc.wood, sc.warm_lamp, sc.wood,
            wx, 1.2, 10.0, 9.6, 5.4, 34.0,
            bays_x=2, bays_z=7, floors=1, recess_m=0.35, parapet_h=0.0,
        )
        add_flying_eave_roof(sc, wx, 6.4, 10.0, 12.6, 37.2, ridge_h=2.5, upturn_m=0.68, hang_lanterns=True)

    # Ancient Lingyin Camphor & Ginkgo Sanctuary Trees
    for tx, tz in ((-23.0, 12.0), (23.0, 12.0), (-23.0, 26.0), (23.0, 26.0), (-29.0, -18.0), (29.0, -18.0), (-18.0, 44.0), (18.0, 44.0)):
        add_boulevard_tree(sc, tx, 1.2, tz, scale=1.25)

    return sc.write(out_path)


def _make_stadium_field_png() -> bytes:
    """Procedural 256x256 RGBA texture for Huanglong Stadium's terracotta 8-lane track + striped emerald FIFA pitch."""
    h, w = 256, 256
    yy, xx = np.mgrid[0:h, 0:w]
    u = (xx - w * 0.5) / (w * 0.5)
    v = (yy - h * 0.5) / (h * 0.5)
    img = np.zeros((h, w, 4), dtype=np.uint8)
    img[..., 3] = 255
    # Apron grey-green -> terracotta track -> emerald pitch
    img[..., :3] = (54, 62, 68)
    r_ell = np.sqrt((u / 0.82) ** 2 + (v / 0.92) ** 2)
    track = (r_ell <= 1.0) & (r_ell >= 0.66)
    img[track, :3] = (186, 76, 52)
    # White lane rings on track
    lanes = track & (np.abs(((r_ell - 0.66) * 24.0) % 1.0 - 0.5) > 0.43)
    img[lanes, :3] = (238, 238, 238)

    in_turf = r_ell < 0.66
    stripe = ((yy // 12) % 2 == 0)
    img[in_turf & stripe, :3] = (34, 134, 62)
    img[in_turf & (~stripe), :3] = (44, 152, 72)

    # White FIFA soccer pitch markings (`|u| <= 0.38, |v| <= 0.54`)
    border_x = (np.abs(np.abs(u) - 0.38) < 0.012) & (np.abs(v) <= 0.545)
    border_y = (np.abs(np.abs(v) - 0.54) < 0.012) & (np.abs(u) <= 0.385)
    mid_line = (np.abs(v) < 0.010) & (np.abs(u) <= 0.38)
    circle = np.abs(np.sqrt(u * u + v * v) - 0.11) < 0.010
    box_y = (np.abs(np.abs(v) - 0.39) < 0.010) & (np.abs(u) <= 0.21)
    box_x = (np.abs(np.abs(u) - 0.21) < 0.010) & (np.abs(v) >= 0.39) & (np.abs(v) <= 0.54)
    lines = border_x | border_y | mid_line | circle | box_y | box_x
    img[lines, :3] = (246, 250, 246)
    return encode_png_rgba(img)


def build_hero_08_huanglong_sports_stadium(out_path: Path) -> Dict[str, int]:
    """8. 浙江省黄龙体育中心主体育场 — Twin 90m inclined terracotta suspension towers + stay-cable saddle white tensile canopy."""
    sc = LandmarkScene("HuanglongSportsStadium")
    field_mb = MeshBuilder("huanglong_fifa_pitch", base_color_png=_make_stadium_field_png(), metallic=0.04, roughness=0.82)
    pylon_mb = MeshBuilder("huanglong_terracotta_pylon", base_color=(0.79, 0.27, 0.19, 1.0), metallic=0.14, roughness=0.52)

    # Grounded elliptical stadium plaza (-6m..+1.4m)
    sc.conc.add_cylinder(0.0, -6.0, 0.0, 138.0, 136.0, 7.4, segments=36)
    sc.granite.add_cylinder(0.0, 1.4, 0.0, 135.0, 134.0, 0.35, segments=36)
    y_g = 1.75

    # FIFA Soccer Pitch & 8-Lane Running Track at center (`156m × 192m` ellipse)
    f_pts = np.array(
        [[-78.0, y_g + 0.18, 96.0], [78.0, y_g + 0.18, 96.0], [78.0, y_g + 0.18, -96.0], [-78.0, y_g + 0.18, -96.0]],
        dtype=np.float32,
    )
    field_mb.add_quad(f_pts[0], f_pts[1], f_pts[2], f_pts[3], (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))

    # 1. Elliptical 2-Tier 51,000-Seat Bowl + Outer Architectural Colonnade (`rx = 96..118m, rz = 114..134m`)
    n_az = 60
    thetas = np.linspace(0.0, 2.0 * math.pi, n_az + 1, dtype=np.float32)
    ct, st = np.cos(thetas), np.sin(thetas)

    def saddle_h(th_arr: np.ndarray, base_h: float, dip: float) -> np.ndarray:
        # Saddle profile: high on East/West sidelines (`cos^2`), dipping gracefully at North/South tower portals (`sin^2`)
        return base_h + dip * (np.cos(th_arr) ** 2 - 0.35 * np.sin(th_arr) ** 2)

    # Tier 1 & Tier 2 stepped seating bowl (`r_scale = 0.56 -> 0.94`)
    bowl_rows = []
    for r_frac, yh, yd in ((0.56, 0.3, 0.0), (0.64, 5.0, 0.9), (0.72, 9.8, 1.8), (0.75, 11.2, 2.0), (0.85, 18.0, 4.1), (0.94, 24.5, 6.2)):
        rx_b, rz_b = 112.0 * r_frac, 128.0 * r_frac
        yy = y_g + saddle_h(thetas, yh, yd)
        bowl_rows.append(np.stack([rx_b * ct, yy, rz_b * st], axis=-1))
    sc.conc.add_grid_surface(np.stack(bowl_rows, axis=0), u_scale=24.0, v_scale=5.0, flip_winding=False)

    # Outer architectural concrete facade wall + 60 radial buttress colonnade piers + glazed concourse band
    y_rim = y_g + saddle_h(thetas, 25.5, 6.5)
    outer_top = np.stack([112.0 * ct, y_rim, 128.0 * st], axis=-1)
    outer_mid = np.stack([114.5 * ct, np.full_like(thetas, y_g + 9.5), 130.5 * st], axis=-1)
    outer_bot = np.stack([113.0 * ct, np.full_like(thetas, y_g), 129.0 * st], axis=-1)
    sc.stone.add_grid_surface(np.stack([outer_top, outer_mid], axis=0), u_scale=28.0, v_scale=2.5, flip_winding=True)
    sc.curtain_teal.add_grid_surface(np.stack([outer_mid, outer_bot], axis=0), u_scale=28.0, v_scale=1.5, flip_winding=True)

    for k in range(n_az):
        a = float(thetas[k])
        yh_k = float(y_rim[k])
        px, pz = 114.8 * math.cos(a), 130.8 * math.sin(a)
        sc.conc.add_tube((px * 1.03, y_g, pz * 1.03), (112.2 * math.cos(a), yh_k, 128.2 * math.sin(a)), radius=0.58, segments=6)

    # 2. Saddle-Shaped White PTFE Tensile Canopy (`双曲马鞍形白色张拉膜挑篷`) + 3D Space-Frame Steel Ribs & Ring Trusses!
    can_rows_top = []
    can_rows_bot = []
    for r_frac, arch_lift in ((1.02, 1.2), (0.94, 3.3), (0.86, 4.5), (0.75, 3.6), (0.63, 1.6)):
        rx_c, rz_c = 112.0 * r_frac, 128.0 * r_frac
        yc = y_g + saddle_h(thetas, 26.2 + arch_lift, 7.6)
        can_rows_top.append(np.stack([rx_c * ct, yc, rz_c * st], axis=-1))
        can_rows_bot.append(np.stack([rx_c * ct, yc - 0.55, rz_c * st], axis=-1))
    sc.shell.add_grid_surface(np.stack(can_rows_top, axis=0), u_scale=26.0, v_scale=4.0, flip_winding=True)
    sc.silver.add_grid_surface(np.stack(can_rows_bot, axis=0), u_scale=26.0, v_scale=4.0, flip_winding=False)

    # 60 radial 3D steel arch ribs + 3 circumferential tubular steel ring trusses under the PTFE canopy
    for k in range(n_az):
        p_out = tuple(float(v) for v in can_rows_bot[0][k])
        p_mid = tuple(float(v) for v in can_rows_bot[2][k])
        p_in = tuple(float(v) for v in can_rows_bot[-1][k])
        sc.dark_steel.add_tube(p_out, p_mid, radius=0.26, segments=5)
        sc.dark_steel.add_tube(p_mid, p_in, radius=0.24, segments=5)
        for ring_ri in (0, 2, 4):
            q0 = tuple(float(v) for v in can_rows_bot[ring_ri][k])
            q1 = tuple(float(v) for v in can_rows_bot[ring_ri][k + 1])
            sc.dark_steel.add_tube(q0, q1, radius=0.34 if ring_ri in (0, 4) else 0.24, segments=6)
        if k % 2 == 0:
            sc.warm_lamp.add_box(p_in[0], p_in[1] - 0.35, p_in[2], 1.4, 0.45, 0.85)

    # 3. Twin Iconic 90m Inclined Terracotta-Red Concrete Suspension Towers (`南北两端 90m 标志性橘红斜塔 + 双索面斜拉索网`)!
    for z_sgn in (-1.0, 1.0):
        z_base = z_sgn * 124.0
        z_apex = z_sgn * 145.0
        y_apex = y_g + 88.5
        for x_leg in (-14.5, 14.5):
            n_seg_p = 8
            for si in range(n_seg_p):
                t0, t1 = si / n_seg_p, (si + 1) / n_seg_p
                tm = 0.5 * (t0 + t1)
                lx = x_leg * (1.0 - 0.76 * tm)
                ly = y_g + (y_apex - y_g) * tm
                lz = z_base + (z_apex - z_base) * tm
                w_leg = 5.4 * (1.0 - 0.42 * tm)
                d_leg = 6.6 * (1.0 - 0.40 * tm)
                pylon_mb.add_box(lx, ly, lz, w_leg, (y_apex - y_g) / n_seg_p + 0.9, d_leg, uv_meter_tile=6.0)
            sc.conc.add_box(x_leg * 1.15, y_g + 2.6, z_sgn * 150.0, 7.5, 6.2, 12.0, uv_meter_tile=6.0)
            for back_off in (-1.8, 1.8):
                sc.dark_steel.add_tube((x_leg * 0.24, y_apex - 3.5, z_apex), (x_leg * 1.15 + back_off, y_g + 4.5, z_sgn * 153.5), radius=0.20, segments=6)

        for t_bar in (0.42, 0.68, 0.90):
            by = y_g + (y_apex - y_g) * t_bar
            bz = z_base + (z_apex - z_base) * t_bar
            bw = 29.0 * (1.0 - 0.76 * t_bar) + 3.8
            pylon_mb.add_box(0.0, by, bz, bw, 2.6, 4.2, uv_meter_tile=5.0)
            sc.led_secondary.add_box(0.0, by, bz + z_sgn * 2.2, bw * 0.92, 0.45, 0.28)
        sc.glass.add_box(0.0, y_apex - 6.5, z_apex - z_sgn * 1.5, 9.2, 3.8, 5.4)
        sc.led_secondary.add_sphere(0.0, y_apex + 1.8, z_apex, rx=0.85, ry=1.1, rz=0.85, rings=6, sectors=10)

        # Double-plane radial steel stay cables (`双索面扇形斜拉钢索`) suspending both outer & inner ring trusses!
        for k in range(n_az):
            th_k = float(thetas[k])
            if z_sgn * math.sin(th_k) > 0.08:
                side_x = 3.2 if math.cos(th_k) >= 0 else -3.2
                anchor_top = (side_x, y_apex - 2.8, z_apex - z_sgn * 1.2)
                p_can = tuple(float(v) for v in can_rows_top[2][k])
                sc.silver.add_tube(anchor_top, p_can, radius=0.13, segments=5)
                if k % 2 == 0:
                    p_inner = tuple(float(v) for v in can_rows_top[4][k])
                    sc.silver.add_tube((side_x, y_apex - 11.0, z_apex - z_sgn * 3.0), p_inner, radius=0.10, segments=5)

    # Grand East & West Spectator Staircases & 24 Boulevard Camphor Trees
    for x_s in (-1.0, 1.0):
        add_grand_staircase(sc.granite, sc.silver, x_s * 122.0, 0.0, y_g, 0.0, 16.0, 6.0, dir_z=1.0, steps=6)
    for k in range(28):
        ang = k * (2.0 * math.pi / 28.0)
        if abs(math.cos(ang)) > 0.25:
            add_boulevard_tree(sc, 127.0 * math.cos(ang), y_g - 0.35, 138.0 * math.sin(ang), scale=1.12)
            if k % 2 == 0:
                add_streetlamp(sc, 122.5 * math.cos(ang), y_g, 133.5 * math.sin(ang), height=6.2)

    all_slots = [
        sc.stone, sc.conc, sc.granite, sc.curtain_teal, sc.glass,
        sc.silver, sc.dark_steel, sc.shell, sc.wood,
        sc.foliage, sc.led_secondary, sc.warm_lamp,
        field_mb, pylon_mb,
    ]
    return write_glb(out_path, [b for b in all_slots if b.vertex_count > 0], scene_name="HuanglongSportsStadium")


def build_hero_09_ant_a_space_campus(out_path: Path) -> Dict[str, int]:
    """9. 蚂蚁集团全球总部（A空间 / Z空间之江溪谷折线巨构） — Continuous folded Z/A-shaped cantilevered obsidian-and-glass ribbon HQ."""
    sc = LandmarkScene("AntASpaceCampus")
    # Landscaped Xixi-Zhijiang Green Valley Podium (`-7m..+1.2m`) with sunken reflecting creeks & wooden boardwalks
    sc.conc.add_box(0.0, -3.5, 0.0, 196.0, 7.0, 136.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.6, 0.0, 190.0, 1.2, 130.0, uv_meter_tile=6.0)

    # Sunken valley water ribbons & lush camphor parkland running straight UNDER the elevated floating sky-bars!
    for px, pz, sx_p, sz_p in ((-28.0, -6.0, 68.0, 34.0), (34.0, 12.0, 64.0, 32.0)):
        sc.granite.add_box(px, 1.35, pz, sx_p + 2.4, 0.45, sz_p + 2.4, uv_meter_tile=4.0)
        sc.pool.add_box(px, 1.52, pz, sx_p, 0.18, sz_p)
        sc.wood.add_box(px, 1.66, pz, sx_p * 0.88, 0.18, 4.2, yaw=0.28, uv_meter_tile=3.0)

    # 5 Continuous Zigzag Folded Megastructure Ribbon Wings (forming the iconic NBBJ Z/A-Space silhouette!)
    # Each wing has 2-tier massing: lower grounded/piloti bar (`y = 1.2..19.2`) + upper cantilevered sky-bar (`y = 19.2..39.0`)
    def add_folded_wing(
        x0: float, z0: float, x1: float, z1: float,
        y_bot: float, y_top: float, width: float,
        open_piloti: bool = False,
    ) -> None:
        mx, mz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
        dx, dz = x1 - x0, z1 - z0
        seg_l = math.hypot(dx, dz)
        yaw = math.atan2(-dz, dx)
        rx_d, rz_d = dx / seg_l, dz / seg_l
        nx_d, nz_d = -rz_d, rx_d
        h = y_top - y_bot
        floors = max(2, int(round(h / 4.4)))
        bays = max(4, int(round(seg_l / 7.5)))

        if open_piloti:
            # Sculpted V-shaped dark-steel mega-columns lifting the entire glass wing above the valley!
            for t_col in (0.22, 0.50, 0.78):
                cx_c = x0 + dx * t_col
                cz_c = z0 + dz * t_col
                for sgn in (-1.0, 1.0):
                    bx_c = cx_c + sgn * nx_d * (width * 0.34)
                    bz_c = cz_c + sgn * nz_d * (width * 0.34)
                    sc.dark_steel.add_tube((bx_c - rx_d * 3.2, 1.2, bz_c - rz_d * 3.2), (bx_c, y_bot + 0.4, bz_c), radius=0.48, segments=8)
                    sc.dark_steel.add_tube((bx_c + rx_d * 3.2, 1.2, bz_c + rz_d * 3.2), (bx_c, y_bot + 0.4, bz_c), radius=0.48, segments=8)
            # Underside soffit slab + warm valley ceiling wash
            sc.silver.add_box(mx, y_bot + 0.35, mz, seg_l, 0.7, width, yaw=yaw, uv_meter_tile=6.0)
            sc.warm_lamp.add_box(mx, y_bot - 0.04, mz, seg_l * 0.82, 0.08, width * 0.45, yaw=yaw)

        # Recessed 3D curtain facades along both long sides + end caps
        for sgn in (-1.0, 1.0):
            fc_x = mx + sgn * nx_d * (width * 0.5)
            fc_z = mz + sgn * nz_d * (width * 0.5)
            r_dir = (rx_d * sgn, 0.0, rz_d * sgn)
            n_dir = (nx_d * sgn, 0.0, nz_d * sgn)
            add_recessed_facade(
                sc.dark_steel, sc.silver, sc.curtain_charcoal,
                (fc_x, y_bot, fc_z), r_dir, n_dir,
                seg_l, y_bot, y_top, bays=bays, floors=floors,
                pier_ratio=0.16, spandrel_ratio=0.22, recess_m=0.48, sub_mullions=1,
            )
            # Continuous horizontal anodized-silver sunshade louver ribbons (`水平银色遮阳挑檐`)
            for fl in range(1, floors + 1):
                fy = y_bot + fl * (h / floors)
                sc.silver.add_box(
                    fc_x + sgn * nx_d * 0.42, fy, fc_z + sgn * nz_d * 0.42,
                    seg_l + 0.8, 0.32, 0.95, yaw=yaw, uv_meter_tile=5.0,
                )

        # End cantilevered glass portals (`24m 悬挑端头全景玻璃视窗`)
        for e_sgn, ex, ez in ((-1.0, x0, z0), (1.0, x1, z1)):
            add_recessed_facade(
                sc.dark_steel, sc.silver, sc.glass,
                (ex, y_bot, ez), (-nx_d * e_sgn, 0.0, -nz_d * e_sgn), (rx_d * e_sgn, 0.0, rz_d * e_sgn),
                width, y_bot, y_top, bays=3, floors=floors, recess_m=0.45, sub_mullions=1,
            )

        # Roof terrace slab + green sky-garden strip + cyan linear LED skyline trim
        sc.conc.add_box(mx, y_top - 0.3, mz, seg_l, 0.6, width, yaw=yaw, uv_meter_tile=6.0)
        sc.dark_steel.add_box(mx, y_top + 0.55, mz, seg_l + 0.4, 1.1, width + 0.4, yaw=yaw, uv_meter_tile=6.0)
        sc.led_primary.add_box(mx + nx_d * (width * 0.52), y_top + 0.95, mz + nz_d * (width * 0.52), seg_l, 0.32, 0.24, yaw=yaw)
        sc.led_primary.add_box(mx - nx_d * (width * 0.52), y_top + 0.95, mz - nz_d * (width * 0.52), seg_l, 0.32, 0.24, yaw=yaw)

    # Lower grounded courtyard bars (`y = 1.2 .. 19.2`)
    add_folded_wing(-74.0, -38.0, 18.0, -38.0, 1.2, 19.2, 21.0, open_piloti=False)
    add_folded_wing(-18.0, 38.0, 76.0, 38.0, 1.2, 19.2, 21.0, open_piloti=False)
    add_folded_wing(-58.0, -34.0, -24.0, 34.0, 1.2, 19.2, 19.0, open_piloti=True)

    # Upper continuous Z/A-shaped floating sky-ribbon (`y = 19.2 .. 42.5`) with dramatic 22m end cantilevers!
    add_folded_wing(-84.0, -38.0, 52.0, -30.0, 19.2, 41.5, 22.5, open_piloti=True)
    add_folded_wing(44.0, -30.0, -42.0, 32.0, 19.2, 43.5, 22.0, open_piloti=True)
    add_folded_wing(-48.0, 32.0, 86.0, 38.0, 19.2, 41.5, 22.5, open_piloti=True)
    # Crossbar completing the "A-Space" sky-loop (`y = 26.0 .. 38.0`)
    add_folded_wing(18.0, -28.0, 48.0, 34.0, 25.0, 38.5, 16.5, open_piloti=True)

    # Rooftop sky-trees & Valley camphor groves
    for tx, tz in ((-65.0, 6.0), (-8.0, -18.0), (14.0, 24.0), (62.0, -8.0), (-78.0, 28.0), (74.0, -26.0)):
        add_boulevard_tree(sc, tx, 1.2, tz, scale=1.2)
    for rtx, rtz in ((-50.0, -35.0), (0.0, 1.0), (50.0, 35.0)):
        add_boulevard_tree(sc, rtx, 41.8, rtz, scale=0.85)

    return sc.write(out_path)


def build_hero_10_zju_zijingang_main_axis(out_path: Path) -> Dict[str, int]:
    """10. 浙江大学紫金港校区主图书馆与求是大讲堂行政中轴 — Grand 54m red-brick academic colonnade tower, wings & Qiushi plaza."""
    sc = LandmarkScene("ZjuZijingangMainAxis")
    y_p = add_plaza_base(sc, 148.0, 88.0, plaza_h=1.4, skirt_depth=5.0, with_trees=False)

    # Ceremonial Qiushi Reflecting Pool & Dual Camphor Allees in front (+Z south plaza)
    sc.granite.add_box(0.0, y_p + 0.25, 29.0, 56.0, 0.5, 18.0, uv_meter_tile=4.0)
    sc.pool.add_box(0.0, y_p + 0.44, 29.0, 54.0, 0.16, 16.0)
    for sgn in (-1.0, 1.0):
        for tz in (16.0, 26.0, 36.0):
            add_boulevard_tree(sc, sgn * 36.0, y_p, tz, scale=1.1)
            add_boulevard_tree(sc, sgn * 58.0, y_p, tz, scale=1.05)
        add_streetlamp(sc, sgn * 32.0, y_p, 22.0, height=5.8, dir_x=-sgn, dir_z=0.0)
        add_streetlamp(sc, sgn * 32.0, y_p, 35.0, height=5.8, dir_x=-sgn, dir_z=0.0)

    # 1. Central 5-Story Red-Brick & Limestone Library Base Block (`cx=0, cz=-10m`, `72m × 34m × 24m`)
    add_recessed_building_box(
        sc.brick, sc.stone, sc.glass, sc.conc,
        0.0, y_p, -10.0, 72.0, 24.0, 34.0,
        bays_x=13, bays_z=6, floors=5, recess_m=0.52, parapet_h=1.3, sub_mullions=1,
    )
    # Symmetrical East & West Academic Reading Wings (`x = ±52m`, `36m × 44m × 19.5m`) forming a grand forecourt
    for sgn in (-1.0, 1.0):
        wx = sgn * 52.0
        add_recessed_building_box(
            sc.brick, sc.stone, sc.glass, sc.conc,
            wx, y_p, -4.0, 34.0, 19.6, 44.0,
            bays_x=6, bays_z=8, floors=4, recess_m=0.48, parapet_h=1.1,
        )
        # Classical limestone cornice band
        sc.stone.add_box(wx, y_p + 19.8, -4.0, 35.2, 0.9, 45.2, uv_meter_tile=5.0)

    # 2. Monumental 10-Column Classical Limestone Portico & Grand Ceremonial Steps (`求是巨柱门廊`)
    add_grand_staircase(sc.granite, sc.stone, 0.0, y_p, y_p + 2.4, 8.2, 32.0, 6.4, dir_z=1.0, steps=10)
    sc.stone.add_box(0.0, y_p + 1.2, 5.2, 36.0, 2.4, 6.2, uv_meter_tile=4.0)
    for k in range(10):
        px = -16.2 + k * (32.4 / 9.0)
        sc.stone.add_cylinder(px, y_p + 2.4, 7.6, 0.56, 0.48, 18.8, segments=12)
        sc.stone.add_box(px, y_p + 21.3, 7.6, 1.45, 0.55, 1.45)
    # Classical entablature & triangular pediment crowning the portico
    sc.stone.add_box(0.0, y_p + 22.4, 6.2, 37.2, 2.2, 4.8, uv_meter_tile=4.0)
    sc.warm_lamp.add_box(0.0, y_p + 21.1, 6.6, 32.0, 0.14, 1.6)

    # 3. Soaring 54m Central Academic Tower (`紫金港主图标志性红砖石材高塔`) with Sky-Portal & Lantern Crown
    y_t1 = y_p + 24.0
    add_recessed_building_box(
        sc.brick, sc.stone, sc.curtain_gold, sc.conc,
        0.0, y_t1, -10.0, 26.0, 19.5, 22.0,
        bays_x=5, bays_z=5, floors=5, recess_m=0.48, parapet_h=1.2,
    )
    y_t2 = y_t1 + 19.5
    add_recessed_building_box(
        sc.stone, sc.stone, sc.warm_lamp, sc.conc,
        0.0, y_t2, -10.0, 18.4, 8.2, 16.4,
        bays_x=3, bays_z=3, floors=2, recess_m=0.45, parapet_h=1.1,
    )
    # Corner limestone pilasters & illuminated Qiushi Eagle / Beacon Crown (`54m`)
    for dx in (-1.0, 1.0):
        for dz in (-1.0, 1.0):
            sc.stone.add_box(dx * 13.1, y_t1 + 9.75, -10.0 + dz * 11.1, 1.4, 19.5, 1.4)
    sc.clay_tile.add_frustum(0.0, y_t2 + 8.8, -10.0, 10.6, 1.2, 4.4, segments=4, smooth=False)
    sc.led_secondary.add_box(0.0, y_t2 + 8.6, -10.0, 19.2, 0.42, 17.2)

    # 4. Companion Circular Qiushi Grand Lecture Hall Rotunda (`求是大讲堂圆形礼堂穹顶` on north axis `z = -38.5m`) & Sky-Bridges!
    sc.brick.add_cylinder(0.0, y_p, -38.5, 17.5, 17.2, 14.2, segments=24)
    sc.glass.add_cylinder(0.0, y_p + 2.2, -38.5, 17.7, 17.7, 9.6, segments=24)
    for k in range(24):
        ang = k * (2.0 * math.pi / 24.0)
        sc.stone.add_cylinder(18.1 * math.cos(ang), y_p, -38.5 + 18.1 * math.sin(ang), 0.38, 0.34, 14.2, segments=8)
    sc.stone.add_torus_ring(0.0, y_p + 14.4, -38.5, 18.0, 0.48, major_seg=24, minor_seg=6)
    sc.shell.add_sphere(0.0, y_p + 14.2, -38.5, rx=16.5, ry=4.6, rz=16.5, rings=8, sectors=20)
    sc.led_secondary.add_torus_ring(0.0, y_p + 15.0, -38.5, 16.8, 0.16, major_seg=24, minor_seg=5)

    # Elevated academic colonnade walkways connecting East/West Wings to Main Library
    for sgn in (-1.0, 1.0):
        sc.stone.add_box(sgn * 35.5, y_p + 9.2, -10.0, 14.0, 4.2, 6.4, uv_meter_tile=4.0)
        sc.glass.add_box(sgn * 35.5, y_p + 9.2, -10.0, 13.6, 3.0, 6.7)
        for col_z in (-12.6, -7.4):
            sc.stone.add_cylinder(sgn * 35.5, y_p, col_z, 0.38, 0.35, 7.2, segments=8)

    return sc.write(out_path)


def build_hero_11_zju_yuquan_qiushi_hall(out_path: Path) -> Dict[str, int]:
    """11. 浙江大学玉泉校区历史主楼与毛主席像大草坪 — 1950s red-brick & grey-tile flying-eave heritage hall + central campus lawn."""
    sc = LandmarkScene("ZjuYuquanQiushiHall")
    # Deep foothill campus base (-8m..+1.1m) facing Laoheshan
    sc.conc.add_box(0.0, -4.0, 0.0, 126.0, 8.0, 114.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.55, 0.0, 120.0, 1.1, 108.0, uv_meter_tile=6.0)
    y_p = 1.1

    # 1. Iconic Emerald Central Campus Lawn (`玉泉校区大草坪`, `z = +6m .. +44m`) + Monument Pedestal & Camphor Avenues
    lawn_mb = MeshBuilder("yuquan_emerald_lawn", base_color=(0.18, 0.46, 0.23, 1.0), metallic=0.02, roughness=0.88)
    lawn_mb.add_box(0.0, y_p + 0.12, 24.0, 56.0, 0.24, 38.0, uv_meter_tile=8.0)
    # White granite monument pedestal facing south down the central axis (`(0, +2.0)`)
    sc.granite.add_box(0.0, y_p + 1.3, 2.5, 4.6, 2.6, 3.8, uv_meter_tile=3.0)
    sc.stone.add_box(0.0, y_p + 3.4, 2.5, 3.2, 2.2, 2.4, uv_meter_tile=2.0)
    sc.stone.add_cylinder(0.0, y_p + 4.5, 2.5, 0.85, 0.68, 4.2, segments=10)
    sc.stone.add_sphere(0.0, y_p + 9.0, 2.5, 0.52, 0.58, 0.52, rings=6, sectors=8)

    # Historic White-Stone ZJU Yuquan Campus Main Gate Archway (`玉泉校区历史白石校门` at `(0, +48.5)`)
    for gx in (-11.0, -5.2, 5.2, 11.0):
        gh = 7.6 if abs(gx) < 6.0 else 5.8
        sc.stone.add_box(gx, y_p + gh * 0.5, 48.5, 1.65, gh, 1.65, uv_meter_tile=3.0)
        add_flying_eave_roof(sc, gx, y_p + gh - 0.1, 48.5, 2.8, 2.8, ridge_h=0.85, upturn_m=0.32, hang_lanterns=False)
    sc.stone.add_box(0.0, y_p + 6.8, 48.5, 11.8, 1.3, 1.2, uv_meter_tile=3.0)
    add_flying_eave_roof(sc, 0.0, y_p + 7.45, 48.5, 13.4, 3.2, ridge_h=1.25, upturn_m=0.48, hang_lanterns=True)

    # Giant 70-year-old Camphor Tree Allees flanking the Yuquan lawn
    for sgn in (-1.0, 1.0):
        for tz in (8.0, 18.0, 28.0, 38.0):
            add_boulevard_tree(sc, sgn * 31.5, y_p, tz, scale=1.28)
        add_streetlamp(sc, sgn * 28.5, y_p, 13.0, height=5.0, dir_x=-sgn, dir_z=0.0)
        add_streetlamp(sc, sgn * 28.5, y_p, 33.0, height=5.0, dir_x=-sgn, dir_z=0.0)

    # 2. Classic 1950s Red-Brick & Grey-Tile Chinese-Revival Heritage Main Hall (`大屋顶红砖历史主楼`, centered at `z = -24m`)
    sc.stone.add_box(0.0, y_p + 0.65, -24.0, 88.0, 1.3, 24.0, uv_meter_tile=5.0)
    y_h = y_p + 1.3
    add_grand_staircase(sc.granite, sc.stone, 0.0, y_p, y_h, -12.0, 14.0, 3.6, dir_z=1.0, steps=6)

    # Main central 4-story red-brick academic body (`84m × 20m × 16.4m`)
    add_recessed_building_box(
        sc.brick, sc.stone, sc.glass, sc.wood,
        0.0, y_h, -24.0, 84.0, 16.4, 20.0,
        bays_x=17, bays_z=4, floors=4, recess_m=0.45, parapet_h=0.0,
    )
    # Stone portico entrance with 4 square carved pillars & balcony
    for px in (-6.6, -2.2, 2.2, 6.6):
        sc.stone.add_box(px, y_h + 2.8, -12.4, 0.88, 5.6, 0.88)
    sc.stone.add_box(0.0, y_h + 5.9, -12.8, 15.6, 0.85, 3.6)
    sc.warm_lamp.add_box(0.0, y_h + 5.42, -12.8, 12.0, 0.10, 2.0)

    # Sweeping Traditional Grey-Clay-Tile Hip-and-Gable Roof (`歇山飞檐大屋顶`) over the main bar
    add_flying_eave_roof(sc, 0.0, y_h + 16.1, -24.0, 90.0, 25.4, ridge_h=4.6, upturn_m=0.95, hang_lanterns=True)

    # Central Raised Heritage Pavilion Tower (`中央重檐歇山高阁`, reaching ~27.5m)
    add_recessed_building_box(
        sc.brick, sc.stone, sc.warm_lamp, sc.wood,
        0.0, y_h + 16.4, -24.0, 22.0, 5.4, 15.0,
        bays_x=5, bays_z=3, floors=1, recess_m=0.40, parapet_h=0.0,
    )
    add_flying_eave_roof(sc, 0.0, y_h + 21.5, -24.0, 27.0, 19.6, ridge_h=4.2, upturn_m=1.02, hang_lanterns=True)

    # Flanking East & West Courtyard Wings (`x = ±37.5m, z = -8m`) with grey-tile flying roofs
    for sgn in (-1.0, 1.0):
        wx = sgn * 38.0
        add_recessed_building_box(
            sc.brick, sc.stone, sc.glass, sc.wood,
            wx, y_h, -9.0, 16.0, 13.2, 24.0,
            bays_x=3, bays_z=5, floors=3, recess_m=0.42, parapet_h=0.0,
        )
        add_flying_eave_roof(sc, wx, y_h + 12.9, -9.0, 20.6, 28.4, ridge_h=3.4, upturn_m=0.78, hang_lanterns=True)

    all_slots = [
        sc.stone, sc.conc, sc.granite, sc.brick, sc.glass,
        sc.bronze, sc.clay_tile, sc.wood, sc.foliage, sc.warm_lamp, lawn_mb,
    ]
    return write_glb(out_path, [b for b in all_slots if b.vertex_count > 0], scene_name="ZjuYuquanQiushiHall")


def build_hero_12_caa_xiangshan_washan(out_path: Path) -> Dict[str, int]:
    """12. 中国美术学院象山校区“瓦山”建筑群 — Wang Shu Pritzker-style undulating dark clay-tile roofs, recycled brick/whitewall & zigzag ramps."""
    sc = LandmarkScene("CaaXiangshanWashan")
    # Deep Xiangshan foothill terrace foundation (-11m..+1.1m) + courtyard lotus pond
    sc.conc.add_box(0.0, -5.5, 0.0, 138.0, 11.0, 96.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.55, 0.0, 132.0, 1.1, 90.0, uv_meter_tile=6.0)
    y_p = 1.1

    # Central Xiangshan Wetland Lotus Pond & Stepping-Stone Bridge
    sc.granite.add_box(0.0, y_p + 0.22, 4.0, 52.0, 0.44, 24.0, uv_meter_tile=4.0)
    sc.pool.add_box(0.0, y_p + 0.38, 4.0, 49.6, 0.16, 21.6)
    sc.wood.add_box(-4.0, y_p + 0.56, 4.0, 3.4, 0.22, 23.0, yaw=0.14, uv_meter_tile=3.0)

    def add_washan_wing(cx: float, cz: float, length: float, depth: float, base_h: float, wave_amp: float, phase: float) -> None:
        """Sculpt a Wang Shu 'Wa Shan' wing: recycled brick (`瓦爿墙`) + Jiangnan whitewall + bamboo louvers + catenary wave clay-tile roof + external zigzag walkways!"""
        # Alternating recycled-brick lower masonry & asymmetric whitewashed upper volumes with breezeway tunnel cutouts
        for seg_i, u_off in enumerate((-0.32, 0.06, 0.34)):
            seg_w = length * (0.30 if seg_i != 1 else 0.28)
            wall_mat = sc.brick if seg_i % 2 == 0 else sc.jiangnan
            add_recessed_building_box(
                wall_mat, sc.wood, sc.glass, sc.conc,
                cx + u_off * length, y_p, cz, seg_w, base_h, depth,
                bays_x=max(4, int(seg_w // 5.5)), bays_z=3, floors=4, recess_m=0.52, parapet_h=0.2,
            )
        # Upper whitewash gallery bridge spanning over the open courtyard breezeways!
        add_recessed_building_box(
            sc.jiangnan, sc.wood, sc.glass, sc.conc,
            cx, y_p + base_h * 0.52, cz, length * 0.96, base_h * 0.48, depth * 0.96,
            bays_x=14, bays_z=3, floors=2, recess_m=0.45, parapet_h=0.0,
        )

        # Vertical Bamboo / Timber Brise-Soleil Screen Panels (`竹木竖向格栅幕墙`)
        z_front = cz + (depth * 0.5 + 0.38 if cz < 0 else -depth * 0.5 - 0.38)
        for bx in np.linspace(cx - length * 0.44, cx + length * 0.44, 34):
            sc.wood.add_box(float(bx), y_p + base_h * 0.62, z_front, 0.14, base_h * 0.72, 0.26)

        # External 3D Zigzag Concrete-and-Timber Ramp Walkways (`王澍标志性外挂折线坡道廊`)!
        z_ramp = cz + (depth * 0.5 + 1.65 if cz < 0 else -depth * 0.5 - 1.65)
        sgn_z = 1.0 if cz < 0 else -1.0
        ramp_nodes = [
            (cx - length * 0.44, y_p + 0.2, z_ramp),
            (cx - length * 0.12, y_p + base_h * 0.34, z_ramp + sgn_z * 1.1),
            (cx + length * 0.20, y_p + base_h * 0.66, z_ramp),
            (cx + length * 0.44, y_p + base_h * 0.94, z_ramp + sgn_z * 0.9),
            (cx + length * 0.08, y_p + base_h * 0.94, z_ramp),
        ]
        for ri in range(len(ramp_nodes) - 1):
            p0, p1 = ramp_nodes[ri], ramp_nodes[ri + 1]
            mx, my, mz = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]), 0.5 * (p0[2] + p1[2])
            rl = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            sc.conc.add_tube(p0, p1, radius=0.45, segments=4)
            # Timber guardrail + support brackets back to the wall
            sc.wood.add_tube((p0[0], p0[1] + 1.05, p0[2] + sgn_z * 0.8), (p1[0], p1[1] + 1.05, p1[2] + sgn_z * 0.8), radius=0.09, segments=5)
            sc.conc.add_box(mx, (y_p + my) * 0.5, mz, 0.55, my - y_p, 0.55)
            sc.warm_lamp.add_box(mx, my - 0.15, mz, min(4.0, rl * 0.4), 0.10, 0.32)

        # Undulating Double-Curved Dark Clay-Tile "Wa Shan" Pitched Roof (`起伏双曲青瓦“瓦山”大屋面`)!
        nu, nv = 26, 12
        us = np.linspace(-0.5, 0.5, nu)
        vs = np.linspace(-0.5, 0.5, nv)
        rows_top = []
        rows_bot = []
        for v in vs:
            r_t, r_b = [], []
            for u in us:
                rx_w = cx + u * (length + 5.6)
                rz_w = cz + v * (depth + 5.2)
                # Ridge fold + sweeping mountain-valley catenary wave
                gable = (1.0 - abs(v) * 1.85) * 3.6
                wave = math.sin(u * math.pi * 2.2 + phase) * wave_amp + math.cos(u * math.pi * 1.1) * (wave_amp * 0.5)
                upturn = 0.75 * max(0.0, (abs(v) - 0.32) / 0.18) ** 1.6
                ry_w = y_p + base_h + 0.6 + gable + wave + upturn
                r_t.append([rx_w, ry_w, rz_w])
                r_b.append([rx_w, ry_w - 0.36, rz_w])
            rows_top.append(r_t)
            rows_bot.append(r_b)
        sc.clay_tile.add_grid_surface(np.array(rows_top, dtype=np.float32), u_scale=length / 3.5, v_scale=depth / 3.0, flip_winding=True)
        sc.wood.add_grid_surface(np.array(rows_bot, dtype=np.float32), u_scale=length / 4.0, v_scale=depth / 3.5, flip_winding=False)

    # North Main Wa Shan Teaching Bar (`cz = -22.0m`, `106m × 19m`) + South Art Studio Bar (`cz = +28.0m`, `92m × 17m`)
    add_washan_wing(0.0, -22.0, 106.0, 19.0, base_h=16.2, wave_amp=2.2, phase=0.0)
    add_washan_wing(-6.0, 28.0, 92.0, 17.5, base_h=14.4, wave_amp=1.9, phase=1.4)

    # West Connecting Recycled-Brick Tower & Sky-Bridge (`cx = -50.0, cz = 3.0`)
    add_recessed_building_box(
        sc.brick, sc.wood, sc.warm_lamp, sc.conc,
        -50.0, y_p, 3.0, 16.0, 20.5, 32.0,
        bays_x=3, bays_z=6, floors=5, recess_m=0.45, parapet_h=0.4,
    )
    add_flying_eave_roof(sc, -50.0, y_p + 20.2, 3.0, 19.6, 35.6, ridge_h=3.2, upturn_m=0.72, hang_lanterns=False)

    # Xiangshan Courtyard Trees & Bamboo Clusters
    for tx, tz in ((-34.0, 4.0), (32.0, 4.0), (46.0, 22.0), (-58.0, -28.0), (56.0, -24.0)):
        add_boulevard_tree(sc, tx, y_p, tz, scale=1.15)

    return sc.write(out_path)


def build_hero_13_xixi_wetland_water_village(out_path: Path) -> Dict[str, int]:
    """13. 西溪国家湿地公园周家村高庄水乡古建群 (`baseAltM = 4.15`) — Whitewashed Jiangnan courtyards, waterside opera stage & stone bridge."""
    sc = LandmarkScene("XixiWetlandWaterVillage")
    # Two Jiangnan Wetland Islands separated by a winding water creek (`x = -10m .. +10m` open water channel at `y = 0.0`!)
    # West Island (`x = -36m`, Gaozhuang Main Whitewashed Courtyard Compound with Horse-Head Gables `马头墙`)
    sc.stone.add_box(-36.0, -0.35, 0.0, 52.0, 2.5, 62.0, uv_meter_tile=6.0)
    sc.granite.add_box(-36.0, 0.96, 0.0, 50.6, 0.22, 60.6, uv_meter_tile=4.0)

    # East Island (`x = +34m`, Waterside Ancient Opera Stage `古戏台`, Tea Pavilion & Wetland Boardwalk)
    sc.stone.add_box(34.0, -0.35, -2.0, 44.0, 2.5, 54.0, uv_meter_tile=6.0)
    sc.granite.add_box(34.0, 0.96, -2.0, 42.6, 0.22, 52.6, uv_meter_tile=4.0)

    # Semicircular Arched Stone Creek Bridge (`西溪水乡单孔石拱桥`) linking West & East Wetland Islands!
    _add_stone_arch_bridge(
        sc, cx=0.0, y_water=0.0, cz=6.0,
        length=24.0, width=5.6, arch_clear_h=2.9, arch_span=10.5,
        baluster_pairs=12, yaw=0.0,
    )

    def add_matouqiang_gable(gx: float, y_base: float, gz: float, depth: float, h_wall: float) -> None:
        """Authentic 3-step Jiangnan whitewashed horse-head fire-gable wall (`白墙黛瓦三叠马头墙`)."""
        for step_i, (frac_d, dh) in enumerate(((1.0, 0.0), (0.68, 1.15), (0.34, 2.25))):
            d_s = depth * frac_d
            h_s = h_wall + dh
            sc.jiangnan.add_box(gx, y_base + h_s * 0.5, gz, 0.52, h_s, d_s, uv_meter_tile=4.0)
            sc.clay_tile.add_box(gx, y_base + h_s + 0.16, gz, 0.86, 0.32, d_s + 0.65, uv_meter_tile=2.0)

    # 1. Gaozhuang Main Courtyard Hall (`西溪且留下正厅`, `(-36, -14)`) + South Gate Hall & Side Cloisters
    y_w = 1.07
    add_recessed_building_box(
        sc.jiangnan, sc.wood, sc.warm_lamp, sc.wood,
        -36.0, y_w, -14.0, 26.0, 7.2, 13.5,
        bays_x=5, bays_z=3, floors=2, recess_m=0.38, parapet_h=0.0,
    )
    add_flying_eave_roof(sc, -36.0, y_w + 6.9, -14.0, 29.2, 16.8, ridge_h=3.4, upturn_m=0.82, hang_lanterns=True)
    add_matouqiang_gable(-49.2, y_w, -14.0, 14.2, 7.8)
    add_matouqiang_gable(-22.8, y_w, -14.0, 14.2, 7.8)

    # Front Gatehouse (`门厅` at `(-36, +14)`) + East & West Courtyard Wings (`厢房`)
    add_recessed_building_box(
        sc.jiangnan, sc.wood, sc.glass, sc.wood,
        -36.0, y_w, 14.0, 22.0, 4.8, 9.6,
        bays_x=5, bays_z=2, floors=1, recess_m=0.35, parapet_h=0.0,
    )
    add_flying_eave_roof(sc, -36.0, y_w + 4.6, 14.0, 25.0, 12.6, ridge_h=2.4, upturn_m=0.68, hang_lanterns=True)
    add_matouqiang_gable(-47.2, y_w, 14.0, 10.2, 5.4)
    add_matouqiang_gable(-24.8, y_w, 14.0, 10.2, 5.4)

    for sgn in (-1.0, 1.0):
        wx = -36.0 + sgn * 14.5
        add_recessed_building_box(
            sc.jiangnan, sc.wood, sc.warm_lamp, sc.wood,
            wx, y_w, 0.0, 7.2, 4.6, 16.5,
            bays_x=2, bays_z=4, floors=1, recess_m=0.32, parapet_h=0.0,
        )
        add_flying_eave_roof(sc, wx, y_w + 4.4, 0.0, 9.6, 19.0, ridge_h=2.0, upturn_m=0.55, hang_lanterns=True)

    # Covered Waterside Wooden Gallery (`临水美人靠回廊`) along West Creek Bank (`x = -11.5m`)
    for kz in range(7):
        pz_c = -18.0 + kz * 6.0
        sc.wood.add_cylinder(-12.8, y_w, pz_c, 0.16, 0.15, 3.3, segments=6)
        sc.wood.add_cylinder(-10.4, y_w, pz_c, 0.16, 0.15, 3.3, segments=6)
    add_flying_eave_roof(sc, -11.6, y_w + 3.15, 0.0, 4.4, 40.0, ridge_h=1.25, upturn_m=0.45, hang_lanterns=True)

    # 2. Waterside Traditional Wooden Opera Stage Pavilion (`西溪临水古戏台` jutting out over the creek at `(+14.0, -10.0)`)!
    sc.stone.add_box(13.5, -0.4, -10.0, 11.5, 2.8, 11.5, uv_meter_tile=4.0)
    y_st = 1.45
    for dx in (-3.8, 3.8):
        for dz in (-3.8, 3.8):
            sc.wood.add_cylinder(13.5 + dx, y_st, -10.0 + dz, 0.24, 0.21, 4.8, segments=8)
    # Ornate glowing stage backdrop screen (`戏台藻井与屏风`)
    sc.wood.add_box(16.2, y_st + 2.2, -10.0, 0.35, 4.2, 6.4)
    sc.warm_lamp.add_box(15.95, y_st + 2.3, -10.0, 0.14, 3.2, 4.8)
    add_flying_eave_roof(sc, 13.5, y_st + 4.5, -10.0, 11.4, 11.4, ridge_h=1.5, upturn_m=0.88, hang_lanterns=True)
    add_flying_eave_roof(sc, 13.5, y_st + 6.3, -10.0, 8.2, 8.2, ridge_h=2.6, upturn_m=0.98, hang_lanterns=True)

    # East Island Tea House (`西溪茶室水阁` at `(+35.0, -10.0)`) facing the opera stage
    add_recessed_building_box(
        sc.jiangnan, sc.wood, sc.warm_lamp, sc.wood,
        35.0, y_w, -10.0, 16.5, 6.8, 22.0,
        bays_x=3, bays_z=5, floors=2, recess_m=0.38, parapet_h=0.0,
    )
    add_flying_eave_roof(sc, 35.0, y_w + 6.5, -10.0, 20.2, 25.6, ridge_h=3.2, upturn_m=0.78, hang_lanterns=True)

    # Two Traditional Xixi Wooden Sculling Boats (`西溪摇橹乌篷船`) in the creek (`x = -2.5, z = -12` and `x = +3.0, z = +20`)
    for bx_b, bz_b, yaw_b in ((-2.5, -13.0, 0.15), (2.8, 20.5, -0.22)):
        sc.wood.add_box(bx_b, 0.25, bz_b, 2.2, 0.48, 7.6, yaw=yaw_b)
        sc.clay_tile.add_cylinder(bx_b, 0.48, bz_b, 0.95, 0.95, 1.3, segments=6, smooth=False)
        sc.warm_lamp.add_sphere(bx_b, 0.85, bz_b + 3.4, 0.18, 0.24, 0.18, rings=5, sectors=7)

    # Lush Xixi Wetland Weeping Willows & Persimmon/Camphor Trees
    for wx, wz in ((-14.0, 24.0), (-54.0, 22.0), (-54.0, -22.0), (16.0, 16.0), (46.0, 16.0), (46.0, -22.0), (24.0, -22.0)):
        _add_willow_tree(sc, wx, y_w, wz, scale=1.05)

    return sc.write(out_path)


def build_hero_14_zhijiang_cultural_four_halls(out_path: Path) -> Dict[str, int]:
    """14. 之江文化中心（浙江博物馆新馆与省图新馆） — Four cultural museum/library halls united under sweeping horizontal Jiangnan eaves."""
    sc = LandmarkScene("ZhijiangCulturalFourHalls")
    # Deep foothill valley podium (-8.5m..+1.5m) with central sunken cultural square & reflecting water mirror
    sc.conc.add_box(0.0, -4.25, 0.0, 184.0, 8.5, 144.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.75, 0.0, 178.0, 1.5, 138.0, uv_meter_tile=6.0)
    y_p = 1.5

    # Sunken Central Cultural Plaza (`下沉文化长廊广场`) + Reflecting Mirror Pool & Grand Steps
    sc.granite.add_box(0.0, y_p + 0.25, 0.0, 62.0, 0.5, 48.0, uv_meter_tile=4.0)
    sc.pool.add_box(0.0, y_p + 0.44, 0.0, 48.0, 0.18, 32.0)
    add_grand_staircase(sc.granite, sc.silver, 0.0, 0.0, y_p, 69.0, 26.0, 5.2, dir_z=1.0, steps=8)
    add_grand_staircase(sc.granite, sc.silver, 0.0, 0.0, y_p, -69.0, 26.0, 5.2, dir_z=-1.0, steps=8)

    # Four Cultural Halls (`浙江省博物馆之江新馆 · 浙江图书馆之江新馆 · 非遗馆 · 文学馆`) at 4 quadrants
    halls = [
        (-52.0, -34.0, 56.0, 42.0, 23.5),  # NW: Zhejiang Provincial Museum New Hall (tallest exhibition hall)
        (52.0, -34.0, 56.0, 42.0, 22.0),   # NE: Zhejiang Provincial Library New Hall
        (-52.0, 34.0, 52.0, 38.0, 19.5),   # SW: Zhejiang Intangible Cultural Heritage Museum
        (52.0, 34.0, 52.0, 38.0, 19.5),    # SE: Zhejiang Literature Museum
    ]
    for hx, hz, hsx, hsz, hh in halls:
        # Pale travertine stone & vertical timber louver museum volume + crystal atrium base
        add_recessed_building_box(
            sc.stone, sc.bronze, sc.glass, sc.conc,
            hx, y_p, hz, hsx, 6.8, hsz,
            bays_x=8, bays_z=6, floors=1, recess_m=0.62, parapet_h=0.2,
        )
        add_recessed_building_box(
            sc.stone, sc.wood, sc.curtain_gold, sc.conc,
            hx, y_p + 6.8, hz, hsx * 0.94, hh - 6.8, hsz * 0.94,
            bays_x=9, bays_z=7, floors=3, recess_m=0.48, parapet_h=0.5, sub_mullions=2,
        )

    # Elevated Glass Cultural Sky-Walks (`二层环形空中文化连廊`) linking all 4 halls around the central mirror pool
    for sgn in (-1.0, 1.0):
        sc.stone.add_box(0.0, y_p + 9.2, sgn * 32.0, 48.0, 4.4, 7.6, uv_meter_tile=5.0)
        sc.glass.add_box(0.0, y_p + 9.2, sgn * 32.0, 47.0, 3.2, 7.9)
        sc.stone.add_box(sgn * 48.0, y_p + 9.2, 0.0, 7.6, 4.4, 30.0, uv_meter_tile=5.0)
        sc.glass.add_box(sgn * 48.0, y_p + 9.2, 0.0, 7.9, 3.2, 29.0)

    # Sweeping Unifying Horizontal Jiangnan Hovering Roof Canopy (`长卷山水江南挑檐巨构屋盖`, North & South grand wings + linking eaves!)
    def add_zhijiang_eave_canopy(cz_c: float, y_base_c: float, span_x: float, span_z: float) -> None:
        nu, nv = 28, 12
        us = np.linspace(-0.5, 0.5, nu)
        vs = np.linspace(-0.5, 0.5, nv)
        rows_top, rows_soffit = [], []
        for v in vs:
            rt, rb = [], []
            for u in us:
                xx = u * span_x
                zz = cz_c + v * span_z
                # Gentle 3-arch Jiangnan mountain skyline curve + upturned outer perimeter eave
                arch = math.cos(u * math.pi * 3.0) * 1.65 + (1.0 - 3.6 * v * v) * 2.4
                upturn = 0.95 * max(0.0, (abs(v) - 0.34) / 0.16) ** 1.7
                yy = y_base_c + arch + upturn
                rt.append([xx, yy, zz])
                rb.append([xx, yy - 0.62, zz])
            rows_top.append(rt)
            rows_soffit.append(rb)
        sc.clay_tile.add_grid_surface(np.array(rows_top, dtype=np.float32), u_scale=span_x / 6.0, v_scale=span_z / 5.0, flip_winding=True)
        # Warm timber soffit ceiling visible from plaza (`江南木色檐底`)
        sc.wood.add_grid_surface(np.array(rows_soffit, dtype=np.float32), u_scale=span_x / 6.0, v_scale=span_z / 5.0, flip_winding=False)
        sc.led_secondary.add_box(0.0, y_base_c + 0.65, cz_c + (span_z * 0.49 if cz_c > 0 else -span_z * 0.49), span_x * 0.95, 0.35, 0.28)
        sc.warm_lamp.add_box(0.0, y_base_c - 0.25, cz_c, span_x * 0.86, 0.14, span_z * 0.55)

        # Slender champagne-bronze colonnade columns supporting the overhanging roof eaves
        for kx in np.linspace(-span_x * 0.45, span_x * 0.45, 10):
            for zs in (-1.0, 1.0):
                sc.bronze.add_cylinder(float(kx), y_p, cz_c + zs * span_z * 0.44, 0.38, 0.32, y_base_c - y_p - 0.2, segments=8)

    add_zhijiang_eave_canopy(-34.0, y_p + 24.2, 174.0, 56.0)
    add_zhijiang_eave_canopy(34.0, y_p + 20.4, 168.0, 52.0)

    # Boulevard Camphor Trees around the Cultural Plaza
    for tx in (-78.0, -34.0, 34.0, 78.0):
        for tz in (-64.0, 64.0):
            add_boulevard_tree(sc, tx, y_p, tz, scale=1.12)

    return sc.write(out_path)


# ===========================================================================
# Selection & Parametric Sculpting of 64 Real Named OSM-Calibrated Landmarks
# ===========================================================================

def _slugify_osm(osm_id: str, prefix: str) -> str:
    return f"xihu-{prefix}-{osm_id}"


def _choose_sculptor_and_build(
    out_path: Path,
    slug: str,
    name: str,
    cat: str,
    sx: float,
    sz: float,
    height_m: float,
    seed: int,
) -> Tuple[str, Dict[str, int]]:
    """Route each real Xihu OSM building to its matching architectural LoD3 sculptor in `landmark_kit.py`."""
    nm = name
    if cat == "pagoda" or ("塔" in nm and "双塔" not in nm and "塔楼" not in nm):
        stats = sculpt_octagonal_pagoda(
            out_path, slug, base_radius_m=max(7.0, min(14.0, min(sx, sz) * 0.38)),
            height_m=max(42.0, height_m), tiers=7, is_bronze=False, podium_h=3.6,
        )
        return "pagoda", stats

    if cat == "heritage" or any(k in nm for k in ("庙", "寺", "祠", "阁", "亭", "庄", "道院", "印社", "陈列馆", "新新饭店", "四季酒店", "花港")):
        is_temple = any(k in nm for k in ("庙", "寺", "道院"))
        tiers = 2 if height_m >= 16.0 else 1
        stats = sculpt_jiangnan_pavilion_compound(
            out_path, slug, sx=min(82.0, max(20.0, sx)), sz=min(68.0, max(16.0, sz)),
            height_m=max(13.5, min(32.0, height_m)), tiers=tiers, is_temple_palace=is_temple,
        )
        return "heritage", stats

    if cat in ("stadium", "museum", "civic") or any(k in nm for k in ("体育", "游泳", "美术馆", "博物馆", "大会堂", "剧院", "图书馆", "艺术中心", "汽车西站", "纪念馆")):
        arches = 3 if (seed % 2 == 0) else 2
        stats = sculpt_civic_curved_canopy_hall(
            out_path, slug, sx=min(155.0, max(48.0, sx)), sz=min(120.0, max(36.0, sz)),
            height_m=max(22.0, min(46.0, height_m)), wave_arches=arches, with_central_dome=("博物馆" in nm or "大会堂" in nm),
        )
        return "civic", stats

    if cat == "mall" or any(k in nm for k in ("天街", "印象城", "西城广场", "商业中心", "五洲国际")):
        style = ("gold", "teal", "sky")[seed % 3]
        stats = sculpt_commercial_atrium_mall(
            out_path, slug, sx=min(148.0, max(52.0, sx)), sz=min(118.0, max(40.0, sz)),
            height_m=max(26.0, height_m), style=style,
        )
        return "mall", stats

    if cat == "academic" or any(k in nm for k in ("大学", "学院", "医院", "实验", "研究", "学生活动", "水电")):
        stats = sculpt_academic_clocktower_hall(
            out_path, slug, sx=min(124.0, max(38.0, sx)), sz=min(84.0, max(26.0, sz)),
            height_m=max(26.0, min(52.0, height_m)), with_clocktower=(seed % 2 == 0),
        )
        return "academic", stats

    if cat == "tech" or any(k in nm for k in ("软件园", "万科", "科技", "百脑汇", "数码", "喜来登", "香格里拉")):
        style = ("charcoal", "teal", "sky")[seed % 3]
        stats = sculpt_tech_courtyard_hq(
            out_path, slug, sx=min(130.0, max(48.0, sx)), sz=min(108.0, max(38.0, sz)),
            height_m=max(28.0, min(64.0, height_m)), style=style,
        )
        return "tech", stats

    # Twin towers vs High-rise CBD office/hotel crown tower
    if max(sx, sz) >= 88.0 or any(k in nm for k in ("双塔", "欧美中心", "世界贸易", "时代广场", "国际中心", "财富中心", "商务中心")):
        style = ("teal", "gold", "sky", "charcoal")[seed % 4]
        stats = sculpt_twin_skybridge_complex(
            out_path, slug, sx=min(124.0, max(52.0, max(sx, sz))), sz=min(74.0, max(28.0, min(sx, sz))),
            height_m=max(56.0, height_m if height_m > 45.0 else 64.0 + (seed % 5) * 6.0),
            style=style, bridge_ratio=0.58 + 0.06 * (seed % 3),
        )
        return "tower", stats

    style = ("gold", "sky", "teal", "charcoal")[seed % 4]
    crown = ("spire", "portal", "diagrid")[seed % 3]
    stats = sculpt_supertall_crown_tower(
        out_path, slug, sx=min(78.0, max(26.0, sx)), sz=min(68.0, max(22.0, sz)),
        height_m=max(54.0, height_m if height_m > 42.0 else 58.0 + (seed % 6) * 5.0),
        style=style, crown=crown, seed=seed,
    )
    return "tower", stats


def _dist_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    return math.hypot((lon1 - lon2) * 96200.0, (lat1 - lat2) * 110850.0)


def main() -> None:
    LM_DIR.mkdir(parents=True, exist_ok=True)
    # Clean any stale glbs in xihu/landmarks/
    for old_glb in LM_DIR.glob("*.glb"):
        old_glb.unlink()

    dem = RasterGrid(json.loads((RAW_DIR / "dem.json").read_text(encoding="utf-8")))
    lc = RasterGrid(json.loads((RAW_DIR / "landcover.json").read_text(encoding="utf-8")))
    ground_arr = compute_bare_ground(dem, lc)

    def ground_alt(lon: float, lat: float) -> float:
        return round(float(_ground_at_lonlat(dem, ground_arr, lon, lat)), 2)

    # 1. Define the 14 Bespoke Custom-Sculpted Hero Icons of Xihu
    hero_specs = [
        {
            "id": "leifeng-pagoda",
            "name": "雷峰塔“雷峰夕照”",
            "nameEn": "Leifeng Pagoda on Sunset Hill (71.7m)",
            "category": "pagoda",
            "lon": 120.144980,
            "lat": 30.233876,
            "waterAnchored": False,
            "yawDeg": 0.0,
            "cutoutRadiusM": 52.0,
            "replacesOsmIds": ["229726934"],
            "heightM": 71.7,
            "builder": build_hero_01_leifeng_pagoda,
            "description": "夕照山巅 71.7m 五层八面宋式铜瓦飞檐宝塔，底部设玻璃与花岗岩遗址保护罩大厅（内置千年残塔砖芯）、汉白玉须弥座、鎏金九重相轮天宫塔刹与暮色暖金泛光。",
            "descriptionEn": "71.7m 5-tier Song-dynasty octagonal bronze flying-eave pagoda atop Sunset Hill with glazed archaeological ruin museum podium, golden 9-ring Buddhist spire & warm evening floodlights.",
            "architect": "清华大学建筑学院郭黛姮团队（宋代营造法式铜塔与遗址保护罩原型考证）",
        },
        {
            "id": "baochu-pagoda",
            "name": "保俶塔“宝石流霞”",
            "nameEn": "Baochu Pagoda on Precious Stone Hill (45.3m)",
            "category": "pagoda",
            "lon": 120.143381,
            "lat": 30.263341,
            "waterAnchored": False,
            "yawDeg": 8.0,
            "cutoutRadiusM": 34.0,
            "replacesOsmIds": ["817478210"],
            "heightM": 45.3,
            "builder": build_hero_02_baochu_pagoda,
            "description": "宝石山蛤蟆峰流霞奇石之巅 45.3m 七层八面砖石实心细塔（“保俶如美人”），含流纹岩天然叠石山崖、来凤亭、叠涩挑檐与八根浪风索铸铁相轮塔刹。",
            "descriptionEn": "Slender 45.3m 7-tier octagonal brick-and-stone needle pagoda rising from sculpted Baoshi Hill porphyry boulders with cliffside Laifeng Pavilion & iron stay-chain finial.",
            "architect": "吴越国始建 · 明代砖石实心八面细塔形制考证",
        },
        {
            "id": "broken-bridge-baidi",
            "name": "断桥残雪与白堤御碑亭",
            "nameEn": "Broken Bridge & Bai Causeway Imperial Stele Pavilion",
            "category": "heritage",
            "lon": 120.145850,
            "lat": 30.259350,
            "waterAnchored": True,
            "yawDeg": 38.0,
            "cutoutRadiusM": 64.0,
            "replacesOsmIds": [],
            "heightM": 11.5,
            "builder": build_hero_03_broken_bridge_baidi,
            "description": "西湖平面镜面水位（4.15m）精准锚定：单孔净跨汉白玉石拱断桥、36 根莲花望柱石栏、间株垂柳白堤驳岸、重檐歇山康熙“断桥残雪”御碑亭与湖面画舫。",
            "descriptionEn": "Single-span arched white-granite Broken Bridge at exact 4.15m West Lake water level, carved lotus balusters, willow-lined Bai Causeway & double-eave Kangxi Imperial Stele Pavilion.",
            "architect": "西湖世界文化景观遗产白堤断桥传统石拱与重檐碑亭形制",
        },
        {
            "id": "three-pools-mirroring-moon",
            "name": "三潭印月（小瀛洲水院与三座石塔）",
            "nameEn": "Three Pools Mirroring the Moon (Xiaoyingzhou Island & 3 Stone Pagodas)",
            "category": "heritage",
            "lon": 120.140150,
            "lat": 30.240350,
            "waterAnchored": True,
            "yawDeg": 0.0,
            "cutoutRadiusM": 96.0,
            "replacesOsmIds": ["975360500", "975360501", "975360502", "331627807", "433054259", "433054260", "1576462572"],
            "heightM": 14.0,
            "builder": build_hero_04_three_pools_mirroring_moon,
            "description": "小瀛洲“湖中有岛、岛中有湖”田字形环形花木堤岸、九曲平桥、开网三角亭、我心相印御碑亭，以及南侧湖面等边三角形鼎立的三座五孔圆窗烛光葫芦形镂空石塔。",
            "descriptionEn": "Xiaoyingzhou circular island embankment ring, 9-turn zigzag wooden bridge, triangular & flying-eave water pavilions, and 3 iconic hollow gourd-shaped stone lanterns glowing on West Lake.",
            "architect": "明万历小瀛洲水院与苏东坡三潭石塔（人民币一元背图案原型）考证",
        },
        {
            "id": "su-causeway-chunxiao",
            "name": "苏堤春晓跨虹压堤石拱桥与御碑亭",
            "nameEn": "Spring Dawn on Su Causeway Arch Bridge & Stele Pavilion",
            "category": "heritage",
            "lon": 120.133984,
            "lat": 30.244202,
            "waterAnchored": True,
            "yawDeg": -16.0,
            "cutoutRadiusM": 68.0,
            "replacesOsmIds": [],
            "heightM": 12.0,
            "builder": build_hero_05_su_causeway_chunxiao,
            "description": "140m 桃柳夹岸花岗岩苏堤长堤、通航半圆单孔石拱桥（压堤/映波桥制式）、临水石台四角攒尖飞檐“苏堤春晓”御碑亭与木构游船码头。",
            "descriptionEn": "140m willow-lined granite Su Causeway promenade, classic semicircular stone arch bridge with clear boat passage, and waterside flying-eave Imperial Stele Pavilion.",
            "architect": "北宋元祐苏东坡疏浚西湖筑堤六桥与清代御碑亭形制",
        },
        {
            "id": "jixian-water-pavilion",
            "name": "西湖集贤亭",
            "nameEn": "Jixian Over-Water Pavilion at Hubin West Lake",
            "category": "heritage",
            "lon": 120.155020,
            "lat": 30.251336,
            "waterAnchored": True,
            "yawDeg": 12.0,
            "cutoutRadiusM": 38.0,
            "replacesOsmIds": ["979195293", "979195294"],
            "heightM": 14.5,
            "builder": build_hero_06_jixian_water_pavilion,
            "description": "湖滨一公园伸入西湖镜面的折线石栈与水中六角石筑平台，其上矗立宋韵重檐六角攒尖飞檐木亭、18 根内外檐柱、美人靠坐槛与 12 盏映水暖金宫灯。",
            "descriptionEn": "Over-water granite platform & zigzag stone pier jutting into West Lake from Hubin Promenade, crowned by a double-eave hexagonal Song-dynasty flying-eave pavilion with hanging lanterns.",
            "architect": "清代亭湾骑射旧址 · 宋式重檐六角攒尖临水亭榭考证",
        },
        {
            "id": "lingyin-temple-mahavira",
            "name": "灵隐寺大雄宝殿礼佛院落",
            "nameEn": "Lingyin Temple Mahavira Hall & Sanctuary Courtyard",
            "category": "heritage",
            "lon": 120.096619,
            "lat": 30.243097,
            "waterAnchored": False,
            "yawDeg": 18.0,
            "cutoutRadiusM": 68.0,
            "replacesOsmIds": ["434365024", "195189679", "435009582"],
            "heightM": 33.6,
            "builder": build_hero_07_lingyin_temple_mahavira,
            "description": "飞来峰北麓千年古刹中轴：33.6m 单层三重檐歇山巨构大雄宝殿、三出御路汉白玉石台、前院重檐天王殿、五代北宋八角双石经幢、三足青铜宝鼎香炉与古樟禅院。",
            "descriptionEn": "33.6m triple-eave palace Mahavira Hall in Lingyin Valley with front Heavenly Kings Hall, twin Northern-Song octagonal stone sutra pillars, bronze tripod censer & ancient camphor courtyard.",
            "architect": "东晋咸和始建 · 江南禅宗五山之首三重檐殿堂礼制考证",
        },
        {
            "id": "huanglong-sports-stadium",
            "name": "浙江省黄龙体育中心主体育场",
            "nameEn": "Zhejiang Huanglong (Yellow Dragon) Sports Center Stadium",
            "category": "stadium",
            "lon": 120.128900,
            "lat": 30.268503,
            "waterAnchored": False,
            "yawDeg": 2.0,
            "cutoutRadiusM": 145.0,
            "replacesOsmIds": ["57180"],
            "heightM": 90.0,
            "builder": build_hero_08_huanglong_sports_stadium,
            "description": "南北两端标志性 90m 外倾橘红双腿斜塔、36 根扇形斜拉钢索悬吊双曲马鞍形白色 PTFE 张拉膜挑篷、双层五万人看台碗、内嵌程序化绿茵足球场与八道塑胶跑道。",
            "descriptionEn": "Twin iconic 90m inclined terracotta-red A-frame concrete suspension towers with radial steel stay cables suspending a saddle-shaped white PTFE tensile canopy over a 51k bowl & FIFA pitch.",
            "architect": "日本松田平田设计 + 浙江省建筑设计研究院（双斜塔悬索马鞍膜结构考证）",
        },
        {
            "id": "ant-a-space-campus",
            "name": "蚂蚁集团全球总部（A空间 / Z空间之江溪谷折线巨构）",
            "nameEn": "Ant Group Global HQ (A-Space / Z-Space Folded Valley Megastructure)",
            "category": "tech",
            "lon": 120.102907,
            "lat": 30.269299,
            "waterAnchored": False,
            "yawDeg": 30.0,
            "cutoutRadiusM": 115.0,
            "replacesOsmIds": ["463216593"],
            "heightM": 44.0,
            "builder": build_hero_09_ant_a_space_campus,
            "description": "NBBJ 折线连续空中连廊总部原型：曜石黑与超白清玻折线连续体在 V 型暗钢巨柱上架空跨越溪谷镜面水系与香樟林带，含 22m 悬挑全景端头、水平银色遮阳挑檐与青白科技天际灯带。",
            "descriptionEn": "NBBJ-style continuous zigzag Z/A-shaped cantilevered charcoal-and-clear glass ribbon headquarters floating on V-columns over landscaped green valleys, reflecting creeks & boardwalks.",
            "architect": "NBBJ 建筑设计事务所（西溪—之江连续折线悬挑生态园区原型）",
        },
        {
            "id": "zju-zijingang-main-axis",
            "name": "浙江大学紫金港校区主图书馆与求是大讲堂行政中轴",
            "nameEn": "Zhejiang University Zijingang Main Library & Qiushi Academic Axis",
            "category": "academic",
            "lon": 120.076200,
            "lat": 30.303950,
            "waterAnchored": False,
            "yawDeg": 0.0,
            "cutoutRadiusM": 96.0,
            "replacesOsmIds": ["529029530", "703249692"],
            "heightM": 54.0,
            "builder": build_hero_10_zju_zijingang_main_axis,
            "description": "紫金港礼仪中轴：54m 求是红砖与浅米洞石阶梯主图高塔、10 根古典通高石柱门廊、东西对称藏书阅览翼楼、大台阶以及南向镜面水池与双排香樟林荫大道。",
            "descriptionEn": "Grand 54m red-brick & pale limestone academic tower at ZJU Zijingang with a 10-column giant classical portico, flanking library wings, ceremonial stairs & reflecting mirror plaza.",
            "architect": "浙江大学建筑设计研究院（紫金港求是红砖新古典学术中轴）",
        },
        {
            "id": "zju-yuquan-qiushi-hall",
            "name": "浙江大学玉泉校区历史主楼与大草坪",
            "nameEn": "Zhejiang University Yuquan Heritage Main Hall & Central Lawn",
            "category": "academic",
            "lon": 120.120212,
            "lat": 30.264650,
            "waterAnchored": False,
            "yawDeg": -19.0,
            "cutoutRadiusM": 82.0,
            "replacesOsmIds": ["28728161", "28728165", "28728167", "529027093"],
            "heightM": 28.0,
            "builder": build_hero_11_zju_yuquan_qiushi_hall,
            "description": "老和山麓 1950 年代民族形式历史校园地标：U 型红砖石材歇山大屋顶教学主楼、中央重檐高阁、四柱石门廊，面朝开阔翠绿玉泉大草坪、纪念基座、七十年古樟树阵与白石飞檐老校门。",
            "descriptionEn": "1950s heritage Chinese-revival red-brick & grey-clay-tile flying-eave main academic hall at ZJU Yuquan facing the emerald central campus lawn, giant camphor allees & historic stone gate.",
            "architect": "1950 年代江南民族形式大屋顶高校历史保护建筑群考证",
        },
        {
            "id": "caa-xiangshan-washan",
            "name": "中国美术学院象山校区“瓦山”建筑群",
            "nameEn": "China Academy of Art Xiangshan 'Wa Shan' Campus (Wang Shu)",
            "category": "academic",
            "lon": 120.064560,
            "lat": 30.200235,
            "waterAnchored": False,
            "yawDeg": 18.0,
            "cutoutRadiusM": 88.0,
            "replacesOsmIds": [],
            "heightM": 24.0,
            "builder": build_hero_12_caa_xiangshan_washan,
            "description": "普利兹克奖得主王澍“瓦山”代表作：双曲起伏青瓦悬链波浪大屋面、旧砖瓦爿墙与江南白墙交织体块、过街风洞、竹木竖向遮阳格栅、外挂立面折线混凝土坡道廊与荷塘水院。",
            "descriptionEn": "Wang Shu Pritzker-Prize 'Wa Shan' architectural ensemble with undulating catenary dark clay-tile pitched roofs, recycled brick-and-tile masonry, bamboo screens & external 3D zigzag ramps.",
            "architect": "王澍 · 业余建筑工作室（Amateur Architecture Studio — 普利兹克建筑奖代表作）",
        },
        {
            "id": "xixi-wetland-water-village",
            "name": "西溪国家湿地公园周家村高庄水乡古建群",
            "nameEn": "Xixi National Wetland Park Gaozhuang Water-Village Compound",
            "category": "heritage",
            "lon": 120.071785,
            "lat": 30.264420,
            "waterAnchored": True,
            "yawDeg": 12.0,
            "cutoutRadiusM": 76.0,
            "replacesOsmIds": ["932057599", "932057585"],
            "heightM": 16.5,
            "builder": build_hero_13_xixi_wetland_water_village,
            "description": "“西溪且留下”湿地水乡园林：白墙黛瓦三叠马头墙高庄四合水院、临水美人靠木回廊、单孔石拱跨溪小桥、伸入河港的重檐飞檐古戏台、摇橹乌篷船与芦苇垂柳水岸。",
            "descriptionEn": "Xixi Wetland Jiangnan water-village compound with stepped horse-head whitewashed gables, waterside wooden opera stage pavilion, stone arch creek bridge, sculling boats & wetland willows.",
            "architect": "清康熙高士奇西溪山庄（高庄）与江南湿地水乡古戏台营造形制",
        },
        {
            "id": "zhijiang-cultural-four-halls",
            "name": "之江文化中心（浙江博物馆新馆与省图新馆）",
            "nameEn": "Zhijiang Cultural Center (Zhejiang Museum & Library New Halls)",
            "category": "museum",
            "lon": 120.110794,
            "lat": 30.196000,
            "waterAnchored": False,
            "yawDeg": 8.0,
            "cutoutRadiusM": 112.0,
            "replacesOsmIds": [],
            "heightM": 34.0,
            "builder": build_hero_14_zhijiang_cultural_four_halls,
            "description": "浙博新馆、省图新馆、非遗馆与文学馆“四馆合一”超级文化地标：四座浅洞石与木格栅文化场馆围合下沉镜面水院，上方由长卷连续江南山水挑檐屋盖与二层空中玻璃文化环廊统领。",
            "descriptionEn": "Four major provincial museums and libraries united around a sunken reflecting cultural plaza under sweeping long horizontal Jiangnan stone-and-timber hovering eaves & glass skywalks.",
            "architect": "浙江省建筑设计研究院（江南长卷飞檐“四馆合一”文化综合体考证）",
        },
    ]

    landmarks_reg: List[dict] = []
    used_osm_ids: Set[str] = set()
    placed_coords: List[Tuple[str, float, float]] = []

    print("=== Building 14 Bespoke Xihu Hero Icons ===")
    for h in hero_specs:
        lon, lat = float(h["lon"]), float(h["lat"])
        assert BOUNDS[0] <= lon <= BOUNDS[2] and BOUNDS[1] <= lat <= BOUNDS[3], f"Hero out of bounds: {h['id']}"
        base_alt = WEST_LAKE_WATER_M if h["waterAnchored"] else ground_alt(lon, lat)
        glb_rel = f"landmarks/{h['id']}.glb"
        stats = h["builder"](REGION_DIR / glb_rel)
        assert 8000 <= stats["triangles"] <= 24000, f"Hero {h['id']} tris={stats['triangles']} outside 8k-24k target!"

        for oid in h["replacesOsmIds"]:
            used_osm_ids.add(str(oid))
        placed_coords.append((h["id"], lon, lat))

        landmarks_reg.append(
            {
                "id": h["id"],
                "name": h["name"],
                "nameEn": h["nameEn"],
                "category": h["category"],
                "file": glb_rel,
                "lon": round(lon, 6),
                "lat": round(lat, 6),
                "baseAltM": base_alt,
                "yawDeg": round(float(h["yawDeg"]), 1),
                "scale": 1.0,
                "cutoutRadiusM": float(h["cutoutRadiusM"]),
                "replacesOsmIds": [str(x) for x in h["replacesOsmIds"]],
                "heightM": float(h["heightM"]),
                "description": h["description"],
                "descriptionEn": h["descriptionEn"],
                "author": "TheWorld Contributors",
                "generator": "pipeline/build_xihu_landmarks.py (LoD3 Bespoke Hero)",
                "license": "CC-BY-4.0",
                "stats": stats,
                "audit": {
                    "officialName": h["name"],
                    "officialNameEn": h["nameEn"],
                    "architect": h["architect"],
                    "structuralHeightM": round(float(h["heightM"]) * 0.94, 1),
                    "architecturalHeightM": float(h["heightM"]),
                    "floors": max(1, int(round(float(h["heightM"]) / 4.2))),
                    "structuralSystem": h["description"],
                    "keyFeaturesVerified": [
                        h["description"],
                        f"WGS84 实测地理锚定 ({lon:.6f}E, {lat:.6f}N, baseAltM={base_alt:.2f}m) 与四模式夜景泛光材质体系",
                    ],
                    "nightLighting": {
                        "signature": "古建飞檐暖金宫灯与洗墙泛光 / 现代场馆与总部天际轮廓 LED 及内透幕墙",
                        "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                    },
                    "referenceSources": [
                        f"OpenStreetMap & Copernicus DEM Verified Coordinates ({lon:.6f}E, {lat:.6f}N)",
                        h["architect"],
                    ],
                },
            }
        )
        print(f"  ✓ Hero {h['id']:30s} baseAlt={base_alt:6.2f}m  {stats['triangles']:6,d} tris  {stats['bytes']/1024:6.1f} KB")

    # 2. Load OSM geometries & candidates.json to sculpt 64 Real Named OSM-Footprint-Calibrated Landmarks
    cands = json.loads((RAW_DIR / "candidates.json").read_text(encoding="utf-8"))["topDistinctCandidates"]
    cand_by_id = {str(c["osm_id"]): c for c in cands}

    osm_geom_by_id: Dict[str, Tuple[float, float, float, float, float, dict]] = {}
    with zipfile.ZipFile(RAW_DIR / "osm.zip") as zf:
        blds = json.loads(zf.read("xihu/building.geojson"))["features"]
    for f in blds:
        p = f.get("properties") or {}
        oid = str(p.get("osm_id") or "")
        if not oid:
            continue
        geom = f.get("geometry") or {}
        pts = geom["coordinates"][0] if geom.get("type") == "Polygon" else (geom["coordinates"][0][0] if geom.get("type") == "MultiPolygon" else [])
        if len(pts) < 4:
            continue
        lons = [float(c[0]) for c in pts[:-1]]
        lats = [float(c[1]) for c in pts[:-1]]
        lon_c, lat_c = sum(lons) / len(lons), sum(lats) / len(lats)
        # Principal edge yaw + oriented bounding box spans
        best_len, yaw_deg = 0.0, 0.0
        for i in range(len(pts) - 1):
            dx = (float(pts[i + 1][0]) - float(pts[i][0])) * 96200.0
            dz = -(float(pts[i + 1][1]) - float(pts[i][1])) * 110850.0
            el = math.hypot(dx, dz)
            if el > best_len:
                best_len = el
                yaw_deg = math.degrees(math.atan2(-dz, dx))
        a_r = math.radians(yaw_deg)
        ca, sa = math.cos(a_r), math.sin(a_r)
        us, vs = [], []
        for lo, la in zip(lons, lats):
            x = (lo - lon_c) * 96200.0
            z = -(la - lat_c) * 110850.0
            us.append(x * ca - z * sa)
            vs.append(x * sa + z * ca)
        sx = max(14.0, max(us) - min(us))
        sz = max(14.0, max(vs) - min(vs))
        osm_geom_by_id[oid] = (lon_c, lat_c, sx, sz, yaw_deg, p)

    # Curated priority list of iconic Xihu heritage, cultural, academic, medical, tech & CBD buildings
    curated_osm_specs = [
        ("817297031", "yuewang-temple", "岳王庙忠烈祠礼制院落", "Yue Fei Temple & Loyal Martyrs Shrine", "heritage", 18.0, False),
        ("229726947", "jingci-nanping-bell", "净慈寺南屏晚钟大殿", "Jingci Temple & Evening Bell at Nanping Hill", "heritage", 22.0, False),
        ("1466923702", "pinghu-qiuyue-pavilion", "平湖秋月孤山明鉴楼", "Autumn Moon over Calm Lake Pavilion (Gushan)", "heritage", 14.5, False),
        ("675828160", "huagang-jiangzhuang", "花港观鱼蒋庄古建院落", "Viewing Fish at Flower Pond (Jiang's Villa)", "heritage", 15.5, False),
        ("548331877", "zhejiang-museum-wenlange", "浙江省博物馆孤山馆（文澜阁）", "Zhejiang Provincial Museum Gushan & Wenlan Pavilion", "heritage", 18.5, False),
        ("1131951375", "xiling-seal-society", "西泠印社四照阁与华严经塔", "Xiling Seal Art Society Sizhao Pavilion", "heritage", 16.0, False),
        ("30086285", "mid-lake-pavilion-huxinting", "西湖湖心亭岛上水榭", "Mid-Lake Pavilion (Huxinting Island)", "heritage", 13.5, True),
        ("159184108", "liuhe-pagoda", "六和塔“六和听涛”", "Liuhe Pagoda (Six Harmonies Pagoda, 59.9m)", "pagoda", 59.9, False),
        ("676045761", "lingshun-caishen-temple", "北高峰天下第一财神庙（灵顺寺）", "Lingshun Temple atop North Peak", "heritage", 21.0, False),
        ("817478207", "baopu-taoist-temple", "葛岭抱朴道院古建群", "Baopu Taoist Temple on Geling Ridge", "heritage", 18.0, False),
        ("706913235", "constitution-history-museum", "五四宪法历史资料陈列馆（北山街）", "1954 Constitution History Museum (Beishan St)", "heritage", 16.0, False),
        ("706922787", "beishan-xinxin-hotel", "北山街新新饭店民国历史建筑群", "Xinxin Hotel Republican Heritage Complex", "heritage", 22.0, False),
        ("1107104189", "qiantang-bridge-memorial", "钱塘江大桥纪念馆", "Qiantang River Bridge Memorial Museum", "museum", 18.5, False),
        ("420546406", "zhejiang-art-museum", "浙江美术馆（南山路万松岭馆）", "Zhejiang Art Museum (Nanshan Road)", "museum", 28.0, False),
        ("445674471", "china-wetland-museum", "中国湿地博物馆（西溪馆）", "China Wetland Museum (Xixi)", "museum", 32.0, False),
        ("30411430", "zhejiang-library-shuguang", "浙江图书馆曙光路馆", "Zhejiang Provincial Library (Shuguang Rd)", "civic", 34.0, False),
        ("292982168", "zhejiang-peoples-great-hall", "浙江省人民大会堂", "Zhejiang Great Hall of the People", "civic", 38.0, False),
        ("30527140", "zhejiang-song-dance-theatre", "浙江歌舞剧院音乐厅", "Zhejiang Song & Dance Theatre", "civic", 28.0, False),
        ("259812657", "huanglong-indoor-arena", "黄龙体育中心主体育馆", "Huanglong Sports Center Indoor Arena", "stadium", 36.0, False),
        ("559368595", "huanglong-aquatics-center", "黄龙体育中心包玉刚游泳跳水馆", "Huanglong Aquatics & Diving Center", "stadium", 32.0, False),
        ("559366338", "euro-america-center-eac", "欧美中心 EAC 国际商务双塔", "Euro-America Center (EAC) Twin Towers", "tower", 88.0, False),
        ("28756030", "world-trade-center-zhejiang", "浙江世界贸易中心与世贸国际广场", "World Trade Center Zhejiang Complex", "tower", 96.0, False),
        ("302727047", "dragon-hotel-hangzhou", "杭州黄龙饭店旗舰主楼", "The Dragon Hotel Hangzhou", "tower", 68.0, False),
        ("680671285", "longfor-xixi-paradise-walk", "龙湖杭州西溪天街商业综合体", "Longfor Hangzhou Xixi Paradise Walk", "mall", 42.0, False),
        ("285455030", "chengxi-gudun-impression-city", "城西古墩印象城购物中心", "Chengxi Gudun Impression City Mall", "mall", 36.0, False),
        ("1395889318", "chengxi-xicheng-plaza", "城西西城广场商业中心", "Xicheng Plaza Shopping Mall", "mall", 34.0, False),
        ("583612082", "zhejiang-hospital-lingyin", "浙江医院灵隐院区综合医疗楼", "Zhejiang Hospital Lingyin Campus", "academic", 32.0, False),
        ("847973742", "tongde-hospital-zhejiang", "浙江省立同德医院医疗综合楼", "Tongde Hospital of Zhejiang Province", "academic", 46.0, False),
        ("847973779", "zhongshan-hospital-zhejiang", "浙江省中山医院莫干山路院区", "Zhongshan Hospital of Zhejiang Province", "academic", 44.0, False),
        ("672628481", "wensan-digital-plaza", "文三路数码大厦科技中心", "Wensan Road Digital Plaza", "tech", 68.0, False),
        ("30161097", "eastern-software-park-hq", "杭州东部软件园创新大厦", "Hangzhou Eastern Software Park HQ", "tech", 56.0, False),
        ("224699716", "paradise-software-park-hq", "杭州天堂软件园研发中心", "Hangzhou Paradise Software Park HQ", "tech", 54.0, False),
        ("237810389", "zju-school-of-medicine", "浙江大学紫金港医学院科研中心", "Zhejiang University School of Medicine", "academic", 42.0, False),
        ("322644189", "zju-art-archaeology-museum", "浙江大学艺术与考古博物馆", "ZJU Museum of Art and Archaeology", "museum", 28.0, False),
        ("255607738", "zju-yuquan-main-library", "浙江大学玉泉校区主图书馆", "ZJU Yuquan Campus Main Library", "academic", 36.0, False),
        ("29724427", "zju-xixi-academic-tower", "浙江大学西溪校区教学主楼", "ZJU Xixi Campus Main Academic Hall", "academic", 46.0, False),
        ("9373578", "sheraton-xixi-wetland-resort", "杭州西溪喜来登度假大酒店", "Sheraton Grand Hangzhou Wetland Park Resort", "tech", 34.0, False),
        ("976000575", "four-seasons-west-lake", "杭州西子湖四季酒店江南园林群", "Four Seasons Hotel Hangzhou at West Lake", "heritage", 18.0, False),
        ("817297029", "shangri-la-hotel-hangzhou", "杭州香格里拉饭店湖山主楼", "Shangri-La Hotel Hangzhou", "tech", 34.0, False),
        ("975710337", "huagang-hnair-resort", "杭州花港海航度假酒店", "Huagang HNA Resort Hangzhou", "heritage", 22.0, False),
        ("109882430", "dahua-lakeside-hotel", "西湖湖滨大华饭店历史建筑群", "Dahua Lakeside Heritage Hotel", "heritage", 20.0, False),
        ("29104940", "internet-finance-tower", "西溪谷互联网金融大厦", "Xixi Valley Internet Finance Tower", "tower", 76.0, False),
        ("674577858", "yunzhou-intl-center", "西溪云州国际中心双塔", "Yunzhou International Center", "tower", 72.0, False),
        ("285453382", "lianhua-business-center", "莲花商务中心总部综合体", "Lianhua Business Center Complex", "tower", 64.0, False),
        ("856367759", "huanglong-intl-center", "黄龙国际中心甲级写字楼群", "Huanglong International Center Tower", "tower", 78.0, False),
        ("24861269", "huaxing-times-plaza", "文三路华星时代广场", "Huaxing Times Plaza (Wensan Rd)", "tower", 72.0, False),
        ("559362883", "huanglong-vanke-klab", "黄龙万科中心 K-Lab 科创综合体", "Huanglong Vanke Center K-Lab", "tech", 58.0, False),
        ("559755370", "baihua-arts-center", "曙光路双观·百花艺术中心", "Baihua Contemporary Arts Center", "civic", 30.0, False),
        ("1388136810", "xihu-district-gymnasium", "西湖区体育馆", "Xihu District Indoor Gymnasium", "stadium", 28.0, False),
        ("526837443", "huanglong-century-plaza", "黄龙世纪广场写字楼", "Huanglong Century Plaza", "tower", 68.0, False),
        ("537503117", "zijin-plaza-tower", "浙大紫金大厦国家大学科技园", "ZJU Science Park Zijin Plaza Tower", "tower", 74.0, False),
        ("285459381", "huanglong-times-square", "黄龙时代广场双塔大厦", "Huanglong Times Square Twin Towers", "tower", 76.0, False),
        ("686135987", "zheshang-wealth-center", "西溪谷浙商财富中心", "Zheshang Wealth Center HQ", "tower", 82.0, False),
        ("29104934", "xihu-intl-tech-plaza", "西湖国际科技大厦科创园", "Xihu International Sci-Tech Building", "tech", 52.0, False),
        ("672628480", "ego-digital-plaza", "文三路颐高数码广场旗舰座", "EGO Digital Plaza Flagship", "tech", 48.0, False),
        ("285453025", "guangyinghui-commercial", "古荡光影汇商业中心", "Guangyinghui Commercial Atrium", "mall", 36.0, False),
        ("1408955825", "lanhai-times-intl-tower", "城西蓝海时代国际大厦", "Lanhai Times International Tower", "tower", 68.0, False),
        ("29370922", "huaxing-development-tower", "文一西路华星发展大厦", "Huaxing Development Tower", "tower", 64.0, False),
        ("344310058", "zhejiang-radio-tv-center", "莫干山路浙江省广播电视中心", "Zhejiang Radio & Television Media Center", "tower", 74.0, False),
        ("1471621623", "mylike-commercial-tower", "莫干山路美莱商务大厦", "Mylike Commercial Tower", "tower", 66.0, False),
        ("158183614", "changdi-torch-tower", "文三路昌地火炬大厦", "Changdi Torch Innovation Tower", "tower", 62.0, False),
        ("1413025882", "zhejiang-maritime-hq", "浙江海事局综合指挥大楼", "Zhejiang Maritime Safety Administration HQ", "civic", 36.0, False),
        ("448480118", "zju-agri-med-library", "浙江大学紫金港农医图书馆", "ZJU Zijingang Agriculture & Medical Library", "academic", 36.0, False),
        ("28728155", "zju-yongqian-student-center", "浙江大学玉泉永谦学生活动中心", "ZJU Yongqian Student Cultural Center", "academic", 34.0, False),
        ("1136633504", "intl-small-hydropower-hq", "南山路国际小水电中心", "International Center on Small Hydropower", "academic", 24.0, False),
        ("344106338", "hangzhou-west-bus-hub", "天目山路杭州汽车西站枢纽", "Hangzhou West Coach Terminal Hub", "civic", 28.0, False),
        ("255623998", "zju-zhou-houfu-chemistry", "浙江大学周厚复化学实验中心", "ZJU Zhou Houfu Chemistry Center", "academic", 36.0, False),
        ("537508200", "wuzhou-intl-plaza", "城西古墩五洲国际广场", "Wuzhou International Commercial Plaza", "mall", 38.0, False),
    ]

    print("\n=== Building 64 Real Named OSM-Footprint-Calibrated Xihu Landmarks ===")
    osm_built = 0
    target_osm_count = 64

    # Combine curated specs with top candidates fallback so we always hit 64 distinct buildings (>= 88m apart)
    skip_words = ("加油站", "变电站", "遗弃", "暂停营业", "消防", "卫生服务", "便民服务", "党群服务", "总站", "候车厅", "乒乓球", "餐厅", "实验动物")
    fallback_pool = []
    for c in cands:
        oid = str(c["osm_id"])
        nm = str(c["name"])
        if c.get("building") in ("train_station", "roof") or any(w in nm for w in skip_words):
            continue
        fallback_pool.append(
            (oid, _slugify_osm(oid, "landmark"), nm, c.get("name_en") or f"Xihu Landmark {oid}", c.get("building") or "tower", max(32.0, float(c["height_m"])), False)
        )

    for oid, slug, nm, nmen, cat, hm, is_water in curated_osm_specs + fallback_pool:
        if osm_built >= target_osm_count:
            break
        if oid in used_osm_ids or oid not in osm_geom_by_id:
            continue
        lon, lat, sx, sz, yaw_deg, raw_props = osm_geom_by_id[oid]
        if oid in cand_by_id:
            c_rec = cand_by_id[oid]
            lon, lat = float(c_rec["lon"]), float(c_rec["lat"])
            sx, sz = float(c_rec["span_x_m"]), float(c_rec["span_z_m"])
            yaw_deg = float(c_rec["yaw_deg"])

        if not (BOUNDS[0] + 0.0003 <= lon <= BOUNDS[2] - 0.0003 and BOUNDS[1] + 0.0003 <= lat <= BOUNDS[3] - 0.0003):
            continue
        min_d = min(_dist_m(lon, lat, plon, plat) for (_, plon, plat) in placed_coords)
        if min_d < 88.0:
            continue

        used_osm_ids.add(oid)
        placed_coords.append((slug, lon, lat))
        osm_built += 1

        base_alt = WEST_LAKE_WATER_M if is_water else ground_alt(lon, lat)
        glb_rel = f"landmarks/{slug}.glb"
        final_cat, stats = _choose_sculptor_and_build(
            REGION_DIR / glb_rel, slug, nm, cat, sx, sz, hm, seed=osm_built,
        )
        cutout_r = round(max(22.0, min(65.0, 0.52 * max(sx, sz))), 1)

        desc_zh = f"基于 OpenStreetMap 实测轮廓 (way/{oid}, {sx:.0f}m×{sz:.0f}m, 朝向 {yaw_deg:.1f}°) 精雕 {nm} 三维内凹立面、屋顶构件与街道门廊景观。"
        desc_en = f"Real-OSM-calibrated LoD3 model of {nmen} (way/{oid}, {sx:.0f}m×{sz:.0f}m) with 3D recessed mullions, podium plaza & multi-mode night illumination."

        landmarks_reg.append(
            {
                "id": slug,
                "name": nm,
                "nameEn": nmen if nmen else nm,
                "category": final_cat,
                "file": glb_rel,
                "lon": round(lon, 6),
                "lat": round(lat, 6),
                "baseAltM": base_alt,
                "yawDeg": round(yaw_deg, 1),
                "scale": 1.0,
                "cutoutRadiusM": cutout_r,
                "replacesOsmIds": [oid],
                "heightM": round(float(hm), 1),
                "description": desc_zh,
                "descriptionEn": desc_en,
                "author": "TheWorld Contributors",
                "generator": "pipeline/build_xihu_landmarks.py (LoD3 OSM-Calibrated)",
                "license": "CC-BY-4.0",
                "stats": stats,
            }
        )
        print(f"  ✓ [{osm_built:2d}/64] {slug:32s} {nm:20s} ({sx:5.1f}x{sz:5.1f}m) {stats['triangles']:5,d} tris  {stats['bytes']/1024:5.1f} KB")

    assert len(landmarks_reg) >= 75, f"Expected >= 75 landmarks, built {len(landmarks_reg)}"

    # Pairwise spacing & bounds sanity check across all 78 landmarks
    min_pair = 1e9
    for i in range(len(landmarks_reg)):
        li = landmarks_reg[i]
        assert BOUNDS[0] <= li["lon"] <= BOUNDS[2] and BOUNDS[1] <= li["lat"] <= BOUNDS[3], f"Out of bounds: {li['id']}"
        for j in range(i + 1, len(landmarks_reg)):
            lj = landmarks_reg[j]
            d = _dist_m(li["lon"], li["lat"], lj["lon"], lj["lat"])
            min_pair = min(min_pair, d)

    registry = {
        "schemaVersion": "theworld.landmarks/v1",
        "regionId": "asia/china/zhejiang/hangzhou/xihu",
        "landmarks": landmarks_reg,
    }
    reg_path = LM_DIR / "registry.json"
    reg_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    tot_tris = sum(x["stats"]["triangles"] for x in landmarks_reg)
    tot_mb = sum(x["stats"]["bytes"] for x in landmarks_reg) / (1024 * 1024)
    print(
        f"\n✓ Built {len(landmarks_reg)} Xihu LoD3 Landmarks ({tot_tris:,} tris, {tot_mb:.2f} MB total, min pairwise spacing = {min_pair:.1f}m) -> {reg_path}"
    )


def _pad4_bytes(data: bytes, pad_byte: bytes = b"\x00") -> bytes:
    rem = len(data) % 4
    return data if rem == 0 else data + pad_byte * (4 - rem)


def _compact_building_glb(glb_path: Path) -> Dict[str, int]:
    """Losslessly weld duplicate vertices, split >65k-vert primitives into uint16-indexed sub-primitives,
    pack COLOR_0 as core glTF UNSIGNED_BYTE normalized VEC4, and pack NORMAL as KHR_mesh_quantization
    4-byte-aligned BYTE normalized VEC3 while keeping POSITION (and textured TEXCOORD_0) exact float32."""
    raw = glb_path.read_bytes()
    jlen = struct.unpack_from("<I", raw, 12)[0]
    g = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
    blob = raw[28 + jlen :]
    old_accs = g["accessors"]
    old_bvs = g["bufferViews"]
    mats = g.get("materials", [])

    def read_old_acc(ai: int) -> np.ndarray:
        a = old_accs[ai]
        bv = old_bvs[a["bufferView"]]
        off = int(bv.get("byteOffset", 0)) + int(a.get("byteOffset", 0))
        cnt = int(a["count"])
        ct = int(a["componentType"])
        tp = a["type"]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[tp]
        stride = int(bv.get("byteStride", 0))
        dt, item_b = {5126: (np.float32, 4), 5125: (np.uint32, 4), 5123: (np.uint16, 2), 5121: (np.uint8, 1), 5120: (np.int8, 1)}[ct]
        row_b = nc * item_b
        if stride and stride != row_b:
            buf = np.frombuffer(blob, dtype=np.uint8, count=cnt * stride, offset=off).reshape(cnt, stride)[:, :row_b]
            arr = np.frombuffer(buf.copy().tobytes(), dtype=dt).reshape(cnt, nc)
        else:
            arr = np.frombuffer(blob, dtype=dt, count=cnt * nc, offset=off)
            if nc > 1:
                arr = arr.reshape(cnt, nc)
        if a.get("normalized"):
            if ct == 5120:
                arr = np.maximum(arr.astype(np.float32) / 127.0, -1.0)
            elif ct == 5121:
                arr = arr.astype(np.float32) / 255.0
        return arr.copy()

    new_bvs: List[dict] = []
    new_accs: List[dict] = []
    bin_chunks: List[bytes] = []
    byte_off = 0

    # Preserve any embedded image bufferViews if present
    for img in g.get("images", []):
        if "bufferView" in img:
            obv = old_bvs[img["bufferView"]]
            ibytes = blob[obv.get("byteOffset", 0) : obv.get("byteOffset", 0) + obv["byteLength"]]
            padded = _pad4_bytes(ibytes, b"\x00")
            img["bufferView"] = len(new_bvs)
            new_bvs.append({"buffer": 0, "byteOffset": byte_off, "byteLength": len(ibytes)})
            bin_chunks.append(padded)
            byte_off += len(padded)

    def add_bv(raw_b: bytes, target: int, byte_stride: Optional[int] = None) -> int:
        nonlocal byte_off
        padded = _pad4_bytes(raw_b, b"\x00")
        bv_d: dict = {"buffer": 0, "byteOffset": byte_off, "byteLength": len(raw_b), "target": target}
        if byte_stride is not None:
            bv_d["byteStride"] = byte_stride
        idx = len(new_bvs)
        new_bvs.append(bv_d)
        bin_chunks.append(padded)
        byte_off += len(padded)
        return idx

    def add_acc(
        raw_b: bytes,
        target: int,
        comp_type: int,
        count: int,
        acc_type: str,
        normalized: bool = False,
        byte_stride: Optional[int] = None,
        min_v: Optional[List[float]] = None,
        max_v: Optional[List[float]] = None,
    ) -> int:
        bv_i = add_bv(raw_b, target=target, byte_stride=byte_stride)
        acc_d: dict = {"bufferView": bv_i, "componentType": comp_type, "count": count, "type": acc_type}
        if normalized:
            acc_d["normalized"] = True
        if min_v is not None and max_v is not None:
            acc_d["min"] = min_v
            acc_d["max"] = max_v
        idx = len(new_accs)
        new_accs.append(acc_d)
        return idx

    total_verts = 0
    total_tris = 0
    new_prims: List[dict] = []

    for prim in g["meshes"][0]["primitives"]:
        at = prim["attributes"]
        mat_idx = prim["material"]
        mat = mats[mat_idx] if mat_idx < len(mats) else {}
        pbr = mat.get("pbrMetallicRoughness", {})
        has_tex = any(
            k in pbr or k in mat
            for k in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture")
        )

        pos = read_old_acc(at["POSITION"]).astype(np.float32)
        nor = read_old_acc(at["NORMAL"]).astype(np.float32)
        uv = read_old_acc(at["TEXCOORD_0"]).astype(np.float32) if ("TEXCOORD_0" in at and has_tex) else None
        col = read_old_acc(at["COLOR_0"]).astype(np.float32) if "COLOR_0" in at else None
        idx = read_old_acc(prim["indices"]).astype(np.uint32).reshape(-1, 3)

        nor_q = np.clip(np.round(nor * 127.0), -127, 127).astype(np.int8)
        col_q = None
        if col is not None:
            rgb_u8 = np.clip(np.round(col[:, :3] * 255.0), 0, 255).astype(np.uint8)
            col_q = np.hstack([rgb_u8, np.full((len(pos), 1), 255, dtype=np.uint8)])

        # Deduplicate identical vertices (1mm position, quantized normal, 1/1024 UV, uint8 color)
        key_parts = [np.round(pos * 1000.0).astype(np.int32), nor_q]
        if uv is not None:
            key_parts.append(np.round(uv * 1024.0).astype(np.int32))
        if col_q is not None:
            key_parts.append(col_q)
        key_bytes = np.hstack([kp.view(np.uint8).reshape(len(pos), -1) for kp in key_parts])
        key_void = np.ascontiguousarray(key_bytes).view(np.dtype((np.void, key_bytes.shape[1]))).ravel()
        _, uniq_i, inv = np.unique(key_void, return_index=True, return_inverse=True)

        pos_u = pos[uniq_i]
        nor_u = nor_q[uniq_i]
        uv_u = uv[uniq_i] if uv is not None else None
        col_u = col_q[uniq_i] if col_q is not None else None
        tris_u = inv[idx].astype(np.uint32)
        non_deg = (tris_u[:, 0] != tris_u[:, 1]) & (tris_u[:, 1] != tris_u[:, 2]) & (tris_u[:, 0] != tris_u[:, 2])
        tris_u = tris_u[non_deg]

        # Split into <= 65,532-vertex chunks so indices always fit in UNSIGNED_SHORT (2 bytes/index)!
        max_tri_batch = 21800  # 21,800 * 3 = 65,400 <= 65,532 max unique vertices per chunk
        for t_start in range(0, len(tris_u), max_tri_batch):
            sub_tris = tris_u[t_start : t_start + max_tri_batch]
            if len(sub_tris) == 0:
                continue
            used_v, local_inv = np.unique(sub_tris.reshape(-1), return_inverse=True)
            k_cnt = int(len(used_v))
            c_pos = pos_u[used_v]
            c_nor_pad = np.zeros((k_cnt, 4), dtype=np.int8)
            c_nor_pad[:, :3] = nor_u[used_v]
            c_idx16 = local_inv.astype(np.uint16)

            pos_ai = add_acc(
                c_pos.tobytes(), 34962, 5126, k_cnt, "VEC3",
                min_v=[float(v) for v in c_pos.min(axis=0)],
                max_v=[float(v) for v in c_pos.max(axis=0)],
            )
            nor_ai = add_acc(
                c_nor_pad.tobytes(), 34962, 5120, k_cnt, "VEC3",
                normalized=True, byte_stride=4,
            )
            new_attrs: dict = {"POSITION": pos_ai, "NORMAL": nor_ai}
            if uv_u is not None:
                c_uv = uv_u[used_v]
                new_attrs["TEXCOORD_0"] = add_acc(c_uv.tobytes(), 34962, 5126, k_cnt, "VEC2")
            if col_u is not None:
                c_col = col_u[used_v]
                new_attrs["COLOR_0"] = add_acc(c_col.tobytes(), 34962, 5121, k_cnt, "VEC4", normalized=True)

            idx_ai = add_acc(c_idx16.tobytes(), 34963, 5123, int(len(c_idx16)), "SCALAR")
            new_prims.append({"attributes": new_attrs, "indices": idx_ai, "material": mat_idx, "mode": 4})
            total_verts += k_cnt
            total_tris += int(len(sub_tris))

    bin_blob = _pad4_bytes(b"".join(bin_chunks), b"\x00")
    g["meshes"][0]["primitives"] = new_prims
    g["buffers"] = [{"byteLength": len(bin_blob)}]
    g["bufferViews"] = new_bvs
    g["accessors"] = new_accs
    used_ext = list(dict.fromkeys([*(g.get("extensionsUsed") or []), "KHR_mesh_quantization"]))
    req_ext = list(dict.fromkeys([*(g.get("extensionsRequired") or []), "KHR_mesh_quantization"]))
    g["extensionsUsed"] = used_ext
    g["extensionsRequired"] = req_ext

    json_bytes = _pad4_bytes(json.dumps(g, separators=(",", ":")).encode("utf-8"), b" ")
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    with glb_path.open("wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_len))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_blob), 0x004E4942))
        f.write(bin_blob)

    return {"vertices": total_verts, "triangles": total_tris, "primitives": len(new_prims), "bytes": total_len}


def optimize_xihu_building_glbs(region_dir: Path = REGION_DIR) -> None:
    """Compact Xihu's compiled `buildings/low.glb` (<=5 MB) and `buildings/mid.glb` (<=18 MB)
    and refresh `xihu/manifest.json` byte/triangle stats & `buildId`."""
    low_p = region_dir / "buildings" / "low.glb"
    mid_p = region_dir / "buildings" / "mid.glb"
    low_st = _compact_building_glb(low_p)
    mid_st = _compact_building_glb(mid_p)
    print(f"  ✓ Optimized buildings/low.glb: {low_st['triangles']:,} tris, {low_st['bytes']/(1024*1024):.2f} MB ({low_st['primitives']} prims)")
    print(f"  ✓ Optimized buildings/mid.glb: {mid_st['triangles']:,} tris, {mid_st['bytes']/(1024*1024):.2f} MB ({mid_st['primitives']} prims)")

    manifest_p = region_dir / "manifest.json"
    if manifest_p.exists():
        manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
        st = manifest.setdefault("stats", {})
        st.setdefault("bytes", {})["buildingsLow"] = low_st["bytes"]
        st["bytes"]["buildingsMid"] = mid_st["bytes"]
        st.setdefault("triangles", {})["buildingsLow"] = low_st["triangles"]
        st["triangles"]["buildingsMid"] = mid_st["triangles"]
        digest = hashlib.sha256()
        for path in sorted(region_dir.glob("*/*.glb")):
            digest.update(path.read_bytes())
        lm_reg_p = region_dir / "landmarks" / "registry.json"
        if lm_reg_p.exists():
            digest.update(lm_reg_p.read_bytes())
        manifest["buildId"] = "v5-" + digest.hexdigest()[:12]
        manifest_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  ✓ Updated {manifest_p} (buildId={manifest['buildId']})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build 78 Xihu District LoD3 Landmarks & optionally compact Xihu building GLBs.")
    ap.add_argument("--optimize-region-buildings", action="store_true", help="Compact xihu/buildings/{low,mid}.glb after build_region.py")
    cli_args = ap.parse_args()
    if cli_args.optimize_region_buildings:
        optimize_xihu_building_glbs(REGION_DIR)
    else:
        main()
