"""Gangli Wangjing. One survey way, including the narrow rear connection."""
import numpy as np

from .curtain import aperture, panes, terrace
from .profiles import (blades, ccw, finish, flat_jamb, lift, model, right, strip,
                       unit)
from .signs import letters


def split(q):
    """Preserve surveyed outer edges and the recess separating the high runs."""
    # Clockwise survey starts at the street corner. Two new points fall
    # exactly on the long back edge. The central link remains a lower piece.
    line = q[6]-q[7]
    def up(i):
        v = q[i]-q[i+1]
        return q[7]+line*((q[i]-q[7]) @ right(v))/(line @ right(v))
    west = np.array([q[0],q[7],up(1),q[1]])
    east = np.array([q[4],up(3),q[6],q[5]])
    link = np.array([q[2],up(1),up(3),q[3]])
    return ccw(west), ccw(east), ccw(link)


def awning(a, p, end, level, projection, doors=False):
    """Glass awning with a folded silver fascia and external tension arms."""
    v = unit(end-p)
    n = right(v)
    length = np.linalg.norm(end-p)
    count = round(length/1.41)
    line = np.linspace(p,end,count+1)
    # The leading edge inclines gently along the face, independently of grade.
    yy = np.linspace(level+.63,level-.65,count+1)
    root = lift(line, yy+.12)
    tip = lift(line+n*projection, yy)
    a['glass'].surface([root, tip])
    a['glass'].surface([root-[0,.176,0],tip-[0,.176,0]],reverse=True)
    a['skin'].surface([lift(line+n*projection, yy-.42), tip,
                       lift(line+n*(projection-.23), yy+.03)], reverse=True)
    a['pearl'].beams(root,tip,.15)
    a['skin'].beams(lift(line+n*.36, yy+1.94), tip, .083)
    if not doors:
        return
    for s in (-1, 1):
        c = (p+end)/2 + s*v*4.38
        blades(a['foyer'], c+.103*n, n, 7.94, .277, .37, 4.83)
        blades(a['post'], c+.259*n, n, 7.86, .26, 4.06, 4.97)
        blades(a['skin'], c+.38*n, n, 7.77, .123, 4.67, 4.91)
        blades(a['rail'], c+.404*n, n, 7.94, .076, 3.37, 3.51)
        blades(a['rib'], c+n*.327+np.linspace(-3.9,3.9,7)[:,None]*v,
               n,.102,.22,.32,4.77)
        for d in (-1.61, -.28, .28, 1.61):
            blades(a['skin'], c+.516*n+v*d,n,.048,.075,1.14,2.52)
        for d in (-3.94,3.94):
            blades(a['paving'],c+.227*n+v*d,n,.32,.468,.32,4.95)
        for d in (-2,0,2):
            y = level-.01-1.28*(s*4.38+d)/length+.12*(1-1.15/projection)-.176
            blades(a['light'], c+n*1.15+v*d, n, .33, .19, y-.06, y+.027)
    blades(a['paving'], (p+end)/2+1.62*n, n, 20.86, 3.44, -.33, .368)


def upper(a, q, west):
    # Two linked elements have different bay counts and a distinct roof.
    sizes = (28,28,28,28) if west else (17,53,17,53)
    a['shade'].slab(q,-2.6,.31)
    levels = np.r_[.31,5.43,np.linspace(10.24,148.31,39)]
    ring = np.vstack([np.linspace(p,q[(i+1)%4],sizes[i],endpoint=False)
                      for i,p in enumerate(q)])
    rng = np.random.default_rng(570 if west else 571)
    # Short runs of neighbouring windows share a shade setting.
    flags = rng.choice(['smoke','glass','office'],(40,len(ring)//2),
                       p=[.234, .65, .116])
    keys = np.repeat(flags,2,axis=1)
    keys[0] = 'foyer'
    keys[1] = np.where(rng.random(len(ring))>.53, 'smoke', 'foyer')
    panes(a,ring,levels,keys,spandrel=.87,projection=.118,trim=.058,
          backing='dusk',seam='rib')
    for i, p in enumerate(q):
        end = q[(i+1)%4]
        u = unit(end-p)
        n = right(u)
        count = sizes[i]
        w = np.linalg.norm(end-p)
        mid = (p+end)*.5
        lines = np.linspace(p,end,count+1)
        blades(a['post'],lines+.052*n,n,.116,.161,.28,149.93)
        blades(a['skin'],lines+.329*n,n,.189,.585,10.17,150.)
        blades(a['pearl'],lines+.619*n,n,.121,.086,10.26,149.96)
        # Operable transoms interspersed in the regular grid.
        bands = np.arange(2,39)[:,None]
        rng = np.random.default_rng(272+4*west+i)
        rows, cols = np.where(rng.random((len(bands),count))<.138)
        y = levels[rows+3]-1.87
        centres = (lines[cols]+lines[cols+1])*.5
        edge = centres+.161*n
        ledge = centres+.29*n
        d = w/count*.429*u
        a['smoke'].panels(lift(ledge-d,y),lift(ledge+d,y),
                           lift(edge+d,y+.93),lift(edge-d,y+.93),reverse=True)
        flat_jamb(a['post'],ledge-d,ledge+d,y-.061,y+.026)
        for group in range(6,39,8):
            centre = levels[group]
            blades(a['rib'],mid+.22*n,n,w,.255,centre-.195,centre+.039,cap=False)
        if i == 1 or (west and i == 0):
            awning(a, p, end, 10.07, 5.26 if i == 0 else 3.21, doors=True)
        if (west and i == 0) or (not west and i == 3):
            letters(a, '望京', mid+n*.92, n, 141.1, 5.35, pitch=1.31,
                    finish='pearl', weight=.053)
            for t in (-1,1):
                blades(a['post'],mid+n*.751,n,17.75,.231,
                       141.1+t*1.62-.118,141.1+t*1.62+.106)
    terrace(a,q,149.72,inset=.31,wall='rib',lip='skin')
    c = q.mean(0)
    t = unit(q[2]-q[1])
    n = right(t)
    if west:
        # Round platform is on the plan but no H is inferred.
        phi = np.linspace(0,2*np.pi,80,endpoint=False)[:,None]
        circle = c+15.17*(n*np.cos(phi)+t*np.sin(phi))
        a['post'].slab(circle,148.63,149.31)
        strip(a['rib'],circle,[148.79,149.48,149.48,149.24],
              [.01,.01,-.38,-.38])
    else:
        for u in (-19., 0., 19.):
            blades(a['post'], c+t*u,n,.33,23.6,148.64,148.94)
        blades(a['post'],c,n,71.,.47,148.66,148.95)
        for u, size in [(-13.,11.52),(12.7,7.89)]:
            p = c+t*u
            blades(a['rail'],p,n,size,10.46,148.47,149.42)
            blades(a['post'],p+np.linspace(-.47,.47,18)[:,None]*size*t,
                   t,10.27,.158,149.39,149.74)


def frontage(a, front, setback):
    """Low shop volume, seen on the street and in the March 2026 drone view."""
    left, right_end = front[0], front[3]
    south = -right(unit(right_end-left))
    ring = np.array([left+south*18.6, left+south*setback,
                     right_end+south*setback, right_end+south*18.6])
    a['shade'].slab(ring,-2.55,.34)
    strip(a['smoke'],ring,[.34,17.68],[0,0])
    terrace(a,ring,18.76,inset=.25,wall='post')
    for i, p in enumerate(ring):
        end = ring[(i+1)%4]
        n = right(unit(end-p))
        span = np.linalg.norm(end-p)
        mid = (p+end)/2
        line = np.linspace(p,end,round(span/1.44)+1)[1:-1]
        blades(a['post'], line+n*.09,n,.113,.216,.2,18.46)
        blades(a['skin'], line+n*.235,n,.222,.519,5.42,18.73)
        for h in [5.45, 9.6, 13.79, 17.94]:
            blades(a['rib'],mid+.179*n,n,span,.39,h-.38,h)
        if i == 2:
            awning(a,p,end,5.24,3.3)
        if i == 0 and span>18:
            awning(a,p,end,9.37,4.93)
        if i == 1:
            aperture(a,mid+n*.43,n,6.95,4.95,1.78,.34,'post')


def build(source):
    a = model()
    finish(a,'glass',(.76,.801,.826))
    finish(a,'office',(.678,.758,.772))
    finish(a,'smoke',(.43,.546,.607))
    finish(a,'dusk',(.531,.628,.689))
    finish(a,'foyer',(.361,.477,.548))
    finish(a,'skin',(.949,.963,.972))
    finish(a,'rib',(.533,.571,.603))
    west, long, link = split(source)
    upper(a,west,True)
    upper(a,long,False)
    frontage(a,west,.86)
    # The long wing has a narrow inner court, not a solid extrusion.
    shift = -right(unit(long[3]-long[0]))*14.28
    frontage(a,long+shift,1.64)
    c = link.mean(0)
    inside = link+(c-link)*.092
    a['shade'].slab(inside,-2.58,.34)
    strip(a['glass'],inside,[.34,17.63],[0.,0.])
    for h in (5.62,9.74,13.89,17.61):
        strip(a['post'],inside,[h-.36,h],[.123,.123])
    terrace(a,inside,18.68)
    return a
