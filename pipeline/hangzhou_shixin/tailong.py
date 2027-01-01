"""The folding corners of the bank at the Benjing Avenue junction.

The tower is independent from the south annex and is reconstructed from the
four measured wall lines. Each diagonal is the intersection of two moving
jambs. Change the chamfer width, never scale the entire floor plate.
"""
import numpy as np
from shapely.geometry import Polygon

from .curtain import apron, terrace
from .profiles import (blades, ccw, close, finish, flat_jamb, in_parent,
                       lift, miters, model, right, strip, unit)
from .signs import letters

BANK, ANNEX = 605026697, 1019977194
HEIGHT = 197.65
PLANT = 187.13
BASE = 24.61
LEVELS = np.r_[.35,6.11,10.73,15.37,19.99,np.linspace(BASE,PLANT,39)]
REFUGE = (12,28)


def plan(q):
    rect = ccw(q)
    if rect.shape!=(4,2) or not 1460.<Polygon(q).area<1500.:
        raise ValueError('Inspect the replacement footprint for Tailong Bank')
    return rect-.343*miters(rect)


def ring(rect, y):
    # The middle floors are almost square. The upper facets open over
    # the last 18 storeys and touch the crown. A scaled-down fold at
    # the other end stops just above the banking hall.
    start = LEVELS[24]
    amount = .98+14.8*max(0.,(y-start)/(HEIGHT-start))**1.48
    amount += 5.17*max(0.,1.-y/LEVELS[12])**1.65
    u = unit(np.roll(rect,-1,axis=0)-rect)
    return np.stack([rect-amount*np.roll(u,1,axis=0),rect+amount*u],axis=1).reshape(-1,2)


def interval(low, high, fraction):
    return low+fraction*(high-low)


def storey(a, rect, i, lo, hi):
    lower, upper = ring(rect,lo),ring(rect,hi)
    trim = .36 if i < 5 else .97
    vent = i+1 in REFUGE
    seam = interval(lower,upper,1-trim/(hi-lo))
    e = miters(seam)
    # Each ribbon has folded edges and a thin silver sill. There is no
    # inner square prism behind the oblique corner panels.
    a['dusk'].surface([lift(close(seam),hi-trim),lift(close(upper),hi)],reverse=True)
    a['rib'].surface([lift(close(seam),hi-trim-.041),
                      lift(close(seam+.141*e),hi-trim+.01),
                      lift(close(seam+.141*e),hi-trim+.131),
                      lift(close(seam),hi-trim+.163)],reverse=True)
    for k in range(8):
        j = (k+1)%8
        l,r = lower[k],lower[j]
        t,b = seam[k],seam[j]
        n = right(unit(r-l))
        # Single ribbons meet on both inclined seams of a corner.
        width = (np.linalg.norm(r-l)+np.linalg.norm(b-t))*.5
        count = max(1,round(width/1.775))
        X = np.linspace(l,r,count+1)
        Y = np.linspace(t,b,count+1)
        m = np.arange(count)
        if vent:
            mask = np.where((m%5)<4,'shade','smoke')
        elif i<3:
            mask = np.where((m+k)%6==0,'glass','foyer')
        else:
            # Unequal groups of neighbouring bays share one office.
            # Use a local reproducible seed to avoid a diagonal light grid.
            rng = np.random.default_rng([BANK,int(i),k])
            rooms = np.cumsum(rng.random(count)<.43)
            lit = rng.random(count+1)[rooms]<.156
            mask = np.where(lit,'office','glass' if k%2 else 'smoke')
        for key in np.unique(mask):
            ix = mask==key
            a[key].panels(lift(X[:-1][ix],lo),lift(X[1:][ix],lo),
                          lift(Y[1:][ix],hi-trim),lift(Y[:-1][ix],hi-trim),reverse=True)
        if count>1:
            a['post'].beams(lift(X[1:-1]+n*.034,lo),
                            lift(Y[1:-1]+n*.034,hi-trim),.046 if i>=5 else .078)
        if vent:
            for f in np.linspace(.109,.935,10):
                start, end = interval(l,t,f),interval(r,b,f)
                y = interval(lo,hi-trim,f)
                flat_jamb(a['rail'],start+n*.128,end+n*.128,y,y+.103)
        if i>=5 and not vent and k%2:
            f = 1.04/(hi-trim-lo)
            flat_jamb(a['post'],interval(l,t,f)+n*.042,interval(r,b,f)+n*.042,lo+1.,lo+1.061)
    # A continuous rail traces the return from the street all the way
    # round the two sides of the folding corner to the roof sill.
    a['skin'].beams(lift(lower+.166*miters(lower),lo),lift(upper+.166*miters(upper),hi),
                    .112,6)


def sign(a, rect):
    height = 191.97
    q = ring(rect,height)
    # The road-facing facet, where the sign can be read in the survey.
    k = np.argmax(rect[:,0]-rect[:,1])*2
    p,r = q[k:k+2]
    normal = right(unit(r-p))
    c = (p+r)/2
    for h in [height-1.05,height+.82]:
        blades(a['post'],c+normal*.469,normal,16.,.196,h-.081,h+.081)
    letters(a,'泰隆银行',c+normal*.72,normal,height,3.08,pitch=1.21,weight=.056)


def build(q):
    a = model()
    for key,tint in [('glass',(.485,.719,.857)), ('smoke',(.354,.619,.792)),
                     ('office',(.529,.758,.866)), ('foyer',(.481,.69,.812)),
                     ('dusk',(.289,.51,.648)), ('post',(.278,.347,.423))]:
        finish(a,key,tint)
    a['office'].night_gain = 3.86
    a['foyer'].night_gain = 4.15
    a['light'].night_gain = .73
    a['light'].night_color = (.861,.927,1.)
    rect = plan(q)
    ground = ring(rect,LEVELS[0])
    a['shade'].slab(ground,-2.63,LEVELS[0])
    strip(a['skin'],ground,[.1,.365,.387],[.311,.311,-.026])
    for i,(bottom,top) in enumerate(zip(LEVELS,LEVELS[1:])):
        storey(a,rect,i,bottom,top)
    # Crown continues the same profile. The deck stays entirely behind
    # the light screen even along its four cut corners.
    height = HEIGHT-1.37
    sill, rim = ring(rect,PLANT), ring(rect,height)
    a['smoke'].surface([lift(close(sill),PLANT),
                        lift(close(rim),height)],reverse=True)
    a['skin'].beams(lift(sill+.166*miters(sill),PLANT),lift(rim+.166*miters(rim),height),.112,6)
    for y in np.linspace(PLANT+.24,height-.23,8):
        p = interval(sill,rim,(y-PLANT)/(height-PLANT))
        strip(a['rib'],p,[y,y+.129],[.123,.119])
    terrace(a,rim,HEIGHT,.27,'rail','skin')
    sign(a,rect)
    return a


def podium(q):
    child, = in_parent(q,ANNEX,BANK)
    a = apron(q,[child],BASE,5,'glass')
    finish(a,'glass',(.457,.717,.785))
    # The flanking entrance is much lower than the tower. Only the
    # mapped, outward edge gets pilasters. Never wrap the internal cut.
    for i in [0,1,2,3,7]:
        p,r = q[i],q[(i+1)%len(q)]
        n = -right(unit(r-p))
        count = max(3,round(np.linalg.norm(r-p)/2.18))
        posts = np.linspace(p,r,count+1)[:-1]
        blades(a['skin'],posts+n*.143,n,.25,.421,4.87,BASE-.043)
        blades(a['post'],posts+n*.239,n,.093,.278,5.11,BASE-.097)
    return a
