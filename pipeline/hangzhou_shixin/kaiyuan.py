"""Hangzhou New Century Grand Hotel, Shixin Middle Road.

The long courtyard faces NW. In this file local x runs NE along the podium
and local z runs SE into the hotel. The landmark retains the registered
pivot of the whole OSM polygon. It is not the centre of the old tower.
"""
import numpy as np

from .ashlar import Face
from .curtain import along, aperture
from .profiles import (blades, ccw, close, finish, flat_jamb, lift, model, place,
                       right, strip, unit, xyz)
from .signs import letters

HEIGHT = 218.
WIDTH, DEPTH = 43.4, 39.1
PODIUM = 21.15
# Visually measured rhythms. The dark openings are 14 and 29 intervals
# below the top grille. Distinguish them from regular guest-room windows.
RISES = np.array([4.18]*10+[4.38]+[3.71]*14+[4.22]+[3.55]*13+[3.52])
LEVELS = PODIUM+np.r_[0.,np.cumsum(RISES)]
FACES = ((0,-1),(1,0),(0,1),(-1,0))


def frame(q):
    along_street = unit(q[3]-q[2])
    inward = -right(along_street)
    # Centre the tower between the long return walls on the two sides
    # of the main doors, inside the deep uninterrupted rear strip.
    north = (q[9]+q[10])*.5
    rear = (q[2]+q[3])*.5
    center = north+.5*((rear-north)@inward)*inward
    return center, along_street, (q-center)@np.stack([along_street,inward],axis=1)


def shaft(a):
    """Four narrow end bays, ten recessed central lights, four end bays."""
    y = LEVELS
    base, head = y[0], y[-1]
    for side, n in enumerate(FACES):
        occupancy = np.random.default_rng(544319782+side).integers(0,41,(40,18))
        face = Face(a, n)
        r, depth = (WIDTH/2,DEPTH/2) if side%2 == 0 else (DEPTH/2,WIDTH/2)
        # Wider structural piers stand forward of the narrower blind panels.
        span = r*.558
        axis = np.concatenate([np.linspace(-r+.41,-span,5)[:-1],
                               np.linspace(-span,span,11),
                               np.linspace(span,r-.41,5)[1:]])
        c = (axis[1:]+axis[:-1])*.5
        pitch = np.diff(axis)
        for core, mask in ((True,(abs(c)<span)),(False,(abs(c)>span))):
            # Only the central grille goes up into the lowest gold tier.
            ix = np.flatnonzero(mask)
            last = 40 if core else 39
            h = y[last]
            outer = depth+.32 if core else depth
            cut = outer-(.654 if core else .497)
            bay_x = c[ix]
            bay_w = pitch[ix]
            row, j = np.indices((last,len(ix)))
            lo, hi = y[row], y[row+1]
            dark = np.isin(row, (10,25,39)) & core
            sill = lo+np.where(dark,.48,.77)
            lintel = hi-np.where(dark,.38,.68)
            # The sill and lintel are continuous between piers. Only their
            # visible faces and reveals need triangles. Split the far wings.
            for run in ([ix] if core else np.split(ix,2)):
                p = np.array([axis[run[0]],axis[run[-1]+1]])
                front, recess = face.point(p,outer-.096), face.point(p,cut-.033)
                s, h1 = sill[:,:1], lintel[:,:1]
                a['cast'].surface(np.stack([lift(front,lo[:,:1]),lift(front,s-.109)],axis=1))
                a['cast'].surface(np.stack([lift(recess,h1),lift(front,h1),
                                            lift(front,hi[:,:1])],axis=1))
                a['post'].surface(np.stack([lift(front,s-.109),lift(face.point(p,outer),s-.094),
                                            lift(face.point(p,outer),s),lift(recess,s)],axis=1))
            # Choose room groups, never an emissive overlay on top of a pane.
            k = occupancy[:last,ix]
            palette = np.select([dark,k<7,k<14,k<17],['rail','office','smoke','foyer'],
                                default='glass')
            for key in np.unique(palette):
                take = palette == key
                b = j[take]
                x = bay_x[b]
                width = bay_w[b]-.154
                face.sheet(key,x-width*.5,x+width*.5,sill[take],lintel[take],cut)
            if core:
                # Each vent has a set of separate recessed horizontal louvres.
                for fraction in np.linspace(.106,.914,6):
                    face.box('post', bay_x[j[dark]], (sill+(lintel-sill)*fraction)[dark],
                             cut+.111, bay_w[j[dark]]-.3, .102, .226)
            else:
                # The topmost outer bays are blank, below the middle grille.
                face.box('cast', bay_x, (h+head-.52)*.5, outer-.57,
                         bay_w,head-.52-h,1.04)
            # Vertical metal centre bars in a subset of operable casements.
            operable = ((row*5+j*3+side)%7 < 2) & ~dark
            face.box('rib',bay_x[j[operable]], ((sill+lintel)*.5)[operable],
                     cut+.053,.061,(lintel-sill)[operable]*1.006,.117)
        for i,x in enumerate(axis):
            central = 4<=i<=14
            principal = i in (4,14)
            corner = i in (0,18)
            w = .94 if principal else (.82 if corner else (.36 if central else .453))
            cap = head+(1.58 if central else -.4)
            front = depth+(.59 if principal else (.42 if central else .04))
            face.box('travertine',x,(base+cap)*.5,front-.59,w,cap-base,1.18)
            if central:
                face.box('skin',x,(base+cap)*.5,front+.008,.108,cap-base,.098)
            if principal:
                face.box('paving',x,head+1.83,front-.59,w+.14,.57,1.31)
        face.box('cast',0,head+.54,depth-.24,2*span+.64,1.08,.977)
        # The wall behind the small high-level grille is inset from the fins.
        for s in (-1,1):
            face.box('post',s*(span+r)*.5,head-.302,depth-.433,r-span,.233,1.063)
    a['shade'].box(0.,head-.58,0., WIDTH-.63,.726,DEPTH-.63)


def boxring(rx, rz):
    return np.array([[-rx,-rz],[rx,-rz],[rx,rz],[-rx,rz]])


def crown_steps():
    """Common envelope for both streamed levels of detail."""
    head = LEVELS[-1]-.22
    # Highest metallic shoulder under the slender finial.
    levels = np.array([head,head+5.16,head+10.42,head+16.61,head+22.02,
                       head+27.04,206.65])
    sizes = [(20.97,18.78),(18.32,16.72),(15.52,14.29),(12.1,11.76),
             (9.23,8.94),(6.05,5.75),(1.64,1.63)]
    for k,(lo,hi) in enumerate(zip(levels,levels[1:])):
        u, v = np.array(sizes[k]),np.array(sizes[k+1])
        yield lo, hi, u, v, v+(1.12 if k<5 else .57)


def lantern(a):
    """Six stepped and bevelled setbacks with central grilles and inset terraces."""
    for k,(lo,hi,u,v,top) in enumerate(crown_steps()):
        for i,n in enumerate(FACES):
            face = Face(a,n)
            bottom_r, bottom_d = u if i%2==0 else u[::-1]
            upper_r, upper_d = top if i%2==0 else top[::-1]
            half = max(1,round(upper_r/1.378))
            t = np.linspace(-1.,1.,2*half+1)
            foot = face.point(t*bottom_r,bottom_d)
            rim = face.point(t*upper_r,upper_d)
            # Broad, darker screened bays on the two lower sloping roof faces.
            shade = (abs(.5*(t[:-1]+t[1:])) < .564) & (k in (0,1))
            lower = lift(.846*foot+.154*rim,lo+.154*(hi-lo))
            upper = lift(.137*foot+.863*rim,lo+.863*(hi-lo))
            a['sand'].surface([lift(foot,lo),lower])
            a['sand'].surface([upper,lift(rim,hi)])
            for key,m in (('amber',shade),('sand',~shade)):
                if m.any():
                    a[key].panels(lower[:-1][m],lower[1:][m],upper[1:][m],upper[:-1][m])
            a['sand'].beams(lift(foot[1:-1]+face.n*.091,lo+.04),
                            lift(rim[1:-1]+face.n*.091,hi-.036),.067)
            # The terraces are flood-lit at the shoulders, with the centres
            # kept dimmer. A double row of metal folds defines each step.
            for m in (.061,.184,.302):
                h = lo+m*(hi-lo)
                p = (1-m)*foot+m*rim+face.n*.096
                a['sand'].beams(lift(p[0],h),lift(p[-1],h),.05)
            lip = np.stack((foot[0],foot[-1]))*.931+np.stack((rim[0],rim[-1]))*.069
            up = np.stack((foot[0],foot[-1]))*.23+np.stack((rim[0],rim[-1]))*.77
            a['gold'].beams(lift(lip+face.n*.109,lo+.069*(hi-lo)),
                            lift(up+face.n*.109,lo+.77*(hi-lo)),.148,6)
            if shade.any():
                for t0 in (.25,.389,.53,.673,.81):
                    p = ((1-t0)*foot+t0*rim)[np.r_[shade,False]|np.r_[False,shade]]
                    a['post'].beams(lift(p[0]+face.n*.045,lo+t0*(hi-lo)),
                                    lift(p[-1]+face.n*.045,lo+t0*(hi-lo)),.052)
            a['sand'].beams(lift(foot[0],lo),lift(rim[0],hi),.156,6)
        strip(a['sand'],boxring(*top),[hi,hi,hi+.039],[0.,-.14,-(top[0]-v[0])])
        strip(a['gold'],boxring(*top),[hi-.13,hi-.053,hi+.023],[.047,.162,.09])
    a['sand'].box(0.,206.74,0.,3.42,.33,3.42)
    for r, lo, hi in ((.48,206.87,207.85),(.236,207.85,213.1),(.152,213.1,HEIGHT)):
        a['skin'].beams([0.,lo,0.],[0.,hi,0.],r,12)


def courtyard(g):
    radius = 98.
    arc = np.linspace(-37.05,37.05,49)
    line = np.column_stack([arc,g[9,1]+np.sqrt(radius**2-arc**2)-radius])
    q = ccw(np.vstack([g[0:9][::-1],g[11:][::-1],line]))
    return q, line


def podium(a,g):
    """Curved centre between the wings. Long NW ground-level canopy."""
    q, line = courtyard(g)
    # Use a single outline; there are no boxes inside the hotel tower.
    a['paving'].slab(q,-2.58,.241)
    a['shade'].slab(q,20.84,PODIUM)
    strip(a['paving'],q,[.24,.486,.614,.76],[.04,.04,.012,0.])
    strip(a['foyer'],q,[.76,5.18],[0.,0.])
    strip(a['paving'],q,[5.18,5.36,6.08,6.18],[0.,.19,.19,0.])
    strip(a['smoke'],q,[6.18,9.95],[0.,0.])
    strip(a['paving'],q,[9.95,10.14,10.6,10.7,15.78,16.13], [0.,.3,.3,.18,.18,0.])
    strip(a['glass'],q,[16.13,18.57],[0.,0.])
    strip(a['paving'],q,[18.57,18.83,21.52,21.52,20.94],[0.,.28,.28,-.28,-.28])
    for h in (5.86,10.46,15.22,19.24,20.7):
        strip(a['post'],q,[h-.133,h-.074,h+.068,h+.136],[.178,.44,.44,.176])
    for h in (11.43,12.47,13.51,14.55):
        strip(a['post'],q,[h-.023,h+.024],[.21,.21])
    # Parapets step up at the corners. Retail lights on the ground floor
    # are sunk inside the red-brown stone piers, not painted on the walls.
    for u,v in zip(q,np.roll(q,-1,0)):
        dist = np.linalg.norm(v-u)
        if dist<3.:
            continue
        n = right(unit(v-u))
        small = along(np.array([u,v]),2.17)[:-1]
        big = along(np.array([u,v]),6.58)[:-1]
        blades(a['rib'], small+n*.071, n, .093,.22,.76,9.97)
        blades(a['post'],small+n*.064,n,.084,.196,16.1,18.6)
        blades(a['paving'],big+.12*n,n,1.037,1.,.45,10.09)
        blades(a['paving'],big+.088*n,n,.704,.64,15.76,21.62)
        key = (v+u)*.5
        if dist>12. and np.linalg.norm(key)>44.:
            # Low shop or side entrance on the long faces.
            aperture(a,key,n,6.32,5.26,1.92, finish='post')
    n = right(unit(np.gradient(line,axis=0)))
    blades(a['post'],line+n*.075,n,.112,.221,.62,10.11)
    blades(a['skin'],line+n*.063,n,.101,.158,16.09,18.69)
    blades(a['paving'],line[::4]+.165*n[::4],n[::4],1.01,.931,15.82,21.86)
    blades(a['paving'],line[::4]+.146*n[::4],n[::4],1.04,.873,.64,9.99)
    # Rounded sentry bays where the long curve meets the projecting ends.
    for i in (0,-1):
        p = line[i]
        t = np.linspace(0.,2*np.pi,33)[:-1]
        drum = p+3.69*np.column_stack([np.cos(t),np.sin(t)])
        strip(a['paving'],drum,[.01,1.52],[0.,0.])
        for low,high in zip((1.52,6.24,11.02,16.78),(6.24,11.02,16.78,21.46)):
            strip(a['smoke'],drum,[low,high-1.71],[0.,0.])
            strip(a['paving'],drum,[high-1.71,high-.29,high-.26,high],
                  [0.,0.,.19,.19])
            strip(a['post'],drum,[high-.58,high-.43],[.061,.061])
        blades(a['paving'],drum[::4],unit(drum[::4]-p),.67,.41,.36,21.46)
        a['shade'].slab(drum,21.44,21.59)
        strip(a['paving'],drum,[21.46,22.34,22.54,22.54,21.49],
              [.16,.16,.44,-.52,-.52])
    # Low faceted roofs over the two side wings, clear of the shaft.
    for x,z,rx,rz,h in ((54.32,-5.2,15.21,22.,26.01),(-52.11,-6.2,17.09,22.,27.15)):
        roof = boxring(rx,rz)
        a['post'].slab(roof+[x,z],PODIUM,22.58)
        a['rail'].surface([lift(close(roof)+[x,z],22.58),
                           lift(close(roof)*[.55,.54]+[x,z],h)],reverse=True)
        a['rail'].slab(roof*[.55,.54]+[x,z],h-.09,h)
        a['skin'].beams(lift(roof+[x,z],22.58),lift(roof*[.55,.54]+[x,z],h),.081)
    for p in (g[0],g[1],g[4],g[5],g[6],g[7],g[8],g[11],g[12]):
        # Flush corners close off the projecting balcony and roof trims.
        c = p-unit(p)*2.18
        a['paving'].box(c[0],11.45,c[1],4.85,22.9,4.87)
        a['post'].box(c[0],21.48,c[1],5.04,.235,5.12)


def liftbank(a):
    """SE rear wall, ground portal and two lifts in one glazed projecting shaft."""
    # Ground entrance is beside the hoistway. Upper floors are ordinary
    # guest rooms behind a separate glazed shaft attached to the rear.
    z = 20.57
    f = Face(a,(0,1))
    for x in np.arange(-21,22,7):
        f.box('paving',x,11.54,z+.66,1.36,23.08,1.675)
    f.box('paving',.0,22.04,z+.61,43.32,2.032,1.453)
    for h in (5.44,10.2,15.9,21.15):
        f.box('paving',.0,h,z+.516,42.36,.93,.98)
    aperture(a,np.array([-3.54,z+1.18]),np.array([0.,1.]),6.62,5.65,1.44,finish='paving')
    center = 4.52
    q = np.array([[-3.61,-.36],[3.61,-.36],[3.61,4.67],[2.36,5.95],
                  [-2.36,5.95],[-3.61,4.67]])+[center,z]
    levels = np.r_[.77,5.8,10.38,15.91,LEVELS[:29]]
    h = levels[-1]+1.71
    a['paving'].slab(q,-2.58,.78)
    strip(a['smoke'],q,[.78,h],[0.,0.])
    for y in levels[1:]:
        strip(a['rib'],q,[y-.17,y+.16],[.047,.047])
    strip(a['skin'],q,[h-.4,h-.36,h+.39,h+.41],[.04,.18,.18,-.04])
    a['shade'].slab(q,h+.24,h+.44)
    for p,r in zip(q,np.roll(q,-1,axis=0)):
        n = right(unit(r-p))
        bars = along(np.array([p,r]),1.31)[:-1]
        blades(a['skin'],bars+.068*n,n,.087,.182,.67,h+.07)
    f.box('skin',center,h*.5,z+5.999,.217,h,.199)
    f.box('post',center, (h+22)*.5,z-.72,6.91,h-22,1.27)
    f.box('skin',center+np.array([-3.602,3.602]),h*.5,z+4.68,.268,h,.33)


def porte_cochere(a):
    """Two rows of lettering wrap around the bowed stone porte-cochère."""
    r, z = 22.7, -9.81
    angles = np.linspace(-.821,.821,49)
    out = np.c_[np.sin(angles),-np.cos(angles)]
    edge = np.array([0.,z])+out*r
    q = ccw(np.vstack((edge,[edge[-1,0],-20.23],[edge[0,0],-20.23])))
    a['paving'].slab(q,6.55,10.47)
    strip(a['post'],q,[6.32,6.38,6.58,6.62],[-.02,.14,.14,-.01])
    strip(a['rib'],q,[10.39,10.42,10.59,10.59,10.43],[0.,.12,.12,-.23,-.23])
    for y in np.arange(6.93,10.36,.811):
        seam = edge+out*.023
        flat_jamb(a['post'],seam[:-1],seam[1:],y,y+.025)
    blades(a['post'],edge[::3]+out[::3]*.012,out[::3],.031,.038,6.62,10.38)
    for x in (-9.24,9.24):
        p = [x,0.,-28.46]
        a['paving'].beams(p,[x,6.62,p[2]],.75,18)
        for y in (.15,6.29):
            a['post'].beams([x,y-.15,p[2]],[x,y+.15,p[2]],.848,18)
    for shift in (.93,3.4,6.):
        row = np.array([0.,z])+out[6:-6]*(r-shift)
        a['post'].surface([lift(row,6.54), lift(row-out[6:-6]*.36,6.324)])
        path = lift(row[::3]-.58*out[6:-6:3],6.42)
        a['light'].beams(path,path+[0.,-.086,0.],.112,8)
    for i in (-1,0,1):
        x=i*4.66
        a['post'].box(x,2.82,-21.32,4.652,5.64,.82)
        a['smoke'].box(x,2.64,-21.795,4.29,5.12,.208)
        a['foyer'].box(x+np.array([-1.,1.]),2.417,-21.944,1.89,4.32,.166)
        a['sand'].box(x+np.array([-.16,.16]),2.21,-22.12,.074,1.76,.16)
        a['sand'].box(x,4.766,-22.054,4.04,.126,.13)
    for text, h, pitch, y in [('杭州开元名都大酒店',1.79,2.661,9.084),
                             ('NEW CENTURY GRAND HOTEL HANGZHOU',.767,.968,7.362)]:
        for i, ch in enumerate(text):
            if ch == ' ':
                continue
            t = ((len(text)-1)*.5-i)*pitch/r
            n = np.array([np.sin(t),-np.cos(t)])
            letters(a,ch,n*(r+.179)+[0.,z],n,y,h,weight=.046)


def build(q):
    a = model()
    finish(a,'glass',(.923,.784,.539))
    finish(a,'smoke',(.631,.527,.417))
    finish(a,'office',(.81,.737,.639))
    finish(a,'foyer',(.832,.817,.724))
    finish(a,'cast',(.951,.773,.58))
    finish(a,'travertine',(.955,.839,.697))
    finish(a,'paving',(.634,.362,.282))
    finish(a,'sand',(1.,.796,.347))
    finish(a,'amber',(.61,.445,.202))
    # Hangzhou scales structural-glass emission by 0.12. Each finish is
    # still switched by the viewer's day/night circuit. Leave the plate
    # glass, lift glazing and unoccupied rooms dark.
    a['office'].night_gain = 4.7
    a['foyer'].night_gain = 6.35
    a['sand'].emissive = (.31,.154,.036)
    a['sand'].night_gain = .225
    a['sand'].night_color = (1.,.432,.069)
    a['amber'].emissive = (.198,.096,.026)
    a['amber'].night_gain = .105
    a['amber'].night_color = (.897,.406,.081)
    a['gold'].night_gain = .83
    a['gold'].night_color = (1.,.549,.111)
    origin,u,g = frame(q)
    podium(a,g)
    shaft(a)
    lantern(a)
    liftbank(a)
    porte_cochere(a)
    return place(a,u,origin)
