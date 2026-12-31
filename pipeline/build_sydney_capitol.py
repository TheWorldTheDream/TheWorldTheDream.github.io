#!/usr/bin/env python3
"""Four individually photo-reviewed Haymarket architectural landmarks."""
import json,math
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import Polygon,box
from shapely import affinity
from gltf_util import REPO_ROOT,MeshBuilder,write_glb
from build_sf_golden_gate_south import pt,quad,material,plain,roof_cap,skirt,ring_band,edge,facade_quad,face_box,recessed_window,rect_bays,box_roof,rectangle_axes,arch_opening
from build_sydney_milsons_point import pointed_window
from build_san_francisco_ferry_landmarks import roof,solid,edges,polys,xyz,wall
from build_sf_transbay_south_landmarks import fascia,edge_frame
from build_san_francisco_salesforce_core import beam

REGION=REPO_ROOT/'oceania/australia/new-south-wales/sydney/capitol-sydney-central'
RAW=REPO_ROOT/'raw-sources/sydney/capitol-sydney-central'
REF=REGION/'building/references/model-geometry.json'

def load(p):return json.loads(p.read_text())
def write(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')

def palette():
    return {
      'cream':material('mat_stone_travertine_warm',(.84,.70,.47),metallic=.01,roughness=.83),
      'trim':material('mat_concrete_architectural',(.92,.77,.57),metallic=.01,roughness=.79),
      'brick':plain('historical_red_brick',(.38,.112,.065),metallic=.01,roughness=.93),
      'red':plain('deep_red_timber',(.27,.036,.028),metallic=.02,roughness=.75),
      'brickB':plain('brick_shadow_seam',(.22,.066,.042),metallic=.01,roughness=.95),
      'gold':plain('aged_bronze_metal_trim',(.53,.35,.12),metallic=.16,roughness=.62),
      'metal':material('mat_metal_anodized_silver',(.69,.66,.59),metallic=.16,roughness=.70),
      'dark':plain('recessed_dark_frame',(.048,.045,.044),metallic=.02,roughness=.78),
      'roof':plain('weathered_slate_roof',(.12,.145,.15),metallic=.03,roughness=.91),
      'gray':material('mat_concrete_architectural',(.47,.48,.46),metallic=.02,roughness=.84),
      'glass':material('mat_glass_clear_structural',(.71,.87,.97),emissive=(.05,.083,.105),metallic=.15,roughness=.58),
      'glassB':material('mat_glass_clear_structural',(.58,.71,.82),emissive=(.025,.046,.067),metallic=.12,roughness=.60),
      'warm':material('mat_glass_clear_structural',(.85,.60,.32),emissive=(.25,.16,.06),metallic=.1,roughness=.65),
      'led':plain('warm_marquee_bulb',(.92,.71,.31),emissive=(.80,.47,.12),metallic=.01,roughness=.7),
      'purple':plain('theatre_purple_uplight',(.40,.07,.57),emissive=(.30,.043,.52)),
      'blue':plain('theatre_blue_uplight',(.06,.20,.75),emissive=(.025,.135,.67)),
      'letter':plain('historic_white_metal_sign',(.87,.86,.75),metallic=.06,roughness=.65),
    }

def poly(records):
    return sh.union_all([Polygon(np.array(r[0])[:,:2],[np.array(q)[:,:2] for q in r[1:]]).buffer(0) for r in records])

def checked_rings(data):
    rr=[]
    for r in data:
        a=np.array(r,float)
        if Polygon(a[:,:2]).exterior.is_ccw:a=a[::-1]
        rr.append(a)
    return rr

def ground_skirt(m,r):
    for q in r:skirt(m,checked_rings(q),0.)

def grid_bay(m,a,b,y0,y1,index):
    """Actual 477 Pitt GRC shading: thick projecting tapered cell reveals,
    dark corner glazing strips, recessed glass and independent spandrels."""
    d=b-a;L=np.linalg.norm(d)
    if L<.075:return
    u=d/L;n=np.array([-u[1],u[0]]);nb=max(1,round(L/3.9))
    def P(p,y,depth=0):
        q=p+n*depth;return xyz(q,y)
    for j in range(nb):
        left=a+d*j/nb;right=a+d*(j+1)/nb;bay=L/nb
        setback=.28;lip=.85 if nb>=3 and j not in (0,nb-1) else .15
        glass=m['glassB'] if (index*index+17*j)%23==4 else m['glass']
        if (index*index*13+j*29)%79==9:glass=m['warm']
        wall(glass,left,right,y0+.36,y1-.22,-setback)
        # Each bay has deep slanted jambs and horizontal cap/soffit.
        w=min(.37,bay*.20) if lip>.2 else .10
        p=left+u*w;q=right-u*w
        if lip>.2:
            quad(m['trim'],P(left,y0,lip),P(p,y0+.35,-setback),P(p,y1-.22,-setback),P(left,y1,lip))
            quad(m['trim'],P(q,y0+.35,-setback),P(right,y0,lip),P(right,y1,lip),P(q,y1-.22,-setback))
            quad(m['trim'],P(left,y0,lip),P(right,y0,lip),P(q,y0+.35,-setback),P(p,y0+.35,-setback))
            quad(m['trim'],P(p,y1-.22,-setback),P(q,y1-.22,-setback),P(right,y1,lip),P(left,y1,lip))
            edge_frame(m['cream'],left,left+u*.16,y0,y1,lip,.17)
        else:
            fascia(m['gold'],left,right,y0,y0+.10,lip)
            edge_frame(m['dark'],left,left+u*.09,y0,y1,.18,.09)
        if j%3==0:edge_frame(m['metal'],left+u*bay*.50,left+u*(bay*.50+.05),y0+.36,y1-.22,.07,.045)


def sydney_central(data):
    m=palette()
    # Distinct material matches the new warm, thick GRC rainscreen in the
    # Wardle photographs, instead of the pre-2023 tower skin.
    m['trim']=plain('warm_GRC_reveal',(.59,.40,.25),metallic=.01,roughness=.81)
    m['cream']=plain('warm_GRC_projecting_edges',(.76,.57,.38),metallic=.01,roughness=.80)
    parent=poly(data['parent'])
    historic=sh.union_all([poly(x['rings']) for x in data['separatelyMappedHeritage']])
    podium=parent.difference(historic.buffer(.04))
    g0=min(q[2] for p in data['parent'] for r in p for q in r)-2.6
    solid(m['stone'] if 'stone' in m else m['gray'],m['gray'],podium,g0,0.)
    h=152.3;dy=h/33
    part=[(poly(p['rings']),int(p['levels'])) for p in data['parts']]
    last=None
    for level in range(1,34):
        y0=(level-1)*dy;y1=level*dy
        g=podium if level<=3 else sh.union_all([p for p,n in part if n>=level])
        if g.is_empty:continue
        for a,b in edges(g):
            if level<=2:
                grid_bay(m,a,b,y0,y1,level)
            elif level>=32:
                # Small mapped rooftop core rather than an invented full slab.
                wall(m['dark'],a,b,y0,y1)
                fascia(m['cream'],a,b,y1-.16,y1,.2)
            else:grid_bay(m,a,b,y0,y1,level)
        if last is not None and not last.equals(g):
            roof(m['gray'],last.difference(g),y0)
            # Roof planters on the actual documented terrace, kept low.
            if level==11:
                for p in polys(last.difference(g)):
                    if p.area>5:
                        center=np.array(p.representative_point().coords[0])
                        m['trim'].add_box(center[0],y0+.38,center[1],1.3,.65,1.3)
        last=g
    roof(m['roof'],last,h)
    return list(m.values())


def brick_lines(m,a,b,y0,y1,course=.34):
    aa,u,n,L=edge(a,b)
    if L<.25:return
    for y in np.arange(y0+course,y1,course):face_box(m['brickB'],aa,u,n,L/2,y,L,.022,.030,.021)


def gable_roof(mesh,wallmesh,g,y0,rise):
    # Gable ridge follows oriented church/theatre body. Two constrained halves
    # keep real mapped boundary vertices and avoid bounding-box roofs.
    r=np.array(max(polys(g),key=lambda p:p.area).exterior.coords[:-1]);r=np.column_stack((r,np.zeros(len(r))))
    o,u,v=rectangle_axes(r);geom=sh.transform(g,lambda xy:np.column_stack(((xy-o)@u,(xy-o)@v)))
    a,b,c,d=geom.bounds;mid=(b+d)/2;half=(d-b)/2
    def Y(z):return y0+rise*max(0,1-abs(z-mid)/max(.05,half))
    for lo,hi in ((b,mid),(mid,d)):
        for p in polys(geom.intersection(box(a-1,lo,c+1,hi))):
            for t in sh.constrained_delaunay_triangles(p).geoms:
                pp=np.array(t.exterior.coords[:3]);xz=o+pp[:,0,None]*u+pp[:,1,None]*v;vv=np.column_stack((xz[:,0],[Y(q) for q in pp[:,1]],xz[:,1]))
                if np.cross(vv[1]-vv[0],vv[2]-vv[0])[1]<0:vv=vv[::-1]
                mesh.add_mesh(vv,np.array([0,1,2]))
    for a,b in edges(g):
        x=(a-o)@v;z=(b-o)@v;ha,hb=Y(x),Y(z)
        if max(ha,hb)>y0+.05:
            if min(ha,hb)>y0+.05:quad(wallmesh,xyz(a,y0),xyz(b,y0),xyz(b,hb),xyz(a,ha))
            else:
                tr=np.array([xyz(a,y0),xyz(b,y0),xyz(b,hb) if hb>ha else xyz(a,ha)])
                wallmesh.add_mesh(tr,np.array([0,1,2]))


def church(data):
    m=palette();m['cream']=material('mat_stone_travertine_warm',(.70,.54,.35),metallic=.01,roughness=.87);ground_skirt(m['cream'],data['parent'])
    g=poly(data['parent'])
    # Tower is the surveyed west-end rectangular protrusion.
    t=Polygon([(-20.4,-2.6),(-14.6,-.9),(-12.6,-7.8),(-18.7,-9.4)])
    t=t.intersection(g.buffer(.12)).buffer(0)
    nave=g.difference(t)
    # Actual Gothic Revival sandstone, deeply recessed tracery and buttresses.
    window_palette={**m,'gold':m['trim'],'red':m['dark']}
    for a,b in edges(nave):
        L=np.linalg.norm(b-a);aa=np.r_[a,0.];bb=np.r_[b,0.];nb=max(1,round(L/4.5))
        if L<1.1:wall(m['cream'],a,b,0,9.6);continue
        pointed_window(window_palette,aa,bb,.28,9.2,nb)
        p,u,n,L=edge(a,b)
        for j in range(nb+1):
            k=j*L/nb
            face_box(m['cream'],p,u,n,k,4.55,.46,8.8,.64,.21)
            face_box(m['trim'],p,u,n,k,8.40,.56,.28,.76,.22)
        fascia(m['trim'],a,b,9.2,9.6,.21)
        fascia(m['cream'],a,b,.20,.62,.13)
    roof(m['gray'],nave,9.7);gable_roof(m['roof'],m['cream'],nave,9.7,7.8)
    # Bell tower triple levels, thick cornices and four lancet reveal windows.
    for a,b in edges(t):
        L=np.linalg.norm(b-a);aa=np.r_[a,0.];bb=np.r_[b,0.]
        pointed_window(window_palette,aa,bb,.12,7.5,1)
        wall(m['cream'],a,b,7.5,13.6)
        pointed_window(window_palette,aa,bb,13.6,20.6,1)
        for y in (7.45,10.4,13.4,14.1,20.65):
            fascia(m['trim'],a,b,y,y+.23,.18 if y!=20.65 else .32)
    roof(m['trim'],t,20.9)
    cen=np.array(t.centroid.coords[0]);radius=math.sqrt(t.area)*.57
    # Four/eight-sided steep slate spire with a separate metal cross.
    m['roof'].add_cylinder(cen[0],20.9,cen[1],radius,.045,17.45,segments=8,cap_bottom=True)
    m['gold'].add_cylinder(cen[0],38.35,cen[1],.105,.075,.67,segments=8)
    x,z=cen
    beam(m['dark'],pt(x,39.0,z),pt(x,41.0,z),.09,.10)
    beam(m['dark'],pt(x-.67,40.05,z),pt(x+.67,40.05,z),.09,.10)
    beam(m['dark'],pt(x-.39,40.60,z),pt(x+.39,40.60,z),.07,.08)
    return list(m.values())


# Compact geometric uppercase lettering for the real venue/hotel names.
FONT={
 'A':['01110','10001','10001','11111','10001','10001','10001'],
 'C':['01111','10000','10000','10000','10000','10000','01111'],
 'E':['11111','10000','10000','11110','10000','10000','11111'],
 'G':['01111','10000','10000','10111','10001','10001','01110'],
 'H':['10001','10001','10001','11111','10001','10001','10001'],
 'I':['111','010','010','010','010','010','111'],
 'L':['10000','10000','10000','10000','10000','10000','11111'],
 'N':['10001','11001','10101','10011','10001','10001','10001'],
 'O':['01110','10001','10001','10001','10001','10001','01110'],
 'P':['11110','10001','10001','11110','10000','10000','10000'],
 'R':['11110','10001','10001','11110','10100','10010','10001'],
 'S':['01111','10000','10000','01110','00001','00001','11110'],
 'T':['11111','00100','00100','00100','00100','00100','00100'],
 'U':['10001','10001','10001','10001','10001','10001','01110'],
}

def letters(mesh,text,a,u,n,center,y,height,widthmax,depth):
    cols=sum(len(FONT.get(c,['000'])[0])+1 for c in text)
    step=min(height/7,widthmax/cols);x=center-cols*step/2
    for c in text:
        rows=FONT.get(c,['000'])
        for yy,row in enumerate(rows):
            for xx,b in enumerate(row):
                if b=='1':face_box(mesh,a,u,n,x+xx*step,y+(3-yy)*step,step*.88,step*.91,.06,depth)
        x+=(len(rows[0])+1)*step


def capitol(data):
    m=palette();m['brick']=plain('historical_red_brick',(.28,.065,.038),metallic=.01,roughness=.92);g=poly(data['parent']);ground_skirt(m['brick'],data['parent'])
    # Historic former market facade, actual north-side Campbell Street frontage.
    for a,b in edges(g):
        L=np.linalg.norm(b-a);aa,u,n,L=edge(a,b)
        if L<1.3:wall(m['brick'],a,b,0,15.5);continue
        count=max(1,round(L/4.8))
        for j in range(count):
            l=j*L/count;r=(j+1)*L/count;mid=(l+r)/2
            if n[1]<-.50:
                leftdoor=l+min(.32,(r-l)*.20);rightdoor=r-min(.32,(r-l)*.20)
                facade_quad(m['brick'],aa,u,n,l,leftdoor,0,4.2)
                facade_quad(m['brick'],aa,u,n,rightdoor,r,0,4.2)
                facade_quad(m['brick'],aa,u,n,leftdoor,rightdoor,3.13,4.2)
                facade_quad(m['dark'],aa,u,n,leftdoor,rightdoor,0,.16)
                recessed_window(m['brick'],m['glassB'],m['gold'],aa,u,n,leftdoor,rightdoor,.16,3.13,.32,2)
            else:
                facade_quad(m['brick'],aa,u,n,l,r,0,4.2)
            # Repeated arched terracotta/masonry blind windows on exterior.
            bot=5.15;spring=10.05;w=(r-l)*.56;left=mid-w/2;right=mid+w/2
            facade_quad(m['brick'],aa,u,n,l,left,4.2,14.4)
            facade_quad(m['brick'],aa,u,n,right,r,4.2,14.4)
            facade_quad(m['brick'],aa,u,n,left,right,4.2,bot)
            arch_opening(m['brick'],m['trim'],m['dark'],aa,u,n,left,right,bot,spring,14.4,.34)
            face_box(m['trim'],aa,u,n,mid,bot-.08,w+.34,.22,.27,.045)
            face_box(m['brick'],aa,u,n,l,9.2,.35,10.2,.35,.14)
            if n[1]<-.50:
                # Street frontage actual illuminated poster lightboxes, with no
                # copyrighted show art distributed.
                if j%3==0:
                    x=l+(r-l)*.23
                    face_box(m['dark'],aa,u,n,x,2.17,min(.95,(r-l)*.28),2.25,.18,.15)
                    face_box(m['warm'],aa,u,n,x,2.17,min(.78,(r-l)*.24),1.92,.10,.27)
                face_box(m['gold'],aa,u,n,mid,3.20,min(2.8,(r-l)*.7),.12,.10,.21)
                led=m['purple'] if j%2==0 else m['blue']
                face_box(led,aa,u,n,l+.27,6.25,.12,3.2,.12,.30)
        for y in (4.2,11.95,14.42,15.0):
            fascia(m['trim'],a,b,y,y+.24,.27)
        wall(m['brick'],a,b,14.65,15.65)
    roof(m['roof'],g,15.65)
    # Tall auditorium/stage volume inside mapped hall, avoids full false tower.
    c=np.array(g.centroid.coords[0]);a,b,cx,d=g.bounds
    rear=g.intersection(box(a-1,2.8,cx+1,d+1)).buffer(-.30)
    if not rear.is_empty:solid(m['brick'],m['roof'],rear,15.5,22.0)
    # Main Campbell Street eave comprises collinear north-facing segments.
    best=max([(a,b) for a,b in edges(g) if ((a+b)*.5)[1]<-20],key=lambda pair:np.linalg.norm(pair[1]-pair[0]))
    aa,u,n,L=edge(*best);mid=L/2
    # Gabled pediment and round arched centre relief.
    p0=aa+u*(mid-L*.48)+n*.09;p1=aa+u*(mid+L*.48)+n*.09;peak=aa+u*mid+n*.09
    tri=np.array([pt(p0[0],15.55,p0[1]),pt(p1[0],15.55,p1[1]),pt(peak[0],18.25,peak[1])])
    m['brick'].add_mesh(tri,np.array([0,1,2]))
    for p in (p0,p1):beam(m['trim'],pt(p[0],15.55,p[1]),pt(peak[0],18.25,peak[1]),.24,.25)
    # Actual projecting Campbell Street marquee extends across two edge spans.
    for a,b in edges(g):
        if ((a+b)*.5)[1]>-20:continue
        aa,u,n,L=edge(a,b)
        face_box(m['dark'],aa,u,n,L/2,3.75,L,.38,2.30,1.18)
        face_box(m['gold'],aa,u,n,L/2,3.66,L,.12,.15,2.32)
        for x in np.arange(.28,L-.05,.54):face_box(m['led'],aa,u,n,x,3.46,.085,.07,.11,2.30)
        if L>15:letters(m['letter'],'CAPITOL',aa,u,n,L/2,4.05,.54,L*.86,2.25)
    return list(m.values())


def southern(data):
    m=palette();g=poly(data['parent']);ground_skirt(m['brick'],data['parent'])
    # Local council heritage source confirms five-storey 1939 face brick hotel.
    h=19.0;ground=4.3
    for a,b in edges(g):
        aa,u,n,L=edge(a,b)
        rect_bays(m['brick'],m['glass'],m['letter'],np.r_[a,0.],np.r_[b,0.],ground,h-.85,4,3.65,.57,.29)
        rect_bays(m['cream'],m['glass'],m['dark'],np.r_[a,0.],np.r_[b,0.],0,ground,1,3.3,.70,.23)
        for j in np.linspace(0,L,max(2,round(L/3.65)+1)):
            face_box(m['brick'],aa,u,n,j,11.3,.39,14.0,.24,.12)
        fascia(m['brick'],a,b,h-.85,h,.25)
        # Buff brick horizontal mortar joints, modeled instead of a window-grid image.
        for y in np.arange(ground+.32,h-.92,.32):
            if int((y-ground)/.32)%4==0:face_box(m['brickB'],aa,u,n,L/2,y,L,.025,.032,.022)
    roof(m['roof'],g,h-.6)
    front=max([(a,b) for a,b in edges(g) if ((a+b)*.5)[0]>18],key=lambda x:np.linalg.norm(x[1]-x[0]))
    aa,u,n,L=edge(*front)
    face_box(m['dark'],aa,u,n,L/2,4.10,L,.38,2.05,1.02)
    face_box(m['gold'],aa,u,n,L/2,4.03,L,.08,.15,2.03)
    for x in np.arange(.4,L,.85):face_box(m['led'],aa,u,n,x,3.86,.075,.07,.09,1.9)
    letters(m['letter'],'THE GREAT SOUTHERN HOTEL',aa,u,n,L/2,18.05,1.05,L*.91,.29)
    return list(m.values())


GENERATORS={'sydney-central':sydney_central,'capitol-theatre':capitol,'christ-church-st-laurence':church,'great-southern-hotel':southern}
if __name__=='__main__':
    d=load(REF)
    for k,fn in GENERATORS.items():print(k,write_glb(REGION/'landmarks'/f'{k}.glb',fn(d[k]),scene_name=k),flush=True)
