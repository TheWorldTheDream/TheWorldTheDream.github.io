#!/usr/bin/env python3
"""Shared GTA Open-World Grade LoD3 Architectural Sculpting Kit (`pipeline/landmark_kit.py`).

Provides:
  1. `LandmarkScene` with canonical 4-channel `/materials/<id>/` PBR slots and night-lighting groups.
  2. True 3D architectural detailing primitives:
       - `add_recessed_facade` / `add_recessed_building_box` (0.45m deep window reveals + 3D mullions + reflective glass)
       - `add_grand_staircase`, `add_plaza_base`, `add_entrance_canopy`, `add_boulevard_tree`, `add_streetlamp`
       - `add_flying_eave_roof` (authentic Jiangnan upturned flying eaves + corner ridges + hanging warm lanterns)
       - `add_rooftop_penthouse_kit` (HVAC chillers, cooling fans, balustrade, helipad/spire, LED halo)
  3. 8 distinct parametric multi-volume LoD3 sculptors calibrated to real OSM building footprints
     (`span_x_m`, `span_z_m`, `height_m`, `yaw_deg`) for district-wide 1%+ LoD3 landmark coverage.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from gltf_util import MeshBuilder, write_glb


class LandmarkScene:
    """Canonical material-grouped builder container for a single LoD3 `.glb` landmark."""

    def __init__(self, scene_name: str) -> None:
        self.scene_name = scene_name
        self.stone = MeshBuilder("mat_facade_office_stone", material_id="mat_facade_office_stone")
        self.conc = MeshBuilder("mat_concrete_architectural", material_id="mat_concrete_architectural")
        self.granite = MeshBuilder("mat_granite_paving_plaza", material_id="mat_granite_paving_plaza")
        self.brick = MeshBuilder("mat_facade_brick_academic", material_id="mat_facade_brick_academic")
        self.jiangnan = MeshBuilder("mat_facade_jiangnan_whitewall", material_id="mat_facade_jiangnan_whitewall")
        self.retail = MeshBuilder("mat_facade_retail_podium", material_id="mat_facade_retail_podium")

        self.curtain_sky = MeshBuilder("mat_glass_curtain_sky", material_id="mat_glass_curtain_sky")
        self.curtain_teal = MeshBuilder("mat_glass_curtain_teal", material_id="mat_glass_curtain_teal")
        self.curtain_gold = MeshBuilder("mat_glass_curtain_gold", material_id="mat_glass_curtain_gold")
        self.curtain_charcoal = MeshBuilder("mat_glass_curtain_charcoal", material_id="mat_glass_curtain_charcoal")
        self.glass = MeshBuilder("mat_glass_clear_structural", material_id="mat_glass_clear_structural")

        self.silver = MeshBuilder("mat_metal_anodized_silver", material_id="mat_metal_anodized_silver")
        self.bronze = MeshBuilder("mat_metal_champagne_bronze", material_id="mat_metal_champagne_bronze")
        self.dark_steel = MeshBuilder("mat_steel_structural_dark", material_id="mat_steel_structural_dark")
        self.shell = MeshBuilder("mat_shell_ptfe_perforated", material_id="mat_shell_ptfe_perforated")
        self.clay_tile = MeshBuilder("mat_roof_clay_tile_jiangnan", material_id="mat_roof_clay_tile_jiangnan")
        self.wood = MeshBuilder("mat_wood_timber_traditional", material_id="mat_wood_timber_traditional")

        self.foliage = MeshBuilder(
            "foliage_camphor_canopy",
            base_color=(0.16, 0.39, 0.22, 1.0),
            metallic=0.02,
            roughness=0.82,
        )
        self.pool = MeshBuilder(
            "reflecting_water_mirror_pool",
            base_color=(0.06, 0.28, 0.42, 0.94),
            metallic=0.85,
            roughness=0.05,
            emissive=(0.02, 0.08, 0.14),
            alpha_mode="BLEND",
        )
        self.led_primary = MeshBuilder(
            "mat_led_accent_primary",
            base_color=(0.72, 0.94, 1.0, 1.0),
            metallic=0.25,
            roughness=0.18,
            emissive=(0.45, 0.88, 1.0),
        )
        self.led_secondary = MeshBuilder(
            "mat_led_accent_secondary",
            base_color=(1.0, 0.88, 0.64, 1.0),
            metallic=0.30,
            roughness=0.20,
            emissive=(1.0, 0.78, 0.38),
        )
        self.warm_lamp = MeshBuilder(
            "palace_luminaire_warm",
            base_color=(1.0, 0.92, 0.74, 1.0),
            metallic=0.15,
            roughness=0.22,
            emissive=(1.0, 0.82, 0.46),
        )

    def curtain_by_style(self, style: str) -> Tuple[MeshBuilder, MeshBuilder]:
        if style == "gold":
            return self.curtain_gold, self.bronze
        if style == "charcoal":
            return self.curtain_charcoal, self.dark_steel
        if style == "sky":
            return self.curtain_sky, self.silver
        return self.curtain_teal, self.silver

    def write(self, out_path: Path) -> Dict[str, int]:
        all_slots = [
            self.stone, self.conc, self.granite, self.brick, self.jiangnan, self.retail,
            self.curtain_sky, self.curtain_teal, self.curtain_gold, self.curtain_charcoal, self.glass,
            self.silver, self.bronze, self.dark_steel, self.shell, self.clay_tile, self.wood,
            self.foliage, self.pool, self.led_primary, self.led_secondary, self.warm_lamp,
        ]
        active = [b for b in all_slots if b.vertex_count > 0]
        return write_glb(out_path, active, scene_name=self.scene_name)


def add_recessed_facade(
    wall_mb: MeshBuilder,
    frame_mb: MeshBuilder,
    glass_mb: MeshBuilder,
    center: Tuple[float, float, float],
    right_dir: Tuple[float, float, float],
    normal_dir: Tuple[float, float, float],
    width: float,
    y_bottom: float,
    y_top: float,
    bays: int,
    floors: int,
    pier_ratio: float = 0.24,
    spandrel_ratio: float = 0.28,
    recess_m: float = 0.46,
    sub_mullions: int = 1,
) -> None:
    rx, _, rz = right_dir
    nx, _, nz = normal_dir
    cx, _, cz = center
    total_h = y_top - y_bottom
    if total_h <= 0.5 or width <= 0.5 or bays < 1 or floors < 1:
        return

    bay_w = width / bays
    floor_h = total_h / floors
    pier_w = bay_w * pier_ratio
    spand_h = floor_h * spandrel_ratio
    yaw = math.atan2(-rz, rx)

    def wp(u: float, y: float, d: float) -> Tuple[float, float, float]:
        return (cx + u * rx + d * nx, y, cz + u * rz + d * nz)

    for b in range(bays + 1):
        pw = pier_w * (0.75 if b in (0, bays) else 1.0)
        u_mid = -width * 0.5 + b * bay_w
        if b == 0:
            u_mid += pw * 0.5
        elif b == bays:
            u_mid -= pw * 0.5
        px, _, pz = wp(u_mid, 0.0, -recess_m * 0.42)
        wall_mb.add_box(px, y_bottom + total_h * 0.5, pz, pw, total_h, recess_m * 1.08, yaw=yaw, uv_meter_tile=6.0)

    for fl in range(floors + 1):
        sh = spand_h * (0.7 if fl in (0, floors) else 1.0)
        yc = y_bottom + fl * floor_h
        if fl == 0:
            yc += sh * 0.5
        elif fl == floors:
            yc -= sh * 0.5
        sx, _, sz = wp(0.0, 0.0, -recess_m * 0.40)
        wall_mb.add_box(sx, yc, sz, width, sh, recess_m * 0.94, yaw=yaw, uv_meter_tile=6.0)

    # Single recessed glass backdrop per facade + 3D slim aluminum sub-mullions (clean & crisp triangle efficiency!)
    d_glass = -recess_m * 0.80
    p0 = wp(-width * 0.5 + pier_w * 0.3, y_bottom + spand_h * 0.3, d_glass)
    p1 = wp(width * 0.5 - pier_w * 0.3, y_bottom + spand_h * 0.3, d_glass)
    p2 = wp(width * 0.5 - pier_w * 0.3, y_top - spand_h * 0.3, d_glass)
    p3 = wp(-width * 0.5 + pier_w * 0.3, y_top - spand_h * 0.3, d_glass)
    glass_mb.add_quad(
        p0, p1, p2, p3,
        (0.0, total_h / 16.0), (width / 12.0, total_h / 16.0), (width / 12.0, 0.0), (0.0, 0.0),
    )

    if sub_mullions > 0:
        for b in range(bays):
            u0 = -width * 0.5 + b * bay_w + pier_w * 0.5
            u1 = -width * 0.5 + (b + 1) * bay_w - pier_w * 0.5
            ww = u1 - u0
            if ww <= 0.3:
                continue
            for m_i in range(1, sub_mullions + 1):
                um = u0 + ww * (m_i / (sub_mullions + 1))
                mx, _, mz = wp(um, 0.0, d_glass + 0.07)
                frame_mb.add_box(mx, y_bottom + total_h * 0.5, mz, 0.09, total_h - spand_h * 0.6, 0.14, yaw=yaw, uv_meter_tile=4.0)


def add_recessed_building_box(
    wall_mb: MeshBuilder,
    frame_mb: MeshBuilder,
    glass_mb: MeshBuilder,
    roof_mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    sx: float,
    height: float,
    sz: float,
    bays_x: int,
    bays_z: int,
    floors: int,
    recess_m: float = 0.46,
    parapet_h: float = 1.05,
    sub_mullions: int = 1,
) -> None:
    y1 = y0 + height
    bays_x = max(2, min(18, bays_x))
    bays_z = max(2, min(18, bays_z))
    floors = max(1, min(36, floors))
    add_recessed_facade(
        wall_mb, frame_mb, glass_mb, (cx, y0, cz + sz * 0.5), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0),
        sx, y0, y1, bays_x, floors, recess_m=recess_m, sub_mullions=sub_mullions,
    )
    add_recessed_facade(
        wall_mb, frame_mb, glass_mb, (cx, y0, cz - sz * 0.5), (-1.0, 0.0, 0.0), (0.0, 0.0, -1.0),
        sx, y0, y1, bays_x, floors, recess_m=recess_m, sub_mullions=sub_mullions,
    )
    add_recessed_facade(
        wall_mb, frame_mb, glass_mb, (cx + sx * 0.5, y0, cz), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0),
        sz, y0, y1, bays_z, floors, recess_m=recess_m, sub_mullions=sub_mullions,
    )
    add_recessed_facade(
        wall_mb, frame_mb, glass_mb, (cx - sx * 0.5, y0, cz), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0),
        sz, y0, y1, bays_z, floors, recess_m=recess_m, sub_mullions=sub_mullions,
    )

    roof_mb.add_box(cx, y1 - 0.25, cz, max(1.0, sx - 1.1), 0.5, max(1.0, sz - 1.1), uv_meter_tile=6.0)
    if parapet_h > 0.05:
        pw = 0.58
        wall_mb.add_box(cx, y1 + parapet_h * 0.5, cz + (sz - pw) * 0.5, sx, parapet_h, pw, uv_meter_tile=6.0)
        wall_mb.add_box(cx, y1 + parapet_h * 0.5, cz - (sz - pw) * 0.5, sx, parapet_h, pw, uv_meter_tile=6.0)
        wall_mb.add_box(cx + (sx - pw) * 0.5, y1 + parapet_h * 0.5, cz, pw, parapet_h, max(0.5, sz - 2 * pw), uv_meter_tile=6.0)
        wall_mb.add_box(cx - (sx - pw) * 0.5, y1 + parapet_h * 0.5, cz, pw, parapet_h, max(0.5, sz - 2 * pw), uv_meter_tile=6.0)


def add_grand_staircase(
    stone_mb: MeshBuilder,
    rail_mb: MeshBuilder,
    cx: float,
    y_low: float,
    y_high: float,
    cz_top: float,
    width: float,
    run_depth: float,
    dir_z: float = 1.0,
    steps: int = 8,
) -> None:
    if y_high <= y_low + 0.15:
        return
    dh = (y_high - y_low) / steps
    dz = run_depth / steps
    for i in range(steps):
        step_h = y_high - i * dh - y_low
        zc = cz_top + dir_z * (i + 0.5) * dz
        stone_mb.add_box(cx, y_low + step_h * 0.5, zc, width, step_h, dz * 1.06, uv_meter_tile=4.0)
    for side in (-1.0, 1.0):
        rx = cx + side * (width * 0.5 + 0.28)
        stone_mb.add_box(rx, 0.5 * (y_low + y_high) - 0.15, cz_top + dir_z * run_depth * 0.5, 0.55, (y_high - y_low) * 0.75 + 0.5, run_depth + 0.3, uv_meter_tile=4.0)
        rail_mb.add_tube((rx, y_high + 0.95, cz_top), (rx, y_low + 0.95, cz_top + dir_z * run_depth), radius=0.05, segments=6)


def add_boulevard_tree(
    sc: LandmarkScene,
    x: float,
    y_base: float,
    z: float,
    scale: float = 1.0,
) -> None:
    sc.granite.add_box(x, y_base + 0.22, z, 2.2 * scale, 0.44, 2.2 * scale, uv_meter_tile=3.0)
    sc.wood.add_cylinder(x, y_base + 0.3, z, 0.24 * scale, 0.16 * scale, 3.0 * scale, segments=7)
    sc.foliage.add_sphere(x, y_base + 4.1 * scale, z, rx=2.4 * scale, ry=1.95 * scale, rz=2.4 * scale, rings=6, sectors=10)
    sc.foliage.add_sphere(x + 0.85 * scale, y_base + 3.6 * scale, z + 0.5 * scale, rx=1.55 * scale, ry=1.35 * scale, rz=1.55 * scale, rings=5, sectors=8)


def add_streetlamp(sc: LandmarkScene, x: float, y_base: float, z: float, height: float = 5.6, dir_x: float = 0.0, dir_z: float = 1.0) -> None:
    sc.dark_steel.add_cylinder(x, y_base, z, 0.12, 0.08, height, segments=6)
    ax, az = x + dir_x * 0.9, z + dir_z * 0.9
    sc.dark_steel.add_tube((x, y_base + height - 0.15, z), (ax, y_base + height + 0.1, az), radius=0.05, segments=5)
    sc.warm_lamp.add_box(ax, y_base + height, az, 0.36, 0.16, 0.36)


def add_plaza_base(
    sc: LandmarkScene,
    sx: float,
    sz: float,
    plaza_h: float = 1.1,
    skirt_depth: float = 3.2,
    with_trees: bool = True,
) -> float:
    """Grounded granite plaza podium with deep terrain skirt (`-skirt_depth` -> `+plaza_h`), grand front stairs & trees."""
    px = sx + 12.0
    pz = sz + 12.0
    sc.conc.add_box(0.0, -skirt_depth * 0.5, 0.0, px + 1.4, skirt_depth, pz + 1.4, uv_meter_tile=8.0)
    sc.granite.add_box(0.0, plaza_h * 0.5, 0.0, px, plaza_h, pz, uv_meter_tile=6.0)
    add_grand_staircase(sc.granite, sc.silver, 0.0, 0.0, plaza_h, pz * 0.5, min(14.0, sx * 0.38), 3.4, dir_z=1.0, steps=6)
    add_grand_staircase(sc.granite, sc.silver, 0.0, 0.0, plaza_h, -pz * 0.5, min(12.0, sx * 0.32), 3.2, dir_z=-1.0, steps=6)

    if with_trees and sx >= 18.0:
        for side_x in (-1.0, 1.0):
            tx = side_x * (px * 0.5 - 2.6)
            for tz in (-pz * 0.32, pz * 0.32):
                add_boulevard_tree(sc, tx, plaza_h, tz, scale=0.92)
            add_streetlamp(sc, tx, plaza_h, 0.0, height=5.4, dir_x=-side_x, dir_z=0.0)
    return plaza_h


def add_entrance_canopy(
    sc: LandmarkScene,
    frame_mb: MeshBuilder,
    cx: float,
    y_base: float,
    cz: float,
    width: float,
    depth: float,
    height: float = 4.6,
    dir_z: float = 1.0,
) -> None:
    zc = cz + dir_z * depth * 0.5
    frame_mb.add_box(cx, y_base + height, zc, width, 0.38, depth, uv_meter_tile=4.0)
    sc.glass.add_box(cx, y_base + height + 0.22, zc, width - 0.5, 0.10, depth - 0.5, uv_meter_tile=4.0)
    sc.warm_lamp.add_box(cx, y_base + height - 0.22, zc, width * 0.82, 0.08, depth * 0.65)
    for sx in (-width * 0.40, width * 0.40):
        frame_mb.add_cylinder(cx + sx, y_base, cz + dir_z * (depth - 0.45), 0.20, 0.18, height, segments=8)


def add_rooftop_penthouse_kit(
    sc: LandmarkScene,
    frame_mb: MeshBuilder,
    cx: float,
    y_roof: float,
    cz: float,
    sx: float,
    sz: float,
    with_helipad: bool = False,
    with_spire: float = 0.0,
    led_mb: Optional[MeshBuilder] = None,
) -> None:
    bh_sx = max(3.5, sx * 0.36)
    bh_sz = max(3.2, sz * 0.34)
    sc.conc.add_box(cx, y_roof + 1.8, cz - sz * 0.12, bh_sx, 3.6, bh_sz, uv_meter_tile=5.0)
    # 3D HVAC chillers & fan drums
    for k in (-1, 1):
        hx = cx + k * bh_sx * 0.32
        hz = cz + sz * 0.20
        frame_mb.add_box(hx, y_roof + 0.75, hz, 2.1, 1.5, 2.6, uv_meter_tile=3.0)
        sc.dark_steel.add_cylinder(hx, y_roof + 1.5, hz, 0.68, 0.68, 0.32, segments=10)
    if led_mb is not None:
        led_mb.add_box(cx, y_roof + 0.85, cz + sz * 0.502, sx * 0.96, 0.42, 0.24)
        led_mb.add_box(cx, y_roof + 0.85, cz - sz * 0.502, sx * 0.96, 0.42, 0.24)
        led_mb.add_box(cx + sx * 0.502, y_roof + 0.85, cz, 0.24, 0.42, sz * 0.96)
        led_mb.add_box(cx - sx * 0.502, y_roof + 0.85, cz, 0.24, 0.42, sz * 0.96)
    if with_helipad and min(sx, sz) >= 16.0:
        r_pad = min(sx, sz) * 0.28
        sc.conc.add_cylinder(cx, y_roof + 3.6, cz - sz * 0.12, r_pad, r_pad, 0.45, segments=18)
        sc.led_secondary.add_torus_ring(cx, y_roof + 4.08, cz - sz * 0.12, r_pad * 0.88, 0.14, major_seg=20, minor_seg=6)
    if with_spire > 1.0:
        sc.silver.add_cylinder(cx, y_roof + 3.4, cz - sz * 0.12, 0.42, 0.08, with_spire, segments=10)
        sc.led_primary.add_sphere(cx, y_roof + 3.4 + with_spire, cz - sz * 0.12, 0.38, 0.38, 0.38, rings=6, sectors=8)


def add_flying_eave_roof(
    sc: LandmarkScene,
    cx: float,
    y_eave: float,
    cz: float,
    sx: float,
    sz: float,
    ridge_h: float,
    upturn_m: float = 0.85,
    hang_lanterns: bool = True,
) -> None:
    """Authentic Jiangnan curved hip-and-gable roof (`歇山飞檐翘角`) with dark clay tiles, wooden fascia,
    upturned corner ridges, ridge finial, and warm hanging palace lanterns."""
    steps = 5
    ridge_len = max(1.2, (sx - sz) * 0.45) if sx >= sz else 1.0
    for i in range(steps):
        t0 = i / steps
        t1 = (i + 1) / steps
        # Concave Song-dynasty roof curve (`举折`) with upturned flying eave tips
        c0 = (1.0 - t0) ** 1.45
        c1 = (1.0 - t1) ** 1.45
        y0 = y_eave + ridge_h * (1.0 - c0) + (upturn_m * (1.0 - t0 * 3.0) if t0 < 0.25 else 0.0)
        y1 = y_eave + ridge_h * (1.0 - c1)
        wx0, wz0 = sx * 0.5 * (1.0 - t0 * 0.72) + ridge_len * 0.5 * t0, sz * 0.5 * (1.0 - t0 * 0.88)
        wx1, wz1 = sx * 0.5 * (1.0 - t1 * 0.72) + ridge_len * 0.5 * t1, sz * 0.5 * (1.0 - t1 * 0.88)

        # 4 sloped tile faces (+Z, -Z, +X, -X)
        sc.clay_tile.add_quad(
            (cx - wx0, y0, cz + wz0), (cx + wx0, y0, cz + wz0),
            (cx + wx1, y1, cz + wz1), (cx - wx1, y1, cz + wz1),
            (0.0, t0 * 3.0), (wx0 / 2.5, t0 * 3.0), (wx1 / 2.5, t1 * 3.0), (0.0, t1 * 3.0),
        )
        sc.clay_tile.add_quad(
            (cx + wx0, y0, cz - wz0), (cx - wx0, y0, cz - wz0),
            (cx - wx1, y1, cz - wz1), (cx + wx1, y1, cz - wz1),
            (0.0, t0 * 3.0), (wx0 / 2.5, t0 * 3.0), (wx1 / 2.5, t1 * 3.0), (0.0, t1 * 3.0),
        )
        sc.clay_tile.add_quad(
            (cx + wx0, y0, cz + wz0), (cx + wx0, y0, cz - wz0),
            (cx + wx1, y1, cz - wz1), (cx + wx1, y1, cz + wz1),
            (0.0, t0 * 3.0), (wz0 / 2.5, t0 * 3.0), (wz1 / 2.5, t1 * 3.0), (0.0, t1 * 3.0),
        )
        sc.clay_tile.add_quad(
            (cx - wx0, y0, cz - wz0), (cx - wx0, y0, cz + wz0),
            (cx - wx1, y1, cz + wz1), (cx - wx1, y1, cz - wz1),
            (0.0, t0 * 3.0), (wz0 / 2.5, t0 * 3.0), (wz1 / 2.5, t1 * 3.0), (0.0, t1 * 3.0),
        )

    # Top ridge beam + golden/stone finials (`吻兽`) + 4 upturned corner spine ribs (`戗脊`)
    y_top = y_eave + ridge_h
    sc.wood.add_box(cx, y_top + 0.18, cz, ridge_len + 1.2, 0.42, 0.44, uv_meter_tile=2.0)
    for sgn in (-1.0, 1.0):
        sc.bronze.add_sphere(cx + sgn * (ridge_len * 0.5 + 0.45), y_top + 0.52, cz, 0.28, 0.42, 0.24, rings=5, sectors=8)
    for dx in (-1.0, 1.0):
        for dz in (-1.0, 1.0):
            ex = cx + dx * sx * 0.52
            ez = cz + dz * sz * 0.52
            ey = y_eave + upturn_m * 1.15
            sc.wood.add_tube((cx + dx * ridge_len * 0.45, y_top + 0.1, cz), (ex, ey, ez), radius=0.13, segments=6)
            if hang_lanterns:
                sc.warm_lamp.add_sphere(ex * 0.94 + cx * 0.06, ey - 0.52, ez * 0.94 + cz * 0.06, 0.24, 0.34, 0.24, rings=6, sectors=8)


# ===========================================================================
# 8 Parametric Real-OSM-Footprint Calibrated LoD3 Landmark Sculptors
# ===========================================================================

def sculpt_supertall_crown_tower(
    out_path: Path,
    scene_name: str,
    sx: float,
    sz: float,
    height_m: float,
    style: str = "gold",
    crown: str = "spire",
    seed: int = 0,
) -> Dict[str, int]:
    """LoD3 High-Rise / Supertall Tower with retail podium, recessed mullions, refuge bands & sculpted LED crown."""
    sc = LandmarkScene(scene_name)
    sx = max(22.0, min(95.0, sx))
    sz = max(20.0, min(85.0, sz))
    height_m = max(48.0, height_m)
    curtain_mb, frame_mb = sc.curtain_by_style(style)
    led_mb = sc.led_secondary if style == "gold" else sc.led_primary

    y_plaza = add_plaza_base(sc, sx, sz, plaza_h=1.2)
    pod_h = min(13.5, max(8.5, height_m * 0.11))
    add_recessed_building_box(
        sc.stone, frame_mb, sc.retail, sc.conc,
        0.0, y_plaza, 0.0, sx, pod_h, sz,
        bays_x=max(4, int(sx // 6.5)), bays_z=max(3, int(sz // 6.5)), floors=2, parapet_h=0.9,
    )
    add_entrance_canopy(sc, frame_mb, 0.0, y_plaza, sz * 0.5, min(14.0, sx * 0.42), 4.2, height=4.8, dir_z=1.0)

    # Tier 1 main shaft
    y_t1 = y_plaza + pod_h
    t1_sx, t1_sz = sx * 0.80, sz * 0.80
    t1_h = (height_m - pod_h) * 0.58
    add_recessed_building_box(
        frame_mb, frame_mb, curtain_mb, sc.conc,
        0.0, y_t1, 0.0, t1_sx, t1_h, t1_sz,
        bays_x=max(4, int(t1_sx // 5.5)), bays_z=max(4, int(t1_sz // 5.5)),
        floors=max(6, int(t1_h // 4.2)), recess_m=0.44, parapet_h=0.4,
    )

    # Mechanical refuge truss band with LED belt
    y_ref = y_t1 + t1_h
    frame_mb.add_box(0.0, y_ref + 1.2, 0.0, t1_sx * 1.03, 2.4, t1_sz * 1.03, uv_meter_tile=4.0)
    led_mb.add_box(0.0, y_ref + 1.2, 0.0, t1_sx * 1.045, 0.48, t1_sz * 1.045)

    # Tier 2 upper setback shaft
    y_t2 = y_ref + 2.4
    t2_sx, t2_sz = t1_sx * 0.88, t1_sz * 0.88
    t2_h = max(12.0, height_m - (y_t2 - y_plaza))
    add_recessed_building_box(
        frame_mb, frame_mb, curtain_mb, sc.conc,
        0.0, y_t2, 0.0, t2_sx, t2_h, t2_sz,
        bays_x=max(4, int(t2_sx // 5.2)), bays_z=max(3, int(t2_sz // 5.2)),
        floors=max(4, int(t2_h // 4.2)), recess_m=0.44, parapet_h=1.3,
    )

    # Corner vertical fins + illuminated sky-crown
    y_top = y_t2 + t2_h
    for dx in (-1.0, 1.0):
        for dz in (-1.0, 1.0):
            frame_mb.add_box(dx * t1_sx * 0.505, y_t1 + t1_h * 0.5, dz * t1_sz * 0.505, 0.85, t1_h, 0.85)
            led_mb.add_box(dx * t2_sx * 0.508, y_t2 + t2_h * 0.5, dz * t2_sz * 0.508, 0.34, t2_h, 0.34)

    if crown == "portal":
        # Sculpted sky-portal crown frame
        leg_w = t2_sx * 0.22
        frame_mb.add_box(-t2_sx * 0.36, y_top + 5.5, 0.0, leg_w, 11.0, t2_sz * 0.72)
        frame_mb.add_box(t2_sx * 0.36, y_top + 5.5, 0.0, leg_w, 11.0, t2_sz * 0.72)
        frame_mb.add_box(0.0, y_top + 10.2, 0.0, t2_sx * 0.94, 2.4, t2_sz * 0.76)
        led_mb.add_box(0.0, y_top + 11.5, 0.0, t2_sx * 0.96, 0.5, t2_sz * 0.78)
    elif crown == "diagrid":
        # Tapered crystalline lantern crown
        sc.glass.add_frustum(0.0, y_top, 0.0, min(t2_sx, t2_sz) * 0.44, min(t2_sx, t2_sz) * 0.22, 10.5, segments=8, smooth=False)
        led_mb.add_torus_ring(0.0, y_top + 10.5, 0.0, min(t2_sx, t2_sz) * 0.23, 0.22, major_seg=12, minor_seg=6)
        add_rooftop_penthouse_kit(sc, frame_mb, 0.0, y_top, 0.0, t2_sx, t2_sz, with_spire=7.0, led_mb=led_mb)
    else:
        add_rooftop_penthouse_kit(
            sc, frame_mb, 0.0, y_top, 0.0, t2_sx, t2_sz,
            with_helipad=(seed % 2 == 0), with_spire=min(16.0, height_m * 0.11), led_mb=led_mb,
        )
    return sc.write(out_path)


def sculpt_twin_skybridge_complex(
    out_path: Path,
    scene_name: str,
    sx: float,
    sz: float,
    height_m: float,
    style: str = "teal",
    bridge_ratio: float = 0.62,
) -> Dict[str, int]:
    """Twin high-rise headquarters towers linked by a glazed retail podium & elevated skybridge."""
    sc = LandmarkScene(scene_name)
    sx = max(44.0, min(130.0, sx))
    sz = max(24.0, min(78.0, sz))
    height_m = max(42.0, height_m)
    curtain_mb, frame_mb = sc.curtain_by_style(style)
    led_mb = sc.led_primary if style != "gold" else sc.led_secondary

    y_plaza = add_plaza_base(sc, sx, sz, plaza_h=1.2)
    pod_h = 10.5
    add_recessed_building_box(
        sc.stone, frame_mb, sc.retail, sc.conc,
        0.0, y_plaza, 0.0, sx * 0.94, pod_h, sz * 0.88,
        bays_x=max(6, int(sx // 7.5)), bays_z=max(3, int(sz // 7.0)), floors=2, parapet_h=0.9,
    )
    add_entrance_canopy(sc, frame_mb, 0.0, y_plaza, sz * 0.44, min(16.0, sx * 0.30), 4.2, dir_z=1.0)

    tw_sx = sx * 0.34
    tw_sz = sz * 0.72
    offset_x = sx * 0.27
    tw_h1 = height_m - pod_h
    tw_h2 = max(24.0, tw_h1 * 0.88)

    for idx, (cx, th) in enumerate(((-offset_x, tw_h1), (offset_x, tw_h2))):
        add_recessed_building_box(
            frame_mb, frame_mb, curtain_mb, sc.conc,
            cx, y_plaza + pod_h, 0.0, tw_sx, th, tw_sz,
            bays_x=max(3, int(tw_sx // 5.5)), bays_z=max(3, int(tw_sz // 5.5)),
            floors=max(5, int(th // 4.2)), parapet_h=1.2,
        )
        add_rooftop_penthouse_kit(
            sc, frame_mb, cx, y_plaza + pod_h + th, 0.0, tw_sx, tw_sz,
            with_helipad=(idx == 0), with_spire=(8.5 if idx == 0 else 0.0), led_mb=led_mb,
        )

    # Glazed double-deck skybridge connecting both towers
    y_br = y_plaza + pod_h + tw_h2 * bridge_ratio
    span_inner = max(6.0, 2.0 * offset_x - tw_sx + 1.2)
    frame_mb.add_box(0.0, y_br, 0.0, span_inner, 6.4, tw_sz * 0.46, uv_meter_tile=4.0)
    sc.glass.add_box(0.0, y_br, 0.0, span_inner - 0.6, 4.8, tw_sz * 0.48, uv_meter_tile=4.0)
    led_mb.add_box(0.0, y_br - 3.25, 0.0, span_inner, 0.34, tw_sz * 0.48)
    return sc.write(out_path)


def sculpt_tech_courtyard_hq(
    out_path: Path,
    scene_name: str,
    sx: float,
    sz: float,
    height_m: float,
    style: str = "charcoal",
) -> Dict[str, int]:
    """Modern R&D / Internet HQ Courtyard Complex with cantilevered horizontal louver fins, central sunken pool & sky-links."""
    sc = LandmarkScene(scene_name)
    sx = max(46.0, min(140.0, sx))
    sz = max(38.0, min(120.0, sz))
    height_m = max(22.0, min(96.0, height_m))
    curtain_mb, frame_mb = sc.curtain_by_style(style)

    y_plaza = add_plaza_base(sc, sx, sz, plaza_h=1.1)
    # Central reflecting courtyard pool + camphor island
    pool_sx, pool_sz = sx * 0.42, sz * 0.38
    sc.granite.add_box(0.0, y_plaza + 0.25, 0.0, pool_sx + 1.6, 0.5, pool_sz + 1.6, uv_meter_tile=4.0)
    sc.pool.add_box(0.0, y_plaza + 0.42, 0.0, pool_sx, 0.18, pool_sz)
    add_boulevard_tree(sc, 0.0, y_plaza + 0.45, 0.0, scale=1.05)

    wing_w = sz * 0.27
    floors = max(4, int(height_m // 4.2))
    # North & South main R&D wings + West connecting atrium bar
    for sgn in (-1.0, 1.0):
        wz = sgn * (sz * 0.5 - wing_w * 0.5)
        add_recessed_building_box(
            frame_mb, sc.silver, curtain_mb, sc.conc,
            0.0, y_plaza, wz, sx, height_m, wing_w,
            bays_x=max(6, int(sx // 6.5)), bays_z=max(2, int(wing_w // 6.0)),
            floors=floors, parapet_h=1.1,
        )
        # Architectural sun-shading horizontal aluminum fins
        for fl in range(1, floors + 1, 2):
            fy = y_plaza + fl * (height_m / floors)
            sc.silver.add_box(0.0, fy, wz + sgn * (wing_w * 0.5 + 0.35), sx * 0.98, 0.28, 0.75, uv_meter_tile=4.0)

    bar_sx = sx * 0.24
    bar_sz = max(8.0, sz - 2.0 * wing_w + 1.2)
    add_recessed_building_box(
        frame_mb, sc.silver, sc.glass, sc.conc,
        -sx * 0.5 + bar_sx * 0.5, y_plaza, 0.0, bar_sx, height_m * 0.86, bar_sz,
        bays_x=3, bays_z=max(3, int(bar_sz // 6.0)), floors=max(3, floors - 1), parapet_h=1.0,
    )
    # East aerial glass skywalk closing the courtyard loop
    sc.silver.add_box(sx * 0.36, y_plaza + height_m * 0.62, 0.0, sx * 0.16, 4.6, bar_sz, uv_meter_tile=4.0)
    sc.glass.add_box(sx * 0.36, y_plaza + height_m * 0.62, 0.0, sx * 0.17, 3.4, bar_sz - 0.5)
    sc.led_primary.add_box(0.0, y_plaza + height_m + 0.9, sz * 0.5, sx * 0.96, 0.36, 0.28)
    sc.led_primary.add_box(0.0, y_plaza + height_m + 0.9, -sz * 0.5, sx * 0.96, 0.36, 0.28)
    return sc.write(out_path)


def sculpt_civic_curved_canopy_hall(
    out_path: Path,
    scene_name: str,
    sx: float,
    sz: float,
    height_m: float,
    wave_arches: int = 3,
    with_central_dome: bool = False,
) -> Dict[str, int]:
    """Grand Museum / Theatre / High-Speed Rail / Convention Center with sweeping double-curved PTFE/titanium wave roof & V-columns."""
    sc = LandmarkScene(scene_name)
    sx = max(48.0, min(175.0, sx))
    sz = max(36.0, min(135.0, sz))
    height_m = max(20.0, min(68.0, height_m))

    y_plaza = add_plaza_base(sc, sx, sz, plaza_h=1.6)
    hall_h = height_m * 0.72
    add_recessed_building_box(
        sc.stone, sc.silver, sc.glass, sc.conc,
        0.0, y_plaza, 0.0, sx * 0.86, hall_h, sz * 0.82,
        bays_x=max(6, int(sx // 8.0)), bays_z=max(4, int(sz // 8.0)),
        floors=max(3, int(hall_h // 5.5)), recess_m=0.55, parapet_h=0.3,
    )

    # Sweeping sinusoidal freeform canopy roof overhanging all 4 sides + V-shaped steel colonnade
    nu, nv = 22, 14
    can_sx, can_sz = sx * 1.06, sz * 1.04
    us = np.linspace(-0.5, 0.5, nu)
    vs = np.linspace(-0.5, 0.5, nv)
    verts = []
    uvs = []
    for v in vs:
        for u in us:
            x = u * can_sx
            z = v * can_sz
            arch = math.cos(u * math.pi * wave_arches) * (height_m * 0.14) + (1.0 - 4.0 * v * v) * (height_m * 0.12)
            y = y_plaza + hall_h + 1.2 + arch
            verts.append([x, y, z])
            uvs.append([(u + 0.5) * can_sx / 8.0, (v + 0.5) * can_sz / 8.0])
    pos = np.array(verts, dtype=np.float32)
    uv_arr = np.array(uvs, dtype=np.float32)
    tris = []
    for j in range(nv - 1):
        for i in range(nu - 1):
            a = j * nu + i
            b = a + 1
            c = a + nu
            d = c + 1
            tris.extend([a, c, d, a, d, b])
    sc.shell.add_mesh(pos, np.array(tris, dtype=np.uint32), uv=uv_arr)
    # Underside ceiling liner (downward normal) so canopy is solid from street level!
    pos_under = pos.copy()
    pos_under[:, 1] -= 0.75
    tris_under = []
    for j in range(nv - 1):
        for i in range(nu - 1):
            a = j * nu + i
            b = a + 1
            c = a + nu
            d = c + 1
            tris_under.extend([a, d, c, a, b, d])
    sc.silver.add_mesh(pos_under, np.array(tris_under, dtype=np.uint32), uv=uv_arr)

    # Perimeter inclined V-columns supporting the overhanging wave roof
    n_cols = max(5, min(11, int(sx // 14.0)))
    for z_sgn in (-1.0, 1.0):
        zc_base = z_sgn * sz * 0.45
        zc_top = z_sgn * can_sz * 0.47
        for i in range(n_cols):
            u = -0.42 + 0.84 * (i / max(1, n_cols - 1))
            xc = u * can_sx
            yt = y_plaza + hall_h + 0.8 + math.cos(u * math.pi * wave_arches) * (height_m * 0.14) + 0.19 * (height_m * 0.12)
            sc.silver.add_tube((xc - 1.8, y_plaza, zc_base), (xc, yt, zc_top), radius=0.32, segments=7)
            sc.silver.add_tube((xc + 1.8, y_plaza, zc_base), (xc, yt, zc_top), radius=0.32, segments=7)
        sc.led_primary.add_box(0.0, y_plaza + hall_h + 0.9, zc_top, can_sx * 0.94, 0.35, 0.32)

    if with_central_dome:
        r_d = min(sx, sz) * 0.22
        sc.bronze.add_sphere(0.0, y_plaza + hall_h + height_m * 0.18, 0.0, r_d, r_d * 0.72, r_d, rings=10, sectors=18)
    return sc.write(out_path)


def sculpt_jiangnan_pavilion_compound(
    out_path: Path,
    scene_name: str,
    sx: float,
    sz: float,
    height_m: float,
    tiers: int = 2,
    is_temple_palace: bool = False,
) -> Dict[str, int]:
    """Jiangnan Song-Dynasty Heritage Pavilion / Temple Compound (`白墙黛瓦 / 歇山重檐楼阁`) with flying eaves & warm lanterns."""
    sc = LandmarkScene(scene_name)
    sx = max(18.0, min(88.0, sx))
    sz = max(14.0, min(72.0, sz))
    height_m = max(11.0, min(42.0, height_m))

    y_plaza = add_plaza_base(sc, sx, sz, plaza_h=1.35, with_trees=True)
    wall_mat = sc.wood if is_temple_palace else sc.jiangnan

    # Perimeter timber/stone veranda colonnade + main hall tiers with flying eaves
    cur_y = y_plaza
    tier_h = (height_m * 0.68) / max(1, tiers)
    for t in range(tiers):
        scale = 1.0 - t * 0.22
        tsx, tsz = sx * 0.78 * scale, sz * 0.72 * scale
        add_recessed_building_box(
            wall_mat, sc.wood, sc.glass, sc.wood,
            0.0, cur_y, 0.0, tsx, tier_h, tsz,
            bays_x=max(3, int(tsx // 4.5)), bays_z=max(2, int(tsz // 4.5)),
            floors=1, recess_m=0.35, parapet_h=0.0,
        )
        # Carved wooden veranda pillars (`廊柱`) & balustrade
        if t == 0:
            for z_s in (-1.0, 1.0):
                for k in range(6):
                    px = (-0.44 + 0.88 * (k / 5.0)) * (tsx + 2.4)
                    sc.wood.add_cylinder(px, cur_y, z_s * (tsz * 0.5 + 1.1), 0.22, 0.20, tier_h, segments=8)
        eave_drop = 0.2
        ridge_h = min(4.8, max(2.2, min(tsx, tsz) * 0.24)) if t == tiers - 1 else 1.8
        add_flying_eave_roof(
            sc, 0.0, cur_y + tier_h - eave_drop, 0.0,
            tsx + 4.2, tsz + 4.0, ridge_h=ridge_h, upturn_m=0.85, hang_lanterns=True,
        )
        cur_y += tier_h + (0.9 if t < tiers - 1 else 0.0)

    # Flanking side pavilions (`配殿 / 厢房`) if compound is wide
    if sx >= 36.0:
        for sgn in (-1.0, 1.0):
            wx = sgn * (sx * 0.44)
            wsx, wsz = sx * 0.18, sz * 0.46
            add_recessed_building_box(
                sc.jiangnan, sc.wood, sc.glass, sc.wood,
                wx, y_plaza, sz * 0.12, wsx, tier_h * 0.82, wsz,
                bays_x=2, bays_z=3, floors=1, parapet_h=0.0,
            )
            add_flying_eave_roof(sc, wx, y_plaza + tier_h * 0.80, sz * 0.12, wsx + 2.6, wsz + 2.6, ridge_h=2.1, upturn_m=0.55)
    return sc.write(out_path)


def sculpt_octagonal_pagoda(
    out_path: Path,
    scene_name: str,
    base_radius_m: float,
    height_m: float,
    tiers: int = 5,
    is_bronze: bool = True,
    podium_h: float = 4.5,
) -> Dict[str, int]:
    """Authentic Chinese Octagonal Multi-Tier Flying-Eave Pagoda (e.g. Leifeng Bronze Pagoda / Chenghuang Pavilion / Water Pagoda)."""
    sc = LandmarkScene(scene_name)
    r0 = max(6.5, base_radius_m)
    y_plaza = add_plaza_base(sc, r0 * 2.4, r0 * 2.4, plaza_h=podium_h, with_trees=True)
    body_mb = sc.bronze if is_bronze else sc.stone
    roof_mb = sc.bronze if is_bronze else sc.clay_tile

    spire_h = height_m * 0.20
    body_total_h = max(14.0, height_m - podium_h - spire_h)
    tier_h = body_total_h / tiers
    cur_y = y_plaza

    for t in range(tiers):
        frac = 1.0 - t * (0.44 / max(1, tiers - 1))
        rt = r0 * frac
        # Octagonal core chamber + 8 corner pillars + wooden/bronze balcony balustrade
        body_mb.add_cylinder(0.0, cur_y, 0.0, rt * 0.76, rt * 0.74, tier_h, segments=8, smooth=False)
        sc.warm_lamp.add_cylinder(0.0, cur_y + tier_h * 0.22, 0.0, rt * 0.77, rt * 0.77, tier_h * 0.42, segments=8, smooth=False)
        for k in range(8):
            ang = k * math.pi / 4.0 + math.pi / 8.0
            px, pz = math.cos(ang) * rt * 0.90, math.sin(ang) * rt * 0.90
            sc.wood.add_cylinder(px, cur_y, pz, 0.22, 0.20, tier_h * 0.92, segments=6)
        # Balcony ring
        body_mb.add_cylinder(0.0, cur_y, 0.0, rt * 0.98, rt * 0.98, 0.48, segments=8, smooth=False)

        # Octagonal flying eave skirt + upturned corner tips + hanging warm lantern
        eave_r = rt * 1.34
        ey = cur_y + tier_h * 0.88
        roof_mb.add_frustum(0.0, ey, 0.0, eave_r, rt * 0.68, tier_h * 0.36, segments=8, smooth=False)
        for k in range(8):
            ang = k * math.pi / 4.0
            ex, ez = math.cos(ang) * eave_r * 1.04, math.sin(ang) * eave_r * 1.04
            sc.wood.add_tube((math.cos(ang) * rt * 0.72, ey + tier_h * 0.34, math.sin(ang) * rt * 0.72), (ex, ey + 0.55, ez), radius=0.11, segments=5)
            if t % 2 == 0 or tiers <= 5:
                sc.warm_lamp.add_sphere(ex * 0.95, ey - 0.35, ez * 0.95, 0.22, 0.30, 0.22, rings=5, sectors=7)
        cur_y += tier_h

    # Crowning Buddhist `刹顶` golden finial spire with sacred rings (`相轮`)
    sc.bronze.add_frustum(0.0, cur_y, 0.0, r0 * 0.36, 0.14, spire_h, segments=12)
    for ring_i in range(5):
        ry = cur_y + spire_h * (0.22 + ring_i * 0.13)
        rr = r0 * (0.26 - ring_i * 0.035)
        sc.led_secondary.add_torus_ring(0.0, ry, 0.0, max(0.25, rr), 0.09, major_seg=14, minor_seg=5)
    sc.led_secondary.add_sphere(0.0, cur_y + spire_h + 0.35, 0.0, 0.48, 0.58, 0.48, rings=6, sectors=10)
    return sc.write(out_path)


def sculpt_commercial_atrium_mall(
    out_path: Path,
    scene_name: str,
    sx: float,
    sz: float,
    height_m: float,
    style: str = "gold",
) -> Dict[str, int]:
    """Urban Lifestyle Mall & Tower Complex (MixC / Yintai / Impression City) with glass rotunda, LED media wall & skylight dome."""
    sc = LandmarkScene(scene_name)
    sx = max(48.0, min(160.0, sx))
    sz = max(36.0, min(130.0, sz))
    pod_h = min(26.0, max(16.0, height_m * 0.45 if height_m > 42 else height_m))
    curtain_mb, frame_mb = sc.curtain_by_style(style)

    y_plaza = add_plaza_base(sc, sx, sz, plaza_h=1.15)
    add_recessed_building_box(
        sc.stone, frame_mb, sc.retail, sc.conc,
        0.0, y_plaza, 0.0, sx * 0.92, pod_h, sz * 0.88,
        bays_x=max(6, int(sx // 8.0)), bays_z=max(5, int(sz // 8.0)),
        floors=max(3, int(pod_h // 5.2)), parapet_h=1.2,
    )
    # Corner cylindrical crystal atrium rotunda + rooftop elliptical skylight
    rot_r = min(sx, sz) * 0.19
    rx, rz = sx * 0.40, sz * 0.38
    sc.glass.add_cylinder(rx, y_plaza, rz, rot_r, rot_r, pod_h + 2.6, segments=16)
    frame_mb.add_torus_ring(rx, y_plaza + pod_h + 2.6, rz, rot_r, 0.32, major_seg=18, minor_seg=6)
    sc.led_secondary.add_torus_ring(rx, y_plaza + pod_h + 2.9, rz, rot_r * 1.02, 0.18, major_seg=18, minor_seg=5)
    sc.shell.add_sphere(0.0, y_plaza + pod_h + 0.4, 0.0, sx * 0.24, 3.6, sz * 0.20, rings=7, sectors=16)

    # Optional integrated commercial hotel/office tower when height_m > 42m
    if height_m > 42.0:
        tw_h = height_m - pod_h
        tw_sx, tw_sz = sx * 0.34, sz * 0.48
        add_recessed_building_box(
            frame_mb, frame_mb, curtain_mb, sc.conc,
            -sx * 0.24, y_plaza + pod_h, -sz * 0.10, tw_sx, tw_h, tw_sz,
            bays_x=5, bays_z=5, floors=max(5, int(tw_h // 4.2)), parapet_h=1.2,
        )
        add_rooftop_penthouse_kit(sc, frame_mb, -sx * 0.24, y_plaza + height_m, -sz * 0.10, tw_sx, tw_sz, led_mb=sc.led_secondary)
    return sc.write(out_path)


def sculpt_academic_clocktower_hall(
    out_path: Path,
    scene_name: str,
    sx: float,
    sz: float,
    height_m: float,
    with_clocktower: bool = True,
) -> Dict[str, int]:
    """University Main Library / Hospital / Historic Civic Hall with terracotta brick & limestone colonnade + central clock/arch tower."""
    sc = LandmarkScene(scene_name)
    sx = max(36.0, min(130.0, sx))
    sz = max(24.0, min(90.0, sz))
    wing_h = min(34.0, max(16.0, height_m * 0.68 if with_clocktower else height_m))

    y_plaza = add_plaza_base(sc, sx, sz, plaza_h=1.4)
    add_recessed_building_box(
        sc.brick, sc.stone, sc.glass, sc.conc,
        0.0, y_plaza, 0.0, sx * 0.92, wing_h, sz * 0.76,
        bays_x=max(6, int(sx // 6.5)), bays_z=max(3, int(sz // 6.5)),
        floors=max(3, int(wing_h // 4.4)), parapet_h=1.1,
    )
    # Grand classical stone portico colonnade at front center
    port_w = min(26.0, sx * 0.36)
    sc.stone.add_box(0.0, y_plaza + wing_h + 1.1, sz * 0.42, port_w, 2.2, 5.2, uv_meter_tile=4.0)
    for k in range(6):
        px = (-0.42 + 0.84 * (k / 5.0)) * port_w
        sc.stone.add_cylinder(px, y_plaza, sz * 0.45, 0.46, 0.40, wing_h, segments=10)

    if with_clocktower:
        tw_w = min(14.0, sx * 0.20)
        tw_h = max(wing_h + 10.0, height_m)
        add_recessed_building_box(
            sc.stone, sc.stone, sc.glass, sc.conc,
            0.0, y_plaza + wing_h, 0.0, tw_w, tw_h - wing_h, tw_w,
            bays_x=3, bays_z=3, floors=max(2, int((tw_h - wing_h) // 4.5)), parapet_h=1.0,
        )
        # Illuminated 4-sided clock/emblem dials & pyramidal copper/clay spire
        for dx, dz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sc.warm_lamp.add_cylinder(dx * tw_w * 0.51, y_plaza + tw_h - 3.6, dz * tw_w * 0.51, 1.35, 1.35, 0.25, segments=12)
        sc.clay_tile.add_frustum(0.0, y_plaza + tw_h + 0.8, 0.0, tw_w * 0.68, 0.25, 6.2, segments=4, smooth=False)
    return sc.write(out_path)
