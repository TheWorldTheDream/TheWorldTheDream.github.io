"""Shared ENU profiles. All coordinates in metres, +X east, +Z south.

Use rings with positive signed area in X,Z. The outward horizontal normal
of the segment i -> i+1 is then (dz, -dx). No per-asset rotation at export.
"""
from pathlib import Path
import json

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from build_region import LocalENU
from hangzhou_west.geometry import Assembly, lift, unit, xyz

DATA = Path(__file__).with_name('outline.json')
SOURCES = json.loads(DATA.read_text(encoding='utf-8'))['outlines']


def mapped(oid, lon, lat):
    """Keep original way order. Some observed facade features key off it."""
    xy = LocalENU(lon, lat)
    return np.array([xy.to_xz(x / 1e7, y / 1e7)
                     for x, y in SOURCES[str(oid)]['ringE7']])


def in_parent(q, parent, *children):
    """Recover the parent datum even if its historic pivot was rounded.

    Compute differences against the child and parent in one ENU frame,
    then restore the original translation to sub-millimetre precision.
    """
    origin = np.mean(SOURCES[str(parent)]['ringE7'],axis=0)*1e-7
    delta = q - mapped(parent,*origin)
    shift = delta.mean(0)
    if np.max(np.abs(delta-shift))>.001:
        raise ValueError(f'Recheck outline and registration of {parent}')
    return [mapped(oid,*origin)+shift for oid in children]


def ccw(q):
    poly = sh.orient_polygons(Polygon(q))
    if not poly.is_valid:
        raise ValueError(sh.is_valid_reason(poly))
    return np.asarray(poly.exterior.coords[:-1])


def close(q):
    return np.vstack((q, q[0]))


def right(q):
    return np.stack((q[..., 1], -q[..., 0]), -1)


def miters(q):
    """Exact corner displacements for a unit-wide, constant offset ribbon."""
    n = right(unit(np.roll(q, -1, axis=0) - q))
    both = (n + np.roll(n, 1, axis=0)) * .5
    return both / np.sum(both**2, axis=1, keepdims=True)


def soften(q, cut, steps):
    """Fillet convex or re-entrant corners by specified tangent distances."""
    chunks = []
    for i, v in enumerate(q):
        a = q[i-1] - v
        b = q[(i+1) % len(q)] - v
        dist = min(cut[i], .45*np.linalg.norm(a), .45*np.linalg.norm(b))
        if not dist:
            chunks.append([v])
            continue
        a, b = unit(a), unit(b)
        c = (a + b) * dist/(1 + a @ b)
        p = dist * a - c
        r = dist * b - c
        angle = np.arctan2(p[0]*r[1] - p[1]*r[0], p @ r)
        t = np.linspace(0, angle, steps[i]+1)[:, None]
        chunks.append(v + c + np.cos(t)*p - np.sin(t)*right(p))
    return ccw(np.vstack(chunks))


def strip(skin, q, y, offsets):
    """Sections go up & out, around the ring. Build returns as geometry."""
    n = miters(q)
    skin.surface([lift(close(q + n*d), h) for d, h in zip(offsets, y, strict=True)],
                 reverse=True)


def flat_jamb(skin, start, end, lo, hi):
    """Vertical quads, vectorised over bays."""
    skin.panels(lift(start, lo), lift(end, lo), lift(end, hi), lift(start, hi),
                reverse=True)


def blades(skin, mid, normal, width, depth, low, high, cap=True):
    """Rectangular fins with actual returns and optional closed ends."""
    a = right(normal)*(.5*width)
    b = normal*(.5*depth)
    corners = np.stack([mid-a-b, mid+a-b, mid+a+b, mid-a+b, mid-a-b], axis=-2)
    skin.surface(np.stack([lift(corners, low), lift(corners, high)], axis=-3), reverse=True)
    if cap:
        skin.panels(*[lift(corners[..., i, :], low) for i in range(4)])
        skin.panels(*[lift(corners[..., i, :], high) for i in reversed(range(4))])


def finish(a, key, tint):
    """Tint only this assembly. Retain the library's named four-channel material."""
    a[key].base_color = [*tint, 1.]


def model():
    return Assembly()


def place(a, along, centre):
    """Place a facade study on its surveyed long axis, preserving handedness."""
    x, z = unit(np.asarray(along))
    frame = np.array([[x, 0, z], [0, 1, 0], [-z, 0, x]])
    for skin in a.layers.values():
        skin.positions = [(p @ frame + lift(centre, 0)).astype('f') for p in skin.positions]
        skin.normals = [(n @ frame).astype('f') for n in skin.normals]
    return a
