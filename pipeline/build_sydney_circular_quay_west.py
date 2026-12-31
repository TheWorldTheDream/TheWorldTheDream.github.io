#!/usr/bin/env python3
"""Circular Quay West individual photo-verified towers, from frozen OSM and design data."""
import json,math,zipfile
from pathlib import Path
import numpy as np
import shapely as sh
from shapely import affinity
from shapely.geometry import Polygon,box
from build_region import LocalENU,RasterGrid
from build_san_francisco_ferry_landmarks import local_geom,edges,polys,roof,solid,wall,band,xyz,facade
from build_san_francisco_salesforce_core import beam
from build_san_francisco_salesforce_eight import floor_curtain
from gltf_util import REPO_ROOT,MeshBuilder,write_glb

REGION=REPO_ROOT/'oceania/australia/new-south-wales/sydney/circular-quay-west-bridge-street'
RAW=REPO_ROOT/'raw-sources/sydney/circular-quay-west-bridge-street'
SLUGS={2:'salesforce-tower',16:'one-circular-quay',30:'one-oconnell-street',32:'gateway-plaza',37:'ey-centre',75:'sydney-harbour-marriott',99:'macquarie-bank',111:'four-seasons-hotel',116:'poly-centre',127:'royal-exchange-building',136:'55-pitt-street',140:'waldorf-astoria-sydney'}


def sources():
    rows=json.loads((RAW/'osm/tall.json').read_text())['buildings']
    with zipfile.ZipFile(RAW/'osm/circular-quay-west-bridge-street.zip') as z:
        fs=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))['features']
    fmap={f['properties']['uid']:f for f in fs}
    partf=json.loads((RAW/'osm/building-parts.geojson').read_text())['features']
    return rows,fmap,partf


def materials(glass=(.32,.47,.60),frame=(.74,.77,.77),stone=(.83,.79,.72)):
    return dict(
       glass=MeshBuilder('mat_glass_clear_structural',base_color=(*glass,1),emissive=(.025,.035,.048)),
       glassAccent=MeshBuilder('mat_glass_clear_structural',base_color=(*(min(1,c*1.40) for c in glass),1),emissive=(.018,.022,.03)),
       steel=MeshBuilder('mat_metal_anodized_silver',base_color=(*frame,1)),
       dark=MeshBuilder('mat_metal_anodized_silver',base_color=(.24,.30,.33,1)),
       stone=MeshBuilder('mat_stone_travertine_warm',base_color=(*stone,1)),
       concrete=MeshBuilder('mat_concrete_architectural',base_color=(.74,.74,.71,1)),
       roof=MeshBuilder('mat_concrete_architectural',base_color=(.52,.55,.55,1)),
       led=MeshBuilder('mat_led_accent_secondary',base_color=(1.,.89,.65,1),emissive=(1.,.80,.47)),
       white=MeshBuilder('mat_concrete_architectural',base_color=(.95,.95,.93,1)),
       copper=MeshBuilder('mat_metal_champagne_bronze',base_color=(.66,.42,.21,1)),
       red=MeshBuilder('aviation_luminaire',base_color=(1.,.08,.03,1),emissive=(1.,.035,.01)),
       grass=MeshBuilder('mat_foliage_canopy_lush',base_color=(.37,.60,.24,1)),
    )


def podium(m,g,base,h=10,levels=2,kind='glass'):
    solid(m['concrete'],m['roof'],g,base,0.)
    for k,(a,b) in enumerate(zip(np.linspace(0,h,levels+1)[:-1],np.linspace(0,h,levels+1)[1:])):
        if kind=='stone':facade(m,g,a,b,bay_width=3.1,pier=.70,spandrel=.77,light=(k==0))
        else:floor_curtain(m,g,a,b,bay=3.3,pier=.25,spandrel=.40,depth=.45,seed=k)
    roof(m['roof'],g,h)


def body(m,g,zmin,zmax,n,style='glass',bay=2.3,pier=.14,spandrel=.22,depth=.16,accent=False,upper=None):
    heights=np.linspace(zmin,zmax,n+1)
    prev=None
    for k,(a,b) in enumerate(zip(heights[:-1],heights[1:])):
        p=upper(k,a) if upper else g
        if prev is not None and prev.area-p.area>.25:roof(m['roof'],prev.difference(p),a)
        if style=='stone':
            facade(m,p,a,b,bay_width=bay,pier=pier,spandrel=spandrel,light=k%8==0)
        else:
            floor_curtain(m,p,a,b,bay=bay,pier=pier,spandrel=spandrel,depth=depth,wide=accent,seed=k)
        prev=p
    return prev


def top(m,g,y,h,rail=True,plant=True):
    roof(m['roof'],g,y)
    if rail:
        for a,b in edges(g):
            band(m['steel'],a,b,y+.32,.64,.20)
    if plant:
        p=max(polys(g),key=lambda p:p.area).representative_point()
        width=min(9,math.sqrt(g.area)*.26);height=h-y
        m['roof'].add_box(p.x,y+height*.5,p.y,width,height,width*.74,yaw=.65)
        for i in (-1,1):m['dark'].add_box(p.x+width*.18,y+height-.09,p.y+i*.22*width,width*.48,.18,.45,yaw=.65)


def scaled(g,f):
    return sh.orient_polygons(affinity.scale(g,f,f,origin='centroid'),exterior_cw=True)


def mullion(mesh,p,t,normal,y0,y1,width,depth):
    """Three exposed faces of a metal jamb fitted to a recessed window."""
    a=p-t*width*.5;b=p+t*width*.5
    c=b+normal*depth;d=a+normal*depth
    wall(mesh,a,d,y0,y1);wall(mesh,d,c,y0,y1);wall(mesh,c,b,y0,y1)


def pressure_plate(mesh,a,b,y,normal,height,depth):
    """Continuous exposed sill/head, with the back embedded in the assembly."""
    p=a+normal*depth;q=b+normal*depth
    lo=y-height*.5;hi=y+height*.5
    wall(mesh,p,q,lo,hi)
    mesh.add_quad(xyz(p,hi),xyz(q,hi),xyz(b,hi),xyz(a,hi))
    mesh.add_quad(xyz(a,lo),xyz(b,lo),xyz(q,lo),xyz(p,lo))


def curtain_frames(m,g,y0,y1,bay,spandrel,depth,bar=.065,head=.10,material='steel',split=False):
    """Expose three-dimensional glazing jambs and continuous pressure plates."""
    for a,b in edges(g):
        d=b-a;length=np.linalg.norm(d)
        if length<.5:continue
        t=d/length;normal=np.array([-t[1],t[0]])
        count=max(1,round(length/bay))
        step=d/count
        inner=a-normal*(depth-.025);end=b-normal*(depth-.025)
        pressure_plate(m[material],inner,end,y0+spandrel+head*.5,normal,head,.09)
        pressure_plate(m[material],inner,end,y1-head*.5,normal,head,.09)
        for k in range(count):
            p=inner+step*k
            mullion(m[material],p,t,normal,y0+spandrel,y1,bar,.12)
            if split and length/count>1.7:
                mid=p+step*.5
                mullion(m[material],mid,t,normal,y0+spandrel+head,y1-head,bar*.72,.07)
        mullion(m[material],end,t,normal,y0+spandrel,y1,bar,.12)


def stone_window_frames(m,g,y0,y1,bay,pier,spandrel,split=False):
    """Metal surrounds fitted to the actual recessed masonry window bays."""
    height=y1-y0
    lower=y0+min(spandrel*.58,height*.18)
    upper=y1-min(spandrel*.42,height*.14)
    for a,b in edges(g):
        d=b-a;length=np.linalg.norm(d)
        if length<1.1:continue
        t=d/length;normal=np.array([-t[1],t[0]])
        count=max(1,round(length/bay))
        span=length/count
        width=min(pier,span*.60)
        for k in range(count):
            p=a+d*k/count+t*(width*.5+.04)-normal*.415
            q=a+d*(k+1)/count-t*(width*.5+.04)-normal*.415
            if np.linalg.norm(q-p)<.1:continue
            for v in (p,q):mullion(m['steel'],v,t,normal,lower,upper,.075,.085)
            pressure_plate(m['steel'],p,q,lower+.05,normal,.10,.08)
            pressure_plate(m['steel'],p,q,upper-.05,normal,.10,.08)
            if split and span>2.3:
                for v in (p+(q-p)*.34,p+(q-p)*.68):
                    mullion(m['steel'],v,t,normal,lower+.1,upper-.1,.055,.065)


def detailed_body(m,g,lo,hi,n,style='glass',bay=2.3,pier=.14,spandrel=.22,depth=.16,accent=False,split=False,material='steel'):
    ys=np.linspace(lo,hi,n+1)
    body(m,g,lo,hi,n,style,bay,pier,spandrel,depth,accent)
    for a,b in zip(ys[:-1],ys[1:]):
        if style=='stone':
            stone_window_frames(m,g,a,b,bay,pier,spandrel,split)
        else:
            curtain_frames(m,g,a,b,bay,spandrel,depth,material=material,split=split)


def salesforce(g,h,n,base):
    m=materials((.22,.40,.57),(.77,.81,.84),(.82,.82,.79))
    solid(m['concrete'],m['roof'],g,base,0.)
    # Two-storey public lobby with the glass skin set behind visible piers.
    lobby=11.2
    for a,b in edges(g):
        d=b-a;l=np.linalg.norm(d);t=d/l;o=np.array([-t[1],t[0]])
        wall(m['glassAccent'],a,b,0,lobby,-1.15)
        for k in range(max(1,round(l/7))+1):
            p=a+d*k/max(1,round(l/7))
            beam(m['white'],xyz(p,0),xyz(p+o*.35,lobby),.54,.55)
        band(m['steel'],a,b,lobby-.25,.50,.42)
    roof(m['roof'],g,lobby)
    # Actual articulated office floorplate. One return drops several floors,
    # leaving the photographed offset service core and high north shaft.
    body_top=h-3.2
    x0,z0,x1,z1=g.bounds
    part=g.intersection(box(x0-1,z0-1,x1-(x1-x0)*.19,z1+1))
    levels=np.linspace(lobby,body_top,n-1)
    for k,(y0,y1) in enumerate(zip(levels[:-1],levels[1:])):
        floor=g if y0<body_top-15.5 else part
        floor_curtain(m,floor,y0,y1,bay=2.36,pier=.085,spandrel=.19,depth=.17,wide=True,seed=k)
        curtain_frames(m,floor,y0,y1,2.36,.19,.17,bar=.055,head=.065,split=True)
        if y0<body_top-15.5<y1:roof(m['roof'],g.difference(part),y1)
    roof(m['roof'],part,body_top)
    for a,b in edges(part):
        wall(m['glassAccent'],a,b,body_top,h,-.16)
        band(m['white'],a,b,h-.11,.22,.23)
        # Roof crown metallic arms as seen at the north edge.
        d=b-a;l=np.linalg.norm(d)
        if l>1:
            for j in range(max(1,round(l/3))+1):
                p=a+d*j/max(1,round(l/3))
                beam(m['steel'],xyz(p,body_top),xyz(p,h),.13,.16)
    # Expressed structural stress-diagram tree-like braces. The major white
    # vertical stem branches gradually toward the ends of the large glazed
    # bays, reproducing the characteristic geometry visible from the harbour.
    for a,b in edges(g):
        d=b-a;l=np.linalg.norm(d)
        if l<25:continue
        t=d/l;o=np.array([-t[1],t[0]])
        # The two major faces carry branching frames, with mirrored offset
        # stem positions to match the observed wide/smaller bays.
        face=(a+b)*.5
        fraction=.72 if face[1]<0 else .33
        stem=a+d*fraction+o*.36
        near=a+o*.42
        far=b+o*.42
        max_y=body_top-15.7 if max(a[0],b[0])>x1-2 else body_top
        beam(m['white'],xyz(stem,lobby),xyz(stem,max_y),1.06,.68)
        for k,(low,high) in enumerate([(lobby,36),(34,73),(70,120),(118,174),(170,229)]):
            if high>max_y-3:continue
            terminal=near if face[1]<0 else far
            start=stem
            # Branch spans are architecturally distinct, narrowing toward the top.
            beam(m['white'],xyz(start,low),xyz(terminal,high),1.02,.64)
        if l>40:
            for k,(low,high) in enumerate([(17,66),(69,132),(132,198),(194,252)]):
                if high>max_y-2:continue
                terminal=far if face[1]<0 else near
                beam(m['white'],xyz(stem,low),xyz(terminal,high),.86,.60)
        # Structural branch tips connected to the thin perimeter vertical columns.
        for p in (near,far):beam(m['steel'],xyz(p,lobby),xyz(p,max_y),.40,.38)
    # South facade: bookending concrete cores and three glass elevator banks.
    a,b=max(edges(g),key=lambda pair:np.linalg.norm(pair[1]-pair[0]))
    d=b-a;length=np.linalg.norm(d);normal=np.array([-d[1],d[0]])/length
    for side in (.02,.89):
        p=a+d*side
        p1=p+d*.085
        wall(m['dark'],p,p1,lobby,body_top-16.,.05)
    for frac in (.25,.5,.75):
        p=a+d*frac+normal*.17
        beam(m['steel'],xyz(p,lobby),xyz(p,body_top-16),.32,.30)
    return m


def circular_quay(g,parts,h,n,base):
    m=materials((.35,.48,.59),(.90,.90,.87),(.91,.90,.85))
    upper=parts[544255599]
    # Distinct low podium and much narrower high tower part.
    podium(m,g,base,10.8,3,'stone')
    levels=np.linspace(10.8,h-3.6,n-2)
    for k,(a,b) in enumerate(zip(levels[:-1],levels[1:])):
        floor=upper if a<h-13.8 else scaled(upper,.985)
        # Completed exterior has continuous white horizontal floor lines and
        # tightly spaced pale stone/metal vertical strips.
        floor_curtain(m,floor,a,b,bay=1.72,pier=.13,spandrel=.34,depth=.22,wide=True,seed=k)
        curtain_frames(m,floor,a,b,1.72,.34,.22,bar=.075,head=.085)
    roof(m['roof'],upper,h-3.6)
    for a,b in edges(upper):
        wall(m['glassAccent'],a,b,h-3.6,h-.25,-.25)
        band(m['white'],a,b,h-.13,.26,.27)
        d=b-a;l=np.linalg.norm(d);n=max(1,round(l/1.65))
        for j in range(n+1):
            p=a+d*j/n;beam(m['steel'],xyz(p,h-3.6),xyz(p,h-.25),.14,.16)
    # A slim inset roof plant and stone trim; no temporary construction crane
    # is retained in the completed 2026 residence.
    p=upper.representative_point()
    m['roof'].add_box(p.x,h-1.65,p.y,5.4,2.9,5.2)
    return m


def oconnell(g,parts,h,n,base):
    m=materials((.27,.50,.63),(.76,.66,.57),(.83,.58,.46))
    m['blue']=MeshBuilder('blue_dome_architectural_luminaire',base_color=(.25,.48,1.,1),emissive=(.14,.36,1.))
    tower=parts[544464092]
    podium(m,g,base,15.1,4,'stone')
    # The mapped terracotta tower shaft has recessed blue glazing and
    # vertical pink/brown columns, topped by a distinctive multi-tier dome.
    body(m,tower,15.1,136.0,n-4,'stone',bay=3.25,pier=.66,spandrel=.76)
    roof(m['roof'],tower,136)
    tiers=[(parts[544465609],136.,145.5),(parts[544465610],145.5,153.5),(parts[544465611],153.5,159.5),(parts[544465612],159.5,162.5)]
    # Each mapped concentric ring contributes to the tapered dome instead of
    # making flat cylindrical steps. Rings have aligned angular samples.
    from build_san_francisco_salesforce_core import ring,loft
    for idx,(p,y0,y1) in enumerate(tiers):
        nextp=tiers[idx+1][0] if idx<len(tiers)-1 else scaled(p,.70)
        r0=ring(p,48);r1=ring(nextp,48)
        # Align to nearby ring vertices; equivalent clockwise direction.
        shift=min(range(len(r1)),key=lambda k:np.linalg.norm(r0[0]-r1[k]))
        r1=np.roll(r1,-shift,axis=0)
        loft(m['glass'],r0,r1,y0,y1)
        for i in range(len(r0)):
            j=(i+1)%len(r0)
            band(m['steel'],r0[i],r0[j],y0+.15,.25,.20)
            if i%2==0:band(m['blue'],r0[i],r0[j],y0+.33,.09,.12)
            if i%2==0:beam(m['steel'],xyz(r0[i],y0),xyz(r1[i],y1),.10,.12)
        if idx==len(tiers)-1:roof(m['roof'],Polygon(r1),y1)
    c=parts[544465612].centroid
    m['steel'].add_cylinder(c.x,162.5,c.y,1.05,.10,3.5,segments=12)
    m['red'].add_sphere(c.x,165.90,c.y,.09,sectors=6,rings=4)
    return m


def gateway(g,parts,h,n,base):
    m=materials((.20,.40,.48),(.49,.56,.54),(.76,.69,.60))
    tower=parts[537514607]
    solid(m['concrete'],m['roof'],g,base,0.)
    podium(m,parts[1159883632],base,10,3,'glass')
    podium(m,parts[1159883633],base,10,3,'stone')
    detailed_body(m,tower,0,h-3.0,n,'glass',bay=2.05,pier=.075,spandrel=.13,depth=.10,split=True,material='dark')
    # Two full height concrete side-wall strips visually enclose the dark
    # reflective curtain wall; a raised parapet gives the actual slanted cap.
    sorted_edges=sorted(edges(tower),key=lambda ab:np.linalg.norm(ab[1]-ab[0]))
    for a,b in sorted_edges[:2]:
        d=b-a
        wall(m['stone'],a,a+d*.15,0,h,.20)
        wall(m['stone'],b-d*.11,b,0,h,.20)
        # Two dark mechanical glazing slots seen near the pale side returns.
        for y in (h*.51,h*.78):
            wall(m['dark'],a+d*.18,a+d*.36,y,y+3.0,.07)
    roof(m['roof'],tower,h-3)
    for a,b in edges(tower):
        wall(m['stone'],a,b,h-3,h,.05)
    return m


def ey_centre(g,h,n,base):
    m=materials((.47,.36,.18),(.68,.48,.25),(.83,.66,.45))
    # Actual rounded double-lobed shape. Brown timber-in-glass louvers
    # shimmer within expressed horizontal copper/bronze slat bands.
    lobby=9.0
    solid(m['concrete'],m['roof'],g,base,0)
    for a,b in edges(g):wall(m['glassAccent'],a,b,0,lobby,-.45)
    for s,(a,b) in enumerate(edges(g.simplify(.5))):
        d=b-a;l=np.linalg.norm(d)
        if l<5:continue
        t=d/l;normal=np.array([-t[1],t[0]])
        p=(a+b)/2-normal*.25
        for endpoint in (a+d*.15,b-d*.15):beam(m['white'],xyz(p,0),xyz(endpoint,lobby),.66,.62)
    levels=np.linspace(lobby,h-3.2,n-1)
    for k,(a,b) in enumerate(zip(levels[:-1],levels[1:])):
        floor_curtain(m,g,a,b,bay=2.0,pier=.09,spandrel=.38,depth=.30,wide=True,seed=k)
        for p,q in edges(g):
            if np.linalg.norm(q-p)>.8:band(m['copper'],p,q,a+.36,.17,.36)
    roof(m['roof'],g,h-3.2)
    for a,b in edges(g):
        wall(m['copper'],a,b,h-3.2,h-.65,.04)
        band(m['steel'],a,b,h-.22,.44,.31)
    return m


def marriott(g,parts,h,n,base):
    m=materials((.24,.42,.53),(.79,.79,.75),(.89,.87,.82))
    # The existing triangular main parent is the slab mass, with exact
    # low-volume mapped ancillary parts at the base.
    podium(m,g,base,9.8,3,'stone')
    detailed_body(m,g,9.8,h-12.0,n-3,'stone',bay=2.8,pier=1.08,spandrel=.86)
    roof(m['roof'],g,h-12.)
    # Distinct open white triangular rooftop truss; CTBUH aerial shows
    # open service deck, lattice bracing and radio dish.
    p=max(polys(g),key=lambda a:a.area)
    corners=np.array(p.convex_hull.simplify(3.0).exterior.coords[:-1])
    if len(corners)>4:
        c=p.centroid
        ids=[int(np.argmax(np.asarray(corners)@np.array(v))) for v in ((-1,0),(1,1),(1,-1))]
        corners=corners[ids]
    for i,a in enumerate(corners):
        b=corners[(i+1)%len(corners)]
        beam(m['white'],xyz(a,h-11.6),xyz(b,h-11.6),.55,.50)
        beam(m['white'],xyz(a,h-11.6),xyz(a,h-2.0),.38,.38)
        beam(m['white'],xyz(a,h-2.0),xyz(b,h-2.0),.42,.42)
        beam(m['white'],xyz(a,h-11.6),xyz(b,h-2.0),.30,.30)
    c=p.centroid
    m['roof'].add_box(c.x,h-9.0,c.y,7,5.0,6.4,yaw=.7)
    # The elevated CVU photograph shows a white radio dish on the service
    # deck. Model its shallow curved reflector, support stem and feed strut.
    dish=np.array([c.x,c.y])+np.array([1.6,-3.0])
    beam(m['steel'],xyz(dish,h-11.8),xyz(dish,h-8.0),.18,.18)
    ref=np.array([dish[0],h-7.7,dish[1]])
    axis=np.array([.33,.89,.31]);axis/=np.linalg.norm(axis)
    u=np.cross(axis,[0.,1.,0.]);u/=np.linalg.norm(u);v=np.cross(axis,u)
    ring=[]
    for i in range(20):
        theta=2*math.pi*i/20
        ring.append(ref+u*(1.13*math.cos(theta))+v*(1.13*math.sin(theta))+axis*.27)
    for i in range(20):
        tri=np.array([ref,ring[i],ring[(i+1)%20]])
        normal=np.cross(tri[1]-tri[0],tri[2]-tri[0]);normal/=np.linalg.norm(normal)
        m['white'].add_mesh(tri,np.array([0,1,2]),nor=np.tile(normal,(3,1)),uv=np.array([[.5,.5],[0.,0.],[1.,0.]]))
    beam(m['steel'],ref,ref+axis*.72,.06,.06)
    tip=corners[np.argmax(corners[:,1])]
    m['steel'].add_cylinder(tip[0],h-2,tip[1],.20,.07,2.,segments=8)
    return m


def macquarie(g,h,n,base):
    m=materials((.20,.31,.41),(.69,.66,.56),(.79,.75,.66))
    podium(m,g,base,6.5,2,'stone')
    detailed_body(m,g,6.5,h-1.8,n-2,'glass',bay=1.25,pier=.10,spandrel=.20,depth=.22,material='dark')
    for a,b in edges(g):
        d=b-a;l=np.linalg.norm(d);normal=np.array([-d[1],d[0]])/l
        cols=max(2,round(l/1.25))
        for k in range(cols+1):
            p=a+d*k/cols+normal*.09
            beam(m['stone'],xyz(p,3.8),xyz(p,h-.65),.25,.55)
    top(m,g,h-1.8,h)
    return m


def four_seasons(g,parts,h,n,base):
    m=materials((.22,.42,.54),(.72,.56,.39),(.69,.51,.37))
    tower=parts[538102315]
    podium(m,g,base,12.8,3,'stone')
    # Actual sawtooth plan: alternating brown piers and inward blue
    # glazing create the hotel's distinctive vertical stepped bays.
    dy=(h-3.7-12.8)/(n-3)
    for k in range(n-3):
        y0=12.8+k*dy;y1=y0+dy
        for a,b in edges(tower):
            d=b-a;l=np.linalg.norm(d)
            if l<2.4:wall(m['stone'],a,b,y0,y1)
            else:
                wall(m['glass'],a,b,y0+.48,y1-.35,-.18)
                wall(m['stone'],a,b,y0,y0+.48)
                wall(m['stone'],a,a+d*.19,y0+.48,y1)
                wall(m['stone'],b-d*.18,b,y0+.48,y1)
                if k%9==3:wall(m['led'],a+d*.2,b-d*.2,y0+.67,y0+.78,-.13)
                # The dark, deeply inset hotel glazing has actual aluminum
                # surround and horizontal vision/transom splits in the photo.
                normal=np.array([-d[1],d[0]])/l
                p=a+d*.21-normal*.12;q=b-d*.20-normal*.12
                for v in (p,q):
                    mullion(m['dark'],v,d/l,normal,y0+.48,y1-.35,.085,.10)
                for y in (y0+.52,y0+(y1-y0)*.62,y1-.40):
                    pressure_plate(m['steel'],p,q,y,normal,.085,.10)
    roof(m['roof'],tower,h-3.7)
    for i,(a,b) in enumerate(edges(tower)):
        # Slightly stepped parapet with solid beige fins and dark glazed slots.
        crest=h-.15-1.4*(.5+.5*math.sin(i*1.14))
        wall(m['stone'],a,b,h-3.7,crest)
        if np.linalg.norm(b-a)>2:wall(m['glass'],a+(b-a)*.15,b-(b-a)*.15,h-3.5,crest-.3,.08)
    c=tower.representative_point()
    m['roof'].add_box(c.x,h-1.6,c.y,7.2,3.2,5.6,yaw=.43)
    return m


def poly_centre(g,h,n,base):
    m=materials((.31,.49,.56),(.75,.78,.75),(.79,.72,.61))
    # Tripartite composition documented by Grimshaw: east service core,
    # west central tower and lower eleven-storey cantilevered arched volume.
    shape=sh.orient_polygons(g.buffer(-1.35).buffer(1.35,quad_segs=5),exterior_cw=True)
    podium(m,g,base,8.8,2,'stone')
    x0,z0,x1,z1=shape.bounds
    upper=shape.intersection(box(x0+(x1-x0)*.37,z0-1,x1+1,z1+1))
    def form(k,y):return shape if y<43.5 else upper
    body(m,shape,8.8,h-4.0,n-2,'glass',bay=1.73,pier=.10,spandrel=.28,depth=.20,accent=True,upper=form)
    ys=np.linspace(8.8,h-4.,n-1)
    for k,(a,b) in enumerate(zip(ys[:-1],ys[1:])):
        curtain_frames(m,form(k,a),a,b,1.73,.28,.20,bar=.07,head=.08)
    core=shape.intersection(box(x0+(x1-x0)*.68,z0-1,x1+1,z1+1))
    for a,b in edges(core):
        if shape.boundary.distance(sh.geometry.Point((a+b)/2))<.4:
            wall(m['stone'],a,b,8.8,h-.25,.055)
    # GFRC elongated columns and repeated double-height concrete arches on
    # the actual west facade. Real roof portal frame echoes these ribs.
    for a,b in edges(shape.simplify(.4)):
        d=b-a;l=np.linalg.norm(d)
        if l<.05:continue
        normal=np.array([-d[1],d[0]])/l
        if l<3 or normal[0]>.05:continue
        count=max(1,round(l/5.0));t=d/count
        for k in range(count):
            p=a+t*k+normal*.18
            for y0 in [0,8.8,16.0,24.0,32.0]:
                h2=8.2 if y0==0 else 7.5
                curve=[]
                for u in np.linspace(0,1,9):
                    point=p+t*u
                    curve.append(xyz(point,y0+h2*math.sin(math.pi*u)**.54))
                for u,v in zip(curve[:-1],curve[1:]):beam(m['white'],u,v,.28,.26)
                beam(m['white'],xyz(p,y0),xyz(p,y0+h2),.23,.25)
    roof(m['roof'],upper,h-4)
    for a,b in edges(upper):wall(m['glassAccent'],a,b,h-4,h-.3)
    c=core.representative_point();m['roof'].add_box(c.x,h-1.6,c.y,3.3,3.2,5.2)
    return m


def royal_exchange(g,h,n,base):
    m=materials((.22,.35,.43),(.82,.78,.69),(.86,.80,.67))
    podium(m,g,base,8,2,'stone')
    detailed_body(m,g,8,h-1.9,n-2,'stone',bay=4.35,pier=.80,spandrel=.84,split=True)
    top(m,g,h-1.9,h)
    return m


def pitt55(g,h,n,base):
    m=materials((.29,.46,.54),(.68,.56,.42),(.68,.51,.36))
    # Actual topped out development footprint. Two interlocking office
    # volumes reflect approved architecture and observed construction.
    solid(m['concrete'],m['roof'],g,base,0.)
    lobby=21.5
    for a,b in edges(g):
        wall(m['glassAccent'],a,b,0,lobby,-.55)
        d=b-a;l=np.linalg.norm(d)
        for k in range(max(1,round(l/5))+1):
            p=a+d*k/max(1,round(l/5))
            beam(m['concrete'],xyz(p,0),xyz(p,lobby),.37,.50)
    # The top of the lower interlocking core is set back, as visible in the
    # press design image and structural site photograph.
    x0,z0,x1,z1=g.bounds
    upper=g.intersection(box(x0+(x1-x0)*.27,z0-1,x1+1,z1+1))
    levels=np.linspace(lobby,h-1.7,n-3)
    for k,(a,b) in enumerate(zip(levels[:-1],levels[1:])):
        p=g if a<h-37 else upper
        if a<h-37<b:roof(m['roof'],g.difference(upper),b)
        if a<h-13.2:
            floor_curtain(m,p,a,b,bay=1.86,pier=.18,spandrel=.19,depth=.30,wide=True,seed=k)
            for u,v in edges(p):
                d=v-u;l=np.linalg.norm(d)
                if l<2:continue
                for j in range(max(1,round(l/2.25))):
                    p0=u+d*j/max(1,round(l/2.25))
                    beam(m['stone'],xyz(p0,a+.1),xyz(p0,b),.24,.28)
        else:
            # Actual topped-out condition: a small upper zone visibly
            # represents incomplete floor plates and structural columns, no
            # invented permanent cladding or operating windows on those levels.
            solid(m['concrete'],m['roof'],p,a,a+.35)
            for u,v in edges(p):
                d=v-u;l=np.linalg.norm(d)
                for j in range(max(1,round(l/4.2))+1):
                    p0=u+d*j/max(1,round(l/4.2))
                    beam(m['concrete'],xyz(p0,a+.35),xyz(p0,b),.42,.42)
    roof(m['roof'],upper,h-1.7)
    for a,b in edges(upper):
        band(m['concrete'],a,b,h-1.1,.48,.42)
        d=b-a;l=np.linalg.norm(d)
        for j in range(max(1,round(l/3.5))+1):
            p=a+d*j/max(1,round(l/3.5))
            beam(m['steel'],xyz(p,h-1.7),xyz(p,h),.15,.15)
    m.pop('led')
    return m


def waldorf(g,parts,h,n,base):
    m=materials((.42,.61,.65),(.68,.75,.76),(.84,.79,.68))
    solid(m['concrete'],m['roof'],g,base,0.)
    tower=parts[1116329935]
    forms=[(g,0.,13.8,4),(parts[1116329932],13.8,20.4,2),(parts[1116329933],20.4,27,2),(parts[1116329934],27,33.4,2),(tower,33.4,h-7.5,n-10)]
    last=None
    for ii,(p,lo,hi,count) in enumerate(forms):
        if last is not None:roof(m['roof'],last.difference(p),lo)
        # Pale irregular glass mosaic with slight recessed/raised blocks
        # matching observed construction facade and sandstone accents.
        for k,(y0,y1) in enumerate(zip(np.linspace(lo,hi,count+1)[:-1],np.linspace(lo,hi,count+1)[1:])):
            for a,b in edges(p):
                d=b-a;l=np.linalg.norm(d);cols=max(1,round(l/2.6))
                for j in range(cols):
                    x=a+d*j/cols;q=a+d*(j+1)/cols
                    depth=-.34 if (j+2*k+ii)%7==2 else -.12
                    wall(m['glassAccent'] if (j+ii)%5==0 else m['glass'],x,q,y0+.12,y1-.12,depth)
                    wall(m['steel'],x,q,y0,y0+.17,depth+.04)
                    t=d/l*.06
                    wall(m['steel'],x-t,x+t,y0,y1,depth+.05)
                    normal=np.array([-d[1],d[0]])/l
                    p0=x+normal*(depth+.055);p1=q+normal*(depth+.055)
                    mullion(m['steel'],p0,d/l,normal,y0+.17,y1-.12,.075,.12)
                    pressure_plate(m['steel'],p0,p1,y0+.20,normal,.08,.10)
                    pressure_plate(m['steel'],p0,p1,y1-.15,normal,.06,.10)
        last=p
    roof(m['roof'],tower,h-7.5)
    # The hotel remains structurally topped out, façade/interior works in
    # progress. Show an unoccupied, open roof plant and construction rails.
    for a,b in edges(tower):
        band(m['concrete'],a,b,h-7.1,.64,.32)
        d=b-a;l=np.linalg.norm(d)
        for j in range(max(1,round(l/4.2))+1):
            p=a+d*j/max(1,round(l/4.2))
            beam(m['concrete'],xyz(p,h-7.5),xyz(p,h-1.1),.30,.32)
        band(m['steel'],a,b,h-.2,.4,.22)
    c=tower.representative_point()
    m['concrete'].add_box(c.x,h-3.6,c.y,5.2,7.2,5.2)
    return m


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rank',action='append',type=int,help='Rebuild selected landmark ranks only')
    selected=parser.parse_args().rank
    REGION.joinpath('landmarks').mkdir(parents=True,exist_ok=True)
    rows,fmap,partf=sources()
    dtm=RasterGrid(json.loads((RAW/'raster/ground.json').read_text()))
    for r in rows:
        rank=r['rank']
        if selected and rank not in selected:continue
        uid=r['sourceIds'][0];f=fmap[uid];a=f['properties']
        enu=LocalENU(a['centroidLon'],a['centroidLat']);geo=sh.geometry.shape(f['geometry'])
        g=local_geom(geo,enu,.10)
        parts={p['properties']['osm_id']:local_geom(sh.geometry.shape(p['geometry']),enu,.13) for p in partf if p['properties']['parentUid']==uid}
        altitude=dtm.sample(enu.lon0,enu.lat0);lowest=min(dtm.sample(lon,lat) for p in polys(geo) for lon,lat in p.exterior.coords)
        base=min(-2.8,lowest-altitude-2.8)
        h=r['heightM'];n=int(r['referenceFloors'])
        if rank==116:
            # The City of Sydney development application explicitly merges
            # the old 210 and 220 George Street plots into the Poly Centre.
            other=sh.geometry.shape(fmap['way/335697851']['geometry'])
            geo=sh.union_all([geo,other])
            g=local_geom(geo,enu,.10)
            lowest=min(dtm.sample(lon,lat) for p in polys(geo) for lon,lat in p.exterior.coords)
            base=min(-2.8,lowest-altitude-2.8)
        if rank==2:m=salesforce(g,h,n,base)
        elif rank==16:m=circular_quay(g,parts,h,n,base)
        elif rank==30:m=oconnell(g,parts,h,n,base)
        elif rank==32:m=gateway(g,parts,h,n,base)
        elif rank==37:m=ey_centre(g,h,n,base)
        elif rank==75:m=marriott(g,parts,h,n,base)
        elif rank==99:m=macquarie(g,h,n,base)
        elif rank==111:m=four_seasons(g,parts,h,n,base)
        elif rank==116:m=poly_centre(g,h,n,base)
        elif rank==127:m=royal_exchange(g,h,n,base)
        elif rank==136:m=pitt55(g,h,n,base)
        elif rank==140:m=waldorf(g,parts,h,n,base)
        model=SLUGS[rank]
        print(model,write_glb(REGION/'landmarks'/f'{model}.glb',list(m.values()),model),flush=True)
if __name__=='__main__':main()
