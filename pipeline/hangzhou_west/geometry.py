"""Small indexed surfaces for the West Station assembly. All dimensions are metres.

The setting-out grid follows the railway. Rotation into the Hangzhou ENU frame
is baked once per export, so both renderers and collision queries see true north.
No photographic texture, unlicensed font or map tile is used.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from build_region import LocalENU
from gltf_util import MeshBuilder, write_glb

ROOT = Path(__file__).resolve().parents[2]
REGION = ROOT / "asia/china/zhejiang/hangzhou/yuhang"
GRID = LocalENU(119.981873, 30.30074)
YAW = .0757
C, S = math.cos(YAW), math.sin(YAW)
ROTATE = np.array([[C, 0., -S], [0., 1., 0.], [S, 0., C]])
# Lock the 60 m design depth to the surveyed-map north frontage (z=173.2)
# instead of centring it on the shallower 55.5 m OSM approximation.
GATE_Z = 203.2
# Centre offsets scaled from the dimensioned phases II–IV site plan.
# Keep the plaza, transfer bridge and individual towers on the same grid.
CENTRES = {'A': (150.7, 16.6), 'B': (-150.5, 11.0), 'C': (-195.8, 108.25), 'D': (197.1, 108.)}
DATUM = 7.4
UP = np.array([0., 1., 0.])
TAU = math.tau
V = np.asarray
lin = np.linspace


def wgs(x, z):
    """OSM 1006124832/33 gap sets the centre of Cloud Valley."""
    x, z = x + 2., z - 10.4
    return [round(float(GRID.lon0 + (C*x + S*z)/GRID.m_per_lon), 9),
            round(float(GRID.lat0 - (C*z - S*x)/GRID.m_per_lat), 9)]


def unit(a):
    return a / np.maximum(1.e-12, np.linalg.norm(a, axis=-1, keepdims=True))


def xyz(x, y, z):
    return np.stack(np.broadcast_arrays(x, y, z), axis=-1)


def lift(ring, y):
    return xyz(ring[..., 0], y, ring[..., 1])


def catmull(points, intervals=5, closed=False):
    """Interpolating spline, including both end points."""
    p = V(points, float)
    q = np.vstack([p[-1], p, p[:2]]) if closed else np.vstack([p[0], p, p[-1]])
    a, b, c, d = (q[i:i+len(q)-3, None, :] for i in range(4))
    t = (np.arange(intervals)/intervals)[None, :, None]
    arc = b + .5*t*(c-a + t*(2*a-5*b+4*c-d + t*(3*b-a-3*c+d)))
    return np.vstack([arc.reshape(-1, p.shape[-1]), p[0] if closed else p[-1]])


def rounded_rect(rx, rz, r, n=5, x=0, z=0):
    arcs = []
    for i, (dx, dz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        a = lin(i, i+1, n+1)*TAU/4
        arcs.append(np.c_[x+dx*(rx-r)+r*np.cos(a), z+dz*(rz-r)+r*np.sin(a)])
    return np.vstack([*arcs, arcs[0][:1]])


def cumulative(p):
    return np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]


def at(p, distance):
    p = V(p)
    d = cumulative(p)
    return np.stack([np.interp(distance, d, a) for a in p.T], axis=-1)


class Skin(MeshBuilder):
    """A batch of panels in one shared-library finish. Columns cross rows."""

    def build_arrays(self):
        """Split hard corners without disturbing smooth spans or UV seams.

        A long member meeting a short return can pull an area-weighted
        normal through the face of the return. Do this in exported float32
        space, after rotation and (for silhouettes) the tile translation.
        """
        data = super().build_arrays()
        if not data:
            return data
        idx = data['idx'].reshape(-1, 3)
        p = data['pos'][idx].astype(float)
        face = unit(np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0]))
        if not np.all(np.linalg.norm(face, axis=1) > .99):
            raise ValueError(f'Degenerate face in {self.name}')
        dots = np.einsum('ij,ikj->ik', face, data['nor'][idx])
        rows, cols = np.where(dots < .20)
        if len(rows):
            old = idx[rows, cols]
            idx[rows, cols] = np.arange(len(old))+len(data['pos'])
            for attr in ('pos', 'uv', 'col'):
                if attr in data:
                    data[attr] = np.vstack([data[attr], data[attr][old]])
            data['nor'] = np.vstack([data['nor'], face[rows].astype('f')])
        return data

    def surface(self, rows, reverse=False, uv=None):
        rows = np.asarray(rows, dtype=float)
        n, m = rows.shape[-3:-1]
        p = rows.reshape(-1, 3)
        i = np.arange(len(p), dtype=np.int32).reshape(-1, n, m)[:, :-1, :-1].ravel()
        f = (i[:, None] + np.array([0, 1, m, 1, m+1, m])).reshape(-1, 3)
        if reverse:
            f = f[:, ::-1]
        if uv is None:
            u = np.linalg.norm(np.diff(rows, axis=-2), axis=-1).cumsum(axis=-1)
            v = np.linalg.norm(np.diff(rows, axis=-3), axis=-1).cumsum(axis=-2)
            uv = np.stack([np.concatenate([u[..., :1]*0, u], axis=-1),
                           np.concatenate([v[..., :1, :]*0, v], axis=-2)], axis=-1)/4.
        self.add_mesh(p, f, uv=V(uv).reshape(-1, 2))

    def panels(self, a, b, c, d, reverse=False):
        """One or many four-cornered faces in perimeter order."""
        self.surface(np.stack(np.broadcast_arrays(a, b, d, c), axis=-2).reshape(-1, 2, 2, 3), reverse)

    def box(self, x, y, z, w, h, d):
        """Centred boxes. All six arguments can also be arrays."""
        mid = xyz(x, y, z)
        size = xyz(w, h, d)
        corners = mid[..., None, :] + .5*size[..., None, :]*V([
            [-1, -1, -1], [1, -1, -1], [1, -1, 1], [-1, -1, 1],
            [-1,  1, -1], [1,  1, -1], [1,  1, 1], [-1,  1, 1]])
        self.surface(corners[..., [[0, 1, 3, 2], [7, 6, 4, 5], [1, 0, 5, 4],
                                   [3, 2, 7, 6], [0, 3, 4, 7], [2, 1, 6, 5]], :].reshape(-1, 2, 2, 3))

    def tube(self, path, radius, n=6, axis=None, phase=0):
        """Round or square section along one or more continuous paths."""
        p = V(path, float).reshape(-1, *V(path).shape[-2:])
        t = unit(np.gradient(p, axis=1))
        if axis is None:
            axis = np.eye(3)[np.argmin(np.abs(t).max(axis=1), axis=-1)][:, None]
        u = unit(np.cross(t, axis))
        v = np.cross(t, u)
        a = lin(phase, TAU+phase, n+1)[:, None]
        r = np.asarray(radius)[..., None, None]
        self.surface(p[..., None, :] + r*(u[..., None, :]*np.cos(a) + v[..., None, :]*np.sin(a)))

    def beams(self, a, b, radius, n=4):
        self.tube(np.stack(np.broadcast_arrays(a, b), axis=-2), radius, n, phase=math.pi/n)

    def wall(self, ring, y0, y1):
        self.surface([lift(ring, y0), lift(ring, y1)], reverse=True)

    def slab(self, outline, y0, y1, bottom=True):
        """Extrude a simple or holed x,z polygon, maintaining outward normals."""
        poly = sh.orient_polygons(outline if isinstance(outline, Polygon) else Polygon(outline))
        if not poly.is_valid:
            raise ValueError(sh.is_valid_reason(poly))
        for r in [poly.exterior, *poly.interiors]:
            self.wall(V(r.coords), y0, y1)
        parts = sh.get_parts(sh.constrained_delaunay_triangles(poly))
        p = sh.get_coordinates(parts).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
        f = np.arange(len(p)).reshape(-1, 3)
        f[sh.is_ccw(sh.get_exterior_ring(parts))] = f[sh.is_ccw(sh.get_exterior_ring(parts)), ::-1]
        self.add_mesh(lift(p, y1), f, uv=p/4)
        if bottom:
            self.add_mesh(lift(p, y0), f[:, ::-1], uv=p/4)


# Linear multipliers on the shared albedo, never a window-grid texture.
SILVER = 'mat_metal_anodized_silver'
GLASS = 'mat_glass_clear_structural'
CAST = 'mat_concrete_architectural'
STONE = 'mat_stone_granite_plaza'
# material, tint, metal factor, roughness, night multiplier
PALETTE = {
    'pearl': (SILVER, (.99, .97, .93), .20, .94, 0),
    'chalk': ('mat_shell_ptfe_perforated', (1., .99, .97), .23, 1., 0),
    'skin': (SILVER, (.72, .74, .77), .52, .94, 0),
    'rib': (SILVER, (.51, .57, .63), .57, .94, 0),
    'post': (SILVER, (.22, .28, .33), .53, 1., 0),
    'rail': (SILVER, (.105, .147, .185), .5, 1., 0),
    'shade': (CAST, (.075, .096, .12), .2, 1., 0),
    'cast': (CAST, (.88, .91, .95), .3, .89, 0),
    'paving': (STONE, (.90, .92, .93), .3, .87, 0),
    'road': (CAST, (.26, .30, .36), .2, 1., 0),
    'glass': (GLASS, (.81, .90, 1.), .52, .99, 0),
    'smoke': (GLASS, (.33, .47, .55), .44, 1., 0),
    'sky': (GLASS, (.92, 1., 1.), .37, 1., .41),
    'foyer': (GLASS, (.69, .85, .89), .27, .91, .52),
    'cell': (SILVER, (.013, .042, .097), .31, .98, 0),
    'red': (SILVER, (.96, .015, .008), .19, .98, .8),
    'light': (SILVER, (1., .92, .77), .22, .97, 1.),
    'office': (GLASS, (.48, .62, .72), .46, .97, .31),
    'dusk': (GLASS, (.22, .32, .46), .4, .94, 0),
    'amber': (SILVER, (.56, .55, .54), .42, .9, .64),
    'gold': (SILVER, (.99, .68, .36), .41, .86, .69),
    'blue': (SILVER, (.86, .91, .96), .28, .95, .98),
    'led': (SILVER, (.7, .66, .59), .45, .9, .34),
    'rose': (SILVER, (.92, .76, .81), .33, .91, .44),
    'sand': ('mat_metal_champagne_bronze', (.84, .75, .57), .36, .9, 0),
    'foliage': ('mat_foliage_canopy_lush', (.86, .94, .74), .02, 1., 0),
    'travertine': ('mat_stone_travertine_warm', (.94, .90, .84), .04, 1., 0),
}


class Assembly:
    def __init__(self):
        self.layers = {}

    def __getitem__(self, key):
        if key not in self.layers:
            mat, tone, metal, rough, gain = PALETTE[key]
            emission = (gain, .01, .003) if key == 'red' else (gain, .87*gain, .68*gain)
            if key == 'sky':
                emission = (.41*gain, .72*gain, gain)
            if key == 'blue':
                emission = (.059*gain, .27*gain, gain)
            if key == 'gold':
                emission = (gain, .49*gain, .13*gain)
            if key == 'amber':
                emission = (gain, .26*gain, .08*gain)
            if key == 'rose':
                emission = (gain, .16*gain, .56*gain)
            self.layers[key] = Skin(mat, base_color=(*tone, 1.), metallic=metal, roughness=rough,
                                    normal_scale=.27, emissive=emission, double_sided=True)
        return self.layers[key]

    def export(self, path, debug=False, *, rotation=ROTATE):
        layers = [(k, m) for k, m in self.layers.items() if m.vertex_count]
        for key, m in layers:
            m.positions = [(a @ rotation).astype('f') for a in m.positions]
            m.normals = [(a @ rotation).astype('f') for a in m.normals]
            if debug:
                print(key, m.vertex_count, sum(t.size//3 for t in m.indices))
        stats = write_glb(path, [m for k, m in layers], path.stem, compact_indices=True)
        # Explicitly disable implicit emission on the structure, PV and
        # uncommissioned office floors, even in the viewer's lighting modes.
        data = path.read_bytes()
        length, = struct.unpack_from('<I', data, 12)
        doc = json.loads(data[20:20+length])
        for slot, (k, m) in zip(doc['materials'], layers, strict=True):
            slot['emissiveFactor'] = m.emissive
            slot['extras'] = {'finish': k, 'nightGain': getattr(m, 'night_gain', PALETTE[k][-1])}
            if hasattr(m, 'night_color'):
                slot['extras']['nightColor'] = m.night_color
        block = json.dumps(doc, separators=(',', ':')).encode()
        block += b' '*(-len(block) % 4)
        rest = data[20+length:]
        size = 20+len(block)+len(rest)
        binary = struct.pack('<4sIII4s', b'glTF', 2, size, len(block), b'JSON') + block + rest
        path.write_bytes(binary)
        stats.update(bytes=size, sha256=hashlib.sha256(binary).hexdigest())
        print(path.name, stats, flush=True)
        return stats
