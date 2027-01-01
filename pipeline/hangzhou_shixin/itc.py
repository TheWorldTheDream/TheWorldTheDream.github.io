"""ITC: paired Yuelang Road office buildings, two distinct measured shells."""
import numpy as np

from .curtain import aperture, apron, panes, terrace
from .profiles import (blades, ccw, finish, flat_jamb, lift, mapped, miters,
                       model, right, strip, unit)


def address(a, mid, n):
    """Stone door surround with bronze reveals and a canopy between the piers."""
    t = right(n)
    aperture(a, mid+.64*n, n, 7.3, 8.45, 2.31, .95, 'sand')
    for side in (-1, 1):
        jab = mid + side*t*4.2
        blades(a['paving'], jab+.51*n, n, 1.02, 1.17, .82, 10.44)
        for shift in (-.5, .5):
            blades(a['sand'], jab+t*shift+1.07*n, n, .11, .21, .92, 10.42)
        for h in np.arange(1.97, 9.64, 1.04):
            flat_jamb(a['post'], jab+t*.48+1.107*n, jab-t*.48+1.107*n, h, h+.021)
    blades(a['paving'], mid+.52*n, n, 7.38, 1.17, 9.43, 10.44)
    blades(a['sand'], mid+1.11*n, n, 9.49, .148, 10.38, 10.52)
    blades(a['sand'], mid+1.11*n, n, 7.4, .146, 9.36, 9.47)
    for d in np.linspace(-2.7, 2.7, 7):
        blades(a['sand'], mid+.93*n+t*d, n, .055, .1, 5.84, 9.41)
    # Raised stone landing, with an actual stepped leading edge.
    blades(a['paving'], mid+2.27*n, n, 11.11, 4.52, -.7, .95)
    for i in range(7):
        blades(a['paving'], mid+(4.705+.36*i)*n, n, 11.11, .36, -.43, .81-.146*i)


def crown(a, q):
    """Four open slots over the south-west wall and an exposed service deck."""
    terrace(a, q, 96.57, inset=.37, wall='post', lip='rib')
    wall = q + miters(q)*.21
    for i, p in enumerate(wall):
        end = wall[(i+1)%4]
        vec = unit(end-p)
        n = right(vec)
        span = np.linalg.norm(end-p)
        front = i == 3
        for u in np.linspace(.85, span-.85, 5 if front else 23):
            blades(a['skin' if front else 'pearl'], p+vec*u-.44*n, n,
                   .55 if front else .34, 1.07 if front else .63, 96.41, 100.25)
        if front:
            for u in np.arange(2, span-1.5, .64):
                blades(a['rib'], p+vec*u-.73*n, n, .079, .09, 96.47, 97.65, cap=False)
            blades(a['skin'], (p+end)/2-.73*n, n, span-1.4, .16, 97.54, 97.68)
        else:
            for h in [97.45, 98.84]:
                blades(a['post'], (p+end)/2-.58*n, n, span-.3, .105, h, h+.09)
    strip(a['skin'], wall, [99.94, 99.94, 101., 101., 99.94],
          [-1.13, .11, .11, -1.13, -1.13])
    # The dark central pair of service zones and dividing access strips
    # are visible in the overhead. No implied count or layout of HVAC units.
    p = q.mean(0)
    t = unit(q[2]+q[3]-q[0]-q[1])
    n = right(t)
    for u in (-6.7, 6.7):
        c = p+t*u
        blades(a['post'], c, n, 11., 15., 95.41, 97.62)
        blades(a['shade'], c, n, 10.61, 14.7, 97.61, 97.79)
        for d in (-7.28, .0, 7.28):
            blades(a['rib'], c+n*d, n, 10.87, .18, 97.68, 97.92)
        slots = c+np.arange(-5., 5.1, .31)[:, None]*t
        blades(a['rail'], slots, n, .143, 14.31, 97.72, 97.88)
    for u in (-16., 0., 16.):
        blades(a['rib'], p+t*u, n, .53, 38.5, 95.43, 95.74)
    for u in (-11.8, 11.8):
        blades(a['rib'], p+n*u, n, 38.47, .53, 95.41, 95.76)


def build(q, wing):
    a = model()
    finish(a, 'sand', (.32, .176, .118))
    finish(a, 'glass', (.45, .64, .75))
    finish(a, 'smoke', (.27, .39, .46))
    finish(a, 'office', (.32, .48, .57))
    finish(a, 'dusk', (.15, .21, .245))
    finish(a, 'skin', (.92, .94, .95))
    q = ccw(q)  # NW (entry), NE (Yuelang), SE and SW (Shixin)
    a['cast'].slab(q, -2.6, .72)
    levels = np.r_[.72, 6.8 + 4.2*np.arange(22)]
    spans = [24, 24, 24, 28]
    bays = np.vstack([np.linspace(v, q[(i+1)%4], k, endpoint=False)
                      for i, (v, k) in enumerate(zip(q, spans))])
    rng = np.random.default_rng(909 if wing == 'east' else 908)
    keys = rng.choice(['glass', 'smoke', 'office'], (22, len(bays)), p=[.38, .51, .11])
    keys[0] = 'foyer'
    panes(a, bays, levels, keys, .94, seam='rail', projection=.066, trim=.062)
    for i, (p, count) in enumerate(zip(q, spans)):
        edge = q[(i+1)%4]-p
        t = unit(edge)
        n = right(t)
        mid = p+edge/2
        pitch = np.linalg.norm(edge)/count
        stations = p + np.arange(1, count)[:, None]*t*pitch
        # The front is a dark, recessed grille inside a bright frame.
        if i == 3:
            for side in (-1, 1):
                blades(a['skin'], mid+side*t*10*pitch+.194*n, n, .79, .57, .59, 92.82)
                blades(a['skin'], mid+side*t*13.6*pitch+.254*n, n, 1.09, .68, .61, 101.)
            blades(a['skin'], mid+.21*n, n, 20*pitch, .64, 92.18, 92.93)
            blades(a['rib'], stations+.071*n, n, .097, .18, .57, 96.06)
            blades(a['pearl'], stations[4:-4:2]+.156*n, n, .195, .32, .59, 92.24)
            for h in np.arange(7., 92., 2.1):
                blades(a['post'], mid+.109*n, n, 19.66*pitch, .161, h, h+.092, cap=False)
            for u in range(1, 6):
                blades(a['rail'], mid+.19*n, n, 19.33*pitch, .19, 93+u*.35, 93.13+u*.35)
        else:
            # Wide metal cassettes with narrow recessed glass between them.
            door = (i == 0 and wing == 'west') or (i == 2 and wing == 'east')
            cols = np.arange(1, count)
            mask = abs(cols-count/2) < 3 if door else np.zeros(count-1, bool)
            for selected, lo in ((stations[~mask], .67), (stations[mask], 10.41)):
                if not len(selected):
                    continue
                blades(a['skin'], selected+.17*n, n, pitch*.519, .41, lo, 96.78)
                # Slim recessed joints in the aluminium band, two per storey.
                heights = np.arange(1.48, 96.59, 2.1)
                heights = heights[heights > lo][:, None]
                centre = selected+.38*n
                flat_jamb(a['post'], centre-.253*t*pitch, centre+.253*t*pitch, heights, heights+.027)
                blades(a['rib'], selected+.182*n+t*.258*pitch, n, .047, .446, lo, 96.78)
            if door:
                address(a, mid, n)
            # Veneer vents at alternating technical bays.
            for k in (3, 9, 16, 21):
                centre = p + (k+.5)*pitch*t
                for h in (12., 45.6, 87.6):
                    blades(a['rail'], centre+.076*n, n, pitch*.45, .176, h, h+1.49)
                    for v in np.arange(h+.11, h+1.47, .134):
                        blades(a['post'], centre+.19*n, n, pitch*.435, .092, v, v+.055, cap=False)
    for p, m in zip(q, miters(q)):
        blades(a['pearl'], p+.06*m, unit(m), 1.27, .47, .19, 100.68)
    crown(a, q)
    return a


def podium(q):
    cores = [mapped(i, 120.251647, 30.238268) for i in (581869908, 581869909)]
    a = apron(q, cores, 14.8, 3, 'smoke')
    finish(a, 'smoke', (.33, .45, .48))
    # Only the exposed runs on Shixin and the recessed shops on Yuelang.
    # In particular, no second wall across the tower entrances.
    for i in (0, 4, 8, 10, 12):
        p, end = q[i:i+2]
        t = unit(end-p)
        n = -right(t)
        width = np.linalg.norm(end-p)
        centres = np.linspace(p, end, round(width/1.63)+1)[1:-1]
        blades(a['post'], centres+.15*n, n, .092, .38, .37, 14.43)
        blades(a['skin'], centres[::2]+.29*n, n, .35, .36, .39, 14.5)
        for h in (5.17, 9.87, 14.03):
            blades(a['post'], (p+end)/2+.162*n, n, width-.058, .47, h-.53, h+.15)
            blades(a['skin'], (p+end)/2+.343*n, n, width, .215, h, h+.16)
        if width > 20:
            blades(a['glass'], (p+end)/2+1.21*n, n, width-.43, 2.22, 4.49, 4.57)
            blades(a['rib'], (p+end)/2+2.32*n, n, width-.31, .19, 4.39, 4.64)
            blades(a['rail'], centres[1::2]+1.22*n, n, .134, 2.32, 4.38, 4.56)
    return a
