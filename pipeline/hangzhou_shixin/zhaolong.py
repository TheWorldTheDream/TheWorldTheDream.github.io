"""Two office/apartment slab towers above the station at Pinglan Road.

The north and south solids have their own origins. The five-storey
shopping centre is a third, perforated solid, including its curved fascia.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from .ashlar import Face
from .curtain import along
from .profiles import (SOURCES, blades, finish, lift, mapped, miters,
                       model, place, right, soften, strip, unit)
from .signs import letters

CAP = 150.
PARAPET = 141.42
PARK = 22.95
SOUTH, NORTH = 920617150, 920617151


def envelope(face, w, depth, bays, seed, badge, gate):
    box = face.box
    d = depth-.685
    span = 2*(w-2.695)
    posts = np.linspace(-span*.5,span*.5,bays+1)
    step = span/bays
    centres = posts[:-1]+.5*step
    levels = np.linspace(PARK,PARAPET,31)
    rng = np.random.default_rng(seed)
    mask = np.full((30,bays),'glass',dtype='<U6')
    mask[rng.random(mask.shape)<.17] = 'smoke'
    mask[rng.random(mask.shape)<.087] = 'office'
    mask[[6,18],:] = 'shade'  # F12, F24
    for key in np.unique(mask):
        row,col = np.where(mask==key)
        face.sheet(key,posts[col],posts[col+1],levels[row],levels[row+1],d)

    # Hinged opening vents in the dark reflection strips.
    rv,cv = np.where((mask=='smoke') & (rng.random(mask.shape)<.7))
    x,y = centres[cv],levels[rv]+2.53
    box('rail',x,y,d+.052,step-.16,.927,.118)
    box('dusk',x,y+.017,d+.131,step-.346,.773,.084)
    box('post',x,y-.419,d+.212,step-.251,.083,.211)
    box('post',0.,levels[1:-1],d+.046,span,.099,.118)
    for y in levels[[6,18]]:
        box('rail',0.,y+np.linspace(.209,3.694,9),d+.017,span,.079,.116)
        box('rail',centres,y+1.964,d+.134,.077,3.927,.197)

    # Recessed blue-green crown, white outer goalpost, continuous inner fins.
    face.sheet('dusk',-span*.5,span*.5,PARAPET,CAP-.27,d)
    box('post',posts[1:-1],(PARAPET+CAP)*.5,d+.064,.085,CAP-PARAPET,.175)
    box('post',0.,np.linspace(PARAPET,CAP-.472,5),d+.094,span,.105,.17)
    box('skin',0.,PARAPET+.026,d+.265,span,.432,.72)
    box('pearl',0.,CAP-.576,d+.441,span+.978,1.13,.944)
    box('blue',0.,CAP-1.098,d+.868,span,.21,.181)
    box('skin',0.,CAP-.238,d-.04,span,.22,1.96)
    if badge:
        letters(face.a,'国邦医药',face.point(.0,d+.471),face.n,145.494,3.91,
                1.276,weight=.055)
    mid = (PARAPET+PARK)*.5
    box('post',posts[1:-1],mid,d+.112,.384,PARAPET-PARK,.302)
    box('skin',posts[1:-1],mid,d+.279,.31,PARAPET-PARK,.546)
    box('pearl',posts[1:-1],mid,d+.543,.381,PARAPET-PARK,.138)
    box('rose',posts[1:-1],mid,d+.607,.082,PARAPET-PARK,.098)

    # Smooth glass corners stay visible beyond the paired metal ribs.
    for s in (-1.,1.):
        p = span*.5*s
        lo,hi = sorted([p,s*w])
        face.sheet('smoke',lo,hi,.31,CAP-.782,d)
        if face.n[0]:
            box('dusk',s*(w-.436),.5*(CAP-.492),d+.249,.922,CAP-1.07,.922)
        box('post',s*(w-1.391),.5*(CAP-.442),d+.03,.097,CAP-1.1,.144)
        box('post',s*(w-1.65),levels,d+.095,2.689,.093,.181)
        box('skin',p,(CAP+.31)*.5,d+.376,.847,CAP-.31,.82)
        box('pearl',p,(CAP+.33)*.5,d+.768,.723,CAP-.33,.224)
        box('blue',p-s*.345,(CAP+PARK)*.5,d+.843,.141,CAP-PARK,.124)
        box('post',p+s*.379,levels+.43,d+.419,.176,.064,.786)
        box('post',p-s*.392,levels-.06,d+.367,.176,.088,.746)
        box('skin',s*(w-1.314),CAP-.887,d+.106,2.69,.284,1.176)

    # Tower bases meet, but never fill, the cropped shopping centre deck.
    face.sheet('foyer',-span*.5,span*.5,.31,PARK,d)
    box('post',np.linspace(-span*.5,span*.5,2*bays+1),
        (PARK+.31)*.5,d+.043,.075,PARK-.31,.155)
    box('post',0.,np.linspace(1.988,PARK,10),d+.088,span,.112,.212)
    box('pearl',0.,9.62,d+.346,span,.72,.913)
    box('skin',0.,22.379,d+.218,span,.839,.764)
    box('pearl',posts[2:-1:2],16.27,d+.264,.436,12.21,.612)
    if gate:
        face.door(0.,d+.307,.315,11.856,5.62,3.93,frame='rail')
        box('skin',np.array([-6.269,6.269]),4.79,d+.254,.649,8.988,.578)
        box('rail',-8.05,4.81,d+.133,1.855,8.84,.267)
        box('post',-8.05,np.linspace(.427,9.073,43),d+.263,1.85,.081,.153)
        box('paving',0.,.285,d+1.07,13.289,.203,2.143)
        box('paving',0.,.154,d+2.365,13.485,.152,.51)


def build(q, side):
    if side=='podium':
        return podium(q)
    south = side=='south'
    a = model()
    finish(a,'glass',(.372,.73,.835))
    finish(a,'smoke',(.314,.585,.729))
    finish(a,'office',(.418,.663,.762))
    finish(a,'dusk',(.223,.463,.604))
    finish(a,'post',(.133,.207,.241))
    finish(a,'rail',(.033,.04,.058))
    finish(a,'shade',(.012,.014,.022))
    finish(a,'rose',(.872,.877,.94))
    dims = np.linalg.norm(q-np.roll(q,-1,axis=0),axis=1)
    w,d = dims.reshape(2,2).mean(0)*.5
    a['shade'].box(0.,-1.12,0.,2*w,2.96,2*d)
    for i,n in enumerate([(0,-1),(1,0),(0,1),(-1,0)]):
        envelope(Face(a,n), d if i%2 else w, w if i%2 else d, 13 if i%2 else 15,
                 1920+i+6*south, i==3 and south, i==2 if south else i==1)
    # A screened recess. The roof deck stays below the metal frame.
    ring = np.array([[-w,-d],[w,-d],[w,d],[-w,d]])
    a['paving'].slab(ring*.965,PARAPET+.36,PARAPET+1.165)
    strip(a['post'],ring,[PARAPET+.627,CAP-1.057,CAP-.884,CAP-1.339],[-.951,-.951,-.487,-.32])
    strip(a['rail'],ring,[PARAPET+.987,PARAPET+1.305,PARAPET+1.305,PARAPET+1.053],
          [-1.81,-1.81,-2.085,-2.085])
    return place(a,q[1]-q[0],q.mean(0))


def ribbon(a, curve, base):
    """Sculpt interleaved bands around the recessed two-storey entrance.

    Each band has a metal underside, a projecting rounded edge and a
    thin light reveal. In plan, the ties at both ends stop at the shafts.
    """
    deltas = miters(curve)
    # Preserve end tangents on an open arc.
    deltas[0] = right(unit(curve[1]-curve[0]))
    deltas[-1] = right(unit(curve[-1]-curve[-2]))
    dist = np.r_[0,np.cumsum(np.linalg.norm(np.diff(curve,axis=0),axis=1))]
    station = np.argmin(np.linalg.norm(curve-base,axis=1))
    t = dist-dist[station]
    weight = np.minimum(1,np.minimum(dist,dist[-1]-dist)/6)
    pulse = lambda m,sd: np.exp(-np.square((t-m)/sd))*weight
    hood = .67*pulse(1.8,7.65)-.431*pulse(-11,6.1)
    fold = 1.244*pulse(-10,6.85)-1.514*pulse(.8,6.1)+1.906*pulse(11.3,8.76)
    wedge = 1.796*pulse(.9,3.838)+.968*pulse(-7.84,4.05)
    flare = .887*pulse(-12,6.74)+1.77*pulse(11,9.31)
    def fascia(key,y,dy,depth,rim=.18):
        # Profile from glazing outwards, then back toward the deck.
        a[key].surface([lift(curve+deltas*np.asarray(off)[...,None],level)
                        for off,level in [(-.094,y), (depth-rim,y), (depth,y+.144),
                                          (depth,y+dy-.122), (depth-rim,y+dy),
                                          (-.095,y+dy)]],reverse=True)
        a['blue'].surface([lift(curve+deltas*(depth-.339)[:,None],y-.014),
                           lift(curve+deltas*(depth-.246)[:,None],y-.056)], reverse=True)
    return_depth = (.805+.438*flare)*weight+.262
    fascia('pearl',7.58+hood,1.032+.244*flare,
           return_depth+1.291*pulse(.03,8.8)+.15)
    fascia('pearl',11.761+fold-.5*wedge,1.182+wedge,
           return_depth+.73*pulse(6,7.4))
    fascia('skin',15.528+fold,1.842-.617*flare+.7*pulse(-6,4),
           return_depth+.3)
    fascia('pearl',19.678+.782*fold-.381*wedge,1.841+.7*wedge,
           return_depth+.1)
    # A tapered link between the two middle fascias. It merges into
    # the lower course to one side of the curved corner.
    p = pulse(-7.89,4.8)
    y = 12.36+fold+3.996*p
    y2 = 12.72+fold+4.89*p
    fascia('pearl',y,y2-y,return_depth+.314*p-.054)


def podium(q):
    a = model()
    finish(a,'foyer',(.189,.418,.494))
    finish(a,'glass',(.124,.356,.461))
    finish(a,'dusk',(.077,.177,.237))
    finish(a,'rail',(.058,.067,.078))
    c = np.array(SOURCES['1085498447']['ringE7']).mean(0)*1.e-7
    centers = [mapped(key,*c) for key in (NORTH,SOUTH)]
    wells = sh.union_all([Polygon(v).buffer(.34,join_style='mitre') for v in centers])
    # Order runs from the inside corner across the stepped western face.
    shell = soften(q,[7.,3.,3.91,3.32,3.26,4.521,2.,.35,.1,
                     5.87,4.15,2.63,6.12],[9,5,11,4,6,7,5,2,1,8,6,5,8])
    area = Polygon(shell).difference(wells)
    for poly in sh.get_parts(area):
        if poly.area<1.:
            continue
        a['shade'].slab(poly,-2.61,.48)
        a['glass'].slab(poly,.48,PARK-1.203,bottom=False)
        a['paving'].slab(poly,PARK-1.203,PARK-.514,bottom=False)

    # Find arcs uninterrupted by the full-height tower walls. A band may
    # not cross the footprint of either tower at the front or the rear.
    path = np.vstack([along(np.array([v,shell[(i+1)%len(shell)]]),.834)[:-1]
                      for i,v in enumerate(shell)])
    check = ~sh.contains_xy(wells.buffer(.826),path[:,0],path[:,1])
    idx = np.where(check & ~np.roll(check,1))[0]
    for i in idx:
        n = np.where(~np.roll(check,-i))[0][0]
        if n<3:
            continue
        p = np.roll(path,-i,axis=0)[:n]
        norms = right(unit(np.gradient(p, axis=0)))
        blades(a['rail'],p[::2]+.058*norms[::2],norms[::2],.083,.147,.45,PARK-1.286,cap=False)
        for height in (3.36,5.31,8.14,12.26,16.133,20.638):
            a['post'].surface([lift(p+norms*k,y) for k,y in [
                (.01,height-.116),(.139,height-.103),(.139,height+.094),(.014,height+.123)]],
                              reverse=True)
        a['skin'].surface([lift(p+norms*k,y) for k,y in [
            (.0,PARK-1.472),(.178,PARK-1.412),(.178,PARK-.014),
            (-.198,PARK-.014),(-.198,PARK-.649)]],reverse=True)
        if np.min(np.linalg.norm(p-q[2],axis=1))<5.:
            ribbon(a,p,q[2])
        else:
            for h in (8.27,12.44,16.968,21.52):
                a['pearl'].surface([lift(p+norms*k,y) for k,y in [
                    (0.,h-.78),(.469,h-.78),(.492,h+.41),(-.014,h+.43)]],reverse=True)

    lobby(a,q[2])
    return a


def lobby(a, origin):
    # The re-entrant corner of the shopping centre faces west. The
    # storey and a half high porch joins the two sweeping elevations.
    x,z = origin
    arc = np.array([[-.64,.14],[-4.14,-2.86],[-5.54,-4.03],[-7.761,-2.38],
                    [-7.263,2.83],[-6.41,5.787],[-4.762,7.48],[-1.486,6.63]])
    outline = Polygon(soften(arc+origin,[.1,.65,.76,1.44,1.287,1.087,1.31,.91],[3,6,4,7,6,7,5,6]))
    a['pearl'].slab(outline,7.474,8.326)
    a['paving'].slab(outline.buffer(.26),.15,.484)
    a['paving'].slab(outline.buffer(.642),-.05,.245)
    strip(a['skin'],np.array(outline.exterior.coords[:-1]),
          [7.547,7.596,7.688,7.723],[.01,.083,.101,-.011])
    posts = origin+[[-6.693,-1.893],[-5.27,5.651]]
    for p in posts:
        ring = p+np.stack([np.cos(np.linspace(0,np.pi*2,18)),
                           np.sin(np.linspace(0,np.pi*2,18))],axis=1)*.33
        a['pearl'].wall(ring,.4,7.517)
        a['post'].slab(Polygon(p+(ring-p)*1.081),.408,.725)
    # Back the straight sliding doors into the curved reveal.
    f = Face(a,(-1.,0.))
    mid,depth = z+1.135,-x+3.529
    f.box('foyer',mid,3.851,depth-.685,7.837,6.946,1.471)
    f.box('rail',mid,2.364,depth+.174,6.708,3.795,.249)
    f.box('glass',mid+np.arange(-1.5,2)*1.611,2.245,depth+.293,1.509,3.467,.178)
    f.box('post',mid+np.arange(-2,3)*1.611,2.255,depth+.346,.1,3.521,.164)
    f.box('pearl',mid+np.array([-1.787,-1.435,1.435,1.787]),2.081,
          depth+.446,.071,1.48,.109)
    f.box('rail',mid,4.532,depth+.296,7.091,.991,.359)
    f.box('post',mid+np.linspace(-3.841,3.841,9),6.203,depth+.124,.069,2.473,.148)
    f.box('light',mid,4.152,depth+.482,6.756,.072,.061)
    letters(a,'D+PARK',f.point(mid,depth+.517),f.n,4.658,.629,1.086,weight=.046)
    f.box('light',mid+np.linspace(-2.919,2.919,6),7.446,depth+1.725,.293,.091,.152)
