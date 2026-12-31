#!/usr/bin/env python3
"""Six-hundred Montgomery and its neighbours. Run from the repository root.

The tower is a procedural reconstruction in local ENU metres. Source dimensions
and the visual checks for each structure are in building/<slug>.json.
"""
import argparse
import json
import math
import zipfile
from pathlib import Path

import numpy as np
import shapely as sh

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb

RAW = Path("raw-sources/san-francisco/transamerica")
OUT = Path("north-america/united-states/california/san-francisco/transamerica")
AUTHOR = "TheWorld contributors (Codex)"
F = .3048


def load(p):
    return json.loads(p.read_text())


def save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")


def footprints():
    with zipfile.ZipFile(RAW/"osm/transamerica.zip") as archive:
        data=json.loads(archive.read("transamerica/building.geojson"))["features"]
    return {f["properties"]["osm_id"]:f for f in data if "osm_id" in f["properties"]}


def xyz(q,y):
    return (q[0],y,q[1])


def unit(v):
    return v/np.linalg.norm(v)


def oriented(m,p,n):
    p=np.array(p,float)
    normal=np.cross(p[1]-p[0],p[2]-p[0])
    if np.linalg.norm(normal)<1e-8:
        return
    if np.dot(normal,n)<0:
        p=p[::-1]
        normal=-normal
    if len(p)==3:
        m.add_mesh(p,[0,1,2],np.tile(unit(normal),(3,1)),uv=np.array([[0,0],[1,0],[1,1]]))
    else:
        m.add_quad(*p)


def beam(mat,p,q,width,depth=None,cut=.14):
    """Solid octagonal truss member between arbitrary 3D nodes."""
    a,b=np.array(p,float),np.array(q,float)
    v=unit(b-a)
    t=unit(np.cross(v,[0,0,1] if abs(v[2])<.85 else [1,0,0]))
    r=np.cross(v,t)
    c=1-cut
    corner=[(c,1),(-c,1),(-1,c),(-1,-c),(-c,-1),(c,-1),(1,-c),(1,c)]
    pts=[.5*(width*u*t+(depth or width)*w*r) for u,w in corner]
    for i,x in enumerate(pts):
        y=pts[(i+1)%8]
        mat.add_quad(a+x,a+y,b+y,b+x)
    for k in range(1,7):
        for end,normal in [(a,-v),(b,v)]:
            oriented(mat,[end+pts[0],end+pts[k],end+pts[k+1]],normal)


class Model:
    def __init__(self,feature,ground):
        self.t=feature["properties"]
        self.lon,self.lat=self.t["centroidLon"],self.t["centroidLat"]
        self.enu=LocalENU(self.lon,self.lat)
        self.grid=ground
        self.base=round(ground.sample(self.lon,self.lat),3)
        self.poly=self.local(feature["geometry"])
        self.stone=MeshBuilder("mat_concrete_architectural",base_color=(1,.99,.95,1),normal_scale=.24)
        self.pale=MeshBuilder("mat_stone_travertine_warm",base_color=(.94,.99,1,1),normal_scale=.35)
        self.dark=MeshBuilder("mat_metal_anodized_silver",base_color=(.13,.14,.17,1))
        self.glass=MeshBuilder("mat_glass_clear_structural",base_color=(.35,.51,.62,1),emissive=(.04,.09,.14))
        self.lightglass=MeshBuilder("mat_glass_clear_structural",base_color=(.47,.59,.64,1),emissive=(.85,.58,.26))
        self.blue=MeshBuilder("mat_glass_clear_structural",base_color=(.18,.29,.41,1),emissive=(.02,.05,.07))
        self.silver=MeshBuilder("mat_metal_anodized_silver")
        self.led=MeshBuilder("mat_led_accent_primary",base_color=(.85,.85,.82,1),emissive=(.49,.62,.86))
        self.warm=MeshBuilder("mat_led_accent_secondary",base_color=(.7,.63,.45,1),emissive=(1,.52,.19))
        self.red=MeshBuilder("mat_led_accent_secondary",base_color=(.85,.12,.04,1),emissive=(1,.02,.01))
        self.paving=MeshBuilder("mat_stone_granite_plaza")
        self.timber=MeshBuilder("mat_metal_champagne_bronze",base_color=(.44,.26,.15,1))
        self.foliage=MeshBuilder("mat_foliage_canopy_lush",base_color=(.5,.68,.54,1))

    def local(self,g):
        return sh.transform(sh.geometry.shape(g),lambda p:np.column_stack(
            ((p[:,0]-self.lon)*self.enu.m_per_lon,(self.lat-p[:,1])*self.enu.m_per_lat)))

    def grade(self,x,z):
        return self.grid.sample(self.lon+x/self.enu.m_per_lon,self.lat-z/self.enu.m_per_lat)-self.base

    def render(self,name,angle=0):
        ms=[m for m in vars(self).values() if isinstance(m,MeshBuilder) and m.vertex_count]
        c,s=math.cos(angle),math.sin(angle)
        rot=np.array([[c,0,s],[0,1,0],[-s,0,c]],np.float32)
        for m in ms:
            if angle:
                m.positions=[a@rot for a in m.positions]
                m.normals=[a@rot for a in m.normals]
            v=m.build_arrays()
            f=v["pos"][v["idx"].reshape(-1,3)]
            normals=np.cross(f[:,1]-f[:,0],f[:,2]-f[:,0])
            if np.min(np.linalg.norm(normals,axis=1))<1e-7:
                raise ValueError(f"Zero area triangle {m.name}")
            if np.min(np.einsum("ij,ij->i",normals,v["nor"][v["idx"].reshape(-1,3)[:,0]]))<-.001:
                raise ValueError(f"Reversed face {m.name}")
        out=OUT/"landmarks"/(name+".glb")
        stats=write_glb(out,ms,name)
        print(name,stats,flush=True)


def pyramid(m):
    # OSM skirt extends outside the first full office plate. Fit the basis to
    # the source square, then rotate the complete local structure into ENU.
    rect=np.array(m.poly.minimum_rotated_rectangle.exterior.coords)
    v=max(np.diff(rect,axis=0),key=lambda e:e[0])
    angle=math.atan2(v[1],v[0])
    half=np.linalg.norm(v)*.5
    # The 2023 USGS B23 EPT returns place both broad shoulders at
    # 201–202 m, the cap section at 210 m spans ~11 m. NASA includes
    # the recessed bottom of the spire in its historic 212 ft measure.
    y0,y1=20.9,201.8
    # 44 storeys above the transfer truss. Leave a solid cap frieze below
    # the spire. Width at each floor includes the outward precast returns.
    step=(y1-y0-1.72)/44
    def side(y):
        return (145*F/2+.73)+(y-y0)/(y1-y0)*(45*F/2-145*F/2-.73)
    def loc(k,u,y,d):
        return ((u,y,-d),(d,y,u),(-u,y,d),(-d,y,-u))[k]
    # Arcaded base. Four interlocked truss modules span each side. The lobby
    # is set back beneath the projecting ring, with a second row of braces.
    m.paving.add_box(0,-1.45,0,half*2,3.9,half*2,cap_bottom=True)
    m.glass.add_box(0,10.37,0,34.55,19.9,34.55)
    for k in range(4):
        def box(mat,u,y,d,w,h,t):
            mat.add_box(*loc(k,u,y,d),w,h,t,k*math.pi/2,cap_bottom=True)
        def bar(mat,u,y,d,v,Y,D,w):
            beam(mat,loc(k,u,y,d),loc(k,v,Y,D),w)
        def place(u,y,o):
            return loc(k,u,y,side(y)+o)
        for j in range(17):
            box(m.dark,(j-8)*2.13,10.4,17.38,.115,19.8,.28)
        for y in (4.74,7.1,10.9,14.8,18.1):
            box(m.silver,0,y,17.4,34.75,.27,.25)
        box(m.stone,0,5.38,23.52,50.74,1.41,2.47)
        box(m.stone,0,16.84,23.12,48.54,1.55,2.36)
        box(m.stone,0,20.1,22.85,47.53,1.53,2.36)
        for q in range(5):
            u=12*(q-2)
            x,_,z=loc(k,u,0,23.8)
            m.stone.add_lathe(x,z,[(1.6,-.6),(1.55,1),(1.18,5.32)],8,flip_winding=False)
            for i in (-1,1):
                for j in (-1,1):
                    m.warm.add_cylinder(x+i*.29,4.6,z+j*.29,.176,.18,.12,8,cap_bottom=True)
            if q==4:
                continue
            for l,r in [(u,u+6),(u+12,u+6)]:
                bar(m.stone,l,5.48,23.64,r,16.77,23.12,1.64)
                bar(m.pale,l*.86,5.48,18,r*.86,16.77,22,1.14)
                bar(m.stone,l,5.39,23.4,2*u+12-l,5.39,16.93,.78)
            box(m.stone,u+6,18.36,23.2,1.16,3.57,1.55)
            box(m.blue,u+6,18.49,22.7,11.96,1.81,.31)
            for j in (-1,1):
                a,b=loc(k,u+6+j*.26,4.83,20),loc(k,u+6+j*.26,5.21,20)
                m.warm.add_tube(a,b,.19,8)
        for q in range(4):
            box(m.paving,0,.39-.137*q,26.04+q*.44,12,.145,.55)
        box(m.silver,0,4.42,20.46,12.66,.29,5.98)
        box(m.warm,0,4.27,23.17,12,.066,.12)
        for q in (-5.8,-1.9,1.9,5.8):
            box(m.dark,q,2.36,18,.18,3.72,.62)
        # Every window is a separate recessed aperture. Four pleated apron
        # faces surround a projecting rectangular frame. The inner reveals
        # fold back toward the glass. Adjacent modules meet at the sill seam.
        for floor in range(44):
            bottom=y0+step*floor
            top=bottom+step
            lower,upper=side(bottom),side(top)
            bays=round(31-(floor/43)*23)
            if k in (1,3) and floor>=23 and bays%2:
                bays+=1
            for j in range(bays):
                t=-1+(2*j+1)/bays
                x=t*((lower+upper)/2-.33)
                if k in (1,3) and floor>=25 and abs(x)<2.73:
                    continue
                a,b=t-1/bays,t+1/bays
                outer=[place(a*(lower-.31),bottom,0),place(b*(lower-.31),bottom,0),
                       place(b*(upper-.31),top,0),place(a*(upper-.31),top,0)]
                hw=(lower+upper-.62)/bays*.5
                def loop(w,l,r,off):
                    return [place(x-w,bottom+l,off),place(x+w,bottom+l,off),
                            place(x+w,top-r,off),place(x-w,top-r,off)]
                face=loop(hw*.87,.75,.36,.31)
                reveal=loop(hw*.77,.91,.57,.30)
                pane=loop(hw*.76,.96,.68,-.20)
                for q in range(4):
                    n=(q+1)%4
                    m.stone.add_quad(outer[q],face[q],face[n],outer[n])
                    m.pale.add_quad(face[q],reveal[q],reveal[n],face[n])
                    m.stone.add_quad(reveal[q],pane[q],pane[n],reveal[n])
                choice=(floor*17+j*31+k*19+floor*j*3)%31
                glass=m.lightglass if choice<6 else m.glass if choice<21 else m.blue
                glass.add_quad(*pane[::-1])
            for s in (-1,1):
                a,b=(0,.31) if s<0 else (.31,0)
                m.stone.add_quad(place(s*(lower-a),bottom,0),place(s*(upper-a),top,0),
                                 place(s*(upper-b),top,0),place(s*(lower-b),bottom,0))
            box(m.pale,0,bottom,lower-.01,lower*2,.045,.068)
        # East and west service fins project only where the pyramid has
        # narrowed. Narrow roof cheeks frame the two recessed service decks.
        if k in (1,3):
            d=13.6
            start=y0+24*step
            end=y1-.72
            box(m.stone,0,(start+end)/2,(6+d)/2,6.45,end-start,d-6)
            for j in range(20):
                box(m.pale,0,start+(end-start)*j/20,d,6.42,.055,.032)
                for s in (-1,1):
                    box(m.pale,s*3.224,start+(end-start)*j/20,(6+d)/2,.04,.061,d-6)
            box(m.dark,0,end+.05,10.49,5.85,.18,5.58)
            for s in (-1,1):
                box(m.stone,s*3.085,end+.29,10.46,.28,.76,6.3)
                box(m.silver,s*1.5,end+.18,10.5,1.64,.38,3.5)
            box(m.stone,0,end+.31,13.44,6.44,.69,.32)
        box(m.stone,0,y1-.85,6.37,13.97,1.78,1.08)
        # Metal cap: silver corner ribs, inner luminous membrane, progressively
        # narrowing embossed louvers and lateral panel joints beneath beacon.
        ymax=258.9
        def sp(q,t,off=0):
            width=20*F*(1-t)+1.01*t
            return loc(k,q*width,y1+(ymax-y1)*t,width+off)
        m.led.add_quad(sp(-1,0),sp(-1,1),sp(1,1),sp(1,0))
        # Across the narrowing top there is only 2.02 m of daylight.
        # Limit the rib diameter to keep the backlit metal grilles open.
        for j in range(1,32):
            t=(2*j/32)-1
            m.silver.add_tube(sp(t,0,.034),sp(t,1,.034),.013,5)
        for j in range(19):
            a,b=sp(-1,j/19,.082),sp(1,j/19,.082)
            m.dark.add_tube(a,b,.026,5)
        beam(m.stone,sp(1,0),sp(1,1),2*F)
    m.silver.add_box(0,y1-.04,0,13.79,.16,13.79)
    m.silver.add_box(0,258.98,0,2.41,.24,2.41)
    m.dark.add_cylinder(0,259.1,0,.42,.25,.52,12)
    m.red.add_cylinder(0,259.6,0,.16,.14,.4,12)
    # Walkway, planters and redwoods on the park side, east of the lobby.
    for j in range(18):
        z=(j%9-4)*4.96+(1.4 if j>=9 else 0)
        x=33+(j//9)*9+2*math.sin(j*19)
        h=15+5*math.cos(17*j)+j%4
        m.timber.add_cylinder(x,-2.75,z,.52,.23,2.75+h*.76,9)
        m.foliage.add_lathe(x,z,[(.15,h*.29),(2.44,h*.37),(1.6,h*.54),
            (2.15,h*.56),(1.29,h*.73),(1.58,h*.75),(.06,h)],9)
        if j%2==0:
            m.stone.add_box(28,.04,z,1.9,2.5,3.3)
            m.timber.add_box(27.1,.71,z,.61,.16,2.44)
            m.dark.add_cylinder(29,-1,z,.08,.063,4.5,8)
            m.warm.add_cylinder(29,3.5,z,.18,.24,.43,10)
    # The USGS point return axis is 0.8 m east and 0.3 m south in
    # the local street grid relative to the centroid of the wider skirt.
    for mat in vars(m).values():
        if isinstance(mat, MeshBuilder):
            for p in mat.positions:
                p += np.array([.8,0,.3],dtype=np.float32)
    m.render("transamerica-pyramid",angle)


# These geometry routines use clockwise XZ exterior rings. A side's left normal
# is outward. All glazed towers below use the actual source polygon and, where
# available, the separately mapped roof plates, with their original orientations.
from build_san_francisco_ferry_landmarks import edges, band, roof, wall, solid


NAMES={
    24222973:("transamerica-pyramid","泛美金字塔"),
    288511106:("555-california","加利福尼亚街555号"),
    588355355:("345-california","加利福尼亚中心"),
    32612608:("one-embarcadero-center","内河码头中心一号楼"),
    260520160:("650-california","加利福尼亚街650号"),
    260925344:("505-montgomery","蒙哥马利街505号"),
    32947500:("embarcadero-center-west","内河码头中心西楼"),
    151183779:("456-montgomery","蒙哥马利街456号"),
    260922316:("hilton-financial-district","金融区希尔顿酒店"),
    32859283:("two-transamerica-plaza","泛美中心二号楼"),
    260283289:("425-california","加利福尼亚街425号"),
    148741786:("580-california","加利福尼亚街580号"),
    32859640:("601-california","加利福尼亚街601号"),
}


def normal(a,b):
    return unit(np.array([a[1]-b[1],b[0]-a[0]]))


def trim(mat,g,y,h,t,off=0):
    for a,b in edges(g):
        n=normal(a,b)
        band(mat,a+off*n,b+off*n,y,h,t)


def pier(mat,p,y,h,w,d,u):
    mat.add_box(*xyz(p,y),w,h,d,math.atan2(u[1],u[0]),cap_bottom=True)


def service(m,g,y,h=1.7,size=1.):
    q=g.representative_point()
    x,z=q.x,q.y
    sz=min(size,q.distance(g.boundary)/7.9)
    if sz<.19:
        return
    m.dark.add_box(x,y+h*.38,z,11*sz,h*.76,6*sz)
    for i in range(8):
        for sign in (-1,1):
            m.silver.add_box(x,y+(.1+.085*i)*h,z+3*sz*sign,11*sz,.05,.14)
    for j in (-3.5,0,3.5):
        p=x+j*sz
        m.silver.add_cylinder(p,y+h*.74,z,1.4*sz,1.42*sz,h*.19,16)
        m.dark.add_cylinder(p,y+h*.925,z,1.31*sz,1.27*sz,h*.04,16)
        for k in range(6):
            m.silver.add_box(p,y+h*.983,z,2.48*sz,h*.03,.05,k*math.pi/6)


def garden(m,g):
    """A graded entry apron with three stairs, warm lamps and small street trees."""
    a,b=max(edges(g),key=lambda ab:np.linalg.norm(ab[1]-ab[0]))
    t=unit(b-a)
    n=normal(a,b)
    c=(a+b)/2
    w=min(np.linalg.norm(b-a)*.36,7.25)
    h=m.grade(*c)
    for j in range(4):
        band(m.paving,c-t*w+n*j*.39,c+t*w+n*j*.39,h+.61-.147*j,.21,.61)
    for j in (-1,1):
        p=c+t*w*j*.83+n*1.5
        m.silver.add_cylinder(p[0],h,p[1],.092,.08,4.7,10)
        m.warm.add_cylinder(p[0],h+4.69,p[1],.21,.23,.35,10)
        for k in (0,1):
            p=c+t*(w+3+k*5.5)*j+n*1.9
            y=m.grade(*p)
            pier(m.paving,p,y+.26,1.35,1.8,1.8,t)
            m.timber.add_cylinder(p[0],y+.4,p[1],.14,.1,3.9,9)
            m.foliage.add_sphere(p[0],y+4.3,p[1],1.62,2.19,1.6,8,11)
    band(m.dark,c-t*w,c+t*w,h+5.12,.43,4.5)
    band(m.warm,c-t*w+n*2.25,c+t*w+n*2.25,h+5.06,.11,.08)
    for v in np.linspace(-w,w,6):
        p=c+t*v
        m.silver.add_cylinder(p[0],h+.02,p[1],.132,.132,4.97,10)


def facade(m,g,lo,hi,floors,spacing,width,slab,finish=None,depth=.52,style="grid",cap=True):
    """Explicit recesses, not a texture. Match each structure's mullion cadence.
    Return piers run through multiple storeys. Spandrels project at floor lines."""
    finish=finish or m.stone
    height=(hi-lo)/floors
    for sid,(a,b) in enumerate(edges(g)):
        ln=np.linalg.norm(b-a)
        if ln<.48:
            wall(finish,a,b,lo,hi)
            continue
        t,n=unit(b-a),normal(a,b)
        count=max(1,round(ln/spacing))
        run=ln/count
        for j in range(count+1):
            q=a+t*j*run
            if j<count:
                # Single panels span the two mullions, behind the spandrel bands.
                wall(m.blue if (j+sid)%5==0 else m.glass,q,q+t*run,lo,hi)
            if style=="ribbon":
                dim=.076
            else:
                dim=width
            pier(finish,q+n*(.19*depth),(lo+hi)/2,hi-lo,min(dim,run*.78),depth,t)
            if style in ("fins","fluted","grid","grooves","hotel"):
                pier(m.silver if style!="hotel" else m.dark,q+n*depth*.59,(lo+hi)/2,
                     hi-lo,max(.061,min(dim*.17,.13)),.16,t)
            if style=="hotel" and j<count:
                for v in (.2,.4,.6,.8):
                    pier(m.dark,q+t*run*v+n*.08,(lo+hi)/2,hi-lo,.085,.2,t)
            for k in range(floors):
                y=lo+k*height
                if j==count:
                    break
                x=q+t*run*.5
                if (k*23+j*31+sid*7+j*k*5)%37<7:
                    wall(m.lightglass,q+t*dim*.44,q+t*(run-dim*.44),y+slab+.07,y+height-.24,.027)
                if style in ("grid","fins","hotel","ribbon","grooves"):
                    p=x+n*.1
                    span=run-min(dim,run*.86)
                    band(m.dark,p-t*span*.5,p+t*span*.5,y+height-.25,.105,.21)
        for k in range(floors):
            y=lo+height*k
            q=n*(depth*.16)
            if style=="serrated":
                # Continuous serrated aprons share the mullions at either end.
                # Only the outer wall and projecting sill and soffit are visible.
                wall(finish,a,b,y,y+slab,depth*.55)
                for h,sign in [(y,-1),(y+slab,1)]:
                    oriented(finish,[xyz(a,h),xyz(b,h),xyz(b+n*depth*.55,h),xyz(a+n*depth*.55,h)],(0,sign,0))
            else:
                band(finish,a+q,b+q,y+slab*.5,slab,depth*.81)
            if style in ("grid","fluted","hotel","ribbon"):
                band(m.silver if style!="hotel" else m.stone,a+q,b+q,y+slab,.083,depth*.94)
        if cap:
            band(finish,a,b,hi-.22,.44,depth)
    roof(m.stone,g,hi)


def lobby(m,g,top=7,finish=None):
    floor=min(-2.8,min(m.grade(*p) for p,_ in edges(g))-2)
    solid(m.paving,m.stone,g,floor,.26)
    facade(m,g,.25,top,1,2.5,.34,.38,finish or m.dark,.8,"fins")
    trim(m.warm,g,top-.56,.11,.19,.46)
    garden(m,g)


def ledge(m,g,y):
    trim(m.stone,g,y-.44,.76,.55)
    trim(m.led,g,y-.18,.076,.14,.28)


def shaft_555(m):
    # The serrated granite tower and the eroded outer bays are separate mapped
    # OSM parts, including the narrow end projections below the high parapet.
    m.pale.base_color=[.46,.28,.22,1]
    m.glass.base_color=[.18,.16,.17,1]
    m.blue.base_color=[.105,.11,.13,1]
    full=m.parts[1244283836]
    outer=[m.parts[j] for j in range(1244283832,1244283836)]
    core=m.parts[1243267628]
    lobby(m,m.poly,5.7,m.pale)
    # Lowest wing comprises an open-air plaza with the single-storey service wing.
    solid(m.pale,m.paving,m.parts[1244283830],.28,5.87)
    facade(m,full,5.69,225.95,51,3.31,.78,1.31,m.pale,.77,"serrated")
    for a,b in edges(full):
        n=normal(a,b)
        # Vertical window facets form a second tier of rounded bronze ribs.
        for h in (25,150,203):
            band(m.pale,a+n*.13,b+n*.13,h,1.12,.91)
        for j in (0,.5):
            p=a+j*(b-a)
            pier(m.dark,p+n*.13,116,219,.079,.29,unit(b-a))
    for g in outer:
        facade(m,g,5.75,208.8,47,3.25,.60,1.27,m.pale,.7,"serrated")
        trim(m.warm,g,208.61,.075,.21,.22)
    facade(m,core,225.92,237.38,2,2.7,1.2,1.64,m.pale,.81,"serrated")
    trim(m.warm,core,236.85,.15,.16,.35)
    service(m,full,226,3.7)


def california_345(m):
    lobby(m,m.poly,5.2)
    facade(m,m.parts[616812353],5.19,17.4,3,2.64,.52,1.7,m.pale,.79,"fins")
    # Separate wings climb round the two sides of the recessed central bridge.
    for key in [616812355,616812362,616812356,616812359,616812357,616812351,
                616812354,616812358,616812361]:
        part=m.parts[key]
        stories=m.levels[key]
        level={36:146.2,38:154.2,47:188.8,48:193.65}[stories]
        finish=m.pale if stories<47 else m.stone
        facade(m,part,17.39,level,stories-4,3.73,.92,1.49,finish,.50,"slab")
        trim(m.led,part,level-.22,.108,.26,.17)
    for key in (616812360,616812352):
        g=m.parts[key]
        x,z=g.centroid.coords[0]
        solid(m.stone,m.stone,g,152,200)
        m.silver.add_cylinder(x,199.8,z,.48,.26,12,12)
        for k in range(7):
            for j in range(8):
                p=x+j*.48
                p2=p+.48
                y=211.45-k*.34-j*.04
                points=[(p,y,z+.25*math.sin(j)),(p2,y-.04,z+.25*math.sin(j+1)),
                        (p2,y-.38,z+.25*math.sin(j+1)),(p,y-.34,z+.25*math.sin(j))]
                mat=m.blue if j<3 and k<4 else m.red if k%2==0 else m.stone
                mat.add_quad(*points)
                mat.add_quad(*points[::-1])


def embarcadero(m):
    lobby(m,m.poly,6.2)
    # Combine adjacent floor plates below each setback so internal walls are
    # never duplicated. Four recesses expose the actual stepped end walls.
    for a,b in [(1,35),(35,42),(42,45)]:
        g=sh.union_all([m.parts[k] for k in range(944870412,944870417) if m.levels[k]>=b])
        y=6.18+(a-1)*3.71
        h=6.18+(b-1)*3.71
        facade(m,g,y,h,b-a,1.36,.26,.85,m.pale,.66,"screen")
        for p,q in edges(g):
            m.warm.add_tube(xyz(p,y),xyz(p,h),.048,5)
            t=unit(q-p)
            for j in range(round(np.linalg.norm(q-p)/1.35)):
                x=p+t*(j*1.35)+normal(p,q)*.25
                pier(m.silver,x,(y+h)*.5,h-y,.09,.35,t)
        trim(m.warm,g,h-.12,.098,.23,.24)
    solid(m.stone,m.stone,m.parts[944870412],169.39,173.4)
    service(m,m.parts[944870412],173.4,.82,.52)


def electrical_650(m):
    g=m.poly
    lobby(m,g,6.7)
    for lo,hi,count in [(6.69,15.55,1),(15.55,132,29),(132,139.35,1)]:
        facade(m,g,lo,hi,count,3.21,.84,1.12 if count>1 else .65,m.stone,1.19,"grid")
    trim(m.stone,g,140.54,2.5,1.04)
    trim(m.led,g,141.8,.13,.33,.48)
    service(m,g,139.38,2.50,1.8)
    for i in range(3):
        m.dark.add_cylinder(i*3,139,-7,.12,.052,4+i*2,8)
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        for j in range(7):
            q=a+(b-a)*j/6
            pier(m.stone,q,3.66,7.72,1.28,1.9,t)
        for j in range(12):
            q=a+(b-a)*(j+.5)/12+n*.26
            for k in range(29):
                y=15.55+(k+.36)*116.45/29
                band(m.stone,q-t*1.19,q+t*1.19,y,.13,.73)


def metadata(data,grid):
    """Compile the reviewed evidence, keeping the raw footprint gate separate."""
    records=load(RAW/"osm/tall.json")["buildings"]
    if set(NAMES)!={int(t["uid"][4:]) for t in records}:
        raise ValueError("Reconcile the new high-rise inventory")
    ref=OUT/"building/references"
    save(ref/"footprint-inventory.json",load(RAW/"osm/inventory.json"))
    save(ref/"terrain-source.json",load(RAW/"raster/sources.json"))
    save(ref/"lidar-source.json",load(RAW.parent/"planning/elevation-core-ept/transamerica.json"))
    src=load(RAW/"osm/attribution.json")
    credit=[{k:v for k,v in q.items() if k not in ("groups",)} for q in src["sources"]]
    credit.extend([load(RAW/("raster/"+s+".json"))["attribution"] for s in ("dem","landcover")])
    credit.append(dict(name="USGS 3DEP California San Francisco B23 LiDAR",license="Public Domain",
        url="https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json",
        notes="Class 1 point distributions within OSM polygons. USGS 3DEP 2023 acquisition. NAVD88 metres."))
    credit.append(dict(name=AUTHOR,license="CC-BY-4.0",url="https://creativecommons.org/licenses/by/4.0/",
                       notes="Original parametric reconstruction. Reference photographs were inspected for architectural facts only."))
    def path(label,a,b,pitch,alt=None):
        def ht(q):
            return round(grid.sample(*q)+.36,3) if alt is None else alt
        heading=math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1]))%360
        return dict(name=label,lon=a[0],lat=a[1],altM=ht(a),endLon=b[0],endLat=b[1],endAltM=ht(b),
                    headingDeg=heading,pitchDeg=pitch)
    w,s,e,n=grid.bounds
    spawns=dict(overview=dict(name="从北面俯瞰泛美金字塔与金融区",lon=-122.39865,lat=37.79925,altM=325,
                              headingDeg=216,pitchDeg=-15.6,distanceM=618),
                drone=path("沿金字塔东翼飞行",(-122.40224,37.79624),(-122.40224,37.79492),0,128),
                drive=path("蒙哥马利街",(-122.40288,37.79332),(-122.402618,37.79201),10),
                walk=path("泛美中心西侧入口",(-122.403186,37.794946),(-122.403239,37.795249),22))
    cfg=dict(schemaVersion="theworld.region/v1",id=str(OUT),adcode="06075",
        name="旧金山 · 泛美金字塔与北金融区",nameEn="San Francisco · Transamerica and the Northern Financial District",
        description="从街角桁架到玻璃塔冠，沿蒙哥马利街和加利福尼亚街穿行北金融区。",
        origin=dict(lon=(w+e)/2,lat=(s+n)/2,altM=0),bounds=grid.bounds,
        coordinateSystem=dict(frame="ENU-Y-UP",units="meters",crs="EPSG:4326",verticalDatum="NAVD88 orthometric"),
        waterLevelM=.969,minimumBuildingAreaM2=.1,spawnPoints=spawns,cbdBoxes=[grid.bounds],scenicBoxes=[],
        license="TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)",
        attribution=credit,lighting=dict(glassGain=.135,facadeGain=.62,roadGain=.22))
    save(OUT/"manifest.json",cfg)
    registry=[]
    photos,keys,over={}, {}, {}
    for i,t in enumerate(records):
        uid=int(t["uid"][4:])
        slug,title=NAMES[uid]
        a=load(OUT/"building"/(slug+".json"))["architecturalAudit"]
        p=data[uid]["properties"]
        x,y=p["centroidLon"],p["centroidLat"]
        h=a["architecturalHeightM"]
        if h!=t["heightM"] or a["floors"]!=t["referenceFloors"]:
            raise ValueError(slug)
        enu=LocalENU(x,y)
        extent=max(math.hypot(*enu.to_xz(*c)) for c in data[uid]["geometry"]["coordinates"][0])
        registry.append(dict(id=slug,name=title,nameEn=a["officialName"],category="tower",tallBuildingRank=t["rank"],
                             file=f"landmarks/{slug}.glb",lon=x,lat=y,baseAltM=round(grid.sample(x,y),3),yawDeg=0,scale=1.,
                             cutoutRadiusM=0,replacesOsmIds=[uid],heightM=h,extentRadiusM=math.ceil(extent+8),
                             focusDistanceM=round(h*2.38),focusPitchDeg=19,focusYawDeg=153 if i==0 else 26+53*(i%6),
                             description=title+"，建筑高度 "+str(h)+" 米。",descriptionEn=a["structuralSystem"],
                             author=AUTHOR,generator="pipeline/build_san_francisco_transamerica.py",license="CC-BY-4.0"))
        keys[slug]=[]
        for j,q in enumerate(a["photoReferences"]):
            key=slug+"-"+str(j+1)
            photos[key]=q
            keys[slug].append(key)
        over[str(uid)]=dict(reference=keys[slug][0],facadeMaterial="mat_glass_curtain_charcoal" if uid in
                            (288511106,260283289) else "mat_facade_office_stone",
                            archetype="modern_curtain_tower",roofMaterial="mat_concrete_architectural",roofShape="flat",
                            heightM=h,heightSource=t["references"][0])
    save(OUT/"landmarks/registry.json",dict(schemaVersion="theworld.landmarks/v1",regionId=str(OUT),landmarks=registry,
                                           attribution=[credit[0],credit[-1]]))
    save(ref/"reviewed.json",dict(photos=photos,landmarkViews=keys,overrides=over,financialGlass="mat_glass_curtain_charcoal",
                                  usage="Evidence-only photographs. No photographic pixels distributed. Unverified camera heights remain null."))


def compile_block():
    import subprocess
    import sys
    def run(tool,*args):
        subprocess.run([sys.executable,"pipeline/"+tool+".py","--region-dir",str(OUT),*map(str,args)],check=True)
    ref=OUT/"building/references"
    run("scout_building_references","--osm-zip",RAW/"osm/transamerica.zip")
    result=load(ref/"scouted-references.json")
    for record in result["landmarks"]:
        rows=record["wikimediaCommonsPhotos"]
        record["wikimediaCommonsPhotos"]=[f for f in rows if "commons.wikimedia.org" in f["descriptionUrl"]]
        record["professionalPhotoReferences"]=[f for f in rows if "commons.wikimedia.org" not in f["descriptionUrl"]]
    save(ref/"scouted-references.json",result)
    styles=load(ref/"style-overrides.json")
    for uid,source in load(RAW/"osm/height-overrides.json")["overrides"].items():
        if not uid.isdigit() or int(uid) not in NAMES:
            styles["overrides"].setdefault(uid,{}).update(source)
    for i,v,url in [(256072715,91.5,"montgomery-washington-tower/32338"),(32859357,94.2,"bank-of-america-center-annex-building/32342")]:
        styles["overrides"].setdefault(str(i),{}).update(heightM=v,heightSource="https://www.skyscrapercenter.com/building/"+url)
    # A small number of largely anonymous low-rise masonry buildings
    # have neither OSM levels nor a matched Overture roof height. Keep
    # their geometry. Estimate the eaves from robust upper returns.
    from collections import Counter
    from build_region import _parse_height
    with np.load(RAW.parent/"planning/elevation-core-ept/transamerica.npz") as a:
        x,y,z,c=(a[k] for k in "xyzc")
    grid=RasterGrid(load(RAW/"raster/ground.json"))
    for uid,f in footprints().items():
        p=f["properties"]
        ov=styles["overrides"].get(str(uid),{})
        h=ov.get("heightM") or _parse_height(p)
        if h is None:
            g=sh.geometry.shape(f["geometry"]).buffer(-.000003)
            base=grid.sample(p["centroidLon"],p["centroidLat"])
            returns=z[(c==1)&sh.contains_xy(g,x,y)]-base
            if len(returns)>=10:
                h=round(float(np.percentile(returns,85)),1)
                ov.update(heightM=h, heightSource="USGS 3DEP CA San Francisco B23, class 1, inset 0.000003 degrees, P85 above centroid grade",
                          returnCount=len(returns))
            elif uid==148740506:
                # Batter Bakery, a seven-square-metre kiosk. A single
                # 4.0 m return is consistent with a one-storey estimate.
                h=4.
                ov.update(heightM=h,heightSource="OSM way 148740506 kiosk. One-storey estimate with a single B23 sample.")
        if h and h<=20.0 and not ov.get("facadeMaterial"):
            ov.update(facadeMaterial="mat_facade_brick_academic" if uid%3 else "mat_facade_office_stone",
                      archetype="academic_campus",roofShape="flat",roofMaterial="mat_concrete_architectural",
                      rationale="Low-rise brick or stone infill proxy. Use of the masonry material does not imply educational use.")
        if ov:
            styles["overrides"][str(uid)]=ov
    styles["summary"]["totalOverrides"]=len(styles["overrides"])
    styles["summary"]["byArchetype"]=dict(Counter(q["archetype"] for q in styles["overrides"].values() if "archetype" in q))
    save(ref/"style-overrides.json",styles)
    run("build_region","--osm-zip",RAW/"osm/transamerica.zip","--dem-json",RAW/"raster/dem.json",
        "--ground-json",RAW/"raster/ground.json","--landcover-json",RAW/"raster/landcover.json")


def inset(g,k):
    c=np.array(g.centroid.coords[0])
    return sh.transform(g,lambda q:c+(q-c)*k)


def tapered(m,g,y,h,scale,pitch,coat=None):
    """Sloping curtain sides with projecting full-depth metal seam strips."""
    c=np.array(g.centroid.coords[0])
    coat=coat or m.blue
    for a,b in edges(g):
        n=normal(a,b)
        u,v=c+(a-c)*scale,c+(b-c)*scale
        oriented(coat,[xyz(a,y),xyz(b,y),xyz(v,h),xyz(u,h)],xyz(n,0))
        for t in np.linspace(0,1,max(2,round(np.linalg.norm(b-a)/pitch)+1)):
            p,q=a+t*(b-a),u+t*(v-u)
            m.silver.add_tube(xyz(p+n*.035,y),xyz(q+n*.035,h),.098,5)
        for t in np.linspace(0,1,6):
            low=y+t*(h-y)
            band(m.dark,a+(u-a)*t,b+(v-b)*t,low,.166,.22)
    g2=inset(g,scale)
    roof(m.stone,g2,h)
    return g2


def montgomery_505(m):
    g=m.poly
    lobby(m,g,9,m.pale)
    facade(m,g,8.99,89.2,18,3.22,1.42,1.49,m.stone,.78,"fins")
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        ln=np.linalg.norm(b-a)
        num=round(ln/3.22)
        for j in range(num):
            p=a+(j+.5)*(b-a)/num
            pier(m.stone,p,89.1,.76+1.12*(1-abs(j-num/2)/(num/2)),.51,.75,t)
            # Concentric tracery circles along the lower granite band.
            c=p+n*.56
            loop=[xyz(c+t*.81*math.sin(q),7.17+.81*math.cos(q)) for q in np.linspace(0,math.tau,14)]
            m.pale.add_polyline_tube(loop,.085,5)
    upper=tapered(m,inset(g,.93),89.16,108.2,.685,.91)
    ledge(m,upper,108.39)
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        c=(a+b)/2
        for sign in (-1,1):
            p=c+n*(-1.4)+t*sign*4.14
            q=c+n*(-6.85)+t*sign*4.14
            beam(m.stone,xyz(p,89.18),xyz(q,109.44),.67)
        band(m.stone,c-n*6.66-t*4.03,c-n*6.66+t*4.03,108.48,3.29,.87)
        band(m.led,c-n*6.35-t*3.88,c-n*6.35+t*3.88,109.82,.17,.14)
    spire=m.parts[1279459283]
    solid(m.silver,m.silver,spire,107.8,121.35)
    x,z=spire.centroid.coords[0]
    for y,r,h in [(121,1.06,2.85),(123.85,.65,2.24),(126.09,.15,3.2)]:
        m.silver.add_cylinder(x,y,z,r,.77*r,h,8)
    m.red.add_cylinder(x,129.26,z,.18,.18,.24,8)


def battery_275(m):
    # Vertical fluted bays, each with its own gable. The middle of the
    # stepped crown is three storeys higher than the outer end bays.
    g=m.poly
    lobby(m,g,7)
    facade(m,g,6.98,103.48,27,1.64,.28,.91,m.stone,.71,"fins")
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        delta=(b-a)/5
        for i in range(5):
            centre=a+(i+.5)*delta
            ymax=122.64-abs(i-2)*3.58
            def profile(s):
                return ymax-3.41*abs(s)*2
            for j in range(6):
                p=centre+(j/6-.5)*delta
                q=p+delta/6
                y,z=profile(j/6-.5),profile((j+1)/6-.5)
                oriented(m.blue,[xyz(p,103.42),xyz(q,103.42),xyz(q,z),xyz(p,y)],xyz(n,0))
                pier(m.stone,p+n*.16,(103+y)*.5,y-103,.31,.91,t)
                for level in range(3):
                    h1=y-level*3.6
                    h2=z-level*3.6
                    beam(m.stone,xyz(p+n*.29,h1),xyz(q+n*.29,h2),.66)
                m.led.add_tube(xyz(p+n*.67,y),xyz(q+n*.67,z),.049,5)
                # Connect the folded parapet to a recessed plant enclosure.
                oriented(m.dark,[xyz(p,y-.15),xyz(q,z-.15),xyz(q-n*3.8,112.6),xyz(p-n*3.8,112.6)],(0,1,0))
            p=a+delta*i
            h=ymax-3.13
            pier(m.stone,p+n*.23,(7+h)*.5,h-7,.94,1.05,t)
            if i:
                prev=122.64-abs(i-3)*3.58-3.41
                now=ymax-3.41
                lo,hi=sorted([prev,now])
                pier(m.stone,p,(lo+hi)/2,hi-lo+.16,.86,1.03,t)
    core=g.buffer(-3.4,join_style="mitre")
    solid(m.stone,m.stone,core,103.42,112.9)
    service(m,core,112.9,4.5)


def montgomery_456(m):
    g=m.poly
    lobby(m,g,11.2,m.pale)
    trim(m.pale,g,10.32,1.93,1.25)
    trim(m.stone,g,11.58,.57,2.12)
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        if np.linalg.norm(b-a)<15:
            continue
        for j in range(8):
            p=a+(j+.5)*(b-a)/8+n*.43
            m.pale.add_cylinder(*xyz(p,.41),.51,.4,8.9,12)
            for y in (1.05,1.37,8.84,9.2):
                pier(m.stone,p,y,.26,1.15,1.23,t)
        for y in (9.7,10.1):
            band(m.stone,a+n*.55,b+n*.55,y,.185,.65)
    facade(m,g,11.94,105.8,23,2.14,.91,1.46,m.stone,.87,"fins")
    facade(m,g,105.7,110.7,1,3.62,.64,.28,m.silver,.97,"fins")
    solid(m.stone,m.stone,g,110.61,115.2)
    # The enclosed stair/elevator shaft is on the south-east return.
    arm=np.array([(8.2,15.3),(9.3,22.3),(17.4,21),(10.9,-20.5),(3.2,-19.2)])
    solid(m.stone,m.stone,sh.Polygon(arm).buffer(.13,join_style="mitre"),11.91,113.8)
    trim(m.led,g,110.74,.106,.38)
    service(m,g,115.2,1.16)


def hilton(m):
    g=m.parts[1092160236]
    lobby(m,m.poly,8.2,m.pale)
    trim(m.pale,m.poly,8.64,.91,.55)
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        if np.linalg.norm(b-a)<26:
            wall(m.pale,a,b,8.1,108)
            for y in np.linspace(8.2,107.9,17):
                band(m.stone,a+n*.06,b+n*.06,y,.062,.16)
            continue
        wall(m.glass,a,b,8.11,108)
        for j in (0,1):
            u=a+(b-a)*j
            if j:
                u-=t*7.1
            wall(m.stone,u,u+t*7.1,8.1,109,.44)
            pier(m.pale,u+n*.41,58,102,1.85,1.35,t)
        delta=(b-a-14.2*t)/6
        start=a+t*7.1
        for i in range(7):
            p=start+delta*i
            pier(m.stone,p+n*.58,57,98,.61,1.51,t)
            if i==6:
                continue
            for j in range(26):
                lo=8.3+j*3.53
                band(m.pale,p+n*.67,p+n*.67+delta,lo+.57,1.14,.83)
                band(m.silver,p+n*1.03,p+n*1.03+delta,lo+1.12,.094,.23)
                for k in range(6):
                    q=p+delta*k/6
                    if (k*9+j*3+i*4)%13<2:
                        wall(m.lightglass,q,q+delta/6,lo+1.17,lo+3.35,.065)
                    pier(m.dark,q+n*.15,lo+2.28,2.42,.085,.28,t)
        band(m.stone,a+n*.42,b+n*.42,106.65,3.34,1.6)
        band(m.warm,start+n*1.35,start+n*1.35+delta*6,104.95,.13,.20)
    roof(m.stone,g,107.87)
    trim(m.pale,g,108.4,1.17,.78)
    service(m,g,107.85,2.1)
    for x,z in [(-24,-10.96),(32,8.74)]:
        m.stone.add_box(x,109.55,z,5.4,3.5,5.2,-.15)


def two_transamerica(m):
    g=m.poly
    lobby(m,g,9,m.pale)
    solid(m.blue,m.stone,g,8.98,109.8)
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        ln=np.linalg.norm(b-a)
        count=round(ln/2.77)
        step=(b-a)/count
        for i in range(count):
            p=a+i*step
            pier(m.stone,p+n*.38,59,101,.42,.91,t)
            # Three facets of each hood stand forward of a recessed bay.
            pts=[p+n*.23,p+n*.81+.24*step,p+n*.81+.76*step,p+n*.23+step]
            for j in range(18):
                y=9+j*5.57
                for u,v in zip(pts,pts[1:]):
                    wall(m.stone,u,v,y,y+2.94)
                    band(m.stone,u,v,y+2.95,.115,.62)
                    band(m.pale,u,v,y+.18,.29,.58)
                if (i*3+j*7)%13<3:
                    wall(m.lightglass,p,p+step,y+3.02,y+5.49,.026)
                for h in [3.39,3.72]:
                    band(m.silver,p+n*.3,p+n*.3+step,h+y,.059,.088)
                pier(m.dark,p+.5*step+n*.11,y+4.29,2.64,.097,.38,t)
    ledge(m,g,110.29)
    service(m,g,109.76,.5)


def california_425(m):
    g=m.poly
    m.glass.base_color=[.24,.19,.17,1]
    m.blue.base_color=[.15,.13,.14,1]
    lobby(m,g,6.51)
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        for j in range(7):
            x=a+(b-a)*j/7
            d=(b-a)/7
            pts=[x,x+.46*d+n*.52,x+d]
            for v,u in zip(pts,pts[1:]):
                wall(m.glass,v,u,6.5,108.8)
                pier(m.dark,v,57.62,102.38,.13,.23,unit(u-v))
                for k in range(25):
                    y=6.5+k*3.75
                    band(m.dark,v,u,y+.41,.82,.13)
                    band(m.silver,v,u,y+.014,.041,.21)
                    if (k*7+j*5)%17<=2:
                        wall(m.lightglass,v,u,y+1,y+3.66,.018)
                for u0 in np.linspace(0,1,5):
                    pier(m.dark,v+(u-v)*u0+n*.09,104.59,8.52,.10,.19,t)
    trim(m.silver,g,108.7,.52,.46)
    trim(m.led,g,108.92,.081,.18,.20)
    roof(m.dark,g,107.33)
    service(m,g,107.31,2.09)


def california_580(m):
    g=m.poly
    lobby(m,g,9,m.pale)
    solid(m.glass,m.stone,g,8.9,94.83)
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        w=np.linalg.norm(b-a)
        centre=(a+b)/2
        for side in (-1,1):
            col=centre+side*w*.397*t
            for q in range(4):
                p=col+t*((q-1.5)*w*.067)+n*.29
                pier(m.pale,p,51.9,85.87,1.15,.93,t)
            for j in range(20):
                y=9.1+j*4.28
                band(m.stone,col-t*w*.103+n*.23,col+t*w*.103+n*.23,y+.72,1.44,.76)
            rad=.084*w
            for j in (-1,1):
                pier(m.pale,col+t*j*rad+n*.46,3.29,6.2,.87,1.21,t)
            curve=[xyz(col+rad*math.cos(v)*t+n*.51,6.07+rad*math.sin(v)) for v in np.linspace(0,math.pi,15)]
            m.pale.add_polyline_tube(curve,.46,8)
        for j in range(4):
            c=centre+(j-1.5)*w*.146*t
            pts=[c+n*(.11+1.32*math.sin(k))+.062*w*math.cos(k)*t for k in np.linspace(math.pi,0,8)]
            for k,(l,r) in enumerate(zip(pts,pts[1:])):
                wall(m.blue,l,r,9,94.7)
                pier(m.silver,l,51.86,85.8,.069,.11,t)
                for f in range(20):
                    y=9.06+4.28*f
                    wall(m.stone,l,r,y,y+1.48,.04)
                    band(m.silver,l,r,y+1.48,.057,.09)
                    if (f*11+j*7+k)%19<=3:
                        wall(m.lightglass,l,r,y+1.55,y+4.19,.029)
        for j in range(5):
            p=centre+t*(j-2)*w*.146+n*.43
            m.stone.add_cylinder(*xyz(p,8.8),.46,.46,86.2,12)
        # Small abstract silhouettes along the mansard cornice.
        for j in (-1,0,1):
            p=centre+t*j*w*.164+n*.57
            m.pale.add_lathe(*p,[(.58,95.4),(.38,96.64),(.62,98.03),(.24,98.27)],10)
            m.pale.add_sphere(*xyz(p,98.62),.37,.47,.42,7,10)
            for sign in (-1,1):
                m.pale.add_polyline_tube([xyz(p+t*sign*.39,97.91),xyz(p+t*sign*.91,97.33),
                                          xyz(p+t*sign*.53,96.89)],.143,6)
    trim(m.pale,g,95.14,1.03,1.88)
    trim(m.warm,g,95.42,.117,.21,1.01)
    upper=tapered(m,g,95.55,104.6,.865,1.01,m.dark)
    trim(m.dark,upper,104.5,.69,.71)
    service(m,upper,104.6,2.4,1.7)


def california_601(m):
    lobby(m,m.poly,5.03)
    for k,h in [(1244281565,19.4),(1244281566,10.9)]:
        facade(m,m.parts[k],5,h,3 if h>13 else 1,2.5,.12,2.47,m.stone,.89,"ribbon")
    g=m.parts[1244281564]
    facade(m,inset(g,.86),5.01,21.6,3,2.63,.14,2.38,m.pale,.53,"ribbon")
    roof(m.stone,g,21.59)
    trim(m.dark,g,21.91,.64,.93)
    facade(m,g,22.18,102.58,18,1.84,.095,2.17,m.stone,.86,"ribbon")
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        for q in (a+t*1.15,b-t*1.15):
            pier(m.dark,q+n*.49,62.49,80.86,1.13,.56,t)
        for k in range(18):
            band(m.silver,a+n*.54,b+n*.54,22.2+k*4.468,.16,.36)
            for q in (a+t*.73,b-t*.73):
                pier(m.dark,q+n*.54,23.31+k*4.468,2.17,.97,.62,t)
        for q in np.linspace(.02,.98,24):
            pier(m.silver,a+q*(b-a),103.93,2.73,.12,.26,t)
        band(m.led,a+n*.07,b+n*.07,102.68,.097,.77)
    trim(m.stone,g,102.9,.48,2.63)
    trim(m.silver,g,105.21,.24,.54)
    service(m,g,102.53,2.9,1.9)
    c=g.centroid
    for j in range(3):
        m.silver.add_cylinder(c.x+j*4,102.53,c.y-6,.32,.25,3.43,10)
        m.silver.add_sphere(c.x+4*j,105.29,c.y-6,.94,1.11,.22,8,12)


MODELS=[pyramid,shaft_555,california_345,embarcadero,electrical_650,montgomery_505,
        battery_275,montgomery_456,hilton,two_transamerica,california_425,california_580,california_601]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only",nargs="+",help="Rebuild selected landmark slugs only")
    ap.add_argument("--all",action="store_true",help="Also prepare metadata and compile district layers")
    args=ap.parse_args()
    data=footprints()
    ground=RasterGrid(load(RAW/"raster/ground.json"))
    parts=load(RAW/"osm/building-parts.geojson")["features"]
    if args.all:
        metadata(data,ground)
    for (uid,(name,title)),fn in zip(NAMES.items(),MODELS,strict=True):
        if args.only and name not in args.only:
            continue
        m=Model(data[uid],ground)
        m.parts={}
        m.levels={}
        for feat in parts:
            t=feat["properties"]
            if t["parentUid"]==f"way/{uid}":
                index=int(t["uid"].split("/")[-1])
                m.parts[index]=m.local(feat["geometry"])
                m.levels[index]=int(t.get("building:levels",0))
        fn(m)
        if fn!=pyramid:
            m.render(name)
    if args.all:
        compile_block()


if __name__=="__main__":
    main()
