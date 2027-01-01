"""WECAN serviced apartments (T1 and T3), next to the eastern retail street.

The apartment fins stop at the glass end bays. The 26 above-ground levels
include the taller two-level base, not two additional floors over the mall.
Local +z points to the canal. Each of the two surveys has its own axis.
"""
import numpy as np

from .efc import Building, Face
from .efc_live import BLOCKS
from .geometry import V, lin, lift, rounded_rect

ROOF = 94.6
CROWN = 100.
LOBBY = 11.6
BANDS = lin(LOBBY, ROOF, 25)
STEP = BANDS[1] - BANDS[0]


def half_dims(name):
    return V(BLOCKS[name])*.5


# Stroke centre lines in a 6x10 unit cell. Simple fabricated capitals,
# independent of any typeface, photograph or operator's logo file.
STROKES = {
    'A': ['003A60', '1454'], 'C': ['6A1A09011060'], 'E': ['6A0A0060', '0555'],
    'I': ['303A'], 'M': ['000A356A60'], 'N': ['000A606A'],
    'O': ['105061695A1A090110'], 'P': ['000A5A69665505'],
    'R': ['000A5A69665505', '2560'], 'S': ['6A1A0906155564615000'],
    'T': ['0A6A', '3A30'], 'U': ['0A011050616A'],
    'V': ['0A306A'], 'X': ['006A', '0A60'],
}


def letters(f, text, mid, y, scale, d):
    a, b = [], []
    for index, ch in enumerate(text):
        if ch.isspace():
            continue
        for path in STROKES[ch]:
            coords = V([int(q, 11) for q in path]).reshape(-1, 2)
            u = (index-(len(text)-1)/2)*9.1 + coords[:, 0]-3
            pts = f.pt(mid+u*scale, y+(coords[:, 1]-5)*scale, d)
            a.extend(pts[:-1])
            b.extend(pts[1:])
    f.a['light'].beams(V(a), V(b), .94*scale)


def facade(f, half, name, rng):
    """Grouped vision panes, backpans, reveals and horizontal blades."""
    south = name == 'T1'
    end_width = (4.43 if south else 3.87) if not f.side else 2.67
    count = (12 if south else 14) if not f.side else (5 if south else 6)
    arm = half-end_width
    # The metallic sill turns the corner behind a flush end panel.
    limit = half - .024
    line = lin(-arm, arm, count+1)
    div = lin(-arm, arm, 2*count+1)
    mid = (line[1:]+line[:-1])/2
    width = line[1]-line[0]
    levels = BANDS[:-1]
    choices = rng.choice(['dusk', 'glass', 'smoke', 'office'], (len(levels), count),
                         p=[.22, .14, .50, .14])
    # Curtains vary per room, independently of the continuous exterior fins.
    for finish in ['dusk', 'glass', 'smoke', 'office']:
        i, j = np.where(choices == finish)
        if len(i):
            f.pane(finish, line[j], line[j+1], levels[i]+.77, levels[i]+STEP-.12, -.34)
    f.bar('rail', 0., levels+.34, -.31, 2*arm, .947, .125)
    f.bar('smoke', 0., levels+.39, -.231, 2*arm, .761, .052)
    f.bar('post', div, (LOBBY+ROOF)*.5, -.24, .078, ROOF-LOBBY, .207)
    main = line[1:-1]
    f.bar('rail', main, (LOBBY+ROOF)*.5, -.113, .12, ROOF-LOBBY, .16)
    f.bar('post', 0., levels+STEP-.58, -.212, 2*arm, .079, .14)
    # Short nested opening lights sit behind the projected edge. The flange,
    # folded metal cap and brackets all cast separate shadows at street level.
    f.bar('rail', 0., levels+.79, -.036, arm*2+.15, .16, .873)
    f.bar('rib', 0., levels+.84, .396, arm*2+.15, .097, .054)
    f.bar('post', 0., levels+STEP-.086, -.14, arm*2, .18, .39)
    f.bar('rail', mid, levels[:, None]+.54, .01, .09, .4, .54)
    f.bar('post', mid+.24*width, levels[:, None]+STEP-.30, -.21,
          width*.43, .095, .102)
    for s in [-1, 1]:
        lo, hi = sorted((s*arm, s*limit))
        f.pane('dusk' if f.side else 'glass', lo, hi, LOBBY-.08, ROOF, -.108)
        f.bar('rail', .5*(lo+hi), levels+.34, -.044, hi-lo, .79, .14)
        f.bar('rib', s*arm, .5*(LOBBY+ROOF), -.032, .12, ROOF-LOBBY, .692)
        f.bar('rail', s*(limit-.052), .5*(LOBBY+ROOF), -.067, .17, ROOF-LOBBY, .22)
        f.bar('post', lin(lo, hi, 5)[1:-1], .5*(LOBBY+ROOF), -.05, .072, ROOF-LOBBY, .149)
        f.bar('post', (lo+hi)*.5, levels+STEP-.09, -.034, hi-lo, .14, .16)
        if not f.side:
            # The narrow side blade stacks just beyond the dark corner.
            f.bar('post', s*(arm+.53), levels+1., .014, .91, .08, .331)
            f.bar('rib', s*(limit-.043), (CROWN+LOBBY)*.5, .036, .118, CROWN-LOBBY, .145)
            f.bar('led', s*(limit-.04), (CROWN+LOBBY)*.5, .119, .081, CROWN-LOBBY, .053)
    # A recessed plant screen with a narrow standing seam at every bay.
    f.pane('dusk', -limit, limit, ROOF-.2, CROWN-.1, -.15)
    fins = lin(.12-half, half-.12, int(half*2/.435))
    f.bar('post', fins, (CROWN+ROOF)/2, -.03, .096, CROWN-ROOF, .321)
    f.bar('rail', 0., V([ROOF+.11, CROWN-.115]), -.01, 2*half, .23, .452)
    if not f.side:
        f.bar('sand', fins[::3], (CROWN+ROOF)/2, .147, .05, CROWN-ROOF-.33, .069)
    if not f.side and f.s == 1:
        # The southern long-lens view shows a second inscription on the
        # tower behind T1. The earlier side view also shows the last letters.
        centre = 4.93 if south else 4.21
        for y, w in [(98.22, 15.18), (96.04, 24.76)]:
            f.bar('rail', centre, y, .259, w, .16, .275)
        letters(f, 'MARRIOTT', centre, 98.25, .196, .487)
        letters(f, 'EXECUTIVE APARTMENTS', centre, 96., .129, .469)


def entry(a, rx, rz, name):
    """Double-height east door set inside the footprint, facing the side road."""
    south = name == 'T1'
    e = Face(a, True, 1, rx)
    w = 7.81 if south else 6.94
    reach = 5.12 if south else 4.31
    for side, s, half, offset in [(False, 1, rx, rz), (False, -1, rx, rz),
                                  (True, 1, rz, rx), (True, -1, rz, rx)]:
        f = Face(a, side, s, offset)
        door = side and s == 1
        spans = [(-half, -w), (w, half)] if door else [(-half, half)]
        for lo, hi in spans:
            f.pane('foyer', lo, hi, .27, 11.31, -.42)
            c, width = (lo+hi)*.5, hi-lo
            f.bar('post', lin(lo, hi, int(width/1.45)+1), 5.72, -.34, .118, 11.18, .216)
            f.bar('rib', c, V([3.82, 6.02, 8.85, 11.04]), -.28, width, .178, .237)
            f.bar('rail', c, 6.04, -.127, width, .473, .474)
        f.bar('post', 0., LOBBY-.24, -.24, 2*half, .47, .57)
        if not door:
            f.bar('rail', lin(.26-half, half-.26, 4 if side else 8),
                  5.72, -.214, .479, 11.24, .419)
    # Returns, paired entrance leaves and a glazed transom over the doors.
    for s in (-1, 1):
        e.bar('post', s*w, 5.79, -.905, .391, 11.49, 1.81)
        e.bar('sand', s*w, 4.64, .028, .213, 8.67, .122)
        e.bar('rail', s*2.91, 2.46, -.82, .24, 4.53, 1.57)
        e.bar('sand', s*2.91, 2.48, -.012, .146, 4.4, .113)
    e.pane('foyer', -w, w, .3, LOBBY-.37, -1.61)
    e.bar('sand', lin(-w, w, 11), 5.9, -1.54, .125, 11.09, .18)
    e.bar('post', 0., V([4.45, 8.77]), -1.52, 2*w, .127, .248)
    e.bar('sand', 0., 4.62, -.87, 6.15, .288, 1.93)
    e.bar('foyer', V([-2.1, -.7, .7, 2.1]), 2.38, -.13, 1.38, 3.98, .072)
    e.bar('sand', lin(-2.8, 2.8, 5), 2.38, -.053, .073, 4.02, .131)
    handles = V([-1.562, -1.238, 1.238, 1.562])
    e.bar('post', handles, 1.79, .085, .065, 1.42, .076)
    e.bar('post', handles[:, None], V([1.161, 2.419]), .007, .083, .06, .217)
    e.bar('sand', 0., V([.486, 1.61, 3.49]), .012, 5.61, V([.21, .054, .067]), .096)
    e.bar('led', 0., 4.48, .098, 5.66, .077, .092)
    e.bar('paving', 0., .188, reach/2-.92, 2*w+1.26, .349, reach+1.99)
    # Rolled canopy: a row of scalloped soffit panels over the drop-off.
    bays = 6 if south else 5
    edges = lin(-w-.4, w+.4, bays+1)
    t = lin(0., 1., 13)
    z = (edges[:-1, None]+np.diff(edges)[:, None]*t)
    y = (8.04 if south else 7.3) + (.244 if south else .143)*np.sin(np.pi*t)
    for j in range(bays):
        a['sand'].surface([e.pt(z[j], y, -1.64), e.pt(z[j], y, reach)])
        a['rail'].surface([e.pt(z[j], y, reach), e.pt(z[j], y.max()+.317, reach)])
    e.bar('post', 0., y.max()+.42, reach/2-.84, 2*w+.96, .21, reach+1.71)
    e.bar('led', 0., y.max()+.39, reach+.046, 2*w+.93, .105, .085)
    e.bar('rail', edges, y.min()+.19, reach/2-.79, .098, .52, reach+1.68)
    x = lin(.18, reach-.26, 11)
    for k in (2, 5, 7, 10):
        e.bar('light', z[:, k, None], y[k]-.017, x, .062, .065, .061)
    # The small raised kerbs follow the canopy and leave the door centre open.
    for s in (-1, 1):
        edge = rounded_rect(reach/2, .58, .53, 10, rx+reach/2+.27, s*(w+1.1))
        a['paving'].slab(edge, -1., .64)
        a['led'].tube(lift(edge, .497), .064)
    e.bar('paving', 0., -.203, reach+.71, 2*w+.88, .835, .92)
    e.bar('rib', 0., .212, reach+1.146, 2*w+.88, .022, .06)
    e.bar('rail', 0., .389, .7, 5.91, .041, .941)
    e.bar('rib', 0., .416, lin(.25, 1.15, 13), 5.86, .024, .019)


def plant(a, name, rx, rz):
    # Leave a recessed roof below the perimeter louvres. The mechanical
    # footprints are estimates from the earlier aerial, not HVAC specifications.
    a['rib'].box(0., ROOF-.18, 0., 2*rx-.34, .37, 2*rz-.34)
    for s in (-1, 1):
        a['rail'].box(0., ROOF+.43, s*(rz-1.), 2*rx-1.9, .91, .169)
        a['rail'].box(s*(rx-1.), ROOF+.43, 0., .174, .91, 2*rz-1.86)
    bx = -3.43 if name == 'T1' else 2.17
    a['post'].box(bx, 96.26, 0., 12.11, 3.52, 7.06)
    a['skin'].box(bx, 98.08, 0., 12.32, .27, 7.24)
    a['rail'].box(lin(bx-5., bx+5., 17), 98.397, 0., .21, .42, 6.34)
    for s in (-1, 1):
        x = s*lin(rx-10.67, rx-3.16, 4)
        z = -s*2.32
        a['post'].box(x, 95.65, z, 1.99, 2.27, 3.26)
        a['skin'].box(x, 96.83, z, 2.13, .16, 3.39)
        a['rail'].box(x[:, None], 96.997, z+lin(-1.38, 1.38, 13), 1.83, .19, .11)
        a['post'].box(0., 95.026, s*(rz-3.51), 1.53*rx, .84, 1.11)
        a['rib'].box(lin(-.72*rx, .72*rx, 14), 95.034, s*(rz-3.51), .213, .921, 1.26)


def apartment(name):
    a = Building(name)
    rx, rz = half_dims(name)
    rng = np.random.default_rng(2181 if name == 'T1' else 2183)
    a['cast'].box(0., -1.16, 0., 2*rx, 3.01, 2*rz)
    a['post'].box(0., LOBBY*.5, 0., .83*rx, LOBBY, .82*rz)
    a['rail'].box(0., LOBBY-.17, 0., 2*rx-.32, .41, 2*rz-.32)
    entry(a, rx, rz, name)
    for side in (False, True):
        for sign in (-1, 1):
            facade(Face(a, side, sign, rx if side else rz), rz if side else rx, name, rng)
    plant(a, name, rx, rz)
    return a
