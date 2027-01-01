"""Jingang International. Two wide wings and a narrow centre block.

The apartment bays step back within a champagne frame. Stone end walls
have a single recessed window run. All quoted heights are approximate.
"""
import numpy as np

from .curtain import aperture, terrace
from .profiles import blades, finish, lift, model, place, right, unit
from .signs import letters


def side(a, n, width, depth, levels, narrow, end, seed):
    across = right(n)

    def box(k, x, y, d, w, h, t):
        if end:
            a[k].box(d*n[0],y,x*across[1],t,h,w)
        else:
            a[k].box(x*across[0],y,d*n[1],w,h,t)

    def windows(k, x0, x1, low, high, inset):
        def point(x, y):
            return lift(n*(depth-inset)+np.asarray(x)[...,None]*across,y)
        a[k].panels(point(x0,low),point(x1,low),point(x1,high),point(x0,high))

    left = -width
    right_edge = width
    # Distinct side elevation and tower widths. The central openings
    # are counted from the shorter end frame in the ground photograph.
    clear = width*(.31 if end else .59 if narrow else .643)
    count = 5 if end else 8 if narrow else 14
    offset = .735 if end else .94
    bottom = levels[0]
    head = levels[-1]
    # Dark wrap above the apartment piers, set behind the raised front.
    top_count = max(9,round(width*1.42))
    q = np.linspace(-width+.04,width-.04,top_count+1)
    glass = depth-.35
    windows('smoke',left,right_edge,head,98.63,.35)
    box('post',q, (head+98.65)/2,glass+.06,.086,98.65-head,.142)
    box('post',0,np.linspace(head+.2,98.2,4),glass+.085,width*2-.19,.096,.15)
    box('rib',0,head-.14,glass+.01,width*2-.081,.45,.28)
    # Projecting outer rectangle. The tall and short vertical members
    # meet the metal return above the recessed top floors.
    frame = 93.8 if not narrow else 94.48
    for s in (-1,1):
        box('pearl',s*(clear+.21),(bottom+frame)/2,depth-.28,.426,frame-bottom,.72)
        box('sand',s*(clear+.575),(bottom+frame)/2,depth-.216,.287,frame-bottom,.51)
    box('pearl',0,frame,depth-.23,clear*2+.877,.51,.75)
    box('post',0,frame-.38,depth-.31,2*clear,.18,.66)
    # Returns alternate between broader warm end slabs and window strips.
    for s in (-1,1):
        first = clear+.71
        outer = width-.145
        span = outer-first
        if end:
            x0 = first+span*.25
            box('paving',s*(x0+outer)*.5,(head+bottom)*.5,depth-.6,outer-x0,head-bottom,.693)
            box('dusk',s*(x0+first)*.5,(head+bottom)*.5,depth-.72,x0-first,head-bottom,.14)
            box('post', s*(x0+first)*.5,levels[1:-1],depth-.585,x0-first,.39,.21)
            x = np.linspace(x0+.05,outer-.05,6)
            box('rib',s*x,(head+bottom)*.5,depth-.245,.034,head-bottom,.05)
            box('rib',s*(x0+outer)*.5,levels[2:-1:2],depth-.245,outer-x0,.081,.06)
        else:
            # Narrow jambs flanking a second vertical stack of glazing.
            box('paving',s*(first+span*.13),(head+bottom)*.5,depth-.43,span*.26,head-bottom,.47)
            box('paving',s*(first+span*.86),(head+bottom)*.5,depth-.41,span*.28,head-bottom,.434)
            box('smoke',s*(first+span*.49),(head+bottom)*.5,depth-.76,span*.46,head-bottom,.2)
            box('rib',s*(first+span*.49),levels[:-1],depth-.52,span*.47,.28,.38)
            box('post',s*(first+span*.49),(head+bottom)*.5,depth-.612,.091,head-bottom,.12)
            box('rib',s*(first+span*.12),levels[1:-1:2],depth-.194,span*.25,.067,.049)
        box('rail',s*(width-.212),(head+bottom)*.5,depth-.425,.35,head-bottom,.666)
    # One plane per actual pane, backed by no solid extrusion.
    x = np.linspace(-clear,clear,count+1)
    f,b = np.indices((len(levels)-1,count))
    codes = (b*7 + f*3 + seed + b*f*3) % 41
    key = np.where(codes<4,'office',np.where(codes<25,'glass','smoke'))
    top = f >= len(levels)-4
    key = np.where(top,'dusk',key)
    for k in np.unique(key):
        mask = key == k
        ii,jj = f[mask],b[mask]
        windows(k,x[jj],x[jj+1],levels[ii],levels[ii+1],offset)
    box('post',x,(head+bottom)*.5,depth-offset+.078,.096,head-bottom,.214)
    box('paving',0,levels[:-3],depth-offset*.5,clear*2,.41,offset+.086)
    box('rib',0,levels[:-3]-.27,depth-offset*.43,clear*2,.127,offset*.89)
    # A pair of ribs are carried up through the upper dark bays.
    box('sand',np.linspace(-clear*.84,clear*.84,4 if end else 6),
        (levels[-4]+frame)/2,depth-.24,.294,frame-levels[-4],.46)
    box('sand',0,levels[-4],depth-.34,2*clear,.47,.68)
    # Sills, sliding frame sub-divisions and thin horizontal handrails.
    # Paired operable transoms sit forward of fixed panes. Model both
    # returns into the recess, including the projecting metal head.
    bays = np.arange(0,count,2)
    cx = (x[bays]+x[bays+1])*.5
    half = (x[1]-x[0])*.413
    pitch = levels[1]-levels[0]
    for y in levels[:-4]:
        for s in (-1.,1.):
            box('rib',cx+s*half,y+1.42,depth-offset+.185,.056,2.25,.22)
        box('rib',cx,y+2.54,depth-offset+.211,half*2+.064,.086,.277)
        box('post',cx,y+pitch-.405,depth-offset+.14,half*2+.071,.147,.193)
        box('rail',0,y+1.03,depth-.229,2*clear-.11,.079,.11)
        box('rib',x[1:-1:2],y+.659,depth-.238,.076,.79,.084)
        box('post',0,y+2.54,depth-offset+.087,2*clear,.088,.14)
        if not end:
            box('post',x[1:-1:2]+(x[1]-x[0])*.5,y+1.33,depth-offset+.097,.061,2.42,.128)


def podium(a,w,d,high,wing):
    # Commercial levels within each confirmed plan. No speculative
    # connecting mall is introduced between the three different ways.
    a['cast'].box(0,-1.14,0,2*w-.31,2.92,2*d-.31)
    a['smoke'].box(0,high*.5,0,w*2-1.14,high,d*2-1.15)
    for s in (-1,1):
        x = np.linspace(-w+.34,w-.34,round(w*.67)+1)
        z = np.linspace(-d+.33,d-.33,7)
        y = np.array([5.1,8.8,12.65,high-.23])
        a['rail'].box(x,high*.5,s*(d-.42),.43,high,.61)
        a['rail'].box(s*(w-.42),high*.5,z,.6,high,.43)
        a['post'].box(0,y,s*(d-.336),2*w-.24,.619,.56)
        a['post'].box(s*(w-.34),y,0,.574,.64,2*d-.27)
        a['sand'].box(0,y+.27,s*(d-.041),2*w-.08,.11,.138)
        a['sand'].box(s*(w-.06),y+.27,0,.141,.11,2*d-.096)
    n = np.array([0.,-1.])
    aperture(a,n*(d+.09),n,8.1 if wing=='mid' else 9.64,7.9,3.45,finish='sand')
    a['rail'].box(0,high-.08,0,w*2,.23,d*2)


def build(q,wing):
    a = model()
    narrow = wing=='mid'
    w = .25*np.linalg.norm(q[1]-q[0]+q[2]-q[3])
    d = .25*np.linalg.norm(q[2]-q[1]+q[3]-q[0])
    axis = unit(q[1]-q[0]+q[2]-q[3])
    if not (10<w<13 if narrow else 20<w<23):
        raise ValueError('Wrong wing of Jingang International')
    finish(a,'paving',(.956,.81,.653))
    finish(a,'glass',(.473,.56,.58))
    finish(a,'smoke',(.307,.391,.44))
    finish(a,'office',(.59,.67,.686))
    finish(a,'pearl',(1.,.9,.777))
    finish(a,'sand',(.808,.776,.717))
    levels = np.linspace(16.32,90.83,23)
    for i,n in enumerate(((0.,-1.), (1.,0.), (0.,1.), (-1.,0.))):
        pair = (d,w) if i%2 else (w,d)
        side(a,np.array(n),*pair,levels,narrow,bool(i%2),
             i*13+{'east':19,'mid':11,'west':3}[wing])
    podium(a,w,d,levels[0],wing)
    # Close the exposed roof corners, stop the screen below the cap and
    # leave the roof deck recessed. No rooftop core above the envelope.
    cap = np.array([[-w,-d],[w,-d],[w,d],[-w,d]])*.999
    for sx in (-1.,1.):
        for sz in (-1.,1.):
            a['rib'].box(sx*(w-.175),94.61,sz*(d-.175),.351,8.15,.35)
    a['rail'].box(0,98.59,0,w*2-.064,.098,d*2-.067)
    terrace(a,cap,100.,.3,wall='post',lip='rib')
    if wing=='east':
        finish(a,'red',(.543,.067,.028))
        letters(a,'京港国际',np.array([w+.11,-d*.699]),[1.,0.],79.1,3.69,
                pitch=1.25,finish='red',weight=.051,vertical=True)
    return place(a,axis,q.mean(0))
