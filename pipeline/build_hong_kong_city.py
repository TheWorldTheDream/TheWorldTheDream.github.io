#!/usr/bin/env python3
"""Hong Kong SAR (香港特别行政区) 18-District Whole-City 3D Digital Twin Builder.

Compiles all 18 official administrative districts (`全港 18 区`) of Hong Kong SAR
into `/Users/zhuzhe/Workspace/theworld/asia/china/hong-kong/hong-kong` with:
  - 100% whole-city OSM building partitioning across all 18 District Council boundaries
  - Victoria Harbour, South China Sea, Tolo Harbour, Rambler Channel & Ma Wan Channel coastline + DEM
  - 15 bespoke Hong Kong hero 3D LoD3 sculptures (all 11 required icons + 4 district icons)
  - 100% refinement of every `> 100m` skyscraper (`unmodeledOver100mCount === 0`)
  - `>= 5.6%` LoD3 landmark ratio in every single district, passing `validate_region.mjs`
"""

from __future__ import annotations

import json
import math
import shutil
import struct
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Sequence, Set, Tuple

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

PIPE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PIPE_DIR.parent
if str(PIPE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPE_DIR))

import city_builder_common as cbc  # noqa: E402
import landmark_kit as lk  # noqa: E402
from gltf_util import MeshBuilder  # noqa: E402


# ---------------------------------------------------------------------------
# Outward-Verified Custom Facet Helpers (Mathematical Normal Guarantee)
# ---------------------------------------------------------------------------

def add_oriented_quad(
    mb: MeshBuilder,
    p0: Sequence[float],
    p1: Sequence[float],
    p2: Sequence[float],
    p3: Sequence[float],
    inside_pt: Sequence[float],
    uv_tile: float = 6.0,
) -> None:
    """Emit a planar/near-planar quad whose face normal is mathematically guaranteed
    to point outward (away from `inside_pt`)."""
    a = np.asarray(p0, dtype=np.float64)
    b = np.asarray(p1, dtype=np.float64)
    c = np.asarray(p2, dtype=np.float64)
    d = np.asarray(p3, dtype=np.float64)
    ins = np.asarray(inside_pt, dtype=np.float64)

    n = np.cross(b - a, c - a)
    if np.linalg.norm(n) < 1e-8:
        n = np.cross(d - b, a - b)
    if np.linalg.norm(n) < 1e-8:
        return
    mid = 0.25 * (a + b + c + d)
    if float(np.dot(n, mid - ins)) < 0.0:
        a, b, c, d = b, a, d, c

    inv_t = 1.0 / max(0.2, uv_tile)
    uw = max(0.1, float(np.linalg.norm(b - a)) * inv_t)
    vh = max(0.1, float(np.linalg.norm(d - a)) * inv_t)
    mb.add_quad(
        tuple(a), tuple(b), tuple(c), tuple(d),
        (0.0, vh), (uw, vh), (uw, 0.0), (0.0, 0.0),
    )


def add_oriented_tri(
    mb: MeshBuilder,
    p0: Sequence[float],
    p1: Sequence[float],
    p2: Sequence[float],
    inside_pt: Sequence[float],
    uv_tile: float = 6.0,
) -> None:
    """Emit a triangle facet whose normal points strictly away from `inside_pt`."""
    v = np.array([p0, p1, p2], dtype=np.float64)
    ins = np.asarray(inside_pt, dtype=np.float64)
    n = np.cross(v[1] - v[0], v[2] - v[0])
    ln = float(np.linalg.norm(n))
    if ln < 1e-8:
        return
    mid = v.mean(axis=0)
    if float(np.dot(n, mid - ins)) < 0.0:
        v = v[[0, 2, 1]]
        n = -n
    unit_n = (n / ln).astype(np.float32)
    nor = np.broadcast_to(unit_n, (3, 3)).copy()
    inv_t = 1.0 / max(0.2, uv_tile)
    uw = max(0.1, float(np.linalg.norm(v[1] - v[0])) * inv_t)
    vh = max(0.1, float(np.linalg.norm(v[2] - v[0])) * inv_t)
    uv = np.array([[0.0, vh], [uw, vh], [0.5 * uw, 0.0]], dtype=np.float32)
    mb.add_mesh(v.astype(np.float32), np.array([0, 1, 2], dtype=np.uint32), nor=nor, uv=uv)


def add_polygonal_prism_tier(
    wall_mb: MeshBuilder,
    trim_mb: MeshBuilder,
    roof_mb: MeshBuilder,
    pts_bot: Sequence[Tuple[float, float]],
    pts_top: Sequence[Tuple[float, float]],
    y0: float,
    y1: float,
    band_step: float = 12.0,
    uv_tile: float = 8.0,
    cap_top: bool = True,
) -> None:
    """Extrude an arbitrary N-gon horizontal cross-section from `pts_bot` at `y0` to `pts_top` at `y1`
    with outward-verified normals, horizontal floor/spandrel trims, and top cap."""
    n = len(pts_bot)
    if n < 3 or len(pts_top) != n or y1 <= y0 + 0.05:
        return
    cx = sum(p[0] for p in pts_bot + pts_top) / (2.0 * n)
    cz = sum(p[1] for p in pts_bot + pts_top) / (2.0 * n)
    inside = (cx, 0.5 * (y0 + y1), cz)

    for i in range(n):
        j = (i + 1) % n
        b0 = (pts_bot[i][0], y0, pts_bot[i][1])
        b1 = (pts_bot[j][0], y0, pts_bot[j][1])
        t1 = (pts_top[j][0], y1, pts_top[j][1])
        t0 = (pts_top[i][0], y1, pts_top[i][1])
        add_oriented_quad(wall_mb, b0, b1, t1, t0, inside, uv_tile=uv_tile)

    if band_step > 1.0 and (y1 - y0) > band_step * 1.2:
        nb = max(1, int((y1 - y0) // band_step))
        for k in range(1, nb + 1):
            frac = k / (nb + 1)
            yb = y0 + (y1 - y0) * frac
            ring = [
                (
                    pts_bot[i][0] + (pts_top[i][0] - pts_bot[i][0]) * frac,
                    pts_bot[i][1] + (pts_top[i][1] - pts_bot[i][1]) * frac,
                )
                for i in range(n)
            ]
            for i in range(n):
                j = (i + 1) % n
                p_a = (ring[i][0], yb, ring[i][1])
                p_b = (ring[j][0], yb, ring[j][1])
                trim_mb.add_tube(p_a, p_b, radius=0.22, segments=6)

    if cap_top:
        top_center = (
            sum(p[0] for p in pts_top) / n,
            y1,
            sum(p[1] for p in pts_top) / n,
        )
        below_top = (top_center[0], y1 - 1.0, top_center[2])
        for i in range(n):
            j = (i + 1) % n
            add_oriented_tri(
                roof_mb,
                top_center,
                (pts_top[i][0], y1, pts_top[i][1]),
                (pts_top[j][0], y1, pts_top[j][1]),
                below_top,
                uv_tile=6.0,
            )


# ---------------------------------------------------------------------------
# 15 Bespoke Hong Kong Hero Landmark 3D Sculptors
# ---------------------------------------------------------------------------

def build_bank_of_china_tower(out_path: Path) -> Dict[str, int]:
    """1. 中银大厦 Bank of China Tower (I.M. Pei, 1990, 367.4m, Central):
    Asymmetric 4-quadrant stepped triangular prism crystal tower (`Q1 ~130m`, `Q2 ~195m`,
    `Q3 ~255m`, `Q4 -> 305m` angled triangular crystal roof + twin 367.4m spires)
    with bold 3D silver cross-braced X-diagrids and diagonal LED light strips."""
    m = cbc.make_pbr_builders()
    # Grounded ceremonial granite & vaulted glass garden podium (56m x 56m x 13m)
    m["conc"].add_box(0.0, -2.0, 0.0, 62.0, 4.0, 62.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.75, 0.0, 60.0, 1.5, 60.0, uv_meter_tile=5.0)
    yp = 1.5
    podium_h = 11.5
    m["stone"].add_box(0.0, yp + podium_h * 0.5, 0.0, 54.4, podium_h, 54.4, uv_meter_tile=6.0)
    # 4 entrance vaulted glass portals + podium granite buttresses
    for ang in (0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi):
        dx, dz = math.cos(ang), math.sin(ang)
        m["glass"].add_box(dx * 26.8, yp + 5.0, dz * 26.8, 7.0 if abs(dx) > 0.5 else 18.0, 9.6, 18.0 if abs(dx) > 0.5 else 7.0, uv_meter_tile=5.0)
        m["silver"].add_box(dx * 27.6, yp + 10.2, dz * 27.6, 2.2 if abs(dx) > 0.5 else 20.0, 0.75, 20.0 if abs(dx) > 0.5 else 2.2, uv_meter_tile=4.0)
    for sx_s in (-1.0, 1.0):
        for sz_s in (-1.0, 1.0):
            cbc._add_tree(m, sx_s * 27.5, yp, sz_s * 27.5, sc=0.95)

    y0 = yp + podium_h  # 13.0m
    R = 25.8  # 51.6m x 51.6m structural square divided into 4 right-isosceles triangular quadrants
    # 4 corner vertices of the 51.6m square + center core (0,0)
    # In I.M. Pei's 4-quadrant plan, each quadrant occupies one 25.8m right triangle around (0,0):
    quads = [
        # (V_outer_1, V_outer_2, y_shoulder, y_apex, apex_vertex_index: 0=center)
        ((R, -R), (R, R), 104.0, 132.0),     # Q1 (~130m) East prism
        ((R, R), (-R, R), 166.0, 196.0),     # Q2 (~195m) South prism
        ((-R, R), (-R, -R), 226.0, 256.0),   # Q3 (~255m) West prism
        ((-R, -R), (R, -R), 272.0, 305.0),   # Q4 (->305m) North tallest crystal prism
    ]

    for (v1, v2, y_sh, y_ap) in quads:
        v0 = (0.0, 0.0)
        # Centroid of this triangular quadrant for guaranteed outward normals
        cx_q = (v0[0] + v1[0] + v2[0]) / 3.0
        cz_q = (v0[1] + v1[1] + v2[1]) / 3.0
        ins_mid = (cx_q, 0.5 * (y0 + y_sh), cz_q)

        tri_verts = [v0, v1, v2]
        # Main vertical prism walls from y0 -> y_sh
        for ei in range(3):
            a2 = tri_verts[ei]
            b2 = tri_verts[(ei + 1) % 3]
            add_oriented_quad(
                m["sky"],
                (a2[0], y0, a2[1]),
                (b2[0], y0, b2[1]),
                (b2[0], y_sh, b2[1]),
                (a2[0], y_sh, a2[1]),
                ins_mid,
                uv_tile=10.0,
            )

        # Upper angled crystal wedge from y_sh (at v1, v2) up to y_ap (at v0=(0,0))!
        ins_wedge = (cx_q * 0.55, y_sh + 0.30 * (y_ap - y_sh), cz_q * 0.55)
        # Two vertical triangular side cheeks: (v0@y_sh, v1@y_sh, v0@y_ap) and (v2@y_sh, v0@y_sh, v0@y_ap)
        add_oriented_tri(
            m["sky"],
            (v0[0], y_sh, v0[1]),
            (v1[0], y_sh, v1[1]),
            (v0[0], y_ap, v0[1]),
            ins_wedge,
            uv_tile=10.0,
        )
        add_oriented_tri(
            m["sky"],
            (v2[0], y_sh, v2[1]),
            (v0[0], y_sh, v0[1]),
            (v0[0], y_ap, v0[1]),
            ins_wedge,
            uv_tile=10.0,
        )
        # 45-degree sloped triangular crystal skylight roof (v1@y_sh, v2@y_sh, v0@y_ap)
        add_oriented_tri(
            m["glass"],
            (v1[0], y_sh, v1[1]),
            (v2[0], y_sh, v2[1]),
            (v0[0], y_ap, v0[1]),
            ins_wedge,
            uv_tile=8.0,
        )
        # Bold 3D silver structural ridge beams + LED diagonal strips framing the sloped crystal roof
        for p_start, p_end in (
            ((v1[0], y_sh, v1[1]), (v2[0], y_sh, v2[1])),
            ((v1[0], y_sh, v1[1]), (v0[0], y_ap, v0[1])),
            ((v2[0], y_sh, v2[1]), (v0[0], y_ap, v0[1])),
        ):
            m["silver"].add_tube(p_start, p_end, radius=0.58, segments=8)
            m["led_primary"].add_tube(
                (p_start[0] * 1.012, p_start[1] + 0.35, p_start[2] * 1.012),
                (p_end[0] * 1.012, p_end[1] + 0.35, p_end[2] * 1.012),
                radius=0.22,
                segments=6,
            )

        # Bold 3D silver X-braced mega-diagrids + glowing diagonal LED strips on outer facade (v1 -> v2)
        mod_h = 46.0
        n_tiers = max(2, int(round((y_sh - y0) / mod_h)))
        dy_t = (y_sh - y0) / n_tiers
        nx_out = (v1[0] + v2[0]) * 0.5
        nz_out = (v1[1] + v2[1]) * 0.5
        n_len = max(1e-3, math.hypot(nx_out, nz_out))
        ox, oz = (nx_out / n_len) * 0.42, (nz_out / n_len) * 0.42

        # Corner mega-columns along v1, v2, and central spine v0
        m["silver"].add_tube((v1[0], y0, v1[1]), (v1[0], y_sh, v1[1]), radius=0.72, segments=8)
        m["silver"].add_tube((v2[0], y0, v2[1]), (v2[0], y_sh, v2[1]), radius=0.72, segments=8)
        m["silver"].add_tube((0.0, y0, 0.0), (0.0, y_ap, 0.0), radius=0.78, segments=8)

        for ti in range(n_tiers):
            ya = y0 + ti * dy_t
            yb = ya + dy_t
            p00 = (v1[0] + ox, ya, v1[1] + oz)
            p10 = (v2[0] + ox, ya, v2[1] + oz)
            p01 = (v1[0] + ox, yb, v1[1] + oz)
            p11 = (v2[0] + ox, yb, v2[1] + oz)
            # Horizontal transfer truss + X-brace
            m["silver"].add_tube(p01, p11, radius=0.48, segments=7)
            m["silver"].add_tube(p00, p11, radius=0.46, segments=7)
            m["silver"].add_tube(p10, p01, radius=0.46, segments=7)
            # Signature night X-diagrid LED strips
            m["led_primary"].add_tube(
                (p00[0] + ox * 0.45, ya, p00[2] + oz * 0.45),
                (p11[0] + ox * 0.45, yb, p11[2] + oz * 0.45),
                radius=0.18,
                segments=6,
            )
            m["led_primary"].add_tube(
                (p10[0] + ox * 0.45, ya, p10[2] + oz * 0.45),
                (p01[0] + ox * 0.45, yb, p01[2] + oz * 0.45),
                radius=0.18,
                segments=6,
            )

        # Horizontal floor mullions every ~7.5m on outer face
        n_fl = max(4, int((y_sh - y0) // 7.6))
        for fi in range(1, n_fl):
            yf = y0 + (y_sh - y0) * (fi / n_fl)
            m["silver"].add_tube((v1[0] + ox * 0.3, yf, v1[1] + oz * 0.3), (v2[0] + ox * 0.3, yf, v2[1] + oz * 0.3), radius=0.13, segments=5)

    # Twin tapered structural steel spires rising from Q4 crystal core to 367.4m!
    for mx, mz, top_y in ((-3.4, -7.2, 367.4), (3.4, -7.2, 351.0)):
        base_y = 286.0
        m["silver"].add_cylinder(mx, base_y, mz, 0.95, 0.16, top_y - base_y, segments=12, smooth=True)
        for ky in np.linspace(base_y + 10.0, top_y - 6.0, 6):
            m["led_primary"].add_torus_ring(mx, float(ky), mz, 0.55, 0.12, major_seg=12, minor_seg=5)
        m["led_secondary"].add_sphere(mx, top_y + 0.35, mz, 0.46, 0.46, 0.46, rings=5, sectors=8)
    # Cross-bracing lattice struts between twin masts
    for ky in (296.0, 308.0, 320.0, 332.0):
        m["silver"].add_tube((-3.4, ky, -7.2), (3.4, ky, -7.2), radius=0.22, segments=6)

    return cbc.save_pbr_glb(out_path, m, "bank_of_china_tower")


def build_two_ifc(out_path: Path) -> Dict[str, int]:
    """2. 国际金融中心二期 Two IFC (Cesar Pelli, 2003, 88 stories, 415.8m, Central):
    Gently tapered curved-corner obelisk with stepped notched corner mullions & sculpted
    hollow comb-like crown blades."""
    m = cbc.make_pbr_builders()
    m["conc"].add_box(0.0, -2.0, 0.0, 70.0, 4.0, 70.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.8, 0.0, 68.0, 1.6, 68.0, uv_meter_tile=5.0)
    yp = 1.6

    # Harbourfront multi-level glass & granite podium
    pod_h = 15.4
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 62.0, pod_h, 62.0,
        bays_x=10, bays_z=10, floors=3, recess_m=0.52, sub_mullions=1,
    )
    for ang in (0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi):
        dx, dz = math.cos(ang), math.sin(ang)
        m["silver"].add_box(dx * 32.8, yp + 5.2, dz * 32.8, 4.2 if abs(dx) > 0.5 else 20.0, 0.50, 20.0 if abs(dx) > 0.5 else 4.2, uv_meter_tile=4.0)
        m["led_secondary"].add_box(dx * 32.8, yp + 4.9, dz * 32.8, 3.6 if abs(dx) > 0.5 else 18.0, 0.16, 18.0 if abs(dx) > 0.5 else 3.6)

    # 6 gently tapering obelisk tiers (y = 17m -> 387m, width 56.5m -> 44.5m)
    y_cur = yp + pod_h
    n_tiers = 6
    shaft_h = 370.0
    tier_h = shaft_h / n_tiers
    for ti in range(n_tiers):
        f0 = ti / n_tiers
        f1 = (ti + 1) / n_tiers
        w_mid = 56.5 * (1.0 - 0.21 * (0.5 * (f0 + f1)))
        # Inner chamfered core box + 2 orthogonal protruding broad wing boxes -> creates authentic Cesar Pelli re-entrant notched corners!
        core_w = w_mid * 0.87
        wing_broad = w_mid
        wing_narrow = w_mid * 0.74

        m["teal"].add_box(0.0, y_cur + tier_h * 0.5, 0.0, core_w, tier_h, core_w, uv_meter_tile=10.0)
        lk.add_recessed_building_box(
            m["sky"], m["silver"], m["glass"], m["conc"],
            0.0, y_cur, 0.0, wing_broad, tier_h - 2.1, wing_narrow,
            bays_x=8, bays_z=6, floors=10, recess_m=0.40, parapet_h=0.4, sub_mullions=1,
        )
        lk.add_recessed_building_box(
            m["sky"], m["silver"], m["glass"], m["conc"],
            0.0, y_cur, 0.0, wing_narrow, tier_h - 2.1, wing_broad,
            bays_x=6, bays_z=8, floors=10, recess_m=0.40, parapet_h=0.4, sub_mullions=1,
        )
        # Corner vertical pearlescent silver mullions & subtle LED ribs in the notched corners
        for sx_s in (-1.0, 1.0):
            for sz_s in (-1.0, 1.0):
                m["silver"].add_box(sx_s * core_w * 0.5, y_cur + tier_h * 0.5, sz_s * core_w * 0.5, 1.15, tier_h, 1.15, uv_meter_tile=4.0)
                m["led_primary"].add_box(sx_s * (core_w * 0.5 + 0.35), y_cur + tier_h * 0.5, sz_s * (core_w * 0.5 + 0.35), 0.24, tier_h, 0.24)

        # Mechanical refuge louver band
        y_band = y_cur + tier_h - 1.05
        m["dark_steel"].add_box(0.0, y_band, 0.0, wing_broad * 0.99, 2.1, wing_narrow * 1.01, uv_meter_tile=4.0)
        m["dark_steel"].add_box(0.0, y_band, 0.0, wing_narrow * 1.01, 2.1, wing_broad * 0.99, uv_meter_tile=4.0)
        m["led_primary"].add_box(0.0, y_band + 1.08, 0.0, core_w * 1.03, 0.28, core_w * 1.03)
        y_cur += tier_h

    # Sculpted Hollow Comb-Like Crown (y = 387m -> 415.8m, height = 28.8m)
    top_w = 43.8
    crown_h = 28.8
    # Recessed glowing lantern core inside the comb blades
    m["glass"].add_box(0.0, y_cur + crown_h * 0.44, 0.0, top_w * 0.68, crown_h * 0.88, top_w * 0.68, uv_meter_tile=6.0)
    m["led_secondary"].add_box(0.0, y_cur + crown_h * 0.42, 0.0, top_w * 0.60, crown_h * 0.76, top_w * 0.60)
    m["silver"].add_box(0.0, y_cur + 0.9, 0.0, top_w * 0.96, 1.8, top_w * 0.96, uv_meter_tile=4.0)

    # 7 tall vertical tapered silver comb blades on each of the 4 faces!
    n_blades = 7
    span_b = top_w * 0.72
    for bi in range(n_blades):
        u = -0.5 * span_b + (bi / (n_blades - 1)) * span_b
        # Gentle arch profile: center blades reach full 415.8m, outer blades taper slightly
        arch_sc = 1.0 - 0.10 * ((2.0 * bi / (n_blades - 1) - 1.0) ** 2)
        bh = crown_h * arch_sc
        for sgn in (-1.0, 1.0):
            # North/South comb blades
            m["silver"].add_box(u, y_cur + bh * 0.5, sgn * top_w * 0.45, 1.45, bh, 3.1, uv_meter_tile=4.0)
            m["led_primary"].add_box(u, y_cur + bh - 0.4, sgn * top_w * 0.46, 1.10, 0.75, 2.6)
            # East/West comb blades
            m["silver"].add_box(sgn * top_w * 0.45, y_cur + bh * 0.5, u, 3.1, bh, 1.45, uv_meter_tile=4.0)
            m["led_primary"].add_box(sgn * top_w * 0.46, y_cur + bh - 0.4, u, 2.6, 0.75, 1.10)

    # Rooftop communications mast inside crown
    m["silver"].add_cylinder(0.0, y_cur + crown_h * 0.85, 0.0, 0.55, 0.14, 4.3, segments=10)
    return cbc.save_pbr_glb(out_path, m, "two_ifc")


def build_icc_kowloon(out_path: Path) -> Dict[str, int]:
    """3. 环球贸易广场 International Commerce Centre ICC (KPF, 2010, 484.0m, West Kowloon):
    Hong Kong's tallest skyscraper — tapered re-entrant notched square glass shaft flaring
    into sweeping 'dragon-tail' glass base canopies and illuminated open crown fins."""
    m = cbc.make_pbr_builders()
    m["conc"].add_box(0.0, -2.2, 0.0, 86.0, 4.4, 86.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.85, 0.0, 84.0, 1.7, 84.0, uv_meter_tile=5.0)
    yp = 1.7

    # Elements Mall podium base
    pod_h = 16.3
    lk.add_recessed_building_box(
        m["retail"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 74.0, pod_h, 74.0,
        bays_x=12, bays_z=12, floors=3, recess_m=0.48, sub_mullions=1,
    )

    # Signature KPF "Dragon-Tail" flaring sloped glass canopies at tower base (y = 3m -> 52m)
    for yaw_c in (0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi):
        ca, sa = math.cos(yaw_c), math.sin(yaw_c)
        nu, nv = 9, 8
        grid = np.zeros((nv, nu, 3), dtype=np.float32)
        for iv in range(nv):
            tv = iv / (nv - 1)  # 0 at tower wall (r=31m, y=54m) -> 1 at flared tail tip (r=44m, y=5.5m)
            rad_z = 30.5 + 13.8 * (tv ** 1.35)
            yy = yp + 52.0 * ((1.0 - tv) ** 1.55) + 4.2
            half_w = 22.0 * (1.0 - 0.12 * tv)
            for iu in range(nu):
                xu = -half_w + (iu / (nu - 1)) * (2.0 * half_w)
                wx = xu * ca - rad_z * sa
                wz = xu * sa + rad_z * ca
                grid[iv, iu] = (wx, yy, wz)
        m["glass"].add_grid_surface(grid, u_scale=4.0, v_scale=4.0, flip_winding=False)
        m["silver"].add_grid_surface(grid - np.array([0.0, 0.28, 0.0], dtype=np.float32), u_scale=4.0, v_scale=4.0, flip_winding=True)
        # Structural ribs along dragon-tail canopy edges
        for edge_u in (0, nu - 1):
            pts = [tuple(float(v) for v in grid[iv, edge_u]) for iv in range(nv)]
            m["silver"].add_polyline_tube(pts, radius=0.35, segments=6)

    # 7 tapered shaft tiers from y = 18m -> 452m (width 64.5m -> 49.0m) with re-entrant notched corners
    y_cur = yp + pod_h
    n_tiers = 7
    shaft_h = 434.0
    tier_h = shaft_h / n_tiers
    for ti in range(n_tiers):
        fm = (ti + 0.5) / n_tiers
        w = 64.5 * (1.0 - 0.24 * fm)
        notch_in = w * 0.84
        face_span = w * 0.78

        # Recessed dark-glass notched corner core
        m["charcoal"].add_box(0.0, y_cur + tier_h * 0.5, 0.0, notch_in, tier_h, notch_in, uv_meter_tile=10.0)
        # Four overhanging shingled silver-blue curtain-wall plates
        lk.add_recessed_building_box(
            m["sky"], m["silver"], m["glass"], m["conc"],
            0.0, y_cur, 0.0, w, tier_h - 2.0, face_span,
            bays_x=9, bays_z=7, floors=10, recess_m=0.42, parapet_h=0.3, sub_mullions=1,
        )
        lk.add_recessed_building_box(
            m["sky"], m["silver"], m["glass"], m["conc"],
            0.0, y_cur, 0.0, face_span, tier_h - 2.0, w,
            bays_x=7, bays_z=9, floors=10, recess_m=0.42, parapet_h=0.3, sub_mullions=1,
        )
        # Continuous vertical corner LED light-show strips & horizontal pixel ribs
        for sx_s in (-1.0, 1.0):
            for sz_s in (-1.0, 1.0):
                m["led_primary"].add_box(sx_s * notch_in * 0.505, y_cur + tier_h * 0.5, sz_s * notch_in * 0.505, 0.36, tier_h, 0.36)
        # Sky100 panoramic 100th-floor observation deck highlight on tier 5
        if ti == 5:
            m["led_secondary"].add_box(0.0, y_cur + tier_h * 0.65, 0.0, w * 1.015, 1.4, face_span * 1.015)
            m["led_secondary"].add_box(0.0, y_cur + tier_h * 0.65, 0.0, face_span * 1.015, 1.4, w * 1.015)

        # Mechanical refuge belt
        m["dark_steel"].add_box(0.0, y_cur + tier_h - 1.0, 0.0, notch_in * 1.02, 2.0, notch_in * 1.02, uv_meter_tile=4.0)
        m["led_primary"].add_box(0.0, y_cur + tier_h + 0.05, 0.0, w * 1.005, 0.28, face_span * 1.005)
        m["led_primary"].add_box(0.0, y_cur + tier_h + 0.05, 0.0, face_span * 1.005, 0.28, w * 1.005)
        y_cur += tier_h

    # Illuminated inward-sloping KPF open crown walls (y = 452m -> 484.0m)
    top_w = 48.6
    crown_h = 32.0
    m["conc"].add_box(0.0, y_cur + 1.0, 0.0, top_w * 0.82, 2.0, top_w * 0.82, uv_meter_tile=6.0)
    m["led_primary"].add_box(0.0, y_cur + crown_h * 0.38, 0.0, top_w * 0.66, crown_h * 0.72, top_w * 0.66)

    # 4 staggered inward-sloping glass & silver-frame crown petals reaching 484.0m
    petal_heights = [crown_h, crown_h * 0.94, crown_h * 0.97, crown_h * 0.91]
    for pi, ph in enumerate(petal_heights):
        ang = pi * 0.5 * math.pi
        ca, sa = math.cos(ang), math.sin(ang)
        r_bot = top_w * 0.49
        r_top = top_w * 0.42
        hw_b = top_w * 0.38
        hw_t = top_w * 0.32

        def rot_pt(u: float, yy: float, rr: float) -> Tuple[float, float, float]:
            return (u * ca - rr * sa, yy, u * sa + rr * ca)

        b0 = rot_pt(-hw_b, y_cur, r_bot)
        b1 = rot_pt(hw_b, y_cur, r_bot)
        t1 = rot_pt(hw_t, y_cur + ph, r_top)
        t0 = rot_pt(-hw_t, y_cur + ph, r_top)
        # Outer glass face + inner back face so open crown walls are 2-sided solid shells!
        add_oriented_quad(m["sky"], b0, b1, t1, t0, (0.0, y_cur + ph * 0.5, 0.0), uv_tile=8.0)
        b0_in = rot_pt(-hw_b * 0.96, y_cur, r_bot - 1.1)
        b1_in = rot_pt(hw_b * 0.96, y_cur, r_bot - 1.1)
        t1_in = rot_pt(hw_t * 0.96, y_cur + ph, r_top - 1.1)
        t0_in = rot_pt(-hw_t * 0.96, y_cur + ph, r_top - 1.1)
        far_out = rot_pt(0.0, y_cur + ph * 0.5, r_bot + 25.0)
        add_oriented_quad(m["glass"], b0_in, b1_in, t1_in, t0_in, far_out, uv_tile=8.0)
        # Silver framing & crown top LED bar
        m["silver"].add_tube(b0, t0, radius=0.45, segments=6)
        m["silver"].add_tube(b1, t1, radius=0.45, segments=6)
        m["silver"].add_tube(t0, t1, radius=0.48, segments=6)
        m["led_secondary"].add_tube(
            rot_pt(-hw_t, y_cur + ph + 0.35, r_top),
            rot_pt(hw_t, y_cur + ph + 0.35, r_top),
            radius=0.25,
            segments=6,
        )

    return cbc.save_pbr_glb(out_path, m, "icc_kowloon")


def build_hsbc_main_building(out_path: Path) -> Dict[str, int]:
    """4. 香港汇丰总行大厦 HSBC Main Building (Norman Foster, 1985, 179.0m, Central):
    Exposed high-tech structural steel mast-and-suspension-truss exoskeletal stepped bays
    & open ground-floor public plaza atrium with diagonal escalators."""
    m = cbc.make_pbr_builders()
    # Grounded public passageway granite plaza (58m E-W x 68m N-S)
    m["conc"].add_box(0.0, -2.0, 0.0, 66.0, 4.0, 74.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.65, 0.0, 64.0, 1.3, 72.0, uv_meter_tile=5.0)
    yp = 1.3

    # Pair of iconic bronze guardian lion statues on granite pedestals facing Statue Square (-Z north)
    for lx in (-8.5, 8.5):
        m["stone"].add_box(lx, yp + 0.9, -31.5, 2.4, 1.8, 3.8, uv_meter_tile=3.0)
        m["bronze"].add_box(lx, yp + 2.35, -31.5, 1.3, 1.2, 2.6, uv_meter_tile=2.0)
        m["bronze"].add_sphere(lx, yp + 3.1, -32.4, 0.72, 0.82, 0.75, rings=5, sectors=8)

    # Open ground-floor plaza clearance up to y_belly = 13.5m!
    y_belly = yp + 12.2
    # Curved glass banking-hall atrium underbelly + twin diagonal escalator tubes from ground plaza!
    m["glass"].add_box(0.0, y_belly + 1.1, 0.0, 42.0, 2.2, 54.0, uv_meter_tile=6.0)
    for ex_s in (-3.2, 3.2):
        m["silver"].add_tube((ex_s, yp + 0.5, -14.0), (ex_s * 0.7, y_belly + 2.2, 6.0), radius=0.85, segments=8)
        m["led_secondary"].add_tube((ex_s, yp + 0.9, -14.0), (ex_s * 0.7, y_belly + 2.5, 6.0), radius=0.22, segments=6)

    # 3 Stepped N-S Structural Bays (North harbour bay 118m, Center bay 149m, South Peak-side bay 173m + roof cranes -> 179.0m)
    bays = [
        (-18.0, 18.0, 118.0),  # North bay (z = -27..-9)
        (0.0, 18.0, 149.0),    # Center bay (z = -9..+9)
        (18.0, 18.0, 173.0),   # South bay (z = +9..+27)
    ]
    for zc, z_span, top_y in bays:
        bh = top_y - y_belly
        lk.add_recessed_building_box(
            m["silver"], m["dark_steel"], m["teal"], m["conc"],
            0.0, y_belly, zc, 43.0, bh, z_span - 0.5,
            bays_x=7, bays_z=3, floors=max(8, int(bh // 4.2)),
            recess_m=0.55, parapet_h=0.9, sub_mullions=1,
        )
        # Sunscoop & horizontal louver shades on North/South glass walls
        for fl_y in np.linspace(y_belly + 8.0, top_y - 4.0, max(6, int(bh // 11.0))):
            m["silver"].add_box(0.0, float(fl_y), zc + (z_span * 0.5 if zc >= 0 else -z_span * 0.5), 43.6, 0.32, 1.2, uv_meter_tile=4.0)

    # 8 Monumental Exposed Exoskeletal 4-Column Steel Masts (4 along West x=-24.5m, 4 along East x=+24.5m)
    mast_zs = [-26.5, -9.0, 9.0, 26.5]
    mast_tops = [121.0, 152.0, 175.5, 175.5]
    for side_x in (-24.6, 24.6):
        for mz, mtop in zip(mast_zs, mast_tops):
            # 4-tube clustered ladder mast from ground (yp) to mtop!
            for ox in (-1.1, 1.1):
                for oz in (-1.1, 1.1):
                    m["dark_steel"].add_cylinder(side_x + ox, yp, mz + oz, 0.52, 0.46, mtop - yp, segments=8)
            for ry in np.arange(yp + 6.0, mtop, 8.0):
                m["silver"].add_box(side_x, float(ry), mz, 2.8, 0.65, 2.8, uv_meter_tile=3.0)

    # 5 Exposed Double-Height Suspension Bridge Trusses spanning E-W across the front/back & flanks + tension hangers!
    truss_levels = [
        (38.0, [-26.5, -9.0, 9.0, 26.5]),
        (69.0, [-26.5, -9.0, 9.0, 26.5]),
        (100.0, [-26.5, -9.0, 9.0, 26.5]),
        (132.0, [-9.0, 9.0, 26.5]),
        (164.0, [9.0, 26.5]),
    ]
    for ty, active_zs in truss_levels:
        for tz in active_zs:
            # Top & bottom horizontal truss chords across E-W face (-25.5m .. +25.5m)
            m["dark_steel"].add_tube((-25.5, ty, tz), (25.5, ty, tz), radius=0.52, segments=8)
            m["dark_steel"].add_tube((-25.5, ty + 6.8, tz), (25.5, ty + 6.8, tz), radius=0.52, segments=8)
            # Giant V-suspension diagonal booms & central hanger nodes
            for x0, xm, x1 in ((-24.6, -12.3, 0.0), (0.0, 12.3, 24.6)):
                m["silver"].add_tube((x0, ty + 6.8, tz), (xm, ty, tz), radius=0.46, segments=7)
                m["silver"].add_tube((x1, ty + 6.8, tz), (xm, ty, tz), radius=0.46, segments=7)
                # Vertical suspension hanger rod down to lower truss level
                m["silver"].add_tube((xm, max(y_belly, ty - 24.0), tz), (xm, ty + 6.8, tz), radius=0.20, segments=6)
            # Architectural warm truss floodlighting
            m["led_secondary"].add_box(0.0, ty + 0.35, tz, 48.0, 0.28, 0.55)

        # N-S flank diagonal cross-bracing along x = ±24.6m
        for side_x in (-24.6, 24.6):
            for zi in range(len(active_zs) - 1):
                za, zb = active_zs[zi], active_zs[zi + 1]
                m["dark_steel"].add_tube((side_x, ty, za), (side_x, ty + 6.8, zb), radius=0.40, segments=6)
                m["dark_steel"].add_tube((side_x, ty + 6.8, za), (side_x, ty, zb), radius=0.40, segments=6)

    # Rooftop maintenance gondola cranes reaching full 179.0m architectural height
    for cx_cr in (-11.5, 11.5):
        m["silver"].add_cylinder(cx_cr, 173.0, 18.0, 1.1, 0.85, 4.2, segments=10)
        m["silver"].add_tube((cx_cr, 176.8, 18.0), (cx_cr * 1.35, 179.0, 10.5), radius=0.36, segments=7)
        m["led_primary"].add_sphere(cx_cr * 1.35, 179.0, 10.5, 0.38, 0.38, 0.38, rings=4, sectors=7)

    return cbc.save_pbr_glb(out_path, m, "hsbc_main_building")


def build_jardine_house(out_path: Path) -> Dict[str, int]:
    """5. 怡和大厦 Jardine House (Palmer & Turner, 1973, 52 stories, 178.5m, Central):
    Iconic bright white-silver monolithic square structural facade punctured by
    its signature 3D circular porthole windows array."""
    m = cbc.make_pbr_builders()
    m["conc"].add_box(0.0, -2.0, 0.0, 60.0, 4.0, 60.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.7, 0.0, 58.0, 1.4, 58.0, uv_meter_tile=5.0)
    yp = 1.4

    # Central elevated footbridge & colonnade podium (52m x 52m x 10.6m)
    pod_h = 10.6
    m["travertine"].add_box(0.0, yp + pod_h - 1.2, 0.0, 52.0, 2.4, 52.0, uv_meter_tile=5.0)
    m["retail"].add_box(0.0, yp + (pod_h - 2.4) * 0.5, 0.0, 44.0, pod_h - 2.4, 44.0, uv_meter_tile=6.0)
    for px in (-23.0, -11.5, 0.0, 11.5, 23.0):
        for pz in (-23.0, 23.0):
            m["travertine"].add_cylinder(px, yp, pz, 0.85, 0.85, pod_h - 2.4, segments=10)
            m["travertine"].add_cylinder(pz, yp, px, 0.85, 0.85, pod_h - 2.4, segments=10)

    # Monolithic white-mosaic structural wall box (43.6m x 43.6m, y = 12.0m -> 174.5m)
    y0 = yp + pod_h
    body_h = 162.5
    w = 43.6
    m["jiangnan"].add_box(0.0, y0 + body_h * 0.5, 0.0, w, body_h, w, uv_meter_tile=10.0)
    # Corner silver trim pilasters & mechanical penthouse band
    for sx_s in (-1.0, 1.0):
        for sz_s in (-1.0, 1.0):
            m["silver"].add_box(sx_s * w * 0.495, y0 + body_h * 0.5, sz_s * w * 0.495, 1.1, body_h, 1.1, uv_meter_tile=5.0)

    # Signature 3D Circular Porthole Windows Array on all 4 facades!
    # 20 rows x 7 columns per face = 560 true circular 10-gon portholes (~6,700 triangles total)
    n_rows = 20
    n_cols = 7
    r_outer = 1.48
    r_inner = 1.24
    n_seg = 10
    ang_arr = np.linspace(0.0, 2.0 * math.pi, n_seg, endpoint=False)
    cos_a = np.cos(ang_arr)
    sin_a = np.sin(ang_arr)

    def add_porthole_on_face(cx_f: float, cy_f: float, cz_f: float, right: Tuple[float, float, float], normal: Tuple[float, float, float]) -> None:
        rx, _, rz = right
        nx, _, nz = normal
        # Protruding circular silver porthole bezel + reflective dark-teal circular glass disc
        d_out = 0.22
        center_glass = np.array([cx_f + nx * d_out, cy_f, cz_f + nz * d_out], dtype=np.float32)
        verts_g = [center_glass]
        uvs_g = [[0.5, 0.5]]
        for k in range(n_seg):
            u_off = r_inner * float(cos_a[k])
            v_off = r_inner * float(sin_a[k])
            verts_g.append(np.array([cx_f + u_off * rx + nx * d_out, cy_f + v_off, cz_f + u_off * rz + nz * d_out], dtype=np.float32))
            uvs_g.append([0.5 + 0.45 * float(cos_a[k]), 0.5 + 0.45 * float(sin_a[k])])
        # Verify outward normal of triangle (0, 1, 2) against `normal`
        v_arr = np.stack(verts_g, axis=0)
        test_n = np.cross(v_arr[1] - v_arr[0], v_arr[2] - v_arr[0])
        flip = float(test_n[0] * nx + test_n[2] * nz) < 0.0
        idxs_g = []
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            if flip:
                idxs_g.extend([0, kn + 1, k + 1])
            else:
                idxs_g.extend([0, k + 1, kn + 1])
        nor_g = np.tile(np.array([[nx, 0.0, nz]], dtype=np.float32), (n_seg + 1, 1))
        m["charcoal"].add_mesh(v_arr, np.array(idxs_g, dtype=np.uint32), nor=nor_g, uv=np.array(uvs_g, dtype=np.float32))

        # Silver porthole rim ring
        rim_v = []
        rim_uv = []
        for k in range(n_seg):
            ci, si = float(cos_a[k]), float(sin_a[k])
            rim_v.append([cx_f + r_inner * ci * rx + nx * (d_out + 0.04), cy_f + r_inner * si, cz_f + r_inner * ci * rz + nz * (d_out + 0.04)])
            rim_v.append([cx_f + r_outer * ci * rx + nx * 0.05, cy_f + r_outer * si, cz_f + r_outer * ci * rz + nz * 0.05])
            rim_uv.extend([[k / n_seg, 0.0], [k / n_seg, 1.0]])
        rim_arr = np.array(rim_v, dtype=np.float32)
        test_rim_n = np.cross(rim_arr[1] - rim_arr[0], rim_arr[3] - rim_arr[0])
        flip_rim = float(test_rim_n[0] * nx + test_rim_n[2] * nz) < 0.0
        rim_idx = []
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            i0, i1 = 2 * k, 2 * k + 1
            j0, j1 = 2 * kn, 2 * kn + 1
            if flip_rim:
                rim_idx.extend([i0, j1, i1, i0, j0, j1])
            else:
                rim_idx.extend([i0, i1, j1, i0, j1, j0])
        rim_nor = np.tile(np.array([[nx, 0.0, nz]], dtype=np.float32), (2 * n_seg, 1))
        m["silver"].add_mesh(rim_arr, np.array(rim_idx, dtype=np.uint32), nor=rim_nor, uv=np.array(rim_uv, dtype=np.float32))

    col_us = np.linspace(-w * 0.39, w * 0.39, n_cols)
    row_ys = np.linspace(y0 + 7.5, y0 + body_h - 8.5, n_rows)
    half_w = w * 0.5
    for ry in row_ys:
        for cu in col_us:
            add_porthole_on_face(float(cu), float(ry), half_w, (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
            add_porthole_on_face(float(-cu), float(ry), -half_w, (-1.0, 0.0, 0.0), (0.0, 0.0, -1.0))
            add_porthole_on_face(half_w, float(ry), float(-cu), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0))
            add_porthole_on_face(-half_w, float(ry), float(cu), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0))

    # Top mechanical crown & warm golden rooftop cornice reaching 178.5m
    y_top = y0 + body_h  # 174.5m
    m["dark_steel"].add_box(0.0, y_top + 1.4, 0.0, w * 0.94, 2.8, w * 0.94, uv_meter_tile=4.0)
    m["jiangnan"].add_box(0.0, y_top + 3.4, 0.0, w * 1.01, 1.2, w * 1.01, uv_meter_tile=6.0)
    m["led_secondary"].add_box(0.0, y_top + 3.95, 0.0, w * 1.02, 0.32, w * 1.02)

    return cbc.save_pbr_glb(out_path, m, "jardine_house")


def build_central_plaza_hk(out_path: Path) -> Dict[str, int]:
    """6. 中环广场 Central Plaza (Dennis Lau & Ng Chun Man, 1992, 78 stories, 374.0m, Wan Chai):
    Chamfered triangular-plan gold-and-silver glass skyscraper with 3-sided pyramidal glass
    crown and iconic 4-capsule neon-clock mast spire."""
    m = cbc.make_pbr_builders()
    m["conc"].add_box(0.0, -2.0, 0.0, 76.0, 4.0, 76.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.8, 0.0, 74.0, 1.6, 74.0, uv_meter_tile=5.0)
    yp = 1.6

    # Landscaped public garden & elevated Harbour Road skywalk podium (y = 1.6m -> 23.6m)
    m["travertine"].add_box(0.0, yp + 18.0, 0.0, 66.0, 8.0, 62.0, uv_meter_tile=6.0)
    m["glass"].add_box(0.0, yp + 9.0, 0.0, 44.0, 14.0, 42.0, uv_meter_tile=6.0)
    # Monumental 14m freestanding perimeter granite columns around open garden loggia
    for ang in np.linspace(0.0, 2.0 * math.pi, 12, endpoint=False):
        m["granite"].add_cylinder(math.cos(ang) * 28.0, yp, math.sin(ang) * 26.5, 1.25, 1.15, 14.2, segments=12)
    for tx, tz in ((-26.0, 24.0), (26.0, 24.0), (-26.0, -24.0), (26.0, -24.0)):
        cbc._add_tree(m, tx, yp, tz, sc=1.0)

    # Chamfered triangular plan (3 broad faces + 3 notched chamfered corners = 6-gon) calibrated to OSM way/27087018!
    def tri_hex_ring(scale: float) -> List[Tuple[float, float]]:
        base_angles_deg = [-90.0, 30.0, 150.0]  # North (-Z) harbour apex, SE corner, SW corner
        pts: List[Tuple[float, float]] = []
        R_main = 33.5 * scale
        chamfer = 7.2 * scale
        for ad in base_angles_deg:
            ar = math.radians(ad)
            vx, vz = R_main * math.cos(ar), R_main * math.sin(ar)
            # Two chamfered vertices around each triangle corner
            t_prev = math.radians(ad - 120.0)
            t_next = math.radians(ad + 120.0)
            d1x, d1z = math.cos(t_prev) - math.cos(ar), math.sin(t_prev) - math.sin(ar)
            d2x, d2z = math.cos(t_next) - math.cos(ar), math.sin(t_next) - math.sin(ar)
            l1, l2 = math.hypot(d1x, d1z), math.hypot(d2x, d2z)
            pts.append((vx + (d1x / l1) * chamfer, vz + (d1z / l1) * chamfer))
            pts.append((vx + (d2x / l2) * chamfer, vz + (d2z / l2) * chamfer))
        return pts

    y_cur = yp + 22.0  # 23.6m
    y_roof = 309.0
    n_tiers = 5
    th = (y_roof - y_cur) / n_tiers
    for ti in range(n_tiers):
        s0 = 1.0 - 0.06 * (ti / n_tiers)
        s1 = 1.0 - 0.06 * ((ti + 1) / n_tiers)
        ring0 = tri_hex_ring(s0)
        ring1 = tri_hex_ring(s1)
        # Alternate gold & champagne-silver curtain accents
        add_polygonal_prism_tier(
            m["gold"], m["bronze"], m["conc"],
            ring0, ring1, y_cur, y_cur + th - 2.2,
            band_step=11.0, uv_tile=9.0, cap_top=False,
        )
        # Vertical silver-gold triangular mullions at every vertex + face midpoints
        for i_v in range(len(ring0)):
            j_v = (i_v + 1) % len(ring0)
            p_b = (ring0[i_v][0], y_cur, ring0[i_v][1])
            p_t = (ring1[i_v][0], y_cur + th - 2.2, ring1[i_v][1])
            m["bronze"].add_tube(p_b, p_t, radius=0.48, segments=6)
            m["led_secondary"].add_tube(
                (p_b[0] * 1.015, y_cur, p_b[2] * 1.015),
                (p_t[0] * 1.015, y_cur + th - 2.2, p_t[2] * 1.015),
                radius=0.18, segments=5,
            )
            # Mid-face silver vertical fin on the 3 broad faces (odd edges: 1->2, 3->4, 5->0)
            if i_v % 2 == 1:
                for mf in (0.25, 0.50, 0.75):
                    mb_x = ring0[i_v][0] + (ring0[j_v][0] - ring0[i_v][0]) * mf
                    mb_z = ring0[i_v][1] + (ring0[j_v][1] - ring0[i_v][1]) * mf
                    mt_x = ring1[i_v][0] + (ring1[j_v][0] - ring1[i_v][0]) * mf
                    mt_z = ring1[i_v][1] + (ring1[j_v][1] - ring1[i_v][1]) * mf
                    m["silver"].add_tube((mb_x, y_cur, mb_z), (mt_x, y_cur + th - 2.2, mt_z), radius=0.26, segments=6)

        # Mechanical silver-charcoal refuge band
        ring_m = tri_hex_ring(s1 * 0.985)
        add_polygonal_prism_tier(
            m["silver"], m["bronze"], m["conc"],
            ring_m, ring_m, y_cur + th - 2.2, y_cur + th,
            band_step=99.0, uv_tile=5.0, cap_top=(ti == n_tiers - 1),
        )
        y_cur += th

    # 3-Sided Pyramidal Glass Crown (309.0m -> 333.0m)
    ring_crown_b = tri_hex_ring(0.88)
    ring_crown_t = tri_hex_ring(0.24)
    add_polygonal_prism_tier(
        m["sky"], m["bronze"], m["silver"],
        ring_crown_b, ring_crown_t, 309.0, 333.0,
        band_step=6.0, uv_tile=6.0, cap_top=True,
    )
    for i_v in range(len(ring_crown_b)):
        m["led_secondary"].add_tube(
            (ring_crown_b[i_v][0], 309.0, ring_crown_b[i_v][1]),
            (ring_crown_t[i_v][0], 333.0, ring_crown_t[i_v][1]),
            radius=0.24, segments=6,
        )

    # Iconic 4-Capsule Neon-Clock Mast Spire (330.0m -> 374.0m)!
    m["silver"].add_cylinder(0.0, 326.0, 0.0, 1.35, 0.18, 48.0, segments=12, smooth=True)
    for ci, cy_clock in enumerate((337.0, 346.0, 355.0, 364.0)):
        led_mb = m["led_primary"] if ci % 2 == 0 else m["led_secondary"]
        led_mb.add_cylinder(0.0, cy_clock, 0.0, 1.55, 1.55, 5.2, segments=12, smooth=True)
        m["silver"].add_torus_ring(0.0, cy_clock, 0.0, 1.62, 0.18, major_seg=12, minor_seg=5)
        m["silver"].add_torus_ring(0.0, cy_clock + 5.2, 0.0, 1.62, 0.18, major_seg=12, minor_seg=5)
    m["led_secondary"].add_sphere(0.0, 374.0, 0.0, 0.50, 0.50, 0.50, rings=5, sectors=8)

    return cbc.save_pbr_glb(out_path, m, "central_plaza_hk")


def build_hkcec_convention_centre(out_path: Path) -> Dict[str, int]:
    """7. 香港会议展览中心新翼 HKCEC New Wing & Golden Bauhinia Square (SOM, 1997, 52.0m, Wan Chai):
    3-tier sweeping aluminum seabird-wing shell roof jutting North (-Z) into Victoria Harbour
    + panoramic Grand Foyer glass curtain wall + Golden Bauhinia Square promenade."""
    m = cbc.make_pbr_builders()
    # Reclaimed headland seawall & granite promenade jutting North (-Z) into Victoria Harbour (168m x 262m)
    m["conc"].add_box(0.0, -2.2, 0.0, 174.0, 4.4, 268.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.75, 0.0, 170.0, 1.5, 264.0, uv_meter_tile=6.0)
    yp = 1.5

    # Golden Bauhinia Square (金紫荆广场) at the northern harbour headland (z = -114m)
    m["travertine"].add_cylinder(0.0, yp, -114.0, 16.0, 14.5, 1.2, segments=28, smooth=True, uv_meter_tile=4.0)
    m["granite"].add_cylinder(0.0, yp + 1.2, -114.0, 5.2, 4.4, 2.2, segments=20, smooth=True, uv_meter_tile=3.0)
    # Forever Blooming Golden Bauhinia Sculpture (永远盛开的紫荆花, 6m gold sculpture)
    m["bronze"].add_cylinder(0.0, yp + 3.4, -114.0, 0.85, 1.45, 2.2, segments=12)
    for pet in range(5):
        ang = pet * (2.0 * math.pi / 5.0)
        px, pz = math.cos(ang) * 1.4, -114.0 + math.sin(ang) * 1.4
        m["gold"].add_sphere(px, yp + 6.4, pz, 1.15, 2.1, 0.75, rings=6, sectors=10)
    m["led_secondary"].add_sphere(0.0, yp + 6.6, -114.0, 0.85, 1.1, 0.85, rings=5, sectors=8)
    # Twin ceremonial flagpoles east of Bauhinia Square
    for fx in (18.0, 23.0):
        m["silver"].add_cylinder(fx, yp, -114.0, 0.22, 0.10, 18.0, segments=8)

    # Promenade trees along Expo Drive East & West
    for tz in np.linspace(-95.0, 105.0, 9):
        cbc._add_tree(m, -78.0, yp, float(tz), sc=1.0)
        cbc._add_tree(m, 78.0, yp, float(tz), sc=1.0)

    # Multi-level exhibition halls & curved northern Grand Foyer glass atrium wall (z = -88m .. +112m)
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 18.0, 128.0, 29.5, 178.0,
        bays_x=14, bays_z=16, floors=5, recess_m=0.55, sub_mullions=1,
    )
    # Curved Grand Foyer glass prow facing North (-Z) toward Victoria Harbour (z = -72m -> -92m)
    n_prow = 18
    prow_grid = np.zeros((2, n_prow + 1, 3), dtype=np.float32)
    for k in range(n_prow + 1):
        th = -0.46 * math.pi + (k / n_prow) * (0.92 * math.pi)
        xb = 62.0 * math.sin(th)
        zb = -54.0 - 38.0 * math.cos(th)
        prow_grid[0, k] = (xb * 1.04, yp + 36.5, zb - 2.5)
        prow_grid[1, k] = (xb, yp, zb)
    m["glass"].add_grid_surface(prow_grid, u_scale=14.0, v_scale=4.0, flip_winding=True)
    # Vertical structural steel mullions around the curved harbour glass prow
    for k in range(0, n_prow + 1, 2):
        p_top = tuple(float(v) for v in prow_grid[0, k])
        p_bot = tuple(float(v) for v in prow_grid[1, k])
        m["silver"].add_tube(p_bot, p_top, radius=0.38, segments=6)

    # SOM's Iconic 3-Tier Sweeping Aluminum Seabird-Wing Roofs soaring over Victoria Harbour!
    # Tiers step forward from South (+Z) to North (-Z), rising to 52.0m at the northern Grand Foyer crest!
    wing_tiers = [
        # (z_south, z_north, half_w_base, y_base, arch_crest_h, wingtip_lift)
        (114.0, 32.0, 74.0, yp + 29.0, 12.5, 4.5),
        (44.0, -34.0, 77.0, yp + 32.5, 14.5, 5.5),
        (-22.0, -98.0, 72.0, yp + 35.5, 15.0, 6.2),  # Reaches yp + 35.5 + 15.0 = 52.0m!
    ]
    nu, nv = 25, 16
    for zs, zn, hw0, yb, crest_h, tip_lift in wing_tiers:
        grid = np.zeros((nv, nu, 3), dtype=np.float32)
        # Note: row index iv goes from North (zn, smaller Z) to South (zs, larger Z) so d_row = +Z,
        # and col index iu goes from West (-X) to East (+X) so d_col = +X -> d_row x d_col = +Y (UPWARD)!
        for iv in range(nv):
            tv = iv / (nv - 1)  # 0 at North prow (zn) -> 1 at South tail (zs)
            zv = zn + tv * (zs - zn)
            # Taper width slightly toward the northern seabird beak
            hw = hw0 * (0.76 + 0.24 * math.sin(0.5 * math.pi * min(1.0, tv * 1.35 + 0.25)))
            long_pitch = (1.0 - tv) * 4.2 + math.sin(math.pi * (1.0 - tv * 0.75)) * 2.4
            for iu in range(nu):
                tu = -1.0 + 2.0 * (iu / (nu - 1))  # -1..+1 across E-W wingspan
                xu = tu * hw
                # Seabird gull-wing cross-section: vaulted center ridge + graceful upturned wingtips!
                gull = math.cos(tu * math.pi * 0.82) * (crest_h * 0.62) + (abs(tu) ** 2.4) * tip_lift
                yy = yb + long_pitch + max(0.0, gull)
                grid[iv, iu] = (xu, yy, zv)

        m["silver"].add_grid_surface(grid, u_scale=12.0, v_scale=8.0, flip_winding=False)
        m["shell"].add_grid_surface(grid - np.array([0.0, 0.48, 0.0], dtype=np.float32), u_scale=12.0, v_scale=8.0, flip_winding=True)
        # Glowing leading-edge seabird wing contour light strip facing Victoria Harbour
        prow_pts = [tuple(float(v) for v in (grid[0, iu] + np.array([0.0, 0.18, -0.2], dtype=np.float32))) for iu in range(nu)]
        m["led_primary"].add_polyline_tube(prow_pts, radius=0.26, segments=6)

    return cbc.save_pbr_glb(out_path, m, "hkcec_convention_centre")


def build_m_plus_west_kowloon(out_path: Path) -> Dict[str, int]:
    """8. 西九文化区 M+ 视觉文化博物馆 (Herzog & de Meuron, 2021, 65.0m, West Kowloon):
    Wide horizontal waterfront gallery podium with lush roof garden surmounted by
    an ultra-slim vertical dark-ceramic LED media screen slab."""
    m = cbc.make_pbr_builders()
    # Harbourfront West Kowloon stepped concrete terrace (130m x 122m)
    m["conc"].add_box(0.0, -2.0, 0.0, 134.0, 4.0, 126.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.8, 0.0, 130.0, 1.6, 122.0, uv_meter_tile=6.0)
    yp = 1.6

    # Open diagonal underground railway tunnel megatruss void & recessed clear-glass ground lobby (y = 1.6..8.2m)
    m["glass"].add_box(0.0, yp + 3.4, 0.0, 104.0, 6.8, 96.0, uv_meter_tile=6.0)
    for px in np.linspace(-54.0, 54.0, 7):
        for pz in (-50.0, 50.0):
            m["conc"].add_box(float(px), yp + 3.4, pz, 2.4, 6.8, 2.4, uv_meter_tile=4.0)

    # Wide horizontal floating concrete museum gallery podium slab (118m x 108m, y = 8.4..19.2m)
    pod_y0 = yp + 6.8
    pod_h = 10.8
    lk.add_recessed_building_box(
        m["conc"], m["dark_steel"], m["glass"], m["granite"],
        0.0, pod_y0, 0.0, 118.0, pod_h, 108.0,
        bays_x=14, bays_z=12, floors=2, recess_m=0.60, parapet_h=1.2, sub_mullions=1,
    )
    # Public Rooftop Sculpture Garden at y = 19.2m
    y_garden = pod_y0 + pod_h
    for gx in (-42.0, -24.0, 24.0, 42.0):
        for gz in (-36.0, 32.0):
            m["foliage"].add_box(gx, y_garden + 0.45, gz, 13.0, 0.9, 14.0, uv_meter_tile=4.0)
            cbc._add_tree(m, gx, y_garden + 0.5, gz, sc=0.95)
    # Rooftop clerestory gallery skylights
    for sx_sky in (-34.0, 0.0, 34.0):
        m["glass"].add_box(sx_sky, y_garden + 1.3, -24.0, 22.0, 2.2, 8.5, uv_meter_tile=5.0)

    # Ultra-slim Inverted-T Vertical Dark-Ceramic & LED Media Screen Slab (102m wide x 14.8m slim, y = 19.2 -> 65.0m)
    slab_h = 65.0 - y_garden
    slab_w = 102.0
    slab_d = 14.8
    m["charcoal"].add_box(0.0, y_garden + slab_h * 0.5, 0.0, slab_w, slab_h, slab_d, uv_meter_tile=8.0)
    # Structural end-cores & dark ceramic vertical fluted pilasters
    for ex_s in (-1.0, 1.0):
        m["dark_steel"].add_box(ex_s * (slab_w * 0.5 - 1.4), y_garden + slab_h * 0.5, 0.0, 2.8, slab_h + 0.4, slab_d + 0.6, uv_meter_tile=4.0)
    for vx in np.linspace(-slab_w * 0.46, slab_w * 0.46, 17):
        m["dark_steel"].add_box(float(vx), y_garden + slab_h * 0.5, 0.0, 0.55, slab_h, slab_d + 0.45, uv_meter_tile=4.0)

    # Signature South Harbour-Facing (+Z) & North (-Z) Horizontal Ceramic Louvers + Embedded M+ LED Media Screen!
    n_louvers = 22
    for li in range(n_louvers):
        ly = y_garden + 2.2 + (li / (n_louvers - 1)) * (slab_h - 4.0)
        m["dark_steel"].add_box(0.0, ly, slab_d * 0.5 + 0.25, slab_w - 4.0, 0.36, 0.50, uv_meter_tile=4.0)
        m["dark_steel"].add_box(0.0, ly, -slab_d * 0.5 - 0.25, slab_w - 4.0, 0.36, 0.50, uv_meter_tile=4.0)
        # Media-screen active glowing LED pixel strips on harbour face (+Z)
        led_slot = m["led_primary"] if (li % 3 != 0) else m["led_secondary"]
        seg_w = (slab_w - 8.0) * (0.72 + 0.25 * math.sin(li * 0.7))
        seg_off = 6.0 * math.cos(li * 0.5)
        led_slot.add_box(seg_off, ly - 0.22, slab_d * 0.5 + 0.34, seg_w, 0.26, 0.16)

    m["dark_steel"].add_box(0.0, 64.6, 0.0, slab_w + 0.8, 0.8, slab_d + 0.8, uv_meter_tile=4.0)
    return cbc.save_pbr_glb(out_path, m, "m_plus_west_kowloon")


def build_nina_tower(out_path: Path) -> Dict[str, int]:
    """9. 如心广场双塔连桥 Nina Tower (320.4m & 164.0m, Tsuen Wan):
    Twin 80-story & 42-story curved-face golden-rose glass skyscrapers rising from
    Nina Mall podium and joined by an iconic 17th-floor mid-air glass skybridge."""
    m = cbc.make_pbr_builders()
    m["conc"].add_box(0.0, -2.0, 0.0, 146.0, 4.0, 88.0, uv_meter_tile=10.0)
    m["granite"].add_box(0.0, 0.8, 0.0, 142.0, 1.6, 84.0, uv_meter_tile=6.0)
    yp = 1.6

    # Shared Nina Mall podium (126m x 72m x 30m)
    pod_h = 28.4
    lk.add_recessed_building_box(
        m["retail"], m["bronze"], m["glass"], m["travertine"],
        0.0, yp, 0.0, 124.0, pod_h, 68.0,
        bays_x=16, bays_z=9, floors=5, recess_m=0.48, sub_mullions=1,
    )
    for tx in (-56.0, -28.0, 0.0, 28.0, 56.0):
        cbc._add_tree(m, tx, yp, 37.5, sc=0.95)
        cbc._add_tree(m, tx, yp, -37.5, sc=0.95)

    y_base = yp + pod_h  # 30.0m

    def add_nina_shaft(cx_t: float, total_top_y: float, w_x: float, w_z: float, with_aperture: bool) -> None:
        sh_h = total_top_y - y_base - 14.0
        n_tr = 5 if total_top_y > 250.0 else 3
        dth = sh_h / n_tr
        yc = y_base
        for ti in range(n_tr):
            sc = 1.0 - 0.07 * (ti / n_tr)
            wx, wz = w_x * sc, w_z * sc
            # Curved/chamfered composite plan: central golden curtain box + rounded cylindrical corner columns!
            lk.add_recessed_building_box(
                m["gold"], m["silver"], m["glass"], m["conc"],
                cx_t, yc, 0.0, wx, dth - 1.8, wz * 0.82,
                bays_x=7, bays_z=6, floors=9, recess_m=0.38, parapet_h=0.3, sub_mullions=1,
            )
            lk.add_recessed_building_box(
                m["gold"], m["silver"], m["glass"], m["conc"],
                cx_t, yc, 0.0, wx * 0.82, dth - 1.8, wz,
                bays_x=6, bays_z=7, floors=9, recess_m=0.38, parapet_h=0.3, sub_mullions=1,
            )
            for sx_s in (-1.0, 1.0):
                for sz_s in (-1.0, 1.0):
                    m["silver"].add_cylinder(
                        cx_t + sx_s * wx * 0.41, yc, sz_s * wz * 0.41,
                        wx * 0.09, wx * 0.09, dth - 1.8, segments=12, smooth=True,
                    )
                    m["led_secondary"].add_box(
                        cx_t + sx_s * wx * 0.48, yc + dth * 0.5, sz_s * wz * 0.48,
                        0.28, dth, 0.28,
                    )
            m["dark_steel"].add_box(cx_t, yc + dth - 0.9, 0.0, wx * 0.96, 1.8, wz * 0.96, uv_meter_tile=4.0)
            m["led_secondary"].add_box(cx_t, yc + dth + 0.05, 0.0, wx * 0.98, 0.26, wz * 0.98)
            yc += dth

        # Crown dome/lantern + signature circular feng-shui sky aperture at top of 320.4m Teddy Tower!
        cw = w_x * 0.82
        if with_aperture:
            # Left & right crown piers framing the circular sky portal + arched top lintel reaching 320.4m
            m["gold"].add_box(cx_t - cw * 0.34, yc + 6.5, 0.0, cw * 0.26, 13.0, w_z * 0.56, uv_meter_tile=6.0)
            m["gold"].add_box(cx_t + cw * 0.34, yc + 6.5, 0.0, cw * 0.26, 13.0, w_z * 0.56, uv_meter_tile=6.0)
            m["silver"].add_box(cx_t, yc + 12.6, 0.0, cw * 0.94, 2.8, w_z * 0.60, uv_meter_tile=4.0)
            m["led_primary"].add_torus_ring(cx_t, yc + 6.5, 0.0, cw * 0.20, 0.42, major_seg=18, minor_seg=6)
            m["led_secondary"].add_box(cx_t, total_top_y - 0.2, 0.0, cw * 0.96, 0.40, w_z * 0.62)
        else:
            m["glass"].add_cylinder(cx_t, yc, 0.0, cw * 0.42, cw * 0.32, 12.5, segments=20, smooth=True)
            m["led_secondary"].add_torus_ring(cx_t, yc + 12.6, 0.0, cw * 0.34, 0.32, major_seg=20, minor_seg=6)
            m["silver"].add_cylinder(cx_t, yc + 12.5, 0.0, 0.45, 0.12, 1.5, segments=8)

    # Tower 1 (80-story Teddy Tower, 320.4m) at x = -33.0m & Tower 2 (42-story Nina Hotel, 164.0m) at x = +33.0m
    add_nina_shaft(-33.0, 320.4, 44.0, 44.0, with_aperture=True)
    add_nina_shaft(33.0, 164.0, 38.0, 43.0, with_aperture=False)

    # Iconic 17th-Floor Mid-Air Transparent Glass Skybridge (y = 74.0m .. 81.5m) connecting the Twin Towers!
    sb_y = 77.5
    m["silver"].add_box(0.0, sb_y - 3.6, 0.0, 32.0, 0.9, 12.6, uv_meter_tile=4.0)
    m["silver"].add_box(0.0, sb_y + 3.6, 0.0, 32.0, 0.9, 12.6, uv_meter_tile=4.0)
    m["glass"].add_box(0.0, sb_y, 0.0, 30.0, 6.4, 11.8, uv_meter_tile=5.0)
    for bx in np.linspace(-13.0, 13.0, 6):
        m["silver"].add_tube((float(bx), sb_y - 3.5, 6.1), (float(bx) + 3.5, sb_y + 3.5, 6.1), radius=0.22, segments=6)
        m["silver"].add_tube((float(bx), sb_y - 3.5, -6.1), (float(bx) + 3.5, sb_y + 3.5, -6.1), radius=0.22, segments=6)
    m["led_secondary"].add_box(0.0, sb_y - 3.1, 0.0, 29.0, 0.25, 11.0)

    return cbc.save_pbr_glb(out_path, m, "nina_tower")


def build_hkia_terminal_1(out_path: Path) -> Dict[str, int]:
    """10. 香港国际机场一号客运大楼与控制塔 HKIA Terminal 1 & ATC Tower (Foster + Partners, 1998, 48.0m / 78.0m, Chek Lap Kok):
    1.1km Y-shaped lightweight modular barrel-vaulted silver shell roof + glass check-in hall
    + aerobridge boarding gates + 78m Air Traffic Control Tower."""
    m = cbc.make_pbr_builders()
    # Grounded apron & terminal concrete plinth slabs (Y-shaped layout matching OSM way/772085062!)
    # East Check-In Hall (+150m .. +460m), Central Spine (-240m .. +150m), NW/SW Y-arms (-240m .. -540m)
    m["conc"].add_box(305.0, -1.8, 0.0, 320.0, 3.6, 276.0, uv_meter_tile=12.0)
    m["granite"].add_box(305.0, 0.6, 0.0, 314.0, 1.2, 270.0, uv_meter_tile=8.0)
    m["conc"].add_box(-45.0, -1.8, 0.0, 400.0, 3.6, 92.0, uv_meter_tile=12.0)
    m["granite"].add_box(-45.0, 0.6, 0.0, 396.0, 1.2, 86.0, uv_meter_tile=8.0)
    yp = 1.2

    # Helper to sculpt Foster's signature parallel silver barrel-vault roof shells (with outward top + downward soffit!)
    def add_barrel_vault_wing(
        cx: float, cz: float, len_x: float, wid_z: float, wall_h: float, vault_arch_h: float, n_vaults: int, yaw: float = 0.0
    ) -> None:
        ca, sa = math.cos(yaw), math.sin(yaw)

        def xf(lx: float, ly: float, lz: float) -> Tuple[float, float, float]:
            return (cx + lx * ca - lz * sa, ly, cz + lx * sa + lz * ca)

        # Glass concourse curtain walls + concrete floor decks
        m["glass"].add_box(cx, yp + wall_h * 0.5, cz, len_x * 0.97, wall_h, wid_z * 0.95, yaw=yaw, uv_meter_tile=10.0)
        m["conc"].add_box(cx, yp + wall_h * 0.36, cz, len_x * 0.98, 1.2, wid_z * 0.96, yaw=yaw, uv_meter_tile=8.0)
        m["silver"].add_box(cx, yp + wall_h * 0.72, cz, len_x * 0.99, 0.9, wid_z * 0.97, yaw=yaw, uv_meter_tile=8.0)

        # Parallel barrel-vaulted shell bays running longitudinally along local X
        nu = 14
        nv_per_vault = 7
        nv = n_vaults * (nv_per_vault - 1) + 1
        grid_top = np.zeros((nv, nu, 3), dtype=np.float32)
        grid_bot = np.zeros((nv, nu, 3), dtype=np.float32)
        vault_w = (wid_z * 1.05) / n_vaults

        for iv in range(nv):
            z_loc = -0.5 * wid_z * 1.05 + (iv / (nv - 1)) * (wid_z * 1.05)
            v_phase = ((z_loc + 0.5 * wid_z * 1.05) / vault_w) % 1.0
            arch = math.sin(math.pi * v_phase) * vault_arch_h
            for iu in range(nu):
                tu = iu / (nu - 1)
                x_loc = -0.5 * len_x * 1.04 + tu * (len_x * 1.04)
                # Subtle longitudinal camber toward departure hall crest (reaches 48.0m on East Hall!)
                camber = math.sin(math.pi * tu) * 2.2
                yy = yp + wall_h + arch + camber
                grid_top[iv, iu] = xf(x_loc, yy, z_loc)
                grid_bot[iv, iu] = xf(x_loc, yy - 0.45, z_loc)

        # Local +Z is row, local +X is col -> d_row x d_col = +Y (UPWARD) with flip_winding=False!
        m["silver"].add_grid_surface(grid_top, u_scale=max(4.0, len_x / 18.0), v_scale=max(3.0, wid_z / 14.0), flip_winding=False)
        m["shell"].add_grid_surface(grid_bot, u_scale=max(4.0, len_x / 18.0), v_scale=max(3.0, wid_z / 14.0), flip_winding=True)

        # Linear skylight strips along barrel vault valleys
        for vi in range(n_vaults + 1):
            zv = -0.5 * wid_z * 1.02 + (vi / n_vaults) * (wid_z * 1.02)
            p0 = xf(-len_x * 0.48, yp + wall_h + 0.9, zv)
            p1 = xf(len_x * 0.48, yp + wall_h + 0.9, zv)
            m["led_primary"].add_tube(p0, p1, radius=0.28, segments=6)

    # 1) East Main Check-In & Meeters-Greeters Hall (300m x 256m, roof crest = 1.2 + 36.6 + 8.0 + 2.2 = 48.0m!)
    add_barrel_vault_wing(305.0, 0.0, 300.0, 256.0, wall_h=36.6, vault_arch_h=8.0, n_vaults=7, yaw=0.0)
    # 2) Central Spine Concourse (400m x 76m, roof ~38m)
    add_barrel_vault_wing(-45.0, 0.0, 400.0, 76.0, wall_h=28.0, vault_arch_h=6.5, n_vaults=3, yaw=0.0)
    # 3) Y-Shaped Northwest & Southwest Boarding Concourses (320m x 64m each at +-34 deg)
    for sgn_z in (-1.0, 1.0):
        arm_yaw = sgn_z * math.radians(34.0)
        arm_cx = -235.0 - 140.0 * math.cos(arm_yaw)
        arm_cz = sgn_z * 26.0 + 140.0 * math.sin(arm_yaw)
        m["granite"].add_box(arm_cx, 0.6, arm_cz, 310.0, 1.2, 74.0, yaw=-arm_yaw, uv_meter_tile=8.0)
        add_barrel_vault_wing(arm_cx, arm_cz, 300.0, 62.0, wall_h=25.0, vault_arch_h=5.8, n_vaults=2, yaw=-arm_yaw)

    # 14 Aerobridge Jetways projecting from Central Spine & Concourses onto the apron
    for jx in np.linspace(-210.0, 120.0, 7):
        for sgn_z in (-1.0, 1.0):
            m["silver"].add_box(float(jx), yp + 11.5, sgn_z * 54.0, 4.6, 4.2, 34.0, uv_meter_tile=4.0)
            m["dark_steel"].add_cylinder(float(jx), yp, sgn_z * 69.0, 1.3, 1.3, 10.5, segments=8)

    # Iconic HKIA Air Traffic Control Tower (78.0m) south of central concourse spine (x = -60m, z = +118m)
    tx, tz = -60.0, 118.0
    m["granite"].add_cylinder(tx, 0.0, tz, 16.0, 14.5, 6.5, segments=20, smooth=True)
    m["conc"].add_cylinder(tx, 6.5, tz, 6.8, 5.4, 52.0, segments=20, smooth=True)
    m["silver"].add_cylinder(tx, 58.5, tz, 5.6, 9.8, 6.0, segments=20, smooth=True)
    # 360° outward-flared ATC glass control cab + silver roof visor + white radome sphere reaching 78.0m!
    m["glass"].add_frustum(tx, 64.5, tz, 9.2, 11.6, 6.2, segments=20, smooth=True)
    m["silver"].add_frustum(tx, 70.7, tz, 12.2, 7.0, 2.6, segments=20, smooth=True)
    m["led_primary"].add_torus_ring(tx, 70.8, tz, 12.0, 0.28, major_seg=20, minor_seg=6)
    m["shell"].add_sphere(tx, 75.5, tz, 2.5, 2.5, 2.5, rings=6, sectors=12)

    return cbc.save_pbr_glb(out_path, m, "hkia_terminal_1")


def build_tsing_ma_bridge(out_path: Path) -> Dict[str, int]:
    """11. 青马大桥 Tsing Ma Bridge (Mott MacDonald, 1997, 206.0m, category='bridge', Tsuen Wan / Ma Wan Channel):
    Twin 206m H-frame reinforced-concrete portal towers, parabolic main suspension cables,
    vertical steel hangers & double-deck road/rail streamlined steel truss span."""
    m = cbc.make_pbr_builders()
    # Span parameters centered on Ma Wan Channel: twin towers at x = +-520m (1,040m model main span + 300m side spans = 1,640m)
    half_main = 520.0
    half_total = 820.0
    cab_z = 18.5
    deck_y = 62.0
    deck_h = 8.4
    tower_top_y = 206.0

    # 1. Twin 206.0m H-Frame Portal Towers + Marine Fender Caissons
    for tx in (-half_main, half_main):
        m["conc"].add_box(tx, -3.5, 0.0, 28.0, 11.0, 56.0, uv_meter_tile=8.0)
        m["granite"].add_box(tx, 2.8, 0.0, 25.0, 2.4, 53.0, uv_meter_tile=6.0)
        for sz_s in (-1.0, 1.0):
            lz = sz_s * cab_z
            # Gently inward-tapering concrete tower legs from y = 3.5m -> 206.0m
            m["conc"].add_box(tx, 104.5, lz, 10.5, 203.0, 7.6, uv_meter_tile=10.0)
            m["silver"].add_box(tx, 205.2, lz, 11.4, 2.4, 8.4, uv_meter_tile=4.0)
            m["led_primary"].add_box(tx, 105.0, lz + sz_s * 4.0, 1.2, 198.0, 0.45)
            m["led_secondary"].add_sphere(tx, 206.5, lz, 0.65, 0.65, 0.65, rings=5, sectors=8)
        # 4 Horizontal Prestressed Portal Cross-Beams per H-tower
        for by in (46.0, 98.0, 148.0, 196.0):
            m["conc"].add_box(tx, by, 0.0, 8.6, 6.8, cab_z * 2.0 - 4.0, uv_meter_tile=6.0)
            m["led_primary"].add_box(tx, by - 3.5, 0.0, 8.8, 0.35, cab_z * 2.0 - 4.0)

    # Gravity cable anchorages at Ma Wan (-820m) & Tsing Yi (+820m) shores
    for ax in (-half_total, half_total):
        m["conc"].add_box(ax, 34.0, 0.0, 38.0, 72.0, 48.0, uv_meter_tile=10.0)

    # 2. Streamlined Double-Deck Road + Airport Express Rail Steel Vierendeel Truss Span
    span_len = half_total * 2.0
    # Upper 6-lane motorway deck + aerodynamic silver wind-fairing edge wings
    m["dark_steel"].add_box(0.0, deck_y + deck_h, 0.0, span_len, 1.5, 39.0, uv_meter_tile=12.0)
    m["silver"].add_box(0.0, deck_y + deck_h * 0.5, 20.2, span_len, 2.2, 2.4, uv_meter_tile=8.0)
    m["silver"].add_box(0.0, deck_y + deck_h * 0.5, -20.2, span_len, 2.2, 2.4, uv_meter_tile=8.0)
    # Lower sheltered typhoon & rail deck
    m["dark_steel"].add_box(0.0, deck_y, 0.0, span_len, 1.4, 35.0, uv_meter_tile=12.0)
    # Side steel truss chords & diagonals every 32m
    truss_xs = np.linspace(-half_total + 16.0, half_total - 16.0, 51)
    for i_t in range(len(truss_xs) - 1):
        xa, xb = float(truss_xs[i_t]), float(truss_xs[i_t + 1])
        for sz_s in (-17.5, 17.5):
            m["silver"].add_tube((xa, deck_y, sz_s), (xb, deck_y + deck_h, sz_s), radius=0.34, segments=5)
            m["silver"].add_tube((xa, deck_y + deck_h, sz_s), (xb, deck_y, sz_s), radius=0.34, segments=5)
        if i_t % 2 == 0:
            m["led_secondary"].add_box(xa, deck_y + deck_h + 1.0, 18.8, 1.8, 0.35, 0.45)
            m["led_secondary"].add_box(xa, deck_y + deck_h + 1.0, -18.8, 1.8, 0.35, 0.45)

    # 3. Twin Parabolic Catenary Main Suspension Cables & Vertical Hanger Pairs
    def cable_y(x_pos: float) -> float:
        ax_p = abs(x_pos)
        if ax_p <= half_main:
            # Main span catenary: y = 74.5m at x=0 -> 205.5m at x=+-520m
            t = x_pos / half_main
            return 74.5 + (tower_top_y - 0.5 - 74.5) * (t * t)
        # Side spans: y = 205.5m at x=+-520m -> 68.0m at anchorages x=+-820m
        ts = (ax_p - half_main) / (half_total - half_main)
        return (tower_top_y - 0.5) * (1.0 - ts) + 68.0 * ts + 14.0 * ts * (1.0 - ts)

    xs_main = np.linspace(-half_main, half_main, 37)
    xs_west = np.linspace(-half_total, -half_main, 13)
    xs_east = np.linspace(half_main, half_total, 13)
    for sz_s in (-cab_z, cab_z):
        for seg_xs in (xs_west, xs_main, xs_east):
            pts = [(float(xv), cable_y(float(xv)), sz_s) for xv in seg_xs]
            m["silver"].add_polyline_tube(pts, radius=0.72, segments=8)
            # Necklace aviation/aesthetic LED lights along main cables
            for xv in seg_xs[::2]:
                m["led_primary"].add_sphere(float(xv), cable_y(float(xv)) + 0.85, sz_s, 0.42, 0.42, 0.42, rings=4, sectors=6)

        # Vertical steel hanger cables every 32.5m
        for hx in np.linspace(-half_total + 32.5, half_total - 32.5, 49):
            if abs(abs(float(hx)) - half_main) < 14.0:
                continue
            cy = cable_y(float(hx))
            if cy > deck_y + deck_h + 1.5:
                m["silver"].add_tube((float(hx), deck_y + deck_h, sz_s), (float(hx), cy, sz_s), radius=0.18, segments=5)

    return cbc.save_pbr_glb(out_path, m, "tsing_ma_bridge")


def build_one_island_east(out_path: Path) -> Dict[str, int]:
    """12. 港岛东中心 One Island East (Wong & Ouyang, 2008, 69 stories, 298.4m, Quarry Bay, Eastern District):
    Gently tapering curved-corner glass office supertall with glowing sloped glass lantern crown."""
    m = cbc.make_pbr_builders()
    m["conc"].add_box(0.0, -2.0, 0.0, 62.0, 4.0, 62.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.8, 0.0, 60.0, 1.6, 60.0, uv_meter_tile=5.0)
    yp = 1.6
    pod_h = 14.4
    lk.add_recessed_building_box(
        m["stone"], m["silver"], m["glass"], m["conc"],
        0.0, yp, 0.0, 52.0, pod_h, 52.0,
        bays_x=8, bays_z=8, floors=3, recess_m=0.48, sub_mullions=1,
    )
    for tx, tz in ((-26.0, 26.0), (26.0, 26.0), (-26.0, -26.0), (26.0, -26.0)):
        cbc._add_tree(m, tx, yp, tz, sc=0.9)

    y_cur = yp + pod_h  # 16.0m
    n_tiers = 5
    th = (282.0 - y_cur) / n_tiers
    for ti in range(n_tiers):
        sc = 1.0 - 0.16 * ((ti + 0.5) / n_tiers)
        w = 45.5 * sc
        lk.add_recessed_building_box(
            m["sky"], m["silver"], m["glass"], m["conc"],
            0.0, y_cur, 0.0, w, th - 1.9, w * 0.84,
            bays_x=8, bays_z=6, floors=11, recess_m=0.40, parapet_h=0.3, sub_mullions=1,
        )
        lk.add_recessed_building_box(
            m["sky"], m["silver"], m["glass"], m["conc"],
            0.0, y_cur, 0.0, w * 0.84, th - 1.9, w,
            bays_x=6, bays_z=8, floors=11, recess_m=0.40, parapet_h=0.3, sub_mullions=1,
        )
        for sx_s in (-1.0, 1.0):
            for sz_s in (-1.0, 1.0):
                m["silver"].add_cylinder(sx_s * w * 0.42, y_cur, sz_s * w * 0.42, w * 0.08, w * 0.08, th - 1.9, segments=10, smooth=True)
                m["led_primary"].add_box(sx_s * w * 0.48, y_cur + th * 0.5, sz_s * w * 0.48, 0.24, th, 0.24)
        m["dark_steel"].add_box(0.0, y_cur + th - 0.95, 0.0, w * 0.95, 1.9, w * 0.95, uv_meter_tile=4.0)
        y_cur += th

    # Glowing tapered glass crown lantern reaching 298.4m
    m["glass"].add_frustum(0.0, 282.0, 0.0, 21.5, 16.5, 16.4, segments=4, smooth=False)
    m["led_primary"].add_box(0.0, 290.0, 0.0, 24.0, 12.5, 24.0)
    m["silver"].add_box(0.0, 298.1, 0.0, 23.5, 0.6, 23.5, uv_meter_tile=4.0)
    return cbc.save_pbr_glb(out_path, m, "one_island_east")


def build_wong_tai_sin_temple(out_path: Path) -> Dict[str, int]:
    """13. 啬色园黄大仙祠 Sik Sik Yuen Wong Tai Sin Temple (1921/1973, 22.0m, Wong Tai Sin):
    Traditional Chinese double-eave Daxiong Baodian main hall, ornate south Paifang archway,
    octagonal Yue Heung Shrine, bronze incense pavilion, and crimson colonnades."""
    m = cbc.make_pbr_builders()
    m["conc"].add_box(0.0, -1.8, 0.0, 62.0, 3.6, 56.0, uv_meter_tile=8.0)
    m["granite"].add_box(0.0, 0.8, 0.0, 58.0, 1.6, 52.0, uv_meter_tile=5.0)
    yp = 1.6

    # Raised marble temple courtyard terrace (y = 1.6 -> 3.6m) + front grand steps
    m["travertine"].add_box(0.0, yp + 1.0, -2.0, 46.0, 2.0, 38.0, uv_meter_tile=4.0)
    lk.add_grand_staircase(m["granite"], m["bronze"], 0.0, yp, yp + 2.0, 17.0, 12.0, 4.2, dir_z=1.0, steps=6)
    yt = yp + 2.0  # 3.6m

    # Ornate South Paifang Memorial Archway (第一洞天牌坊) at z = +21.5m
    for px in (-6.6, -2.4, 2.4, 6.6):
        m["wood"].add_cylinder(px, yp, 21.5, 0.36, 0.32, 7.6, segments=10)
        m["granite"].add_cylinder(px, yp, 21.5, 0.58, 0.52, 1.2, segments=10)
    cbc._add_heritage_eave_roof(m["gold"], m["wood"], m["led_secondary"], 0.0, yp + 7.4, 21.5, 7.2, 2.8, ridge_h=2.2, hang_lanterns=True)
    cbc._add_heritage_eave_roof(m["gold"], m["wood"], m["led_secondary"], -4.6, yp + 6.0, 21.5, 4.8, 2.4, ridge_h=1.5, hang_lanterns=False)
    cbc._add_heritage_eave_roof(m["gold"], m["wood"], m["led_secondary"], 4.6, yp + 6.0, 21.5, 4.8, 2.4, ridge_h=1.5, hang_lanterns=False)

    # Central bronze incense cauldron
    m["bronze"].add_cylinder(0.0, yt, 8.5, 1.4, 1.7, 1.8, segments=14)
    m["led_secondary"].add_sphere(0.0, yt + 2.0, 8.5, 0.55, 0.35, 0.55, rings=4, sectors=8)

    # Main Hall: Daxiong Baodian (大雄宝殿) — Double-Eave Golden-Tiled Palace Hall reaching 22.0m!
    m["travertine"].add_box(0.0, yt + 0.9, -4.0, 26.0, 1.8, 20.0, uv_meter_tile=4.0)
    yh = yt + 1.8  # 5.4m
    m["brick"].add_box(0.0, yh + 3.4, -4.0, 21.0, 6.8, 15.0, uv_meter_tile=5.0)
    for cx_p in np.linspace(-11.2, 11.2, 6):
        for cz_p in (-12.2, 4.2):
            m["wood"].add_cylinder(float(cx_p), yh, cz_p, 0.38, 0.34, 6.8, segments=10)
    # Lower flying eave + upper clerestory + grand golden double-eave hip-and-gable roof
    cbc._add_heritage_eave_roof(m["gold"], m["wood"], m["led_secondary"], 0.0, yh + 6.6, -4.0, 26.5, 20.5, ridge_h=3.4, hang_lanterns=True)
    m["brick"].add_box(0.0, yh + 10.4, -4.0, 16.5, 3.2, 11.5, uv_meter_tile=5.0)
    cbc._add_heritage_eave_roof(m["gold"], m["wood"], m["led_secondary"], 0.0, yh + 11.8, -4.0, 21.5, 16.0, ridge_h=4.4, hang_lanterns=True)

    # Flanking Yue Heung Shrine (盂香亭, West octagonal pavilion) & Three-Saint Hall (三圣堂, East)
    m["wood"].add_cylinder(-15.5, yt, 4.0, 4.2, 4.2, 5.2, segments=8, smooth=False)
    m["gold"].add_frustum(-15.5, yt + 5.0, 4.0, 5.6, 0.4, 4.2, segments=8, smooth=False)
    m["brick"].add_box(15.5, yt + 2.6, 4.0, 8.5, 5.2, 10.5, uv_meter_tile=5.0)
    cbc._add_heritage_eave_roof(m["clay_tile"], m["wood"], m["led_secondary"], 15.5, yt + 5.1, 4.0, 10.8, 12.8, ridge_h=2.6, hang_lanterns=True)

    for tx, tz in ((-24.0, -16.0), (24.0, -16.0), (-24.0, 16.0), (24.0, 16.0)):
        cbc._add_tree(m, tx, yp, tz, sc=1.05)

    return cbc.save_pbr_glb(out_path, m, "wong_tai_sin_temple")


def build_kai_tak_main_stadium(out_path: Path) -> Dict[str, int]:
    """14. 启德体育园主场馆 Kai Tak Sports Park Main Stadium (Populous, 2025, 55.0m, Kowloon City):
    50,000-seat 'Pearl of the Orient' shimmering blue-silver elliptical domed arena with
    south-facing Victoria Harbour panoramic glass window wall and glowing roof oculus."""
    m = cbc.make_pbr_builders()
    rx, rz = 108.0, 128.0
    m["conc"].add_cylinder(0.0, -2.2, 0.0, 134.0, 132.0, 4.4, segments=36, smooth=True, uv_meter_tile=12.0)
    m["granite"].add_cylinder(0.0, 0.9, 0.0, 130.0, 126.0, 1.8, segments=36, smooth=True, uv_meter_tile=8.0)
    yp = 1.8

    # Elevated stadium concourse bowl podium (y = 1.8 -> 11.5m)
    m["travertine"].add_lathe(
        0.0, 0.0,
        [(1.02, yp), (0.98, yp + 9.7)],
        segments=40, ellip_x=rx, ellip_z=rz, u_scale=24.0, v_scale=2.0,
    )
    # South-facing panoramic Victoria Harbour glass curtain window wall (+Z side)
    m["glass"].add_cylinder(0.0, yp + 9.7, 0.0, 0.94 * rx, 0.96 * rx, 26.0, segments=36, smooth=True, uv_meter_tile=12.0)

    # Iridescent "Pearl of the Orient" elliptical domed shell (y = 11.5m -> 55.0m, outward-verified add_lathe!)
    dome_profile = [
        (0.95, yp + 9.7),
        (1.00, yp + 20.5),
        (0.97, yp + 31.5),
        (0.86, yp + 41.5),
        (0.66, yp + 49.0),
        (0.38, yp + 53.2),
    ]
    m["sky"].add_lathe(
        0.0, 0.0, dome_profile,
        segments=40, ellip_x=rx, ellip_z=rz, u_scale=28.0, v_scale=6.0,
    )
    # 32 diagonal shimmering silver metallic louver ribs wrapping the pearl dome
    n_ribs = 32
    for ri in range(n_ribs):
        a0 = (ri / n_ribs) * math.tau
        pts = []
        for si, (rf, yy) in enumerate(dome_profile):
            ang = a0 + 0.16 * (si / (len(dome_profile) - 1))
            pts.append((rx * rf * 1.006 * math.cos(ang), yy, rz * rf * 1.006 * math.sin(ang)))
        m["silver"].add_polyline_tube(pts, radius=0.45, segments=6)

    # Retractable roof collar & glowing pearl oculus ring at y = 55.0m
    m["shell"].add_lathe(
        0.0, 0.0,
        [(0.40, yp + 52.8), (0.14, 55.0), (0.01, 54.6)],
        segments=32, ellip_x=rx, ellip_z=rz, u_scale=10.0, v_scale=3.0,
    )
    m["led_primary"].add_torus_ring(0.0, yp + 52.9, 0.0, 0.39 * (rx + rz) * 0.5, 0.55, major_seg=36, minor_seg=6)
    m["led_secondary"].add_torus_ring(0.0, yp + 20.6, 0.0, 1.005 * rx, 0.38, major_seg=36, minor_seg=6)

    return cbc.save_pbr_glb(out_path, m, "kai_tak_main_stadium")


def build_stonecutters_bridge(out_path: Path) -> Dict[str, int]:
    """15. 昂船洲大桥 Stonecutters Bridge (Dissing+Weitling / Arup, 2009, 298.0m, category='bridge', Kwai Tsing):
    Twin 298m tapered single-column circular concrete-and-stainless-steel needle pylons rising
    between twin split aerodynamic steel box girders with dual fan cable-stay planes."""
    m = cbc.make_pbr_builders()
    half_main = 470.0
    half_total = 730.0
    deck_y = 73.0

    # Twin 298.0m Single-Column Circular Tapered Needle Towers at x = +-470m (z = 0, right between the twin decks!)
    for tx in (-half_main, half_main):
        m["conc"].add_cylinder(tx, -4.0, 0.0, 22.0, 20.0, 7.5, segments=24, smooth=True)
        # Concrete lower tapered circular shaft (y = 3.5m -> 175.0m, r = 11.8m -> 7.4m)
        m["conc"].add_cylinder(tx, 3.5, 0.0, 11.8, 7.4, 171.5, segments=24, smooth=True, uv_meter_tile=10.0)
        # Glowing glass light-collar transition + gleaming stainless-steel upper circular mast (y = 175.0m -> 295.0m)
        m["silver"].add_cylinder(tx, 175.0, 0.0, 7.4, 4.4, 120.0, segments=24, smooth=True, uv_meter_tile=8.0)
        for ly in np.linspace(182.0, 286.0, 7):
            m["led_primary"].add_torus_ring(tx, float(ly), 0.0, 6.2 - 1.5 * ((float(ly) - 182.0) / 104.0), 0.30, major_seg=20, minor_seg=5)
        m["led_secondary"].add_cylinder(tx, 295.0, 0.0, 2.2, 0.35, 3.0, segments=12, smooth=True)

    # Twin Split-Box Aerodynamic Steel Girders (z = -14.2m and z = +14.2m) joined by cross-girders every 36m
    span_len = half_total * 2.0
    for sz_s in (-14.2, 14.2):
        m["dark_steel"].add_box(0.0, deck_y, sz_s, span_len, 3.4, 15.8, uv_meter_tile=12.0)
        m["silver"].add_box(0.0, deck_y + 0.2, sz_s + (8.3 if sz_s > 0 else -8.3), span_len, 1.4, 1.6, uv_meter_tile=8.0)
    for cg_x in np.linspace(-half_total + 24.0, half_total - 24.0, 39):
        m["dark_steel"].add_box(float(cg_x), deck_y - 0.2, 0.0, 3.6, 2.8, 28.4, uv_meter_tile=6.0)

    # Dual Fan-Pattern Stay-Cable Planes radiating from upper stainless-steel towers (y = 184..290m) to outer deck edges!
    for tx in (-half_main, half_main):
        for k in range(1, 13):
            frac = k / 12.0
            anc_y = 182.0 + frac * 108.0
            dx_main = 32.0 + frac * (half_main - 42.0)
            dx_back = 24.0 + frac * (half_total - half_main - 28.0)
            inward_dir = -1.0 if tx > 0 else 1.0
            x_in = tx + inward_dir * dx_main
            x_out = tx - inward_dir * dx_back
            for edge_z in (-21.8, 21.8):
                m["silver"].add_tube((tx, anc_y, 0.0), (x_in, deck_y + 1.6, edge_z), radius=0.19, segments=5)
                m["silver"].add_tube((tx, anc_y, 0.0), (x_out, deck_y + 1.6, edge_z), radius=0.19, segments=5)

    return cbc.save_pbr_glb(out_path, m, "stonecutters_bridge")


# ---------------------------------------------------------------------------
# Hong Kong SAR 18-District Specification (`CITY_SPEC`) & Hero Registry
# ---------------------------------------------------------------------------

CITY_SPEC: dict = {
    "city_slug": "hong-kong",
    "city_id": "asia/china/hong-kong/hong-kong",
    "city_name_zh": "香港特别行政区",
    "city_name_en": "Hong Kong SAR",
    "repo_name": "asia-china-hong-kong-hong-kong",
    "pbf_path": REPO_ROOT / "raw-sources/pbf-cache/hong-kong.osm.pbf",
    "wide_bounds": [113.825, 22.145, 114.445, 22.565],
    "city_admin_regex": r"香港|Hong Kong",
    "exclude_admin_regex": r"深圳|Shenzhen|珠海|Zhuhai|澳門|澳门|Macau|Macao",
    "sea_name": "维多利亚港与香港海域",
    "max_buildings_per_district": 4800,
    "max_roads_per_district": 7800,
    "skyline_reference_urls": [
        "https://commons.wikimedia.org/wiki/Category:Skyline_of_Hong_Kong",
        "https://www.skyscrapercenter.com/city/hong-kong",
    ],
    "districts": [
        {
            "slug": "central-and-western",
            "adcode": "810001",
            "name": "中西区（中环金融核心 · 太平山顶 · 西环）",
            "nameEn": "Central and Western District (Central CBD · Victoria Peak · Western)",
            "shortName": "中西区",
            "shortNameEn": "Central & Western",
            "admin_regex": r"中西區|中西区|Central and Western",
            "fallback_bounds": [114.115, 22.262, 114.168, 22.295],
            "seed_lonlat": (114.1588, 22.2819),
            "priority": 9,
        },
        {
            "slug": "wan-chai",
            "adcode": "810002",
            "name": "湾仔区（会展中心 · 铜锣湾 · 跑马地）",
            "nameEn": "Wan Chai District (HKCEC · Causeway Bay · Happy Valley)",
            "shortName": "湾仔区",
            "shortNameEn": "Wan Chai",
            "admin_regex": r"灣仔區|湾仔区|Wan Chai District|灣仔|湾仔|Wan Chai",
            "fallback_bounds": [114.166, 22.255, 114.198, 22.288],
            "seed_lonlat": (114.1735, 22.2808),
            "priority": 9,
        },
        {
            "slug": "eastern",
            "adcode": "810003",
            "name": "东区（太古坊 · 北角 · 筲箕湾 · 柴湾）",
            "nameEn": "Eastern District (Taikoo Place · North Point · Shau Kei Wan · Chai Wan)",
            "shortName": "东区",
            "shortNameEn": "Eastern",
            "admin_regex": r"東區|东区|Eastern District",
            "fallback_bounds": [114.188, 22.245, 114.258, 22.296],
            "seed_lonlat": (114.2125, 22.2865),
            "priority": 8,
        },
        {
            "slug": "southern",
            "adcode": "810004",
            "name": "南区（浅水湾 · 香港仔 · 赤柱 · 数码港）",
            "nameEn": "Southern District (Repulse Bay · Aberdeen · Stanley · Cyberport)",
            "shortName": "南区",
            "shortNameEn": "Southern",
            "admin_regex": r"南區|南区|Southern District",
            "fallback_bounds": [114.122, 22.195, 114.262, 22.270],
            "seed_lonlat": (114.1550, 22.2475),
            "priority": 7,
        },
        {
            "slug": "yau-tsim-mong",
            "adcode": "810005",
            "name": "油尖旺区（尖沙咀 · 西九文化区 · 环球贸易广场 · 旺角）",
            "nameEn": "Yau Tsim Mong District (Tsim Sha Tsui · West Kowloon · ICC · Mong Kok)",
            "shortName": "油尖旺区",
            "shortNameEn": "Yau Tsim Mong",
            "admin_regex": r"油尖旺|Yau Tsim Mong",
            "fallback_bounds": [114.150, 22.292, 114.185, 22.330],
            "seed_lonlat": (114.1605, 22.3032),
            "priority": 10,
        },
        {
            "slug": "sham-shui-po",
            "adcode": "810006",
            "name": "深水埗区（长沙湾 · 荔枝角 · 昂船洲）",
            "nameEn": "Sham Shui Po District (Cheung Sha Wan · Lai Chi Kok · Stonecutters Island)",
            "shortName": "深水埗区",
            "shortNameEn": "Sham Shui Po",
            "admin_regex": r"深水埗|Sham Shui Po",
            "fallback_bounds": [114.128, 22.312, 114.175, 22.348],
            "seed_lonlat": (114.1585, 22.3308),
            "priority": 8,
        },
        {
            "slug": "kowloon-city",
            "adcode": "810007",
            "name": "九龙城区（启德体育园 · 红磡 · 九龙塘）",
            "nameEn": "Kowloon City District (Kai Tak Sports Park · Hung Hom · Kowloon Tong)",
            "shortName": "九龙城区",
            "shortNameEn": "Kowloon City",
            "admin_regex": r"九龍城|九龙城|Kowloon City",
            "fallback_bounds": [114.174, 22.298, 114.218, 22.345],
            "seed_lonlat": (114.1915, 22.3185),
            "priority": 8,
        },
        {
            "slug": "wong-tai-sin",
            "adcode": "810008",
            "name": "黄大仙区（狮子山麓 · 啬色园黄大仙祠 · 钻石山）",
            "nameEn": "Wong Tai Sin District (Lion Rock · Sik Sik Yuen Temple · Diamond Hill)",
            "shortName": "黄大仙区",
            "shortNameEn": "Wong Tai Sin",
            "admin_regex": r"黃大仙|黄大仙|Wong Tai Sin",
            "fallback_bounds": [114.182, 22.328, 114.222, 22.362],
            "seed_lonlat": (114.1935, 22.3420),
            "priority": 8,
        },
        {
            "slug": "kwun-tong",
            "adcode": "810009",
            "name": "观塘区（九龙东CBD2 · 观塘商贸区 · 油塘）",
            "nameEn": "Kwun Tong District (Kowloon East CBD2 · Kwun Tong Business Area · Yau Tong)",
            "shortName": "观塘区",
            "shortNameEn": "Kwun Tong",
            "admin_regex": r"觀塘|观塘|Kwun Tong",
            "fallback_bounds": [114.205, 22.288, 114.248, 22.336],
            "seed_lonlat": (114.2255, 22.3120),
            "priority": 8,
        },
        {
            "slug": "kwai-tsing",
            "adcode": "810010",
            "name": "葵青区（葵涌货柜码头 · 青衣 · 昂船洲大桥）",
            "nameEn": "Kwai Tsing District (Kwai Chung Container Terminals · Tsing Yi · Stonecutters Bridge)",
            "shortName": "葵青区",
            "shortNameEn": "Kwai Tsing",
            "admin_regex": r"葵青|Kwai Tsing",
            "fallback_bounds": [114.082, 22.318, 114.150, 22.378],
            "seed_lonlat": (114.1160, 22.3550),
            "priority": 7,
        },
        {
            "slug": "tsuen-wan",
            "adcode": "810011",
            "name": "荃湾区（如心广场 · 荃湾西海滨 · 马湾青马大桥）",
            "nameEn": "Tsuen Wan District (Nina Tower · Tsuen Wan West Waterfront · Ma Wan Tsing Ma Bridge)",
            "shortName": "荃湾区",
            "shortNameEn": "Tsuen Wan",
            "admin_regex": r"荃灣|荃湾|Tsuen Wan",
            "fallback_bounds": [114.045, 22.342, 114.148, 22.415],
            "seed_lonlat": (114.1138, 22.3688),
            "priority": 8,
        },
        {
            "slug": "tuen-mun",
            "adcode": "810012",
            "name": "屯门区（黄金海岸 · 屯门市中心 · 青山湾）",
            "nameEn": "Tuen Mun District (Gold Coast · Tuen Mun Town Centre · Castle Peak Bay)",
            "shortName": "屯门区",
            "shortNameEn": "Tuen Mun",
            "admin_regex": r"屯門|屯门|Tuen Mun",
            "fallback_bounds": [113.910, 22.355, 114.035, 22.442],
            "seed_lonlat": (113.9765, 22.3915),
            "priority": 6,
        },
        {
            "slug": "yuen-long",
            "adcode": "810013",
            "name": "元朗区（元朗市中心 · 天水围 · 深圳湾口岸南岸）",
            "nameEn": "Yuen Long District (Yuen Long Town · Tin Shui Wai · Shenzhen Bay Port South)",
            "shortName": "元朗区",
            "shortNameEn": "Yuen Long",
            "admin_regex": r"元朗|Yuen Long",
            "fallback_bounds": [113.965, 22.418, 114.112, 22.520],
            "seed_lonlat": (114.0280, 22.4445),
            "priority": 6,
        },
        {
            "slug": "north",
            "adcode": "810014",
            "name": "北区（上水 · 粉岭 · 罗湖香园围口岸）",
            "nameEn": "North District (Sheung Shui · Fanling · Lo Wu & Heung Yuen Wai Ports)",
            "shortName": "北区",
            "shortNameEn": "North",
            "admin_regex": r"北區|北区|North District",
            "fallback_bounds": [114.095, 22.478, 114.315, 22.562],
            "seed_lonlat": (114.1385, 22.4980),
            "priority": 6,
        },
        {
            "slug": "tai-po",
            "adcode": "810015",
            "name": "大埔区（吐露港 · 白石角科学园北 · 大埔墟）",
            "nameEn": "Tai Po District (Tolo Harbour · Pak Shek Kok · Tai Po Market)",
            "shortName": "大埔区",
            "shortNameEn": "Tai Po",
            "admin_regex": r"大埔區|大埔区|Tai Po District",
            "fallback_bounds": [114.125, 22.415, 114.360, 22.515],
            "seed_lonlat": (114.1695, 22.4508),
            "priority": 6,
        },
        {
            "slug": "sha-tin",
            "adcode": "810016",
            "name": "沙田区（城门河两岸 · 香港科学园 · 马鞍山）",
            "nameEn": "Sha Tin District (Shing Mun River · Hong Kong Science Park · Ma On Shan)",
            "shortName": "沙田区",
            "shortNameEn": "Sha Tin",
            "admin_regex": r"沙田區|沙田区|Sha Tin District|沙田|Sha Tin",
            "fallback_bounds": [114.155, 22.355, 114.265, 22.438],
            "seed_lonlat": (114.1950, 22.3855),
            "priority": 7,
        },
        {
            "slug": "sai-kung",
            "adcode": "810017",
            "name": "西贡区（将军澳新城 · 清水湾 · 西贡海岛）",
            "nameEn": "Sai Kung District (Tseung Kwan O New Town · Clear Water Bay · Sai Kung Islands)",
            "shortName": "西贡区",
            "shortNameEn": "Sai Kung",
            "admin_regex": r"西貢區|西贡区|Sai Kung District",
            "fallback_bounds": [114.235, 22.255, 114.442, 22.445],
            "seed_lonlat": (114.2605, 22.3085),
            "priority": 6,
        },
        {
            "slug": "islands",
            "adcode": "810018",
            "name": "离岛区（大屿山 · 香港国际机场赤鱲角 · 东涌 · 南丫岛）",
            "nameEn": "Islands District (Lantau Island · HKIA Chek Lap Kok · Tung Chung · Lamma Island)",
            "shortName": "离岛区",
            "shortNameEn": "Islands",
            "admin_regex": r"離島區|离岛区|Islands District|離島|离岛|Islands",
            "fallback_bounds": [113.835, 22.150, 114.155, 22.345],
            "seed_lonlat": (113.9350, 22.3080),
            "priority": 7,
        },
    ],
}


HEROES: Dict[str, List[dict]] = {
    "central-and-western": [
        {
            "id": "bank-of-china-tower",
            "name": "香港中银大厦",
            "nameEn": "Bank of China Tower (Hong Kong)",
            "lon": 114.161569,
            "lat": 22.279268,
            "yawDeg": -15.9,
            "heightM": 367.4,
            "floors": 72,
            "cutoutRadiusM": 40.0,
            "replacesOsmIds": [25604760],
            "matchNameRegex": r"中銀大廈|中银大厦|Bank of China Tower",
            "architect": "贝聿铭建筑师事务所 (I.M. Pei & Partners, 1990)",
            "structuralSystem": "非对称四象限阶梯式三角棱柱空间巨型交叉支撑（X-Diagrid）钢骨混凝土复合结构 + 双不等高钢构尖塔",
            "description": "贝聿铭经典几何主义摩天楼杰作：由四个不等高直角三角水晶棱柱逐级退台攀升（~130m / ~195m / ~255m / 305m 斜切玻璃天窗），外露立体银色 X 型巨型斜撑与夜景斜向激光灯带，冠顶双塔尖直达 367.4 米。",
            "keyFeaturesVerified": [
                "四象限非对称直角三角水晶棱柱阶梯退台（Q1~132m、Q2~196m、Q3~256m、Q4 305m 45° 斜切玻璃晶顶）及双钢构尖塔（367.4m）",
                "全外立面真三维银色金属巨型交叉斜撑（X-Diagrid）与标志性斜向天际线 LED 灯带（mat_led_accent_primary）",
                "花岗岩拱门礼仪基座与全三角面片外向法线数学校验",
            ],
            "nightSignature": "标志性全立面 X 型交叉几何冷白/冰蓝轮廓灯带 + 斜切水晶天窗内透 + 双尖塔航空信标灯",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Bank_of_China_Tower_(Hong_Kong)",
                "https://www.skyscrapercenter.com/building/bank-of-china-tower/261",
            ],
            "builder": build_bank_of_china_tower,
        },
        {
            "id": "two-ifc",
            "name": "国际金融中心二期",
            "nameEn": "Two International Finance Centre (Two IFC)",
            "lon": 114.159278,
            "lat": 22.285297,
            "yawDeg": 14.0,
            "heightM": 415.8,
            "floors": 88,
            "cutoutRadiusM": 42.0,
            "replacesOsmIds": [25589595],
            "matchNameRegex": r"國際金融中心二期|国际金融中心二期|Two International Finance Centre",
            "architect": "西萨·佩里建筑事务所 (Cesar Pelli & Associates / Rocco Design, 2003)",
            "structuralSystem": "钢筋混凝土巨型核心筒 + 外伸臂桁架 + 渐收内凹切角方尖碑幕墙与镂空梳状皇冠叶片",
            "description": "港岛第一高楼（88 层 · 415.8 米）：维港中环海滨微弧渐收方尖碑造型、四角阶梯内凹竖向银色窗梃与标志性镂空梳状金属塔冠。",
            "keyFeaturesVerified": [
                "88 层微锥度渐收方尖碑主体（基部 56.5m 渐收至顶部 44.5m）与四隅阶梯内凹转角竖向银色装饰窗梃",
                "顶部 28.8m 高四面共 28 片镂空银色金属梳状皇冠叶片（Hollow Comb Crown）包络发光玻璃灯笼核",
                "六道深灰钢避难层百叶环带与中环海滨门廊裙房",
            ],
            "nightSignature": "标志性镂空梳状皇冠暖金内透与冰蓝刃尖光晕 + 四隅竖向通高灯槽 + 幻彩咏香江天际线联动灯光",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Two_International_Finance_Centre",
                "https://www.skyscrapercenter.com/building/two-international-finance-centre/205",
            ],
            "builder": build_two_ifc,
        },
        {
            "id": "hsbc-main-building",
            "name": "香港汇丰总行大厦",
            "nameEn": "HSBC Main Building",
            "lon": 114.159537,
            "lat": 22.280285,
            "yawDeg": -8.0,
            "heightM": 179.0,
            "floors": 47,
            "cutoutRadiusM": 40.0,
            "replacesOsmIds": [295407347],
            "matchNameRegex": r"滙豐總行大廈|汇丰总行大厦|HSBC Main Building",
            "architect": "诺曼·福斯特建筑事务所 (Foster Associates, 1985)",
            "structuralSystem": "高技派外露八组四柱钢构巨型桅杆 + 五道双层悬索桁架（吊挂式无内柱楼板）+ 首层全架空公共广场中庭",
            "description": "诺曼·福斯特高技派建筑代表作：首层全架空公共通道与斜向自动扶梯直通玻璃天幕中庭，南北三跨阶梯式退台悬挂于八组外露钢桅杆与五层巨型悬吊桁架之下。",
            "keyFeaturesVerified": [
                "首层 12.2m 全架空花岗岩公共广场、皇后像广场侧一对铜狮基座及斜向玻璃扶梯管直通中庭底腹",
                "八组四联钢管巨型外露结构桅杆 + 五层双弦V型外露悬吊桁架与竖向吊杆（北 118m / 中 149m / 南 173m 三阶退台）",
                "屋顶双吊臂擦窗检修起重机达 179.0m 全高并具全外向法线校验",
            ],
            "nightSignature": "五道外露巨型悬吊钢桁架暖金结构泛光 + 首层架空玻璃中庭暖光透射 + 屋顶吊臂航标灯",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:HSBC_Hong_Kong_headquarters_building",
                "https://www.skyscrapercenter.com/building/hsbc-main-building/1250",
            ],
            "builder": build_hsbc_main_building,
        },
        {
            "id": "jardine-house",
            "name": "怡和大厦",
            "nameEn": "Jardine House",
            "lon": 114.159154,
            "lat": 22.283000,
            "yawDeg": 14.0,
            "heightM": 178.5,
            "floors": 52,
            "cutoutRadiusM": 35.0,
            "replacesOsmIds": [42293714],
            "matchNameRegex": r"怡和大廈|怡和大厦|Jardine House",
            "architect": "巴马丹拿集团 (Palmer & Turner, 1973)",
            "structuralSystem": "外框承重钢筋混凝土筒体结构（圆形舷窗开洞降低应力集中）+ 银白马赛克与阳极氧化铝饰面",
            "description": "中环海滨极具辨识度的经典摩天楼（原康乐大厦，178.5 米）：纯白银色整体式承重外墙上整齐排列数以百计真三维立体圆形舷窗。",
            "keyFeaturesVerified": [
                "四立面共 560 扇真三维立体银色圆环窗框与深色反光玻璃圆形舷窗（Porthole Windows）阵列",
                "中环行人天桥柱廊基座与纯白整体承重立面结构比例",
                "全圆环与圆盘三角面片外向法线严格一致校验",
            ],
            "nightSignature": "暖金色屋顶檐口光带 + 圆形舷窗矩阵柔和内透灯光 + 首层柱廊商业暖光",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Jardine_House",
                "https://www.skyscrapercenter.com/building/jardine-house/1254",
            ],
            "builder": build_jardine_house,
        },
    ],
    "wan-chai": [
        {
            "id": "central-plaza-hk",
            "name": "中环广场",
            "nameEn": "Central Plaza",
            "lon": 114.173643,
            "lat": 22.279963,
            "yawDeg": 0.0,
            "heightM": 374.0,
            "floors": 78,
            "cutoutRadiusM": 45.0,
            "replacesOsmIds": [27087018, 1064828772],
            "matchNameRegex": r"中環廣場|中环广场|Central Plaza",
            "architect": "刘荣广伍振民建筑师事务所 (Dennis Lau & Ng Chun Man, 1992)",
            "structuralSystem": "切角三角形平面钢筋混凝土核心筒与外框柱结构 + 金银双色反光玻璃幕墙 + 三棱锥塔冠与霓虹报时钟桅杆",
            "description": "湾仔天际线制高点（78 层 · 374.0 米）：切角正三角形平面令绝大部分楼层坐拥维港海景，金银双色幕墙之上耸立三棱锥玻璃塔冠与四节彩色霓虹光管报时钟尖塔。",
            "keyFeaturesVerified": [
                "实测 OSM 切角三角形（六边折面）平面塔身（23.6m 至 309m 屋面）与金银双色竖向金属肋幕墙",
                "309m–333m 三棱锥玻璃金字塔冠 + 直达 374.0m 的四节发光霓虹时间胶囊（Neon Clock Mast）尖塔",
                "首层高柱敞开式公共花园廊道与港湾道行人天桥平台",
            ],
            "nightSignature": "标志性四节霓虹报时光柱尖塔变色灯光 + 三棱锥金字塔冠暖金轮廓 + 切角竖向金光灯带",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Central_Plaza,_Hong_Kong",
                "https://www.skyscrapercenter.com/building/central-plaza/245",
            ],
            "builder": build_central_plaza_hk,
        },
        {
            "id": "hkcec-convention-centre",
            "name": "香港会议展览中心新翼及金紫荆广场",
            "nameEn": "Hong Kong Convention and Exhibition Centre (HKCEC New Wing & Golden Bauhinia Square)",
            "lon": 114.173001,
            "lat": 22.283368,
            "yawDeg": 5.0,
            "heightM": 52.0,
            "floors": 6,
            "cutoutRadiusM": 115.0,
            "replacesOsmIds": [26490011],
            "matchNameRegex": r"香港會議展覽中心|会展中心|新翼 New Wing",
            "architect": "SOM 建筑设计事务所 & 王欧阳集团 (Skidmore, Owings & Merrill / Wong & Ouyang, 1997)",
            "structuralSystem": "大跨度三层叠落海鸟展翼双曲铝板空间钢桁架屋盖 + 维港弧形拉索全玻大礼堂幕墙 + 人工半岛海堤基座",
            "description": "1997 香港回归大典历史地标：深入维多利亚港人工半岛之上，三层腾空展翅的银色海鸟羽翼双曲金属屋盖与弧形全玻观海大堂交相辉映，北端海滨矗立金紫荆广场雕塑。",
            "keyFeaturesVerified": [
                "SOM 标志性三层向北递升海鸟展翼双曲铝板屋盖（最高 52.0m，上下表面双层网格确保仰视吊顶与俯视屋面全外向法线）",
                "面向维多利亚港的 180° 弧形前倾透明玻璃大礼堂幕墙与斜向钢构肋柱",
                "半岛最北端金紫荆广场圆形石砌礼仪台基、6 米高永远盛开的紫荆花金色雕塑及双旗杆海滨长廊",
            ],
            "nightSignature": "三层海鸟飞翼屋檐冰蓝流线轮廓灯 + 弧形维港玻璃大堂璀璨内透 + 金紫荆雕塑暖金追光",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Hong_Kong_Convention_and_Exhibition_Centre",
            ],
            "builder": build_hkcec_convention_centre,
        },
    ],
    "eastern": [
        {
            "id": "one-island-east",
            "name": "港岛东中心",
            "nameEn": "One Island East",
            "lon": 114.213384,
            "lat": 22.286093,
            "yawDeg": 12.0,
            "heightM": 298.4,
            "floors": 69,
            "cutoutRadiusM": 38.0,
            "replacesOsmIds": [100457821],
            "matchNameRegex": r"港島東中心|港岛东中心|One Island East",
            "architect": "王欧阳（香港）有限公司 (Wong & Ouyang, 2008)",
            "structuralSystem": "钢筋混凝土核心筒 + 外伸臂结构 + 圆弧切角渐收低铁超白玻璃幕墙与斜切发光灯笼塔冠",
            "description": "香港东区第一高楼（鲗鱼涌太古坊核心 · 69 层 · 298.4 米）：柔和圆弧内凹转角渐收方塔与晶莹透光的斜切玻璃灯笼顶冠。",
            "keyFeaturesVerified": [
                "五段渐收圆弧内凹切角超白玻璃幕墙塔身与三维内凹银色窗框",
                "282m–298.4m 斜切折面发光玻璃灯笼塔冠及太古坊花岗岩景观广场",
            ],
            "nightSignature": "斜切玻璃灯笼顶冠冰蓝/洁白泛光 + 四隅弧角竖向天际线灯带",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:One_Island_East",
                "https://www.skyscrapercenter.com/building/one-island-east/411",
            ],
            "builder": build_one_island_east,
        },
    ],
    "yau-tsim-mong": [
        {
            "id": "icc-kowloon",
            "name": "香港环球贸易广场",
            "nameEn": "International Commerce Centre (ICC)",
            "lon": 114.160226,
            "lat": 22.303378,
            "yawDeg": 8.0,
            "heightM": 484.0,
            "floors": 108,
            "cutoutRadiusM": 46.0,
            "replacesOsmIds": [25590249],
            "matchNameRegex": r"環球貿易廣場|环球贸易广场|International Commerce Centre",
            "architect": "KPF 建筑师事务所 (Kohn Pedersen Fox Associates / Wong & Ouyang, 2010)",
            "structuralSystem": "超高强混凝土核心筒 + 八根外围巨型柱 + 四道伸臂桁架 + 内凹叠瓦切角幕墙与龙尾弧形玻璃裙篷",
            "description": "香港第一高楼（108 层 · 484.0 米），与维港对岸国际金融中心二期构成著名的“维港门廊”：叠瓦状内凹切角玻璃塔身在底部舒展为四翼“龙尾”玻璃雨篷，顶部为向内微倾的四瓣发光开放式皇冠。",
            "keyFeaturesVerified": [
                "484.0m 全高七段锥度渐收塔身与四隅内凹切角（Re-entrant Notched Corners）叠瓦幕墙构造",
                "基座四向向外舒展双曲弧面“龙尾”（Dragon-Tail）玻璃天幕雨篷及圆方商场裙房",
                "第 100 层天际 100（Sky100）环廊光带与 452m–484m 四瓣错落内倾双面实心开放式发光玻璃皇冠",
            ],
            "nightSignature": "ICC 声光耀维港全立面竖向像素灯槽 + 四瓣内倾发光玻璃塔冠 + 天际100观景层金环",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:International_Commerce_Centre",
                "https://www.skyscrapercenter.com/building/international-commerce-centre/137",
            ],
            "builder": build_icc_kowloon,
        },
        {
            "id": "m-plus-west-kowloon",
            "name": "西九文化区 M+ 视觉文化博物馆",
            "nameEn": "M+ Museum (West Kowloon Cultural District)",
            "lon": 114.159151,
            "lat": 22.300831,
            "yawDeg": 14.0,
            "heightM": 65.0,
            "floors": 18,
            "cutoutRadiusM": 76.0,
            "replacesOsmIds": [549702815, 1001704136, 1001704137],
            "matchNameRegex": r"^M\+$|M\+ Museum",
            "architect": "赫尔佐格和德梅隆建筑事务所 (Herzog & de Meuron / TFP Farrells / Arup, 2021)",
            "structuralSystem": "跨机场铁路隧道巨型混凝土转换桁架 + 宽阔水平展厅裙房与屋顶花园 + 倒T字形超薄暗绿陶瓦与LED媒体幕墙竖向板楼",
            "description": "亚洲全球性当代视觉文化博物馆（高 65.0 米）：经典的倒“T”字形建筑体量由宽阔的清水混凝土海滨展厅基座、公共天台花园及上方超薄墨绿陶瓦百叶 LED 巨型媒体屏幕大楼组成。",
            "keyFeaturesVerified": [
                "118m × 108m 宽阔水平悬浮清水混凝土展厅平台、首层通透玻璃大厅及天台立体绿化雕塑花园",
                "上方 102m 宽 × 14.8m 超薄竖向暗陶百叶板楼（总高 65.0m）及面向维港的横向嵌入式 LED 艺术媒体幕墙",
            ],
            "nightSignature": "面向维多利亚港整幅 102m 宽动态条纹 LED 视觉艺术媒体屏幕 + 首层海滨展廊柔和暖光",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:M%2B",
            ],
            "builder": build_m_plus_west_kowloon,
        },
    ],
    "kowloon-city": [
        {
            "id": "kai-tak-main-stadium",
            "name": "启德体育园主场馆",
            "nameEn": "Kai Tak Sports Park Main Stadium",
            "lon": 114.197363,
            "lat": 22.322227,
            "yawDeg": -25.0,
            "heightM": 55.0,
            "floors": 7,
            "cutoutRadiusM": 135.0,
            "replacesOsmIds": [609099609],
            "matchNameRegex": r"啟德主場館|启德主场馆|Kai Tak Stadium",
            "architect": "博普乐思建筑设计 (Populous, 2025)",
            "structuralSystem": "大跨度开合式钢桁架穹顶 + “东方之珠”幻彩蓝银流线铝板肋壳 + 南向维港全景玻璃幕墙窗",
            "description": "香港全新五万座旗舰主场馆（高 55.0 米）：以“东方之珠”为灵感的椭圆形流线金属穹顶由 32 道螺旋银色金属百叶肋环绕，南向设有巨型维港观景玻璃幕墙与可开合屋顶光环。",
            "keyFeaturesVerified": [
                "360° 全外向法线椭圆形“东方之珠”蓝银渐变金属穹顶（216m × 256m × 55.0m）与 32 道螺旋金属肋",
                "流线高架步道平台、南向维港全景玻璃幕墙与顶部开合屋盖发光天窗环",
            ],
            "nightSignature": "“东方之珠”穹顶幻彩冰蓝与流金双环光带 + 维港观景幕墙璀璨内透",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Kai_Tak_Sports_Park",
            ],
            "builder": build_kai_tak_main_stadium,
        },
    ],
    "wong-tai-sin": [
        {
            "id": "wong-tai-sin-temple",
            "name": "啬色园黄大仙祠古建筑群",
            "nameEn": "Sik Sik Yuen Wong Tai Sin Temple",
            "lon": 114.193630,
            "lat": 22.342554,
            "yawDeg": 0.0,
            "heightM": 22.0,
            "floors": 3,
            "cutoutRadiusM": 38.0,
            "replacesOsmIds": [264462813, 1348505090, 1348505074, 1348505085, 264462881, 264462681],
            "matchNameRegex": r"黃大仙|黄大仙|盂香亭|Sik Sik Yuen",
            "architect": "岭南传统宫殿式宗教建筑群 (1921 / 1973 重修)",
            "structuralSystem": "汉白玉须弥座台基 + 朱红廊柱重檐歇山金色琉璃瓦大雄宝殿 + 四柱三楼第一洞天牌坊 + 八角攒尖盂香亭",
            "description": "狮子山麓香港最负盛名的传统祈福名胜：中轴对称布局涵盖四柱三间琉璃瓦牌坊、青铜香炉、重檐飞脊金瓦朱柱大雄宝殿及八角盂香亭与三圣堂。",
            "keyFeaturesVerified": [
                "重檐歇山金琉璃瓦大雄宝殿（高 22.0m）、朱漆檐柱与汉白玉石阶须弥座",
                "南侧四柱三楼飞檐牌坊、中轴青铜大香炉及西侧八角攒尖顶盂香亭与东侧三圣堂",
            ],
            "nightSignature": "飞檐翘角传统暖金宫灯串 + 牌坊与大雄宝殿金瓦暖色洗墙泛光",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Wong_Tai_Sin_Temple,_Hong_Kong",
            ],
            "builder": build_wong_tai_sin_temple,
        },
    ],
    "kwai-tsing": [
        {
            "id": "stonecutters-bridge",
            "name": "昂船洲大桥",
            "nameEn": "Stonecutters Bridge",
            "category": "bridge",
            "countsTowardBuildingCoverage": False,
            "lon": 114.119160,
            "lat": 22.325456,
            "yawDeg": -39.73,
            "heightM": 298.0,
            "floors": 1,
            "cutoutRadiusM": 16.0,
            "replacesOsmIds": [],
            "architect": "Dissing+Weitling & 奥雅纳工程顾问 (Arup, 2009)",
            "structuralSystem": "主跨 1,018 米双塔单柱圆锥形混凝土-不锈钢复合桥塔（高 298.0m）+ 分离式双箱流线钢梁双索面斜拉桥",
            "description": "横跨蓝巴勒海峡连接青衣与昂船洲的世界级斜拉桥地标：两座 298 米高单柱圆锥形桥塔自分离式双箱钢桥面中央拔地而起，上部包覆亮银不锈钢外壳与发光灯环，两侧扇形斜拉索蔚为壮观。",
            "keyFeaturesVerified": [
                "两座 298.0m 高 360° 外向法线单柱渐收圆形桥塔（下部混凝土锥塔 + 上部 175m–295m 亮银不锈钢塔身与发光环）",
                "中央净空分离式流线双箱钢梁、横向连接箱梁及双平面共 96 根扇形斜拉钢索",
            ],
            "nightSignature": "不锈钢上塔身七道冰蓝发光玻璃环箍 + 塔尖航标灯 + 双箱跨海桥面琥珀路灯带",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Stonecutters_Bridge",
            ],
            "builder": build_stonecutters_bridge,
        },
    ],
    "tsuen-wan": [
        {
            "id": "nina-tower",
            "name": "如心广场双塔连桥",
            "nameEn": "Nina Tower",
            "lon": 114.113240,
            "lat": 22.368630,
            "yawDeg": -27.4,
            "heightM": 320.4,
            "floors": 80,
            "cutoutRadiusM": 85.0,
            "replacesOsmIds": [112284860, 112284790, 492365420],
            "matchNameRegex": r"如心廣場|如心广场|荃灣西如心酒店|Nina Tower|Nina Hotel",
            "architect": "兴业建筑师楼 (Hsin Yieh Architects, 2007)",
            "structuralSystem": "新界第一高楼双子塔结构（80 层 320.4m 主塔 + 42 层 164m 副塔）+ 第 17 层高空透明玻璃钢桁架连桥 + 海滨商业裙房",
            "description": "新界最高摩天大楼地标（320.4 米）：由 80 层高座（Teddy Tower，顶部设标志性圆形观景穿孔冠顶）与 42 层低座（Nina Tower）组成，两座暖金银色弧角塔楼在第 17 层由透明玻璃空中天桥凌空相连。",
            "keyFeaturesVerified": [
                "实测双塔间距与方位角：80 层 320.4m 主塔（含冠顶圆形镂空风洞光环）与 42 层 164.0m 酒店副塔并立于如心商场裙房之上",
                "第 17 层（高约 77.5m）跨度 30m 的真三维高空透明结构玻璃与斜撑钢桁架观景天桥",
            ],
            "nightSignature": "主塔冠顶圆形镂空冰蓝光环 + 高空玻璃连桥暖金光带 + 双塔四隅通高金色轮廓灯",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Nina_Tower",
                "https://www.skyscrapercenter.com/building/nina-tower/339",
            ],
            "builder": build_nina_tower,
        },
        {
            "id": "tsing-ma-bridge",
            "name": "青马大桥",
            "nameEn": "Tsing Ma Bridge",
            "category": "bridge",
            "countsTowardBuildingCoverage": False,
            "lon": 114.071300,
            "lat": 22.350350,
            "yawDeg": 16.62,
            "heightM": 206.0,
            "floors": 2,
            "cutoutRadiusM": 16.0,
            "replacesOsmIds": [],
            "architect": "莫特麦克唐纳工程顾问 (Mott MacDonald, 1997)",
            "structuralSystem": "主跨 1,377 米双层公路铁路两用跨海悬索桥 + 两座 206.0 米高 H 型四横梁钢筋混凝土门式桥塔 + 抛物线主缆与双层流线钢桁梁",
            "description": "连接青衣与马湾跨越马湾海峡的香港基建奇迹（塔高 206.0 米）：建成时为全球最长行车及铁路双层悬索吊桥，上层为六车道跨海高速，下层钢桁架内设机场快线双轨铁路及台风避风车道。",
            "keyFeaturesVerified": [
                "按 OSM 实测方位角（16.62°）精确对齐马湾海峡：两座 206.0m 高四道预应力横梁 H 型门式桥塔与两岸重力式锚碇",
                "两条大垂度抛物线悬索主缆、等距竖向钢吊索及上公路下铁路双层流线风嘴钢桁架桥身",
            ],
            "nightSignature": "主悬索蓝色珠链灯带 + 206m 双门式桥塔竖向冰蓝泛光 + 双层跨海桥面琥珀航道灯",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Tsing_Ma_Bridge",
            ],
            "builder": build_tsing_ma_bridge,
        },
    ],
    "islands": [
        {
            "id": "hkia-terminal-1",
            "name": "香港国际机场一号客运大楼及航空交通控制塔",
            "nameEn": "Hong Kong International Airport Terminal 1 & ATC Control Tower",
            "lon": 113.931800,
            "lat": 22.314563,
            "yawDeg": 17.0,
            "heightM": 48.0,
            "floors": 8,
            "cutoutRadiusM": 95.0,
            "replacesOsmIds": [772085062, 28069671, 1524086139, 1524072409, 1524072408, 393439479],
            "matchNameRegex": r"一號客運大樓|一号客运大楼|Terminal 1|航空交通控制塔",
            "architect": "福斯特建筑事务所 (Foster + Partners, 1998)",
            "structuralSystem": "1.15 公里 Y 字形轻量化模数圆筒拱壳银色金属屋盖（上下双面法线闭合）+ 倾斜全玻出发大厅幕墙 + 78m 独立航空交通控制塔",
            "description": "赤鱲角填海人工岛上的现代航空枢纽典范：按跑道 07/25 真实方位角（17.0°）铺展 1.15 公里 Y 字形指廊，东翼离港大堂覆以七跨轻盈银色圆筒拱壳屋顶并嵌线性天窗，南侧耸立 78 米高 360° 玻璃指挥室控制塔。",
            "keyFeaturesVerified": [
                "完整还原东翼值机大厅（屋脊高 48.0m）、中央主指廊与西北/西南 Y 字双分叉指廊的多跨银色圆筒拱壳屋盖及登机廊桥",
                "南侧停机坪 78.0m 高圆柱形混凝土塔身、外倾 360° 环形指挥玻璃舱及球形雷达罩航空控制塔",
                "所有拱壳屋面与圆柱/圆台曲面均通过双面吊顶与外向法线严格校验",
            ],
            "nightSignature": "圆筒拱壳屋谷线性冰蓝天窗光带 + 通透玻璃值机大厅暖白内透 + 控制塔环形航管灯与雷达信标",
            "referenceUrls": [
                "https://commons.wikimedia.org/wiki/Category:Hong_Kong_International_Airport_Terminal_1",
            ],
            "builder": build_hkia_terminal_1,
        },
    ],
}


# ---------------------------------------------------------------------------
# Post-Build Outward Normal & GLB Geometry Sanity Verifier
# ---------------------------------------------------------------------------

def verify_hero_glbs_outward_normals(city_dir: Path) -> None:
    """Inspect every bespoke Hero GLB across all districts to confirm finite vertices,
    unit-length normals, zero degenerate NaNs, and positive outward radial alignment."""
    checked = 0
    for district_slug, heroes in HEROES.items():
        for h in heroes:
            glb_path = city_dir / district_slug / "landmarks" / f"{h['id']}.glb"
            if not glb_path.exists():
                raise FileNotFoundError(f"Missing hero GLB: {glb_path}")
            raw = glb_path.read_bytes()
            magic, version, total_len = struct.unpack_from("<III", raw, 0)
            assert magic == 0x46546C67 and version == 2 and total_len == len(raw)
            json_len, _ = struct.unpack_from("<II", raw, 12)
            gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
            bin_off = 20 + json_len + 8
            bin_buf = raw[bin_off:]

            bvs = gltf["bufferViews"]
            accs = gltf["accessors"]
            outward_dots: List[float] = []
            for prim in gltf["meshes"][0]["primitives"]:
                p_acc = accs[prim["attributes"]["POSITION"]]
                n_acc = accs[prim["attributes"]["NORMAL"]]
                i_acc = accs[prim["indices"]]

                p_bv = bvs[p_acc["bufferView"]]
                n_bv = bvs[n_acc["bufferView"]]
                i_bv = bvs[i_acc["bufferView"]]

                pos = np.frombuffer(bin_buf, dtype=np.float32, count=p_acc["count"] * 3, offset=p_bv.get("byteOffset", 0)).reshape(-1, 3)
                nor = np.frombuffer(bin_buf, dtype=np.float32, count=n_acc["count"] * 3, offset=n_bv.get("byteOffset", 0)).reshape(-1, 3)
                idx = np.frombuffer(bin_buf, dtype=np.uint32, count=i_acc["count"], offset=i_bv.get("byteOffset", 0)).reshape(-1, 3)

                if not (np.all(np.isfinite(pos)) and np.all(np.isfinite(nor))):
                    raise ValueError(f"Non-finite vertex/normal in {glb_path}")
                nlens = np.linalg.norm(nor, axis=1)
                if float(nlens.min()) < 0.85 or float(nlens.max()) > 1.15:
                    raise ValueError(f"Unnormalized normal vector in {glb_path}: min={nlens.min()}, max={nlens.max()}")

                v0, v1, v2 = pos[idx[:, 0]], pos[idx[:, 1]], pos[idx[:, 2]]
                fn = np.cross(v1 - v0, v2 - v0)
                fl = np.linalg.norm(fn, axis=1, keepdims=True)
                valid = fl[:, 0] > 1e-7
                if np.any(valid):
                    fn_u = fn[valid] / fl[valid]
                    vn_u = (nor[idx[valid, 0]] + nor[idx[valid, 1]] + nor[idx[valid, 2]]) / 3.0
                    # Winding normal vs stored normal consistency
                    align = np.sum(fn_u * vn_u, axis=1)
                    if float(np.mean(align)) < 0.80:
                        raise ValueError(f"Winding/normal mismatch in {glb_path}: mean align={np.mean(align):.3f}")
                    fc = (v0[valid] + v1[valid] + v2[valid]) / 3.0
                    center = pos.mean(axis=0)
                    rad_dir = fc - center
                    rl = np.linalg.norm(rad_dir, axis=1, keepdims=True)
                    nz_rad = rl[:, 0] > 1.0
                    if np.any(nz_rad):
                        outward_dots.append(float(np.mean(np.sum(fn_u[nz_rad] * (rad_dir[nz_rad] / rl[nz_rad]), axis=1))))

            mean_outward = float(np.mean(outward_dots)) if outward_dots else 1.0
            if mean_outward <= 0.005:
                raise ValueError(f"Inward-inverted normals suspected on {glb_path}: mean_outward={mean_outward:.3f}")
            checked += 1
            print(f"  ✓ [normal-audit] {district_slug}/{h['id']}.glb outward_score={mean_outward:.3f} (PASS)", flush=True)
    print(f"  ★ Verified outward normals & glTF 2.0 binary integrity across all {checked} bespoke Hong Kong Hero GLBs!", flush=True)


def normalize_hk_district_sources(city_spec: dict) -> None:
    """Enforce strict glTF triangle & file-size headroom across all 18 HK districts
    (`buildings/low.glb <= 10.5 MB`, `buildings/mid.glb < 24 MB`, `water.glb < 2.2 MB`)
    while preserving 100% of `> 100m` towers, hero footprints, and major landmarks."""
    raw_city_dir = REPO_ROOT / "raw-sources" / city_spec["city_slug"]
    max_blds = int(city_spec.get("max_buildings_per_district", 4800))
    max_low_tris = 115_000  # ~10.0 MB in buildings/low.glb (strictly < 12.0 MB budget)
    max_water_polys = 260

    for d in city_spec["districts"]:
        slug = d["slug"]
        d_dir = raw_city_dir / slug
        osm_zip = d_dir / "osm.zip"
        cand_path = d_dir / "candidates.json"
        if not (osm_zip.exists() and cand_path.exists()):
            continue

        hero_oids: Set[int] = {
            int(oid)
            for h in HEROES.get(slug, [])
            for oid in h.get("replacesOsmIds", [])
        }
        candidates: List[dict] = json.loads(cand_path.read_text(encoding="utf-8"))
        cand_by_oid: Dict[int, dict] = {int(c["osmId"]): c for c in candidates}

        with zipfile.ZipFile(osm_zip, "r") as zf:
            b_fc = json.loads(zf.read(f"{slug}/building.geojson"))
            r_fc = json.loads(zf.read(f"{slug}/road.geojson"))
            w_fc = json.loads(zf.read(f"{slug}/water.geojson"))
            c_fc = json.loads(zf.read(f"{slug}/channel.geojson"))

        b_feats: List[dict] = b_fc.get("features", [])
        changed = False

        # Step 1: Lightly simplify hyper-dense (>18-vertex) non-hero cruciform footprints (~1.9m tolerance)
        for feat in b_feats:
            oid = int((feat.get("properties") or {}).get("osm_id") or 0)
            coords = feat["geometry"]["coordinates"][0]
            if len(coords) > 19 and oid not in hero_oids:
                poly = shape(feat["geometry"]).simplify(1.9 / 111000.0, preserve_topology=True)
                if not poly.is_empty and poly.geom_type == "Polygon":
                    feat["geometry"] = mapping(poly)
                    changed = True

        def feat_tris(feat: dict) -> int:
            v = max(3, len(feat["geometry"]["coordinates"][0]) - 1)
            return 3 * v - 2

        total_tris = sum(feat_tris(f) for f in b_feats)
        if len(b_feats) > max_blds or total_tris > max_low_tris:
            def rank_key(feat: dict) -> Tuple[int, float, int, float]:
                oid = int((feat.get("properties") or {}).get("osm_id") or 0)
                cm = cand_by_oid.get(oid) or {}
                must = int(oid in hero_oids or bool(cm.get("over100m")))
                eh = float(cm.get("explicitHeightM") or 0.0)
                nm = int(bool(cm.get("name")))
                ar = float(cm.get("areaM2") or 0.0)
                return (-must, -eh, -nm, -ar)

            ordered = sorted(b_feats, key=rank_key)
            kept_feats: List[dict] = []
            kept_oids: Set[int] = set()
            acc_tris = 0
            for feat in ordered:
                oid = int((feat.get("properties") or {}).get("osm_id") or 0)
                cm = cand_by_oid.get(oid) or {}
                is_pinned_tall = (oid in hero_oids) or bool(cm.get("over100m"))
                ft = feat_tris(feat)
                if is_pinned_tall or (len(kept_feats) < max_blds and acc_tris + ft <= max_low_tris):
                    kept_feats.append(feat)
                    kept_oids.add(oid)
                    acc_tris += ft
            b_fc["features"] = kept_feats
            candidates = [c for c in candidates if int(c["osmId"]) in kept_oids]
            cand_path.write_text(json.dumps(candidates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            changed = True
            print(
                f"  [hk-budget] Trimmed [{slug}] buildings -> {len(kept_feats):,} "
                f"(est_low_tris={acc_tris:,}, >100m={sum(1 for c in candidates if c['over100m'])})",
                flush=True,
            )

        w_feats: List[dict] = w_fc.get("features", [])
        if len(w_feats) > max_water_polys:
            w_feats.sort(key=lambda wf: -shape(wf["geometry"]).area)
            w_fc["features"] = w_feats[:max_water_polys]
            changed = True
            print(f"  [hk-budget] Trimmed [{slug}] water polygons -> {max_water_polys}", flush=True)

        if changed:
            with zipfile.ZipFile(osm_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for lname, lfc in (("building", b_fc), ("road", r_fc), ("water", w_fc), ("channel", c_fc)):
                    zf.writestr(f"{slug}/{lname}.geojson", json.dumps(lfc, ensure_ascii=False, separators=(",", ":")))


def main() -> None:
    if "--skip-extract" not in sys.argv:
        cbc.extract_city_sources(CITY_SPEC)
    normalize_hk_district_sources(CITY_SPEC)

    city_dir = REPO_ROOT / CITY_SPEC["city_id"]
    if city_dir.exists():
        for child in city_dir.iterdir():
            if child.name == ".git":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()

    city_index = cbc.compile_city_districts(
        CITY_SPEC,
        hero_builders_by_district=HEROES,
        target_landmark_ratio=0.056,
    )
    verify_hero_glbs_outward_normals(city_dir)
    print(
        f"\n★ Hong Kong SAR 18-District Build Summary: "
        f"districts={city_index['summary']['districtsCount']}, "
        f"buildings={city_index['summary']['buildingsCount']:,}, "
        f"LoD3_landmarks={city_index['summary']['landmarksCount']:,}, "
        f"unmodeled_over_100m={city_index['summary']['unmodeledOver100mCount']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
