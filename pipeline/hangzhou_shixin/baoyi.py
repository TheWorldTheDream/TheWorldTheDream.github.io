"""Baoyi Centre, Minhe Road. The four staggered arms follow the two mapped plans.

Do not expand the arms into a rectangular core, or raise the rear/front
commercial wings to tower height. In each arm the end bay has a different
rhythm, with a narrow grille occupying the internal corner.
"""
import numpy as np
from shapely.geometry import Polygon

from .curtain import terrace
from .profiles import (blades, ccw, finish, flat_jamb, lift, miters, model,
                       right, strip, unit)
from .signs import letters

B, A = 605026701, 605026702
FRONT, REAR = 1085498449, 1085498448


def segment(a, start, end, heights, side, arm, tall):
    direction = unit(end-start)
    n = -right(direction)  # clockwise source
    span = np.linalg.norm(end-start)
    h = heights[-1]
    # Only a very narrow band is visible in the deep corner. Keep the
    # back of the shaft behind every louvre, including in the roof view.
    if side == 'long':
        vent = min(3.48, span*.099)
        finish_at = end
        end = end-direction*vent
        a['shade'].wall(np.array([finish_at, end]), .27, h)
        y = np.arange(.98, h-.21, .34)
        l = finish_at+n*.096
        r = end+n*.096
        a['post'].surface(np.stack((lift(np.array([l, r]), y[:,None]),
                                    lift(np.array([l, r])+n*.139, y[:,None]+.092)),1),
                          reverse=True)
        for p in [finish_at-.16*direction, (finish_at+end)*.5, end+.17*direction]:
            blades(a['post'], p+n*.203, n, .126, .29, .29, h)
        span -= vent

    count = round(span/2.14)
    if side == 'tip':
        count = 5
    elif side == 'return':
        count = max(4,round(span/1.8))
    # On the end walls, a wider pier is set just behind the thinner projecting blade.
    pitch = span/count
    points = np.linspace(start,end,count+1)
    centers = (points[1:]+points[:-1])*.5
    if side == 'long':
        # The logo runs along the part that extends past the other tower.
        chinese = arm == (2 if tall else 3)
        if chinese or arm == (3 if tall else 0):
            c = .69*start+.31*end
            y = h-4.13
            blades(a['travertine'],c+n*.445,n,18.9,.194,y-2.13,y+2.13)
            letters(a,'保亿中心' if chinese else 'Boee',c+n*.78,n,y,3.84,
                    pitch=1.178,finish='red',weight=.051 if chinese else .076)
    # Fold one corner post at the start of each run. Share it with the
    # preceding run rather than doubling the faces of the same post.
    portal = side == 'tip' and arm in (0, 2)
    sill = 4.39 if portal else .37
    pier = .88 if side=='long' else .47
    fins = points[1:-1]+n*.154
    blades(a['travertine'],fins,n,pier,.475,sill,h+2.24)
    blades(a['skin'],start+.078*n,n,.563,.619,.36,h+2.24)
    for sign in (-1, 1):
        edge = fins+direction*sign*(pier*.5+.012)+n*.039
        blades(a['post'],edge,n,.061,.218,sill,h-.057)
    # Stone bed joints, broken only by the drawn-back windows.
    amounts = np.arange(sill+.87,h-.5,1.24 if side=='long' else 1.78)
    a['post'].surface(np.stack((
        lift(fins[:,None,None,:]+.252*n+np.array([-1.,1.])[:,None]*.498*pier*direction,amounts[:,None]),
        lift(fins[:,None,None,:]+.253*n+np.array([-1.,1.])[:,None]*.498*pier*direction,amounts[:,None]+.029)),
        axis=-3),reverse=False)
    if side == 'tip':
        blades(a['rib'],fins+.23*n,n,.263,.368,sill,h)
        blades(a['pearl'],fins+.43*n,n,.127,.168,12.,h)
        for ceiling in heights[3::2]:
            blades(a['skin'],(start+end)*.5+.26*n,n,span+.093,.515,ceiling-.227,ceiling+.057)
            blades(a['light'],centers+.368*n,n,pitch-.46,.16,ceiling-.386,ceiling-.195)
    f, j = np.indices((len(heights)-1,count))
    lo, hi = heights[f], heights[f+1]
    lit = ((j//3*31+f*7+arm*23+j//2*f)%29 < 6) | ((f+arm*7)%17==4)
    occupied = np.where(lit,'office',
                        np.where((f*11+j//2*13+arm)%19 < 4,'smoke','glass'))
    # In the lowest bays three storeys of tall glass sit inside
    # a triple-height entrance hall. No floor-spanning base prism.
    occupied[:3] = np.where((j[:3]+arm)%4==0,'glass','foyer')
    spandrel = np.where(f<3,.157,.91 if side=='tip' else .734)
    for key in np.unique(occupied):
        k = occupied == key
        flat_jamb(a[key], points[j[k]+1],points[j[k]],lo[k],(hi-spandrel)[k])
    flat_jamb(a['rail'],points[j+1],points[j],hi-spandrel,hi)

    # Narrow opening lights below the transom. End elevation has
    # double-height cassettes and a projecting sun ledge every other row.
    ledges = hi-spandrel-.715
    if side == 'tip':
        mask = (f%2==0) & (f>=3)
        flat_jamb(a['post'],points[j[mask]+1]+n*.092,points[j[mask]]+n*.092,
                  ledges[mask],ledges[mask]+.069)
    else:
        flat_jamb(a['post'],points[j+1]+n*.054,points[j]+n*.054,ledges,ledges+.061)
    # Continuous transoms stop at the returns. Each one is recessed behind
    # its stone piers, so a single quad replaces dozens of coplanar pieces.
    for dy, line in [(.029,(hi-spandrel)[:,0]),(.009,hi[:,0]-.046)]:
        flat_jamb(a['rib'],end+n*dy,start+n*dy,line-.041,line+.026)
    if portal:
        entrance(a,start,end,n,direction)


def entrance(a, start, end, n, direction):
    """Deep pale-stone surround and cylindrical revolving entry below."""
    c = (start+end)*.5
    for d in [-1,1]:
        jamb = c+direction*d*4.23
        blades(a['cast'],jamb+.494*n,n,1.13,.857,.35,12.49)
        blades(a['post'],jamb+.93*n,n,.071,.066,.355,12.48)
    blades(a['cast'],c+.496*n,n,9.57,.875,11.99,12.54)
    blades(a['post'],c+.33*n,n,8.36,.61,4.04,4.41)
    blades(a['light'],c+.641*n,n,7.36,.044,4.11,4.18)
    # The cylindrical enclosure sits in front of the inner glazing line.
    center = c+n*.72
    t = np.linspace(-np.pi*.5, np.pi*.5, 31)
    door = center+1.68*(np.cos(t)[:,None]*n+np.sin(t)[:,None]*direction)
    a['rail'].slab(Polygon(door),.22,.433)
    a['skin'].slab(Polygon(door),3.74,4.044)
    for arc in (door[:11],door[-11:]):
        a['glass'].wall(arc[::-1],.433,3.74)
        a['skin'].beams(lift(arc[::5],.41),lift(arc[::5],3.852),.061,8)
    for sign in (-1.,1.):
        p = c+direction*sign*2.82+n*.679
        blades(a['foyer'],p,n,1.92,.18,.431,3.91)
        blades(a['skin'],p,n,.086,.49,.44,4.05)
        blades(a['post'],p+n*.155,n,1.83,.051,1.55,1.624)
    a['skin'].beams(lift(center,.38),lift(center,3.93),.106,12)
    edge = center+direction*1.067+n*1.07
    flat_jamb(a['glass'],center,edge,.44,3.74)
    a['skin'].beams(lift(edge,.45),lift(edge,3.81),.049)


def build(q, wing):
    if wing not in ('a','b'):
        raise ValueError(wing)
    tall = wing == 'b'
    height, floors = (180.,43) if tall else (100.,25)
    a = model()
    finish(a,'glass',(.412,.812,.646))
    finish(a,'office',(.61,.824,.769))
    finish(a,'smoke',(.455,.692,.682))
    finish(a,'foyer',(.562,.794,.752))
    finish(a,'post',(.225,.202,.167))
    finish(a,'rail',(.143,.182,.182))
    finish(a,'travertine',(.771,.735,.674))
    a['office'].night_gain = 4.74
    a['foyer'].night_gain = 5.31
    a['red'].night_color = (1.,.061,.012)
    a['light'].night_gain = 2.51
    a['light'].night_color = (.993,.921,.754)
    # Despite the apparent rotational symmetry, each source has an extra
    # vertex on a different arm. Retain the measured corner positions.
    outline = np.delete(q,10 if tall else 4,axis=0)
    if (outline.shape!=(12,2) or Polygon(outline).exterior.is_ccw or
            not Polygon(outline).is_valid):
        raise ValueError('Pinwheel plan changed')
    inset = outline-.452*miters(outline[::-1])[::-1]
    podium = ccw(inset)
    a['shade'].slab(podium,-2.62,.352)
    strip(a['cast'],podium,[.072,.164,.416,.427],[.447,.48,.48,.101])
    levels = np.r_[.416,4.75,9.35,np.linspace(13.95,height-2.31,floors-2)]
    # Start at the projecting end and return round the inside corner.
    for arm in range(4):
        i = 3*arm
        for j,side in enumerate(('long','return','tip')):
            segment(a,inset[i+j],inset[(i+j+1)%12],levels,side,arm,tall)
    # The roof is recessed behind the rims of the four arms.
    # Vent strips run continuously behind the same piers as the glass.
    strip(a['rail'],podium,[height-2.31,height-1.27],[0.,0.])
    terrace(a,podium,height,.21,'rail','skin')
    for p,d in zip(inset,np.roll(inset,-1,axis=0)):
        n = -right(unit(d-p))
        for y in np.arange(height-2.09,height-.15,.208):
            flat_jamb(a['post'],d+n*.133,p+n*.133,y,y+.088)
    return a


def context(q, height, floors, tone='glass', stone='travertine'):
    """Single low-cost shell for a measured footprint awaiting a dated view.

    Keep the actual recesses, set all floors to the source count and restrict
    returns to the outside. Use plain spandrels and piers, no guessed logo,
    plant room, canopy or roof silhouette.
    """
    a = model()
    finish(a,'travertine',(.671,.65,.585))
    finish(a,'glass',(.453,.732,.665))
    a['office'].night_gain = 2.5
    shape = ccw(q)
    face = shape-.379*miters(shape)
    a['shade'].slab(face,-2.62,.287)
    strip(a['cast'],face,[.09,.37,.37],[.32,.32,0.])
    if floors == 3:
        levels = np.array([.37,4.75,9.35,height-1.37])
    else:
        levels = np.r_[.37,4.75,9.35,np.linspace(13.95,height-1.37,floors-2)]
    for i,(p,r) in enumerate(zip(face,np.roll(face,-1,0))):
        n = right(unit(r-p))
        width = np.linalg.norm(r-p)
        cols = max(1,round(width/(4.33 if floors==3 else 2.63)))
        # One wall per storey in the supporting wings.
        for j,(lo,hi) in enumerate(zip(levels,levels[1:])):
            lit = (i*31+j*7)%13 in [2,7]
            flat_jamb(a['office' if lit else tone],p,r,lo,hi-.58)
            flat_jamb(a['post'],p,r,hi-.58,hi)
        blades(a[stone],np.linspace(p,r,cols+1)[:-1]+.083*n,n,
               .69 if floors==3 else .795,.493,.36,height-.081)
        if floors==3:
            blades(a['post'],(p+r)*.5+.11*n,n,width,.216,4.72,4.89)
    terrace(a,face,height,.197,'rail','skin')
    return a


def retail(q):
    return context(q,13.95,3)
