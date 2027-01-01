"""Blossom Century Center. Model each child footprint and the actual remainder
of the enclosing way separately. Coordinates retain the small skew of the site.
"""
import numpy as np
from shapely.geometry import Polygon

from .baoyi import context
from .curtain import aperture, apron, panes, terrace
from .profiles import (blades, ccw, finish, flat_jamb, in_parent, lift,
                       miters, model, right, strip, unit)
from .signs import letters

MAIN, ANNEX, BASE = 605026698, 605026700, 605026699
CAP = 150.
SCREEN = 140.47
PUBLIC = 21.89


def edges(q):
    """Set back the broad piers. The curved corner continues past the vents."""
    q = ccw(q)
    q = q-.477*miters(q)
    for prev, vertex, nxt in zip(np.roll(q,1,0),q,np.roll(q,-1,0)):
        direction = unit(nxt-vertex)
        tangent = 4.27
        a = vertex+unit(prev-vertex)*tangent
        b = vertex+direction*tangent
        t = np.linspace(0.,1.,6)[:,None]
        w = t*(1.-t)*1.41421356
        curve = (a*(1.-t)**2+vertex*w+b*t**2)/((1.-t)**2+w+t**2)
        end = nxt-direction*tangent
        count = 6 if np.linalg.norm(nxt-vertex)>39.5 else 5
        yield curve, np.linspace(b,end,count+1)


def wall(a, face, levels, seed):
    tangent = unit(face[-1]-face[0])
    n = right(tangent)
    indices = np.arange(len(face)-1)
    wide = len(face)==7
    total = np.linalg.norm(face[-1]-face[0])
    bay = total/len(indices)
    centre = (face[0]+face[-1])*.5
    y = levels[5:-1]
    spacing = (SCREEN-PUBLIC)/35
    # Each bay consists of three opening lights. Slender bronze jambs turn
    # inwards behind the tall outer limestone posts.
    blades(a['travertine'],face+n*.153,n,.88,.608,PUBLIC-.07,SCREEN+.445)
    for d in (-1,1):
        blades(a['sand'],face+n*.274+tangent*d*.434,n,.093,.236,PUBLIC,SCREEN+.37)
    blades(a['rail'],face+n*.329,n,.088,.212,PUBLIC+.041,SCREEN-.25)
    for at in [1/3,2/3]:
        blades(a['post'],face[:-1]+tangent*bay*at+n*.097,n,
               .087,.234,PUBLIC,SCREEN)
    # Awnings occupy only the central sash. Most remain shut. Restrict
    # visible openings to one per bay and keep both plant rows solid.
    j,k = np.indices((35,len(indices)))
    opened = ((j*11+k*13+j*k*3+seed*17)%31<7) & (j!=8) & (j!=23)
    mid = face[k[opened]]+tangent*bay*.5
    hinge = y[j[opened]]+2.27
    l = mid-tangent*(bay/6-.071)+n*.044
    r = mid+tangent*(bay/6-.071)+n*.044
    flat_jamb(a['rail'],l,r,hinge-.83,hinge)
    a['smoke'].panels(lift(l+n*.327,hinge-.626),lift(r+n*.327,hinge-.626),
                      lift(r,hinge),lift(l,hinge),reverse=True)
    a['rib'].beams(lift(l+n*.332,hinge-.65),lift(r+n*.332,hinge-.65),.047,4)
    # Recessed dark ventilation slots at floors 14 and 29. Retain the
    # clear, continuous blue corner at either side of the slot.
    for h in levels[[13,28]]:
        split = h+np.linspace(.176,spacing-.21,10)
        flat_jamb(a['post'],face[0]+n*.141,face[-1]+n*.141,split,split+.1)
    transom = y+1.01
    flat_jamb(a['rib'],face[0]+n*.039,face[-1]+n*.039,transom,transom+.074)
    # Stone joints lie in front of the pale surface, set back from the two
    # edge mouldings. Small soffits throw an actual shadow at the sill.
    dy = np.arange(PUBLIC+1.27,SCREEN-.8,1.51)
    flat_jamb(a['sand'],face[:,None]+n*.481-tangent*.431,
              face[:,None]+n*.481+tangent*.431,dy,dy+.034)
    for h in [PUBLIC, SCREEN-6.07, SCREEN-3.03]:
        blades(a['travertine'],centre+n*.095,n,total,.49,h-.338,h+.143)
    for p,r in zip(face[:-1],face[1:]):
        x = (p+r)*.5
        blades(a['cast'],x+.18*n,n,bay-.66,.257,SCREEN-1.5,SCREEN+.021)
        for d in [-.218, .218]:
            blades(a['travertine'],x+tangent*d*bay+n*.176,n,
                   .236,.397,SCREEN-6.,SCREEN+.322)
    if wide:
        for y in [SCREEN-3.14,SCREEN-1.76]:
            blades(a['post'],centre+n*.58,n,18.78,.148,y-.097,y+.097)
        letters(a,'宝盛股份',centre+.788*n,n,SCREEN-2.26,3.76,pitch=1.221,
                finish='light',weight=.057)

    # The shop fronts start at the same datum as the freestanding wings.
    # Leave the two middle bays open behind the main entrance canopy.
    door = wide and n[1]<0
    for i,p in enumerate(face):
        central = door and i==3
        blades(a['travertine'],p+n*.302,n,1.44,.825,5.6 if central else .263,PUBLIC)
        blades(a['sand'],p+n*.669,n,.227,.184,5.6 if central else .263,PUBLIC)
    blades(a['travertine'],centre+n*.29,n,total,.59,4.86,5.55)
    blades(a['travertine'],centre+n*.21,n,total+.65,.773,PUBLIC-2.09,PUBLIC+.54)
    for i,(p,r) in enumerate(zip(face[:-1],face[1:])):
        x = (p+r)*.5
        for d in [-.172,.172]:
            blades(a['rail'],x+bay*tangent*d+n*.103,n,.132,.239,.39,PUBLIC-1.78)
        for j in [1,2,3]:
            h = levels[j]-1.22
            flat_jamb(a['post'],p+n*.071,r+n*.071,h,h+.117)
        if (i+seed)%2==0:
            blades(a['skin'],x+n*.622,n,bay-.89,.18,PUBLIC-1.91,PUBLIC-1.77)
    if door:
        aperture(a,centre+n*.653,n,2*bay-1.53,7.79,5.42,low=.273,finish='rail')


def main(q):
    a = model()
    for key, tint in [
        ('glass',(.55,.691,.839)), ('smoke',(.375,.501,.618)),
        ('office',(.68,.763,.818)), ('rail',(.104,.149,.192)),
        ('travertine',(.663,.572,.477)), ('cast',(.687,.578,.478)),
        ('sand',(.702,.495,.321)), ('post',(.178,.217,.269)),
    ]:
        finish(a,key,tint)
    for key, gain, tint in [
        ('blue',1.46,(.233,.291,1.)), ('office',4.3,(1.,.712,.487)),
        ('foyer',5.82,(1.,.695,.38)), ('light',.69,(.831,.894,1.)),
    ]:
        a[key].night_gain = gain
        a[key].night_color = tint
    levels = np.r_[.29,5.27,9.59,13.69,17.79,np.linspace(PUBLIC,SCREEN,36)]
    sections = list(edges(q))
    parts = []
    masks = []
    rng = np.random.default_rng(605026698)
    for i,(corner,face) in enumerate(sections):
        points = np.vstack([np.linspace(p,r,4)[:-1] for p,r in zip(face[:-1],face[1:])])
        pieces = np.vstack((corner[:-1],points))
        parts.append(pieces)
        mask = np.full((40,len(pieces)),'glass',dtype='<U6')
        edits = rng.random(mask.shape)
        mask[edits<.17] = 'smoke'
        mask[edits<.083] = 'office'
        mask[:5,5:] = np.where(edits[:5,5:]<.57,'foyer','smoke')
        mask[[13,28],5:] = 'rail'
        masks.append(mask)
        wall(a,face,levels,i)
        for p,r in zip(corner[:-1],corner[1:]):
            n = right(unit(r-p))
            blades(a['post'],p+n*.084,n,.157,.245,.29,SCREEN+.18)
            blades(a['rib'],p+n*.204,n,.074,.076,PUBLIC,SCREEN+.19)

    outline = np.vstack(parts)
    a['shade'].slab(outline,-2.62,.29)
    strip(a['cast'],outline,[.092,.275,.299],[.41,.41,0.])
    panes(a,outline,levels,np.column_stack(masks),spandrel=.683,
          seam='rib',projection=.075,trim=.056)
    # Slotted rooftop enclosure with a continuous folded lip and a lower
    # deck. The same ring of corners turns the lower glazed parapet.
    strip(a['rail'],outline,[SCREEN-.06,SCREEN+.15,SCREEN+.15],
          [.189,.189,-.58])
    m = miters(outline)
    roof = outline-m*.493
    strip(a['smoke'],roof,[SCREEN+.15,CAP-1.37],[0.,0.])
    for p,r in zip(roof,np.roll(roof,-1,0)):
        n = right(unit(r-p))
        blades(a['post'],p+n*.152,n,.24,.39,SCREEN+.14,CAP-.067)
        blades(a['blue'],p+n*.365,n,.136,.061,SCREEN+.369,CAP-.241)
    for y in np.arange(SCREEN+.77,CAP-.28,.813):
        strip(a['rib'],roof,[y,y+.086],[.141,.141])
    terrace(a,roof,CAP,.236,'rail','skin')
    return a


def secondary(q):
    a = context(q,100.,28,'glass','travertine')
    finish(a,'glass',(.471,.571,.731))
    finish(a,'travertine',(.702,.523,.348))
    return a


def podium(q):
    children = in_parent(q,BASE,MAIN,ANNEX)
    if min(Polygon(q).intersection(Polygon(child)).area/Polygon(child).area
           for child in children)<.999:
        raise ValueError('Parent datum has moved, check both shaft openings')
    a = apron(q,children,23.,4,'smoke')
    finish(a,'travertine',(.728,.568,.393))
    # The two street runs are between the ends of the tower footprints.
    # One corner of this outline abuts the tower wall, not the road.
    for i,j in [(1,2),(2,3),(5,6),(6,7)]:
        start, end = q[i], q[j]
        axis = unit(end-start)
        n = -right(axis)
        width = np.linalg.norm(end-start)
        cells = round(width/4.37)
        posts = np.linspace(start+.832*axis,end-.832*axis,cells+1)
        blades(a['travertine'],posts+n*.237,n,1.16,.621,.39,21.92)
        blades(a['post'],(posts[1:]+posts[:-1])*.5+n*.097,n,.108,.147,.39,21.17)
        for level in (5.11,19.92):
            blades(a['travertine'],(start+end)*.5+n*.14,n,
                   width-.68,.603,level-.63,level+.87)
    return a
