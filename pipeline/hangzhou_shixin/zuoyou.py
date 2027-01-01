"""Zhenze Zuoyou: 25 and 39-storey towers and the observed street-facing retail."""
import numpy as np

from .profiles import (blades, ccw, finish, lift, model, right, strip, unit)
from .curtain import aperture, panes, terrace
from .signs import letters


def landing(a, c, t, height, radius=11.74):
    """Circular inset and H seen in the Yuelang aerial. Marking only."""
    finish(a, 'road', (.079, .255, .211))
    n = -right(t)
    phi = np.linspace(0, 2*np.pi, 72, endpoint=False)[:, None]
    radial = np.cos(phi)*t + np.sin(phi)*n
    deck = c+radial*radius
    a['road'].slab(deck, height-1.09, height-.23)
    strip(a['rib'], deck, [height-.77,height-.24], [.05,.05])
    strip(a['cast'], deck, [height-.211, height-.211], [-.71,-.94])
    # Thin markings stand slightly clear of the deck to avoid depth contention.
    for side in (-1, 1):
        blades(a['cast'], c+t*side*1.03, t, 4.4, .31, height-.242, height-.198)
        blades(a['sand'], c+t*side*3.28, t, 7.83, .134, height-.236, height-.203)
        blades(a['sand'], c+n*side*3.86, n, 6.59, .135, height-.239, height-.204)
    blades(a['cast'], c, n, 2.11, .32, height-.245, height-.2)
    blades(a['light'], c+radial[::6]*(radius-.21), n, .158, .157, height-.238, height-.15)


def services(a, q, t, height):
    c, n = q.mean(0), -right(t)
    for s in (-1,1):
        p = c+s*12.5*t-2.6*n
        blades(a['rail'], p, n, 12.07, 9.43, height-1., height-.45)
        blades(a['post'], p, n, 11.9, 9.28, height-.48, height-.31)
        blades(a['rail'], p+t*np.linspace(-5.77, 5.77, 23)[:, None],
               t, 9.02, .245, height-.33, height-.13)
    for s in (-6., 0., 6.):
        phi = np.linspace(0, 2*np.pi, 24, endpoint=False)[:, None]
        p = c+t*s-n*8.27+np.cos(phi)*t*1.78+np.sin(phi)*n*1.78
        a['shade'].slab(p, height-.98, height-.32)
        strip(a['rib'], p, [height-.82, height-.16, height-.16, height-.43],
              [0., 0., -.2, -.2])


def shops(a, ring, y, forked):
    """The Y-shaped piers stop over individual shop windows on the long block."""
    a['shade'].slab(ring, -2.51, .22)
    for i, p in enumerate(ring):
        edge = ring[(i+1)%4]-p
        n, span = right(unit(edge)), np.linalg.norm(edge)
        t = unit(edge)
        count = round(span/1.65)
        middle = (p+ring[(i+1)%4])*.5
        step = span/count
        bays = np.linspace(p, p+edge, count+1)[1:-1]
        blades(a['post'], bays+n*.097, n, .117, .28, .16, y-.22)
        span2 = np.linspace(p+t*step*.5, p+edge-t*step*.5, count)
        blades(a['rail'], middle+.27*n, n, span-.014, .59, 4.35, 5.8)
        for h in (9.21,12.85,16.49,20.13):
            blades(a['post'], middle+.163*n, n, span-.02, .42, h-.51, h+.03)
        if i == 2:
            for x in np.linspace(.14, .86, 3 if forked else 2):
                aperture(a, p+edge*x+n*.447, n, 4.47, 4.33, 2.47, .22, 'post')
            if forked:
                # Slim, paired splayed legs above each storefront sign.
                for s in (-1, 1):
                    centres = span2[2:-1:4]
                    roots = centres+t*s*.178+n*.437
                    forks = centres+t*s*step+n*.437
                    a['sand'].beams(lift(roots,5.75), lift(forks,10.6), .263)
                    blades(a['sand'], forks, n, .415, .64, 10.48, y-.08)
            else:
                blades(a['sand'], bays[::2]+.274*n, n, .449, .57, 5.83, y-.12)
            blades(a['light'], bays[::2]+.47*n, n, .68, .19, 5.74, 5.862)
        elif i != 0:
            blades(a['sand'], bays[::2]+.243*n, n, .377, .522, 5.78, y-.26)
    strip(a['smoke'], ring, [.22,y-.75], [0,0])
    terrace(a, ring, y, inset=.27)
    strip(a['rail'], ring, [y-1.12, y-.37], [.091, .091])


def build(q, high):
    q = ccw(q)
    h, num = (149.55,39) if high else (99.35,25)
    a = model()
    finish(a,'skin',(.81, .836, .807))
    finish(a,'rib',(.573, .616, .595))
    finish(a,'sand',(.69, .574, .399))
    finish(a,'office',(.47,.606,.604))
    finish(a,'glass',(.382,.573,.621))
    finish(a,'smoke',(.263,.395,.467))
    finish(a,'dusk',(.191,.282,.321))
    finish(a,'rail',(.096,.115,.116))
    finish(a,'post',(.242,.271,.263))
    a['shade'].slab(q, -2.6, .32)
    pitch = (20,22) if high else (16,42)
    count = list(pitch)*2
    window = np.vstack([np.linspace(p, q[(i+1)%4], count[i], endpoint=False)
                        for i,p in enumerate(q)])
    levels = np.r_[.32, np.linspace(6.56,h-1.46,num)]
    rng = np.random.default_rng(904 if high else 903)
    keys = rng.choice(['smoke','glass','office'], (num,len(window)), p=[.31,.57,.12])
    keys[0] = 'foyer'
    panes(a, window, levels, keys, spandrel=.86, projection=.079, trim=.077,
          seam='post')
    t = unit(q[2]-q[1])
    n = -right(t)
    for i, p in enumerate(q):
        edge = q[(i+1)%4]-p
        v = unit(edge)
        normal = right(v)
        length = np.linalg.norm(edge)
        step = length/count[i]
        mid = p+edge/2
        line = p+v*np.arange(1,count[i])[:,None]*step
        blades(a['post'], line+.103*normal, normal, .126, .26, .32, h-.67)
        blades(a['rib'], line+.284*normal, normal, .224, .44, 5.95, h-.04)
        blades(a['skin'], line+.485*normal, normal, .163, .124, 5.97, h-.06)
        # Narrow lit offices stay behind vertical returns, including at corners.
        blades(a['sand'], line[1::4]+.48*normal, normal, .217, .181, 6.08, h-.09)
        blades(a['post'], mid+.243*normal, normal, length, .52, 5.71, 6.62)
        if i == 1:
            aperture(a, mid+normal*.399, normal, 8.66, 5.82, 3.08, .32)
        if i == 2 and high:
            letters(a, '左右世界', mid+normal*.696, normal, h-4.85, 4.42,
                    pitch=1.18, finish='light', weight=.048)
        for side in (-1,1):
            frame = mid + v*(length*.5-.22)*side
            blades(a['rib'], frame+.178*normal, normal, .41, .49, .3, h)
        for k in (2, count[i]-3):
            centre = p+v*step*(k+.5)
            for row in range(k%3+3, num-1, 6):
                y = levels[row]+.19
                blades(a['rail'], centre+.103*normal, normal, step*.77, .25, y, y+1.24)
                for dy in np.arange(.09,1.19,.142):
                    blades(a['post'], centre+.24*normal, normal, step*.76, .147, y+dy, y+dy+.05)
    terrace(a,q,h,inset=.21,wall='post')
    if high:
        landing(a, q.mean(0), t, h)
    else:
        services(a, q, t, h)
    # Site plan and oblique photography show two separate street wings
    # south of the mapped towers. Leave the central pedestrian axis open.
    width = 31.62 if high else 59.34
    depth = 21.98 if high else 16.69
    c = (q[0]+q[3])*.5+n*(depth*.5+(.8 if high else 13.32))
    ring = np.array([c+t*x*width*.5+n*z*depth*.5
                     for x,z in ((-1,-1),(1,-1),(1,1),(-1,1))])
    shops(a, ring, 21.5, not high)
    return a
