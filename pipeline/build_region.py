#!/usr/bin/env python3
"""Zero-LLM-Token Deterministic 3D Region Compiler for TheWorld.

Compiles open geospatial data (OSM GeoJSON/ZIP + Copernicus 30m DSM + ESA WorldCover)
into game- and Three.js-ready ENU Y-up glTF 2.0 Binary (.glb) layers:
  - terrain/terrain-low.glb   (Flight sim / wide-area DEM mesh)
  - terrain/terrain-mid.glb   (Detailed urban + hillside DSM mesh with smooth shading)
  - water/water.glb           (Real river/lake/canal polygons for specular water & rafting)
  - roads/roads.glb           (Hierarchical 3D road & overpass/bridge ribbons)
  - buildings/low.glb         (LOD1 merged city massing with DSM height inference)
  - buildings/mid.glb         (LOD2 procedural setbacks, roof parapets, sloped roofs,
                               world-space facade UVs, & automatic landmark cutouts)
  - manifest.json             (Complete region metadata, spawn points & attributions)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

from gltf_util import MeshBuilder, write_glb
from sf_context_style import add_tagged_roof, calibrated_height, context_colours, tagged_roof_plan

RAD = math.pi / 180.0


class LocalENU:
    """Right-handed Y-up local tangent plane (meters): +X East, +Y Up, -Z North."""

    def __init__(self, lon0: float, lat0: float, alt0: float = 0.0) -> None:
        self.lon0 = float(lon0)
        self.lat0 = float(lat0)
        self.alt0 = float(alt0)
        lat_r = self.lat0 * RAD
        self.m_per_lat = 111132.92 - 559.82 * math.cos(2 * lat_r) + 1.175 * math.cos(4 * lat_r)
        self.m_per_lon = 111412.84 * math.cos(lat_r) - 93.5 * math.cos(3 * lat_r)

    def to_xz(self, lon: float, lat: float) -> Tuple[float, float]:
        x = (lon - self.lon0) * self.m_per_lon
        z = -(lat - self.lat0) * self.m_per_lat  # +Z south, -Z north
        return x, z


class RasterGrid:
    def __init__(self, data: dict) -> None:
        self.bounds = data["bounds"]  # [w, s, e, n]
        self.sample_bounds = data.get("sampleBounds", self.bounds)
        self.has_sample_bounds = "sampleBounds" in data
        self.w = int(data["width"])
        self.h = int(data["height"])
        self.nodata = data.get("nodata", -9999)
        arr = np.asarray(data["values"], dtype=np.float32).reshape(self.h, self.w)
        self.arr = arr

    def sample(self, lon: float, lat: float, default: float = 0.0) -> float:
        w, s, e, n = self.sample_bounds
        if lon < w or lon > e or lat < s or lat > n:
            return default
        fx = (lon - w) / (e - w) * self.w - 0.5
        fy = (n - lat) / (n - s) * self.h - 0.5
        fx = max(0.0, min(self.w - 1.001, fx))
        fy = max(0.0, min(self.h - 1.001, fy))
        i0, j0 = int(fx), int(fy)
        i1, j1 = min(self.w - 1, i0 + 1), min(self.h - 1, j0 + 1)
        tx, ty = fx - i0, fy - j0
        v00, v10 = float(self.arr[j0, i0]), float(self.arr[j0, i1])
        v01, v11 = float(self.arr[j1, i0]), float(self.arr[j1, i1])
        vals = [v for v in (v00, v10, v01, v11) if v != self.nodata and math.isfinite(v)]
        if len(vals) < 4:
            return vals[0] if vals else default
        return (1 - ty) * ((1 - tx) * v00 + tx * v10) + ty * ((1 - tx) * v01 + tx * v11)

    def sample_nearest(self, lon: float, lat: float, default: int = 0) -> int:
        w, s, e, n = self.sample_bounds
        if lon < w or lon > e or lat < s or lat > n:
            return default
        c = max(0, min(self.w - 1, int((lon - w) / (e - w) * self.w)))
        r = max(0, min(self.h - 1, int((n - lat) / (n - s) * self.h)))
        v = self.arr[r, c]
        return int(v) if math.isfinite(v) and v != self.nodata else default


def _box_blur(grid: np.ndarray, passes: int = 2) -> np.ndarray:
    out = grid.astype(np.float32).copy()
    for _ in range(passes):
        p = np.pad(out, 1, mode="edge")
        out = (
            p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:]
            + p[1:-1, :-2] + 2.0 * p[1:-1, 1:-1] + p[1:-1, 2:]
            + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
        ) / 10.0
    return out


def compute_water_elevation_field(dem: RasterGrid, lc: Optional[RasterGrid] = None) -> np.ndarray:
    """Compute a smooth, non-horizontal 2D hydraulic water-surface elevation field (meters)
    following downstream river gradients and true basin altitudes of lakes/reservoirs/canals."""
    raw = dem.arr.copy()
    valid = (raw != dem.nodata) & np.isfinite(raw)
    med = float(np.median(raw[valid])) if np.any(valid) else 6.0
    raw = np.where(valid, raw, med)

    smooth = _box_blur(raw, passes=4)
    p = np.pad(smooth, 3, mode="edge")
    stack = [
        p[dy : dy + dem.h, dx : dx + dem.w]
        for dy in (0, 3, 6)
        for dx in (0, 3, 6)
    ]
    low_env = np.percentile(np.stack(stack, axis=0), 18, axis=0).astype(np.float32)

    seed = np.maximum(1.80, low_env - 0.65).astype(np.float32)
    if lc is not None and lc.arr.shape == raw.shape:
        is_w = lc.arr == 80
        water_stage = _box_blur(seed, passes=20)
        water_stage = np.where(is_w, _box_blur(water_stage, passes=6), water_stage)
        return water_stage.astype(np.float32)
    return _box_blur(seed, passes=18).astype(np.float32)


def compute_bare_ground(
    dem: RasterGrid,
    lc: Optional[RasterGrid],
    water_elev_arr: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Estimate smooth bare-earth ground surface from DSM by damping urban rooftop spikes
    while preserving natural plains, coastal polders, river gradients, and mountain relief."""
    raw = dem.arr.copy()
    valid = (raw != dem.nodata) & np.isfinite(raw)
    med = float(np.median(raw[valid])) if np.any(valid) else 6.0
    raw = np.where(valid, raw, med)

    if water_elev_arr is None:
        water_elev_arr = compute_water_elevation_field(dem, lc)

    smooth = _box_blur(raw, passes=3)
    p = np.pad(smooth, 2, mode="edge")
    stack = [
        p[dy : dy + dem.h, dx : dx + dem.w]
        for dy in (0, 2, 4)
        for dx in (0, 2, 4)
    ]
    low_env = np.percentile(np.stack(stack, axis=0), 22, axis=0).astype(np.float32)

    if lc is not None and lc.arr.shape == raw.shape:
        is_urban = (lc.arr == 50) & (low_env < 30.0)
        ground = np.where(is_urban, np.minimum(smooth, low_env + 1.4), smooth)
        w_raw = (lc.arr == 80).astype(np.float32)
        is_open_water = _box_blur(w_raw, passes=3) > 0.32
        min_dry_bank = water_elev_arr + 0.72
        ground_land = np.maximum(np.where(is_open_water, min_dry_bank, ground), min_dry_bank)
        w_smooth = _box_blur(is_open_water.astype(np.float32), passes=7)
        bed_elev = water_elev_arr - 2.35
        ground = ground_land * (1.0 - w_smooth) + bed_elev * w_smooth
    else:
        ground = np.where(low_env < 28.0, np.minimum(smooth, low_env + 1.4), smooth)

    return _box_blur(ground, passes=1)


_WIDE_CTX_CACHE: Optional[dict] = None


def _load_wide_context(wide_ctx_path: Optional[Path]) -> Optional[dict]:
    global _WIDE_CTX_CACHE
    if _WIDE_CTX_CACHE is not None:
        return _WIDE_CTX_CACHE
    p = wide_ctx_path or (Path(__file__).resolve().parent.parent / "raw-sources" / "hangzhou" / "wide-context.npz")
    if not p.exists():
        return None
    z = np.load(p)
    w_bounds = [float(v) for v in z["bounds"]]
    w_dem = z["dem"].astype(np.float32)
    w_lc = z["lc"].astype(np.uint8)
    w_grid = RasterGrid({"bounds": w_bounds, "width": w_dem.shape[1], "height": w_dem.shape[0], "nodata": -9999, "values": w_dem.ravel()})
    l_grid = RasterGrid({"bounds": w_bounds, "width": w_lc.shape[1], "height": w_lc.shape[0], "nodata": 0, "values": w_lc.ravel()})
    w_water_elev = compute_water_elevation_field(w_grid, l_grid)
    w_ground = compute_bare_ground(w_grid, l_grid, w_water_elev)
    is_wide_water = _box_blur((w_lc == 80).astype(np.float32), passes=10) > 0.44
    w_smooth = _box_blur(is_wide_water.astype(np.float32), passes=7)
    w_dry = np.maximum(w_ground, w_water_elev + 0.85)
    w_ground = (w_dry * (1.0 - w_smooth) + (w_water_elev - 2.35) * w_smooth).astype(np.float32)
    _WIDE_CTX_CACHE = {
        "bounds": w_bounds,
        "w": w_dem.shape[1],
        "h": w_dem.shape[0],
        "ground": w_ground,
        "water_elev": w_water_elev,
        "tree": _box_blur((w_lc == 10).astype(np.float32), passes=3),
        "water": _box_blur((_box_blur((w_lc == 80).astype(np.float32), passes=3) > 0.32).astype(np.float32), passes=2),
        "urban": _box_blur((w_lc == 50).astype(np.float32), passes=3),
        "crop": _box_blur(((w_lc == 30) | (w_lc == 40)).astype(np.float32), passes=3),
    }
    return _WIDE_CTX_CACHE


def _eval_extended_terrain_grid(
    dem: RasterGrid,
    ground_arr: np.ndarray,
    lc: Optional[RasterGrid],
    core_cols: int,
    core_rows: int,
    skirt_rings: int = 14,
    wide_ctx_path: Optional[Path] = None,
    water_elev_arr: Optional[np.ndarray] = None,
):
    """Evaluate a seamless wide-area terrain, hydraulic water stage & biome field."""
    if water_elev_arr is None:
        water_elev_arr = compute_water_elevation_field(dem, lc)
    w, s, e, n = dem.bounds
    core_lons = np.linspace(w, e, core_cols, dtype=np.float64)
    core_lats = np.linspace(n, s, core_rows, dtype=np.float64)

    ring_steps_lon = np.cumsum(np.linspace(0.0014, 0.0115, skirt_rings))
    ring_steps_lat = np.cumsum(np.linspace(0.0012, 0.0102, skirt_rings))
    west_skirt = (w - ring_steps_lon)[::-1]
    east_skirt = e + ring_steps_lon
    north_skirt = (n + ring_steps_lat)[::-1]
    south_skirt = s - ring_steps_lat

    lons = np.concatenate([west_skirt, core_lons, east_skirt])
    lats = np.concatenate([north_skirt, core_lats, south_skirt])
    cols = len(lons)
    rows = len(lats)

    LON, LAT = np.meshgrid(lons, lats)
    clon = np.clip(LON, w, e)
    clat = np.clip(LAT, s, n)

    gx = (clon - w) / (e - w) * (dem.w - 1)
    gy = (n - clat) / (n - s) * (dem.h - 1)
    ix = np.clip(gx.astype(np.int32), 0, dem.w - 2)
    iy = np.clip(gy.astype(np.int32), 0, dem.h - 2)
    fx = (gx - ix).astype(np.float32)
    fy = (gy - iy).astype(np.float32)

    h00 = ground_arr[iy, ix]
    h10 = ground_arr[iy, ix + 1]
    h01 = ground_arr[iy + 1, ix]
    h11 = ground_arr[iy + 1, ix + 1]
    h_dem = (1 - fy) * ((1 - fx) * h00 + fx * h10) + fy * ((1 - fx) * h01 + fx * h11)

    we00 = water_elev_arr[iy, ix]
    we10 = water_elev_arr[iy, ix + 1]
    we01 = water_elev_arr[iy + 1, ix]
    we11 = water_elev_arr[iy + 1, ix + 1]
    we_dem = (1 - fy) * ((1 - fx) * we00 + fx * we10) + fy * ((1 - fx) * we01 + fx * we11)

    tree_w = np.zeros((rows, cols), dtype=np.float32)
    water_w = np.zeros((rows, cols), dtype=np.float32)
    urban_w = np.zeros((rows, cols), dtype=np.float32)
    crop_w = np.zeros((rows, cols), dtype=np.float32)
    if lc is not None and lc.arr.shape == ground_arr.shape:
        t_src = _box_blur((lc.arr == 10).astype(np.float32), passes=3)
        w_src = _box_blur((_box_blur((lc.arr == 80).astype(np.float32), passes=3) > 0.32).astype(np.float32), passes=2)
        u_src = _box_blur((lc.arr == 50).astype(np.float32), passes=3)
        c_src = _box_blur(((lc.arr == 30) | (lc.arr == 40)).astype(np.float32), passes=3)
        tree_w = t_src[iy, ix]
        water_w = w_src[iy, ix]
        urban_w = u_src[iy, ix]
        crop_w = c_src[iy, ix]

    m_lon = 0.0024
    m_lat = 0.0022
    ax0 = np.clip((LON - (w - m_lon)) / (2.0 * m_lon), 0.0, 1.0)
    ax1 = np.clip(((e + m_lon) - LON) / (2.0 * m_lon), 0.0, 1.0)
    ay0 = np.clip((LAT - (s - m_lat)) / (2.0 * m_lat), 0.0, 1.0)
    ay1 = np.clip(((n + m_lat) - LAT) / (2.0 * m_lat), 0.0, 1.0)
    alpha_in = (ax0 * ax1 * ay0 * ay1).astype(np.float32)
    alpha_in = alpha_in * alpha_in * (3.0 - 2.0 * alpha_in)

    wctx = _load_wide_context(wide_ctx_path)
    if wctx is not None:
        ww, ws, we, wn = wctx["bounds"]
        wclon = np.clip(LON, ww, we)
        wclat = np.clip(LAT, ws, wn)
        wgx = (wclon - ww) / (we - ww) * (wctx["w"] - 1)
        wgy = (wn - wclat) / (wn - ws) * (wctx["h"] - 1)
        wix = np.clip(wgx.astype(np.int32), 0, wctx["w"] - 2)
        wiy = np.clip(wgy.astype(np.int32), 0, wctx["h"] - 2)
        wfx = (wgx - wix).astype(np.float32)
        wfy = (wgy - wiy).astype(np.float32)
        wg = wctx["ground"]
        wwe = wctx["water_elev"]
        h_out = (
            (1 - wfy) * ((1 - wfx) * wg[wiy, wix] + wfx * wg[wiy, wix + 1])
            + wfy * ((1 - wfx) * wg[wiy + 1, wix] + wfx * wg[wiy + 1, wix + 1])
        )
        we_out = (
            (1 - wfy) * ((1 - wfx) * wwe[wiy, wix] + wfx * wwe[wiy, wix + 1])
            + wfy * ((1 - wfx) * wwe[wiy + 1, wix] + wfx * wwe[wiy + 1, wix + 1])
        )
        skirt_offset = np.where(h_out > we_out + 0.65, 0.15, 0.0).astype(np.float32)
        heights = (h_dem * alpha_in + (h_out - skirt_offset) * (1.0 - alpha_in)).astype(np.float32)
        water_elev_ext = (we_dem * alpha_in + we_out * (1.0 - alpha_in)).astype(np.float32)
        water_w = water_w * alpha_in + wctx["water"][wiy, wix] * (1.0 - alpha_in)
        urban_w = urban_w * alpha_in + wctx["urban"][wiy, wix] * (1.0 - alpha_in)
        tree_w = tree_w * alpha_in + wctx["tree"][wiy, wix] * (1.0 - alpha_in)
        crop_w = crop_w * alpha_in + wctx["crop"][wiy, wix] * (1.0 - alpha_in)
        return lons, lats, heights, water_elev_ext, tree_w, water_w, urban_w, crop_w

    lon_riv = 120.2140 + (LAT - 30.2340) * 0.675 + 0.0018 * np.sin((LAT - 30.220) * 48.0)
    riv_dist_norm = np.abs(LON - lon_riv) / 0.0081
    riv_active = np.clip((LAT - 30.175) / 0.022, 0.0, 1.0)
    riv_t = (np.clip((1.06 - riv_dist_norm) / 0.22, 0.0, 1.0) * riv_active).astype(np.float32)
    riv_t = riv_t * riv_t * (3.0 - 2.0 * riv_t)

    nw_hill = (
        np.clip((120.172 - LON) / 0.045, 0.0, 1.0)
        * np.clip((LAT - 30.215) / 0.045, 0.0, 1.0)
        * (32.0 + 26.0 * np.sin(LON * 190.0) * np.cos(LAT * 210.0))
    ).astype(np.float32)
    h_land_out = np.maximum(h_dem, we_dem + 1.2) * 0.65 + (we_dem + 1.5) * 0.35 + np.maximum(0.0, nw_hill)
    h_out = h_land_out * (1.0 - riv_t) + (we_dem - 2.2) * riv_t

    heights = (h_dem * alpha_in + h_out * (1.0 - alpha_in)).astype(np.float32)
    water_w = water_w * alpha_in + riv_t * (1.0 - alpha_in)
    urban_w = urban_w * alpha_in + (1.0 - riv_t) * 0.55 * (1.0 - alpha_in)
    tree_w = tree_w * alpha_in + np.clip(nw_hill / 28.0, 0.15, 0.85) * (1.0 - riv_t) * (1.0 - alpha_in)

    return lons, lats, heights, we_dem.astype(np.float32), tree_w, water_w, urban_w, crop_w


def build_terrain_glb(
    out_path: Path,
    dem: RasterGrid,
    ground_arr: np.ndarray,
    lc: Optional[RasterGrid],
    enu: LocalENU,
    cols: int,
    rows: int,
    water_elev_arr: Optional[np.ndarray] = None,
) -> Dict[str, int]:
    """Generate smooth, horizon-complete 3D terrain mesh with zero missing edge tiles."""
    skirt = 10 if cols < 100 else 16
    lons, lats, heights, _, tree_w, water_w, urban_w, crop_w = _eval_extended_terrain_grid(
        dem, ground_arr, lc, cols, rows, skirt_rings=skirt, water_elev_arr=water_elev_arr
    )
    cols_ext = len(lons)
    rows_ext = len(lats)

    xs = ((lons - enu.lon0) * enu.m_per_lon).astype(np.float32)
    zs = (-(lats - enu.lat0) * enu.m_per_lat).astype(np.float32)
    XX, ZZ = np.meshgrid(xs, zs)

    # Refined modern cartographic palette (subtle, clean, architectural — looks great in both Day & Night!)
    base_col = np.array([0.24, 0.28, 0.30], dtype=np.float32)
    urban_col = np.array([0.23, 0.26, 0.31], dtype=np.float32)
    tree_col = np.array([0.16, 0.33, 0.23], dtype=np.float32)
    crop_col = np.array([0.28, 0.36, 0.24], dtype=np.float32)
    water_bed_col = np.array([0.08, 0.19, 0.27], dtype=np.float32)
    ridge_col = np.array([0.25, 0.42, 0.29], dtype=np.float32)

    elev_t = np.clip((heights - 14.0) / 130.0, 0.0, 1.0)[..., None]
    w_sum = (urban_w + tree_w + crop_w + water_w + 0.25)[..., None]
    rgb = (
        base_col * 0.25
        + urban_col * urban_w[..., None]
        + tree_col * tree_w[..., None]
        + crop_col * crop_w[..., None]
        + water_bed_col * water_w[..., None]
    ) / w_sum
    # Lift mountain ridges naturally with subtle elevation shading
    rgb = rgb * (1.0 - 0.55 * elev_t) + ridge_col * (0.55 * elev_t)
    # Subtle micro-contour bands every 20m on hills for crisp spatial readability
    contour = np.clip(1.0 - np.abs(((heights % 20.0) / 20.0) - 0.5) * 24.0, 0.0, 1.0)
    contour = contour * np.clip((heights - 18.0) / 20.0, 0.0, 1.0)
    rgb = np.clip(rgb + contour[..., None] * 0.055, 0.04, 0.92).astype(np.float32)

    pos = np.stack([XX, heights.astype(np.float32), ZZ], axis=-1).reshape(-1, 3)
    col = rgb.reshape(-1, 3)
    uv = np.stack(
        np.meshgrid(
            np.linspace(0.0, 1.0, cols_ext, dtype=np.float32),
            np.linspace(0.0, 1.0, rows_ext, dtype=np.float32),
        ),
        axis=-1,
    ).reshape(-1, 2)

    # Contour-preserving adaptive quad diagonal triangulation (eliminates diagonal shoreline sawtooth teeth!)
    r_idx = np.arange(rows_ext - 1, dtype=np.uint32)[:, None]
    c_idx = np.arange(cols_ext - 1, dtype=np.uint32)[None, :]
    v00 = r_idx * cols_ext + c_idx
    v10 = v00 + 1
    v01 = v00 + cols_ext
    v11 = v01 + 1

    dh_main = np.abs(heights[:-1, :-1] - heights[1:, 1:])
    dh_anti = np.abs(heights[:-1, 1:] - heights[1:, :-1])
    use_anti = (dh_anti < dh_main)[..., None]

    # Standard diagonal (v00-v11) vs Contour-aligned anti-diagonal (v10-v01), both strictly +Y CCW!
    t1_main = np.stack([v00, v01, v11], axis=-1)
    t2_main = np.stack([v00, v11, v10], axis=-1)
    t1_anti = np.stack([v00, v01, v10], axis=-1)
    t2_anti = np.stack([v10, v01, v11], axis=-1)
    t1 = np.where(use_anti, t1_anti, t1_main)
    t2 = np.where(use_anti, t2_anti, t2_main)
    idx = np.concatenate([t1, t2], axis=-1).reshape(-1).astype(np.uint32)

    mb = MeshBuilder(
        "terrain_surface",
        base_color=(1.0, 1.0, 1.0, 1.0),
        metallic=0.02,
        roughness=0.92,
        use_vertex_color=True,
    )
    mb.add_mesh(pos, idx, uv=uv, col=col)
    return write_glb(out_path, [mb], scene_name=out_path.stem)


# ---------------------------------------------------------------------------
# Fast Polygon Utilities (Signed Area + Ear-Clipping Triangulation)
# ---------------------------------------------------------------------------

def _ring_signed_area_xz(pts: List[Tuple[float, float]]) -> float:
    s = 0.0
    n = len(pts)
    for i in range(n):
        x0, z0 = pts[i]
        x1, z1 = pts[(i + 1) % n]
        s += x0 * z1 - x1 * z0
    return 0.5 * s


def _clean_ring(ring: list, enu: LocalENU, min_dist: float = 0.35) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for coord in ring:
        x, z = enu.to_xz(float(coord[0]), float(coord[1]))
        if not pts or math.hypot(x - pts[-1][0], z - pts[-1][1]) >= min_dist:
            pts.append((x, z))
    if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < min_dist:
        pts.pop()
    return pts


def _pt_in_tri(px: float, pz: float, ax: float, az: float, bx: float, bz: float, cx: float, cz: float) -> bool:
    d1 = (px - bx) * (az - bz) - (ax - bx) * (pz - bz)
    d2 = (px - cx) * (bz - cz) - (bx - cx) * (pz - cz)
    d3 = (px - ax) * (cz - az) - (cx - ax) * (pz - az)
    has_neg = (d1 < -1e-6) or (d2 < -1e-6) or (d3 < -1e-6)
    has_pos = (d1 > 1e-6) or (d2 > 1e-6) or (d3 > 1e-6)
    return not (has_neg and has_pos)


def triangulate_polygon_xz(pts: List[Tuple[float, float]]) -> List[Tuple[int, int, int]]:
    """Ear-clipping triangulation returning triangles oriented CCW when viewed from +Y up.
    Note: In (X right, Z down), CCW from +Y up corresponds to NEGATIVE 2D area (x1*z2 - x2*z1 < 0)."""
    n = len(pts)
    if n < 3:
        return []
    if n == 3:
        area = _ring_signed_area_xz(pts)
        return [(0, 1, 2)] if area < 0 else [(0, 2, 1)]

    # Ensure polygon vertex index order has negative signed area (CCW viewed from +Y)
    order = list(range(n))
    if _ring_signed_area_xz(pts) > 0:
        order.reverse()

    tris: List[Tuple[int, int, int]] = []
    guard = 0
    max_guard = n * n + 16
    while len(order) > 3 and guard < max_guard:
        guard += 1
        clipped = False
        m = len(order)
        for i in range(m):
            ia = order[(i - 1) % m]
            ib = order[i]
            ic = order[(i + 1) % m]
            ax, az = pts[ia]
            bx, bz = pts[ib]
            cx, cz = pts[ic]
            cross = (bx - ax) * (cz - az) - (bz - az) * (cx - ax)
            # With negative area winding, convex ear satisfies cross < 0
            if cross >= -1e-6:
                continue
            inside = False
            for j in range(m):
                ip = order[j]
                if ip in (ia, ib, ic):
                    continue
                px, pz = pts[ip]
                if _pt_in_tri(px, pz, ax, az, bx, bz, cx, cz):
                    inside = True
                    break
            if not inside:
                tris.append((ia, ib, ic))
                order.pop(i)
                clipped = True
                break
        if not clipped:
            # Fallback fan for degenerate self-touching OSM rings
            for i in range(1, len(order) - 1):
                tris.append((order[0], order[i], order[i + 1]))
            return tris

    if len(order) == 3:
        tris.append((order[0], order[1], order[2]))
    return tris


def _bbox_overlaps(coords_iter: Iterable[Tuple[float, float]], bounds: List[float]) -> bool:
    w, s, e, n = bounds
    for lon, lat in coords_iter:
        if w <= lon <= e and s <= lat <= n:
            return True
    return False


def _ground_at_lonlat(dem: RasterGrid, ground_arr: np.ndarray, lon: float, lat: float) -> float:
    w, s, e, n = dem.sample_bounds if dem.has_sample_bounds else dem.bounds
    if lon < w or lon > e or lat < s or lat > n:
        return 6.0
    if dem.has_sample_bounds:
        fx = max(0.0, min(dem.w - 1.001, (lon - w) / (e - w) * dem.w - 0.5))
        fy = max(0.0, min(dem.h - 1.001, (n - lat) / (n - s) * dem.h - 0.5))
    else:
        fx = max(0.0, min(dem.w - 1.001, (lon - w) / (e - w) * (dem.w - 1)))
        fy = max(0.0, min(dem.h - 1.001, (n - lat) / (n - s) * (dem.h - 1)))
    i0, j0 = int(fx), int(fy)
    tx, ty = fx - i0, fy - j0
    v00 = float(ground_arr[j0, i0])
    v10 = float(ground_arr[j0, i0 + 1])
    v01 = float(ground_arr[j0 + 1, i0])
    v11 = float(ground_arr[j0 + 1, i0 + 1])
    return (1 - ty) * ((1 - tx) * v00 + tx * v10) + ty * ((1 - tx) * v01 + tx * v11)


def _iter_polygons(geom: dict):
    gtype = geom.get("type")
    if gtype == "Polygon":
        yield geom["coordinates"]
    elif gtype == "MultiPolygon":
        for poly in geom["coordinates"]:
            yield poly


def _iter_lines(geom: dict):
    gtype = geom.get("type")
    if gtype == "LineString":
        yield geom["coordinates"]
    elif gtype == "MultiLineString":
        for ln in geom["coordinates"]:
            yield ln


# ---------------------------------------------------------------------------
# Water Builder (Qiantang River, Xianghu Lake, Canals)
# ---------------------------------------------------------------------------

def build_water_glb(
    out_path: Path,
    water_features: list,
    channel_features: list,
    dem: RasterGrid,
    ground_arr: np.ndarray,
    lc: Optional[RasterGrid],
    enu: LocalENU,
    bounds: List[float],
    landmarks_reg_path: Optional[Path] = None,
    water_elev_arr: Optional[np.ndarray] = None,
) -> Dict[str, int]:
    if water_elev_arr is None:
        water_elev_arr = compute_water_elevation_field(dem, lc)
    water = MeshBuilder(
        "water_surface",
        base_color=(0.07, 0.34, 0.52, 0.94),
        metallic=0.35,
        roughness=0.14,
        emissive=(0.02, 0.08, 0.14),
        double_sided=True,
        alpha_mode="BLEND",
    )

    _, cutout_circles = load_landmark_cutouts(landmarks_reg_path, enu, bounds) if landmarks_reg_path else (set(), [])
    w, s, e, n = bounds
    poly_count = 0

    for feat in water_features:
        geom = feat.get("geometry")
        if not geom:
            continue
        for poly in _iter_polygons(geom):
            outer = poly[0]
            if len(outer) < 4:
                continue
            if not _bbox_overlaps(((c[0], c[1]) for c in outer), bounds):
                continue
            clipped = [
                (max(w, min(e, float(c[0]))), max(s, min(n, float(c[1]))))
                for c in outer
            ]
            if len(clipped) > 180 and abs(max(c[0] for c in clipped) - min(c[0] for c in clipped)) > 0.018:
                continue
            pts_xz = _clean_ring(clipped, enu, min_dist=5.0)
            if len(pts_xz) < 3:
                continue
            if abs(_ring_signed_area_xz(pts_xz)) < 90.0:
                continue
            if any(
                any(math.hypot(px - lx, pz - lz) <= lr * 1.12 for (px, pz) in pts_xz)
                for (lx, lz, lr) in cutout_circles
            ):
                continue
            if len(pts_xz) > 140:
                step = max(1, len(pts_xz) // 120)
                pts_xz = pts_xz[::step]
            tris = triangulate_polygon_xz(pts_xz)
            if not tris:
                continue

            span_m = max(
                max(p[0] for p in pts_xz) - min(p[0] for p in pts_xz),
                max(p[1] for p in pts_xz) - min(p[1] for p in pts_xz),
            )
            if span_m < 650.0:
                sample_we = [
                    max(
                        _ground_at_lonlat(dem, water_elev_arr, enu.lon0 + x / enu.m_per_lon, enu.lat0 - z / enu.m_per_lat),
                        _ground_at_lonlat(dem, ground_arr, enu.lon0 + x / enu.m_per_lon, enu.lat0 - z / enu.m_per_lat) + 0.14,
                    )
                    for (x, z) in pts_xz[:: max(1, len(pts_xz) // 12)]
                ]
                basin_y = float(np.percentile(sample_we, 25))
                verts = np.array([[x, basin_y, z] for (x, z) in pts_xz], dtype=np.float32)
            else:
                v_list = []
                for (x, z) in pts_xz:
                    vlon = enu.lon0 + x / enu.m_per_lon
                    vlat = enu.lat0 - z / enu.m_per_lat
                    wy_v = max(
                        _ground_at_lonlat(dem, water_elev_arr, vlon, vlat),
                        _ground_at_lonlat(dem, ground_arr, vlon, vlat) + 0.14,
                    )
                    v_list.append([x, wy_v, z])
                verts = np.array(v_list, dtype=np.float32)

            nor = np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), (len(pts_xz), 1))
            uv = np.array([[x * 0.012, z * 0.012] for (x, z) in pts_xz], dtype=np.float32)
            idx = np.array(tris, dtype=np.uint32).reshape(-1)
            water.add_mesh(verts, idx, nor=nor, uv=uv)
            poly_count += 1

    chan_count = 0
    for feat in channel_features:
        props = feat.get("properties") or {}
        if _is_tunnel_way(props):
            continue
        ww_type = str(props.get("waterway") or "canal").lower()
        if ww_type not in ("river", "canal"):
            continue
        half_w = 7.5 if ww_type == "river" else 4.5
        geom = feat.get("geometry")
        if not geom:
            continue
        for line in _iter_lines(geom):
            if len(line) < 2 or not _bbox_overlaps(((c[0], c[1]) for c in line), bounds):
                continue
            pts_c = []
            for a, b in zip(line[:-1], line[1:]):
                x0, z0 = enu.to_xz(float(a[0]), float(a[1]))
                x1, z1 = enu.to_xz(float(b[0]), float(b[1]))
                steps = max(1, math.ceil(math.hypot(x1 - x0, z1 - z0) / 56.0))
                for k in range(steps):
                    t = k / steps
                    pts_c.append((float(a[0]) + t * (float(b[0]) - float(a[0])), float(a[1]) + t * (float(b[1]) - float(a[1]))))
            pts_c.append((float(line[-1][0]), float(line[-1][1])))
            ribbon_xyz = []
            for lon_p, lat_p in pts_c:
                if not (w <= lon_p <= e and s <= lat_p <= n):
                    continue
                if lc is not None and lc.sample_nearest(lon_p, lat_p, 0) == 80:
                    if len(ribbon_xyz) >= 2 and chan_count < 480:
                        for qi in range(len(ribbon_xyz) - 1):
                            ax, ay, az = ribbon_xyz[qi]
                            bx, by, bz = ribbon_xyz[qi + 1]
                            seg = math.hypot(bx - ax, bz - az)
                            if seg >= 2.0:
                                nx, nz = -(bz - az) / seg * half_w, (bx - ax) / seg * half_w
                                water.add_quad((ax + nx, ay, az + nz), (bx + nx, by, bz + nz), (bx - nx, by, bz - nz), (ax - nx, ay, az - nz), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0))
                        chan_count += 1
                    ribbon_xyz = []
                    continue
                px, pz = enu.to_xz(lon_p, lat_p)
                gy = _ground_at_lonlat(dem, ground_arr, lon_p, lat_p)
                wy_c = max(_ground_at_lonlat(dem, water_elev_arr, lon_p, lat_p), gy + 0.14)
                if not ribbon_xyz or math.hypot(px - ribbon_xyz[-1][0], pz - ribbon_xyz[-1][2]) >= 8.0:
                    ribbon_xyz.append((px, wy_c, pz))
            if len(ribbon_xyz) >= 2 and chan_count < 480:
                for qi in range(len(ribbon_xyz) - 1):
                    ax, ay, az = ribbon_xyz[qi]
                    bx, by, bz = ribbon_xyz[qi + 1]
                    seg = math.hypot(bx - ax, bz - az)
                    if seg >= 2.0:
                        nx, nz = -(bz - az) / seg * half_w, (bx - ax) / seg * half_w
                        water.add_quad((ax + nx, ay, az + nz), (bx + nx, by, bz + nz), (bx - nx, by, bz - nz), (ax - nx, ay, az - nz), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0))
                chan_count += 1

    # Continuous Hydraulic-Gradient Open-Water Surface strictly over mapped permanent water (NEVER floods dry plains!)
    w_lons, w_lats, w_heights, w_stage, _, w_mask, _, _ = _eval_extended_terrain_grid(
        dem, ground_arr, lc, core_cols=176, core_rows=162, skirt_rings=14, water_elev_arr=water_elev_arr
    )
    wc = len(w_lons)
    wr = len(w_lats)
    w_xs = ((w_lons - enu.lon0) * enu.m_per_lon).astype(np.float32)
    w_zs = (-(w_lats - enu.lat0) * enu.m_per_lat).astype(np.float32)
    WXX, WZZ = np.meshgrid(w_xs, w_zs)

    cell_water_max = np.maximum(
        np.maximum(w_mask[:-1, :-1], w_mask[:-1, 1:]),
        np.maximum(w_mask[1:, :-1], w_mask[1:, 1:]),
    )
    cell_carved = (
        (w_heights[:-1, :-1] < w_stage[:-1, :-1] + 0.58)
        | (w_heights[:-1, 1:] < w_stage[:-1, 1:] + 0.58)
        | (w_heights[1:, :-1] < w_stage[1:, :-1] + 0.58)
        | (w_heights[1:, 1:] < w_stage[1:, 1:] + 0.58)
    )
    active_cells = np.argwhere((cell_water_max > 0.20) & cell_carved)
    lc_quads = int(len(active_cells))
    if lc_quads > 0:
        w_pos = np.stack([WXX, w_stage.astype(np.float32), WZZ], axis=-1).reshape(-1, 3)
        w_nor = np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), (wr * wc, 1))
        w_uv = np.stack([WXX * 0.012, WZZ * 0.012], axis=-1).reshape(-1, 2)
        rr = active_cells[:, 0].astype(np.uint32)
        cc = active_cells[:, 1].astype(np.uint32)
        v00 = rr * wc + cc
        v10 = v00 + 1
        v01 = v00 + wc
        v11 = v01 + 1
        w_idx = np.stack([v00, v01, v11, v00, v11, v10], axis=-1).reshape(-1).astype(np.uint32)
        used, inv = np.unique(w_idx, return_inverse=True)
        water.add_mesh(w_pos[used], inv.astype(np.uint32), nor=w_nor[used], uv=w_uv[used])

    print(f"  water polygons={poly_count}, channels={chan_count}, sloped open-water cells={lc_quads}")
    return write_glb(out_path, [water], scene_name="TopographicWater")


def _sample_road_points(
    line: list,
    y_offset: float,
    dem: RasterGrid,
    ground_arr: np.ndarray,
    enu: LocalENU,
    bounds: List[float],
    lift_bridge: bool = False,
    deck_height: Optional[float | dict] = None,
    water_level: float = 0.0,
    subdiv_m: float = 34.0,
    min_spacing_m: float = 3.0,
) -> list:
    w, s, e, n = bounds
    pts = []
    deck_profile = None
    if isinstance(deck_height, dict) and deck_height.get("samples"):
        deck_profile = np.asarray(sorted(
            (float(sample["lat"]), float(sample["altM"])) for sample in deck_height["samples"]
        ))
        if len(deck_profile) < 2 or not np.all(np.isfinite(deck_profile)) or np.any(np.diff(deck_profile[:, 0]) <= 0):
            raise ValueError("Bridge deck profile requires at least two finite, distinct latitude samples")
    step_target = 14.0 if dem.has_sample_bounds else subdiv_m
    samples = []
    for a, b in zip(line[:-1], line[1:]):
        x0, z0 = enu.to_xz(float(a[0]), float(a[1]))
        x1, z1 = enu.to_xz(float(b[0]), float(b[1]))
        steps = max(1, math.ceil(math.hypot(x1 - x0, z1 - z0) / step_target))
        for k in range(steps):
            t = k / steps
            samples.append((float(a[0]) + t * (float(b[0]) - float(a[0])), float(a[1]) + t * (float(b[1]) - float(a[1]))))
    samples.append(line[-1])
    for c in samples:
        lon, lat = float(c[0]), float(c[1])
        if lon < w - 0.002 or lon > e + 0.002 or lat < s - 0.002 or lat > n + 0.002:
            continue
        lon_c = max(w, min(e, lon))
        lat_c = max(s, min(n, lat))
        x, z = enu.to_xz(lon_c, lat_c)
        gy = _ground_at_lonlat(dem, ground_arr, lon_c, lat_c)
        y = max(gy + y_offset, 11.5 if lift_bridge else gy + y_offset)
        if dem.has_sample_bounds and lift_bridge and deck_height is None:
            y = max(gy + y_offset, water_level + 6.0)
        if deck_profile is not None:
            y = float(np.interp(lat_c, deck_profile[:, 0], deck_profile[:, 1]))
        elif isinstance(deck_height, dict):
            start, end = deck_height["start"], deck_height["end"]
            ax, az = enu.to_xz(*start[:2])
            bx, bz = enu.to_xz(*end[:2])
            dx, dz = bx - ax, bz - az
            length_sq = dx * dx + dz * dz
            fraction = max(0, min(1, ((x - ax) * dx + (z - az) * dz) / max(length_sq, 0.01)))
            y = start[2] + (end[2] - start[2]) * fraction
        elif deck_height is not None:
            y = deck_height
        if not pts or math.hypot(x - pts[-1][0], z - pts[-1][2]) >= min_spacing_m:
            pts.append((x, y, z))
    if len(pts) < 2:
        return []
    if dem.has_sample_bounds and lift_bridge and deck_height is None:
        distances = [0.0]
        for a, b in zip(pts[:-1], pts[1:]):
            distances.append(distances[-1] + math.hypot(b[0] - a[0], b[2] - a[2]))
        if distances[-1] > 0:
            start_h, end_h = pts[0][1], pts[-1][1]
            pts = [(x, max(water_level + 6.0, start_h + (end_h - start_h) * d / distances[-1]), z)
                   for (x, _, z), d in zip(pts, distances)]

    return pts


def _add_ribbon(
    mb: MeshBuilder,
    line: list,
    half_width: float,
    y_offset: float,
    dem: RasterGrid,
    ground_arr: np.ndarray,
    enu: LocalENU,
    bounds: List[float],
    lift_bridge: bool = False,
    color=None,
    uv_scale: float = 0.05,
    deck_height: Optional[float | dict] = None,
    water_level: float = 0.0,
    water_elev_arr: Optional[np.ndarray] = None,
    subdiv_m: float = 34.0,
    min_spacing_m: float = 3.0,
) -> None:
    pts = _sample_road_points(
        line, y_offset, dem, ground_arr, enu, bounds, lift_bridge, deck_height, water_level,
        subdiv_m=subdiv_m, min_spacing_m=min_spacing_m,
    )
    if len(pts) < 2:
        return

    # Emit shared-vertex continuous ribbon strips (50% fewer vertices than per-segment quads!)
    runs: List[List[Tuple[float, float, float]]] = []
    cur_run: List[Tuple[float, float, float]] = [pts[0]]
    for i in range(len(pts) - 1):
        x0, y0, z0 = pts[i]
        x1, y1, z1 = pts[i + 1]
        seg = math.hypot(x1 - x0, z1 - z0)
        if seg < 0.5:
            continue
        skip_seg = False
        if not dem.has_sample_bounds and not lift_bridge:
            m_lon = enu.lon0 + ((x0 + x1) * 0.5) / enu.m_per_lon
            m_lat = enu.lat0 - ((z0 + z1) * 0.5) / enu.m_per_lat
            gy_mid = _ground_at_lonlat(dem, ground_arr, m_lon, m_lat)
            wy_mid = _ground_at_lonlat(dem, water_elev_arr, m_lon, m_lat) if water_elev_arr is not None else 4.15
            if gy_mid < wy_mid + 0.12 or seg > 450.0:
                skip_seg = True
        if skip_seg:
            if len(cur_run) >= 2:
                runs.append(cur_run)
            cur_run = [pts[i + 1]]
        else:
            cur_run.append(pts[i + 1])
    if len(cur_run) >= 2:
        runs.append(cur_run)

    c_rgb = (1.0, 1.0, 1.0) if color is None else color[:3]
    for run in runs:
        m_pts = len(run)
        v_arr = np.empty((m_pts * 2, 3), dtype=np.float32)
        uv_arr = np.empty((m_pts * 2, 2), dtype=np.float32)
        dist_acc = 0.0
        for k in range(m_pts):
            xk, yk, zk = run[k]
            if k == 0:
                dx, dz = run[1][0] - xk, run[1][2] - zk
            elif k == m_pts - 1:
                dx, dz = xk - run[k - 1][0], zk - run[k - 1][2]
            else:
                dx, dz = run[k + 1][0] - run[k - 1][0], run[k + 1][2] - run[k - 1][2]
            dl = max(1e-4, math.hypot(dx, dz))
            nx, nz = -dz / dl * half_width, dx / dl * half_width
            if k > 0:
                dist_acc += math.hypot(xk - run[k - 1][0], zk - run[k - 1][2])
            v_arr[2 * k] = (xk + nx, yk, zk + nz)      # Right
            v_arr[2 * k + 1] = (xk - nx, yk, zk - nz)  # Left
            uv_v = dist_acc * uv_scale
            uv_arr[2 * k] = (1.0, uv_v)
            uv_arr[2 * k + 1] = (0.0, uv_v)
        k_idx = np.arange(m_pts - 1, dtype=np.uint32)
        r0 = 2 * k_idx
        l0 = r0 + 1
        r1 = r0 + 2
        l1 = r0 + 3
        tri_idx = np.stack([r0, r1, l1, r0, l1, l0], axis=-1).reshape(-1)
        # On a sufficiently tight bend a wide ribbon can fold one of the
        # two corner facets back across its centreline. Keep its original
        # vertices and UVs, but orient the facet toward the sky. This avoids
        # back-face culling holes while preserving the mapped road alignment.
        faces = tri_idx.reshape(-1, 3)
        vertices = v_arr[faces]
        face_normals = np.cross(vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0])
        inverted = face_normals[:, 1] < 0
        faces[inverted] = faces[inverted][:, [0, 2, 1]]
        valid = np.linalg.norm(face_normals, axis=1) >= 1e-7
        tri_idx = faces[valid].reshape(-1)
        nor_arr = np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), (m_pts * 2, 1))
        col_arr = np.tile(np.array([c_rgb], dtype=np.float32), (m_pts * 2, 1)) if mb.use_vertex_color else None
        mb.add_mesh(v_arr, tri_idx, nor=nor_arr, uv=uv_arr, col=col_arr)


# ---------------------------------------------------------------------------
# Road & Airfield Runway Network Builder
# ---------------------------------------------------------------------------

ROAD_STYLES = {
    "runway": (25.0, 0.36, (0.96, 0.98, 1.0)),
    "taxiway": (11.5, 0.30, (0.88, 0.91, 0.95)),
    "motorway": (10.5, 0.62, (1.0, 0.96, 0.90)),
    "motorway_link": (6.2, 0.56, (0.98, 0.95, 0.88)),
    "trunk": (9.2, 0.52, (0.98, 0.96, 0.92)),
    "trunk_link": (5.5, 0.48, (0.95, 0.94, 0.90)),
    "primary": (7.8, 0.42, (0.95, 0.97, 1.0)),
    "primary_link": (4.8, 0.38, (0.92, 0.95, 0.98)),
    "secondary": (5.8, 0.34, (0.90, 0.93, 0.96)),
    "tertiary": (4.2, 0.28, (0.86, 0.89, 0.92)),
    "secondary_link": (4.0, 0.31, (0.86, 0.89, 0.92)),
    "tertiary_link": (3.6, 0.27, (0.86, 0.89, 0.92)),
    "unclassified": (3.5, 0.24, (0.84, 0.87, 0.90)),
    "residential": (3.2, 0.22, (0.82, 0.85, 0.88)),
    "living_street": (2.6, 0.20, (0.82, 0.85, 0.88)),
    "service": (2.1, 0.18, (0.80, 0.83, 0.86)),
}


def _is_tunnel_way(props: dict) -> bool:
    tun = str(props.get("tunnel") or "").strip().lower()
    if tun in ("yes", "true", "building_passage", "culvert", "avalanche_protector"):
        return True
    if str(props.get("covered") or "").strip().lower() == "yes":
        return True
    layer = str(props.get("layer") or "0").strip()
    return layer.startswith("-")


def _bridge_way(props: dict, continuous_grid: bool) -> bool:
    if str(props.get("bridge") or "").lower() in ("yes", "viaduct", "true"):
        return True
    layer = str(props.get("layer", "0"))
    return layer in ("1", "2") or (continuous_grid and layer.isdigit() and int(layer) > 0)


def _road_deck(props: dict, region_cfg: Optional[dict]) -> Optional[float | dict]:
    decks = (region_cfg or {}).get("roadDecks", {})
    deck = decks.get(str(props.get("osm_id"))) or decks.get(props.get("name", ""))
    if not deck or not deck.get("source"):
        return None
    if deck.get("samples") or ("start" in deck and "end" in deck):
        return deck
    return float(deck["altM"])


def build_roads_glb(
    out_path: Path,
    road_features: list,
    dem: RasterGrid,
    ground_arr: np.ndarray,
    enu: LocalENU,
    bounds: List[float],
    region_cfg: Optional[dict] = None,
    water_elev_arr: Optional[np.ndarray] = None,
) -> Dict[str, int]:
    highways = MeshBuilder(
        "roads_arterial",
        material_id="mat_asphalt_road_lanes",
        base_color=(1.0, 0.97, 0.92, 1.0),
        double_sided=False,
        use_vertex_color=True,
    )
    streets = MeshBuilder(
        "roads_urban",
        material_id="mat_asphalt_road_lanes",
        base_color=(0.90, 0.93, 0.97, 1.0),
        double_sided=False,
        use_vertex_color=True,
    )

    surface_profiles = (region_cfg or {}).get("roadSurfaceProfiles", {})
    brick_builder = None
    unmarked_builder = None
    if any(p.get("type") == "sf-lombard-brick" and p.get("source")
           for p in surface_profiles.values()):
        from sf_lombard_road import make_brick_builder, add_surface as add_brick_surface
        brick_builder = make_brick_builder()
    if any(p.get("type") == "sf-lombard-concrete" and p.get("source") for p in surface_profiles.values()):
        unmarked_builder = MeshBuilder("sf_lombard_unmarked_paving",
                                       base_color=(.24,.23,.21,1), metallic=.015, roughness=.86)

    span_lon_km = (bounds[2] - bounds[0]) * 96.0
    is_wide_district = span_lon_km > 22.0
    subdiv_m = 82.0 if is_wide_district else 34.0
    cbd_boxes = (region_cfg or {}).get("cbdBoxes") or []

    kept = 0
    for feat in road_features:
        props = feat.get("properties") or {}
        hw = str(props.get("highway") or props.get("aeroway") or "")
        if hw not in ROAD_STYLES or _is_tunnel_way(props):
            continue
        if is_wide_district and hw in ("service", "living_street", "unclassified", "residential"):
            if hw in ("service", "living_street"):
                continue
            if not props.get("name"):
                geom_chk = feat.get("geometry") or {}
                c0 = next(iter(_iter_lines(geom_chk)), None)
                if c0:
                    lo0, la0 = float(c0[0][0]), float(c0[0][1])
                    if not any(bx[0] <= lo0 <= bx[2] and bx[1] <= la0 <= bx[3] for bx in cbd_boxes):
                        continue
        geom = feat.get("geometry")
        if not geom:
            continue
        half_w, y_off, col = ROAD_STYLES[hw]
        is_bridge = _bridge_way(props, dem.has_sample_bounds)
        deck_height = _road_deck(props, region_cfg)
        if hw not in ("runway", "taxiway"):
            if str(props.get("lanes", "")).isdigit():
                half_w = min(12.0, max(1.9, 1.65 * int(props["lanes"]) + 0.3))
            elif props.get("oneway") == "yes":
                half_w *= 0.72
        target = highways if hw in ("runway", "taxiway", "motorway", "motorway_link", "trunk", "trunk_link", "primary") else streets
        for line in _iter_lines(geom):
            if len(line) < 2:
                continue
            if not _bbox_overlaps(((c[0], c[1]) for c in line), bounds):
                continue
            surface = surface_profiles.get(str(props.get("osm_id")))
            if (brick_builder is not None and surface and surface.get("type") == "sf-lombard-brick"
                    and add_brick_surface(brick_builder, line, enu, surface)):
                kept += 1
                continue
            if unmarked_builder is not None and surface and surface.get("type") == "sf-lombard-concrete":
                _add_ribbon(unmarked_builder, line, max(1.0,min(3.0,float(surface["widthM"])/2)),
                            .065, dem, ground_arr, enu, bounds, color=(.24,.23,.21))
                kept += 1
                continue
            min_sp = (26.0 if hw in ("residential", "unclassified", "tertiary", "tertiary_link") else 16.0) if is_wide_district else 3.5
            _add_ribbon(
                target,
                line,
                half_w,
                y_off + (4.2 if is_bridge else 0.0),
                dem,
                ground_arr,
                enu,
                bounds,
                lift_bridge=is_bridge,
                color=col,
                deck_height=deck_height,
                water_level=(region_cfg or {}).get("waterLevelM", 0.0),
                water_elev_arr=water_elev_arr,
                subdiv_m=subdiv_m,
                min_spacing_m=min_sp,
            )
            kept += 1

    print(f"  road ribbons={kept}")
    builders = [highways, streets]
    if unmarked_builder is not None and unmarked_builder.vertex_count:
        builders.append(unmarked_builder)
    if brick_builder is not None and brick_builder.vertex_count:
        builders.append(brick_builder)
    return write_glb(out_path, builders, scene_name="Roads")


# ---------------------------------------------------------------------------
# Buildings Builder: Low (LOD1) & Mid (LOD2 with Cutouts + Procedural Details)
# ---------------------------------------------------------------------------

def _parse_height(props: dict) -> Optional[float]:
    raw = str(props.get("height") or "").strip().lower()
    m = re.match(r"^([\d.]+)\s*(m|metres?|meters?|ft|feet)?$", raw)
    if m:
        v = float(m.group(1))
        if v > 0:
            return min(1000.0, v * (0.3048 if m.group(2) and "f" in m.group(2) else 1.0))
    lv = props.get("building:levels")
    if lv is not None:
        try:
            lv_f = float(str(lv).strip())
            if lv_f > 0:
                btype = str(props.get("building") or "").lower()
                floor_h = 3.8 if btype in ("commercial", "office", "retail", "hotel") else 3.2
                return min(1000.0, lv_f * floor_h)
        except ValueError:
            pass
    return None


def _det_hash01(key: str) -> float:
    h = int.from_bytes(hashlib.blake2b(key.encode("utf-8"), digest_size=4).digest(), "little")
    return (h % 10000) / 10000.0


def _infer_building_height(
    props: dict,
    osm_id: str,
    lon_c: float,
    lat_c: float,
    area_m2: float,
    dem: RasterGrid,
    ground_arr: np.ndarray,
) -> Tuple[float, str]:
    explicit = _parse_height(props)
    if explicit is not None:
        return max(4.0, explicit), "osm"

    # DSM local residual height (DSM - estimated bare earth)
    dsm_y = dem.sample(lon_c, lat_c, 8.0)
    gnd_y = _ground_at_lonlat(dem, ground_arr, lon_c, lat_c)
    dsm_delta = max(0.0, dsm_y - gnd_y)

    btype = str(props.get("building") or "yes").lower()
    r = _det_hash01(osm_id)

    if dsm_delta >= 7.5:
        # Blend DSM delta with clean floor quantization
        est = min(145.0, round(dsm_delta / 3.2) * 3.2)
        return max(7.0, est), "dsm"

    # Typology + footprint-area realistic Xiaoshan urban prior
    if btype in ("apartments", "residential"):
        if area_m2 >= 750:
            return round(32.0 + r * 42.0, 1), "typology"
        return round(18.0 + r * 24.0, 1), "typology"
    if btype in ("commercial", "office", "hotel"):
        return round(24.0 + r * 54.0, 1), "typology"
    if btype in ("retail", "mall", "supermarket"):
        return round(14.0 + r * 14.0, 1), "typology"
    if btype in ("school", "university", "hospital", "public", "civic"):
        return round(16.0 + r * 16.0, 1), "typology"
    if btype in ("industrial", "warehouse", "manufacture", "transportation", "train_station"):
        return round(10.0 + r * 9.0, 1), "typology"
    if btype in ("house", "detached", "villa", "greenhouse", "shed", "garage"):
        return round(6.5 + r * 4.5, 1), "typology"

    # Generic 'yes': correlate gently with footprint size and distance to urban core
    if area_m2 >= 1600:
        return round(22.0 + r * 32.0, 1), "typology"
    if area_m2 >= 480:
        return round(15.0 + r * 26.0, 1), "typology"
    return round(9.5 + r * 14.5, 1), "typology"


def _building_palette(btype: str, height_m: float, r: float) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """Return (facade_rgb, roof_rgb) for refined modern architectural rendering."""
    if height_m >= 75.0:
        # High-rise glass curtain tower
        return (0.48 + 0.12 * r, 0.64 + 0.12 * r, 0.80 + 0.10 * r), (0.32, 0.39, 0.48)
    if btype in ("commercial", "office", "hotel") or height_m >= 42.0:
        return (0.56 + 0.12 * r, 0.66 + 0.10 * r, 0.76 + 0.08 * r), (0.36, 0.41, 0.48)
    if btype in ("apartments", "residential"):
        warm = 0.66 + 0.14 * r
        return (warm, warm - 0.03, warm - 0.06), (0.42, 0.44, 0.48)
    if btype in ("industrial", "warehouse", "transportation", "train_station"):
        return (0.56, 0.60, 0.65), (0.38, 0.45, 0.54)
    if btype in ("school", "university", "hospital"):
        return (0.76, 0.68, 0.60), (0.48, 0.38, 0.34)
    if btype in ("house", "detached", "villa"):
        return (0.78, 0.74, 0.68), (0.46, 0.32, 0.28)
    v = 0.62 + 0.14 * r
    return (v, v + 0.02, v + 0.05), (0.40, 0.43, 0.47)


def _scale_ring(pts: List[Tuple[float, float]], factor: float) -> List[Tuple[float, float]]:
    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[1] for p in pts) / len(pts)
    return [(cx + (x - cx) * factor, cz + (z - cz) * factor) for (x, z) in pts]


def _extrude_prism(
    facade_mb: MeshBuilder,
    roof_mb: MeshBuilder,
    pts_xz: List[Tuple[float, float]],
    tris: List[Tuple[int, int, int]],
    y0: float,
    y1: float,
    facade_col: Optional[Tuple[float, float, float]] = None,
    roof_col: Optional[Tuple[float, float, float]] = None,
    u_meters: float = 16.0,
    v_meters: float = 16.0,
    add_parapet_m: float = 0.0,
    parapet_mb: Optional[MeshBuilder] = None,
) -> None:
    """Extrude a polygon ring (CCW from +Y up) with exact physical-meter Trim-Sheet UVs
    and optional 3D raised rooftop parapet wall (5th facade open-world detail!)."""
    n = len(pts_xz)
    u_acc = 0.0
    h = max(0.5, y1 - y0)
    v_span = h / max(0.5, v_meters)

    for i in range(n):
        j = (i + 1) % n
        x0, z0 = pts_xz[i]
        x1, z1 = pts_xz[j]
        seg = math.hypot(x1 - x0, z1 - z0)
        if seg < 0.2:
            continue
        u0 = u_acc / max(0.5, u_meters)
        u1 = (u_acc + seg) / max(0.5, u_meters)
        # Outward-facing CCW exterior wall quad (pts_xz is CCW from +Y up -> signed_a < 0)
        # V=0 at top roofline, V=v_span at bottom so floor slabs align cleanly to roofline!
        facade_mb.add_quad(
            (x0, y0, z0),
            (x1, y0, z1),
            (x1, y1, z1),
            (x0, y1, z0),
            (u0, v_span),
            (u1, v_span),
            (u1, 0.0),
            (u0, 0.0),
            color=facade_col,
        )
        u_acc += seg

    if add_parapet_m > 0.05 and n <= 16 and len(pts_xz) >= 3:
        # Recessed roof deck + raised perimeter parapet rim (true 3D rooftop depth!)
        pmb = parapet_mb or roof_mb
        inner_pts = _scale_ring(pts_xz, 0.92)
        y_top = y1 + add_parapet_m
        for i in range(n):
            j = (i + 1) % n
            ox0, oz0 = pts_xz[i]
            ox1, oz1 = pts_xz[j]
            ix0, iz0 = inner_pts[i]
            ix1, iz1 = inner_pts[j]
            # Outer parapet extension (outward normal)
            pmb.add_quad((ox0, y1, oz0), (ox1, y1, oz1), (ox1, y_top, oz1), (ox0, y_top, oz0), color=roof_col)
            # Top parapet coping rim (+Y upward normal)
            pmb.add_quad((ox0, y_top, oz0), (ox1, y_top, oz1), (ix1, y_top, iz1), (ix0, y_top, iz0), color=roof_col)
            # Inner parapet drop down to roof membrane (inward normal toward roof courtyard)
            pmb.add_quad((ix1, y1, iz1), (ix0, y1, iz0), (ix0, y_top, iz0), (ix1, y_top, iz1), color=roof_col)
        verts = np.array([[x, y1, z] for (x, z) in inner_pts], dtype=np.float32)
        nor = np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), (n, 1))
        uv = np.array([[x / 6.0, z / 6.0] for (x, z) in inner_pts], dtype=np.float32)
        roof_mb.add_mesh(verts, np.array(tris, dtype=np.uint32).reshape(-1), nor=nor, uv=uv, col=roof_col)
    else:
        verts = np.array([[x, y1, z] for (x, z) in pts_xz], dtype=np.float32)
        nor = np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), (n, 1))
        uv = np.array([[x / 6.0, z / 6.0] for (x, z) in pts_xz], dtype=np.float32)
        roof_mb.add_mesh(verts, np.array(tris, dtype=np.uint32).reshape(-1), nor=nor, uv=uv, col=roof_col)


def _add_hip_roof(
    roof_mb: MeshBuilder,
    pts_xz: List[Tuple[float, float]],
    y_eave: float,
    ridge_h: float,
    roof_col: Tuple[float, float, float],
) -> None:
    cx = sum(p[0] for p in pts_xz) / len(pts_xz)
    cz = sum(p[1] for p in pts_xz) / len(pts_xz)
    apex = np.array([cx, y_eave + ridge_h, cz], dtype=np.float32)
    n = len(pts_xz)
    for i in range(n):
        j = (i + 1) % n
        v = np.array(
            [
                [pts_xz[i][0], y_eave, pts_xz[i][1]],
                [pts_xz[j][0], y_eave, pts_xz[j][1]],
                apex,
            ],
            dtype=np.float32,
        )
        e1 = v[1] - v[0]
        e2 = v[2] - v[0]
        nr = np.cross(e1, e2)
        ln = float(np.linalg.norm(nr))
        if ln < 1e-6:
            continue
        nr = (nr / ln).astype(np.float32)
        nor = np.broadcast_to(nr, (3, 3)).copy()
        col = np.broadcast_to(np.array(roof_col, dtype=np.float32), (3, 3)).copy()
        roof_mb.add_mesh(v, np.array([0, 1, 2], dtype=np.uint32), nor=nor, col=col)


def load_landmark_cutouts(
    landmarks_reg_path: Path,
    enu: LocalENU,
    bounds: Optional[List[float]] = None,
) -> Tuple[set, List[Tuple[float, float, float]]]:
    replaced_ids: set = set()
    circles: List[Tuple[float, float, float]] = []
    reg_paths: List[Path] = []
    if landmarks_reg_path.exists():
        reg_paths.append(landmarks_reg_path)
    # Also honor sibling district registries in multi-district cities so border icons (e.g. Big Lotus) never get duplicate LoD2 shells!
    city_dir = landmarks_reg_path.parent.parent.parent
    if city_dir.is_dir():
        for sib in sorted(city_dir.glob("*/landmarks/registry.json")):
            if sib.resolve() != landmarks_reg_path.resolve():
                reg_paths.append(sib)
    for rp in reg_paths:
        is_self = rp.resolve() == landmarks_reg_path.resolve()
        data = json.loads(rp.read_text(encoding="utf-8"))
        for lm in data.get("landmarks", []):
            lon_l, lat_l = float(lm["lon"]), float(lm["lat"])
            if not is_self and bounds is not None:
                if not (bounds[0] - 0.006 <= lon_l <= bounds[2] + 0.006 and bounds[1] - 0.006 <= lat_l <= bounds[3] + 0.006):
                    continue
            for oid in lm.get("replacesOsmIds", []):
                replaced_ids.add(str(oid))
            r = float(lm.get("cutoutRadiusM") or 0.0)
            if r > 0:
                x, z = enu.to_xz(lon_l, lat_l)
                circles.append((x, z, r))
    return replaced_ids, circles


def _broadcast_tower(frame, glass, lamp, x, y, z):
    """Batched Oriental Pearl silhouette. See pudong/building/oriental-pearl.json."""
    segments = 18 if lamp else 10
    concrete, ruby = (0.74, 0.72, 0.66), (0.60, 0.16, 0.28)
    frame.add_cylinder(x, y - 2.6, z, 51, 45, 14, segments=segments, color=concrete)
    for dx, dz in [(-5.7, -7.2), (8.9, -1.6), (-3.5, 8.6)]:
        frame.add_cylinder(x + dx, y + 9, z + dz, 4.6, 4.6, 266, segments=10, color=concrete)
    for dx, dz in [(-56.5, 8.0), (37.3, 42.2), (20.8, -52.0)]:
        frame.add_tube((x + dx, y - 2.6, z + dz), (x, y + 93, z), 4.5, 10, color=concrete)
    for h in (145, 167, 190, 212, 235):
        frame.add_cylinder(x, y + h - 3, z, 12, 12, 6, segments=10, cap_bottom=True, color=concrete)
    frame.add_cylinder(x, y + 275, z, 6, 4, 69, segments=10, color=concrete)
    for h, radius in [(93, 25), (272.5, 22.5), (342, 8)]:
        profile = [(radius * math.cos(a), y + h + radius * math.sin(a))
                   for a in np.linspace(-1.54, 1.54, 11 if lamp else 7)]
        glass.add_lathe(x, z, profile, segments=segments, flip_winding=False, color=ruby)
        if lamp and h < 300:
            lamp.add_cylinder(x, y + h - 1.1, z, radius + 0.25, radius + 0.25, 2.2,
                              segments=segments, cap_top=False)
    for h, r0, r1, length in [(348, 3.4, 2.4, 30), (378, 2.3, 1.6, 46), (424, 1.4, 0.25, 44)]:
        frame.add_cylinder(x, y + h, z, r0, r1, length, segments=8, color=concrete)


def build_buildings_lods(
    low_path: Path,
    mid_path: Path,
    building_features: list,
    dem: RasterGrid,
    ground_arr: np.ndarray,
    lc: Optional[RasterGrid],
    enu: LocalENU,
    bounds: List[float],
    landmarks_reg_path: Path,
    style_overrides_path: Optional[Path] = None,
    region_cfg: Optional[dict] = None,
    low_only: bool = False,
) -> Tuple[Dict[str, int], Dict[str, int], Dict[str, int]]:
    replaced_ids, cutout_circles = load_landmark_cutouts(landmarks_reg_path, enu, bounds)
    min_building_area = float((region_cfg or {}).get("minimumBuildingAreaM2", 18.0))
    if not math.isfinite(min_building_area) or min_building_area <= 0:
        raise ValueError("minimumBuildingAreaM2 must be positive and finite")
    min_edge = min(0.9, max(0.1, math.sqrt(min_building_area) / 4))
    city_context = (region_cfg or {}).get("cityContext") if low_only else None
    regional_context = city_context in {"san-francisco", "sydney"}
    context_stats: Dict[str, int] = {}
    style_overrides: Dict[str, dict] = {}
    if style_overrides_path and style_overrides_path.exists():
        try:
            style_overrides = json.loads(style_overrides_path.read_text(encoding="utf-8")).get("overrides") or {}
        except Exception:
            style_overrides = {}

    context_refined_only = bool((region_cfg or {}).get("contextRefinedOnly"))
    highrise_builders = None
    refined_highrises = []
    if not low_only and any(ov.get("highRiseRefinement") for ov in style_overrides.values()):
        from highrise_refinement import make_builders, add_tower
        highrise_builders = make_builders()
    context_mb = MeshBuilder("buildings_lod1_massing", base_color=(1, 1, 1, 1),
                             metallic=.18, roughness=.66, use_vertex_color=True) if context_refined_only else None

    sf_builders = None
    if not low_only and any(ov.get("profile") == "sf-victorian" and ov.get("reference")
                            for ov in style_overrides.values()):
        from sf_victorian_lod2 import make_builders, add_building as add_sf_building
        sf_builders = make_builders()

    # LOD1 (Low): Single merged massing mesh for maximum flight-sim FPS (diversified satellite-aligned vertex palette)
    low_mb = MeshBuilder(
        "buildings_lod1_massing",
        base_color=(1.0, 1.0, 1.0, 1.0),
        metallic=0.18,
        roughness=0.66,
        use_vertex_color=True,
    )

    # LOD2 (Mid): 11 diverse shared PBR architectural facades + street retail podium + 4 roof/canopy materials + CBD night crown LED!
    mid_glass_sky = MeshBuilder("mat_glass_curtain_sky", material_id="mat_glass_curtain_sky")
    mid_glass_teal = MeshBuilder("mat_glass_curtain_teal", material_id="mat_glass_curtain_teal")
    mid_glass_gold = MeshBuilder("mat_glass_curtain_gold", material_id="mat_glass_curtain_gold")
    mid_glass_charcoal = MeshBuilder("mat_glass_curtain_charcoal", material_id="mat_glass_curtain_charcoal")
    mid_office_stone = MeshBuilder("mat_facade_office_stone", material_id="mat_facade_office_stone")
    mid_res_balcony = MeshBuilder("mat_facade_residential_balcony", material_id="mat_facade_residential_balcony")
    mid_res_modern = MeshBuilder("mat_facade_residential_modern", material_id="mat_facade_residential_modern")
    mid_res_warm = MeshBuilder("mat_facade_residential_warm", material_id="mat_facade_residential_warm")
    mid_brick_acad = MeshBuilder("mat_facade_brick_academic", material_id="mat_facade_brick_academic")
    mid_ind_metal = MeshBuilder("mat_facade_industrial_metal", material_id="mat_facade_industrial_metal")
    mid_jiangnan = MeshBuilder("mat_facade_jiangnan_whitewall", material_id="mat_facade_jiangnan_whitewall")
    mid_retail_podium = MeshBuilder("mat_facade_retail_podium", material_id="mat_facade_retail_podium")
    mid_roof_conc = MeshBuilder("mat_concrete_architectural", material_id="mat_concrete_architectural")
    mid_roof_tile = MeshBuilder("mat_roof_clay_tile_jiangnan", material_id="mat_roof_clay_tile_jiangnan")
    mid_roof_shell = MeshBuilder("mat_shell_ptfe_perforated", material_id="mat_shell_ptfe_perforated")
    mid_roof_metal = MeshBuilder("mat_metal_anodized_silver", material_id="mat_metal_anodized_silver")
    mid_broadcast_glass = MeshBuilder("mat_glass_clear_structural", base_color=(1.0, 0.16, 0.32, 1.0),
                                      emissive=(0.9, 0.10, 0.30))
    mid_crown_led = MeshBuilder(
        "mat_led_accent_secondary",
        base_color=(1.0, 0.90, 0.72, 1.0),
        metallic=0.35,
        roughness=0.22,
        emissive=(0.95, 0.75, 0.42),
    )

    facade_lookup = {
        "mat_glass_curtain_sky": (mid_glass_sky, 12.0, 16.0),
        "mat_glass_curtain_teal": (mid_glass_teal, 12.0, 16.0),
        "mat_glass_curtain_gold": (mid_glass_gold, 12.0, 16.0),
        "mat_glass_curtain_charcoal": (mid_glass_charcoal, 14.0, 16.0),
        "mat_facade_office_stone": (mid_office_stone, 16.0, 16.0),
        "mat_facade_residential_balcony": (mid_res_balcony, 15.0, 12.8),
        "mat_facade_residential_modern": (mid_res_modern, 16.0, 12.8),
        "mat_facade_residential_warm": (mid_res_warm, 16.0, 12.8),
        "mat_facade_brick_academic": (mid_brick_acad, 16.0, 14.4),
        "mat_facade_industrial_metal": (mid_ind_metal, 20.0, 10.0),
        "mat_facade_jiangnan_whitewall": (mid_jiangnan, 10.0, 7.2),
    }

    count_low = 0
    count_mid = 0
    cutout_skipped = 0
    unmodeled_over_100m = 0
    src_counts = {"osm": 0, "dsm": 0, "typology": 0}
    archetype_stats: Dict[str, int] = {}
    max_h = 0.0

    for feat in building_features:
        props = feat.get("properties") or {}
        raw_id = str(props.get("osm_id") or props.get("id") or props.get("@id") or feat.get("id") or "")
        osm_id = raw_id.split("/")[-1]
        ov = style_overrides.get(osm_id)
        above_ground = bool(ov and ov.get("includeAboveGround") and ov.get("reference"))
        preserve_source_inventory = bool((region_cfg or {}).get("preserveSourceInventory"))
        if props.get("location") == "underground" or props.get("building") == "underground":
            continue
        if (
            (str(props.get("layer") or "0").strip().startswith("-") and not above_ground and not preserve_source_inventory)
            or (str(props.get("level") or "0").strip().startswith("-") and not above_ground and not preserve_source_inventory)
            or str(props.get("tunnel") or "").strip().lower() in ("yes", "true")
        ):
            continue
        geom = feat.get("geometry")
        if not geom:
            continue
        btype = str(props.get("building") or "yes").lower()
        bname = str(props.get("name") or "").strip()
        # Filter out underground subway station concourses & tiny metro exit staircase boxes tagged without `location=underground`
        # Some prefiltered city extracts deliberately keep surface transit
        # footprints. Preserve their original inventory during a layer rebuild.
        keep_source_transport = preserve_source_inventory
        if btype == "train_station" and _parse_height(props) is None and not above_ground and not keep_source_transport:
            if not any(k in bname for k in ("东站", "南站", "西站", "北站", "火车", "杭州站", "城站", "高铁", "上海")):
                continue
        if btype == "transportation" and _parse_height(props) is None and not above_ground and not keep_source_transport:
            if len(bname) <= 4 or "垂梯" in bname or "地铁" in bname or re.match(r"^[A-Z]\d?[a-z]?$", bname):
                continue

        for poly in _iter_polygons(geom):
            outer = poly[0]
            if len(outer) < 4:
                continue
            lon_c = sum(float(c[0]) for c in outer[:-1]) / max(1, len(outer) - 1)
            lat_c = sum(float(c[1]) for c in outer[:-1]) / max(1, len(outer) - 1)
            lon_c = props.get("centroidLon", lon_c)
            lat_c = props.get("centroidLat", lat_c)
            if not (bounds[0] <= lon_c <= bounds[2] and bounds[1] <= lat_c <= bounds[3]):
                continue

            pts_xz = _clean_ring(outer, enu, min_dist=min_edge)
            if len(pts_xz) < 3:
                continue
            # Simplify extremely dense rings to keep budgets crisp
            if len(pts_xz) > 28 and "centroidLon" not in props:
                step = max(1, len(pts_xz) // 24)
                pts_xz = pts_xz[::step]
            signed_a = _ring_signed_area_xz(pts_xz)
            area_m2 = abs(signed_a)
            if area_m2 < min_building_area:
                continue
            # Ensure negative signed area (CCW viewed from +Y)
            if signed_a > 0:
                pts_xz.reverse()

            tris = triangulate_polygon_xz(pts_xz)
            if not tris:
                continue

            cx = sum(p[0] for p in pts_xz) / len(pts_xz)
            cz = sum(p[1] for p in pts_xz) / len(pts_xz)

            gnd_y = _ground_at_lonlat(dem, ground_arr, lon_c, lat_c)
            height_m, h_src = _infer_building_height(props, osm_id, lon_c, lat_c, area_m2, dem, ground_arr)
            # Independently documented height measurements can supplement OSM.
            if ov and ov.get("heightSource") and isinstance(ov.get("heightM"), (int, float)):
                documented_height = ov["heightM"]
                if math.isfinite(documented_height) and documented_height > 0:
                    height_m, h_src = float(documented_height), "reference"
            # Large civic arenas / train stations without explicit OSM height tag get realistic span height
            if h_src == "typology" and any(k in bname for k in ("体育馆", "游泳馆", "杭州南", "博物馆", "万象汇", "印象城", "宝龙")):
                height_m = max(height_m, 26.0 if area_m2 > 6000 else 20.0)
            if regional_context and h_src == "typology":
                estimated = calibrated_height(props, area_m2, height_m, _det_hash01(osm_id), city_context)
                if estimated != height_m:
                    context_stats["calibratedTypologyHeights"] = context_stats.get("calibratedTypologyHeights", 0) + 1
                height_m = estimated
            src_counts[h_src] = src_counts.get(h_src, 0) + 1
            max_h = max(max_h, height_m)

            r = _det_hash01(osm_id + f":{len(pts_xz)}")
            lc_class = lc.sample_nearest(lon_c, lat_c, 50) if lc is not None else 50
            cbd_boxes = (region_cfg or {}).get("cbdBoxes") or [[120.200, 30.220, 120.258, 30.245]]
            scenic_boxes = (region_cfg or {}).get("scenicBoxes") or [[120.200, 30.130, 120.246, 30.168]]
            in_cbd_core = any(bx[0] <= lon_c <= bx[2] and bx[1] <= lat_c <= bx[3] for bx in cbd_boxes)
            in_xianghu_scenic = any(bx[0] <= lon_c <= bx[2] and bx[1] <= lat_c <= bx[3] for bx in scenic_boxes)

            # Check scouted reference override (`building/references/style-overrides.json`) + satellite landcover cues!
            if ov and ov.get("profile") == "oriental-pearl":
                x, z = enu.to_xz(lon_c, lat_c)
                _broadcast_tower(low_mb, low_mb, None, x, gnd_y, z)
                count_low += 1
                if not low_only:
                    _broadcast_tower(mid_roof_conc, mid_broadcast_glass, mid_crown_led, x, gnd_y, z)
                    count_mid += 1
                archetype_stats[ov["archetype"]] = archetype_stats.get(ov["archetype"], 0) + 1
                continue
            if ov and ov.get("facadeMaterial") in facade_lookup:
                archetype = ov.get("archetype", "modern_curtain_tower")
                f_mb, u_m, v_m = facade_lookup[ov["facadeMaterial"]]
                # Diversify within residential & CBD overrides so neighboring towers aren't identical clones!
                if not ov.get("reference") and archetype == "residential_balcony_tower":
                    if r < 0.52:
                        f_mb, u_m, v_m = mid_res_balcony, 15.0, 12.8
                    elif r < 0.80:
                        f_mb, u_m, v_m = mid_res_modern, 16.0, 12.8
                    else:
                        f_mb, u_m, v_m = mid_res_warm, 16.0, 12.8
                elif not ov.get("reference") and archetype == "modern_curtain_tower":
                    if r < 0.34:
                        f_mb, u_m, v_m = mid_glass_sky, 12.0, 16.0
                    elif r < 0.62:
                        f_mb, u_m, v_m = mid_glass_teal, 12.0, 16.0
                    elif r < 0.67:
                        f_mb, u_m, v_m = mid_glass_gold, 12.0, 16.0
                    else:
                        f_mb, u_m, v_m = mid_glass_charcoal, 14.0, 16.0
            else:
                # Spatial + Satellite WorldCover + Height/Area Typology Classification
                if (in_xianghu_scenic or lc_class in (10, 80)) and height_m <= 15.5 and area_m2 <= 950:
                    archetype = "jiangnan_heritage"
                    f_mb, u_m, v_m = mid_jiangnan, 10.0, 7.2
                elif area_m2 >= 2600 and height_m <= 18.5 and not in_cbd_core:
                    archetype = "industrial_depot"
                    f_mb, u_m, v_m = mid_ind_metal, 20.0, 10.0
                elif height_m >= 72.0 or (in_cbd_core and height_m >= 44.0):
                    archetype = "financial_gold_tower" if (0.52 <= r < 0.76) else ("tech_headquarters" if r >= 0.76 else "modern_curtain_tower")
                    if r < 0.28:
                        f_mb, u_m, v_m = mid_glass_sky, 12.0, 16.0
                    elif r < 0.52:
                        f_mb, u_m, v_m = mid_glass_teal, 12.0, 16.0
                    elif r < 0.76:
                        f_mb, u_m, v_m = mid_glass_gold, 12.0, 16.0
                    else:
                        f_mb, u_m, v_m = mid_glass_charcoal, 14.0, 16.0
                elif height_m >= 30.0:
                    archetype = "residential_balcony_tower" if r >= 0.35 else "modern_curtain_tower"
                    if r < 0.20:
                        f_mb, u_m, v_m = mid_office_stone, 16.0, 16.0
                    elif r < 0.35:
                        f_mb, u_m, v_m = mid_glass_teal, 12.0, 16.0
                    elif r < 0.66:
                        f_mb, u_m, v_m = mid_res_balcony, 15.0, 12.8
                    elif r < 0.85:
                        f_mb, u_m, v_m = mid_res_modern, 16.0, 12.8
                    else:
                        f_mb, u_m, v_m = mid_res_warm, 16.0, 12.8
                else:
                    if r < 0.18:
                        archetype = "academic_campus"
                        f_mb, u_m, v_m = mid_brick_acad, 16.0, 14.4
                    elif r < 0.46:
                        archetype = "modern_curtain_tower"
                        f_mb, u_m, v_m = mid_office_stone, 16.0, 16.0
                    elif r < 0.74:
                        archetype = "residential_balcony_tower"
                        f_mb, u_m, v_m = mid_res_warm, 16.0, 12.8
                    else:
                        archetype = "jiangnan_heritage" if height_m <= 12.5 else "residential_balcony_tower"
                        f_mb, u_m, v_m = (mid_jiangnan, 10.0, 7.2) if height_m <= 12.5 else (mid_res_modern, 16.0, 12.8)

            # Satellite-coherent LOD1 vertex colors matching the assigned archetype
            if archetype == "financial_gold_tower":
                f_col, r_col = (0.72, 0.60, 0.42), (0.46, 0.39, 0.28)
            elif archetype == "tech_headquarters":
                f_col, r_col = (0.28, 0.33, 0.40), (0.22, 0.25, 0.30)
            elif archetype == "academic_campus":
                f_col, r_col = (0.64, 0.39, 0.33), (0.44, 0.36, 0.34)
            elif archetype == "industrial_depot":
                f_col, r_col = (0.58, 0.64, 0.70), (0.62, 0.67, 0.73)
            elif archetype == "jiangnan_heritage":
                f_col, r_col = (0.86, 0.85, 0.82), (0.22, 0.25, 0.30)
            elif archetype == "civic_arena_hub":
                f_col, r_col = (0.66, 0.76, 0.84), (0.86, 0.89, 0.92)
            else:
                f_col, r_col = _building_palette(btype, height_m, r)

            highrise_profile = (ov or {}).get("highRiseRefinement")
            if highrise_profile and highrise_profile["kind"].startswith("residential"):
                f_col = tuple(highrise_profile.get("wallTint", (.82, .77, .70)))

            y0 = gnd_y - 2.6  # Ground skirt clamping prevents hillside floating
            if dem.has_sample_bounds:
                # Extend the foundation to the lowest ground along the footprint.
                y0 = min(y0, min(_ground_at_lonlat(dem, ground_arr, float(c[0]), float(c[1]))
                                 for c in outer) - 2.6)
            y1 = gnd_y + height_m

            # Always include in LOD1 massing (for wide-area flight sim)
            roof_plan = None
            if regional_context:
                f_col, r_col, colour_source = context_colours(props, area_m2, height_m, r, ov, city_context)
                context_stats[colour_source] = context_stats.get(colour_source, 0) + 1
                roof_plan = tagged_roof_plan(props, pts_xz, height_m)
                if roof_plan is None and props.get("roof:shape") and props["roof:shape"] != "flat":
                    context_stats["taggedRoofSimplified"] = context_stats.get("taggedRoofSimplified", 0) + 1
            eave = y1 - roof_plan["riseM"] if roof_plan else y1
            _extrude_prism(low_mb, low_mb, pts_xz, tris, y0, eave, f_col, r_col, u_meters=12.0, v_meters=12.0)
            if roof_plan:
                add_tagged_roof(low_mb, roof_plan, eave, y1, f_col, r_col)
                key = "taggedRoofBuilt:" + roof_plan["sourceKind"]
                context_stats[key] = context_stats.get(key, 0) + 1
            count_low += 1
            if low_only:
                archetype_stats[archetype] = archetype_stats.get(archetype, 0) + 1
                continue

            # Check LoD3 landmark cutout for LOD2 (`mid.glb`): match explicit OSM ID, centroid, OR any polygon vertex inside cutout radius!
            is_cutout = (
                osm_id in replaced_ids
                or raw_id in replaced_ids
                or any(
                    math.hypot(cx - lx, cz - lz) <= lr
                    or any(math.hypot(px - lx, pz - lz) <= lr * 0.92 for (px, pz) in pts_xz)
                    for (lx, lz, lr) in cutout_circles
                )
            )
            if is_cutout:
                cutout_skipped += 1
                continue

            if highrise_profile and highrise_builders is not None and height_m > 100:
                add_tower(highrise_builders, pts_xz, tris, gnd_y, y0, height_m,
                          {**highrise_profile, "contextDetail": context_refined_only})
                refined_highrises.append(osm_id)
                archetype_stats[archetype] = archetype_stats.get(archetype, 0) + 1
                count_mid += 1
                continue

            if context_refined_only:
                _extrude_prism(context_mb, context_mb, pts_xz, tris, y0, y1, f_col, r_col,
                               u_meters=12.0, v_meters=12.0)
                archetype_stats[archetype] = archetype_stats.get(archetype, 0) + 1
                count_mid += 1
                continue

            if h_src in ("osm", "reference") and height_m > 100.0:
                unmodeled_over_100m += 1

            archetype_stats[archetype] = archetype_stats.get(archetype, 0) + 1

            if (sf_builders is not None and ov and ov.get("profile") == "sf-victorian"
                    and ov.get("reference") and add_sf_building(sf_builders, pts_xz, gnd_y, y0, y1, ov)):
                count_mid += 1
                continue

            # Build the roof and podium for the selected LoD2 archetype.
            min_x = min(p[0] for p in pts_xz)
            max_x = max(p[0] for p in pts_xz)
            min_z = min(p[1] for p in pts_xz)
            max_z = max(p[1] for p in pts_xz)
            fill_ratio = area_m2 / max(1.0, (max_x - min_x) * (max_z - min_z))
            is_compact = fill_ratio >= 0.50

            if h_src == "reference" and height_m <= 1.0:
                # A documented low platform or attached outbuilding must not
                # gain an invented parapet, dome or roof taller than its body.
                _extrude_prism(f_mb, mid_roof_conc, pts_xz, tris, y0, y1, u_meters=u_m, v_meters=v_m)
            elif archetype == "civic_arena_hub" and area_m2 >= 900 and not (ov and ov.get("roofShape") == "flat"):
                # 1. Major Arena / Museum / High-Speed Rail Hub ("化蝶" etc.): full-perimeter glazed concourse + flush PTFE roof fascia + LED crown!
                _extrude_prism(f_mb, mid_roof_shell, pts_xz, tris, y0, y1, u_meters=u_m, v_meters=v_m)
                if len(pts_xz) <= 48:
                    canopy_outer = _scale_ring(pts_xz, 1.015 if not is_compact else 1.03)
                    _extrude_prism(mid_roof_shell, mid_roof_shell, canopy_outer, tris, y1 - 0.8, y1 + 2.6, u_meters=8.0, v_meters=8.0)
                    _extrude_prism(mid_crown_led, mid_roof_shell, pts_xz, tris, y1 + 2.4, y1 + 3.1, u_meters=8.0, v_meters=2.0)
                    if is_compact and len(pts_xz) <= 22:
                        canopy_dome = _scale_ring(pts_xz, 0.68)
                        _extrude_prism(mid_roof_shell, mid_roof_shell, canopy_dome, tris, y1 + 2.4, y1 + 5.6, u_meters=8.0, v_meters=8.0)
            elif archetype == "industrial_depot":
                # 2. Smart Manufacturing / Metro Depot: corrugated metal hall + standing-seam silver pitched roof!
                _extrude_prism(mid_ind_metal, mid_roof_metal, pts_xz, tris, y0, y1, u_meters=20.0, v_meters=10.0)
                if len(pts_xz) <= 14:
                    _add_hip_roof(mid_roof_metal, pts_xz, y1, ridge_h=min(3.2, max(1.4, math.sqrt(area_m2) * 0.04)), roof_col=(1.0, 1.0, 1.0))
            elif archetype == "jiangnan_heritage" and len(pts_xz) <= 14:
                # 3. Jiangnan Whitewashed-Wall & Dark Clay-Tile Pitched Roof ('粉墙黛瓦') with overhanging eaves!
                _extrude_prism(mid_jiangnan, mid_roof_tile, pts_xz, tris, y0, y1, u_meters=10.0, v_meters=7.2)
                eave_pts = _scale_ring(pts_xz, 1.06)
                _add_hip_roof(mid_roof_tile, eave_pts, y1 - 0.15, ridge_h=min(3.6, max(1.9, height_m * 0.24)), roof_col=(1.0, 1.0, 1.0))
            elif archetype == "commercial_mall" and area_m2 >= 600 and len(pts_xz) <= 20:
                # 4. Urban Shopping Mall: 2-story retail storefront arcade + stone/curtain upper levels + skylight atrium!
                pod_y = min(y1 - 2.0, gnd_y + 9.8)
                if pod_y > gnd_y + 4.0:
                    _extrude_prism(mid_retail_podium, mid_roof_conc, pts_xz, tris, y0, pod_y, u_meters=16.0, v_meters=5.2)
                    upper_pts = _scale_ring(pts_xz, 0.94)
                    _extrude_prism(f_mb, mid_roof_conc, upper_pts, tris, pod_y - 0.2, y1, u_meters=u_m, v_meters=v_m, add_parapet_m=1.1, parapet_mb=mid_roof_conc)
                else:
                    _extrude_prism(mid_retail_podium, mid_roof_conc, pts_xz, tris, y0, y1, u_meters=16.0, v_meters=5.2, add_parapet_m=1.0, parapet_mb=mid_roof_conc)
                skylight_pts = _scale_ring(pts_xz, 0.48)
                _extrude_prism(mid_roof_shell, mid_roof_shell, skylight_pts, tris, y1 - 0.1, y1 + 3.2, u_meters=8.0, v_meters=8.0)
            elif height_m >= 82.0 and len(pts_xz) <= 18 and area_m2 >= 240.0:
                # 5. Super-Tall & Landmark CBD Skyscraper: retail podium + main shaft + silver refuge band + setback crown + glowing night LED halo!
                y_pod = gnd_y + 10.2
                _extrude_prism(mid_retail_podium, mid_roof_conc, pts_xz, tris, y0, y_pod, u_meters=16.0, v_meters=5.2)
                shaft_pts = _scale_ring(pts_xz, 0.87)
                y_mid_band = gnd_y + height_m * 0.62
                _extrude_prism(f_mb, mid_roof_conc, shaft_pts, tris, y_pod - 0.3, y_mid_band, u_meters=u_m, v_meters=v_m)
                # Horizontal metallic refuge floor belt
                belt_pts = _scale_ring(pts_xz, 0.885)
                _extrude_prism(mid_roof_metal, mid_roof_metal, belt_pts, tris, y_mid_band - 0.2, y_mid_band + 2.2, u_meters=4.0, v_meters=4.0)
                # Upper tapered tier (varied crown style by deterministic hash r)
                upper_scale = 0.78 if r < 0.5 else 0.84
                upper_pts = _scale_ring(pts_xz, upper_scale)
                _extrude_prism(
                    f_mb, mid_roof_conc, upper_pts, tris, y_mid_band + 2.0, y1,
                    u_meters=u_m, v_meters=v_m, add_parapet_m=1.4, parapet_mb=mid_roof_metal,
                )
                # Illuminated nighttime skyline crown band + penthouse spire block
                led_pts = _scale_ring(pts_xz, upper_scale * 1.012)
                _extrude_prism(mid_crown_led, mid_roof_metal, led_pts, tris, y1 + 0.2, y1 + 1.5, u_meters=6.0, v_meters=2.0)
                spire_pts = _scale_ring(pts_xz, 0.42)
                _extrude_prism(f_mb, mid_roof_metal, spire_pts, tris, y1 + 0.1, y1 + min(8.5, height_m * 0.065), u_meters=u_m, v_meters=v_m)
            elif height_m >= 26.0 and len(pts_xz) <= 16 and area_m2 >= 200.0:
                # 6. Mid/High-Rise Residential Balcony Tower or Office Block: ground lobby/retail + articulated shaft + parapet + elevator bulkhead!
                podium_h = 8.8 if archetype not in ("residential_balcony_tower", "academic_campus") else 4.8
                y_pod = gnd_y + podium_h
                base_mb = mid_retail_podium if archetype != "academic_campus" else mid_office_stone
                _extrude_prism(base_mb, mid_roof_conc, pts_xz, tris, y0, y_pod, u_meters=16.0, v_meters=5.2)

                shaft_scale = 0.90 if archetype != "residential_balcony_tower" else 0.96
                tower_pts = _scale_ring(pts_xz, shaft_scale)
                _extrude_prism(
                    f_mb, mid_roof_conc, tower_pts, tris, y_pod - 0.25, y1,
                    u_meters=u_m, v_meters=v_m, add_parapet_m=1.1, parapet_mb=mid_roof_conc,
                )
                crown_pts = _scale_ring(pts_xz, 0.38 if archetype == "residential_balcony_tower" else 0.48)
                _extrude_prism(mid_roof_conc, mid_roof_conc, crown_pts, tris, y1 - 0.1, y1 + min(4.2, height_m * 0.065), u_meters=6.0, v_meters=6.0)
            elif archetype == "academic_campus" and len(pts_xz) <= 16:
                # 7. Academic / Hospital Courtyard Building: terracotta brick + stone cornice rim
                _extrude_prism(f_mb, mid_roof_conc, pts_xz, tris, y0, y1, u_meters=u_m, v_meters=v_m, add_parapet_m=0.95, parapet_mb=mid_office_stone)
            else:
                _extrude_prism(
                    f_mb, mid_roof_conc, pts_xz, tris, y0, y1,
                    u_meters=u_m, v_meters=v_m, add_parapet_m=0.85, parapet_mb=mid_roof_conc,
                )

            count_mid += 1

    low_stats = write_glb(low_path, [low_mb], scene_name="BuildingsLow",
                          compact_vertex_colors=city_context == "san-francisco") if low_path is not None else {}
    mid_builders = [
        b
        for b in (
            mid_glass_sky,
            mid_glass_teal,
            mid_glass_gold,
            mid_glass_charcoal,
            mid_office_stone,
            mid_res_balcony,
            mid_res_modern,
            mid_res_warm,
            mid_brick_acad,
            mid_ind_metal,
            mid_jiangnan,
            mid_retail_podium,
            mid_roof_conc,
            mid_roof_tile,
            mid_roof_shell,
            mid_roof_metal,
            mid_crown_led,
            mid_broadcast_glass,
        )
        if b.vertex_count > 0
    ]
    if sf_builders is not None:
        mid_builders.extend(b for b in sf_builders.values() if b.vertex_count > 0)
    if context_mb is not None and context_mb.vertex_count:
        mid_builders.append(context_mb)
    if highrise_builders is not None:
        mid_builders.extend(b for b in highrise_builders.values() if b.vertex_count > 0)
    mid_stats = {"bytes": 0, "triangles": 0, "vertices": 0, "primitives": 0} if low_only else write_glb(mid_path, mid_builders, scene_name="BuildingsMid")
    summary = {
        "buildingsLow": count_low,
        "buildingsMid": count_mid,
        "landmarkCutouts": cutout_skipped,
        "unmodeledOver100mCount": unmodeled_over_100m,
        "heightSources": src_counts,
        "archetypes": archetype_stats,
        "maxHeightM": round(max_h, 1),
    }
    if regional_context:
        summary["contextStyleStats"] = context_stats
    if highrise_builders is not None:
        summary["refinedHighRiseIds"] = refined_highrises
    return low_stats, mid_stats, summary


def build_ambient_paths_json(
    out_path: Path,
    road_features: list,
    dem: RasterGrid,
    ground_arr: np.ndarray,
    enu: LocalENU,
    bounds: List[float],
    river_path: Optional[list] = None,
    region_cfg: Optional[dict] = None,
    water_elev_arr: Optional[np.ndarray] = None,
) -> None:
    """Export traffic splines, tree instances and the local shipping channel."""
    w, s, e, n = bounds
    traffic_roads = []
    tree_spots = []

    for feat in road_features:
        props = feat.get("properties") or {}
        hw = str(props.get("highway") or "")
        if hw not in ("trunk", "primary", "secondary") or _is_tunnel_way(props):
            continue
        is_bridge = _bridge_way(props, dem.has_sample_bounds)
        geom = feat.get("geometry")
        if not geom:
            continue
        for line in _iter_lines(geom):
            sub_polylines = []
            if dem.has_sample_bounds and len(line) >= 2:
                y_offset = ROAD_STYLES[hw][1] + (4.2 if is_bridge else 0.0)
                road_pts = _sample_road_points(line, y_offset, dem, ground_arr, enu, bounds,
                                               is_bridge, _road_deck(props, region_cfg),
                                               (region_cfg or {}).get("waterLevelM", 0.0))
                if road_pts:
                    sub_polylines.append([[round(x, 1), round(y + 0.15, 2), round(z, 1)] for x, y, z in road_pts])
            else:
                cur_pts = []
                for c in line:
                    lon, lat = float(c[0]), float(c[1])
                    if not (w + 0.002 <= lon <= e - 0.002 and s + 0.002 <= lat <= n - 0.002):
                        if len(cur_pts) >= 4:
                            sub_polylines.append(cur_pts)
                        cur_pts = []
                        continue
                    gy = _ground_at_lonlat(dem, ground_arr, lon, lat)
                    wy_loc = _ground_at_lonlat(dem, water_elev_arr, lon, lat) if water_elev_arr is not None else 4.15
                    if river_path is None and gy < wy_loc + 0.15 and not is_bridge:
                        if len(cur_pts) >= 4:
                            sub_polylines.append(cur_pts)
                        cur_pts = []
                        continue
                    x, z = enu.to_xz(lon, lat)
                    y = (gy + 0.55) if not is_bridge else max(gy + 4.8, 12.0)
                    if cur_pts and not is_bridge and math.hypot(x - cur_pts[-1][0], z - cur_pts[-1][2]) > 240.0:
                        if len(cur_pts) >= 4:
                            sub_polylines.append(cur_pts)
                        cur_pts = []
                    if not cur_pts or math.hypot(x - cur_pts[-1][0], z - cur_pts[-1][2]) >= 22.0:
                        cur_pts.append([round(x, 1), round(y, 2), round(z, 1)])
                if len(cur_pts) >= 4:
                    sub_polylines.append(cur_pts)

            for pts in sub_polylines:
                if len(pts) >= (2 if river_path is not None else 4):
                    seg_len = sum(math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][2] - pts[k][2]) for k in range(len(pts) - 1))
                    if seg_len >= (85 if river_path is not None else 220):
                        traffic_roads.append({"hw": hw, "len": round(seg_len, 1), "pts": pts})
                        # Plant boulevard trees along non-bridge avenues strictly on dry ground (never over water!)
                        if not is_bridge and len(tree_spots) < 1650:
                            for k in range(len(pts) - 1):
                                x0, y0, z0 = pts[k]
                                x1, y1, z1 = pts[k + 1]
                                dx, dz = x1 - x0, z1 - z0
                                sl = math.hypot(dx, dz)
                                if sl < 18.0 or sl > 180.0:
                                    continue
                                nx, nz = -dz / sl * 10.8, dx / sl * 10.8
                                steps = max(1, int(sl // 28.0))
                                for st in range(steps):
                                    if len(tree_spots) >= 1650:
                                        break
                                    t = (st + 0.5) / steps
                                    mx = x0 + dx * t
                                    my = y0 + (y1 - y0) * t - 0.45
                                    mz = z0 + dz * t
                                    for side in (-1.0, 1.0):
                                        tx, tz = mx + side * nx, mz + side * nz
                                        if not dem.has_sample_bounds:
                                            t_lon = enu.lon0 + tx / enu.m_per_lon
                                            t_lat = enu.lat0 - tz / enu.m_per_lat
                                            t_gy = _ground_at_lonlat(dem, ground_arr, t_lon, t_lat)
                                            t_wy = _ground_at_lonlat(dem, water_elev_arr, t_lon, t_lat) if water_elev_arr is not None else 4.15
                                            if t_gy < t_wy + 0.55:
                                                continue
                                            my_tree = t_gy + 0.08
                                        else:
                                            my_tree = my
                                        tree_spots.append([round(tx, 1), round(my_tree, 2), round(tz, 1), round(0.85 + ((len(tree_spots) * 37) % 35) * 0.01, 2)])

    # Sort & keep top 85 longest arterial corridors + add configured cross-river bridge highway corridors!
    traffic_roads.sort(key=lambda item: item["len"], reverse=True)
    traffic_roads = traffic_roads[:85]
    if river_path is None:
        cfg_bridges = (region_cfg or {}).get("bridges")
        if cfg_bridges is None:
            cfg_bridges = [{"lon": 120.20920, "lat": 30.22680, "yawDeg": 64.0, "halfSpanM": 820.0, "deckY": 25.0}]
        for br in cfg_bridges:
            bx, bz = enu.to_xz(float(br["lon"]), float(br["lat"]))
            yaw_r = math.radians(float(br.get("yawDeg", 64.0)))
            sy, cy = math.sin(yaw_r), math.cos(yaw_r)
            hs = float(br.get("halfSpanM", 750.0))
            dy = float(br.get("deckY", 25.0))
            bridge_pts = [
                [round(bx + z_loc * sy, 1), dy, round(bz + z_loc * cy, 1)]
                for z_loc in np.linspace(-hs, hs, 15)
            ]
            traffic_roads.insert(0, {"hw": "bridge", "len": round(hs * 2.0, 1), "pts": bridge_pts})

        # Navigation / pleasure-boat cruise channel following local hydraulic water stage
        cfg_cruise = (region_cfg or {}).get("riverCruise")
        if cfg_cruise:
            river_cruise_pts = []
            for lon_r, lat_r in cfg_cruise:
                rx, rz = enu.to_xz(float(lon_r), float(lat_r))
                wy_r = _ground_at_lonlat(dem, water_elev_arr, float(lon_r), float(lat_r)) if water_elev_arr is not None else 4.15
                river_cruise_pts.append([round(rx, 1), round(wy_r, 2), round(rz, 1)])
        else:
            for lat_p in np.linspace(30.224, 30.242, 36):
                lon_bank = 120.2140 + (lat_p - 30.2340) * 0.675 + 0.0086
                gy = _ground_at_lonlat(dem, ground_arr, min(e - 0.001, lon_bank), min(n - 0.001, lat_p))
                wy_b = _ground_at_lonlat(dem, water_elev_arr, min(e - 0.001, lon_bank), min(n - 0.001, lat_p)) if water_elev_arr is not None else 4.15
                if gy >= wy_b + 0.55:
                    tx, tz = enu.to_xz(lon_bank, lat_p)
                    tree_spots.append([round(tx, 1), round(gy, 2), round(tz, 1), 1.15])
            river_cruise_pts = []
            for lat_r in np.linspace(30.205, 30.272, 34):
                lon_r = 120.2140 + (lat_r - 30.2340) * 0.675 + 0.0018 * math.sin((lat_r - 30.220) * 48.0)
                rx, rz = enu.to_xz(lon_r, lat_r)
                wy_r = _ground_at_lonlat(dem, water_elev_arr, lon_r, lat_r) if water_elev_arr is not None else 4.15
                river_cruise_pts.append([round(rx, 1), round(wy_r, 2), round(rz, 1)])

    else:
        river_cruise_pts = river_path

    payload = {
        "roads": [{"pts": r["pts"]} for r in traffic_roads],
        "trees": tree_spots[:1750],
        "riverPath": river_cruise_pts,
    }
    if river_path is not None:
        payload["maxShipOffsetM"] = (region_cfg or {}).get("maxShipOffsetM", 48)
    out_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"  ✓ ambient-paths.json roads={len(payload['roads'])}, trees={len(payload['trees'])}, riverPts={len(river_cruise_pts)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile open geo sources into a TheWorld 3D region block.")
    parser.add_argument("--region-dir", required=True, help="Output region directory (e.g. asia/china/zhejiang/hangzhou/xiaoshan)")
    parser.add_argument("--osm-zip", required=True, help="Path to OSM zip archive containing building/water/road/channel GeoJSONs")
    parser.add_argument("--dem-json", required=True, help="Path to DEM raster JSON")
    parser.add_argument("--landcover-json", required=False, default="", help="Path to ESA WorldCover raster JSON")
    parser.add_argument("--config-json", required=False, default="", help="Optional per-district region-config.json")
    parser.add_argument("--ground-json", help="Filtered DTM aligned to DEM. Use vector banks and existing region metadata.")
    args = parser.parse_args()

    region_dir = Path(args.region_dir)
    (region_dir / "terrain").mkdir(parents=True, exist_ok=True)
    (region_dir / "water").mkdir(parents=True, exist_ok=True)
    (region_dir / "roads").mkdir(parents=True, exist_ok=True)
    (region_dir / "buildings").mkdir(parents=True, exist_ok=True)
    (region_dir / "landmarks").mkdir(parents=True, exist_ok=True)

    print("Loading DEM & Landcover rasters…")
    dem_raw = json.loads(Path(args.dem_json).read_text(encoding="utf-8"))
    dem = RasterGrid(dem_raw)
    lc_raw = json.loads(Path(args.landcover_json).read_text(encoding="utf-8")) if args.landcover_json else None
    lc = RasterGrid(lc_raw) if lc_raw else None
    bounds = list(dem.bounds)
    manifest_path = region_dir / "manifest.json"
    previous = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    # A district with vector banks must never silently fall back to the
    # Hangzhou terrain, water, origin and metadata when a flag is omitted.
    if "waterLevelM" in previous and not args.ground_json and not args.config_json:
        parser.error("This region uses vector banks. Supply the aligned --ground-json.")
    config = previous if args.ground_json else {}
    if args.config_json:
        config.update(json.loads(Path(args.config_json).read_text(encoding="utf-8")))
    if args.ground_json:
        required = {"bounds", "origin", "waterLevelM", "id", "name", "nameEn", "adcode", "description", "spawnPoints", "attribution"}
        if missing := required.difference(config):
            parser.error("Missing region metadata for --ground-json: " + ", ".join(sorted(missing)))
        if lc and (lc.bounds != bounds or lc.arr.shape != dem.arr.shape):
            parser.error("Landcover and DEM must use the same grid")
    origin = config.get("origin", {})
    origin_lon = origin.get("lon", round((bounds[0] + bounds[2]) * 0.5, 6))
    origin_lat = origin.get("lat", round((bounds[1] + bounds[3]) * 0.5, 6))
    enu = LocalENU(origin_lon, origin_lat, 0.0)

    print("Reading OSM layers from archive…")
    with zipfile.ZipFile(args.osm_zip) as zf:
        names = zf.namelist()

        def read_layer(suffix: str) -> list:
            hit = next((n for n in names if n.endswith(suffix)), None)
            if not hit:
                return []
            return json.loads(zf.read(hit)).get("features", [])

        buildings_f = read_layer("/building.geojson")
        water_f = read_layer("/water.geojson")
        roads_f = read_layer("/road.geojson")
        channels_f = read_layer("/channel.geojson")

    print("Building terrain, water and roads…")
    river_path = None
    water_elev_arr = None
    if args.ground_json:
        from vector_shoreline import build_banks

        ground = RasterGrid(json.loads(Path(args.ground_json).read_text(encoding="utf-8")))
        if ground.bounds != bounds or ground.arr.shape != dem.arr.shape or ground.sample_bounds != dem.sample_bounds or config["bounds"] != bounds:
            raise ValueError("Ground, DEM and manifest extents must agree")
        ground_arr = ground.arr
        level = config["waterLevelM"]
        t_low, t_mid, w_stats = build_banks(region_dir, water_f, enu, ground, lc, level)
        lines = [line for f in channels_f for line in _iter_lines(f["geometry"])]
        river_path = []
        for lon, lat in max(lines, key=len, default=[]):
            x, z = enu.to_xz(lon, lat)
            river_path.append([round(x, 1), level, round(z, 1)])
    else:
        water_elev_arr = compute_water_elevation_field(dem, lc)
        ground_arr = compute_bare_ground(dem, lc, water_elev_arr)
        t_low = build_terrain_glb(region_dir / "terrain/terrain-low.glb", dem, ground_arr, lc, enu, cols=72, rows=66, water_elev_arr=water_elev_arr)
        t_mid = build_terrain_glb(region_dir / "terrain/terrain-mid.glb", dem, ground_arr, lc, enu, cols=212, rows=196, water_elev_arr=water_elev_arr)
        if "hangzhou" in region_dir.parts:
            from build_hangzhou_water import build_water

            w_stats = build_water(region_dir / "water/water.glb", water_f + channels_f,
                                  dem, ground_arr, lc, enu, water_elev_arr)
        else:
            w_stats = build_water_glb(
                region_dir / "water/water.glb", water_f, channels_f, dem, ground_arr, lc, enu, bounds, region_dir / "landmarks/registry.json", water_elev_arr=water_elev_arr
            )
    print(f"  ✓ terrain-low.glb {t_low['triangles']:6d} tris  {t_low['bytes']/1024:7.1f} KB")
    print(f"  ✓ terrain-mid.glb {t_mid['triangles']:6d} tris  {t_mid['bytes']/1024:7.1f} KB")
    r_stats = build_roads_glb(region_dir / "roads/roads.glb", roads_f, dem, ground_arr, enu, bounds, region_cfg=config, water_elev_arr=water_elev_arr)
    build_ambient_paths_json(region_dir / "roads/ambient-paths.json", roads_f, dem, ground_arr, enu, bounds, river_path, region_cfg=config, water_elev_arr=water_elev_arr)
    print(f"  ✓ water.glb       {w_stats['triangles']:6d} tris  {w_stats['bytes']/1024:7.1f} KB")
    print(f"  ✓ roads.glb       {r_stats['triangles']:6d} tris  {r_stats['bytes']/1024:7.1f} KB")

    print("Building 3D buildings (low LoD1 & mid LoD2)…")
    b_low, b_mid, b_summary = build_buildings_lods(
        region_dir / "buildings/low.glb",
        region_dir / "buildings/mid.glb",
        buildings_f,
        dem,
        ground_arr,
        lc,
        enu,
        bounds,
        region_dir / "landmarks/registry.json",
        region_dir / "building/references/style-overrides.json",
        region_cfg=config,
    )
    print(f"  ✓ buildings/low.glb {b_low['triangles']:6d} tris  {b_low['bytes']/1024:7.1f} KB ({b_summary['buildingsLow']} buildings)")
    print(f"  ✓ buildings/mid.glb {b_mid['triangles']:6d} tris  {b_mid['bytes']/1024:7.1f} KB ({b_summary['buildingsMid']} buildings, {b_summary['landmarkCutouts']} cutouts, archetypes={b_summary['archetypes']})")

    lm_reg_path = region_dir / "landmarks/registry.json"
    lm_count = 0
    lm_building_count = 0
    if lm_reg_path.exists():
        landmarks = json.loads(lm_reg_path.read_text(encoding="utf-8")).get("landmarks", [])
        lm_count = len(landmarks)
        lm_building_count = sum(
            lm.get("countsTowardBuildingCoverage") is not False
            and str(lm.get("category", "")).lower() not in {"bridge", "ship", "vessel", "sculpture"}
            for lm in landmarks
        )

    build_hash = hashlib.sha256(
        f"{t_mid['bytes']}:{w_stats['bytes']}:{r_stats['bytes']}:{b_mid['bytes']}:{b_mid['triangles']}:{lm_count}".encode("utf-8")
    ).hexdigest()[:10]

    manifest = {
        "schemaVersion": "theworld.region/v1",
        "buildId": f"v5-{build_hash}",
        "id": "asia/china/zhejiang/hangzhou/xiaoshan",
        "adcode": "330109",
        "name": "杭州市萧山区（核心城区 · 钱江世纪城 · 湘湖）",
        "nameEn": "Xiaoshan District, Hangzhou (Core · Qianjiang Century City · Xianghu)",
        "description": "无缝 28km 钱塘江与湘湖三维山水基底、2,277 条 PBR 沥青路网、2,096 栋实景风貌城市建筑及 7 座考证级 LoD3 地标精模。",
        "coordinateSystem": {
            "frame": "ENU-Y-UP",
            "units": "meters",
            "crs": "EPSG:4326",
            "verticalDatum": "EGM2008 orthometric",
        },
        "origin": {
            "lon": origin_lon,
            "lat": origin_lat,
            "altM": 0.0,
        },
        "bounds": bounds,
        "layers": {
            "terrain": {
                "low": "terrain/terrain-low.glb",
                "mid": "terrain/terrain-mid.glb",
            },
            "water": "water/water.glb",
            "roads": "roads/roads.glb",
            "ambientPaths": "roads/ambient-paths.json",
            "buildings": {
                "low": "buildings/low.glb",
                "mid": "buildings/mid.glb",
            },
            "landmarks": "landmarks/registry.json",
            "buildingProvenance": "building/index.json",
        },
        "spawnPoints": {
            "overview": {
                "name": "钱江两岸天际线总览",
                "lon": 120.2285,
                "lat": 30.2305,
                "altM": 520.0,
                "headingDeg": 125,
                "pitchDeg": -22,
            },
            "walk": {
                "name": "奔竞大道 · 摩天峡谷街头漫步",
                "lon": 120.2304,
                "lat": 30.2283,
                "altM": 6.2,
                "headingDeg": 48,
                "pitchDeg": 4,
            },
            "cruise": {
                "name": "黄金水道 · 江轮甲板观景巡航",
                "lon": 120.2155,
                "lat": 30.2362,
                "altM": 13.5,
                "headingDeg": 140,
                "pitchDeg": 3,
            },
            "drone": {
                "name": "双塔月洞门 & 跨江斜拉索塔低空穿越",
                "lon": 120.2225,
                "lat": 30.2315,
                "altM": 115.0,
                "headingDeg": 55,
                "pitchDeg": -10,
            },
            "drive": {
                "name": "市心中路 · 城市干道超跑巡航",
                "lon": 120.2598,
                "lat": 30.1830,
                "altM": 7.0,
                "headingDeg": 0,
                "pitchDeg": -4,
            },
            "rafting": {
                "name": "大江快艇劈波竞速",
                "lon": 120.2142,
                "lat": 30.2342,
                "altM": 4.8,
                "headingDeg": 26,
                "pitchDeg": -5,
            },
            "xianghu": {
                "name": "湘湖跨湖桥古建山水",
                "lon": 120.2212,
                "lat": 30.1474,
                "altM": 28.0,
                "headingDeg": 40,
                "pitchDeg": -14,
            },
        },
        "stats": {
            "buildingsCount": b_summary["buildingsLow"],
            "buildingsMidCount": b_summary["buildingsMid"],
            "landmarkCutouts": b_summary["landmarkCutouts"],
            "landmarksCount": lm_count,
            "landmarkBuildingsCount": lm_building_count,
            "unmodeledOver100mCount": b_summary["unmodeledOver100mCount"],
            "heightSources": b_summary["heightSources"],
            "buildingArchetypes": b_summary["archetypes"],
            "maxBuildingHeightM": b_summary["maxHeightM"],
            "elevationRangeM": [dem_raw["stats"]["minM"], dem_raw["stats"]["maxM"]],
            "bytes": {
                "terrainLow": t_low["bytes"],
                "terrainMid": t_mid["bytes"],
                "water": w_stats["bytes"],
                "roads": r_stats["bytes"],
                "buildingsLow": b_low["bytes"],
                "buildingsMid": b_mid["bytes"],
            },
            "triangles": {
                "terrainLow": t_low["triangles"],
                "terrainMid": t_mid["triangles"],
                "water": w_stats["triangles"],
                "roads": r_stats["triangles"],
                "buildingsLow": b_low["triangles"],
                "buildingsMid": b_mid["triangles"],
            },
        },
        "license": "TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)",
        "attribution": [
            {
                "name": "OpenStreetMap contributors",
                "license": "ODbL-1.0",
                "url": "https://www.openstreetmap.org/copyright",
                "notes": "Building footprints, roads, water bodies, and waterways (WGS84).",
            },
            {
                "name": "Copernicus DEM GLO-30 (ESA / DLR / Airbus)",
                "license": "COP-DEM-GLO-30-F (Full, Free & Open)",
                "url": "https://doi.org/10.5270/ESA-c5d3d65",
                "notes": "30m elevation grid (EGM2008 orthometric height).",
            },
            {
                "name": "ESA WorldCover 2021 v200",
                "license": "CC-BY-4.0",
                "url": "https://doi.org/10.5281/zenodo.7254221",
                "notes": "10m global landcover classification used for biome terrain shading.",
            },
            {
                "name": "TheWorld Contributors (LoD3 Procedural Landmarks)",
                "license": "CC-BY-4.0",
                "url": "https://github.com/theworld-3d/theworld",
                "notes": "Hangzhou Gate, Olympic Big Lotus, Xiaoshan Civic Center, Qiantang Bridge, Xianghu Water Hub.",
            },
        ],
    }

    if config:
        for key in ("id", "adcode", "name", "nameEn", "description", "spawnPoints", "waterLevelM", "attribution",
                    "coordinateSystem", "license", "minimumBuildingAreaM2", "cbdBoxes", "scenicBoxes"):
            if key in config:
                manifest[key] = config[key]
        if "lighting" in config:
            manifest["lighting"] = config["lighting"]
        if "maxShipOffsetM" in config:
            manifest["maxShipOffsetM"] = config["maxShipOffsetM"]
        if "roadDecks" in config:
            manifest["roadDecks"] = config["roadDecks"]
        if "roadSurfaceProfiles" in config:
            manifest["roadSurfaceProfiles"] = config["roadSurfaceProfiles"]
        if args.ground_json and w_stats["bytes"] == 0:
            # An inland block may have no mapped surface water.
            manifest["layers"].pop("water", None)
        manifest["layers"]["buildingProvenance"] = "building/index.json"
        # Shared city rasters include the neighbouring districts and a halo.
        # Count only valid pixel centres inside the rendered district.
        grid = ground if args.ground_json else dem
        west, south, east, north = bounds
        x0, y0, x1, y1 = grid.sample_bounds
        dx, dy = (x1 - x0) / grid.w, (y1 - y0) / grid.h
        x = x0 + (np.arange(grid.w) + 0.5) * dx
        y = y1 - (np.arange(grid.h) + 0.5) * dy
        for margin in (0, 1):  # A subpixel extent may have only interpolation support.
            rows = (y >= south - margin * dy) & (y <= north + margin * dy)
            cols = (x >= west - margin * dx) & (x <= east + margin * dx)
            local = ground_arr[np.ix_(rows, cols)]
            local = local[np.isfinite(local) & (local != grid.nodata)]
            if local.size:
                break
        else:
            raise ValueError("No valid ground samples in or immediately adjacent to the district")
        manifest["stats"]["elevationRangeM"] = [round(float(local.min()), 4), round(float(local.max()), 4)]
        digest = hashlib.sha256()
        for path in sorted(region_dir.glob("*/*.glb")):
            digest.update(path.read_bytes())
        if lm_reg_path.exists():
            digest.update(lm_reg_path.read_bytes())
        manifest["buildId"] = "v5-" + digest.hexdigest()[:12]
    if "waterModel" in w_stats:
        manifest["waterModel"] = w_stats["waterModel"]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    total_mb = sum(manifest["stats"]["bytes"].values()) / (1024 * 1024)
    print(f"✓ Built region manifest: {manifest_path} (base layers total {total_mb:.2f} MB)")


if __name__ == "__main__":
    main()
