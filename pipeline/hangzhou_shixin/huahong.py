"""Huahong Metropolitan Center, paired three-wing towers on Minhe Road.

Work in the unrotated XZ frame of each source way. The glass line, each
balcony return, roof and setback are sections through the same three
drums. No stacked cylinders and no intersecting internal tower prisms.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from hangzhou_west.geometry import catmull
from .curtain import along, panes
from .profiles import (SOURCES, blades, ccw, close, finish, flat_jamb, lift,
                       mapped, miters, model, right, strip, unit)

# Actual offsets between way centres in the district frame. Tower W owns
# its own shaft only. Tower E carries the connecting three-storey wing.
CENTRES = np.array([49.88,55.21])
AXIS = np.array([unit(CENTRES), -right(unit(CENTRES))])
GROUND_ROOF = 14.42
LEVEL = 3.4
CREST = 102.
ARC = 16
STEP = 34
COUNT = STEP*3


def palette():
    a = model()
    finish(a, 'office', (.846,.924,.982))
    finish(a, 'glass', (.641,.775,.835))
    finish(a, 'smoke', (.293,.421,.516))
    finish(a, 'foyer', (.482,.606,.665))
    finish(a, 'dusk', (.189,.271,.36))
    finish(a, 'post', (.231,.286,.301))
    finish(a, 'rail', (.099,.115,.141))
    finish(a, 'skin', (.791,.792,.735))
    finish(a, 'pearl', (.974,.946,.88))
    finish(a, 'rib', (.416,.488,.54))
    finish(a, 'sand', (.84,.656,.437))
    finish(a, 'gold', (.82,.548,.309))
    finish(a, 'amber', (.72,.527,.348))
    # Light is concentrated at the sill of the backlit folded screens.
    # A high gain on each alternating facet reads as luminous stripes.
    a['amber'].night_gain = .112
    a['amber'].emissive = (.112,.037,.009)
    a['gold'].night_gain = .285
    a['gold'].emissive = (.285,.153,.034)
    finish(a, 'paving', (.293,.347,.361))
    return a


def profile(q):
    # Fit the centre of each round end just inside the most distant vertex.
    radii = np.array([8.81,8.47,8.39])
    phi = np.deg2rad([-26.,87.,206.])
    centres = q[[9,5,0]] + np.array([[-8.84,-.96],[-.18,-8.74],[8.58,2.98]])
    angle = phi[:,None]+np.deg2rad(np.linspace(-75.,75.,ARC+1))[None,:]
    dirs = np.stack([np.cos(angle),np.sin(angle)],axis=-1)
    rounds = centres[:,None,:]+radii[:,None,None]*dirs
    pieces = []
    for i,arc in enumerate(rounds):
        j = (i+1)%3
        # The north elevation has a shallow, almost continuous sweep. The
        # two deeper re-entrant bays face the projecting garden terraces.
        a,d = arc[-1],rounds[j,0]
        if i==2:
            b = a+np.array([11.3,4.55])
            c = d+np.array([-11.3,4.94])
        else:
            b = (a-right(dirs[i,-1])*18.)*.745
            c = (d+right(dirs[j,0])*18.)*.745
        u = np.linspace(0,1,STEP-ARC+1)[:,None]
        neck = (1-u)**3*a + 3*u*(1-u)**2*b + 3*u*u*(1-u)*c + u**3*d
        pieces.extend([arc[:-1],neck[:-1]])
    ring = np.vstack(pieces)
    if not np.allclose(ccw(ring),ring):
        raise ValueError('Expected a single positive exterior')
    return ring


def arc_mask(station, spread):
    d = np.abs((np.arange(COUNT)-station+COUNT/2)%COUNT-COUNT/2)
    u = np.clip((spread-d)/5.6,0,1)
    return u*u*(3.-2.*u)


def ribbon(slot, sections):
    slot.surface([lift(p,h) for p,h in sections],reverse=True)


def lip(a, w, n, j, y, depth, garden=False):
    """Folded aluminium edge on only the drum which changes diameter."""
    ids = (np.arange(-7,ARC+8)+j*STEP)%COUNT
    k = np.sin(np.linspace(0,np.pi,len(ids)))[:,None]**.86
    root = w[ids]-n[ids]*.064
    edge = w[ids]+n[ids]*(depth*k+.115)
    front = edge+n[ids]*.119
    ribbon(a['pearl'],[(root,y-.37),(edge,y-.34),(front,y-.26),
                       (front,y+.064),(edge,y+.155),(root,y+.166)])
    if garden:
        ids = slice(6,-6)
        r = edge[ids]
        v = n[(np.arange(-1,ARC+2)+j*STEP)%COUNT]
        ribbon(a['rib'],[(r,y+.155),(r,y+.23),(r-v*.36,y+.23)])
        bed = r-.54*v
        m = .27+.31*np.sin(6.1*np.arange(len(bed))+j)**2
        ribbon(a['foliage'],[(bed,y+.2),(bed-v*.11,y+m+.74),
                             (bed-v*.45,y+m+.86),(bed-v*.72,y+.16)])
        ribbon(a['smoke'],[(r-v*.118,y+.21),(r-v*.118,y+1.13)])
        ribbon(a['skin'],[(r-v*.099,y+1.11),(r-v*.099,y+1.18)])


def planter(a, w, n, which, storey, y):
    """Two adjoining gardens with staggered platform ends and a planted edge."""
    first = which*STEP+ARC+2+(storey%2)*2
    last = (which+1)*STEP-2-((storey+1)%2)*2
    p=w[first:last+1]
    m=n[first:last+1]
    u = np.linspace(0.,np.pi,len(p))[:,None]
    chord = np.linspace(p[0],p[-1],len(p))
    d = np.sin(u)**.88
    root = p-.074*m
    rail = p+(chord-p)*.69+d*(1.07+.11*(storey%3))*m+.099*m
    apron = rail+.132*m
    ribbon(a['pearl'],[(root,y-.386),(rail,y-.386),(apron,y-.24),
                       (apron,y+.113),(rail,y+.163),(root,y+.163)])
    # The visible parapet follows the slab curve, including its return.
    ribbon(a['smoke'],[(rail,y+.163),(rail,y+.932)])
    ribbon(a['skin'],[(rail+.016*m,y+.90),(rail+.016*m,y+.966)])
    h = np.arange(len(p))
    s = slice(2,-2)
    bed = rail-.157*m
    top = y+1.06+.47*np.sin(2.21*h+7.41*storey+which)**2+.133*np.sin(h*.64)
    ribbon(a['foliage'],[(bed[s],y+.67),((bed+.04*m)[s],top[s]),
                          ((bed-.42*m)[s],top[s]+.176),((bed-.78*m)[s],y+.56)])
    greenery(a,bed[s]-.24*m[s],y+1.18,top[s]-y-.67,.53)


def wave(a, w, n, y, floor):
    """A long and a short end alternate on the rear balcony fronts."""
    ids = np.arange(2*STEP+ARC-4-(floor%2)*2,COUNT+5+(floor%2)*2)%COUNT
    p = w[ids]
    step = n[ids]
    t = np.linspace(0,np.pi,len(p))[:,None]
    root = p-step*.041
    r = p+step*(.087+1.402*np.sin(t)**1.813)
    ribbon(a['skin'],[(root,y-.31),(r,y-.31),(r+step*.075,y-.25),
                       (r+step*.075,y+.078),(r,y+.123),(root,y+.142)])
    k = slice(7,-7)
    ribbon(a['smoke'],[(r[k],y+.124),(r[k],y+.936)])
    ribbon(a['rib'],[(r[k]+step[k]*.031,y+.925),(r[k]+step[k]*.031,y+.99)])


def cap(a, w, high):
    n = miters(w)
    # The south drum of the SE shaft and its opposite on the NW shaft
    # lift away from the other two. The secondary ridges meet in a saddle.
    lift_map = np.zeros(COUNT)
    for j, peak in enumerate(high):
        d = np.abs((np.arange(COUNT)-j*STEP-8+COUNT/2)%COUNT-COUNT/2)
        lift_map += peak*(np.cos(np.clip(d/17.,0.,1.)*np.pi)+1.)*.5
    y = CREST - max(high) + lift_map
    deck = GROUND_ROOF+24*LEVEL
    a['paving'].slab(w-.14*n,deck-.23,deck+.136)
    p, k = close(w),close(n)
    top = np.r_[y,y[0]]
    ribbon(a['glass'],[(p,deck),(p,top-.21),(p-.22*k,top-.21),(p-.22*k,deck)])
    ribbon(a['skin'],[(p+.064*k,top-.28),(p+.064*k,top),
                      (p-.34*k,top),(p-.34*k,top-.29)])
    # Thin frame caps terminate at the actual varying return.
    t = right(unit(n))*.042
    flat_jamb(a['rib'],w+n*.093+t,w+n*.093-t,deck,y-.07)
    for off in (.42,.74):
        h = deck+(top-deck)*off
        ribbon(a['post'],[(p+k*.043,h-.037),(p+k*.043,h+.036)])


def shaft(a, w, east):
    changes = (9,12,5) if east else (14,9,15)
    crests = (3.24,5.,2.67) if east else (2.48,3.33,5.)
    rng = np.random.default_rng(581869887 if east else 581869888)
    masks = np.asarray([arc_mask(j*STEP+8,15.) for j in range(3)])
    # Three different transitions, so an upper wing can be wider than the
    # one beneath without a full-width band across the whole building.
    n = miters(w)
    y = GROUND_ROOF+LEVEL*np.arange(25)
    all_windows = rng.choice(['dusk','smoke','glass','office'], (24,COUNT), p=[.059,.19,.60,.151])
    all_windows[8::9] = 'glass'
    stations = [0,*sorted(changes),24]
    for start,end in zip(stations,stations[1:]):
        old = (np.array(changes)>start).astype(float)
        window = w-n*(.773*(old@masks))[:,None]
        normal = miters(window)
        panes(a,window,y[start:end+1],all_windows[start:end],
              spandrel=.54,backing='smoke',projection=.064,trim=.053)
        blades(a['rib'],window+normal*.063,normal,.092,.195,y[start],y[end],cap=False)
        widths = np.arange(COUNT)%4==1
        blades(a['skin'],window[widths]+normal[widths]*.108,normal[widths],
               .074,.186,y[start],y[end],cap=False)
        if start:
            lip(a,window,normal,changes.index(start),y[start],1.64,True)
        for k in range(start,end):
            for j in (0,1):
                planter(a,window,normal,j,k,y[k])
            if k:
                wave(a,window,normal,y[k],k)
    for j in range(3):
        above = changes[j]+3
        below = changes[j]-3
        lip(a,w,n,j,y[above],.263)
        lip(a,w-.773*n*masks[j,:,None],n,j,y[below],.249)
    cap(a,w,crests)
    return w-n*(.773*masks.sum(0))[:,None]


def base(a, w, east):
    n = miters(w)
    a['shade'].slab(w,-2.6,.27)
    strip(a['foyer'],w,[.27,GROUND_ROOF],[0,0])
    for y in (3.6,5.14,9.68,13.82):
        strip(a['post'],w,[y-.132,y],[.141,.141])
    blades(a['post'],w+.063*n,n,.128,.258,.272,GROUND_ROOF-.02)
    # Faceted silver panels wrap the bottom of the courtyard end only.
    start = -2
    ids = np.arange(start,ARC+4)%COUNT
    low = np.linspace(4.64,GROUND_ROOF,5)
    for i,h in enumerate(low[:-1]):
        for j in range(3):
            ind = ids[:-1][(np.arange(len(ids)-1)+i)%3==j]
            end = (ind+1)%COUNT
            color = ('skin','rib','pearl')[j]
            flat_jamb(a[color],w[ind]+n[ind]*.181,w[end]+n[end]*.181,h+.056,low[i+1]-.036)
    # Metal fascia and shadow lines on the other turn down to the shop windows.
    if east:
        ids = np.arange(15,43)
        for y in np.linspace(5.12,13.06,5):
            ribbon(a['skin'],[(w[ids]+n[ids]*.168,y-.42),
                              (w[ids]+n[ids]*.237,y+.971)])
    strip(a['rib'],w,[GROUND_ROOF-.171,GROUND_ROOF+.023],[.275,.275])


def outline(points):
    return along(catmull(np.asarray(points),9),1.386)


def shopfront(a, front, canopy=False):
    lengths = np.linalg.norm(np.diff(front,axis=0),axis=1)
    n = right(unit(np.gradient(front,axis=0)))
    for y in (4.91,6.75,8.59,10.43,12.27):
        white = front+n*.59
        ribbon(a['skin'],[(front,y-.39),(white,y-.362),(white+n*.033,y+.64),
                          (white,y+.777),(front,y+.779)])
        ribbon(a['post'],[(front+n*.19,y+.803),(front+n*.19,y+1.427)])
        ribbon(a['pearl'],[(white+n*.036,y+.488),(white+n*.036,y+.591)])
    for off,h in ((.44,3.86),(.04,13.42)):
        ribbon(a['rib'],[(front,h),(front+n*(.71+off),h),
                         (front+n*(.71+off),h+.496),(front,h+.497)])
    blades(a['post'],front[:-1]+n[:-1]*.157,n[:-1],.112,.387,.21,4.14)
    if canopy:
        # Slim second line of vertical glazing along the curved corner.
        blades(a['rib'],front[:-1]+n[:-1]*.847,n[:-1],.139,.702,.31,14.66)
    else:
        # Physical reveals between the horizontal, jointed sheets.
        mid = (front[:-1]+front[1:])*.5
        which = (np.cumsum(lengths)%4.16)<1.25
        blades(a['rib'],mid[which]+n[:-1][which]*.644,n[:-1][which],.044,.061,4.53,13.31)


def entry(a, p):
    # Interior crescent, articulated upper glass on alternate fold angles.
    n = right(unit(np.gradient(p,axis=0)))
    t = unit(np.gradient(p,axis=0))
    mid = (p[:-1]+p[1:])*.5+n[:-1]*.598
    for key,lo,hi in [('gold',6.06,6.847),('amber',6.847,13.839)]:
        flat_jamb(a[key],p[:-1]+n[:-1]*.154,mid,lo,hi)
        flat_jamb(a[key],mid,p[1:]+n[1:]*.154,lo,hi)
    blades(a['post'],p+n*.126,n,.08,.271,.155,14.03)
    blades(a['rib'],mid,n[:-1],.094,.105,6.07,13.934)
    for y in (2.61,5.86):
        ribbon(a['post'],[(p+n*.207,y),(p+n*.207,y+.153)])
    # Taper the canopy into its end panels.
    offset = 1.17+2.28*np.sin(np.linspace(0,np.pi,len(p)))[:,None]**2
    edge = p+n*offset
    ribbon(a['post'],[(p,4.418),(edge,4.418),(edge,4.875),(p,4.875)])
    ribbon(a['gold'],[(edge-n*.301,4.34),(edge-n*.128,4.34),
                      (edge-n*.126,4.423)])
    r = len(p)//2
    blades(a['rail'],p[r]+n[r]*.227,n[r],7.16,.416,.286,4.36)
    for j in (-1,1):
        blades(a['foyer'],p[r]+n[r]*.387+t[r]*1.685,n[r],3.227,.233,.28,3.97)
    blades(a['sand'],p[r]+n[r]*.542,n[r],.11,.163,.28,4.215)
    blades(a['sand'],p[r]+n[r]*.606+t[r]*np.array([[-.22],[.22]]),n[r],
           .067,.124,1.11,2.56)
    blades(a['gold'],p[r]+n[r]*.613,n[r],7.19,.148,3.992,4.169)
    blades(a['amber'],p[r]+n[r]*.49+t[r]*np.array([[-3.57],[3.57]]),
           n[r],.17,.236,.28,4.13)


def podium(a, main, neighbour):
    """Build the entire shared podium once, clipped around both shafts.

    The plan is reviewed in its street frame (X along Minhe, Z southwest).
    Façade bands are constructed only along the exterior, never through a
    tower shaft. The curved Haoyue entrance is on the opposite elevation.
    """
    se = main
    nw = neighbour-CENTRES
    def world(p):
        return p@AXIS-.5*CENTRES
    rear = outline([[-34,-17],[-23,-14],[-12,-9],[1,-6],[15,-6.5],[33,-9],[42,-13]])
    corner = outline([[42,-13],[51,1],[62,8],[65,15],[64,21],[60,26],[54,28]])
    south = outline([[54,28],[40,28],[26,28],[15,28],[10,27.2],[7.6,24.3],[5,23.4]])
    centre = np.linspace([5,23.4],[-5,23.4],9)
    north = outline([[-5,23.4],[-7.6,24.3],[-10,27.2],[-15,28],[-30,28],[-45,28],
                     [-49.1,26.91],[-52.5,22],[-55,14]])
    end = outline([[-55,14],[-54,6],[-43,-7],[-34,-17]])
    perimeter = world(np.vstack([p[:-1] for p in (rear,corner,south,centre,north,end)]))
    area = Polygon(perimeter)
    cut = sh.union_all([Polygon(g).buffer(.106,quad_segs=2) for g in (nw,se)])
    exposed = area.difference(cut).simplify(.019)
    if not area.is_valid or exposed.area<1600:
        raise ValueError('Check podium alignment')
    for g in sh.get_parts(exposed):
        if g.area>.9:
            a['shade'].slab(g,-2.6,.195)
            a['foyer'].slab(g,.195,13.812,bottom=False)
            a['paving'].slab(g,13.812,GROUND_ROOF,bottom=False)
    # Only decorate unobstructed runs of the envelope. Do not bury the end
    # corner's fascia inside the envelope of the three-leaf plan.
    for fn,part,clearance in ((shopfront,south,.92),(shopfront,north,.92),
                              (shopfront,corner,1.37),(entry,rear,1.02)):
        p = world(part)
        mask = sh.distance(sh.points(p),cut)>clearance
        runs = np.split(p,np.flatnonzero(mask[1:]!=mask[:-1])+1)
        for run in runs:
            if len(run)<3 or not sh.distance(sh.Point(run[0]),cut)>clearance:
                continue
            if fn==entry:
                if len(run)>12:
                    entry(a,run)
            else:
                shopfront(a,run,part is corner)
    garden(a,exposed,world)
    axis,n = AXIS
    mullions = world(centre)
    blades(a['rib'],mullions+n*.166,n,.117,.389,.197,14.41)
    for sign in (-1.,1.):
        a['skin'].beams(lift(mullions[4]+n*.279,4.65),
                        lift(mullions[4]+axis*sign*4.93+n*.241,13.64),.086)
    blades(a['rail'],mullions[4]+n*2.21,n,13.38,4.246,4.29,4.678)
    blades(a['gold'],mullions[4]+n*4.31,n,12.226,.098,4.344,4.43)
    # The two landscape strips and the clear circulation path are integral
    # to the roof deck. Clip their returns too, including across the joint.
    for side in (-1,1):
        ring = world(np.array([[13.,25.6],[23.,21.1],[34.,21.3],[44.,19.3],
                               [48.,23.1],[45.,26.82],[17.,26.83]])*[side,1])
        pocket = Polygon(ring).buffer(1.,quad_segs=5).intersection(exposed.buffer(-.81))
        for bed in sh.get_parts(pocket):
            if bed.area>3:
                a['skin'].slab(bed,GROUND_ROOF-.041,GROUND_ROOF+.413,bottom=False)
                for patch in sh.get_parts(bed.buffer(-.215)):
                    if patch.area>1.:
                        a['foliage'].slab(patch,GROUND_ROOF+.412,GROUND_ROOF+.68,bottom=False)


def build(q, wing):
    east = wing=='se'
    a = palette()
    w = profile(q)
    ground = shaft(a,w,east)
    base(a,ground,east)
    if east:
        # Use the second mapped way for the west clearance.
        centre = np.mean(SOURCES['581869888']['ringE7'],axis=0)*1.e-7
        other = profile(mapped(581869888,*centre))
        mask = sum(arc_mask(j*STEP+8,15.) for j in range(3))
        podium(a,ground,other-miters(other)*(.773*mask)[:,None])
    return a


def greenery(a, positions, y, rise, radius):
    """Clipped hedge plants. Open below, where they meet the planted bed."""
    t = np.linspace(0,2*np.pi,8)[None,:]
    row = np.arange(len(positions))[:,None]
    rise = np.broadcast_to(rise,(len(positions),))[:,None]
    c = t+row*4.47
    d = radius*(1.+.16*np.cos(3*c)+.053*np.cos(5*c+row))
    delta = np.stack((np.cos(c)*d,np.sin(c)*d*.914),-1)
    p = positions[:,None,:]
    a['foliage'].surface(np.stack([
        lift(p+delta*.55,y-rise*.69),
        lift(p+delta,y+rise*.087*np.cos(c*3.)),
        lift(p+delta*.86,y+rise*(.51+.21*np.sin(c*3.))),
        lift(p+delta*.473,y+rise*(.835+.13*np.cos(c*2.))),
        lift(p+delta*.026,y+rise*.91)],1),reverse=True)


def trellis(a, center, height, r, angle):
    """Three-way fabric parasols and the central splayed lattice petals."""
    t = np.linspace(0.,2*np.pi,25)
    d = r*(.896+.108*np.cos(3*t-angle))
    circle = np.c_[np.cos(t+angle)*d,np.sin(t+angle)*d]
    low = GROUND_ROOF+.019
    peak = low+height
    a['pearl'].beams(lift(center,low-.15),lift(center,peak-(.323 if r<2.55 else 1.47)),.089,8)
    profile = peak+np.cos(3*t-angle)*r*.096+np.sin(t)*r*.099
    edge = lift(center+circle,profile)
    a['pearl'].tube(edge,.081,6)
    if r < 2.55:
        ribbon(a['skin'],[(center+circle,profile),(center+circle*.17,peak-.334)])
        a['pearl'].beams(lift(np.broadcast_to(center,(3,2)),peak-.415),edge[:-1:8],.045,5)
    else:
        a['pearl'].beams(lift(np.broadcast_to(center,(24,2)),peak-1.53),edge[:-1],.044,5)
        a['rib'].tube(lift(center+circle*.62,profile-.583),.049,5)
        a['pearl'].tube(lift(center+circle*.29,profile-1.053),.039,5)


def garden(a, exposed, world):
    """Planting and shade structures are low, contained entirely on the deck."""
    y = GROUND_ROOF
    for side in [-1,1]:
        p = world(np.c_[np.linspace(14,45,33)*side,24.32+1.1*np.sin(np.linspace(0,4.9,33))])
        mask = sh.contains_xy(exposed.buffer(-1.38),p[:,0],p[:,1])
        i = np.arange(len(p[mask]))
        greenery(a,p[mask],y+.72,.48+.58*np.sin(1.97*i)**2,.872)
    for side in [-1,1]:
        arc = np.linspace(.08,np.pi-.22,49)
        ring = world(np.c_[11.55*np.cos(arc)+side*2.16,4.95+side*3.14+12.11*np.sin(arc)])
        p = ring[sh.contains_xy(exposed.buffer(-1.56),ring[:,0],ring[:,1])]
        if len(p):
            greenery(a,p,y+.332,.61+.88*np.sin(2.57*np.arange(len(p)))**2,.748)
    # Low oval court with a double edge and light steel loops.
    ang = np.linspace(0,2*np.pi,49)[:-1]
    c = np.array([1.6,5.75])
    edge = world(np.c_[np.cos(ang)*6.64,np.sin(ang)*5.64]+c)
    a['skin'].slab(edge,y-.041,y+.241,bottom=False)
    a['smoke'].slab(world(np.c_[np.cos(ang)*5.97,np.sin(ang)*4.91]+c),
                    y+.231,y+.312,bottom=False)
    for k in range(-2,3):
        p = world(np.array([1.6+k*1.33,5.75]))
        blades(a['rib'],p,AXIS[0],6.7,.078,y+.298,y+.34)
        blades(a['rib'],world(c+np.array([0.,1.32*k])),AXIS[1],6.73,.065,y+.288,y+.344)
    for j in (0.,1.):
        top = y+.344+2.11*(1.-np.cos(ang-j*.88))
        hoop = lift(world(c+np.c_[np.cos(ang)*5.44,np.sin(ang-j*.46)*4.49]),top)
        a['pearl'].tube(np.vstack([hoop,hoop[:1]]),.11,7)
    umbrellas = [(-5.,.4,6.8,3.97),(.7,.61,6.46,3.62),(4.76,4.97,6.84,3.3),
                 (-11.,-4.91,3.2,2.11),(-6.31,-4.28,3.4,2.01),(-2.,-3.8,3.22,1.93),
                 (2.4,-3.21,3.2,2.11),(7.1,-3.79,3.3,1.99),(11.76,-3.48,3.1,2.22),
                 (17.81,16.88,3.3,2.35),(22.44,18.55,3.19,2.3),(27.1,20.66,3.53,2.26)]
    for j,(x,z,height,r) in enumerate(umbrellas):
        pt = world(np.array([x,z]))
        if sh.contains_xy(exposed.buffer(-r),*pt):
            trellis(a,pt,height,r,j*1.22)
    for x,z in [(-30.,22.),(-13.,21.),(13.,19.),(-6.,11.),(9.,6.),(29.,20.),(24.,21.)]:
        pt = world(np.array([x,z]))
        if not sh.contains_xy(exposed.buffer(-2.74),*pt):
            continue
        ang = np.linspace(0,np.pi*2,16,endpoint=False)
        perimeter = pt+np.c_[np.cos(ang)*2.28,np.sin(ang)*1.89]
        a['skin'].slab(perimeter,y-.021,y+.53,bottom=False)
        greenery(a,pt+.61*(perimeter[::2]-pt),y+.64,1.15+.38*np.cos(ang[::2]+x),.93)
        greenery(a,pt[None,:],y+.8,1.91,1.112)
