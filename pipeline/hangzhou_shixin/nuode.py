"""The three mapped parts of Nuode on Haoyue Road.

Tower A has an exposed round glass end between two square shoulders.
The gabled/meandering bands in some real estate images belong to another
site. Model the narrow capping screen separately, open on the roof.
"""
import numpy as np

from hangzhou_west.geometry import rounded_rect
from .curtain import panes, terrace
from .profiles import (blades, ccw, finish, flat_jamb, lift, miters,
                       model, right, soften, strip, unit)
from .signs import letters


def palette():
    a = model()
    finish(a,'foyer',(.57,.706,.645))
    finish(a,'office',(.46,.594,.695))
    finish(a,'glass',(.386,.515,.557))
    finish(a,'smoke',(.278,.355,.41))
    finish(a,'shade',(.184,.193,.196))
    finish(a,'dusk',(.11,.143,.164))
    finish(a,'rail',(.058,.068,.081))
    finish(a,'post',(.161,.192,.233))
    finish(a,'rib',(.259,.25,.23))
    finish(a,'skin',(.496,.543,.603))
    finish(a,'pearl',(.814,.832,.816))
    finish(a,'light',(.964,.958,.914))
    return a


def upper(q):
    """Straight pier bays + curved glass bay, with the two visible reveals."""
    centre = (q[5]+q[6])*.5
    cz = centre[1]+2.16
    cx = centre[0]-8.85
    angle = np.linspace(-1.15,1.15,17)
    curve = np.c_[cx+9.58*np.cos(angle),cz+9.58*np.sin(angle)]
    west = q[[0,10]]
    north = q[8,1]
    south = q[2,1]
    edge = cx+5.8
    # Preserve the contact face shared with the low link on the west.
    points = np.vstack((west, q[9], [q[8,0],north],[15.32,north],[edge,north+2.22],
                        [edge,curve[0,1]],curve,[edge,curve[-1,1]],
                        [edge,south-2.44],[16.9,south],[-12.7,south],q[1]))
    p = ccw(points)
    if not np.allclose(p, points):
        raise ValueError('Check the winding of the east bay')
    counts = np.maximum(1, np.rint(np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1)/1.46).astype(int))
    counts[-3] = 20
    ring = np.vstack([np.linspace(v, p[(i+1)%len(p)], counts[i], endpoint=False)
                      for i,v in enumerate(p)])
    return ring, np.cumsum(np.r_[0,counts]), curve


def lobby(a, p, n):
    """Point-fixed lobby glazing, drum doors and a suspended grid canopy."""
    t = right(n)
    origin = p+n*.174
    blades(a['rail'],origin+n*.298,n,8.45,.51,.26,4.63)
    for s in (-1,1):
        blades(a['foyer'],origin+n*.526+t*s*3.,n,2.18,.137,.295,4.29)
        blades(a['post'],origin+n*.611+t*s*3.,n,.071,.155,.295,4.30)
    angles = np.linspace(-np.pi*.5, np.pi*.5, 21)
    drum = origin+.59*n+1.967*(np.sin(angles[:,None])*t+np.cos(angles[:,None])*n)
    for key, lo, hi in [('post',.28,.46),('glass',.46,3.973),('rail',3.973,4.594)]:
        a[key].surface([lift(drum,lo),lift(drum,hi)],reverse=True)
    radial = unit(drum[::2]-origin-n*.59)
    blades(a['rail'],drum[::2],radial,.079,.139,.321,4.07)
    h = 8.29
    blades(a['foyer'],p+n*3.92,n,16.45,7.79,h,h+.159)
    for i in (-1,1):
        blades(a['skin'],p+n*3.92+t*8.28*i,n,.266,7.95,h-.53,h+.21)
    blades(a['skin'],p+n*7.94,n,16.81,.191,h-.53,h+.21)
    cross = p+np.arange(-4,5)[:,None]*t*1.852
    blades(a['skin'],cross+n*3.97,n,.167,7.92,h-.379,h+.047)
    blades(a['post'],p+n*np.arange(1.9,7.8,1.91)[:,None],n,16.4,.125,h-.247,h+.013)
    a['skin'].beams(lift(cross[1::2]+n*6.46,h+.14),lift(cross[1::2]+n*.128,12.74),.037,6)
    blades(a['light'], p+n*2.82,n,9.42,.134,h-.43,h-.345)


def screen(a, q, curve, roof):
    """Hollow racetrack crown, set back from the stone piers at both sides."""
    x = curve[:,0].max()-1.42
    z = np.mean(curve[:,1])
    center = (x+q[:,0].min()+2.73)*.5
    crown = rounded_rect(x-center, 9.33, 8.94, 14, center, z)[:-1]
    m = miters(crown)
    # The exposed interior has a metal return and no second roof plane.
    strip(a['smoke'], crown, [roof-1.07,154.39,154.39,roof-1.07],[0,0,-.254,-.254])
    strip(a['skin'], crown, [154.22,154.83,154.83,154.22],[.12,.12,-.354,-.354])
    strip(a['rail'], crown, [154.82,155.,155.,154.82],[.129,.129,-.362,-.362])
    for y in (149.05,150.48,151.93,153.35):
        strip(a['post'],crown,[y,y+.108],[.086,.086])
    blades(a['post'],crown+m*.072,m,.113,.227,roof-.31,154.57)
    for side in (-1.,1.):
        samples = np.linspace(center-15.57, center+15.57, 18)
        blades(a['post'],np.c_[samples,np.full_like(samples,z+side*9.4)],
               np.array([0.,side]),.132,.219,roof-.31,154.51)
    # Individually rotate the letters to follow the barrel. The long name
    # across the south face is on the stone entablature, not the rear screen.
    c = np.array([x-8.94,z])
    for t, char in zip(np.linspace(.694,-.694,4),'正凯集团'):
        n = np.array([np.cos(t),np.sin(t)])
        letters(a,char,c+n*9.42,n,152.172,3.39,finish='light',weight=.048)


def tower(q):
    a = palette()
    window, indices, curve = upper(q)
    n = miters(window)
    roof = 148.47
    a['shade'].slab(window, -2.6, .295)
    # Reported 37-storey volume. The triple-height entry replaces three
    # regular modules and is articulated by five staggered transom rows.
    levels = np.linspace(13.5,roof-2.54,35)
    rng = np.random.default_rng(581869889)
    glass = rng.choice(['glass','smoke','office'], (34,len(window)), p=[.64,.246,.114])
    glass[[11,23],indices[7]:indices[23]] = 'smoke'
    panes(a, window, levels, glass, spandrel=1.21, projection=.071, trim=.082)
    # A single curtain wall across each floor. Transoms sit clear of the
    # glass, and every main vertical member has both its metal returns.
    strip(a['foyer'],window,[.295,13.5],[0,0])
    for h in np.linspace(2.64,13.5,6):
        strip(a['post'],window,[h-.091,h,h+.012],[.067,.067,0.])
    blades(a['rail'],window+n*.07,n,.073,.18,.31,levels[-1])
    blades(a['skin'],window+n*.143,n,.044,.104,13.51,levels[-1]-.04)
    strip(a['post'], window,[13.34,13.62],[.193,.193])
    # Recessed operable upper lights in the regular office field.
    idx = np.arange(len(window))
    field = (idx>=indices[26]) & (idx<indices[27])
    rows,cols = np.where((rng.random(glass.shape)<.177) & field[None,:])
    mid = (window[cols]+window[cols+1])*.5
    normal = right(unit(window[cols+1]-window[cols]))
    t = right(normal)*.629
    flat_jamb(a['dusk'],mid+t+normal*.107,mid-t+normal*.107,levels[rows]+.08,levels[rows]+.77)
    terrace(a,window,roof,.27,'smoke','post')
    strip(a['rib'],window,[levels[-1],roof-.84],[0.,0.])
    for i in (0,2,3,4,25,26,27,28):
        p,r = window[indices[i]],window[indices[i+1]%len(window)]
        normal = right(unit(r-p))
        bays = window[indices[i]:indices[i+1]]
        heavy = i in (25,26,27)
        if i == 26:
            blades(a['rib'],(p+r)*.5+normal*.25,normal,np.linalg.norm(r-p)+.35,.735,142.91,roof-.046)
            letters(a,'诺德财富中心',(p+r)*.5+normal*.784,normal,145.74,3.01,1.155,weight=.052)
            lobby(a,(p+r)*.5,normal)
        piers = bays+normal*(.284 if heavy else .16)
        blades(a['rib'],piers,normal,.487 if heavy else .253,.698 if heavy else .462,
               13.41 if heavy else .30,roof-.13)
        blades(a['post'],piers+normal*(.35 if heavy else .234),normal,.135,.046,13.52,roof-.14)
        if heavy:
            blades(a['rib'],bays[::4]+normal*.315,normal,.694,.855,.26,13.41)
    screen(a,window,curve,roof)
    return a


def hotel(q):
    """Retain an ordinary 12-storey hotel volume pending a dated close view.

    The number of storeys is given by the conference venue. No precision
    facade/street signage or LoD3 credit from the undated Hilton gallery.
    """
    a = palette()
    r = soften(q, [7.,3.,5.,6.,0.,0.,9.,1.2], [4,2,3,3,1,1,5,2])
    a['shade'].slab(r,-2.6,.21)
    strip(a['foyer'],r,[.21,5.6],[0,0])
    strip(a['glass'],r,[5.6,51.13],[0,0])
    for y in np.linspace(5.6,50.47,12):
        strip(a['dusk'],r,[y-.57,y+.027],[.09,.09])
    terrace(a,r,52.4,inset=.21,wall='post')
    for p, end in zip(r,np.roll(r,-1,axis=0)):
        n = right(unit(end-p))
        dist = np.linalg.norm(end-p)
        piers = np.linspace(p,end,max(1,round(dist/2.27)),endpoint=False)
        blades(a['rib'],piers+n*.146,n,.367,.357,.32,51.91)
    return a


def link(q):
    """Low infill only. The two shared boundaries receive no piers."""
    a = palette()
    w = ccw(q)
    a['shade'].slab(w,-2.6,.25)
    strip(a['glass'],w,[.25,12.3],[0,0])
    terrace(a,w,13.5,.22)
    for p, end in zip(w,np.roll(w,-1,axis=0)):
        span = np.linalg.norm(end-p)
        if span > 12.:
            continue
        n = right(unit(end-p))
        piers = np.linspace(p,end,max(1,round(span/1.67)),endpoint=False)
        blades(a['post'],piers+n*.146,n,.151,.361,.27,13.07)
        for y in [5.23,9.01]:
            blades(a['rib'],(p+end)*.5+.221*n,n,span+.07,.56,y-.46,y+.06)
    return a


def build(q, wing):
    return {'a':tower, 'b':hotel, 'link':link}[wing](q)
