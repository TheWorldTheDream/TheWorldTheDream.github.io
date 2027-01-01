"""Zero-dependency glTF 2.0 Binary (.glb) writer with Universal Shared PBR Material Library binding.

Supports:
1. Canonical shared materials from `/materials/<material_id>/` (`albedo.png`, `normal.png`, `orm.png`, `emissive.png`)
   referenced via relative POSIX URIs — zero byte duplication across districts & landmarks, natively
   loaded by Three.js GLTFLoader, Unreal Engine 5 Interchange, Unity glTFast, Cesium 3D Tiles 1.1, and Blender!
2. Embedded PNG textures (`base_color_png`, `emissive_png`) for bespoke per-landmark textures (e.g. FIFA soccer pitch).
3. Full glTF 2.0 PBR (`baseColorTexture`, `normalTexture`, `metallicRoughnessTexture`, `occlusionTexture`, `emissiveTexture`).
"""

from __future__ import annotations

import json
import math
import os
import struct
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
MATERIALS_DIR = REPO_ROOT / "materials"


def _pad4(data: bytes, pad_byte: bytes = b"\x00") -> bytes:
    rem = len(data) % 4
    return data if rem == 0 else data + pad_byte * (4 - rem)


def encode_png_rgba(rgba: np.ndarray) -> bytes:
    """Encode an (H, W, 4) uint8 numpy array into valid PNG bytes using stdlib zlib."""
    arr = np.asarray(rgba, dtype=np.uint8)
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise ValueError("encode_png_rgba expects shape (H, W, 4) uint8")
    h, w, _ = arr.shape
    filter_col = np.zeros((h, 1), dtype=np.uint8)
    scanlines = np.hstack([filter_col, arr.reshape(h, w * 4)]).tobytes()
    compressed = zlib.compress(scanlines, level=6)

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


class MeshBuilder:
    """Accumulates triangles for a single glTF 2.0 PBR material primitive."""

    def __init__(
        self,
        name: str,
        material_id: Optional[str] = None,
        base_color: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        metallic: float = 1.0,
        roughness: float = 1.0,
        normal_scale: float = 1.0,
        occlusion_strength: float = 1.0,
        emissive: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        double_sided: bool = False,
        alpha_mode: str = "OPAQUE",
        use_vertex_color: bool = False,
        base_color_png: Optional[bytes] = None,
        emissive_png: Optional[bytes] = None,
    ) -> None:
        self.material_id = material_id or (name if (MATERIALS_DIR / name).is_dir() else None)
        self.name = self.material_id or name
        self.base_color = list(base_color)
        # When an ORM map is bound via material_id, glTF multiplies metallicFactor/roughnessFactor by texture G/B!
        has_shared_orm = bool(self.material_id and (MATERIALS_DIR / self.material_id / "orm.png").exists())
        self.metallic = float(1.0 if (has_shared_orm and metallic == 1.0) else (0.08 if (not has_shared_orm and metallic == 1.0) else metallic))
        self.roughness = float(1.0 if (has_shared_orm and roughness == 1.0) else (0.65 if (not has_shared_orm and roughness == 1.0) else roughness))
        self.normal_scale = float(normal_scale)
        self.occlusion_strength = float(occlusion_strength)
        self.emissive = list(emissive)
        self.double_sided = bool(double_sided)
        self.alpha_mode = alpha_mode
        self.use_vertex_color = bool(use_vertex_color)
        self.base_color_png = base_color_png
        self.emissive_png = emissive_png

        self.positions: List[np.ndarray] = []
        self.normals: List[np.ndarray] = []
        self.uvs: List[np.ndarray] = []
        self.colors: List[np.ndarray] = []
        self.indices: List[np.ndarray] = []
        self._vertex_count = 0

    @property
    def vertex_count(self) -> int:
        return self._vertex_count

    def add_mesh(
        self,
        pos: np.ndarray,
        idx: np.ndarray,
        nor: Optional[np.ndarray] = None,
        uv: Optional[np.ndarray] = None,
        col: Optional[np.ndarray] = None,
    ) -> None:
        pos_f = np.asarray(pos, dtype=np.float32)
        if pos_f.ndim != 2 or pos_f.shape[1] != 3 or pos_f.shape[0] == 0:
            return
        idx_u = np.asarray(idx, dtype=np.uint32).reshape(-1)
        if idx_u.size == 0:
            return

        n = pos_f.shape[0]
        if nor is None:
            nor_f = compute_vertex_normals(pos_f, idx_u)
        else:
            nor_f = np.asarray(nor, dtype=np.float32)
            lens = np.linalg.norm(nor_f, axis=1, keepdims=True)
            lens = np.where(lens < 1e-8, 1.0, lens)
            nor_f = nor_f / lens

        if uv is None:
            uv_f = np.zeros((n, 2), dtype=np.float32)
        else:
            uv_f = np.asarray(uv, dtype=np.float32)

        if self.use_vertex_color:
            if col is None:
                col_f = np.ones((n, 3), dtype=np.float32)
            else:
                col_f = np.asarray(col, dtype=np.float32)
                if col_f.ndim == 1:
                    col_f = np.broadcast_to(col_f[:3], (n, 3)).copy()
                else:
                    col_f = col_f[:, :3]
            self.colors.append(np.clip(col_f, 0.0, 1.0))

        self.positions.append(pos_f)
        self.normals.append(nor_f)
        self.uvs.append(uv_f)
        self.indices.append(idx_u + np.uint32(self._vertex_count))
        self._vertex_count += n

    def add_grid_surface(
        self,
        grid_xyz: np.ndarray,
        u_scale: float = 1.0,
        v_scale: float = 1.0,
        flip_winding: bool = False,
        color=None,
    ) -> None:
        pts = np.asarray(grid_xyz, dtype=np.float32)
        rows, cols, _ = pts.shape
        if rows < 2 or cols < 2:
            return
        pos = pts.reshape(-1, 3)
        u = np.linspace(0.0, u_scale, cols, dtype=np.float32)
        v = np.linspace(0.0, v_scale, rows, dtype=np.float32)
        UU, VV = np.meshgrid(u, v)
        uv = np.stack([UU, VV], axis=-1).reshape(-1, 2)

        ri = np.arange(rows - 1, dtype=np.uint32)[:, None]
        ci = np.arange(cols - 1, dtype=np.uint32)[None, :]
        v00 = ri * cols + ci
        v10 = v00 + 1
        v01 = v00 + cols
        v11 = v01 + 1
        if flip_winding:
            t1 = np.stack([v00, v11, v01], axis=-1)
            t2 = np.stack([v00, v10, v11], axis=-1)
        else:
            t1 = np.stack([v00, v01, v11], axis=-1)
            t2 = np.stack([v00, v11, v10], axis=-1)
        idx = np.concatenate([t1, t2], axis=-1).reshape(-1).astype(np.uint32)
        nor = compute_vertex_normals(pos, idx)
        self.add_mesh(pos, idx, nor=nor, uv=uv, col=color)

    def add_quad(
        self,
        p0,
        p1,
        p2,
        p3,
        uv0=(0.0, 1.0),
        uv1=(1.0, 1.0),
        uv2=(1.0, 0.0),
        uv3=(0.0, 0.0),
        color=None,
    ) -> None:
        v = np.array([p0, p1, p2, p3], dtype=np.float32)
        e1 = v[1] - v[0]
        e2 = v[2] - v[0]
        n = np.cross(e1, e2)
        ln = float(np.linalg.norm(n))
        if ln < 1e-8:
            return
        n = (n / ln).astype(np.float32)
        nor = np.broadcast_to(n, (4, 3)).copy()
        uv = np.array([uv0, uv1, uv2, uv3], dtype=np.float32)
        idx = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)
        col = None
        if self.use_vertex_color:
            c = (1.0, 1.0, 1.0) if color is None else color
            col = np.broadcast_to(np.array(c[:3], dtype=np.float32), (4, 3)).copy()
        self.add_mesh(v, idx, nor=nor, uv=uv, col=col)

    def add_box(
        self,
        cx: float,
        cy: float,
        cz: float,
        sx: float,
        sy: float,
        sz: float,
        yaw: float = 0.0,
        color=None,
        uv_meter_tile: float = 6.0,
        cap_bottom: bool = False,
    ) -> None:
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        cyaw, syaw = math.cos(yaw), math.sin(yaw)
        inv_tile = 1.0 / max(0.1, uv_meter_tile)

        def xf(x: float, y: float, z: float) -> Tuple[float, float, float]:
            rx = x * cyaw - z * syaw
            rz = x * syaw + z * cyaw
            return (cx + rx, cy + y, cz + rz)

        faces = [
            ((-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz), sx, sy),
            ((hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz), sx, sy),
            ((hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), sz, sy),
            ((-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz), sz, sy),
            ((-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz), sx, sz),
        ]
        if cap_bottom:
            faces.append(((-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz), sx, sz))

        for a, b, c, d, uw, vh in faces:
            u1 = uw * inv_tile
            v1 = vh * inv_tile
            self.add_quad(
                xf(*a),
                xf(*b),
                xf(*c),
                xf(*d),
                (0.0, v1),
                (u1, v1),
                (u1, 0.0),
                (0.0, 0.0),
                color=color,
            )

    def add_cylinder(
        self,
        cx: float,
        y0: float,
        cz: float,
        r_bottom: float,
        r_top: float,
        height: float,
        segments: int = 24,
        cap_top: bool = True,
        cap_bottom: bool = False,
        smooth: bool = True,
        uv_meter_tile: float = 6.0,
        color=None,
    ) -> None:
        angles = np.linspace(0.0, 2.0 * math.pi, segments + 1, dtype=np.float32)
        ca, sa = np.cos(angles), np.sin(angles)
        y1 = y0 + height
        inv_tile = 1.0 / max(0.1, uv_meter_tile)

        if smooth:
            r0 = np.stack([cx + r_bottom * ca, np.full_like(ca, y0), cz + r_bottom * sa], axis=-1)
            r1 = np.stack([cx + r_top * ca, np.full_like(ca, y1), cz + r_top * sa], axis=-1)
            grid = np.stack([r1, r0], axis=0)
            circum = math.pi * (r_bottom + r_top)
            self.add_grid_surface(
                grid,
                u_scale=max(1.0, circum * inv_tile),
                v_scale=max(0.25, height * inv_tile),
                flip_winding=True,
                color=color,
            )
        else:
            seg_w = math.pi * (r_bottom + r_top) / segments
            for i in range(segments):
                a0, a1 = float(angles[i]), float(angles[i + 1])
                p00 = (cx + r_bottom * math.cos(a0), y0, cz + r_bottom * math.sin(a0))
                p10 = (cx + r_bottom * math.cos(a1), y0, cz + r_bottom * math.sin(a1))
                p11 = (cx + r_top * math.cos(a1), y1, cz + r_top * math.sin(a1))
                p01 = (cx + r_top * math.cos(a0), y1, cz + r_top * math.sin(a0))
                self.add_quad(
                    p10, p00, p01, p11,
                    (0.0, height * inv_tile),
                    (seg_w * inv_tile, height * inv_tile),
                    (seg_w * inv_tile, 0.0),
                    (0.0, 0.0),
                    color=color,
                )

        ang_closed = angles[:-1]
        ring0 = np.stack([cx + r_bottom * np.cos(ang_closed), np.full(segments, y0), cz + r_bottom * np.sin(ang_closed)], axis=1)
        ring1 = np.stack([cx + r_top * np.cos(ang_closed), np.full(segments, y1), cz + r_top * np.sin(ang_closed)], axis=1)

        if cap_top and r_top > 1e-4:
            center = np.array([[cx, y1, cz]], dtype=np.float32)
            verts = np.vstack([center, ring1.astype(np.float32)])
            uv_r = r_top * inv_tile
            uvs = np.vstack([[[0.5, 0.5]], np.stack([0.5 + uv_r * np.cos(ang_closed), 0.5 + uv_r * np.sin(ang_closed)], axis=1)]).astype(np.float32)
            idxs = []
            for i in range(segments):
                j = (i + 1) % segments
                idxs.extend([0, j + 1, i + 1])
            nor = np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), (verts.shape[0], 1))
            self.add_mesh(verts, np.array(idxs, dtype=np.uint32), nor=nor, uv=uvs, col=color)

        if cap_bottom and r_bottom > 1e-4:
            center = np.array([[cx, y0, cz]], dtype=np.float32)
            verts = np.vstack([center, ring0.astype(np.float32)])
            idxs = []
            for i in range(segments):
                j = (i + 1) % segments
                idxs.extend([0, i + 1, j + 1])
            nor = np.tile(np.array([[0.0, -1.0, 0.0]], dtype=np.float32), (verts.shape[0], 1))
            self.add_mesh(verts, np.array(idxs, dtype=np.uint32), nor=nor, col=color)

    def add_lathe(
        self,
        cx: float,
        cz: float,
        profile_ry: List[Tuple[float, float]],
        segments: int = 32,
        ellip_x: float = 1.0,
        ellip_z: float = 1.0,
        u_scale: float = 6.0,
        v_scale: float = 2.0,
        flip_winding: Optional[bool] = None,
        color=None,
    ) -> None:
        if len(profile_ry) < 2:
            return
        if flip_winding is None:
            # Auto-orient outward: ascending Y + [0..2*pi] (cos, sin) requires flip_winding=False; descending Y requires True.
            flip_w = bool(profile_ry[-1][1] < profile_ry[0][1])
        else:
            flip_w = bool(flip_winding)
        angles = np.linspace(0.0, 2.0 * math.pi, segments + 1, dtype=np.float32)
        ca, sa = np.cos(angles), np.sin(angles)
        rows = [
            np.stack([cx + r * ellip_x * ca, np.full_like(ca, y), cz + r * ellip_z * sa], axis=-1)
            for (r, y) in profile_ry
        ]
        self.add_grid_surface(np.stack(rows, axis=0), u_scale=u_scale, v_scale=v_scale, flip_winding=flip_w, color=color)

    def add_sphere(
        self,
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
        ry_f = rx if ry is None else float(ry)
        rz_f = rx if rz is None else float(rz)
        nr = max(3, int(rings))
        ns = max(4, int(sectors))
        # Clamp 1.5e-3 rad away from +-pi/2 poles so pole triangles never collapse to zero area / inverted normals!
        phis = np.linspace(-0.5 * math.pi + 1.5e-3, 0.5 * math.pi - 1.5e-3, nr + 1, dtype=np.float32)[:, None]
        thetas = np.linspace(0.0, 2.0 * math.pi, ns + 1, dtype=np.float32)[None, :]
        cp = np.cos(phis)
        sp = np.sin(phis)
        xx = cx + rx * cp * np.cos(thetas)
        yy = np.broadcast_to(cy + ry_f * sp, xx.shape)
        zz = cz + rz_f * cp * np.sin(thetas)
        grid = np.stack([xx, yy, zz], axis=-1)
        r_avg = max(0.25, (abs(rx) + abs(ry_f) + abs(rz_f)) / 3.0)
        self.add_grid_surface(
            grid,
            u_scale=max(1.0, 2.0 * math.pi * r_avg / 6.0),
            v_scale=max(0.5, math.pi * r_avg / 6.0),
            flip_winding=False,
            color=color,
        )

    def add_torus_ring(
        self,
        cx: float,
        cy: float,
        cz: float,
        major_r: float,
        minor_r: float,
        major_seg: int = 18,
        minor_seg: int = 6,
        color=None,
    ) -> None:
        n_maj = max(6, int(major_seg))
        n_min = max(4, int(minor_seg))
        us = np.linspace(0.0, 2.0 * math.pi, n_maj + 1, dtype=np.float32)[None, :]
        vs = np.linspace(0.0, 2.0 * math.pi, n_min + 1, dtype=np.float32)[:, None]
        rr = major_r + minor_r * np.cos(vs)
        xx = cx + rr * np.cos(us)
        yy = np.broadcast_to(cy + minor_r * np.sin(vs), xx.shape)
        zz = cz + rr * np.sin(us)
        grid = np.stack([xx, yy, zz], axis=-1)
        self.add_grid_surface(
            grid,
            u_scale=max(1.0, 2.0 * math.pi * abs(major_r) / 4.0),
            v_scale=max(0.5, 2.0 * math.pi * abs(minor_r) / 2.0),
            flip_winding=False,
            color=color,
        )

    def add_frustum(
        self,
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

    def add_tube(self, p0, p1, radius: float, segments: int = 8, color=None) -> None:
        a = np.asarray(p0, dtype=np.float64)
        b = np.asarray(p1, dtype=np.float64)
        axis = b - a
        length = float(np.linalg.norm(axis))
        if length < 1e-5:
            return
        d = axis / length
        ref = np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        u = np.cross(d, ref)
        u /= np.linalg.norm(u)
        v = np.cross(d, u)
        angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
        ring0 = [a + radius * (math.cos(t) * u + math.sin(t) * v) for t in angles]
        ring1 = [b + radius * (math.cos(t) * u + math.sin(t) * v) for t in angles]
        v_len = length * 0.25
        for i in range(segments):
            j = (i + 1) % segments
            u0, u1 = i / segments, (i + 1) / segments
            self.add_quad(ring0[i], ring0[j], ring1[j], ring1[i], (u0, v_len), (u1, v_len), (u1, 0.0), (u0, 0.0), color=color)

    def add_polyline_tube(self, points: List[Tuple[float, float, float]], radius: float, segments: int = 8, color=None) -> None:
        for i in range(len(points) - 1):
            self.add_tube(points[i], points[i + 1], radius=radius, segments=segments, color=color)

    def build_arrays(self) -> Optional[Dict[str, np.ndarray]]:
        if self._vertex_count == 0 or not self.indices:
            return None
        pos = np.concatenate(self.positions, axis=0).astype(np.float32)
        nor = np.concatenate(self.normals, axis=0).astype(np.float32)
        uv = np.concatenate(self.uvs, axis=0).astype(np.float32)
        idx = np.concatenate(self.indices, axis=0).astype(np.uint32)
        if not np.all(np.isfinite(pos)):
            raise ValueError(f"Non-finite vertex positions in builder '{self.name}'")
        out: Dict[str, np.ndarray] = {"pos": pos, "nor": nor, "uv": uv, "idx": idx}
        if self.use_vertex_color and self.colors:
            out["col"] = np.concatenate(self.colors, axis=0).astype(np.float32)
        return out


def compute_vertex_normals(pos: np.ndarray, idx: np.ndarray) -> np.ndarray:
    tris = idx.reshape(-1, 3)
    v0 = pos[tris[:, 0]]
    v1 = pos[tris[:, 1]]
    v2 = pos[tris[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    nor = np.zeros_like(pos, dtype=np.float32)
    np.add.at(nor, tris[:, 0], fn)
    np.add.at(nor, tris[:, 1], fn)
    np.add.at(nor, tris[:, 2], fn)
    lens = np.linalg.norm(nor, axis=1, keepdims=True)
    bad = lens[:, 0] < 1e-8
    nor = np.where(lens < 1e-8, np.array([0.0, 1.0, 0.0], dtype=np.float32), nor / np.where(lens < 1e-8, 1.0, lens))
    if np.any(bad):
        nor[bad] = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    return nor.astype(np.float32)


def write_glb(path: Path | str, builders: List[MeshBuilder], scene_name: str = "TheWorldScene",
              compact_vertex_colors: bool = False, *, compact_indices: bool = False) -> Dict[str, int]:
    """Write MeshBuilders into a glTF 2.0 .glb with shared `/materials/` URIs and/or embedded PNGs."""
    out_path = Path(path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bin_chunks: List[bytes] = []
    byte_offset = 0
    buffer_views: List[dict] = []
    accessors: List[dict] = []
    images: List[dict] = []
    textures: List[dict] = []
    samplers: List[dict] = [
        {
            "magFilter": 9729,
            "minFilter": 9987,
            "wrapS": 10497,
            "wrapT": 10497,
        }
    ]
    materials: List[dict] = []
    primitives: List[dict] = []
    png_cache: Dict[bytes, int] = {}
    uri_cache: Dict[str, int] = {}

    total_verts = 0
    total_tris = 0

    def append_raw_bytes(raw: bytes, target: Optional[int] = None) -> int:
        nonlocal byte_offset
        padded = _pad4(raw, b"\x00")
        bv: dict = {"buffer": 0, "byteOffset": byte_offset, "byteLength": len(raw)}
        if target is not None:
            bv["target"] = target
        bv_index = len(buffer_views)
        buffer_views.append(bv)
        bin_chunks.append(padded)
        byte_offset += len(padded)
        return bv_index

    def append_texture_png(png_bytes: bytes, tex_name: str) -> int:
        if png_bytes in png_cache:
            return png_cache[png_bytes]
        bv_idx = append_raw_bytes(png_bytes, target=None)
        img_idx = len(images)
        images.append({"name": tex_name, "bufferView": bv_idx, "mimeType": "image/png"})
        tex_idx = len(textures)
        textures.append({"sampler": 0, "source": img_idx})
        png_cache[png_bytes] = tex_idx
        return tex_idx

    def append_texture_uri(abs_tex_file: Path, tex_name: str) -> int:
        rel_uri = Path(os.path.relpath(abs_tex_file.resolve(), out_path.parent)).as_posix()
        if rel_uri in uri_cache:
            return uri_cache[rel_uri]
        img_idx = len(images)
        images.append({"name": tex_name, "uri": rel_uri, "mimeType": "image/png"})
        tex_idx = len(textures)
        textures.append({"sampler": 0, "source": img_idx})
        uri_cache[rel_uri] = tex_idx
        return tex_idx

    def append_accessor(arr: np.ndarray, target: int, comp_type: int, acc_type: str, include_minmax: bool = False,
                        normalized: bool = False) -> int:
        bv_index = append_raw_bytes(arr.tobytes(), target=target)
        acc: dict = {
            "bufferView": bv_index,
            "componentType": comp_type,
            "count": int(arr.shape[0]),
            "type": acc_type,
        }
        if normalized:
            acc["normalized"] = True
        if include_minmax:
            acc["min"] = [float(x) for x in arr.min(axis=0)]
            acc["max"] = [float(x) for x in arr.max(axis=0)]
        acc_index = len(accessors)
        accessors.append(acc)
        return acc_index

    for b in builders:
        built = b.build_arrays()
        if built is None:
            continue
        pos, nor, uv, idx = built["pos"], built["nor"], built["uv"], built["idx"]
        total_verts += int(pos.shape[0])
        total_tris += int(idx.size // 3)

        mat_index = len(materials)
        pbr: dict = {
            "baseColorFactor": b.base_color,
            "metallicFactor": b.metallic,
            "roughnessFactor": b.roughness,
        }
        mat: dict = {
            "name": b.name,
            "pbrMetallicRoughness": pbr,
            "doubleSided": b.double_sided,
        }

        # 1. Shared Universal PBR Library lookup (`/materials/<material_id>/`)
        if b.material_id and (MATERIALS_DIR / b.material_id).is_dir():
            mdir = MATERIALS_DIR / b.material_id
            if (mdir / "albedo.png").exists():
                pbr["baseColorTexture"] = {"index": append_texture_uri(mdir / "albedo.png", f"{b.material_id}_albedo")}
            if (mdir / "orm.png").exists():
                orm_idx = append_texture_uri(mdir / "orm.png", f"{b.material_id}_orm")
                pbr["metallicRoughnessTexture"] = {"index": orm_idx}
                mat["occlusionTexture"] = {"index": orm_idx, "strength": b.occlusion_strength}
            if (mdir / "normal.png").exists():
                mat["normalTexture"] = {
                    "index": append_texture_uri(mdir / "normal.png", f"{b.material_id}_normal"),
                    "scale": b.normal_scale,
                }
            if (mdir / "emissive.png").exists():
                mat["emissiveTexture"] = {"index": append_texture_uri(mdir / "emissive.png", f"{b.material_id}_emissive")}
                mat["emissiveFactor"] = b.emissive if any(v > 1e-4 for v in b.emissive) else [0.85, 0.85, 0.85]
            elif any(v > 1e-4 for v in b.emissive):
                mat["emissiveFactor"] = b.emissive
        else:
            # 2. Embedded bespoke PNG fallback
            if b.base_color_png is not None:
                pbr["baseColorTexture"] = {"index": append_texture_png(b.base_color_png, f"{b.name}_albedo")}
            if b.emissive_png is not None:
                mat["emissiveTexture"] = {"index": append_texture_png(b.emissive_png, f"{b.name}_emissive")}
                mat["emissiveFactor"] = b.emissive if any(v > 1e-4 for v in b.emissive) else [1.0, 1.0, 1.0]
            elif any(v > 1e-4 for v in b.emissive):
                mat["emissiveFactor"] = b.emissive

        if b.alpha_mode != "OPAQUE":
            mat["alphaMode"] = b.alpha_mode
        materials.append(mat)

        pos_acc = append_accessor(pos, 34962, 5126, "VEC3", include_minmax=True)
        nor_acc = append_accessor(nor, 34962, 5126, "VEC3")
        uv_acc = append_accessor(uv, 34962, 5126, "VEC2")
        attrs: dict = {"POSITION": pos_acc, "NORMAL": nor_acc, "TEXCOORD_0": uv_acc}
        if "col" in built:
            if compact_vertex_colors:
                # glTF's normalized RGBA8 vertex colour is core format. An
                # opaque alpha byte keeps attributes four-byte aligned; the
                # maximum linear colour error is half an 8-bit step.
                rgba = np.full((built["col"].shape[0], 4), 255, dtype=np.uint8)
                rgba[:, :3] = np.rint(np.clip(built["col"], 0.0, 1.0) * 255).astype(np.uint8)
                attrs["COLOR_0"] = append_accessor(rgba, 34962, 5121, "VEC4", normalized=True)
            else:
                attrs["COLOR_0"] = append_accessor(built["col"], 34962, 5126, "VEC3")

        # 0xffff is reserved by glTF for primitive restart. The threshold
        # applies to this material primitive, not the entire scene.
        if compact_indices and len(pos) <= 65535:
            idx_acc = append_accessor(idx.astype('<u2'), 34963, 5123, "SCALAR")
        else:
            idx_acc = append_accessor(idx, 34963, 5125, "SCALAR")
        primitives.append({"attributes": attrs, "indices": idx_acc, "material": mat_index, "mode": 4})

    if not primitives:
        raise ValueError(f"Refusing to write empty GLB: {out_path}")

    bin_blob = b"".join(bin_chunks)
    gltf: dict = {
        "asset": {
            "version": "2.0",
            "generator": "TheWorld Multi-Engine PBR glTF Pipeline v3.0",
        },
        "scene": 0,
        "scenes": [{"name": scene_name, "nodes": [0]}],
        "nodes": [{"name": scene_name, "mesh": 0}],
        "meshes": [{"name": scene_name, "primitives": primitives}],
        "materials": materials,
        "buffers": [{"byteLength": len(bin_blob)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
    }
    if textures:
        gltf["samplers"] = samplers
        gltf["images"] = images
        gltf["textures"] = textures

    json_bytes = _pad4(json.dumps(gltf, separators=(",", ":")).encode("utf-8"), b" ")
    bin_bytes = _pad4(bin_blob, b"\x00")
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)

    with out_path.open("wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_len))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_bytes), 0x004E4942))
        f.write(bin_bytes)

    return {
        "vertices": total_verts,
        "triangles": total_tris,
        "primitives": len(primitives),
        "textures": len(textures),
        "bytes": total_len,
    }
