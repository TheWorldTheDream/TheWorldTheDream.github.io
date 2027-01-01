"""Staggered stone office pair on the Shixin / Haoyue corner.

The long faces have continuous strips of glazing. The short faces read as
six much deeper, two-storey openings across, broken by horizontal stone.
The roof ends in a recessed, screened rim instead of a house roof.
"""
import numpy as np

from .ashlar import Face
from .profiles import finish, lift, model, place
from .signs import letters

H = 106.8
CROWN = 99.16
PLINTH = 11.27


def elevation(face, half, depth, count, seed, door):
    box = face.box
    end = count==6
    span = 2*(half-1.21)
    d = depth-.584
    edges = np.linspace(-span*.5, span*.5, count+1)
    pitch = span/count
    centers = edges[:-1]+pitch*.5
    levels = np.linspace(PLINTH,CROWN,25)
    step = levels[1]-levels[0]
    rng = np.random.default_rng(seed)
    # Coloured panes and two intermediate transoms in each opening.
    ks = rng.choice(['glass','smoke','office'], (24,count), p=[.59,.283,.127])
    for key in np.unique(ks):
        row,col = np.nonzero(ks==key)
        face.sheet(key,edges[col],edges[col+1],levels[row]+.53,levels[row+1],d)
    for y in levels[:-1]:
        face.sheet('dusk',-span*.5,span*.5,y,y+.53,d)
    box('rail',0.,levels[:-1]+.537,d+.055,span,.126,.184)
    box('post',0.,levels[:-1]+step*.745,d+.049,span,.083,.148)
    box('rail',0.,levels[:-1]+step*.312,d+.053,span,.068,.131)
    # Project the lower edge of a subset of the opening lights, with a
    # dark wedge on the two sides and a folded aluminium drip at the foot.
    row,col = np.nonzero(rng.random(ks.shape)<.223)
    edge = centers[col]
    sill = levels[row]+.606
    lip = rng.uniform(.17,.386,len(col))
    left = edge-(pitch-.753)*.5
    right = edge+(pitch-.753)*.5
    for x,inside in ((left,False),(right,True)):
        face.a['post'].panels(lift(face.point(x,d+.04),sill),
                              lift(face.point(x,d+lip),sill),
                              lift(face.point(x,d+.14),sill+.49),
                              lift(face.point(x,d+.04),sill+.49),reverse=inside)
    face.a['smoke'].panels(lift(face.point(left,d+lip),sill),
                           lift(face.point(right,d+lip),sill),
                           lift(face.point(right,d+.14),sill+.49),
                           lift(face.point(left,d+.14),sill+.49))
    box('rail',edge,sill,d+lip*.51,pitch-.683,.101,lip+.07)
    box('post',edge,sill+.456,d+.103,pitch-.693,.067,.15)
    box('skin',edge,sill-.064,d+lip,pitch-.71,.06,.047)
    box('rail',edges,(CROWN+PLINTH)*.5,d+.081,.69,CROWN-PLINTH,.228)
    box('travertine',edges,(H+PLINTH)*.5,d+.271,.479,H-PLINTH,.713)
    box('paving',edges+.203,(H+PLINTH)*.5,d+.632,.049,H-PLINTH,.041)
    mullions = centers[:,None]-pitch*.18
    box('rail',mullions,levels[1:-1:2],d+.052,.075,2*step,.118)
    if end:
        # Double-height frames, but glass and the darker transom still
        # divide each actual floor in two distinct window runs.
        box('travertine',0.,levels[::2]+.051,d+.286,span+.052,.741,.58)
        box('sand',0.,levels[::2]-.279,d+.573,span,.079,.071)
    else:
        box('post',0.,levels[1:-1],d+.08,span,.13,.26)
        box('skin',edges-.185,(CROWN+PLINTH)*.5,d+.638,.087,CROWN-PLINTH,.108)
    # A continuous corner return ends below the screen over the louvres.
    for s in (-1.,1.):
        box('travertine',s*(half-.563),(H-1.14+.33)*.5,
            d+.294,1.14,H-1.14-.33,.604)
        box('sand',s*(half-.416),(CROWN+.41)*.5,d+.609,.082,CROWN-.41,.09)
        box('paving',s*(half-.61),levels[1:-1],d+.597,1.07,.069,.043)
        box('paving',s*(half-.883),(CROWN+.37)*.5,d+.592,.048,CROWN-.37,.083)
        box('paving',s*(half-.867),H-.722,d+.29,.51,.842,.492)
        box('post',s*(half-.45),H-1.095,d+.196,.907,.154,.771)
    # Vertical grilles. The shaded back is at the very edge of the
    # service well, below the open top. The two ends stop short of it.
    box('rail',0.,(CROWN+H)*.5,d-.159,span,H-CROWN,.285)
    box('post',edges,(CROWN+H)*.5,d-.379,.182,H-CROWN-.14,.269)
    box('post',0.,(CROWN+H)*.5,d-.305,span,.153,.178)
    box('post',0.,np.linspace(CROWN+.39,H-.305,31),d+.044,span,.097,.217)
    box('travertine',0.,H-.202,d+.24,span,.394,.692)
    box('travertine',0.,CROWN+.053,d+.214,span,.646,.718)
    box('rib',edges[:-1]+pitch*.525,(H+CROWN)*.5,d+.193,.079,H-CROWN-.36,.237)
    # Top closure of the ventilated screen and its inward-facing sill.
    box('skin',0.,H-.064,d-.134,span+.04,.128,.388)
    box('paving',0.,CROWN+.345,d-.204,span+.12,.23,.56)
    # A three-level glazed base. Pier modules continue to grade.
    face.sheet('foyer',-span*.5,span*.5,.31,PLINTH,d)
    box('post',np.linspace(-span*.5,span*.5,2*count+1),.5*(PLINTH+.31),
        d+.065,.123,PLINTH-.31,.191)
    box('post',0.,np.linspace(1.97,10.42,6),d+.103,span,.12,.253)
    box('travertine',edges,.5*(PLINTH+.31),d+.3,.59,PLINTH-.31,.674)
    box('travertine',0.,PLINTH-.31,d+.32,span,.713,.711)
    box('sand',0.,PLINTH+.064,d+.565,span,.089,.249)
    if door:
        box('travertine',np.array([-4.72,4.72]),4.63,d+.54,1.09,8.65,1.173)
        box('travertine',0.,8.89,d+.522,9.61,.736,1.385)
        box('foyer',0.,4.32,d+.698,8.47,8.06,.29)
        box('post',np.arange(-3,4)*1.356,4.313,d+.874,.06,8.03,.142)
        face.door(0.,d+.853,.31,8.26,7.62,4.49)
        jambs = np.array([-2.77,2.77])
        box('skin',jambs,2.426,d+1.373,.192,4.174,.219)
        box('skin',0.,.395,d+1.497,6.34,.157,.628)
        box('rail',jambs[:,None],np.array([1.045,3.314]),d+1.483,.26,.218,.176)
        # A flat fascia on the outside, recessed tie rods inside the reveal.
        face.a['skin'].beams(lift(face.point(jambs,d+.792),9.04),
                             lift(face.point(jambs,d+4.944),8.086),.055,6)


def inside_return(a,w,d):
    # Recess seen between the two stone ends. Tie it to the west tower
    # and stop short of the easterly facade. No transparent LOD overlay.
    left, right = w-.55, w+3.89
    z = -d-5.16
    x = (left+right)*.5
    top = CROWN-1.4
    levels = np.linspace(PLINTH,CROWN,25)[:-1]
    a['shade'].box(x,-1.162,z,right-left,2.876,10.5)
    a['dusk'].box(x,(top+.254)*.5,z,right-left,top-.254,10.5)
    a['post'].box(x,np.r_[3.84,7.54,levels+1.671],z,4.615,.13,10.664)
    a['travertine'].box(x,levels,z,5.047,.61,10.831)
    a['sand'].box(x,levels-.28,z,5.108,.084,10.862)
    a['paving'].box(x,top+.09,z,4.842,.448,10.682)
    a['rail'].box(np.array([left,right])[:,None],top*.5,
                  z+np.linspace(-4.959,4.959,6),.176,top,.143)


def street_front(a, w, d):
    """Low commercial wing facing the junction, outside both shafts."""
    # The end face carries the four individual channel letters. The other
    # elevation turns down Haoyue Road. These are attached to No. 6 only.
    x0 = -w-9.27
    x1 = w-1.58
    front = -d-15.4
    far = -d-.081
    width = x1-x0
    center = (x0+x1)*.5
    z = (front+far)*.5
    a['shade'].box(center,-1.136,z,width,2.862,far-front)
    a['foyer'].box(center,(PLINTH+.28)*.5,z,width,PLINTH-.28,far-front)
    a['travertine'].box(center,PLINTH+.29,z,width+.173,.685,far-front+.06)
    a['paving'].box(center,PLINTH+.705,z,width-.32,.27,far-front-.53)
    face = Face(a,(0.,-1.))
    side = Face(a,(-1.,0.))
    for f,x,depth,length in ((face,-center,-front,width),(side,z,-x0,far-front),
                             (Face(a,(1.,0.)),-z,x1,far-front),
                             (Face(a,(0.,1.)),(x0-w)*.5,far,-w-x0)):
        count = round(length/3.448)
        q = np.linspace(x-length*.5,x+length*.5,2*count+1)
        f.box('post',q,(PLINTH+.31)*.5,depth+.064,.111,PLINTH-.31,.18)
        f.box('travertine',q[::2],(PLINTH+.31)*.5,depth+.261,.672,PLINTH-.31,.71)
        f.box('post',x,np.linspace(1.68,9.54,5),depth+.115,length,.109,.277)
        f.box('travertine',x,10.731,depth+.219,length,1.66,.697)
        f.box('rib',x,11.742,depth+.36,length+.27,.245,.593)
        f.box('skin',x,11.905,depth+.47,length+.29,.102,.693)
    side.door(z,-x0+.61,.36,8.6,8.75,3.74)
    cx = -center-2.4
    n = face.n
    face.box('rail',cx,12.25,-front+.178,12.64,.093,.144)
    face.box('rail',cx+np.arange(-3.,4.,2.)*1.498,13.07,-front+.174,.129,2.73,.132)
    letters(a,'万和国际',face.point(cx,-front+.35),n,13.48,2.335,1.301,weight=.051)
    face.door(cx,-front+.621,.32,10.54,7.91,1.27)
    # Low hedge on the commercial roof, contained within the coping.
    a['foliage'].box(np.linspace(x0+2.6,x1-2.4,14),12.253,front+1.947,2.61,.936,1.473)


def build(q, number):
    a = model()
    finish(a,'glass',(.541,.658,.739))
    finish(a,'office',(.698,.755,.79))
    finish(a,'smoke',(.332,.436,.569))
    finish(a,'foyer',(.413,.542,.641))
    finish(a,'dusk',(.151,.206,.259))
    finish(a,'travertine',(.868,.693,.518))
    finish(a,'paving',(.654,.55,.448))
    finish(a,'post',(.128,.163,.177))
    finish(a,'rail',(.052,.054,.061))
    finish(a,'sand',(.595,.508,.415))
    finish(a,'skin',(.727,.716,.647))
    lengths = np.linalg.norm(np.roll(q,-1,axis=0)-q,axis=1)
    w,d = lengths.reshape(2,2).mean(0)*.5
    a['shade'].box(0,-1.132,0,2*w,2.936,2*d)
    a['paving'].box(0,CROWN-.127,0,w*2-.74,.574,d*2-.74)
    # Inward parapet and drainage edge around the recessed roof. No
    # speculative mechanical penthouse protruding through the silhouette.
    for s in (-1.,1.):
        a['rail'].box(0,CROWN+.199,s*(d-1.58),w*2-3.353,.114,.229)
        a['rail'].box(s*(w-1.582),CROWN+.189,0,.221,.113,d*2-3.13)
        a['paving'].box(0,CROWN+.34,s*(d-2.043),w*2-4.42,.383,.226)
        a['paving'].box(s*(w-2.042),CROWN+.34,0,.225,.378,d*2-3.87)
    for i,n in enumerate([(0,-1),(1,0),(0,1),(-1,0)]):
        side = i%2
        elevation(Face(a,n),d if side else w,w if side else d,
                  6 if side else 12,number*161+i,i==3)
    if number==6:
        street_front(a,w,d)
        inside_return(a,w,d)
    return place(a,q[1]-q[0],q.mean(0))
