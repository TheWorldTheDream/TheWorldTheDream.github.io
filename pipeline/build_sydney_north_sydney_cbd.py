#!/usr/bin/env python3
"""Ten independent photo-audited North Sydney tower models."""
import math,json
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import Polygon,box
from shapely import affinity
from gltf_util import REPO_ROOT,MeshBuilder,write_glb
from build_san_francisco_ferry_landmarks import roof,solid,wall,edges,xyz,polys
from build_sf_transbay_south_landmarks import edge_frame,fascia,balcony
from build_san_francisco_salesforce_core import beam

REGION=REPO_ROOT/'oceania/australia/new-south-wales/sydney/north-sydney-cbd'
RAW=REPO_ROOT/'raw-sources/sydney/north-sydney-cbd'
REF=REGION/'building/references/model-geometry.json'
SPECS={
 21:('88-walker',179.4,50,(.62,.84,1.),(.07,.12,.17),(.56,.63,.65)),
 27:('victoria-cross-tower',170.,42,(.83,.94,.98),(.10,.13,.15),(.82,.77,.62)),
 34:('1-denison-street',158.65,39,(.56,.80,.94),(.056,.103,.13),(.66,.68,.66)),
 42:('100-mount-street',151.8,38,(.68,.87,.98),(.075,.106,.137),(.73,.73,.70)),
 72:('northpoint-tower',131.,35,(.50,.76,.93),(.05,.077,.113),(.86,.85,.81)),
 84:('177-pacific-highway',125.,32,(.45,.66,.90),(.046,.064,.107),(.53,.54,.49)),
 95:('optus-plaza',120.,29,(.42,.55,.72),(.037,.052,.058),(.48,.23,.12)),
 104:('berry-square',115.,36,(.58,.82,.94),(.056,.084,.112),(.92,.90,.82)),
 108:('zurich-tower',112.67,29,(.94,.61,.38),(.165,.091,.054),(.58,.42,.28)),
 110:('innovation-place',112.,25,(.55,.90,.92),(.057,.123,.116),(.80,.83,.81)),
}

def load(p):return json.loads(p.read_text())
def write(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')

def geom(records):
    return sh.union_all([Polygon(p[0],p[1:]).buffer(0) for p in records])

def mat(i,c,**kw):return MeshBuilder(i,material_id=i,base_color=(*c,1),**kw)

def materials(rank):
    _,_,_,color,em,frame=SPECS[rank]
    return {
      'glass':mat('mat_glass_clear_structural',color,emissive=em,metallic=.15,roughness=.58),
      'glass2':mat('mat_glass_clear_structural',tuple(x*.88 for x in color),emissive=tuple(x*.82 for x in em),metallic=.15,roughness=.62),
      'shadow':mat('mat_glass_clear_structural',tuple(x*.56 for x in color),emissive=tuple(x*.30 for x in em),metallic=.1,roughness=.65),
      'rail':mat('mat_glass_clear_structural',(.57,.80,.90),emissive=(.025,.043,.055),metallic=.12,roughness=.56,double_sided=True),
      'warm':mat('mat_glass_clear_structural',(.74,.53,.28),emissive=(.22,.15,.07),metallic=.12,roughness=.6),
      'concrete':mat('mat_concrete_architectural',frame,metallic=.02,roughness=.78),
      'stone':mat('mat_stone_travertine_warm',(.64,.56,.44),metallic=.01,roughness=.83),
      'fin':mat('mat_metal_champagne_bronze' if rank in (21,95,108) else 'mat_metal_anodized_silver',(.88,.89,.88) if rank==27 else frame,metallic=.18,roughness=.76),
      'bright':mat('mat_metal_anodized_silver',(.90,.89,.86),metallic=.16,roughness=.65),
      'dark':MeshBuilder('shadowed_panel',base_color=(.055,.072,.084,1),metallic=.05,roughness=.75),
      'roof':mat('mat_concrete_architectural',(.37,.38,.37),metallic=.01,roughness=.85),
      'led':MeshBuilder('concealed_architecture_LED',base_color=(.88,.64,.23,1),emissive=(.48,.27,.055),metallic=.02,roughness=.78),
      'gold':MeshBuilder('architectural_brass_trim',base_color=(.63,.38,.072,1),metallic=.14,roughness=.72),
      'green':MeshBuilder('roof_terrace_planting',base_color=(.16,.35,.10,1),metallic=.0,roughness=.9),
      'red':MeshBuilder('obstruction_light',base_color=(.9,.065,.04,1),emissive=(.8,.015,.008)),
    }


def rounded(a,b,c,d,r):
    if min(c-a,d-b)<=r*2:return box(a,b,c,d)
    return box(a+r,b+r,c-r,d-r).buffer(r,quad_segs=5)


def ringlist(g):
    return [np.asarray(p.exterior.coords[:-1]) for p in polys(sh.orient_polygons(g,exterior_cw=True)) if p.area>.1]


def floor(m,rank,g,y0,y1,index,nfloors,wing=None):
    """Physical bays and projections, with each tower's own material and elements."""
    dy=y1-y0;lh={21:.16,27:.085,34:.30,42:.13,72:.43,84:.14,95:.17,104:.31,108:.20,110:.33}[rank]
    for ring in ringlist(g):
        for i,(a,b) in enumerate(zip(ring,np.roll(ring,-1,axis=0))):
            d=b-a;L=np.linalg.norm(d)
            if L<.06:continue
            u=d/L;n=np.array([-u[1],u[0]]);pairs=max(1,round(L/(1.55 if rank in (27,84) else 2.2 if rank in (21,34,108) else 2.48)))
            primary=m['concrete'] if rank in (72,95,104,110) else m['fin'];mat=m['glass']
            if rank==21 and wing==1:mat=m['glass2']
            if rank==27 and index in (11,24,35):lh=.24
            if rank==34:primary=m['bright']
            if rank==42:primary=m['fin']
            fascia(primary,a,b,y0,y0+lh,.26 if rank in (34,72,104,110) else .095)
            for j in range(pairs):
                p=a+d*j/pairs;q=a+d*(j+1)/pairs
                mat2=m['glass2'] if (i*13+j*j*7+index*17)%17==3 else mat
                if (index*index*13+j*31+i*43)%127==7:mat2=m['warm']
                if rank==95:
                    # Reddish-brown pilasters create the actual strong vertical rhythm.
                    width=.34 if j%3==0 else .15
                    dx=(q-p)*width
                    wall(m['concrete'],p,p+dx,y0+lh,y1,.12)
                    wall(mat2,p+dx,q,y0+lh,y1-.03,-.19)
                    edge_frame(m['fin'],p,p+u*.15,y0,y1,.29,.17)
                    continue
                if rank==104:
                    # The curved apartment body carries genuine projecting balconies.
                    # White masonry/piers surround the recessed transparent windows.
                    dx=(q-p)*.22
                    wall(m['concrete'],p,p+dx,y0+lh,y1,.16)
                    wall(m['concrete'],q-dx,q,y0+lh,y1,.16)
                    wall(mat2,p+dx,q-dx,y0+lh,y1-.10,-.20)
                    if L>2.0 and (i%3!=0 or abs(u[0])>.65):
                        balcony({'concrete':m['concrete'],'rail':m['rail'],'metal':m['bright']},p,q,y0+.04,1.10)
                    edge_frame(m['bright'],p,p+u*.09,y0+lh,y1,.15,.12)
                    continue
                dark_strip=rank==108 and abs(u[0])>.7 and abs(j-pairs*.45)<.8
                dark_strip|=rank==84 and abs(u[1])>.8 and j in (0,pairs-1)
                dark_strip|=rank==42 and abs(u[1])>.8 and j in (0,pairs-1)
                if dark_strip:mat2=m['shadow']
                wall(mat2,p,q,y0+lh,y1-.045,-.075 if dark_strip else 0)
                width=.20 if rank==27 else .085 if rank==34 else .115 if rank in (21,42,108) else .14
                edge_frame(m['fin'],p,p+u*width,y0+lh,y1-.03,.46 if rank==27 else .32 if rank==84 else .17,width)
            if rank==27 and index in (11,24,35):
                fascia(m['gold'],a,b,y0+.26,y0+.49,.18)
            if rank==21 and index in (4,9,24,36,45):
                fascia(m['led'],a,b,y0+.10,y0+.15,.055)
            if rank==95 and i%2==0 and L>9:
                # Projecting full-height red granite fins at prominent corners.
                edge_frame(m['concrete'],a,a+u*.55,y0,y1,.58,.58)
            if rank==110 and L>3:
                fascia(m['bright'],a,b,y0+lh,y0+lh+.075,.40)


def podium(m,rank,g,y0,y1,rows,foundation):
    solid(m['stone'],m['roof'],g,foundation,y0)
    y=np.linspace(y0,y1,rows+1)
    for i in range(rows):
        for a,b in edges(g):
            d=b-a;L=np.linalg.norm(d)
            if L<.04:continue
            nb=max(1,round(L/3.75));u=d/L
            fascia(m['stone'] if rank in (95,104) else m['fin'],a,b,y[i],y[i]+.35,.13)
            for j in range(nb):
                p=a+d*j/nb;q=a+d*(j+1)/nb
                wid=min(.28,L/nb*.25)
                wall(m['glass2'],p+u*wid,q-u*wid,y[i]+.38,y[i+1]-.12,-.16)
                edge_frame(m['stone'] if rank==95 else m['fin'],p,p+u*wid,y[i],y[i+1],.36,wid)
    roof(m['roof'],g,y1)
    for a,b in edges(g):fascia(m['concrete'],a,b,y1-.18,y1+.18,.20)


def screen(m,g,h0,h1,key='glass2',offset=.14):
    solid(m['dark'],m['roof'],g,h0,h1-.25)
    for a,b in edges(g):
        d=b-a;L=np.linalg.norm(d)
        if L<.06:continue
        wall(m[key],a,b,h0,h1,.06)
        for j in range(max(1,round(L/1.6))):
            p=a+d*j/max(1,round(L/1.6))
            edge_frame(m['fin'],p,p+d/L*.13,h0+.06,h1-.04,offset,.14)
        fascia(m['fin'],a,b,h1-.25,h1,.18)


def stack(m,rank,section,ys,nfloors):
    prev=None
    for i,(a,b) in enumerate(zip(ys[:-1],ys[1:])):
        g=section(i,a)
        if isinstance(g,list):
            union=sh.union_all(g)
            for k,v in enumerate(g):floor(m,rank,v,a,b,i,nfloors,k)
        else:
            union=g;floor(m,rank,g,a,b,i,nfloors)
        if prev is not None and not prev.equals(union):
            roof(m['roof'],prev.difference(union),a)
        prev=union
    roof(m['roof'],prev,ys[-1])
    return prev


def walker(m,data,parent,tower,h,nfloors):
    # True firehouse cantilever: the southern 10m of the mapped floor plate
    # is suspended above the separate heritage property, preserved as OSM context.
    a,b,c,d=tower.bounds;split=c-(c-a)*.29
    lower=tower.intersection(box(a-1,b+9.8,c+1,d+1))
    podium(m,21,lower,0,14.,4,min(-2.8,data['groundMin']-data['base']-2.6))
    left=rounded(a,b,split,d,2.8);right=rounded(split+.22,b+.3,c,d-.1,2.85)
    # Hotel and office tower maintain two tall rounded vertical forms.
    def section(i,y):
        if y<85:return [left,right]
        return [affinity.scale(left,.985,1.,origin='center'),right]
    apex=h-3.7
    prev=stack(m,21,section,np.linspace(14.,apex,46),nfloors)
    # Gold petal-like soffit triangles and illuminated structure at cantilever.
    for a0,b0 in edges(tower.difference(lower)):
        d0=b0-a0;L=np.linalg.norm(d0);count=max(1,round(L/2.0))
        for j in range(count):
            p=a0+d0*(j+.5)/count;u=d0/L;v=np.array([-u[1],u[0]])
            q=p+v*2.
            beam(m['gold'],xyz(p-u*.75,13.78),xyz(q,13.78),.14,.14)
            beam(m['led'],xyz(p+u*.75,13.78),xyz(q,13.78),.105,.12)
    for poly in polys(tower.difference(lower)):
        for tri in sh.constrained_delaunay_triangles(poly).geoms:
            a0=np.array(tri.exterior.coords[:3])
            if np.cross(np.r_[a0[1]-a0[0],0],np.r_[a0[2]-a0[0],0])[2]<0:a0=a0[::-1]
            m['stone'].add_mesh(np.array([xyz(q,13.90) for q in a0]),np.array([0,1,2]))

    for s in section(46,apex):screen(m,s.buffer(-.12),apex,h,'glass2')
    return


def victoria(m,data,parent,tower,h,nfloors):
    # The real tower has two vertical stacks of modules of different heights
    # and projection depths, separated by a deep glazed vertical slot.
    ph=14.5;podium(m,27,parent,0,ph,3,min(-2.8,data['groundMin']-data['base']-2.6))
    main=[box(-26,-10,2.0,22),box(-30,-12,3.,23),box(-23,-10,2.5,20)]
    aux=[box(3.,-8.,22,21),box(4.,-12.,24.,23),box(3.5,-9.,19.,19.)]
    ys=np.linspace(ph,h-4.6,39)
    def section(i,y):
        j=0 if i<12 else 1 if i<25 else 2
        a=main[j];b=aux[j]
        if i in (11,24):
            a=a.buffer(-.65);b=b.buffer(-.65)
        return [a,b] if i<35 else [a]
    prev=stack(m,27,section,ys,nfloors)
    # Deep dark shadow belts between the cantilevered boxes and brass soffits.
    for i,k in ((12,1),(25,2)):
        z=ys[i]
        for g in (main[k],aux[k]):
            for a,b in edges(g):fascia(m['gold'],a,b,z-.12,z+.28,.38)
        gap=sh.union_all([main[k-1],aux[k-1]]).difference(sh.union_all([main[k],aux[k]]))
        roof(m['green'],gap,z+.05)
    screen(m,main[2].buffer(-.12),h-4.6,h,'glass2')
    screen(m,aux[2].buffer(-.12),ys[35],ys[35]+2.6,'glass2')
    # Uppermost fins project above the roofline, so the top silhouette carries
    # the ribbed white architectural screen in the completed photo.
    for g,start,top in [(main[2],h-4.6,h),(aux[2],ys[35],ys[35]+2.6)]:
        for a,b in edges(g):
            d=b-a;L=np.linalg.norm(d)
            nb=max(1,round(L/1.5))
            for j in range(nb):
                p=a+d*j/nb;edge_frame(m['bright'],p,p+d/L*.18,start,top,.49,.22)


def denison(m,data,parent,tower,h,nfloors):
    podium(m,34,parent,0,12.5,3,min(-2.8,data['groundMin']-data['base']-2.6))
    # Narrow taper of the northern face. Rounded corners and strong horizontal
    # spandrels distinguish the envelope from the rectilinear site perimeter.
    a,b,c,d=parent.bounds
    def section(i,y):
        t=y/h;front=a+5+10.1*t;back=c-25+2.2*t
        return rounded(front,b+.5+1.3*t,back,d-.6,4.4)
    prev=stack(m,34,section,np.linspace(12.5,h-5.0,37),nfloors)
    screen(m,prev.buffer(-.2),h-5.,h,'glass2')


def mount(m,data,parent,tower,h,nfloors):
    podium(m,42,parent,0,8.4,2,min(-2.8,data['groundMin']-data['base']-2.6))
    top=h-4.25;ys=np.linspace(8.4,top,36)
    stack(m,42,lambda i,y:tower,ys,nfloors)
    a,b,c,d=tower.bounds
    # Structural mega-X frames face east (local long axis points west).
    x=a-.38
    y=np.linspace(8.4,top,5)
    for l,r in zip(y[:-1],y[1:]):
        beam(m['bright'],(x,l,b+.72),(x,r,d-.72),1.12,1.12)
        beam(m['bright'],(x,l,d-.72),(x,r,b+.72),1.12,1.12)
        for z in (b+.58,d-.58):beam(m['dark'],(x-.02,l,z),(x-.02,r,z),.48,.52)
    for z in (b-.10,d+.10):
        beam(m['bright'],(a,8.4,z),(a,top,z),.60,.7)
    screen(m,tower.buffer(-.22),top,h,'glass2')


def northpoint(m,data,parent,tower,h,nfloors):
    podium(m,72,parent,0,13.8,4,min(-2.8,data['groundMin']-data['base']-2.6))
    top=h-3.8;stack(m,72,lambda i,y:tower,np.linspace(13.8,top,31),nfloors)
    screen(m,tower.buffer(-.42),top,h,'glass2')
    # Contemporary shard and retail terrace attached to existing tower.
    o=np.array(parent.centroid.coords[0]);p=np.array(tower.centroid.coords[0])
    d=o-p
    if np.linalg.norm(d)>1:
        q=p+d*.55
        m['dark'].add_box(q[0],14.9,q[1],5.0,2.2,4.5)
        m['glass2'].add_box(q[0],15.8,q[1],4.8,2.1,4.2)


def pacific(m,data,parent,tower,h,nfloors):
    podium(m,84,parent,0,10.3,2,min(-2.8,data['groundMin']-data['base']-2.6))
    a,b,c,d=tower.bounds
    blocks=[tower.intersection(box(a+8,b,c,d)),tower.intersection(box(a,b,c-4,d)),tower.intersection(box(a,b,c,d-2))]
    ys=np.linspace(10.3,h-5.,30)
    def section(i,y):return blocks[0 if i<8 else 1 if i<20 else 2]
    prev=stack(m,84,section,ys,nfloors)
    for i in (8,20):
        g=section(i,ys[i])
        for a,b in edges(g):fascia(m['bright'],a,b,ys[i]-.15,ys[i]+.36,.19)
    screen(m,prev.buffer(-.35),h-5.,h,'glass2')


def optus(m,data,parent,tower,h,nfloors):
    # Lowest terrace retains actual large footprint of Greenwood Plaza.
    podium(m,95,parent,0,8.0,2,min(-2.8,data['groundMin']-data['base']-2.6))
    top=h-6.;stack(m,95,lambda i,y:tower,np.linspace(8.,top,27),nfloors)
    screen(m,tower.buffer(-1.65),top,h,'concrete')
    r=max(polys(tower),key=lambda p:p.area).minimum_rotated_rectangle
    c=np.asarray(r.exterior.coords[:-1]);q=c.mean(0)
    m['dark'].add_box(q[0],h-2.2,q[1],10.2,3.9,8.1)
    # Low glazed roof entrances/skylights are independent surveyed components.
    for v in data['parts']:
        if v['uid']=='way/437889960':continue
        g=geom(v['rings'])
        if not g.is_empty:
            solid(m['glass2'],m['glass2'],g,8.,10.65)


def berry(m,data,parent,tower,h,nfloors):
    ph=17.6
    podium(m,104,parent,0,ph,5,min(-2.8,data['groundMin']-data['base']-2.6))
    parts=[(geom(x['rings']),int(x['properties'].get('building:levels') or 0)) for x in data['parts']]
    ys=np.linspace(ph,h-3.5,31)
    def section(i,y):
        level=i+6
        return sh.union_all([g for g,n in parts if n>=level])
    prev=stack(m,104,section,ys,nfloors)
    screen(m,prev.buffer(-.52),h-3.5,h,'concrete')
    for a,b in edges(prev):fascia(m['bright'],a,b,h-3.6,h-3.3,.35)


def zurich(m,data,parent,tower,h,nfloors):
    podium(m,108,parent,0,7.5,2,min(-2.8,data['groundMin']-data['base']-2.6))
    a,b,c,d=tower.bounds
    # Copper-toned double bowed volume with central shadowed recessed spine.
    left=rounded(a+.25,b+.56,-.35,d-.30,3.0)
    right=rounded(.21,b+.48,c-.2,d-.44,3.6)
    apex=h-5.7
    stack(m,108,lambda i,y:[left,right],np.linspace(7.5,apex,27),nfloors)
    for g in (left,right):screen(m,g,apex,h,'dark')
    for z in (b+.3,d-.45):
        beam(m['dark'],(.0,7.5,z),(.0,h-.24,z),.69,.38)


def innovation(m,data,parent,tower,h,nfloors):
    podium(m,110,parent,0,10.6,2,min(-2.8,data['groundMin']-data['base']-2.6))
    top=h-8.5
    stack(m,110,lambda i,y:tower,np.linspace(10.6,top,23),nfloors)
    # The stepped technical crown follows the observed sweeping outline.
    upper=tower.buffer(-1.20);middle=upper.intersection(box(-15,-10,17,13))
    screen(m,upper,top,top+4.6,'glass2')
    screen(m,middle,top+4.6,h,'glass2')
    for a,b in edges(upper):fascia(m['bright'],a,b,top+.05,top+.42,.28)


MODELS={21:walker,27:victoria,34:denison,42:mount,72:northpoint,84:pacific,95:optus,104:berry,108:zurich,110:innovation}


def build(rank,data):
    slug,h,nfloors,*_=SPECS[rank]
    m=materials(rank);parent=geom(data['parent']);tower=geom(data['tower'])
    MODELS[rank](m,data,parent,tower,h,nfloors)
    theta=math.radians(data['yaw']);rot=np.array([[math.cos(theta),math.sin(theta)],[-math.sin(theta),math.cos(theta)]])
    for mm in m.values():
        for arr in mm.positions+mm.normals:arr[:,[0,2]]=arr[:,[0,2]]@rot
    return write_glb(REGION/'landmarks'/f'{slug}.glb',list(m.values()),scene_name=slug)


if __name__=='__main__':
    records=load(REF)
    for rank,data in records.items():print(rank,SPECS[int(rank)][0],build(int(rank),data),flush=True)
