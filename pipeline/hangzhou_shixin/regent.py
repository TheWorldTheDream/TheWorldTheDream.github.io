"""The two joined wings of Regent International.

A common outside perimeter below the upper terraces avoids two coincident
party walls. The short bands at each change of setback are walkable roofs,
not an independent generic penthouse laid over the final floor.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from hangzhou_west.geometry import unit
from .profiles import (blades, ccw, close, finish, flat_jamb, miters, model,
                       right, soften, strip)


def terrace(q, start, end):
    axis = unit(np.array([.82, .57]))
    cross = right(axis)
    band = Polygon([x*axis + z*cross for x, z in
                    [(start, -120), (end, -120), (end, 120), (start, 120)]])
    poly = Polygon(q).intersection(band)
    return ccw(sh.remove_repeated_points(poly, .12).exterior.coords)


def floor(a, q, lo, hi, number):
    """Set back the living-room window behind each uninterrupted balcony."""
    m = miters(q)
    strip(a['post'], q, [lo, lo+.14, lo+.21], [-1.65, .04, .04])
    strip(a['skin'], q, [lo+.21, lo+.92, lo+.99], [.04, .04, -.18])
    strip(a['light' if number % 2 == 0 else 'rib'], q,
          [lo+.73, lo+.90], [.082, .082])
    strip(a['glass'], q, [lo+.98, lo+2.01], [-.20, -.20])
    strip(a['skin'], q, [lo+2.01, lo+2.10], [-.16, -.16])
    # Recessed dark top rail, with a soffit under the next projecting slab.
    strip(a['shade'], q, [hi-.42, hi, hi], [-1.47, -1.47, .04])
    start = q - 1.50*m
    stop = np.roll(start, -1, 0)
    flat_jamb(a['smoke'], start, stop, lo+.82, hi-.38)

    # The outside corners have flush curved panes. On the straights,
    # every apartment gets its own reveal, glass door and side partition.
    b = np.roll(q, -1, 0)
    length = np.linalg.norm(b-q, axis=-1)
    curved = length < 4.0
    p = q - .19*m
    flat_jamb(a['glass'], p[curved], np.roll(p, -1, 0)[curved], lo+1.02, hi-.16)
    flat_jamb(a['rail'], p[curved], np.roll(p, -1, 0)[curved], hi-.17, hi)
    # Curved glazing follows a finer vertical joint rhythm than the balconies.
    seam = np.vstack([p[curved], .5*(p[curved] + np.roll(p, -1, 0)[curved])])
    normal = np.tile(right(unit((b - q)[curved])), (2, 1))
    flat_jamb(a['post'], seam+.035*normal-.052*right(normal),
              seam+.035*normal+.052*right(normal), lo+.98, hi-.13)
    heads = []
    for i in np.flatnonzero(~curved):
        n = max(1, round(length[i] / 7.65))
        for j in range(n):
            heads.append((i, j/n, (j+1)/n))
    seg, left, edge = np.asarray(heads).T
    seg = seg.astype(int)
    norm = right(unit((b-q)[seg]))
    half = 1/length[seg, None]
    mid = (left+edge)[:, None]*.5
    span = (edge-left)[:, None]

    def line(u, depth):
        return q[seg] + u*(b-q)[seg] + depth*norm

    def front(skin, u, v, depth, bottom, top):
        flat_jamb(a[skin], line(u, depth), line(v, depth), bottom, top)

    # Sparse warm rooms interleaved with dark bays. No time-varying seed.
    bay = np.arange(len(seg)) + 1
    rng = np.random.default_rng(581811453+number)
    fraction = rng.integers(0, 43, size=len(bay))
    exposed = (fraction % 11 < 3) | (number >= 36)
    inset = np.where(exposed, -.33, -1.39)[:, None]
    # Leave more depth at sharp convex corners.
    l = np.maximum(mid-.42*span, 1.54*half)
    r = np.minimum(mid+.42*span, 1-1.54*half)
    for mask, key in [(fraction <= 6, 'office'), (fraction > 6, 'glass')]:
        flat_jamb(a[key], line(l, inset)[mask], line(r, inset)[mask], lo+.9, hi-.51)
    front('rail', mid-.055*half, mid+.055*half, inset+.025, lo+.92, hi-.50)
    front('rib', l, r, inset+.035, hi-.67, hi-.52)

    pier = line(mid-.485*span+np.maximum(1.65*half-left[:, None], 0), -.88)
    blades(a['rib'], pier, norm, .31, 1.13, lo+.87, hi-.01, cap=False)
    front('foyer', l, l+.16*(r-l), -.29, lo+.98, hi-.15)
    front('rib', l, l+.16*(r-l), -.21, hi-.54, hi-.24)
    # Partial interior shades give the recessed apartments contrasting returns.
    # Leave the glass corner stacks untouched.
    mask = (~exposed) & (fraction > 12)
    span_shade = (r-l)*(.19+.43*rng.random((len(bay), 1)))
    left_shade = np.where((fraction % 2 == 0)[:, None], l, r-span_shade)
    flat_jamb(a['sand'], line(left_shade, -.97)[mask],
              line(left_shade+span_shade, -.97)[mask],
              rng.uniform(lo+1.02, hi-1.55, size=len(bay))[mask], hi-.69)
    flat_jamb(a['post'], line(l, -.54)[mask], line(r, -.54)[mask], hi-.82, hi-.58)
    front('post', l, r, -.09, lo+1.01, lo+1.2)
    # A second shallow rail runs along the edge of open bays.
    flat_jamb(a['rib'], line(l, -.12)[~exposed], line(r, -.12)[~exposed],
              lo+2.43, lo+2.52)
    # Infill wall between the projecting slab lips, one layer only.
    flat_jamb(a['post'], q-.28*m, np.roll(q-.28*m, -1, 0), hi-.35, hi-.01)


def entrance(a, corner, direction):
    """Two-storey portal under the re-entrant bend, hat canopy and risers."""
    out = unit(direction)
    along = right(out)
    site = corner + out*8.3

    def rect(skin, x0, x1, d0, d1, y0, y1):
        a[skin].slab([site+along*x+out*d for x, d in
                      [(x0, d0), (x1, d0), (x1, d1), (x0, d1)]], y0, y1)

    rect('shade', -14.1, 14.1, -9, .22, -.8, 10.65)
    rect('paving', -12.1, 12.1, 0, 10.1, -2.6, 1.60)
    for i in range(10):
        rect('cast', -10.75, 10.75, 10.1+.42*i, 10.52+.42*i, -.6, 1.44-.16*i)
    for s in (-1, 1):
        rect('post', s*10.1-.55, s*10.1+.55, .4, 1.42, 1.55, 8.36)
        rect('post', s*10.1-.40, s*10.1+.40, 7.1, 7.95, 1.55, 8.36)
        rect('sand', s*12.5-2, s*12.5+2, -2.2, 1.8, -.6, 10.5)
        rect('skin', s*11.65-.68, s*11.65+.68, 2, 13.9, -.5, 2.31)
        rect('light', s*10.97-.06, s*10.97+.06, 1.7, 13.7, 2.31, 2.39)
    rect('rail', -12, 12, -1.2, 9.2, 8.3, 9.41)
    rect('rib', -12.1, 12.1, -1.3, 9.35, 9.41, 9.54)
    for j in range(12):
        x = -9.48+j*1.58
        rect('foyer', x, x+1.48, .32, .53, 1.6, 8.27)
        rect('post', x+1.44, x+1.55, .29, .65, 1.61, 8.25)
    for j in range(3):
        rect('light', -9, 9, 2.1+j*2.8, 2.26+j*2.8, 8.22, 8.29)


def build(q):
    a = model()
    finish(a, 'glass', (.47, 1., .49))
    finish(a, 'foyer', (.63, 1., .54))
    finish(a, 'smoke', (.12, .24, .19))
    finish(a, 'skin', (.77, .73, .66))
    finish(a, 'light', (.97, .77, .48))
    finish(a, 'sand', (.46, .50, .51))
    finish(a, 'rib', (.55, .59, .56))
    # Source starts on the NW end, runs past the main entrance on the
    # SW flank, then along the river-facing return. Preserve its long axis.
    if len(q) != 12 or np.argmax(q[:, 0]) != 6:
        raise ValueError('The mapped Regent shell has changed; review its bays again')
    outline = soften(q, (5, 2, 5, 6, 13, 12, 4, 3, 6, 8, 12, 11),
                     (3, 2, 3, 4, 8, 8, 3, 2, 3, 4, 7, 7))
    n = miters(outline)
    a['paving'].slab(outline+.40*n, -2.75, 1.05)
    a['foyer'].wall(close(outline-.41*n), 1.05, 11.6)
    for h in (4.9, 5.55, 9.86):
        strip(a['rib'], outline, [h, h+.24], [.05, .05])
    strip(a['sand'], outline, [10., 11.62], [0, 0])
    for i, (p, end) in enumerate(zip(outline, np.roll(outline, -1, 0))):
        normal = right(unit(end-p))
        count = max(1, round(np.linalg.norm(end-p)/3.15))
        blades(a['post'], np.linspace(p, end, count, endpoint=False)-.26*n[i],
               normal, .23, .52, 1., 10.1)
    entrance(a, q[3], np.array([-.61, .79]))

    # Two commercial levels, then loft levels. Visible exterior ledges
    # follow full-height apartments, not their interior mezzanines.
    storeys = np.r_[np.linspace(11.6, 168.6, 32), np.linspace(174.5, 204., 6)]
    cuts = {34: (-88, 160), 36: (-48, 160), 38: (-6, 84)}
    profile = outline
    for f, (lo, hi) in enumerate(zip(storeys, storeys[1:]), 3):
        if f in cuts:
            a['road'].slab(profile, lo-.09, lo+.015)
            profile = terrace(outline, *cuts[f])
        floor(a, profile, lo, hi, f)
    a['skin'].slab(profile, 203.85, 204.67)
    a['road'].slab(Polygon(profile).buffer(-.48, join_style=2), 204.63, 204.74)
    strip(a['rail'], profile, [204.65, 205.68], [-.21, -.21])
    strip(a['skin'], profile, [205.68, 205.85], [-.25, -.25])

    # Recessed screens echo the curved ends, below the rail of the taller
    # wing and above the highest terrace. Roof equipment remains enclosed.
    for ring, lo in [(profile, 204.72), (terrace(outline, -83, -49), 180.4)]:
        inner = Polygon(ring).buffer(-4.1, join_style=2)
        top = lo+3.28
        a['smoke'].slab(inner, lo, top-.18)
        a['rib'].slab(inner.buffer(.14), top-.18, top)
        for r in np.asarray(inner.exterior.coords[:-1]):
            a['rib'].box(r[0], lo+1.55, r[1], .18, 3.1, .18)
    return a
