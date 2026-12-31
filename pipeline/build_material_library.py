#!/usr/bin/env python3
"""Universal Shared PBR Material & Trim-Sheet Library Generator (`pipeline/build_material_library.py`).

Generates 16 standardized, seamless 512x512 physically-based material sets under `/materials/<id>/`:
  - albedo.png   (8-bit sRGB RGBA — calm, realistic architectural tones & subtle multi-octave micro-grain)
  - normal.png   (Tangent-space normal map derived from physical millimeter heightmaps)
  - orm.png      (glTF 2.0 packed R=AmbientOcclusion, G=Roughness, B=Metallic)
  - emissive.png (Optional coherent multi-bay interior room ceiling-wash lighting — ZERO checkerboard noise!)

Also writes `/materials/catalog.json` so Three.js, Unreal Engine 5, Unity, and AI Agents
can inspect, share, or map every canonical material slot to Megascans / HDRP Master Materials.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from gltf_util import encode_png_rgba


# ---------------------------------------------------------------------------
# Seamless Tileable Noise & Height-to-Normal Utilities
# ---------------------------------------------------------------------------

def tileable_fbm(size: int, octaves: int = 4, base_freq: int = 4, seed: int = 1) -> np.ndarray:
    """Generate a seamlessly tileable [0, 1] fractal Brownian motion field of shape (size, size)."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    amp_sum = 0.0
    freq = base_freq

    yy = np.arange(size, dtype=np.float32)
    xx = np.arange(size, dtype=np.float32)

    for _ in range(octaves):
        f = min(size // 2, freq)
        grid = rng.uniform(0.0, 1.0, size=(f, f)).astype(np.float32)
        # Pad Periodically by 1 cell for seamless bicubic/smoothstep interpolation
        gp = np.pad(grid, ((0, 1), (0, 1)), mode="wrap")
        gy = (yy / size) * f
        gx = (xx / size) * f
        iy = gy.astype(np.int32)
        ix = gx.astype(np.int32)
        fy = gy - iy
        fx = gx - ix
        # Smoothstep
        sy = (fy * fy * (3.0 - 2.0 * fy))[:, None]
        sx = (fx * fx * (3.0 - 2.0 * fx))[None, :]

        v00 = gp[iy[:, None], ix[None, :]]
        v10 = gp[iy[:, None], ix[None, :] + 1]
        v01 = gp[iy[:, None] + 1, ix[None, :]]
        v11 = gp[iy[:, None] + 1, ix[None, :] + 1]
        layer = (1.0 - sy) * ((1.0 - sx) * v00 + sx * v10) + sy * ((1.0 - sx) * v01 + sx * v11)

        acc += layer * amp
        amp_sum += amp
        amp *= 0.5
        freq *= 2

    acc /= max(1e-6, amp_sum)
    lo, hi = float(acc.min()), float(acc.max())
    return (acc - lo) / max(1e-6, hi - lo)


def height_to_normal_rgba(height: np.ndarray, strength: float = 2.5) -> np.ndarray:
    """Convert a seamless [0, 1] heightfield into an OpenGL tangent-space normal map RGBA uint8."""
    h = height.astype(np.float32)
    # Periodic central differences so tile borders have zero seams
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(h)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    out = np.zeros((h.shape[0], h.shape[1], 4), dtype=np.uint8)
    out[..., 0] = np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    out[..., 1] = np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    out[..., 2] = np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def pack_orm_rgba(ao: np.ndarray, roughness: np.ndarray, metallic: np.ndarray) -> np.ndarray:
    """Pack glTF 2.0 standard ORM texture: R = Occlusion, G = Roughness, B = Metallic."""
    H, W = roughness.shape
    out = np.zeros((H, W, 4), dtype=np.uint8)
    out[..., 0] = np.clip(ao * 255.0, 0, 255).astype(np.uint8)
    out[..., 1] = np.clip(roughness * 255.0, 0, 255).astype(np.uint8)
    out[..., 2] = np.clip(metallic * 255.0, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def to_rgba(rgb_float: np.ndarray) -> np.ndarray:
    H, W, _ = rgb_float.shape
    out = np.zeros((H, W, 4), dtype=np.uint8)
    out[..., :3] = np.clip(rgb_float * 255.0, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


# ---------------------------------------------------------------------------
# Coherent Architectural Facade Trim-Sheet Builder (ZERO QR-Code Checkerboard!)
# ---------------------------------------------------------------------------

def build_facade_trim_sheet(
    size: int,
    floors: int,
    bays: int,
    wall_rgb: Tuple[float, float, float],
    glass_rgb: Tuple[float, float, float],
    mullion_rgb: Tuple[float, float, float],
    wall_ratio_x: float,
    spandrel_ratio_y: float,
    wall_rough: float,
    wall_metal: float,
    warm_light: bool,
    lit_floor_prob: float,
    seed: int,
) -> Dict[str, np.ndarray]:
    """Build a realistic 512x512 multi-story architectural facade trim sheet:
    - Cohesive architectural glass with subtle vertical sky gradient & interior horizontal blinds
    - Distinct ORM mask separating mirror-smooth glass (R=0.11) from matte stone/spandrel (R=0.72)
    - Coherent multi-bay suite interior ceiling-wash lighting (never random single-square noise!)
    """
    rng = np.random.default_rng(seed)
    grain = tileable_fbm(size, octaves=4, base_freq=8, seed=seed)

    alb = np.zeros((size, size, 3), dtype=np.float32)
    hgt = np.full((size, size), 0.5, dtype=np.float32)
    ao = np.ones((size, size), dtype=np.float32)
    rough = np.full((size, size), wall_rough, dtype=np.float32)
    metal = np.full((size, size), wall_metal, dtype=np.float32)
    emi = np.zeros((size, size, 3), dtype=np.float32)

    # Base wall micro-grain
    for c in range(3):
        alb[..., c] = wall_rgb[c] * (0.94 + 0.11 * grain)
    hgt = 0.65 + 0.06 * grain
    rough = np.clip(wall_rough + (grain - 0.5) * 0.08, 0.05, 0.98)

    fh = size // floors
    bw = size // bays

    for fl in range(floors):
        y0 = fl * fh
        y1 = (fl + 1) * fh if fl < floors - 1 else size
        spandrel_px = max(6, int((y1 - y0) * spandrel_ratio_y))
        wy0 = y0 + spandrel_px
        wy1 = y1 - max(3, spandrel_px // 4)

        # Subtle horizontal architectural slab reveal groove
        alb[y0 : y0 + 2, :] *= 0.86
        hgt[y0 : y0 + 2, :] = 0.42
        ao[y0 : y0 + 3, :] = 0.72

        # Coherent multi-bay suite occupancy: whole floor or half-floor suites light up together!
        suite_a_lit = rng.random() < lit_floor_prob
        suite_b_lit = rng.random() < (lit_floor_prob * 0.85)
        suite_a_pwr = float(rng.uniform(0.55, 0.95)) if suite_a_lit else 0.0
        suite_b_pwr = float(rng.uniform(0.50, 0.90)) if suite_b_lit else 0.0

        for by in range(bays):
            x0 = by * bw
            x1 = (by + 1) * bw if by < bays - 1 else size
            pier_px = max(3, int((x1 - x0) * wall_ratio_x * 0.5))
            wx0 = x0 + pier_px
            wx1 = x1 - pier_px
            if wx1 <= wx0 + 6 or wy1 <= wy0 + 6:
                continue

            # Anodized aluminum window frame border (2px)
            alb[wy0 - 2 : wy1 + 2, wx0 - 2 : wx1 + 2] = mullion_rgb
            hgt[wy0 - 2 : wy1 + 2, wx0 - 2 : wx1 + 2] = 0.45
            rough[wy0 - 2 : wy1 + 2, wx0 - 2 : wx1 + 2] = 0.28
            metal[wy0 - 2 : wy1 + 2, wx0 - 2 : wx1 + 2] = 0.85
            ao[wy0 - 2 : wy0 + 2, wx0 - 2 : wx1 + 2] = 0.58  # Upper lintel shadow AO!
            ao[wy0 : wy1, wx0 - 2 : wx0 + 2] = 0.68
            ao[wy0 : wy1, wx1 - 2 : wx1 + 2] = 0.68

            # Recessed smooth reflective glass pane
            gh = wy1 - wy0
            gw = wx1 - wx0
            v_coord = np.linspace(0.0, 1.0, gh, dtype=np.float32)[:, None]
            u_coord = np.linspace(0.0, 1.0, gw, dtype=np.float32)[None, :]

            # Calm architectural glass gradient + ultra-subtle interior horizontal louver/slab depth
            sky_grad = 0.86 + 0.26 * (1.0 - v_coord)
            blinds = 0.96 + 0.04 * np.sin(v_coord * math.pi * 10.0)
            pane_tint = float(rng.uniform(0.96, 1.04))  # Tiny 4% natural glass manufacturing variance

            for c in range(3):
                alb[wy0:wy1, wx0:wx1, c] = np.clip(glass_rgb[c] * sky_grad * blinds * pane_tint, 0.02, 0.95)

            hgt[wy0:wy1, wx0:wx1] = 0.15  # Recessed flat mirror plane!
            rough[wy0:wy1, wx0:wx1] = 0.11
            metal[wy0:wy1, wx0:wx1] = 0.82
            ao[wy0 + 2 : wy1, wx0 + 2 : wx1 - 2] = 0.96

            # Center slim vertical casement mullion inside wide bays
            if gw >= 28:
                mc = wx0 + gw // 2
                alb[wy0:wy1, mc - 1 : mc + 1] = mullion_rgb
                hgt[wy0:wy1, mc - 1 : mc + 1] = 0.36
                rough[wy0:wy1, mc - 1 : mc + 1] = 0.28
                metal[wy0:wy1, mc - 1 : mc + 1] = 0.86

            # Coherent interior ceiling-wash lighting (brightest near upper ceiling, soft falloff downward & inward)
            pwr = suite_a_pwr if by < (bays // 2) else suite_b_pwr
            if pwr > 0.05:
                # Ceiling recessed linear luminaire falloff
                ceil_wash = np.exp(-((v_coord - 0.18) ** 2) / 0.16) * (0.65 + 0.35 * np.sin(u_coord * math.pi))
                if warm_light:
                    l_col = (1.0, 0.84, 0.60)
                else:
                    l_col = (0.82, 0.92, 1.0)
                for c in range(3):
                    emi[wy0 + 1 : wy1 - 1, wx0 + 1 : wx1 - 1, c] = np.clip(
                        l_col[c] * pwr * ceil_wash[1:-1, 1:-1] * 1.15, 0.0, 1.0
                    )

    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=3.4),
        "orm": pack_orm_rgba(ao, rough, metal),
        "emissive": to_rgba(emi),
    }


# ---------------------------------------------------------------------------
# Continuous Surface PBR Materials (Stone, Concrete, Metal, Roof Tile, Road, PTFE)
# ---------------------------------------------------------------------------

def build_ashlar_stone(
    size: int,
    base_rgb: Tuple[float, float, float],
    rows: int,
    cols: int,
    rough_base: float,
    seed: int,
) -> Dict[str, np.ndarray]:
    """Fine architectural dry-hung travertine / granite panels with hairline normal grooves (zero cartoon lines)."""
    rng = np.random.default_rng(seed)
    fbm_macro = tileable_fbm(size, octaves=4, base_freq=4, seed=seed)
    fbm_vein = tileable_fbm(size, octaves=5, base_freq=12, seed=seed + 7)

    alb = np.zeros((size, size, 3), dtype=np.float32)
    vein = 0.93 + 0.12 * (0.6 * fbm_macro + 0.4 * fbm_vein)
    for c in range(3):
        alb[..., c] = base_rgb[c] * vein

    hgt = 0.72 + 0.12 * fbm_vein
    ao = np.full((size, size), 0.97, dtype=np.float32)
    rough = np.clip(rough_base + (fbm_vein - 0.5) * 0.14, 0.25, 0.95)
    metal = np.full((size, size), 0.04, dtype=np.float32)

    rh = size // rows
    cw = size // cols
    for r in range(rows):
        y0 = r * rh
        y1 = (r + 1) * rh if r < rows - 1 else size
        shift = (cw // 2) if (r % 2 == 1) else 0
        # Hairline 1px joint groove
        alb[y0 : y0 + 1, :] *= 0.91
        hgt[y0 : y0 + 2, :] = 0.30
        ao[y0 : y0 + 2, :] = 0.76
        for c_idx in range(cols):
            x_joint = (c_idx * cw + shift) % size
            alb[y0:y1, x_joint : min(size, x_joint + 1)] *= 0.92
            hgt[y0:y1, x_joint : min(size, x_joint + 2)] = 0.32
            ao[y0:y1, x_joint : min(size, x_joint + 2)] = 0.78
            # Subtle 2.5% per-slab natural quarry tone variation
            slab_tone = float(rng.uniform(0.975, 1.025))
            x_end = x_joint + cw
            if x_end <= size:
                alb[y0 + 1 : y1, x_joint + 1 : x_end] *= slab_tone

    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=2.6),
        "orm": pack_orm_rgba(ao, rough, metal),
    }


def build_clear_structural_glass(size: int = 256) -> Dict[str, np.ndarray]:
    """Pure reflective architectural Low-E glass for 3D-mullioned LoD3 windows & glass domes (NO grid lines!)."""
    fbm = tileable_fbm(size, octaves=3, base_freq=4, seed=501)
    yy = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]
    alb = np.zeros((size, size, 3), dtype=np.float32)
    # Deep refined blue-slate architectural glass
    grad = 0.88 + 0.22 * (1.0 - yy) + 0.04 * fbm
    alb[..., 0] = 0.16 * grad
    alb[..., 1] = 0.28 * grad
    alb[..., 2] = 0.38 * grad

    hgt = np.full((size, size), 0.5, dtype=np.float32) + 0.008 * fbm
    ao = np.ones((size, size), dtype=np.float32)
    rough = np.full((size, size), 0.09, dtype=np.float32)
    metal = np.full((size, size), 0.86, dtype=np.float32)
    # Full-range architectural interior uplight mask (scaled by runtime emissive & emissiveIntensity; 0 in Daylight!)
    emi = np.zeros((size, size, 3), dtype=np.float32)
    glow = 0.52 + 0.34 * np.sin(yy * math.pi)
    emi[..., 0] = glow * 1.0
    emi[..., 1] = glow * 0.96
    emi[..., 2] = glow * 0.90

    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=0.6),
        "orm": pack_orm_rgba(ao, rough, metal),
        "emissive": to_rgba(emi),
    }


def build_brushed_metal(size: int, rgb: Tuple[float, float, float], rough_val: float, seed: int) -> Dict[str, np.ndarray]:
    noise = tileable_fbm(size, octaves=4, base_freq=16, seed=seed)
    # Directional fine horizontal brushing
    brush = 0.5 * noise + 0.5 * np.mean(noise, axis=1, keepdims=True)
    alb = np.zeros((size, size, 3), dtype=np.float32)
    for c in range(3):
        alb[..., c] = rgb[c] * (0.94 + 0.10 * brush)
    hgt = 0.5 + 0.12 * brush
    ao = np.full((size, size), 0.98, dtype=np.float32)
    rough = np.clip(rough_val + (brush - 0.5) * 0.08, 0.10, 0.65)
    metal = np.full((size, size), 0.88, dtype=np.float32)
    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=1.4),
        "orm": pack_orm_rgba(ao, rough, metal),
    }


def build_ptfe_stadium_shell(size: int = 512) -> Dict[str, np.ndarray]:
    """Architectural PTFE / anodized white perforated diagrid shell for Big & Small Lotus petals."""
    grain = tileable_fbm(size, octaves=3, base_freq=8, seed=88)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    # Subtle structural diamond seam lines (64px spacing)
    d1 = np.abs(((xx + yy) % 64.0) - 32.0)
    d2 = np.abs(((xx - yy) % 64.0) - 32.0)
    seam = np.minimum(d1, d2)
    rib_mask = np.clip((3.0 - seam) / 3.0, 0.0, 1.0)

    alb = np.zeros((size, size, 3), dtype=np.float32)
    base = 0.90 + 0.06 * grain - 0.05 * rib_mask
    alb[..., 0] = base
    alb[..., 1] = base + 0.01
    alb[..., 2] = np.clip(base + 0.03, 0.0, 1.0)

    hgt = 0.55 + 0.25 * rib_mask + 0.05 * grain
    ao = 0.98 - 0.16 * rib_mask
    rough = 0.32 - 0.08 * rib_mask + 0.04 * grain
    metal = 0.28 + 0.25 * rib_mask

    # Full-range stadium grazing floodlight gradient (pure white mask so runtime RGB light-show hues stay 100% vivid; 0 in Daylight!)
    emi = np.zeros((size, size, 3), dtype=np.float32)
    wash = np.clip(0.56 + 0.40 * (1.0 - yy / size) - 0.18 * rib_mask, 0.15, 1.0)
    emi[..., 0] = wash
    emi[..., 1] = wash
    emi[..., 2] = wash
    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=2.4),
        "orm": pack_orm_rgba(ao, rough, metal),
        "emissive": to_rgba(emi),
    }


def build_jiangnan_clay_tiles(size: int = 512) -> Dict[str, np.ndarray]:
    """Traditional Jiangnan cylindrical grey-blue clay roof tiles (青瓦) with deep wave normal & AO."""
    grain = tileable_fbm(size, octaves=4, base_freq=12, seed=303)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    # 16 semicircular tile ridges across tile width
    wave = 0.5 + 0.5 * np.cos((xx / (size / 16.0)) * 2.0 * math.pi)
    overlap = ((yy % (size / 12.0)) / (size / 12.0))
    step_edge = np.clip((0.12 - overlap) / 0.12, 0.0, 1.0)

    hgt = 0.30 + 0.55 * wave - 0.22 * step_edge + 0.05 * grain
    ao = np.clip(0.62 + 0.36 * wave - 0.24 * step_edge, 0.25, 1.0)

    alb = np.zeros((size, size, 3), dtype=np.float32)
    v = (0.18 + 0.09 * wave + 0.04 * grain) * (1.0 - 0.18 * step_edge)
    alb[..., 0] = v * 0.92
    alb[..., 1] = v * 0.98
    alb[..., 2] = v * 1.12

    rough = np.clip(0.54 - 0.10 * wave + 0.08 * grain, 0.30, 0.85)
    metal = np.full((size, size), 0.10, dtype=np.float32)
    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=4.2),
        "orm": pack_orm_rgba(ao, rough, metal),
    }


def build_asphalt_highway(size: int = 512) -> Dict[str, np.ndarray]:
    """Fine aggregate asphalt roadway with crisp lane markings & micro-bump normal map."""
    agg = tileable_fbm(size, octaves=5, base_freq=24, seed=707)
    macro = tileable_fbm(size, octaves=3, base_freq=6, seed=709)
    alb = np.zeros((size, size, 3), dtype=np.float32)
    base = 0.17 + 0.06 * agg + 0.03 * macro
    alb[..., 0] = base
    alb[..., 1] = base * 1.02
    alb[..., 2] = base * 1.08

    # crisp painted road markings (double yellow center + white dashed lanes + edge shoulders)
    for x in (20, size - 23, size // 2 - 5, size // 2 + 2):
        alb[:, x : x + 4, 0] = 0.88
        alb[:, x : x + 4, 1] = 0.70
        alb[:, x : x + 4, 2] = 0.24
    for x in (size // 6, size // 3, (size * 2) // 3, (size * 5) // 6):
        for y in range(0, size, 64):
            alb[y : y + 34, x : x + 3] = (0.88, 0.90, 0.92)

    hgt = 0.45 + 0.35 * agg
    ao = 0.85 + 0.15 * agg
    rough = np.clip(0.82 - 0.10 * macro + 0.08 * agg, 0.45, 0.96)
    metal = np.full((size, size), 0.03, dtype=np.float32)
    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=2.8),
        "orm": pack_orm_rgba(ao, rough, metal),
    }


def build_jiangnan_whitewall(size: int = 512) -> Dict[str, np.ndarray]:
    """Traditional Jiangnan whitewashed lime-plaster wall ('粉墙') with dark stone plinth, timber cornice & lattice windows."""
    plaster = tileable_fbm(size, octaves=4, base_freq=8, seed=611)
    weather = tileable_fbm(size, octaves=3, base_freq=4, seed=613)
    alb = np.zeros((size, size, 3), dtype=np.float32)
    # Warm off-white lime plaster with subtle rainwater patina
    w = 0.85 + 0.08 * plaster - 0.04 * weather
    alb[..., 0] = w
    alb[..., 1] = w * 0.99
    alb[..., 2] = w * 0.96

    hgt = 0.58 + 0.14 * plaster
    ao = np.full((size, size), 0.96, dtype=np.float32)
    rough = np.clip(0.84 + 0.08 * (plaster - 0.5), 0.65, 0.96)
    metal = np.full((size, size), 0.02, dtype=np.float32)
    emi = np.zeros((size, size, 3), dtype=np.float32)

    # 2 traditional stories across 512px (1V = 7.2m, 1U = 10.0m, 3 bays)
    floors, bays = 2, 3
    fh = size // floors
    bw = size // bays
    timber = (0.24, 0.16, 0.11)
    stone_base = (0.36, 0.38, 0.40)

    # Bottom bluestone plinth skirt
    alb[size - 26 :, :] = stone_base
    hgt[size - 26 :, :] = 0.66
    rough[size - 26 :, :] = 0.72

    for fl in range(floors):
        y0 = fl * fh
        # Dark timber horizontal beam / eave trim
        alb[y0 : y0 + 10, :] = timber
        hgt[y0 : y0 + 10, :] = 0.70
        ao[y0 + 10 : y0 + 15, :] = 0.72
        rough[y0 : y0 + 10, :] = 0.62

        wy0 = y0 + 44
        wy1 = y0 + fh - 46
        for by in range(bays):
            cx = by * bw + bw // 2
            wx0, wx1 = cx - 34, cx + 34
            # Carved dark-wood window frame
            alb[wy0 - 5 : wy1 + 5, wx0 - 5 : wx1 + 5] = timber
            hgt[wy0 - 5 : wy1 + 5, wx0 - 5 : wx1 + 5] = 0.68
            rough[wy0 - 5 : wy1 + 5, wx0 - 5 : wx1 + 5] = 0.58
            # Warm rice-paper / glass interior pane
            alb[wy0:wy1, wx0:wx1] = (0.28, 0.25, 0.22)
            hgt[wy0:wy1, wx0:wx1] = 0.24
            rough[wy0:wy1, wx0:wx1] = 0.30
            # Traditional wooden lattice muntin bars
            for lx in range(wx0 + 16, wx1 - 8, 17):
                alb[wy0:wy1, lx : lx + 3] = timber
                hgt[wy0:wy1, lx : lx + 3] = 0.55
            for ly in range(wy0 + 18, wy1 - 8, 20):
                alb[ly : ly + 3, wx0:wx1] = timber
                hgt[ly : ly + 3, wx0:wx1] = 0.55
            # Warm lantern-lit interior glow at night
            if (fl + by) % 2 == 0:
                emi[wy0 + 3 : wy1 - 3, wx0 + 3 : wx1 - 3] = (0.95, 0.72, 0.38)
                # Mask out lattice bars in emissive
                for lx in range(wx0 + 16, wx1 - 8, 17):
                    emi[wy0:wy1, lx : lx + 3] = 0.0

    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=2.8),
        "orm": pack_orm_rgba(ao, rough, metal),
        "emissive": to_rgba(emi),
    }


def build_industrial_ribbed_metal(size: int = 512) -> Dict[str, np.ndarray]:
    """Modern tech-manufacturing / metro-depot corrugated aluminum-zinc siding with upper clerestory strip windows."""
    grain = tileable_fbm(size, octaves=3, base_freq=8, seed=719)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    # Fine vertical trapezoidal standing-seam ribs (32 ribs per tile)
    rib = 0.5 + 0.5 * np.cos((xx / (size / 32.0)) * 2.0 * math.pi)
    alb = np.zeros((size, size, 3), dtype=np.float32)
    base = 0.58 + 0.10 * rib + 0.04 * grain
    alb[..., 0] = base * 0.94
    alb[..., 1] = base * 0.98
    alb[..., 2] = np.clip(base * 1.05, 0.0, 1.0)

    hgt = 0.42 + 0.34 * rib
    ao = 0.80 + 0.20 * rib
    rough = np.clip(0.42 - 0.08 * rib + 0.05 * grain, 0.22, 0.72)
    metal = np.full((size, size), 0.76, dtype=np.float32)
    emi = np.zeros((size, size, 3), dtype=np.float32)

    # Lower concrete kick-wall + horizontal safety accent stripe + upper clerestory window ribbon
    alb[size - 56 :, :] = (0.42, 0.44, 0.47)
    hgt[size - 56 :, :] = 0.62
    rough[size - 56 :, :] = 0.80
    metal[size - 56 :, :] = 0.05
    # Crisp cyan-blue tech-park horizontal accent band
    alb[size - 64 : size - 56, :] = (0.12, 0.46, 0.68)

    # Two bands of industrial clerestory polycarbonate/glass windows
    for wy0, wy1 in ((72, 138), (248, 304)):
        alb[wy0 - 4 : wy1 + 4, :] = (0.28, 0.31, 0.35)
        for bx in range(4):
            x0 = bx * (size // 4) + 10
            x1 = (bx + 1) * (size // 4) - 10
            alb[wy0:wy1, x0:x1] = (0.16, 0.27, 0.36)
            hgt[wy0:wy1, x0:x1] = 0.18
            rough[wy0:wy1, x0:x1] = 0.14
            metal[wy0:wy1, x0:x1] = 0.82
            if bx != 2:
                emi[wy0 + 4 : wy1 - 4, x0 + 4 : x1 - 4] = (0.78, 0.88, 0.96)

    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=3.2),
        "orm": pack_orm_rgba(ao, rough, metal),
        "emissive": to_rgba(emi),
    }


def build_foliage_canopy(size: int = 256) -> Dict[str, np.ndarray]:
    leaves = tileable_fbm(size, octaves=5, base_freq=16, seed=909)
    macro = tileable_fbm(size, octaves=3, base_freq=4, seed=911)
    alb = np.zeros((size, size, 3), dtype=np.float32)
    alb[..., 0] = 0.13 + 0.12 * leaves + 0.05 * macro
    alb[..., 1] = 0.30 + 0.22 * leaves + 0.06 * macro
    alb[..., 2] = 0.14 + 0.10 * leaves
    hgt = 0.3 + 0.6 * leaves
    ao = 0.55 + 0.45 * leaves
    rough = np.clip(0.78 + 0.12 * (1.0 - leaves), 0.5, 0.95)
    metal = np.full((size, size), 0.02, dtype=np.float32)
    return {
        "albedo": to_rgba(alb),
        "normal": height_to_normal_rgba(hgt, strength=3.6),
        "orm": pack_orm_rgba(ao, rough, metal),
    }


# ---------------------------------------------------------------------------
# Write All 16 Canonical Materials & `/materials/catalog.json`
# ---------------------------------------------------------------------------

def main() -> None:
    root = Path(__file__).resolve().parent.parent
    mat_root = root / "materials"
    mat_root.mkdir(parents=True, exist_ok=True)

    specs: List[Tuple[dict, Dict[str, np.ndarray]]] = [
        (
            {
                "id": "mat_glass_curtain_sky",
                "name": "现代超高层冷蓝 Low-E 玻璃幕墙",
                "nameEn": "Sky-Blue Low-E Glass Curtain Wall",
                "category": "facade",
                "uvScaleMeters": [12.0, 16.0],
                "megascansHint": "Glass_Curtain_Wall_Modern_LowE",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=3,
                wall_rgb=(0.34, 0.40, 0.47), glass_rgb=(0.18, 0.33, 0.48), mullion_rgb=(0.68, 0.73, 0.78),
                wall_ratio_x=0.10, spandrel_ratio_y=0.18, wall_rough=0.42, wall_metal=0.55,
                warm_light=False, lit_floor_prob=0.52, seed=101,
            ),
        ),
        (
            {
                "id": "mat_glass_curtain_teal",
                "name": "地标总部青灰钢化玻璃幕墙",
                "nameEn": "Teal-Slate Tempered Curtain Wall",
                "category": "facade",
                "uvScaleMeters": [12.0, 16.0],
                "megascansHint": "Glass_Facade_Corporate_Teal",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=3,
                wall_rgb=(0.26, 0.32, 0.36), glass_rgb=(0.15, 0.30, 0.36), mullion_rgb=(0.56, 0.62, 0.66),
                wall_ratio_x=0.12, spandrel_ratio_y=0.20, wall_rough=0.45, wall_metal=0.50,
                warm_light=True, lit_floor_prob=0.48, seed=102,
            ),
        ),
        (
            {
                "id": "mat_glass_curtain_gold",
                "name": "金融中心琥珀香槟金玻璃幕墙",
                "nameEn": "Champagne-Bronze Financial HQ Curtain Wall",
                "category": "facade",
                "uvScaleMeters": [12.0, 16.0],
                "megascansHint": "Glass_Facade_Champagne_Bronze",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=3,
                wall_rgb=(0.54, 0.44, 0.31), glass_rgb=(0.28, 0.24, 0.18), mullion_rgb=(0.78, 0.66, 0.45),
                wall_ratio_x=0.11, spandrel_ratio_y=0.19, wall_rough=0.34, wall_metal=0.72,
                warm_light=True, lit_floor_prob=0.58, seed=107,
            ),
        ),
        (
            {
                "id": "mat_glass_curtain_charcoal",
                "name": "科创总部深曜黑铝板玻璃幕墙",
                "nameEn": "Obsidian-Charcoal Tech HQ Curtain Wall",
                "category": "facade",
                "uvScaleMeters": [14.0, 16.0],
                "megascansHint": "Glass_Facade_Dark_Anodized",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=4,
                wall_rgb=(0.16, 0.18, 0.22), glass_rgb=(0.10, 0.17, 0.25), mullion_rgb=(0.36, 0.40, 0.46),
                wall_ratio_x=0.14, spandrel_ratio_y=0.22, wall_rough=0.36, wall_metal=0.68,
                warm_light=False, lit_floor_prob=0.54, seed=108,
            ),
        ),
        (
            {
                "id": "mat_facade_office_stone",
                "name": "暖白石材商务办公立面",
                "nameEn": "Warm Stone Commercial Office Facade",
                "category": "facade",
                "uvScaleMeters": [16.0, 16.0],
                "megascansHint": "Limestone_Office_Facade_Trim",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=4,
                wall_rgb=(0.74, 0.71, 0.66), glass_rgb=(0.17, 0.26, 0.35), mullion_rgb=(0.45, 0.44, 0.42),
                wall_ratio_x=0.28, spandrel_ratio_y=0.34, wall_rough=0.70, wall_metal=0.05,
                warm_light=True, lit_floor_prob=0.46, seed=103,
            ),
        ),
        (
            {
                "id": "mat_facade_residential_modern",
                "name": "现代高层公寓暖灰立面",
                "nameEn": "Modern High-Rise Residential Facade",
                "category": "facade",
                "uvScaleMeters": [16.0, 12.8],
                "megascansHint": "Precast_Concrete_Apartment_Facade",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=4,
                wall_rgb=(0.64, 0.65, 0.67), glass_rgb=(0.16, 0.24, 0.31), mullion_rgb=(0.38, 0.40, 0.43),
                wall_ratio_x=0.32, spandrel_ratio_y=0.36, wall_rough=0.76, wall_metal=0.04,
                warm_light=True, lit_floor_prob=0.55, seed=104,
            ),
        ),
        (
            {
                "id": "mat_facade_residential_warm",
                "name": "社区住宅与学院米白陶土立面",
                "nameEn": "Cream-Terracotta Residential Facade",
                "category": "facade",
                "uvScaleMeters": [16.0, 12.8],
                "megascansHint": "Stucco_Warm_Apartment_Trim",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=4,
                wall_rgb=(0.76, 0.70, 0.63), glass_rgb=(0.18, 0.25, 0.32), mullion_rgb=(0.48, 0.45, 0.42),
                wall_ratio_x=0.35, spandrel_ratio_y=0.38, wall_rough=0.78, wall_metal=0.04,
                warm_light=True, lit_floor_prob=0.50, seed=105,
            ),
        ),
        (
            {
                "id": "mat_facade_residential_balcony",
                "name": "现代高层商品房宽景玻璃阳台立面",
                "nameEn": "Modern Apartment Recessed Glass Balcony Facade",
                "category": "facade",
                "uvScaleMeters": [15.0, 12.8],
                "megascansHint": "Apartment_Glass_Balcony_Modern",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=3,
                wall_rgb=(0.56, 0.54, 0.51), glass_rgb=(0.14, 0.23, 0.29), mullion_rgb=(0.28, 0.30, 0.33),
                wall_ratio_x=0.20, spandrel_ratio_y=0.26, wall_rough=0.68, wall_metal=0.18,
                warm_light=True, lit_floor_prob=0.62, seed=109,
            ),
        ),
        (
            {
                "id": "mat_facade_brick_academic",
                "name": "学院红陶砖与灰白石材腰线立面",
                "nameEn": "Academic Terracotta Brick & Stone Trim Facade",
                "category": "facade",
                "uvScaleMeters": [16.0, 14.4],
                "megascansHint": "Brick_Terracotta_Academic_Facade",
            },
            build_facade_trim_sheet(
                512, floors=4, bays=4,
                wall_rgb=(0.58, 0.31, 0.25), glass_rgb=(0.16, 0.23, 0.30), mullion_rgb=(0.78, 0.76, 0.72),
                wall_ratio_x=0.34, spandrel_ratio_y=0.36, wall_rough=0.80, wall_metal=0.03,
                warm_light=True, lit_floor_prob=0.44, seed=110,
            ),
        ),
        (
            {
                "id": "mat_facade_industrial_metal",
                "name": "智造园区/轨交场段压型银灰金属立面",
                "nameEn": "Tech-Industrial Corrugated Metal & Clerestory Facade",
                "category": "facade",
                "uvScaleMeters": [20.0, 10.0],
                "megascansHint": "Corrugated_Steel_Industrial_Siding",
            },
            build_industrial_ribbed_metal(512),
        ),
        (
            {
                "id": "mat_facade_jiangnan_whitewall",
                "name": "江南粉墙黛瓦白灰墙与花格木窗立面",
                "nameEn": "Jiangnan Whitewashed Wall & Timber Lattice Windows",
                "category": "facade",
                "uvScaleMeters": [10.0, 7.2],
                "megascansHint": "Chinese_Whitewashed_Plaster_Timber_Window",
            },
            build_jiangnan_whitewall(512),
        ),
        (
            {
                "id": "mat_facade_retail_podium",
                "name": "街景首层商业裙房落地橱窗",
                "nameEn": "Ground-Floor Retail Storefront Arcade",
                "category": "podium",
                "uvScaleMeters": [16.0, 5.2],
                "megascansHint": "Commercial_Storefront_Granite_Glass",
            },
            build_facade_trim_sheet(
                512, floors=1, bays=3,
                wall_rgb=(0.24, 0.25, 0.28), glass_rgb=(0.16, 0.23, 0.30), mullion_rgb=(0.58, 0.52, 0.42),
                wall_ratio_x=0.18, spandrel_ratio_y=0.22, wall_rough=0.52, wall_metal=0.12,
                warm_light=True, lit_floor_prob=0.88, seed=106,
            ),
        ),
        (
            {
                "id": "mat_glass_clear_structural",
                "name": "高模专用纯反射建筑玻璃（无假框线）",
                "nameEn": "Clear Architectural Reflective Glass (3D-Mullioned)",
                "category": "glass",
                "uvScaleMeters": [4.0, 4.0],
                "megascansHint": "Architectural_Glass_LowE_Clear",
            },
            build_clear_structural_glass(256),
        ),
        (
            {
                "id": "mat_stone_travertine_warm",
                "name": "微缝米白干挂洞石 / 政务花岗岩",
                "nameEn": "Honed Warm Travertine Ashlar Stone",
                "category": "stone",
                "uvScaleMeters": [6.0, 6.0],
                "megascansHint": "Travertine_Honed_Blocks_Warm",
            },
            build_ashlar_stone(512, base_rgb=(0.80, 0.77, 0.72), rows=8, cols=4, rough_base=0.62, seed=201),
        ),
        (
            {
                "id": "mat_stone_granite_plaza",
                "name": "城市广场浅灰火烧面花岗岩铺装",
                "nameEn": "Flamed Light-Grey Plaza Granite Pavers",
                "category": "stone",
                "uvScaleMeters": [4.0, 4.0],
                "megascansHint": "Granite_Plaza_Pavers_Grey",
            },
            build_ashlar_stone(512, base_rgb=(0.66, 0.68, 0.70), rows=10, cols=10, rough_base=0.70, seed=202),
        ),
        (
            {
                "id": "mat_concrete_architectural",
                "name": "清水建筑混凝土（桥墩/女儿墙/基座）",
                "nameEn": "Board-Formed Architectural Concrete",
                "category": "concrete",
                "uvScaleMeters": [6.0, 6.0],
                "megascansHint": "Architectural_Concrete_Smooth",
            },
            build_ashlar_stone(512, base_rgb=(0.56, 0.58, 0.60), rows=6, cols=3, rough_base=0.80, seed=203),
        ),
        (
            {
                "id": "mat_metal_anodized_silver",
                "name": "阳极氧化拉丝银铝（窗梃/外骨骼斜撑/钢梁）",
                "nameEn": "Brushed Anodized Silver Aluminum",
                "category": "metal",
                "uvScaleMeters": [4.0, 4.0],
                "megascansHint": "Aluminum_Anodized_Brushed",
            },
            build_brushed_metal(256, rgb=(0.78, 0.81, 0.85), rough_val=0.25, seed=301),
        ),
        (
            {
                "id": "mat_metal_champagne_bronze",
                "name": "香槟金 / 古铜拉丝金属（G20柱廊/檐口/宝顶）",
                "nameEn": "Brushed Champagne Gold & Architectural Bronze",
                "category": "metal",
                "uvScaleMeters": [4.0, 4.0],
                "megascansHint": "Bronze_Architectural_Brushed",
            },
            build_brushed_metal(256, rgb=(0.78, 0.64, 0.42), rough_val=0.24, seed=302),
        ),
        (
            {
                "id": "mat_shell_ptfe_perforated",
                "name": "奥体莲花白色 PTFE 膜与菱形钢网壳",
                "nameEn": "Stadium PTFE Membrane & Diagrid Shell",
                "category": "shell",
                "uvScaleMeters": [8.0, 8.0],
                "megascansHint": "PTFE_Architectural_Membrane_White",
            },
            build_ptfe_stadium_shell(512),
        ),
        (
            {
                "id": "mat_roof_clay_tile_jiangnan",
                "name": "江南古建立体小青瓦屋面",
                "nameEn": "Jiangnan Grey-Blue Clay Roof Tiles",
                "category": "roof",
                "uvScaleMeters": [2.4, 2.4],
                "megascansHint": "Chinese_Clay_Roof_Tiles_Dark",
            },
            build_jiangnan_clay_tiles(512),
        ),
        (
            {
                "id": "mat_asphalt_road_lanes",
                "name": "细骨料沥青主干道与标线",
                "nameEn": "Fine-Aggregate Highway Asphalt & Markings",
                "category": "road",
                "uvScaleMeters": [28.0, 24.0],
                "megascansHint": "Asphalt_Highway_Fresh_Lanes",
            },
            build_asphalt_highway(512),
        ),
        (
            {
                "id": "mat_foliage_canopy_lush",
                "name": "江南樟树与广场行道树冠叶簇",
                "nameEn": "Camphor Boulevard Tree Canopy Foliage",
                "category": "foliage",
                "uvScaleMeters": [2.0, 2.0],
                "megascansHint": "Broadleaf_Canopy_Dense",
            },
            build_foliage_canopy(256),
        ),
    ]

    catalog_entries = []
    total_bytes = 0

    for meta, maps in specs:
        mid = meta["id"]
        mdir = mat_root / mid
        mdir.mkdir(parents=True, exist_ok=True)
        files_out = {}
        mat_bytes = 0
        for channel in ("albedo", "normal", "orm", "emissive"):
            if channel not in maps:
                continue
            png = encode_png_rgba(maps[channel])
            fpath = mdir / f"{channel}.png"
            fpath.write_bytes(png)
            files_out[channel] = f"materials/{mid}/{channel}.png"
            mat_bytes += len(png)
        total_bytes += mat_bytes
        entry = dict(meta)
        entry["files"] = files_out
        entry["bytes"] = mat_bytes
        catalog_entries.append(entry)
        print(f"  ✓ {mid:32s} ({', '.join(files_out.keys()):32s}) {mat_bytes/1024:6.1f} KB")

    catalog = {
        "schemaVersion": "theworld.materials/v1",
        "title": "TheWorld Universal Shared PBR Material Library",
        "license": "CC0-1.0",
        "channels": {
            "albedo": "sRGB BaseColor RGBA",
            "normal": "OpenGL Tangent-Space Normal (+Y)",
            "orm": "glTF 2.0 Occlusion (R) + Roughness (G) + Metallic (B)",
            "emissive": "sRGB Interior / Architectural Emissive",
        },
        "totalBytes": total_bytes,
        "materials": catalog_entries,
    }
    (mat_root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✓ Generated {len(catalog_entries)} universal PBR material sets in /materials/ ({total_bytes/(1024*1024):.2f} MB total)")


if __name__ == "__main__":
    main()
