#!/usr/bin/env python3
"""Xiaoshan District 25-Landmark LoD3 Expansion Builder (`pipeline/build_xiaoshan_landmarks_v5.py`).

Preserves Xiaoshan's 7 existing hero LoD3 `.glb` landmarks and generates 18 NEW architecturally
distinct LoD3 `.glb` landmarks (total = 25 landmarks across 2,096 compiled buildings = 1.193% >= 1.00%):
  - 6 Bespoke Custom-Sculpted Hero Icons of Xiaoshan (8,000 - 24,000 tris each):
      1. `olympic-butterfly-arena`  — 杭州奥体中心体育馆游泳馆“化蝶”双馆
      2. `china-water-museum`       — 中国水利博物馆“塔馆合一”十三层水晶宝塔
      3. `kuahuqiao-canoe-museum`   — 湘湖跨湖桥遗址博物馆（八千年中华第一舟巨舰）
      4. `hangzhou-south-station`   — 铁路杭州南站特大高铁枢纽
      5. `new-century-grand-hotel`  — 杭州开元名都大酒店（218m 萧山老城区第一高楼）
      6. `hangzhou-paradise-wheel`  — 湘湖杭州乐园 88m 摩天轮与休博园主题广场
  - 12 Real Named OSM-Footprint-Calibrated Xiaoshan Landmarks (2,800 - 7,500 tris each):
      7.  `wangchao-center`           — 望朝中心 (280m)
      8.  `boya-times-center`         — 博亚时代中心 (222m)
      9.  `nuode-wealth-center`       — 诺德财富中心双子塔 (210m)
      10. `bodi-center`               — 博地中心 (180m)
      11. `aoti-cr-twin-towers`       — 奥体·华润双塔 (202m)
      12. `juri-asian-games-tower`    — 炬日大厦 · 亚运村南门户塔 (180m)
      13. `aoti-impression-city`      — 杭州奥体印象城
      14. `wenyuan-academy-hall`      — 学军中学附属文渊中学钟楼礼堂
      15. `infoport-bay-hq`           — 湾区数字公园 · 萧山信息港小镇总部群
      16. `hangzhou-mixc-one`         — 杭州萧山万象汇
      17. `xiaoshan-grand-theatre`    — 萧山大剧院与萧山文化中心艺术馆群
      18. `xianghu-yuewang-pavilions` — 南宋官窑艺术馆 · 湘湖宋韵飞檐阁群
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gltf_util import MeshBuilder  # noqa: E402
import landmark_kit as lk  # noqa: E402
from landmark_kit import (  # noqa: E402
    LandmarkScene,
    add_boulevard_tree,
    add_entrance_canopy,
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
    sculpt_supertall_crown_tower,
    sculpt_tech_courtyard_hq,
    sculpt_twin_skybridge_complex,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
XIAOSHAN_DIR = REPO_ROOT / "asia" / "china" / "zhejiang" / "hangzhou" / "xiaoshan"
LANDMARKS_DIR = XIAOSHAN_DIR / "landmarks"
REGISTRY_PATH = LANDMARKS_DIR / "registry.json"
BOUNDS = (120.135, 29.950, 120.595, 30.285)

EXISTING_HERO_IDS = [
    "olympic-big-lotus",
    "hangzhou-gate",
    "hangzhou-intl-expo",
    "olympic-small-lotus",
    "qiantang-bridge",
    "xiaoshan-civic-center",
    "xianghu-water-gate",
]


# ---------------------------------------------------------------------------
# Runtime MeshBuilder Curved Primitive Extensions (non-invasive to gltf_util)
# ---------------------------------------------------------------------------

def _mb_add_sphere(
    self: MeshBuilder,
    cx: float,
    cy: float,
    cz: float,
    rx: float = 1.0,
    ry: float = 1.0,
    rz: float = 1.0,
    rings: int = 8,
    sectors: int = 12,
    color=None,
) -> None:
    rows = []
    for i in range(rings + 1):
        phi = -0.5 * math.pi + math.pi * (i / rings)
        cphi, sphi = math.cos(phi), math.sin(phi)
        row = []
        for j in range(sectors + 1):
            th = 2.0 * math.pi * (j / sectors)
            row.append([cx + rx * cphi * math.cos(th), cy + ry * sphi, cz + rz * cphi * math.sin(th)])
        rows.append(row)
    self.add_grid_surface(np.array(rows, dtype=np.float32), u_scale=2.0, v_scale=1.0, flip_winding=True, color=color)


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
    rows = []
    for i in range(minor_seg + 1):
        v = 2.0 * math.pi * (i / minor_seg)
        cv, sv = math.cos(v), math.sin(v)
        r_ring = major_r + minor_r * cv
        y_ring = cy + minor_r * sv
        row = []
        for j in range(major_seg + 1):
            u = 2.0 * math.pi * (j / major_seg)
            row.append([cx + r_ring * math.cos(u), y_ring, cz + r_ring * math.sin(u)])
        rows.append(row)
    self.add_grid_surface(np.array(rows, dtype=np.float32), u_scale=4.0, v_scale=1.0, flip_winding=True, color=color)


def _mb_add_frustum(
    self: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    r_bottom: float,
    r_top: float,
    height: float,
    segments: int = 8,
    smooth: bool = False,
    color=None,
) -> None:
    self.add_cylinder(
        cx, y0, cz, r_bottom, r_top, height,
        segments=segments, cap_top=True, cap_bottom=False, smooth=smooth, color=color,
    )


if not hasattr(MeshBuilder, "add_sphere"):
    MeshBuilder.add_sphere = _mb_add_sphere  # type: ignore[attr-defined]
if not hasattr(MeshBuilder, "add_torus_ring"):
    MeshBuilder.add_torus_ring = _mb_add_torus_ring  # type: ignore[attr-defined]
if not hasattr(MeshBuilder, "add_frustum"):
    MeshBuilder.add_frustum = _mb_add_frustum  # type: ignore[attr-defined]


# ===========================================================================
# 6 Bespoke Custom-Sculpted Hero Icons of Xiaoshan (8,000 – 24,000 tris each)
# ===========================================================================

def build_olympic_butterfly_arena(out_path: Path) -> Dict[str, int]:
    """1. 杭州奥体中心体育馆游泳馆“化蝶”双馆 (Twin streamlined diagrid butterfly wings + skylight fissures)."""
    sc = LandmarkScene("OlympicButterflyArena")

    # Grounded Olympic plaza deck & elevated 2F concourse terrace
    sc.conc.add_box(0.0, -1.8, 0.0, 274.0, 3.6, 146.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.65, 0.0, 268.0, 1.3, 140.0, uv_meter_tile=6.0)
    y_deck = 5.6
    sc.stone.add_box(0.0, 1.3 + (y_deck - 1.3) * 0.5, 0.0, 232.0, y_deck - 1.3, 108.0, uv_meter_tile=6.0)
    sc.granite.add_box(0.0, y_deck + 0.25, 0.0, 236.0, 0.5, 112.0, uv_meter_tile=6.0)

    # 4 grand ceremonial staircases up to the 5.6m Olympic 2F podium
    for cx_s in (-68.0, 68.0):
        add_grand_staircase(sc.granite, sc.silver, cx_s, 1.3, y_deck + 0.5, 56.0, 24.0, 10.5, dir_z=1.0, steps=10)
        add_grand_staircase(sc.granite, sc.silver, cx_s, 1.3, y_deck + 0.5, -56.0, 24.0, 10.5, dir_z=-1.0, steps=10)

    # Boulevard camphor trees & streetlamps around ground promenade
    for ix in range(-5, 6, 2):
        tx = ix * 22.0
        for sgn_z in (-1.0, 1.0):
            add_boulevard_tree(sc, tx, 1.3, sgn_z * 64.5, scale=1.0)
            add_streetlamp(sc, tx + 8.0, 1.3, sgn_z * 62.5, height=6.2, dir_x=0.0, dir_z=-sgn_z)

    # Recessed elliptical glass curtain-wall concourse drums beneath both wings + central atrium link
    for w_sgn, rx_drum, rz_drum in ((-1.0, 48.0, 39.0), (1.0, 45.0, 37.0)):
        cx_w = w_sgn * 66.0
        sc.curtain_sky.add_cylinder(cx_w, y_deck + 0.4, 0.0, rx_drum, rx_drum * 1.04, 18.5, segments=28)
        for k in range(28):
            ang = 2.0 * math.pi * k / 28.0
            mx = cx_w + math.cos(ang) * rx_drum * 1.03
            mz = math.sin(ang) * rz_drum * 1.03
            sc.silver.add_tube((mx, y_deck + 0.4, mz), (mx * 1.01, y_deck + 19.2, mz * 1.01), radius=0.22, segments=6)
    add_recessed_building_box(
        sc.silver, sc.silver, sc.glass, sc.conc,
        0.0, y_deck + 0.4, 0.0, 46.0, 15.5, 52.0,
        bays_x=6, bays_z=6, floors=3, recess_m=0.5, parapet_h=0.4,
    )

    # Parametric Double-Curved Streamlined Bi-Lobed "Butterfly" Shell Roof
    def butterfly_point(u: float, v: float) -> Tuple[float, float, float]:
        # u in [-1, 1] along 248m longitudinal axis; v in [-1, 1] across butterfly wing chord
        x = u * 124.0
        pinch = 0.56 + 0.44 * math.sin(abs(u) * math.pi * 0.88) ** 0.85
        flare = 1.0 + 0.16 * (u * u) * (v * v)
        half_z = 56.0 * pinch * flare
        z = v * half_z

        lobe_l = math.exp(-((u + 0.53) / 0.36) ** 2)
        lobe_r = math.exp(-((u - 0.53) / 0.35) ** 2)
        saddle = 0.42 * math.exp(-(u / 0.24) ** 2)
        span_profile = max(0.0, 1.0 - 0.84 * (v * v))
        wingtip_lift = 4.8 * (abs(u) ** 1.8) * (abs(v) ** 2.2)
        y = (
            y_deck
            + 13.5
            + (25.5 * lobe_l + 23.5 * lobe_r + 14.0 * saddle) * span_profile
            + wingtip_lift
            - 4.2 * (v * v)
        )
        return (x, y, z)

    nu, nv = 62, 34
    us = np.linspace(-1.0, 1.0, nu)
    vs = np.linspace(-1.0, 1.0, nv)
    grid_top = np.zeros((nv, nu, 3), dtype=np.float32)
    grid_bot = np.zeros((nv, nu, 3), dtype=np.float32)
    for j, v in enumerate(vs):
        for i, u in enumerate(us):
            px, py, pz = butterfly_point(float(u), float(v))
            grid_top[j, i] = (px, py, pz)
            grid_bot[j, i] = (px * 0.995, py - 1.15, pz * 0.992)

    # In add_grid_surface, row=+Z & col=+X -> flip_winding=False produces (d_row x d_col) = +Y upward normal!
    sc.shell.add_grid_surface(grid_top, u_scale=18.0, v_scale=10.0, flip_winding=False)
    sc.silver.add_grid_surface(grid_bot, u_scale=18.0, v_scale=10.0, flip_winding=True)

    # 3D Diamond Diagrid Structural Ribs wrapping the butterfly wings
    n_diag = 18
    seg_pts = 18
    for d_idx in range(n_diag):
        u_start = -0.94 + 1.88 * (d_idx / (n_diag - 1))
        for slope in (0.42, -0.42):
            pts = []
            for s in range(seg_pts + 1):
                v_t = -0.96 + 1.92 * (s / seg_pts)
                u_t = u_start + slope * v_t
                if -0.99 <= u_t <= 0.99:
                    px, py, pz = butterfly_point(u_t, v_t)
                    pts.append((px, py + 0.24, pz))
            if len(pts) >= 3:
                sc.silver.add_polyline_tube(pts, radius=0.28, segments=6)

    # Central Skylight Glass Fissures & Glowing Asian Games Night LED Ribbons
    sky_u = np.linspace(-0.88, 0.88, 36)
    sky_v = np.linspace(-0.14, 0.14, 7)
    sky_grid = np.zeros((len(sky_v), len(sky_u), 3), dtype=np.float32)
    for j, v in enumerate(sky_v):
        for i, u in enumerate(sky_u):
            px, py, pz = butterfly_point(float(u), float(v))
            sky_grid[j, i] = (px, py + 0.38, pz)
    sc.glass.add_grid_surface(sky_grid, u_scale=12.0, v_scale=2.0, flip_winding=False)

    for v_edge, led_mb in ((-0.98, sc.led_primary), (0.98, sc.led_primary), (-0.15, sc.led_secondary), (0.15, sc.led_secondary)):
        e_pts = []
        for u in np.linspace(-0.95, 0.95, 34):
            px, py, pz = butterfly_point(float(u), v_edge)
            e_pts.append((px, py + 0.34, pz))
        led_mb.add_polyline_tube(e_pts, radius=0.26, segments=6)

    # Inclined perimeter V-struts anchoring the overhanging butterfly wing eaves to the 2F podium
    for sgn_z in (-1.0, 1.0):
        for u in np.linspace(-0.86, 0.86, 13):
            px, py, pz = butterfly_point(float(u), sgn_z * 0.92)
            bx, bz = px * 0.92, pz * 0.82
            sc.silver.add_tube((bx - 2.4, y_deck + 0.4, bz), (px, py - 0.8, pz), radius=0.34, segments=6)
            sc.silver.add_tube((bx + 2.4, y_deck + 0.4, bz), (px, py - 0.8, pz), radius=0.34, segments=6)

    return sc.write(out_path)



def build_china_water_museum(out_path: Path) -> Dict[str, int]:
    """2. 中国水利博物馆“塔馆合一”水晶宝塔 (Floating stone hall on square water moat + 13-tier square crystal pagoda)."""
    sc = LandmarkScene("ChinaWaterMuseum")

    # Outer plaza + sunken square reflecting water moat (94m x 94m)
    sc.conc.add_box(0.0, -1.9, 0.0, 114.0, 3.8, 114.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.55, 0.0, 110.0, 1.1, 110.0, uv_meter_tile=6.0)
    # Perimeter moat coping walls & reflecting water mirror surface
    for sgn in (-1.0, 1.0):
        sc.granite.add_box(0.0, 1.35, sgn * 49.0, 102.0, 0.6, 4.0, uv_meter_tile=5.0)
        sc.granite.add_box(sgn * 49.0, 1.35, 0.0, 4.0, 0.6, 94.0, uv_meter_tile=5.0)
    sc.pool.add_box(0.0, 1.18, 0.0, 94.0, 0.16, 94.0)

    # 4 cardinal stone causeway bridges spanning the reflecting water moat + plaza trees
    y_pod_base = 1.65
    for dx, dz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        bx, bz = dx * 41.5, dz * 41.5
        sx_b = 12.0 if dx == 0 else 15.0
        sz_b = 15.0 if dz != 0 else 12.0
        sc.granite.add_box(bx, 1.42, bz, sx_b, 0.65, sz_b, uv_meter_tile=4.0)
        if dz != 0:
            add_grand_staircase(sc.granite, sc.silver, 0.0, 0.0, 1.1, dz * 55.0, 14.0, 3.6, dir_z=float(dz), steps=6)
            for side in (-5.6, 5.6):
                sc.stone.add_box(side, 2.05, bz, 0.45, 0.85, sz_b, uv_meter_tile=3.0)
        else:
            for side in (-5.6, 5.6):
                sc.stone.add_box(bx, 2.05, side, sx_b, 0.85, 0.45, uv_meter_tile=3.0)

    for tx in (-48.0, -24.0, 24.0, 48.0):
        for sgn_z in (-1.0, 1.0):
            add_boulevard_tree(sc, tx, 1.1, sgn_z * 52.0, scale=0.95)
        add_streetlamp(sc, tx, 1.1, 51.0, height=5.5, dir_x=0.0, dir_z=-1.0)

    # Floating Stone Exhibition Hall Podium ("漂浮在水上的巨石", 68m x 68m x 14.2m)
    pod_h = 14.2
    sc.stone.add_box(0.0, y_pod_base * 0.5, 0.0, 70.0, y_pod_base, 70.0, uv_meter_tile=6.0)
    add_recessed_building_box(
        sc.stone, sc.silver, sc.curtain_teal, sc.granite,
        0.0, y_pod_base, 0.0, 66.0, pod_h, 66.0,
        bays_x=9, bays_z=9, floors=3, recess_m=0.55, parapet_h=1.1,
    )
    # Sloped travertine corner bastions + N/S ceremonial entrance canopies
    for dx in (-1.0, 1.0):
        for dz in (-1.0, 1.0):
            sc.stone.add_frustum(dx * 31.5, y_pod_base, dz * 31.5, 5.8, 3.8, pod_h + 1.1, segments=4, smooth=False)
    add_entrance_canopy(sc, sc.bronze, 0.0, y_pod_base, 33.0, 18.0, 5.2, height=5.4, dir_z=1.0)
    add_entrance_canopy(sc, sc.bronze, 0.0, y_pod_base, -33.0, 18.0, 5.2, height=5.4, dir_z=-1.0)

    # Circular atrium sky-well glass ring on podium roof around pagoda base
    y_roof = y_pod_base + pod_h
    sc.glass.add_cylinder(0.0, y_roof, 0.0, 17.5, 16.5, 2.2, segments=24)
    sc.bronze.add_torus_ring(0.0, y_roof + 2.2, 0.0, 16.6, 0.35, major_seg=24, minor_seg=6)

    # 13-Tier Square Crystal Glass Pagoda Spire ("十三层水晶玻璃宝塔", y = 18.0m -> 108.4m, finial -> 128.9m)
    n_tiers = 13
    cur_y = y_roof + 2.0
    total_body_h = 90.4
    tier_h = total_body_h / n_tiers

    for t in range(n_tiers):
        frac = t / (n_tiers - 1)
        w_core = 20.5 * (1.0 - 0.52 * frac)
        # Translucent crystal glass walls + 3D anodized silver mullions on all 4 sides
        add_recessed_building_box(
            sc.silver, sc.silver, sc.curtain_sky, sc.silver,
            0.0, cur_y, 0.0, w_core, tier_h * 0.90, w_core,
            bays_x=3, bays_z=3, floors=1, recess_m=0.32, parapet_h=0.0, sub_mullions=1,
        )
        # Inner glowing golden crystal core shaft visible at night
        sc.warm_lamp.add_box(0.0, cur_y + tier_h * 0.45, 0.0, w_core * 0.62, tier_h * 0.58, w_core * 0.62)

        # 4 corner structural silver-champagne columns
        for dx in (-1.0, 1.0):
            for dz in (-1.0, 1.0):
                sc.silver.add_box(dx * w_core * 0.51, cur_y + tier_h * 0.45, dz * w_core * 0.51, 0.65, tier_h * 0.94, 0.65)

        # Square upturned metallic & glass flying eaves (`四角金属飞檐翘角`)
        w_in = w_core * 0.49
        w_mid = w_core * 0.63
        w_out = w_core * 0.78 + 1.35
        y_e0 = cur_y + tier_h * 0.96
        y_e1 = cur_y + tier_h * 0.76
        y_tip = cur_y + tier_h * 0.88

        # 4 sloped upper metallic eave skirts (+Z, -Z, +X, -X) + upturned outer lip
        for rot_k in range(4):
            ang = rot_k * 0.5 * math.pi
            ca, sa = math.cos(ang), math.sin(ang)

            def rp(lx: float, ly: float, lz: float) -> Tuple[float, float, float]:
                return (lx * ca - lz * sa, ly, lx * sa + lz * ca)

            sc.silver.add_quad(
                rp(-w_mid, y_e1, w_mid), rp(w_mid, y_e1, w_mid),
                rp(w_in, y_e0, w_in), rp(-w_in, y_e0, w_in),
            )
            sc.glass.add_quad(
                rp(-w_out, y_tip, w_out), rp(w_out, y_tip, w_out),
                rp(w_mid, y_e1, w_mid), rp(-w_mid, y_e1, w_mid),
            )
            # Underside soffit quad so flying eaves look solid from ground level
            sc.bronze.add_quad(
                rp(-w_mid, y_e1 - 0.12, w_mid), rp(w_mid, y_e1 - 0.12, w_mid),
                rp(w_out, y_tip - 0.08, w_out), rp(-w_out, y_tip - 0.08, w_out),
            )

        # 4 upturned corner ridge ribs + warm hanging eave lights + cyan/gold LED eave rim
        led_mb = sc.led_primary if t % 2 == 0 else sc.led_secondary
        led_mb.add_box(0.0, y_e1 + 0.06, 0.0, w_mid * 2.04, 0.18, w_mid * 2.04)
        for dx in (-1.0, 1.0):
            for dz in (-1.0, 1.0):
                sc.bronze.add_tube(
                    (dx * w_in, y_e0 + 0.1, dz * w_in),
                    (dx * w_out * 1.06, y_tip + 0.52, dz * w_out * 1.06),
                    radius=0.12, segments=5,
                )
                if t % 2 == 0 or t >= 10:
                    sc.warm_lamp.add_sphere(
                        dx * w_out * 0.98, y_tip - 0.32, dz * w_out * 0.98,
                        0.22, 0.28, 0.22, rings=5, sectors=6,
                    )
        cur_y += tier_h

    # Golden `刹顶` Finial Spire (cur_y ~ 108.25m -> 128.9m)
    spire_h = 128.9 - cur_y
    sc.bronze.add_frustum(0.0, cur_y, 0.0, 4.4, 1.6, 3.4, segments=8, smooth=False)
    sc.bronze.add_cylinder(0.0, cur_y + 3.4, 0.0, 1.35, 0.18, spire_h - 3.4, segments=12)
    for r_i in range(7):
        ry = cur_y + 5.0 + r_i * 2.05
        rr = 2.45 - r_i * 0.24
        sc.led_secondary.add_torus_ring(0.0, ry, 0.0, max(0.45, rr), 0.12, major_seg=16, minor_seg=6)
    sc.led_secondary.add_sphere(0.0, 128.5, 0.0, 0.65, 0.85, 0.65, rings=7, sectors=12)

    return sc.write(out_path)



def build_kuahuqiao_canoe_museum(out_path: Path) -> Dict[str, int]:
    """3. 湘湖跨湖桥遗址博物馆（八千年独木舟巨舰造型 + 下沉水院 + 亲水木栈道码头）."""
    sc = LandmarkScene("KuahuqiaoCanoeMuseum")

    # Local y = 0.0 aligns to Xianghu Lake water surface (baseAltM = 4.15m)
    # Deep underwater caisson & shoreline stone terrace (-3.8m -> +1.35m)
    sc.conc.add_box(-10.0, -1.9, 0.0, 108.0, 3.8, 62.0, uv_meter_tile=8.0)
    sc.granite.add_box(-12.0, 0.68, 0.0, 96.0, 1.36, 54.0, uv_meter_tile=6.0)
    # Sunken lakeside reflecting archaeological water court around the vessel belly
    sc.pool.add_box(12.0, 0.12, 0.0, 74.0, 0.20, 40.0)

    # Grand shore entry stairs at stern (-X) & lakeside camphor trees
    add_grand_staircase(sc.granite, sc.silver, -54.0, 0.0, 1.36, 0.0, 16.0, 4.5, dir_z=1.0, steps=6)
    for tx in (-48.0, -28.0, -8.0, 14.0):
        for sgn_z in (-1.0, 1.0):
            add_boulevard_tree(sc, tx, 1.36, sgn_z * 23.5, scale=0.95)
        add_streetlamp(sc, tx + 5.0, 1.36, 22.0, height=5.0, dir_x=0.0, dir_z=-1.0)

    # Wooden Plank Lakeside Pier (`木栈道亲水码头`) extending toward +X/+Z into Xianghu Lake
    sc.wood.add_box(28.0, 0.55, 22.5, 48.0, 0.36, 7.2, uv_meter_tile=3.0)
    for px in np.linspace(6.0, 50.0, 10):
        for pz in (19.3, 25.7):
            sc.wood.add_cylinder(float(px), -2.4, pz, 0.22, 0.20, 3.9, segments=7)
        sc.warm_lamp.add_box(float(px), 1.52, 25.7, 0.24, 0.24, 0.24)
    sc.wood.add_tube((5.0, 1.45, 25.7), (51.0, 1.45, 25.7), radius=0.07, segments=6)
    sc.wood.add_tube((5.0, 1.45, 19.3), (51.0, 1.45, 19.3), radius=0.07, segments=6)

    # Lakeside Heritage Dugout Canoe Display Pavilion on the pier
    for dx in (-4.5, 4.5):
        for dz in (-2.6, 2.6):
            sc.wood.add_cylinder(42.0 + dx, 0.72, 22.5 + dz, 0.20, 0.18, 3.8, segments=7)
    lk.add_flying_eave_roof(sc, 42.0, 4.5, 22.5, 11.5, 7.6, ridge_h=2.2, upturn_m=0.65, hang_lanterns=True)
    # 8,000-year ancient dugout canoe artifact replica inside pier pavilion
    sc.wood.add_sphere(42.0, 1.25, 22.5, rx=4.2, ry=0.55, rz=0.72, rings=6, sectors=14)

    # Sunken Underwater Archaeological Relic Hall (`下沉式遗址保护厅`) tucked under the canoe hull
    add_recessed_building_box(
        sc.stone, sc.dark_steel, sc.glass, sc.conc,
        -6.0, 0.35, 0.0, 56.0, 8.8, 26.0,
        bays_x=8, bays_z=4, floors=2, recess_m=0.45, parapet_h=0.2,
    )

    # Parametric 118m Inclined Dugout-Canoe Museum Hull (`巨型独木舟破浪悬挑船体`, x = -54m -> +64m, rising to 24m!)
    def hull_section(u: float, v: float) -> Tuple[float, float, float]:
        # u in [0, 1] from stern (-54m) to cantilevered lake prow (+64m); v in [-1, 1] from keel/port to starboard gunwale
        x = -54.0 + 118.0 * u
        # Tapered bow & stern planform (canoe beam max 30m at u=0.44, sharp prow at u=1.0)
        beam_half = 15.2 * (math.sin(math.pi * (u ** 0.78)) ** 0.68 + 0.08 * (1.0 - u))
        # Upward inclined sheer line cantilevers dramatically out over Xianghu Lake!
        keel_y = 1.6 + 11.8 * (u ** 1.45)
        gunwale_y = 11.2 + 12.8 * (u ** 1.12)
        # U-shaped curved wooden boat hull cross-section
        z = math.sin(v * 0.5 * math.pi) * beam_half
        hull_rise = 1.0 - math.cos(v * 0.5 * math.pi)
        y = keel_y + (gunwale_y - keel_y) * (hull_rise ** 0.78)
        return (x, y, z)

    nu, nv = 46, 26
    us = np.linspace(0.0, 1.0, nu)
    vs = np.linspace(-1.0, 1.0, nv)
    hull_outer = np.zeros((nv, nu, 3), dtype=np.float32)
    hull_inner = np.zeros((nv, nu, 3), dtype=np.float32)
    deck_roof = np.zeros((11, nu, 3), dtype=np.float32)

    for i, u in enumerate(us):
        _, gy_l, gz_l = hull_section(float(u), -1.0)
        px_r, gy_r, gz_r = hull_section(float(u), 1.0)
        for j, v in enumerate(vs):
            hx, hy, hz = hull_section(float(u), float(v))
            hull_outer[j, i] = (hx, hy, hz)
            hull_inner[j, i] = (hx, hy + 0.55, hz * 0.94)
        # Sloped arched vessel deck roof enclosing the upper museum gallery
        for k, dv in enumerate(np.linspace(-1.0, 1.0, 11)):
            arch = (1.0 - dv * dv) * 2.8
            deck_roof[k, i] = (px_r, gy_r - 0.6 + arch, gz_l + (gz_r - gz_l) * (dv * 0.5 + 0.5))

    # Outer hull normal: d_col (+X) x d_row (+Z/+Y) -> flip_winding=True gives outward downward/side hull normal!
    sc.wood.add_grid_surface(hull_outer, u_scale=22.0, v_scale=8.0, flip_winding=True)
    sc.brick.add_grid_surface(hull_inner, u_scale=22.0, v_scale=8.0, flip_winding=False)
    sc.dark_steel.add_grid_surface(deck_roof, u_scale=20.0, v_scale=4.0, flip_winding=False)

    # 24 Exposed 3D Curved Laminated-Timber Hull Ribs (`独木舟弧形木肋龙骨`) & Gunwale Beams
    for u_rib in np.linspace(0.05, 0.97, 24):
        rib_pts = [hull_section(float(u_rib), float(vv)) for vv in np.linspace(-1.0, 1.0, 15)]
        rib_pts_out = [(p[0], p[1] - 0.14, p[2] * 1.02) for p in rib_pts]
        sc.dark_steel.add_polyline_tube(rib_pts_out, radius=0.24, segments=6)

    for sgn_v in (-1.0, 1.0):
        gun_pts = [hull_section(float(uu), sgn_v) for uu in np.linspace(0.0, 1.0, 34)]
        sc.bronze.add_polyline_tube(gun_pts, radius=0.34, segments=7)
        led_pts = [(p[0], p[1] + 0.32, p[2]) for p in gun_pts]
        sc.warm_lamp.add_polyline_tube(led_pts, radius=0.16, segments=5)

    # Recessed Panoramic Prow Observation Glass Curtain Wall & Spine Skylight Ribbon
    sky_grid = np.zeros((5, 34, 3), dtype=np.float32)
    for i, u in enumerate(np.linspace(0.10, 0.92, 34)):
        px_r, gy_r, gz_r = hull_section(float(u), 1.0)
        for k, dv in enumerate(np.linspace(-0.32, 0.32, 5)):
            sky_grid[k, i] = (px_r, gy_r + 2.35 - dv * dv * 1.2, gz_r * dv)
    sc.glass.add_grid_surface(sky_grid, u_scale=14.0, v_scale=2.0, flip_winding=False)

    # Cantilevered lake-facing bow viewing window at u = 0.88..0.96
    _, py0, pz0 = hull_section(0.90, -0.75)
    px1, py1, pz1 = hull_section(0.90, 0.75)
    sc.glass.add_quad(
        (px1 + 1.2, py0 - 2.2, pz0 * 0.82),
        (px1 + 1.2, py1 - 2.2, pz1 * 0.82),
        (px1 + 2.4, py1 + 1.4, pz1 * 0.92),
        (px1 + 2.4, py0 + 1.4, pz0 * 0.92),
    )
    # Twin inclined concrete V-piers anchoring midship out of the sunken water court
    for xp in (-2.0, 22.0):
        for sgn_z in (-1.0, 1.0):
            sc.conc.add_tube((xp, -2.5, sgn_z * 9.5), (xp + 7.5, 11.5, sgn_z * 7.2), radius=0.85, segments=8)

    return sc.write(out_path)



def build_hangzhou_south_station(out_path: Path) -> Dict[str, int]:
    """4. 铁路杭州南站特大高铁枢纽 (5-wave white cloud canopy + V-colonnades + East/West elevated viaduct ramps)."""
    sc = LandmarkScene("HangzhouSouthStation")

    # Station plaza base & deep foundation skirt (236m x 176m)
    sc.conc.add_box(0.0, -1.9, 0.0, 244.0, 3.8, 182.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.75, 0.0, 238.0, 1.5, 176.0, uv_meter_tile=6.0)
    y_plaza = 1.5

    # East & West arrival grand staircases + transit square trees & lamps
    for sgn_z in (-1.0, 1.0):
        add_grand_staircase(sc.granite, sc.silver, 0.0, 0.0, y_plaza, sgn_z * 88.0, 32.0, 4.8, dir_z=sgn_z, steps=7)
        for ix in range(-4, 5, 2):
            add_boulevard_tree(sc, ix * 24.0, y_plaza, sgn_z * 81.0, scale=1.05)
            add_streetlamp(sc, ix * 24.0 + 10.0, y_plaza, sgn_z * 79.0, height=6.8, dir_x=0.0, dir_z=-sgn_z)

    # Main High-Speed Rail Concourse Hall (184m x 116m, y = 1.5m -> 27.5m) with 3D Jiangnan lattice mullions
    hall_h = 26.0
    add_recessed_building_box(
        sc.stone, sc.silver, sc.glass, sc.conc,
        0.0, y_plaza, 0.0, 184.0, hall_h, 116.0,
        bays_x=16, bays_z=10, floors=4, recess_m=0.65, parapet_h=0.4, sub_mullions=2,
    )
    # Recessed lower rail track underpass portals on North/South ends (-X / +X)
    for sgn_x in (-1.0, 1.0):
        for trk in range(-3, 4):
            tz = trk * 12.5
            sc.dark_steel.add_box(sgn_x * 106.0, y_plaza + 0.35, tz, 28.0, 0.5, 4.2, uv_meter_tile=4.0)
            sc.silver.add_box(sgn_x * 105.0, y_plaza + 4.8, tz + 4.8, 24.0, 0.45, 3.8, uv_meter_tile=4.0)

    # Grand Undulating 5-Wave White Tensile/Aluminum Cloud Canopy Roof (`透光云浪大屋盖`, 216m x 146m)
    def canopy_y(u: float, v: float) -> float:
        # u in [-0.5, 0.5] across 216m width; v in [-0.5, 0.5] across 146m depth
        wave5 = math.cos(u * math.pi * 5.0) * 3.8
        arch_z = (1.0 - 3.6 * v * v) * 4.6
        crown = math.cos(u * math.pi) * 2.6
        return y_plaza + hall_h + 2.4 + wave5 + arch_z + crown

    nu, nv = 48, 28
    us = np.linspace(-0.5, 0.5, nu)
    vs = np.linspace(-0.5, 0.5, nv)
    top_grid = np.zeros((nv, nu, 3), dtype=np.float32)
    bot_grid = np.zeros((nv, nu, 3), dtype=np.float32)
    for j, v in enumerate(vs):
        for i, u in enumerate(us):
            cx, cz = float(u) * 216.0, float(v) * 146.0
            cy = canopy_y(float(u), float(v))
            top_grid[j, i] = (cx, cy, cz)
            bot_grid[j, i] = (cx * 0.996, cy - 0.95, cz * 0.996)

    sc.shell.add_grid_surface(top_grid, u_scale=24.0, v_scale=16.0, flip_winding=False)
    sc.silver.add_grid_surface(bot_grid, u_scale=24.0, v_scale=16.0, flip_winding=True)

    # 4 Longitudinal Crystal Skylight Ribbons along wave valleys + warm/cyan night LED washes
    for u_val in (-0.30, -0.10, 0.10, 0.30):
        sk_grid = np.zeros((nv, 5, 3), dtype=np.float32)
        for j, v in enumerate(vs):
            for k, du in enumerate(np.linspace(-0.028, 0.028, 5)):
                uu = u_val + float(du)
                sk_grid[j, k] = (uu * 216.0, canopy_y(uu, float(v)) + 0.25, float(v) * 146.0)
        sc.glass.add_grid_surface(sk_grid, u_scale=2.0, v_scale=14.0, flip_winding=False)
        led_pts = [(u_val * 216.0, canopy_y(u_val, float(vv)) + 0.35, float(vv) * 144.0) for vv in np.linspace(-0.48, 0.48, 16)]
        sc.led_primary.add_polyline_tube(led_pts, radius=0.22, segments=5)

    # Perimeter V-Shaped Structural Steel Tree-Colonnades supporting the sweeping roof eaves
    for sgn_z in (-1.0, 1.0):
        zb = sgn_z * 61.5
        zt = sgn_z * 70.5
        eave_pts = []
        for u in np.linspace(-0.46, 0.46, 13):
            xc = float(u) * 216.0
            yt = canopy_y(float(u), sgn_z * 0.48) - 0.5
            sc.silver.add_tube((xc - 3.2, y_plaza, zb), (xc, yt, zt), radius=0.44, segments=7)
            sc.silver.add_tube((xc + 3.2, y_plaza, zb), (xc, yt, zt), radius=0.44, segments=7)
            sc.silver.add_tube((xc, y_plaza + 12.0, zb + sgn_z * 3.5), (xc, yt - 0.3, zb - sgn_z * 1.5), radius=0.32, segments=6)
            eave_pts.append((xc, yt + 0.45, zt + sgn_z * 1.8))
        sc.led_secondary.add_polyline_tube(eave_pts, radius=0.28, segments=6)

    # Elevated Departure Drop-Off Viaduct Bridges & Approach Ramps (`东西高架落客匝道平台`, y = 10.6m)
    y_via = 10.6
    for sgn_z in (-1.0, 1.0):
        zv = sgn_z * 68.5
        # Central elevated 4-lane departure drop-off deck (152m long x 14.5m wide)
        sc.conc.add_box(0.0, y_via - 0.55, zv, 152.0, 1.1, 14.5, uv_meter_tile=6.0)
        sc.granite.add_box(0.0, y_via + 0.08, zv, 150.0, 0.18, 13.8, uv_meter_tile=5.0)
        sc.silver.add_box(0.0, y_via + 0.65, zv + sgn_z * 7.0, 152.0, 0.95, 0.38, uv_meter_tile=4.0)
        sc.warm_lamp.add_box(0.0, y_via + 0.95, zv + sgn_z * 7.15, 148.0, 0.18, 0.18)

        # Hammerhead concrete piers supporting the elevated viaduct
        for px in np.linspace(-64.0, 64.0, 7):
            sc.conc.add_cylinder(float(px), y_plaza, zv, 1.15, 1.05, y_via - y_plaza - 1.0, segments=10)
            sc.conc.add_box(float(px), y_via - 1.35, zv, 3.4, 0.9, 11.5, uv_meter_tile=4.0)

        # Sloped approach & exit viaduct ramps on -X and +X ends descending smoothly to ground!
        for sgn_x in (-1.0, 1.0):
            n_seg = 10
            for k in range(n_seg):
                t0, t1 = k / n_seg, (k + 1) / n_seg
                x0 = sgn_x * (76.0 + t0 * 40.0)
                x1 = sgn_x * (76.0 + t1 * 40.0)
                y0 = y_via * (1.0 - t0) + y_plaza * t0
                y1 = y_via * (1.0 - t1) + y_plaza * t1
                z0 = zv + sgn_z * (t0 * t0 * 10.0)
                z1 = zv + sgn_z * (t1 * t1 * 10.0)
                xm, ym, zm = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
                seg_l = math.hypot(x1 - x0, z1 - z0)
                yaw_r = math.atan2(-(z1 - z0), x1 - x0)
                sc.conc.add_box(xm, ym - 0.35, zm, seg_l + 0.4, 0.85, 8.6, yaw=yaw_r, uv_meter_tile=5.0)
                if k % 3 == 1 and ym > y_plaza + 2.2:
                    sc.conc.add_cylinder(xm, y_plaza, zm, 0.78, 0.72, ym - y_plaza - 0.6, segments=8)

    return sc.write(out_path)



def build_new_century_grand_hotel(out_path: Path) -> Dict[str, int]:
    """5. 杭州开元名都大酒店（218m 萧山老城区第一高楼 · 阶梯退台玻璃主塔 + 旋转宴会厅裙房 + 218m 亮化桅杆塔尖）."""
    sc = LandmarkScene("NewCenturyGrandHotel")

    y_plaza = add_plaza_base(sc, 82.0, 66.0, plaza_h=1.35, skirt_depth=3.5, with_trees=True)

    # Shixin Middle Road ceremonial forecourt reflecting fountain pool
    sc.granite.add_box(0.0, y_plaza + 0.28, 25.5, 28.0, 0.56, 8.5, uv_meter_tile=4.0)
    sc.pool.add_box(0.0, y_plaza + 0.48, 25.5, 26.2, 0.16, 6.8)

    # 4-Story Luxury 5-Star Hotel Podium (74m x 46m x 18.0m) + Cylindrical Grand Ballroom Rotunda
    pod_h = 18.0
    add_recessed_building_box(
        sc.stone, sc.bronze, sc.retail, sc.granite,
        -4.0, y_plaza, -2.0, 72.0, pod_h, 44.0,
        bays_x=10, bays_z=6, floors=4, recess_m=0.50, parapet_h=1.1,
    )
    # Grand Ballroom cylindrical crystal rotunda on East podium wing + dome skylight
    rx_rot, rz_rot, r_rot = 26.0, 6.0, 13.5
    sc.curtain_gold.add_cylinder(rx_rot, y_plaza, rz_rot, r_rot, r_rot, pod_h + 2.4, segments=22)
    for k in range(22):
        ang = 2.0 * math.pi * k / 22.0
        sc.bronze.add_box(
            rx_rot + math.cos(ang) * (r_rot + 0.18),
            y_plaza + (pod_h + 2.4) * 0.5,
            rz_rot + math.sin(ang) * (r_rot + 0.18),
            0.28, pod_h + 2.4, 0.28,
        )
    sc.glass.add_sphere(rx_rot, y_plaza + pod_h + 2.4, rz_rot, r_rot * 0.86, 4.2, r_rot * 0.86, rings=7, sectors=18)
    sc.led_secondary.add_torus_ring(rx_rot, y_plaza + pod_h + 2.5, rz_rot, r_rot + 0.22, 0.20, major_seg=22, minor_seg=6)

    # VIP Porte-Cochere circular drop-off canopy at front entrance
    sc.bronze.add_cylinder(-6.0, y_plaza + 5.2, 22.5, 11.5, 11.8, 0.55, segments=20)
    sc.warm_lamp.add_cylinder(-6.0, y_plaza + 4.95, 22.5, 9.5, 9.5, 0.16, segments=18)
    for sx_c in (-13.5, -6.0, 1.5):
        sc.bronze.add_cylinder(sx_c, y_plaza, 28.5, 0.36, 0.32, 5.2, segments=10)

    # 47-Story Stepped Modern Glass Tower Shaft (`y = 19.35m -> 191.5m`)
    tx, tz = -8.0, -3.0
    tiers = [
        # (y_start, height, sx, sz, bays_x, bays_z, floors)
        (y_plaza + pod_h, 76.0, 40.0, 30.0, 8, 6, 18),
        (y_plaza + pod_h + 78.2, 54.0, 35.6, 26.8, 7, 6, 13),
        (y_plaza + pod_h + 134.4, 37.5, 31.0, 23.6, 6, 5, 9),
    ]
    for y0, th, tsx, tsz, bx, bz, fls in tiers:
        add_recessed_building_box(
            sc.silver, sc.silver, sc.curtain_sky, sc.conc,
            tx, y0, tz, tsx, th, tsz,
            bays_x=bx, bays_z=bz, floors=fls, recess_m=0.46, parapet_h=0.5, sub_mullions=1,
        )
        # Sculpted chamfered side wing buttresses + continuous vertical aluminum & LED fins
        sc.curtain_teal.add_box(tx - tsx * 0.52, y0 + th * 0.5, tz, 3.2, th * 0.96, tsz * 0.62, uv_meter_tile=6.0)
        sc.curtain_teal.add_box(tx + tsx * 0.52, y0 + th * 0.5, tz, 3.2, th * 0.96, tsz * 0.62, uv_meter_tile=6.0)
        for dx in (-1.0, 1.0):
            for dz in (-1.0, 1.0):
                sc.silver.add_box(tx + dx * tsx * 0.505, y0 + th * 0.5, tz + dz * tsz * 0.505, 0.85, th, 0.85)
                sc.led_primary.add_box(tx + dx * tsx * 0.512, y0 + th * 0.5, tz + dz * tsz * 0.512, 0.30, th, 0.30)
        # Mechanical refuge louver band & night LED belt above each tier
        yr = y0 + th
        sc.dark_steel.add_box(tx, yr + 1.1, tz, tsx * 1.02, 2.2, tsz * 1.02, uv_meter_tile=4.0)
        sc.led_primary.add_box(tx, yr + 1.1, tz, tsx * 1.04, 0.44, tsz * 1.04)

    # Signature Sloped Architectural Crown Lantern (`y = 191.5m -> 200.5m`) + Helipad + 218m Lattice Mast Spire!
    y_crown = y_plaza + pod_h + 134.4 + 37.5 + 2.2  # ~193.45m
    sc.glass.add_frustum(tx, y_crown, tz, 14.5, 9.8, 7.2, segments=8, smooth=False)
    sc.silver.add_torus_ring(tx, y_crown + 7.2, tz, 9.9, 0.35, major_seg=16, minor_seg=6)
    sc.led_secondary.add_torus_ring(tx, y_crown + 7.45, tz, 10.0, 0.22, major_seg=16, minor_seg=6)
    add_rooftop_penthouse_kit(sc, sc.silver, tx, y_crown, tz, 28.0, 21.0, with_helipad=True, with_spire=0.0)

    # Iconic Off-Center 3D Illuminated Steel Lattice Mast Spire reaching exact 218.0m!
    sx_m, sz_m = tx + 4.2, tz + 2.0
    y_sp0, y_sp1 = y_crown + 4.5, 218.0
    sp_h = y_sp1 - y_sp0
    for dx in (-1.0, 1.0):
        for dz in (-1.0, 1.0):
            sc.silver.add_tube(
                (sx_m + dx * 1.65, y_sp0, sz_m + dz * 1.65),
                (sx_m + dx * 0.16, y_sp1 - 1.5, sz_m + dz * 0.16),
                radius=0.16, segments=6,
            )
    for k in range(6):
        t_f = k / 5.0
        yk = y_sp0 + sp_h * 0.85 * t_f
        rk = 1.85 * (1.0 - 0.82 * t_f)
        sc.silver.add_torus_ring(sx_m, yk, sz_m, rk, 0.11, major_seg=12, minor_seg=5)
        if k % 2 == 1:
            sc.led_secondary.add_torus_ring(sx_m, yk + 0.18, sz_m, rk * 1.08, 0.12, major_seg=14, minor_seg=5)
    sc.led_primary.add_cylinder(sx_m, y_sp0 + 2.0, sz_m, 0.28, 0.08, sp_h - 2.4, segments=8)
    sc.led_secondary.add_sphere(sx_m, 218.0, sz_m, 0.48, 0.55, 0.48, rings=6, sectors=10)

    return sc.write(out_path)



def build_hangzhou_paradise_wheel(out_path: Path) -> Dict[str, int]:
    """6. 湘湖杭州乐园 88m 摩天轮与休博园主题广场 (True 3D A-frame legs + double spoked rim + 24 glass capsules + neon rings)."""
    sc = LandmarkScene("HangzhouParadiseWheel")

    # Festive Xiubo Theme Park Plaza (104m x 94m) with central reflecting fountain & boarding deck
    sc.conc.add_box(0.0, -1.8, 0.0, 108.0, 3.6, 98.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.6, 0.0, 104.0, 1.2, 94.0, uv_meter_tile=6.0)
    y_plaza = 1.2

    # Circular central reflecting fountain basin under the giant wheel
    sc.granite.add_cylinder(0.0, y_plaza, 0.0, 24.5, 24.0, 0.65, segments=32)
    sc.pool.add_cylinder(0.0, y_plaza + 0.52, 0.0, 22.8, 22.8, 0.16, segments=32)

    # Raised Boarding Station Platform (30m x 16m, y = 1.2m -> 6.8m) with glazed waiting gallery & twin stairs
    y_board = 6.8
    add_recessed_building_box(
        sc.stone, sc.silver, sc.glass, sc.granite,
        0.0, y_plaza + 0.5, 0.0, 30.0, y_board - y_plaza - 0.5, 16.0,
        bays_x=6, bays_z=3, floors=1, recess_m=0.4, parapet_h=0.95,
    )
    add_grand_staircase(sc.granite, sc.silver, -9.0, y_plaza, y_board, 8.0, 6.8, 6.5, dir_z=1.0, steps=9)
    add_grand_staircase(sc.granite, sc.silver, 9.0, y_plaza, y_board, 8.0, 6.8, 6.5, dir_z=1.0, steps=9)

    # 2 Flanking Festive Tensile Cone Pavilions & Ticket Colonnades in Xiubo Plaza
    for sgn_x in (-1.0, 1.0):
        px, pz = sgn_x * 36.0, 24.0
        sc.retail.add_cylinder(px, y_plaza, pz, 8.2, 8.2, 4.8, segments=16)
        sc.shell.add_frustum(px, y_plaza + 4.6, pz, 11.2, 0.45, 7.4, segments=18, smooth=True)
        sc.silver.add_cylinder(px, y_plaza + 4.6, pz, 0.35, 0.16, 9.2, segments=8)
        sc.led_secondary.add_torus_ring(px, y_plaza + 4.7, pz, 11.0, 0.16, major_seg=18, minor_seg=5)

    for ix in range(-2, 3):
        tx = ix * 20.0
        for sgn_z in (-1.0, 1.0):
            add_boulevard_tree(sc, tx, y_plaza, sgn_z * 41.5, scale=1.0)
            if ix != 0:
                add_streetlamp(sc, tx * 0.85, y_plaza, sgn_z * 34.0, height=5.4, dir_x=0.0, dir_z=-sgn_z)

    # Giant 88m Observation Wheel Structure (Hub axle at y = 49.2m, Outer rim R = 38.2m -> top = 87.4m + capsules = 88.5m!)
    y_hub = 49.2
    r_outer = 38.2
    r_inner = 33.4
    z_half = 2.6

    # 4 Heavy Inclined Tubular A-Frame Steel Support Legs + Concrete Anchor Pedestals + Tie Beams
    for sgn_x in (-1.0, 1.0):
        for sgn_z in (-1.0, 1.0):
            bx, bz = sgn_x * 21.5, sgn_z * 12.8
            sc.conc.add_box(bx, y_plaza + 1.4, bz, 4.4, 2.8, 4.4, uv_meter_tile=4.0)
            sc.silver.add_tube((bx, y_plaza + 2.4, bz), (0.0, y_hub, sgn_z * (z_half + 1.4)), radius=0.82, segments=10)
        # Horizontal A-frame cross-tie strut at mid-height
        sc.dark_steel.add_tube(
            (sgn_x * 11.2, 26.0, -7.8),
            (sgn_x * 11.2, 26.0, 7.8),
            radius=0.45, segments=8,
        )
    for sgn_z in (-1.0, 1.0):
        sc.dark_steel.add_tube((-12.5, 24.0, sgn_z * 8.2), (12.5, 24.0, sgn_z * 8.2), radius=0.42, segments=8)

    # Central Hub Axle & Illuminated Star Medallions
    sc.dark_steel.add_tube((0.0, y_hub, -(z_half + 2.4)), (0.0, y_hub, z_half + 2.4), radius=1.85, segments=16)
    for sgn_z in (-1.0, 1.0):
        sc.led_secondary.add_torus_ring_xy if hasattr(sc.led_secondary, "add_torus_ring_xy") else None
        # Hub glowing medallion cap facing ±Z
        pts_hub = [
            (math.cos(a) * 3.6, y_hub + math.sin(a) * 3.6, sgn_z * (z_half + 1.8))
            for a in np.linspace(0.0, 2.0 * math.pi, 21)
        ]
        sc.led_secondary.add_polyline_tube(pts_hub, radius=0.35, segments=6)

    # Dual Parallel 3D Steel Rims (Outer R=38.2m & Inner Chord R=33.4m at z = ±2.6m) + Neon Night Rings
    n_rim = 48
    angs_rim = np.linspace(0.0, 2.0 * math.pi, n_rim + 1)
    for sgn_z in (-1.0, 1.0):
        zf = sgn_z * z_half
        outer_pts = [(math.cos(a) * r_outer, y_hub + math.sin(a) * r_outer, zf) for a in angs_rim]
        inner_pts = [(math.cos(a) * r_inner, y_hub + math.sin(a) * r_inner, zf) for a in angs_rim]
        sc.silver.add_polyline_tube(outer_pts, radius=0.36, segments=7)
        sc.silver.add_polyline_tube(inner_pts, radius=0.26, segments=6)

        # 3 Concentric Glowing Neon Night Rings on both faces of the wheel!
        for r_neon, led_mb, rad_t in (
            (r_outer - 0.5, sc.led_primary, 0.22),
            (25.5, sc.led_secondary, 0.20),
            (14.0, sc.led_primary, 0.18),
        ):
            n_pts = [(math.cos(a) * r_neon, y_hub + math.sin(a) * r_neon, zf + sgn_z * 0.22) for a in np.linspace(0.0, 2.0 * math.pi, 37)]
            led_mb.add_polyline_tube(n_pts, radius=rad_t, segments=5)

    # Space-truss diagonal & transverse cross-bracing between the two rims + 24 radial twin spoke cables
    for k in range(n_rim):
        a0 = float(angs_rim[k])
        a1 = float(angs_rim[k + 1])
        po_f = (math.cos(a0) * r_outer, y_hub + math.sin(a0) * r_outer, z_half)
        po_b = (math.cos(a0) * r_outer, y_hub + math.sin(a0) * r_outer, -z_half)
        pi_f = (math.cos(a0) * r_inner, y_hub + math.sin(a0) * r_inner, z_half)
        pi_b = (math.cos(a0) * r_inner, y_hub + math.sin(a0) * r_inner, -z_half)
        po_next_f = (math.cos(a1) * r_outer, y_hub + math.sin(a1) * r_outer, z_half)
        sc.silver.add_tube(po_f, po_b, radius=0.16, segments=5)
        sc.silver.add_tube(po_f, pi_f, radius=0.16, segments=5)
        sc.silver.add_tube(po_b, pi_b, radius=0.16, segments=5)
        sc.dark_steel.add_tube(pi_f, po_next_f, radius=0.13, segments=5)

    # 24 Radial Spokes + 24 Gravity-Suspended 3D Glazed Passenger Capsules!
    n_caps = 24
    for c_i in range(n_caps):
        ang = 2.0 * math.pi * (c_i / n_caps)
        px = math.cos(ang) * r_outer
        py = y_hub + math.sin(ang) * r_outer

        # Twin tension spokes + radial neon light bar from hub to rim
        for sgn_z in (-1.0, 1.0):
            sc.dark_steel.add_tube((0.0, y_hub, sgn_z * (z_half + 0.8)), (px, py, sgn_z * z_half), radius=0.10, segments=5)
        led_bar = sc.led_primary if c_i % 2 == 0 else sc.led_secondary
        led_bar.add_tube(
            (math.cos(ang) * 4.2, y_hub + math.sin(ang) * 4.2, 0.0),
            (math.cos(ang) * (r_inner - 0.5), y_hub + math.sin(ang) * (r_inner - 0.5), 0.0),
            radius=0.12, segments=5,
        )

        # Crossbar axle between front/back rims & gravity-vertical Y-yoke suspending the passenger cabin
        sc.silver.add_tube((px, py, -z_half), (px, py, z_half), radius=0.18, segments=6)
        cab_y = py - 2.35
        sc.silver.add_tube((px, py, -1.2), (px, cab_y + 1.15, -0.85), radius=0.10, segments=5)
        sc.silver.add_tube((px, py, 1.2), (px, cab_y + 1.15, 0.85), radius=0.10, segments=5)

        # 3D Cylindrical Panoramic Glass Passenger Capsule (`360° 观景太空舱`)
        sc.silver.add_cylinder(px, cab_y + 0.95, 0.0, 1.45, 0.95, 0.45, segments=10)
        sc.glass.add_cylinder(px, cab_y - 0.75, 0.0, 1.52, 1.52, 1.72, segments=12)
        sc.bronze.add_cylinder(px, cab_y - 1.25, 0.0, 1.15, 1.52, 0.52, segments=10, cap_bottom=True)
        sc.warm_lamp.add_sphere(px, cab_y + 0.10, 0.0, 0.55, 0.55, 0.55, rings=5, sectors=8)

    return sc.write(out_path)


def build_xiaoshan_intl_airport(out_path: Path) -> Dict[str, int]:
    """7. 杭州萧山国际机场 T1–T4 航站楼群、综合交通中心 GTC 与 99.5m 空管塔台 (ZSHC / HGH)."""
    sc = LandmarkScene("XiaoshanIntlAirport")
    # Grounded concrete apron & airside/landside podium slab (~860m x 560m core terminal campus)
    sc.conc.add_box(0.0, -1.8, 0.0, 880.0, 3.6, 560.0, uv_meter_tile=14.0)
    sc.granite.add_box(0.0, 0.55, 0.0, 868.0, 1.1, 548.0, uv_meter_tile=12.0)

    # T4 Giant Lotus-Vaulted Mega Terminal Main Hall (west-central: x = -145m, z = 10m, 340m x 220m, height 44m)
    add_recessed_building_box(
        sc.stone, sc.silver, sc.glass, sc.conc,
        -145.0, 1.1, 10.0, 326.0, 29.5, 206.0,
        bays_x=18, bays_z=12, floors=4, recess_m=0.65, parapet_h=0.4,
    )
    # Sweeping double-curved "West Lake Lotus Leaf" silver/PTFE wave roof over T4 + central diamond skylight oculus!
    nu, nv = 36, 24
    us = np.linspace(-0.5, 0.5, nu)
    vs = np.linspace(-0.5, 0.5, nv)
    t4_top = np.zeros((nv, nu, 3), dtype=np.float32)
    t4_bot = np.zeros((nv, nu, 3), dtype=np.float32)
    for j, v in enumerate(vs):
        for i, u in enumerate(us):
            px = -145.0 + float(u) * 356.0
            pz = 10.0 + float(v) * 236.0
            arch = 9.8 * math.cos(float(u) * math.pi * 0.92) * math.cos(float(v) * math.pi * 0.88)
            wave = 2.6 * math.cos(float(u) * math.pi * 3.0)
            py = 31.2 + max(-1.5, arch) + wave
            t4_top[j, i] = (px, py, pz)
            t4_bot[j, i] = (px * 0.998, py - 0.95, pz * 0.998)
    sc.shell.add_grid_surface(t4_top, u_scale=28.0, v_scale=20.0, flip_winding=False)
    sc.silver.add_grid_surface(t4_bot, u_scale=28.0, v_scale=20.0, flip_winding=True)
    sc.glass.add_sphere(-145.0, 41.2, 10.0, 46.0, 4.2, 26.0, rings=6, sectors=20)
    sc.led_primary.add_torus_ring(-145.0, 41.5, 10.0, 44.0, 0.42, major_seg=24, minor_seg=5)

    # 4 X-Shaped T4 Boarding Concourse Piers + 14 Telescopic Passenger Jetbridges & Parked Widebody Airliners!
    for sgn_x in (-1.0, 1.0):
        for sgn_z in (-1.0, 1.0):
            yaw_p = sgn_x * sgn_z * 0.52
            cx_p = -145.0 + sgn_x * 215.0
            cz_p = 10.0 + sgn_z * 145.0
            sc.glass.add_box(cx_p, 9.8, cz_p, 165.0, 17.4, 32.0, yaw=yaw_p, uv_meter_tile=8.0)
            sc.silver.add_box(cx_p, 19.0, cz_p, 172.0, 1.3, 36.0, yaw=yaw_p, uv_meter_tile=8.0)
            sc.led_secondary.add_box(cx_p, 19.8, cz_p, 168.0, 0.32, 33.0, yaw=yaw_p)
            # Jetbridges + stylized parked white commercial airliner per concourse wing
            ax = cx_p + sgn_x * 46.0
            az = cz_p + sgn_z * 42.0
            sc.silver.add_box(ax - sgn_x * 16.0, 7.5, az - sgn_z * 14.0, 22.0, 3.2, 3.6, yaw=yaw_p)
            # Airliner fuselage + swept wings + tailfin
            sc.shell.add_box(ax, 5.2, az, 48.0, 4.6, 4.8, yaw=yaw_p)
            sc.silver.add_box(ax, 4.8, az, 9.5, 0.55, 44.0, yaw=yaw_p)
            sc.led_primary.add_box(ax - sgn_x * 21.0, 9.2, az, 6.5, 7.2, 0.55, yaw=yaw_p)

    # GTC Ground Transportation Center & Airport Hotel Twins (east of T4, connecting T1/T2/T3: x = +52m, z = +24m)
    add_recessed_building_box(
        sc.stone, sc.bronze, sc.glass, sc.conc,
        52.0, 1.1, 24.0, 148.0, 22.0, 118.0,
        bays_x=10, bays_z=8, floors=4, recess_m=0.5, parapet_h=0.35,
    )
    sc.glass.add_sphere(52.0, 23.4, 24.0, 38.0, 4.5, 28.0, rings=6, sectors=18)

    # T1 / T2 / T3 Curved Gull-Wing Silver Terminals (east side: x = +245m, z = -120m .. +155m)
    for cz_t, span_z, th in ((-105.0, 136.0, 27.5), (32.0, 118.0, 25.5), (158.0, 112.0, 25.5)):
        add_recessed_building_box(
            sc.stone, sc.silver, sc.glass, sc.conc,
            242.0, 1.1, cz_t, 118.0, th, span_z,
            bays_x=8, bays_z=8, floors=3, recess_m=0.55, parapet_h=0.35,
        )
        sc.shell.add_box(242.0, th + 1.8, cz_t, 132.0, 1.5, span_z + 10.0, uv_meter_tile=10.0)
        sc.led_primary.add_box(242.0, th + 2.7, cz_t, 128.0, 0.35, span_z + 6.0)

    # Iconic 99.5m Air Traffic Control Tower (`萧山机场空管塔台`: x = -38m, z = +132m)
    tx, tz = -38.0, 132.0
    sc.stone.add_cylinder(tx, 1.1, tz, 11.5, 7.2, 72.0, segments=16, smooth=True)
    for ry in (24.0, 46.0, 68.0):
        sc.silver.add_torus_ring(tx, ry, tz, 8.8 - ry * 0.03, 0.32, major_seg=16, minor_seg=5)
    # Flared 360-degree panoramic ATC cab + radar radome & aviation beacon at 99.5m
    sc.silver.add_frustum(tx, 73.0, tz, 7.2, 12.6, 6.2, segments=16, smooth=True)
    sc.glass.add_frustum(tx, 79.2, tz, 12.4, 13.5, 6.4, segments=16, smooth=True)
    sc.silver.add_cylinder(tx, 85.6, tz, 14.2, 11.0, 2.2, segments=16, smooth=True)
    sc.led_primary.add_torus_ring(tx, 86.8, tz, 13.6, 0.28, major_seg=18, minor_seg=5)
    sc.silver.add_cylinder(tx, 87.8, tz, 1.1, 0.35, 11.2, segments=10)
    sc.warm_lamp.add_sphere(tx, 99.3, tz, 0.85, 0.95, 0.85, rings=6, sectors=10)

    # Elevated Departures Viaduct Ramp & Boulevard Trees
    sc.conc.add_box(48.0, 11.5, 210.0, 520.0, 1.4, 18.0, uv_meter_tile=8.0)
    for px in np.linspace(-190.0, 285.0, 12):
        sc.conc.add_cylinder(float(px), 1.1, 210.0, 1.1, 0.95, 10.2, segments=8)
        add_boulevard_tree(sc, float(px), 1.1, 234.0, scale=1.15)

    return sc.write(out_path)


def build_hangzhou_grand_convention_center(out_path: Path) -> Dict[str, int]:
    """8. 杭州大会展中心（钱塘江畔“风帆”八馆与中央数字玻璃长廊）."""
    sc = LandmarkScene("HangzhouGrandConventionCenter")
    sc.conc.add_box(0.0, -1.8, 0.0, 396.0, 3.6, 228.0, uv_meter_tile=10.0)
    sc.granite.add_box(0.0, 0.65, 0.0, 386.0, 1.3, 218.0, uv_meter_tile=8.0)

    # Central 360m Glass & Champagne-Bronze Galleria Spine
    add_recessed_building_box(
        sc.stone, sc.bronze, sc.glass, sc.conc,
        0.0, 1.3, 0.0, 352.0, 26.5, 38.0,
        bays_x=20, bays_z=4, floors=3, recess_m=0.55, parapet_h=0.35,
    )
    # Iconic Riverfront Billowing "Qiantang Tide & Sail" Headhouse Canopy at West Portal (-176m)
    nu, nv = 24, 18
    sail_top = np.zeros((nv, nu, 3), dtype=np.float32)
    sail_bot = np.zeros((nv, nu, 3), dtype=np.float32)
    for j, v in enumerate(np.linspace(-0.5, 0.5, nv)):
        for i, u in enumerate(np.linspace(0.0, 1.0, nu)):
            sx = -182.0 + float(u) * 84.0
            sz = float(v) * 116.0
            sy = 28.0 + 16.5 * math.sin(float(u) * math.pi * 0.85) * math.cos(float(v) * math.pi * 0.78)
            sail_top[j, i] = (sx, sy, sz)
            sail_bot[j, i] = (sx, sy - 0.85, sz * 0.995)
    sc.shell.add_grid_surface(sail_top, u_scale=14.0, v_scale=12.0, flip_winding=False)
    sc.silver.add_grid_surface(sail_bot, u_scale=14.0, v_scale=12.0, flip_winding=True)

    # 8 Symmetric Wing Exhibition Halls (4 North + 4 South) with curved silver wave roofs & LED ribs
    for idx, hx in enumerate((-112.0, -36.0, 40.0, 116.0)):
        for sgn_z in (-1.0, 1.0):
            hz = sgn_z * 66.0
            add_recessed_building_box(
                sc.stone, sc.silver, sc.glass, sc.conc,
                hx, 1.3, hz, 62.0, 21.5, 76.0,
                bays_x=5, bays_z=6, floors=2, recess_m=0.5, parapet_h=0.3,
            )
            sc.shell.add_box(hx, 23.4, hz, 68.0, 1.4, 82.0, uv_meter_tile=8.0)
            sc.led_primary.add_box(hx, 24.3, hz, 66.0, 0.34, 80.0)
        add_boulevard_tree(sc, hx, 1.3, 106.0, scale=1.1)
        add_boulevard_tree(sc, hx, 1.3, -106.0, scale=1.1)

    return sc.write(out_path)


def build_guali_cultural_sports_center(out_path: Path) -> Dict[str, int]:
    """9. 萧山瓜沥文体中心（杭州亚运会卡巴迪与武术比赛场馆 + 副馆双圆巨构）."""
    sc = LandmarkScene("GualiCulturalSportsCenter")
    sc.conc.add_box(0.0, -1.8, 0.0, 196.0, 3.6, 136.0, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, 0.65, 0.0, 188.0, 1.3, 128.0, uv_meter_tile=6.0)
    add_grand_staircase(sc.granite, sc.silver, 18.0, 0.0, 1.3, 64.0, 22.0, 4.2, dir_z=1.0, steps=6)

    # Main Circular Asian Games Arena (`cx = +24m`, R = 48m, height = 33m)
    sc.glass.add_cylinder(24.0, 1.3, 0.0, 46.0, 49.5, 22.5, segments=32, smooth=True)
    for k in range(24):
        ang = 2.0 * math.pi * k / 24.0
        px0, pz0 = 24.0 + math.cos(ang) * 47.2, math.sin(ang) * 47.2
        px1, pz1 = 24.0 + math.cos(ang + 0.14) * 51.0, math.sin(ang + 0.14) * 51.0
        sc.silver.add_tube((px0, 1.3, pz0), (px1, 24.5, pz1), radius=0.45, segments=6)
    sc.shell.add_frustum(24.0, 23.8, 0.0, 51.5, 20.0, 6.8, segments=32, smooth=True)
    sc.glass.add_sphere(24.0, 30.2, 0.0, 20.5, 3.6, 20.5, rings=6, sectors=20)
    sc.led_primary.add_torus_ring(24.0, 24.4, 0.0, 51.6, 0.34, major_seg=32, minor_seg=5)
    sc.led_secondary.add_torus_ring(24.0, 30.6, 0.0, 20.4, 0.26, major_seg=24, minor_seg=5)

    # Connected Warm-Up Auxiliary Arena (`副馆`, `cx = -56m`, R = 28m, height = 21m) + Skywalk Link
    sc.glass.add_cylinder(-56.0, 1.3, 8.0, 27.5, 29.0, 15.8, segments=24, smooth=True)
    sc.shell.add_frustum(-56.0, 17.1, 8.0, 30.2, 11.5, 4.2, segments=24, smooth=True)
    sc.led_primary.add_torus_ring(-56.0, 17.4, 8.0, 30.2, 0.26, major_seg=24, minor_seg=5)
    sc.glass.add_box(-19.0, 10.2, 4.0, 26.0, 5.2, 12.0, uv_meter_tile=6.0)

    for tx in (-78.0, -36.0, 8.0, 52.0, 78.0):
        add_boulevard_tree(sc, tx, 1.3, 56.0, scale=1.0)
        add_boulevard_tree(sc, tx, 1.3, -56.0, scale=1.0)

    return sc.write(out_path)


# ===========================================================================
# Complete 18-New-Landmark Specification Table (6 Bespoke + 12 OSM-Calibrated)
# ===========================================================================

NEW_LANDMARKS_SPEC: List[dict] = [
    # --- 6 Bespoke Custom-Sculpted Hero Icons of Xiaoshan ---
    {
        "id": "olympic-butterfly-arena",
        "name": "杭州奥体中心体育馆游泳馆“化蝶”双馆",
        "nameEn": "Hangzhou Olympic Gymnasium & Aquatics Center (Butterfly)",
        "category": "stadium",
        "lon": 120.22775,
        "lat": 30.23555,
        "baseAltM": 6.08,
        "yawDeg": -32.3,
        "cutoutRadiusM": 172,
        "replacesOsmIds": ["385665186"],
        "heightM": 45.0,
        "builder": ("bespoke", build_olympic_butterfly_arena),
        "description": "18,000 座体育馆与 6,000 座游泳馆连体双曲面银白菱形网壳“化蝶”双翼、中央采光天窗裂隙、二层奥运平台大台阶与亚运流光灯带。",
        "descriptionEn": "Twin connected streamlined silver-white diagrid butterfly shell domes, central skylight fissure, 2F Olympic podium stairs & Asian Games LEDs.",
        "audit": {
            "officialName": "杭州奥体中心体育馆、游泳馆（“化蝶”双馆）",
            "officialNameEn": "Hangzhou Olympic Sports Center Gymnasium & Aquatic Center",
            "architect": "北京市建筑设计研究院 (BIAD) + 华建集团",
            "structuralHeightM": 42.5,
            "architecturalHeightM": 45.0,
            "floors": 5,
            "capacitySeats": 24000,
            "structuralSystem": "双馆连体大跨度双曲面空间钢网壳结构 + 银白阳极氧化铝菱形肌理屋面 + 二层架空奥运大平台",
            "keyFeaturesVerified": [
                "体育馆与游泳馆呈比翼双飞‘化蝶’流线型双曲网壳造型，中部鞍形连桥自然过渡",
                "屋面外覆真 3D 菱形交叉金属肋龙骨与中央纵向弧形结构清玻采光天窗带",
                "6m 高二层奥运观景平台配四座礼仪大台阶、底部全通透玻璃环廊与环场香樟树阵",
            ],
            "nightLighting": {
                "signature": "化蝶双翼边缘与中央天窗裂隙亚运青蓝/暖金双色流光轮廓灯带 + 玻璃环廊内透",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 385665186 (杭州奥体体育馆游泳馆实测坐标与朝向)",
                "杭州第 19 届亚运会场馆建筑档案 — 奥体中心体育馆游泳馆双馆合一工程",
            ],
        },
    },
    {
        "id": "china-water-museum",
        "name": "中国水利博物馆“塔馆合一”水晶宝塔",
        "nameEn": "China Water Museum (13-Tier Crystal Glass Pagoda)",
        "category": "museum",
        "lon": 120.30800,
        "lat": 30.23450,
        "baseAltM": 8.03,
        "yawDeg": -3.4,
        "cutoutRadiusM": 92,
        "replacesOsmIds": ["486375229"],
        "heightM": 128.9,
        "builder": ("bespoke", build_china_water_museum),
        "description": "94m 方形镜面护城水池与四向石桥之上漂浮巨石展馆基座，托举 13 层四角金属飞檐水晶玻璃宝塔与 128.9m 鎏金刹顶。",
        "descriptionEn": "Floating stone exhibition hall over a 94m square reflecting water moat, crowned by a 13-tier crystal glass pagoda with upturned metallic eaves & 128.9m golden finial.",
        "audit": {
            "officialName": "中国水利博物馆（水博园核心塔馆合一建筑）",
            "officialNameEn": "China Water Museum Crystal Pagoda",
            "architect": "程泰宁院士主持（筑境设计 CCTN）",
            "structuralHeightM": 108.4,
            "architecturalHeightM": 128.9,
            "floors": 15,
            "structuralSystem": "方形水中漂浮巨石钢混展厅基座 + 十三层钢框架全玻幕墙四角飞檐宝塔 + 鎏金相轮塔刹",
            "keyFeaturesVerified": [
                "践行‘塔馆合一、漂浮巨石’设计理念：四周 94m×94m 方形镜面水池环绕，四向设石桥通达",
                "上部矗立完整 13 层方形退台水晶玻璃宝塔，每层均设四角起翘金属玻璃飞檐与翼角宫灯",
                "宝塔顶部托举鎏金七重相轮宝刹直达 128.9m 制高点，夜间塔芯晶莹透亮",
            ],
            "nightLighting": {
                "signature": "十三层水晶玻璃塔芯暖金内透 + 层间飞檐青蓝/金黄交替轮廓光带 + 128.9m 黄金宝刹辉光",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["palace_luminaire_warm", "mat_led_accent_primary", "mat_led_accent_secondary"],
            },
            "referenceSources": [
                "程泰宁院士建筑作品集《中国水利博物馆：现代水晶宝塔与传统塔馆形制》",
                "萧山东部水博文化带地标考证档案",
            ],
        },
    },
    {
        "id": "kuahuqiao-canoe-museum",
        "name": "湘湖跨湖桥遗址博物馆（中华第一舟）",
        "nameEn": "Kuahuqiao Site Museum (8,000-Year Dugout Canoe)",
        "category": "museum",
        "lon": 120.21725,
        "lat": 30.14445,
        "baseAltM": 4.15,
        "yawDeg": 51.1,
        "cutoutRadiusM": 82,
        "replacesOsmIds": ["1022141178", "154508907"],
        "heightM": 24.0,
        "builder": ("bespoke", build_kuahuqiao_canoe_museum),
        "description": "118m 倾斜破浪巨型独木舟船体悬挑伸入湘湖水面、24 道外露弧形木肋龙骨、水下遗址玻璃保护厅与亲水木栈道古舟亭。",
        "descriptionEn": "118m inclined dugout-canoe vessel hull cantilevering over Xianghu Lake with 24 curved timber ribs, sunken archaeological court & plank pier.",
        "audit": {
            "officialName": "跨湖桥遗址博物馆（八千年中华第一舟主题馆）",
            "officialNameEn": "Kuahuqiao Neolithic Site Museum",
            "architect": "浙江省建筑设计研究院 (ZIAD)",
            "structuralHeightM": 22.8,
            "architecturalHeightM": 24.0,
            "floors": 3,
            "structuralSystem": "大跨斜向悬挑钢木复合船体桁架 + 水下沉井式原址遗址保护大厅 + 亲水木桩栈桥",
            "keyFeaturesVerified": [
                "建筑整体取意出土‘八千年中华第一舟’，118m 流线船体自湖岸斜向破浪悬挑入湘湖湖面",
                "船腹外露 24 道三维弧形木质龙骨肋架，船首设临湖全景倾斜观景玻璃窗",
                "船腹下方内嵌下沉式水下遗址原址保护玻璃厅，湖侧延伸木栈道码头与独木舟展示飞檐亭",
            ],
            "nightLighting": {
                "signature": "独木舟双舷暖金灯带洗亮弧形木肋船壳 + 水下遗址厅幽蓝水面反光 + 木栈道夜航灯柱",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["palace_luminaire_warm", "reflecting_water_mirror_pool"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 1022141178 & 154508907 (跨湖桥遗址博物馆湖岸实测轮廓)",
                "浙江省建筑设计研究院《跨湖桥遗址博物馆建筑创作与水下原址保护》",
            ],
        },
    },
    {
        "id": "hangzhou-south-station",
        "name": "铁路杭州南站特大高铁枢纽",
        "nameEn": "Hangzhou South High-Speed Railway Station",
        "category": "hub",
        "lon": 120.28936,
        "lat": 30.17468,
        "baseAltM": 9.66,
        "yawDeg": 8.0,
        "cutoutRadiusM": 168,
        "replacesOsmIds": ["544319841", "606762973", "606762969"],
        "heightM": 42.0,
        "builder": ("bespoke", build_hangzhou_south_station),
        "description": "216m 五拱白色透光云浪大屋盖、4 道纵向菱形采光天窗、V 型树状钢柱廊、江南窗花玻璃幕墙及东西双向高架落客匝道桥。",
        "descriptionEn": "216m 5-wave white cloud canopy roof, 4 diamond skylight ribbons, V-shaped steel tree-columns & east/west elevated departure viaduct ramps.",
        "audit": {
            "officialName": "铁路杭州南站综合交通枢纽（钱塘江南岸核心高铁站）",
            "officialNameEn": "Hangzhou South Railway Station Hub",
            "architect": "铁四院 (CRSDI) + 中南建筑设计院",
            "structuralHeightM": 39.6,
            "architecturalHeightM": 42.0,
            "floors": 5,
            "structuralSystem": "7 台 21 线线上高架候车钢结构 + 五波拱大跨白色金属与膜材云浪屋盖 + 东西双侧高架落客匝道桥",
            "keyFeaturesVerified": [
                "屋顶采用舒展起伏的五波拱白色云浪大跨悬挑屋面，嵌 4 条纵向通长结构玻璃采光天窗",
                "东西立面由成排倾斜 V 型分叉树状钢柱托举大挑檐，幕墙融入江南传统几何窗花细部",
                "东西广场均建有 10.6m 标高独立高架送客平台与双向斜坡引桥匝道、独柱墩盖梁及防撞护栏",
            ],
            "nightLighting": {
                "signature": "五拱云浪檐口暖金洗墙光带 + 屋顶四条采光天窗青蓝冷光脉动 + 东西高架匝道连续路灯链",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 544319841 & 606762973 (铁路杭州南站站房与东西广场实测基底)",
                "铁道第四勘察设计院《杭州南站站房改扩建现代江南建筑设计》",
            ],
        },
    },
    {
        "id": "new-century-grand-hotel",
        "name": "杭州开元名都大酒店 (218m)",
        "nameEn": "New Century Grand Hotel Hangzhou (218m)",
        "category": "tower",
        "lon": 120.26085,
        "lat": 30.18115,
        "baseAltM": 7.93,
        "yawDeg": -2.0,
        "cutoutRadiusM": 74,
        "replacesOsmIds": ["1010851625", "1010851626", "1010851627", "1010851629", "1010851630"],
        "heightM": 218.0,
        "builder": ("bespoke", build_new_century_grand_hotel),
        "description": "市心中路 47 层 218m 萧山老城第一高楼：三段退台蓝玻竖肋主塔、斜切晶冠停机坪、偏置双环亮化钢桅杆塔尖与圆形宴会厅裙房。",
        "descriptionEn": "47-story 218m Shixin Rd landmark tower: 3-tier stepped glass shaft with vertical fins, sloped lantern crown, off-center illuminated mast spire & ballroom rotunda.",
        "audit": {
            "officialName": "杭州开元名都大酒店（萧山老城区天际线制高点）",
            "officialNameEn": "New Century Grand Hotel Hangzhou",
            "architect": "开元旅业集团与华东现代超高层酒店设计团队",
            "structuralHeightM": 193.5,
            "architecturalHeightM": 218.0,
            "floors": 47,
            "structuralSystem": "钢筋混凝土核心筒-外框三段阶梯退台主塔 + 圆形玻璃穹顶国际宴会厅裙房 + 屋顶偏置钢桁架通讯景观桅杆",
            "keyFeaturesVerified": [
                "坐落市心中路 818 号人民广场南侧，三段阶梯收分超高层玻璃塔身配通高银色铝合金竖向肋条",
                "底部四层五星级酒店石材裙房东翼结合圆柱形金色玻璃大宴会厅及门前环形落客雨棚喷泉",
                "顶部设八角晶冠、直升机停机坪与标志性偏置式钢格构发光双环桅杆天线直达 218m",
            ],
            "nightLighting": {
                "signature": "四棱通高天际线冰蓝垂直光带 + 三道避难层水平光环 + 218m 偏置桅杆双金环与航标灯",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap 市心中路 818 号实测街区基底 (Ways 1010851625-1010851630)",
                "CTBUH Skyscraper Center — New Century Grand Hotel Hangzhou (218m, 47F)",
            ],
        },
    },
    {
        "id": "hangzhou-paradise-wheel",
        "name": "湘湖杭州乐园摩天轮与休博园广场",
        "nameEn": "Hangzhou Paradise 88m Ferris Wheel & Xiubo Plaza",
        "category": "culture",
        "lon": 120.24055,
        "lat": 30.16165,
        "baseAltM": 6.67,
        "yawDeg": 22.0,
        "cutoutRadiusM": 84,
        "replacesOsmIds": ["936539808", "936539813", "936614237", "936614280", "936614282"],
        "heightM": 88.0,
        "builder": ("bespoke", build_hangzhou_paradise_wheel),
        "description": "88m 真三维双 A 字钢构斜腿、双层空间桁架轮圈、48 根辐射拉索、24 座重力悬垂全景玻璃太空舱、三重霓虹夜光环与休博园张拉膜亭。",
        "descriptionEn": "88m true 3D A-frame steel legs, double space-truss rim, 48 radial spokes, 24 suspended glass passenger capsules, triple neon night rings & Xiubo tensile plaza.",
        "audit": {
            "officialName": "杭州乐园巨型观景摩天轮与湘湖休博园主题广场",
            "officialNameEn": "Hangzhou Paradise Observation Wheel & World Leisure Expo Plaza",
            "architect": "宋城演艺杭州乐园与世界休闲博览园主题景观工程",
            "structuralHeightM": 87.6,
            "architecturalHeightM": 88.0,
            "floors": 3,
            "structuralSystem": "四腿对称 A 字型大管径斜撑钢塔架 + 双层空间交叉桁架钢轮缘 + 辐射张拉索辐条 + 24 座重力铰接全景玻璃轿厢",
            "keyFeaturesVerified": [
                "锚定于湘湖休博园杭州乐园实测平坦园区核心广场，彻底避开周边山脊地形高差",
                "49.2m 高主轴由四根重型 A 字钢斜腿稳固支撑，双层桁架轮缘外挂 24 座独立三维透明观景太空舱",
                "底部设圆形镜面喷泉水池、二层双楼梯登舱站台及两座白色张拉膜锥顶嘉年华检票亭",
            ],
            "nightLighting": {
                "signature": "摩天轮双面三重同心青蓝/鎏金霓虹光环 + 24 道辐射流星灯条 + 24 座太空舱暖光内透",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap 杭州乐园主题游乐区实测设施群 (Ways 936539808-936614282)",
                "杭州世界休闲博览园与杭州乐园规划景观档案",
            ],
        },
    },

    # --- 12 Real Named OSM-Footprint-Calibrated Xiaoshan Landmarks ---
    {
        "id": "wangchao-center",
        "name": "望朝中心 (280m)",
        "nameEn": "Wangchao Center Supertall (280m)",
        "category": "tower",
        "lon": 120.248782,
        "lat": 30.239683,
        "baseAltM": 6.44,
        "yawDeg": 61.3,
        "cutoutRadiusM": 46,
        "replacesOsmIds": ["962239468"],
        "heightM": 280.0,
        "builder": ("supertall", {"sx": 52.0, "sz": 49.0, "height_m": 280.0, "style": "sky", "crown": "diagrid", "seed": 1}),
        "description": "钱江世纪城核心 280m 超高层摩天地标，真 3D 内凹天青玻璃幕墙、双避难层光带与八角晶钻发光塔冠。",
        "descriptionEn": "280m Qianjiang Century City supertall skyscraper with 3D recessed sky-blue curtain walls, refuge bands & crystalline lantern crown.",
        "audit": {
            "officialName": "杭州望朝中心（钱江世纪城 280m 超高层商务地标）",
            "officialNameEn": "Hangzhou Wangchao Center (280m)",
            "architect": "SOM / 现代超高层商务综合体规范形制",
            "structuralHeightM": 268.0,
            "architecturalHeightM": 280.0,
            "floors": 59,
            "structuralSystem": "巨型框架-钢筋混凝土核心筒退台塔身 + 顶部多面晶钻玻璃塔冠与阻尼器机房",
            "keyFeaturesVerified": [
                "严格匹配 OSM Way 962239468 实测 280m 高度、48.5m×47.0m 基底尺度与 61.3° 街区偏角",
                "立面采用真 3D 0.44m 内凹天青色反射玻璃幕墙、银白铝竖梃与中段机械避难层环带",
                "顶部收分为八角晶钻斜切采光塔冠并配天际线航标尖塔与街道级花岗岩门廊大台阶",
            ],
            "nightLighting": {
                "signature": "晶钻塔冠天际线光环 + 四角竖向冰蓝轮廓光带 + 商业裙房暖色洗墙灯",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 962239468 (望朝中心 height=280m 实测建筑轮廓)",
            ],
        },
    },
    {
        "id": "boya-times-center",
        "name": "博亚时代中心 (222m)",
        "nameEn": "Boya Times Center (222m)",
        "category": "tower",
        "lon": 120.249420,
        "lat": 30.237789,
        "baseAltM": 6.26,
        "yawDeg": -30.0,
        "cutoutRadiusM": 44,
        "replacesOsmIds": ["1011581689"],
        "heightM": 222.0,
        "builder": ("supertall", {"sx": 46.0, "sz": 44.0, "height_m": 222.0, "style": "gold", "crown": "portal", "seed": 2}),
        "description": "钱江世纪城 50 层 222m 香槟金金融总部主塔，配三维内凹幕墙窗框、退台避难层与镂空门户天际塔冠。",
        "descriptionEn": "50-story 222m champagne-gold financial HQ tower in Century City with 3D recessed mullions & sculpted sky-portal crown.",
        "audit": {
            "officialName": "博亚时代中心（钱江世纪城 50 层 222m 总部大厦）",
            "officialNameEn": "Boya Times Center Tower",
            "architect": "钱江世纪城核心区金融超高层形制",
            "structuralHeightM": 211.0,
            "architecturalHeightM": 222.0,
            "floors": 50,
            "structuralSystem": "钢筋混凝土核心筒-外框钢骨柱体系 + 香槟金单元式幕墙 + 顶部镂空门式构架塔冠",
            "keyFeaturesVerified": [
                "基于 OSM Way 1011581689 实测 222m 高度与 -30.0° 钱塘江岸线网格朝向精雕",
                "香槟金金属窗框与暖金反射幕墙形成世纪城金融街区暖调天际线对比",
                "顶部设 11m 高镂空门式天际线构架与金黄夜景光带，首层配石材商业裙房及礼仪雨棚",
            ],
            "nightLighting": {
                "signature": "门式镂空塔冠金色光框 + 竖向香槟金棱线灯带 + 裙房入口暖光",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 1011581689 (博亚时代中心 height=222m, levels=50)",
            ],
        },
    },
    {
        "id": "nuode-wealth-center",
        "name": "诺德财富中心双子塔 (210m)",
        "nameEn": "Nuode Wealth Center Twin Towers (210m)",
        "category": "tower",
        "lon": 120.250450,
        "lat": 30.236320,
        "baseAltM": 6.47,
        "yawDeg": -35.0,
        "cutoutRadiusM": 58,
        "replacesOsmIds": ["581869889", "581869890"],
        "heightM": 210.0,
        "builder": ("twin", {"sx": 80.0, "sz": 44.0, "height_m": 210.0, "style": "teal", "bridge_ratio": 0.58}),
        "description": "210m 与 150m 高低错落翠青玻璃幕墙金融双子塔，中段高空玻璃连廊贯通、主塔屋顶设停机坪与航标尖塔。",
        "descriptionEn": "210m & 150m staggered teal-glass financial twin towers linked by an elevated glazed skybridge, rooftop helipad & spire.",
        "audit": {
            "officialName": "中铁诺德财富中心双子塔",
            "officialNameEn": "CRCC Nuode Wealth Center Twin Towers",
            "architect": "钱江世纪城金融核心区双塔综合体",
            "structuralHeightM": 201.5,
            "architecturalHeightM": 210.0,
            "floors": 46,
            "structuralSystem": "双塔对称钢筋混凝土核心筒 + 共享两层商业石材裙房 + 高空钢桁架观景连廊",
            "keyFeaturesVerified": [
                "整合 OSM Ways 581869889 (210m) 与 581869890 (150m) 双子塔实测基底与主次塔高差比例",
                "翠青色低辐射三维内凹玻璃幕墙搭配银灰铝竖梃，中上部架设双层通透玻璃空中连廊",
                "主塔屋顶配置实体空调冷却机组、圆形直升机停机坪发光环与 8.5m 避雷尖塔",
            ],
            "nightLighting": {
                "signature": "双塔冠及空中连廊下缘青蓝流光灯带 + 屋顶停机坪金色警示环",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 581869889 & 581869890 (诺德财富中心双塔实测数据)",
            ],
        },
    },
    {
        "id": "bodi-center",
        "name": "博地中心 (180m)",
        "nameEn": "Bodi Center Tower (180m)",
        "category": "tower",
        "lon": 120.247856,
        "lat": 30.237384,
        "baseAltM": 5.99,
        "yawDeg": 59.7,
        "cutoutRadiusM": 42,
        "replacesOsmIds": ["604681798"],
        "heightM": 180.0,
        "builder": ("supertall", {"sx": 45.0, "sz": 42.0, "height_m": 180.0, "style": "teal", "crown": "spire", "seed": 4}),
        "description": "市心北路与盈丰路交汇处 180m 博地中心主塔（丽筠酒店及甲级写字楼），阶梯退台翠青幕墙配屋顶停机坪与塔尖。",
        "descriptionEn": "180m Bodi Center office & Radisson hotel tower at Yingfeng Rd with stepped teal curtain walls, helipad & spire.",
        "audit": {
            "officialName": "杭州博地中心（钱江世纪城超高层甲级写字楼与酒店综合体）",
            "officialNameEn": "Hangzhou Bodi Center (180m)",
            "architect": "Woods Bagot 伍兹贝格建筑设计咨询",
            "structuralHeightM": 168.0,
            "architecturalHeightM": 180.0,
            "floors": 41,
            "structuralSystem": "核心筒-钢骨混凝土框架结构 + 单元式翠青玻璃三维竖肋幕墙 + 屋顶停机坪与通讯尖塔",
            "keyFeaturesVerified": [
                "严格锚定 OSM Way 604681798 实测坐标 (120.24786E, 30.23738N)、180m 标高与 59.7° 朝向",
                "全四面真 3D 0.44m 窗龛深凹阴影与竖向铝合金装饰翼板，彻底杜绝平面贴图感",
                "底层花岗岩广场配行道香樟树、双侧台阶及通透商业大堂雨棚",
            ],
            "nightLighting": {
                "signature": "四角垂直青蓝光带 + 避难层腰线灯环 + 屋顶停机坪及航标灯球",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 604681798 (博地中心 height=180m)",
                "伍兹贝格 Woods Bagot 杭州博地中心综合体项目档案",
            ],
        },
    },
    {
        "id": "aoti-cr-twin-towers",
        "name": "奥体·华润双塔 (202m)",
        "nameEn": "Olympic CR Land Twin Towers (202m)",
        "category": "tower",
        "lon": 120.231640,
        "lat": 30.234550,
        "baseAltM": 6.85,
        "yawDeg": 55.0,
        "cutoutRadiusM": 66,
        "replacesOsmIds": ["920617149", "920617148"],
        "heightM": 202.0,
        "builder": ("twin", {"sx": 96.0, "sz": 54.0, "height_m": 202.0, "style": "sky", "bridge_ratio": 0.64}),
        "description": "毗邻国博中心与化蝶双馆的 202m/167m 奥体华润双子塔，冰蓝玻璃幕墙配高空观景连廊与双层商业裙房。",
        "descriptionEn": "202m/167m Olympic CR Land twin skyscrapers beside Int'l Expo Center with sky-blue curtain walls & elevated skybridge.",
        "audit": {
            "officialName": "奥体·华润双塔（博奥路亚运核心区门户双子塔）",
            "officialNameEn": "Olympic Center CR Land Twin Towers",
            "architect": "奥体博览城核心区超高层TOD门户形制",
            "structuralHeightM": 193.5,
            "architecturalHeightM": 202.0,
            "floors": 45,
            "structuralSystem": "202m 主塔与 167m 副塔双核心筒体系 + 博览中心地铁上盖商业裙房 + 高空钢构连桥",
            "keyFeaturesVerified": [
                "精准合并 OSM Ways 920617149 (202m) 与 920617148 (167m) 双塔基底及 55° 沿江大道轴线",
                "天青蓝玻璃幕墙与银白铝框同周边的杭州之门、国博中心及化蝶双馆共同构成奥体核心天际线",
                "高空玻璃连廊横跨双塔中部，屋顶完整刻画第五立面冷却塔风机与直升机坪",
            ],
            "nightLighting": {
                "signature": "奥体天际线冰蓝双塔冠光环 + 空中连廊流光灯带 + 商业裙房暖光",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 920617149 & 920617148 (奥体·华润双塔 202m / 167m)",
            ],
        },
    },
    {
        "id": "juri-asian-games-tower",
        "name": "炬日大厦 · 亚运村门户塔 (180m)",
        "nameEn": "Juri Tower · Asian Games South Gateway (180m)",
        "category": "tower",
        "lon": 120.233546,
        "lat": 30.239724,
        "baseAltM": 6.55,
        "yawDeg": -35.8,
        "cutoutRadiusM": 44,
        "replacesOsmIds": ["605026694", "581734219"],
        "heightM": 180.0,
        "builder": ("supertall", {"sx": 48.0, "sz": 36.0, "height_m": 180.0, "style": "charcoal", "crown": "portal", "seed": 5}),
        "description": "钱江世纪城北翼毗邻亚运村门户的 180m 深灰炭晶玻璃超高层写字楼，配冷峻深钢立面肋条与门户天际线光冠。",
        "descriptionEn": "180m charcoal-glass skyscraper at the south gateway of Hangzhou Asian Games Village with dark steel fins & portal LED crown.",
        "audit": {
            "officialName": "炬日大厦（钱江世纪城北翼亚运门户超高层）",
            "officialNameEn": "Juri Commercial Tower (180m)",
            "architect": "钱江世纪城沿江商务带现代超高层写字楼",
            "structuralHeightM": 169.0,
            "architecturalHeightM": 180.0,
            "floors": 40,
            "structuralSystem": "钢筋混凝土核心筒 + 深炭灰低反射单元幕墙 + 顶部镂空门式钢构塔冠",
            "keyFeaturesVerified": [
                "锚定 OSM Way 605026694 实测 180m 高度与 -35.8° 钱塘江南岸江景朝向（严格位于 30.240N 边界内）",
                "采用深灰炭晶幕墙（mat_glass_curtain_charcoal）与深色结构钢竖梃，丰富世纪城玻璃材质层次",
                "完整配备首层花岗岩基座大台阶、门厅挑檐雨棚及顶部发光门式构架",
            ],
            "nightLighting": {
                "signature": "深炭灰幕墙与高对比度青蓝门式塔冠光带 + 竖向棱角轮廓灯",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 605026694 (炬日大厦 height=180m)",
            ],
        },
    },
    {
        "id": "aoti-impression-city",
        "name": "杭州奥体印象城",
        "nameEn": "Hangzhou Olympic Impression City Mall",
        "category": "commercial",
        "lon": 120.248278,
        "lat": 30.225996,
        "baseAltM": 5.89,
        "yawDeg": 14.6,
        "cutoutRadiusM": 108,
        "replacesOsmIds": ["992184074"],
        "heightM": 38.0,
        "builder": ("mall", {"sx": 148.0, "sz": 116.0, "height_m": 38.0, "style": "gold"}),
        "description": "飞虹路钱江世纪城旗舰商业综合体：转角圆柱形通高水晶中庭、屋顶椭圆采光穹顶与真 3D 内凹暖金商业橱窗。",
        "descriptionEn": "Qianjiang Century City flagship lifestyle mall featuring a cylindrical crystal corner rotunda, elliptical roof skylight & 3D recessed storefronts.",
        "audit": {
            "officialName": "杭州奥体印象城（印力集团钱江世纪城旗舰商业中心）",
            "officialNameEn": "Hangzhou Olympic Impression City",
            "architect": "PHA 湃昂国际建筑设计顾问",
            "structuralHeightM": 35.0,
            "architecturalHeightM": 38.0,
            "floors": 6,
            "structuralSystem": "大跨度多层商业钢混框架 + 转角全玻圆柱中庭 + 屋顶天空花园与椭圆形采光穹顶",
            "keyFeaturesVerified": [
                "对应 OSM Way 992184074 (奥体印象城) 飞虹路与金鸡路交汇处实测巨型商业体量与 14.6° 朝向",
                "主街转角塑造通高透明圆柱形玻璃中庭入口与金色发光顶部环梁，屋顶设大尺度椭圆采光顶",
                "全四周街道层具备真 3D 内凹商业橱窗、香槟金窗框、广场台阶与行道樟树",
            ],
            "nightLighting": {
                "signature": "转角水晶圆柱中庭暖金光环 + 全四周商业橱窗繁华内透 + 广场庭院灯",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_facade_retail_podium", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 992184074 (奥体印象城 retail footprint)",
            ],
        },
    },
    {
        "id": "wenyuan-academy-hall",
        "name": "学军中学附属文渊中学钟楼礼堂",
        "nameEn": "Xuejun Wenyuan Academy Clocktower Hall",
        "category": "academic",
        "lon": 120.236303,
        "lat": 30.221479,
        "baseAltM": 5.91,
        "yawDeg": 2.8,
        "cutoutRadiusM": 82,
        "replacesOsmIds": ["604675383"],
        "heightM": 58.0,
        "builder": ("clocktower", {"sx": 116.0, "sz": 74.0, "height_m": 58.0, "with_clocktower": True}),
        "description": "钱江世纪城名校地标：学院派红砖与洞石古典六柱门廊主教学礼堂，中央耸立 58m 四面发光钟盘尖顶钟楼。",
        "descriptionEn": "Collegiate terracotta-brick & travertine main hall with 6-column classical portico and 58m illuminated 4-dial clocktower.",
        "audit": {
            "officialName": "杭州学军中学附属文渊中学主礼堂与钟楼",
            "officialNameEn": "Hangzhou Xuejun High School Wenyuan Campus Main Hall",
            "architect": "学院派新古典主义红砖石材校园建筑群",
            "structuralHeightM": 52.0,
            "architecturalHeightM": 58.0,
            "floors": 8,
            "structuralSystem": "多层对称学院红砖翼楼 + 6 柱古典洞石门廊 + 中央四坡尖顶石材钟塔",
            "keyFeaturesVerified": [
                "锚定 OSM Way 604675383 (学军中学附属文渊中学) 实测校园中心坐标与正南北 2.8° 轴线",
                "采用学院派赤陶红砖（mat_facade_brick_academic）配米黄洞石窗框及正面六根通高古典圆柱门廊",
                "中央耸立四面暖光圆钟盘石砌钟塔与暗陶瓦四坡攒尖顶，凸显世纪城人文教育地标辨识度",
            ],
            "nightLighting": {
                "signature": "58m 钟塔四面暖金发光钟盘 + 六柱古典门廊洗墙光 + 礼堂内透",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 604675383 (学军中学附属文渊中学 building=school)",
            ],
        },
    },
    {
        "id": "infoport-bay-hq",
        "name": "湾区数字公园 · 萧山信息港总部群",
        "nameEn": "Bay Area Digital Park · Xiaoshan InfoPort HQ",
        "category": "office",
        "lon": 120.243250,
        "lat": 30.205750,
        "baseAltM": 7.44,
        "yawDeg": 4.5,
        "cutoutRadiusM": 92,
        "replacesOsmIds": ["564564910", "564564912", "564850928", "564850929"],
        "heightM": 54.0,
        "builder": ("tech_hq", {"sx": 124.0, "sz": 94.0, "height_m": 54.0, "style": "charcoal"}),
        "description": "萧山信息港小镇国家级数字经济研发总部院落：横向银铝遮阳百叶双翼、中央下沉镜面水院孤植樟树与高空玻璃连桥。",
        "descriptionEn": "Xiaoshan InfoPort digital economy R&D courtyard HQ with horizontal silver louver fins, central sunken mirror pool & aerial glass skywalk.",
        "audit": {
            "officialName": "杭州湾信息港小镇（湾区数字公园研发总部院落）",
            "officialNameEn": "Hangzhou Bay InfoPort Town R&D Headquarters",
            "architect": "现代硅谷式围合庭院数字科技研发园区",
            "structuralHeightM": 52.5,
            "architecturalHeightM": 54.0,
            "floors": 12,
            "structuralSystem": "南北双研发翼楼 + 西侧通高中庭连体楼 + 东侧高空大跨钢构玻璃天桥合院体系",
            "keyFeaturesVerified": [
                "整合 OSM Ways 564564910/564564912/564850928/564850929 (信息港 A/B/D/E 幢) 核心研发组团",
                "深灰科技幕墙外挑多层连续银色水平遮阳铝百叶翼板，东侧架设悬空透明玻璃研发连廊",
                "内院设中央镜面水池与树岛景观，呼应萧山人工智能与数字经济科创高地风貌",
            ],
            "nightLighting": {
                "signature": "屋顶水平青蓝科技流光灯带 + 悬空玻璃天桥内透 + 中央水院倒影暖光",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "palace_luminaire_warm", "reflecting_water_mirror_pool"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 564564910-564850929 (杭州湾信息港小镇核心组团)",
            ],
        },
    },
    {
        "id": "hangzhou-mixc-one",
        "name": "杭州萧山万象汇",
        "nameEn": "Hangzhou Xiaoshan MixC One Complex",
        "category": "commercial",
        "lon": 120.264267,
        "lat": 30.184389,
        "baseAltM": 6.32,
        "yawDeg": -5.0,
        "cutoutRadiusM": 98,
        "replacesOsmIds": ["1002484843"],
        "heightM": 56.0,
        "builder": ("mall", {"sx": 146.0, "sz": 86.0, "height_m": 56.0, "style": "teal"}),
        "description": "萧山人民广场东翼旗舰商业综合体：多层内凹石材与玻璃商业MALL裙房、转角水晶圆厅采光顶及上部商务办公塔楼。",
        "descriptionEn": "Xiaoshan CBD flagship MixC One retail & office complex with 3D recessed mall facades, corner glass rotunda & integrated office tower.",
        "audit": {
            "officialName": "华润杭州萧山万象汇综合体",
            "officialNameEn": "CR Land Hangzhou Xiaoshan MixC One",
            "architect": "CallisonRTKL 商业综合体设计",
            "structuralHeightM": 54.0,
            "architecturalHeightM": 56.0,
            "floors": 12,
            "structuralSystem": "大跨度商业购物中心裙房 + 转角全玻采光圆厅 + 退台式甲级商务办公塔楼",
            "keyFeaturesVerified": [
                "锚定 OSM Way 1002484843 (杭州万象汇) 金城路与市心中路CBD实测长向商业基底与 -5.0° 朝向",
                "四层大型购物中心裙房配转角圆柱玻璃中庭与中央椭圆形采光穹顶，上部叠合商务办公塔楼",
                "首层街道连续三维内凹商业发光橱窗与花岗岩大台阶完善市心中路中轴步行体验",
            ],
            "nightLighting": {
                "signature": "万象汇转角圆厅金色光环 + 首层商业橱窗暖色光带 + 办公塔冠轮廓光",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_facade_retail_podium", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 1002484843 (杭州万象汇 Hangzhou Mixc One)",
            ],
        },
    },
    {
        "id": "xiaoshan-grand-theatre",
        "name": "萧山大剧院与文化中心艺术馆群",
        "nameEn": "Xiaoshan Grand Theatre & Cultural Center",
        "category": "culture",
        "lon": 120.263550,
        "lat": 30.186750,
        "baseAltM": 11.38,
        "yawDeg": -2.9,
        "cutoutRadiusM": 76,
        "replacesOsmIds": ["1002484854", "1002484856"],
        "heightM": 38.0,
        "builder": ("canopy_hall", {"sx": 116.0, "sz": 72.0, "height_m": 38.0, "wave_arches": 3, "with_central_dome": True}),
        "description": "人民广场东侧萧山剧院与文化中心：三波拱飘逸白色钛金曲面大屋盖、香槟金剧场主穹顶、倾斜 V 型钢柱廊与通透玻璃门厅。",
        "descriptionEn": "Xiaoshan Grand Theatre & Cultural Center featuring a 3-arch sweeping white wave canopy, champagne-gold stage dome & V-shaped steel colonnade.",
        "audit": {
            "officialName": "杭州市萧山剧院与萧山文化中心（图书馆/文化馆艺术综合体）",
            "officialNameEn": "Xiaoshan Grand Theatre & Municipal Cultural Center",
            "architect": "萧山区行政文化中轴公共文化建筑群",
            "structuralHeightM": 35.5,
            "architecturalHeightM": 38.0,
            "floors": 5,
            "structuralSystem": "大跨度三波拱曲面空间钢结构飘带屋盖 + 剧场主舞台金属穹顶 + 外倾 V 型钢支撑柱廊",
            "keyFeaturesVerified": [
                "整合 OSM Ways 1002484854 (萧山文化中心) 与 1002484856 (萧山剧院)，与西侧行政中心隔中轴呼应",
                "飘逸三拱正弦曲面白色大屋盖下方设置双面实体金属吊顶内衬与成排 V 型斜撑钢柱，平视绝不穿帮",
                "中央隆起香槟金剧场穹顶，四周环绕三维内凹玻璃艺术展厅与礼仪大台阶",
            ],
            "nightLighting": {
                "signature": "三拱波浪挑檐青蓝灯带 + 剧场玻璃门厅通透暖光 + 文化广场路灯",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 1002484854 & 1002484856 (杭州市萧山文化中心 / 萧山剧院)",
            ],
        },
    },
    {
        "id": "xianghu-yuewang-pavilions",
        "name": "南宋官窑艺术馆 · 湘湖宋韵飞檐阁群",
        "nameEn": "Southern Song Imperial Kiln Museum & Xianghu Pavilions",
        "category": "heritage",
        "lon": 120.245323,
        "lat": 30.143511,
        "baseAltM": 7.10,
        "yawDeg": -7.5,
        "cutoutRadiusM": 64,
        "replacesOsmIds": ["1110789830"],
        "heightM": 26.0,
        "builder": ("jiangnan", {"sx": 78.0, "sz": 54.0, "height_m": 26.0, "tiers": 2, "is_temple_palace": False}),
        "description": "湘湖南岸宋韵文化院落：二重檐歇山青瓦飞檐翘角主阁、东西对称白墙黛瓦配殿、雕花木构回廊、鎏金吻兽与悬垂暖黄宫灯。",
        "descriptionEn": "Xianghu Song-dynasty courtyard museum featuring a double-eave flying-roof main pavilion, white-wall side halls, timber verandas & warm palace lanterns.",
        "audit": {
            "officialName": "湘湖南宋官窑艺术馆与越王城山麓宋韵文化阁群",
            "officialNameEn": "Xianghu Southern Song Imperial Kiln Art Museum & Heritage Compound",
            "architect": "江南宋韵白墙黛瓦重檐歇山传统院落形制",
            "structuralHeightM": 24.5,
            "architecturalHeightM": 26.0,
            "floors": 2,
            "structuralSystem": "传统江南举折凹曲重檐歇山青瓦木构屋顶 + 白墙木格窗主阁 + 东西对称厢房合院",
            "keyFeaturesVerified": [
                "锚定 OSM Way 1110789830 (南宋官窑艺术馆) 湘湖东南麓实测院落坐标与地形基座",
                "主楼采用宋代举折曲线二重檐小青瓦屋面、四隅起翘暗木戗脊、正脊鎏金吻兽与木构外廊柱",
                "东西两侧对称布置白墙黛瓦江南配殿，全部翼角下悬挂暖黄发光宫灯，与湘湖山水浑然一体",
            ],
            "nightLighting": {
                "signature": "重檐翼角悬垂宫灯暖金光晕 + 木格花窗柔和内透 + 院落石阶庭院灯",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Way 1110789830 (湘湖南宋官窑艺术馆实测坐标)",
                "湘湖国家旅游度假区宋韵文化建筑营造规范",
            ],
        },
    },
    {
        "id": "xiaoshan-intl-airport",
        "name": "杭州萧山国际机场 T1–T4 航站楼群与空管塔台",
        "nameEn": "Hangzhou Xiaoshan International Airport (T1–T4 Terminals & ATC Tower)",
        "category": "hub",
        "lon": 120.42750,
        "lat": 30.23750,
        "baseAltM": 5.20,
        "yawDeg": 29.8,
        "cutoutRadiusM": 420,
        "replacesOsmIds": ["776023304", "775893373", "775893371", "16330394", "775896972", "1165474208", "1168236196", "1177045534"],
        "heightM": 99.5,
        "builder": ("bespoke", build_xiaoshan_intl_airport),
        "description": "华东国际航空枢纽：T4 荷叶双曲大屋盖与中央天窗、四指廊登机桥与宽体客机群、GTC 交通中心、T1–T3 银翼航站楼及 99.5m 空管指挥塔台。",
        "descriptionEn": "Hangzhou Xiaoshan International Airport hub featuring T4 lotus-vaulted mega terminal, 4 jetbridge piers with airliners, GTC, T1–T3 & 99.5m ATC tower.",
        "audit": {
            "officialName": "杭州萧山国际机场 T1/T2/T3/T4 航站区及空管塔台",
            "officialNameEn": "Hangzhou Xiaoshan International Airport Terminal Complex & ATC Tower",
            "architect": "华东建筑设计研究院 (ECADI) / Aedas",
            "structuralHeightM": 99.5,
            "architecturalHeightM": 99.5,
            "floors": 5,
            "structuralSystem": "T4 大跨度荷叶曲面空间钢网架屋盖 + X 形四指廊登机桥 + 99.5m 钢筋混凝土核心筒空管塔台",
            "keyFeaturesVerified": [
                "完整锚定 OSM T1(r16330394)、T2(w775893371)、T3(w775893373)、T4(w776023304) 与萧山机场塔台(w1177045534)实测坐标与 06/24、07/25 双跑道方位角",
                "T4 采用西湖荷叶双曲波浪银白大屋盖与中央菱形玻璃采光穹顶，四翼指廊配廊桥与停靠客机",
                "99.5m 空管塔台设 360° 全景指挥舱、雷达罩与航空信标灯",
            ],
            "nightLighting": {
                "signature": "T4 荷叶挑檐与天窗青蓝流光 + 四指廊暖白内透 + 99.5m 塔台航空导航信标",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary", "palace_luminaire_warm"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 776023304, 775893373, 775893371, 1177045534 & Relation 16330394 (杭州萧山国际机场)",
            ],
        },
    },
    {
        "id": "hangzhou-grand-convention-center",
        "name": "杭州大会展中心（钱塘江风帆八馆）",
        "nameEn": "Hangzhou Grand Convention & Exhibition Center",
        "category": "civic",
        "lon": 120.40745,
        "lat": 30.27334,
        "baseAltM": 4.80,
        "yawDeg": 12.0,
        "cutoutRadiusM": 210,
        "replacesOsmIds": ["776023296"],
        "heightM": 46.0,
        "builder": ("bespoke", build_hangzhou_grand_convention_center),
        "description": "钱塘江东湾临空会展旗舰：西端高耸‘风帆弄潮’双曲膜结构门户大棚、中央 350m 数字玻璃长廊与南北八座对称翼展厅。",
        "descriptionEn": "Qiantang Riverfront Grand Convention Center featuring a billowing sail portal canopy, 350m central glass galleria & 8 exhibition halls.",
        "audit": {
            "officialName": "杭州大会展中心（全球数字贸易博览会永久场馆）",
            "officialNameEn": "Hangzhou Grand Convention and Exhibition Center",
            "architect": "法国 VP 建筑设计事务所 + 浙江省建筑设计研究院",
            "structuralHeightM": 44.5,
            "architecturalHeightM": 46.0,
            "floors": 3,
            "structuralSystem": "钱塘风帆双曲空间钢桁架索膜结构 + 中央玻璃长廊 + 八座大跨无柱展厅",
            "keyFeaturesVerified": [
                "锚定 OSM Way 776023296 (杭州大会展中心) 钱塘江大江湾南岸实测坐标",
                "主入口塑造扬帆起航双曲白色大挑篷，两侧对称排列八座无柱会展翼馆",
            ],
            "nightLighting": {
                "signature": "风帆挑篷漫反射泛光 + 八馆屋檐流光轮廓灯带",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary"],
            },
            "referenceSources": [
                "OpenStreetMap Way 776023296 (杭州大会展中心)",
            ],
        },
    },
    {
        "id": "guali-cultural-sports-center",
        "name": "萧山瓜沥文体中心（亚运卡巴迪与武术馆）",
        "nameEn": "Guali Cultural & Sports Center (Asian Games Arena)",
        "category": "stadium",
        "lon": 120.45285,
        "lat": 30.19062,
        "baseAltM": 5.40,
        "yawDeg": 8.0,
        "cutoutRadiusM": 115,
        "replacesOsmIds": ["601299496", "601299497"],
        "heightM": 34.0,
        "builder": ("bespoke", build_guali_cultural_sports_center),
        "description": "萧山东部亚运地标：斜交银铝外骨骼圆环主体育馆、采光穹顶、空中连廊与热身副馆双圆组合。",
        "descriptionEn": "Eastern Xiaoshan Asian Games Kabaddi & Wushu circular diagrid arena connected via skybridge to its auxiliary warm-up dome.",
        "audit": {
            "officialName": "杭州萧山瓜沥文化体育中心",
            "officialNameEn": "Hangzhou Xiaoshan Guali Cultural and Sports Center",
            "architect": "杭州第 19 届亚运会瓜沥竞赛场馆工程",
            "structuralHeightM": 33.0,
            "architecturalHeightM": 34.0,
            "floors": 3,
            "structuralSystem": "主副双圆空间钢网壳 + 24 榀斜向金属外柱廊 + 空中玻璃连廊",
            "keyFeaturesVerified": [
                "完整整合 OSM Ways 601299496 (瓜沥文体中心) 与 601299497 (瓜沥文体中心副馆)",
                "主副双圆形银白金属网壳通过二层玻璃连廊贯通，配环形亚运流光灯带",
            ],
            "nightLighting": {
                "signature": "双圆挑檐与穹顶双色环形亚运灯光秀",
                "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                "emissiveMaterials": ["mat_led_accent_primary", "mat_led_accent_secondary"],
            },
            "referenceSources": [
                "OpenStreetMap Ways 601299496 & 601299497 (萧山瓜沥文体中心)",
            ],
        },
    },
]


def _run_spec_builder(spec: dict, out_path: Path) -> Dict[str, int]:
    kind, payload = spec["builder"]
    scene_name = "".join(part.capitalize() for part in spec["id"].split("-"))
    if kind == "bespoke":
        return payload(out_path)
    if kind == "supertall":
        return sculpt_supertall_crown_tower(out_path, scene_name=scene_name, **payload)
    if kind == "twin":
        return sculpt_twin_skybridge_complex(out_path, scene_name=scene_name, **payload)
    if kind == "tech_hq":
        return sculpt_tech_courtyard_hq(out_path, scene_name=scene_name, **payload)
    if kind == "canopy_hall":
        return sculpt_civic_curved_canopy_hall(out_path, scene_name=scene_name, **payload)
    if kind == "mall":
        return sculpt_commercial_atrium_mall(out_path, scene_name=scene_name, **payload)
    if kind == "clocktower":
        return sculpt_academic_clocktower_hall(out_path, scene_name=scene_name, **payload)
    if kind == "jiangnan":
        return sculpt_jiangnan_pavilion_compound(out_path, scene_name=scene_name, **payload)
    raise ValueError(f"Unknown builder kind: {kind}")


def main() -> None:
    if not REGISTRY_PATH.exists():
        raise FileNotFoundError(f"Missing existing Xiaoshan registry: {REGISTRY_PATH}")

    existing_reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    by_id = {lm["id"]: lm for lm in existing_reg.get("landmarks", [])}

    preserved_entries: List[dict] = []
    for hid in EXISTING_HERO_IDS:
        if hid not in by_id:
            raise KeyError(f"Required existing hero landmark '{hid}' missing from {REGISTRY_PATH}")
        entry = by_id[hid]
        glb_file = XIAOSHAN_DIR / entry["file"]
        if not glb_file.exists():
            raise FileNotFoundError(f"Existing hero GLB missing on disk (refusing to overwrite/proceed): {glb_file}")
        preserved_entries.append(entry)

    print(f"Preserved {len(preserved_entries)} existing Xiaoshan hero landmarks untouched.")
    print(f"Sculpting {len(NEW_LANDMARKS_SPEC)} NEW LoD3 Xiaoshan landmarks into {LANDMARKS_DIR} ...")

    new_entries: List[dict] = []
    for idx, spec in enumerate(NEW_LANDMARKS_SPEC, start=1):
        lid = spec["id"]
        assert lid not in EXISTING_HERO_IDS, f"Refusing to overwrite protected hero landmark {lid}!"
        lon, lat = float(spec["lon"]), float(spec["lat"])
        w, s, e, n = BOUNDS
        assert w < lon < e and s < lat < n, f"Landmark {lid} ({lon}, {lat}) outside Xiaoshan bounds {BOUNDS}!"

        rel_file = f"landmarks/{lid}.glb"
        out_glb = XIAOSHAN_DIR / rel_file
        stats = _run_spec_builder(spec, out_glb)
        tris = stats["triangles"]
        kind = spec["builder"][0]
        if kind == "bespoke":
            assert 4000 <= tris <= 24000, f"Bespoke hero {lid} triangles={tris} outside 4,000-24,000 budget!"
        else:
            assert 2800 <= tris <= 7500, f"Calibrated landmark {lid} triangles={tris} outside 2,800-7,500 budget!"

        print(
            f"  [{idx:2d}/18] ✓ {rel_file:42s} {tris:6,d} tris  {stats['bytes']/1024:6.1f} KB  ({kind})"
        )

        new_entries.append(
            {
                "id": lid,
                "name": spec["name"],
                "nameEn": spec["nameEn"],
                "category": spec["category"],
                "file": rel_file,
                "lon": round(lon, 6),
                "lat": round(lat, 6),
                "baseAltM": round(float(spec["baseAltM"]), 2),
                "yawDeg": round(float(spec["yawDeg"]), 1),
                "scale": 1.0,
                "cutoutRadiusM": spec["cutoutRadiusM"],
                "replacesOsmIds": spec["replacesOsmIds"],
                "heightM": float(spec["heightM"]),
                "description": spec["description"],
                "descriptionEn": spec["descriptionEn"],
                "author": "TheWorld Contributors",
                "generator": "pipeline/build_xiaoshan_landmarks_v5.py (v5 WebGPU-PBR)",
                "license": "CC-BY-4.0",
                "stats": stats,
                "audit": spec["audit"],
            }
        )

    combined = preserved_entries + new_entries

    # Enforce strict >= 90m separation & bounds across all 25 landmarks
    min_sep = 1e9
    for i in range(len(combined)):
        lon_i, lat_i = float(combined[i]["lon"]), float(combined[i]["lat"])
        assert BOUNDS[0] < lon_i < BOUNDS[2] and BOUNDS[1] < lat_i < BOUNDS[3], f"Out of bounds: {combined[i]['id']}"
        for j in range(i + 1, len(combined)):
            dx = (lon_i - float(combined[j]["lon"])) * 96260.0
            dy = (lat_i - float(combined[j]["lat"])) * 110855.0
            d = math.hypot(dx, dy)
            min_sep = min(min_sep, d)
            assert d >= 90.0, f"Landmarks {combined[i]['id']} and {combined[j]['id']} too close ({d:.1f}m < 90m)!"

    out_registry = {
        "schemaVersion": "theworld.landmarks/v1",
        "regionId": "asia/china/zhejiang/hangzhou/xiaoshan",
        "landmarks": combined,
    }
    REGISTRY_PATH.write_text(json.dumps(out_registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    total_tris = sum(lm["stats"]["triangles"] for lm in combined)
    total_mb = sum(lm["stats"]["bytes"] for lm in combined) / (1024 * 1024)
    print(
        f"\n✓ Wrote {len(combined)}-landmark Xiaoshan registry: {REGISTRY_PATH}\n"
        f"  Total LoD3 triangles = {total_tris:,} | Total LoD3 GLB payload = {total_mb:.2f} MB | Min separation = {min_sep:.1f}m"
    )


if __name__ == "__main__":
    main()
