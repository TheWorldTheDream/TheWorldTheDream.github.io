#!/usr/bin/env python3
"""Nine southern Transbay towers, reconstructed from mapped outlines and photo evidence.

The local profiles preserve the mapped axes and curved corners. Individual
geometries model facade framing, slab edges, balcony recesses, rooftop screens
and built podiums; no photographic facade textures are baked into the meshes.
"""
import json
import math
from pathlib import Path

import numpy as np
import shapely as sh
from shapely import affinity
from shapely.geometry import Polygon,box
from build_san_francisco_ferry_landmarks import roof,solid,wall,edges,xyz,polys,band
from gltf_util import MeshBuilder,write_glb,REPO_ROOT

REGION=REPO_ROOT/'north-america/united-states/california/san-francisco/salesforce-transbay'
RAW=REPO_ROOT/'raw-sources/san-francisco/salesforce-transbay'
REF=REGION/'building/references/south-tower-geometry.json'
GENERATOR='pipeline/build_sf_transbay_south_landmarks.py'
SPECS={
    'avery':('the-avery','艾弗里公寓','The Avery',188.4,56,9.,.16,(.10,.23,.36),(.40,.52,.61)),
    'rincon':('one-rincon-hill','林肯山一号南塔','One Rincon Hill South Tower',184.4,54,12.,.21,(.12,.38,.39),(.83,.83,.75)),
    'harrison':('the-harrison','哈里森公寓北塔','The Harrison',165.,45,10.,.23,(.13,.37,.44),(.83,.85,.79)),
    'mission':('555-mission-street','使命街555号','555 Mission Street',148.4,33,7.,.1,(.13,.23,.28),(.48,.53,.56)),
    'fremont340':('340-fremont-street','弗里蒙特街340号','340 Fremont Street',134.1,40,10.,.28,(.12,.34,.49),(.78,.79,.72)),
    'folsom':('500-folsom','福尔瑟姆街500号','500 Folsom',132.6,42,7.,.12,(.17,.27,.30),(.56,.58,.57)),
    'jasper':('jasper','贾斯珀公寓','Jasper',131.,39,9.1,.25,(.11,.24,.36),(.84,.84,.76)),
    'fremont399':('399-fremont-street','弗里蒙特街399号','399 Fremont Street',134.1,42,12.2,.12,(.12,.32,.46),(.52,.66,.68)),
    'spera':('spera-sf','斯佩拉公寓','Spera SF (33 Tehama)',115.8,35,5.,.18,(.17,.35,.39),(.63,.65,.55)),
}


def load(p):return json.loads(p.read_text())


def write(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')


def mat(mid,c,**kwargs):return MeshBuilder(mid,material_id=mid,base_color=(*c,1),**kwargs)


def material_set(key):
    _,_,_,_,_,_,_,glass,frame=SPECS[key]
    glass_tint={
        'avery':(.61,.82,1.0),'rincon':(.66,1.0,.77),'harrison':(.68,1.0,.82),
        'mission':(.72,.86,.88),'fremont340':(.63,.86,1.0),'folsom':(.66,.83,.83),
        'jasper':(.67,.83,.98),'fremont399':(.60,.83,1.0),'spera':(.75,.99,.82)
    }[key]
    reflection={
        'avery':(.055,.105,.175),'rincon':(.047,.130,.108),'harrison':(.055,.141,.134),
        'mission':(.066,.105,.111),'fremont340':(.055,.105,.155),'folsom':(.060,.090,.097),
        'jasper':(.055,.098,.142),'fremont399':(.050,.120,.176),'spera':(.061,.129,.113)
    }[key]
    return {
        'glass':mat('mat_glass_clear_structural',glass_tint,emissive=reflection,metallic=.18,roughness=.59),
        'glassB':mat('mat_glass_clear_structural',tuple(v*.85 for v in glass_tint),emissive=tuple(v*.83 for v in reflection),metallic=.18,roughness=.59),
        'glassC':mat('mat_glass_clear_structural',tuple(min(1.,v*1.08) for v in glass_tint),emissive=tuple(v*1.13 for v in reflection),metallic=.18,roughness=.59),
        'deepglass':mat('mat_glass_clear_structural',(.36,.47,.57),emissive=(.018,.027,.036),metallic=.12,roughness=.63),
        'glow':mat('mat_glass_clear_structural',(.38,.34,.25),emissive=(.16,.12,.05),roughness=.4),
        'metal':mat('mat_metal_anodized_silver',(.78,.80,.79) if key in ('avery','folsom','mission','rincon','harrison','spera') else frame,metallic=.25,roughness=.76),
        'dark':MeshBuilder('dark_shadowed_sill',base_color=(.055,.062,.078,1),metallic=.06,roughness=.83),
        'concrete':mat('mat_concrete_architectural',(.95,.94,.87) if key in ('jasper','fremont340','rincon','harrison') else frame,metallic=.02,roughness=.85),
        'roof':mat('mat_concrete_architectural',(.39,.40,.38)),
        'terra':mat('mat_stone_granite_plaza',(.50,.165,.07)),
        'rail':mat('mat_glass_clear_structural',(.48,.75,.90),emissive=(.016,.023,.029),double_sided=True,roughness=.40),
        'led':mat('mat_led_accent_secondary',(.85,.70,.41),emissive=(.50,.32,.13)),
    }


def as_ring(shape):
    return np.asarray(sh.orient_polygons(max(polys(shape),key=lambda p:p.area),exterior_cw=True).exterior.coords[:-1])


def loop(mesh,aa,bb,y0,y1):
    for i in range(len(aa)):
        j=(i+1)%len(aa)
        if np.linalg.norm(aa[j]-aa[i])>.01:
            mesh.add_quad(xyz(aa[i],y0),xyz(aa[j],y0),xyz(bb[j],y1),xyz(bb[i],y1))


def surface(mesh,a,b,y0,y1):
    wall(mesh,a,b,y0,y1)


def edge_frame(mesh,a,b,y0,y1,depth,width):
    # Thin true rectangular vertical rib, with two reveal faces.
    v=b-a;length=np.linalg.norm(v)
    if length<.02 or y1-y0<.025:return
    n=np.array([-v[1],v[0]])/length
    c=(a+b)/2
    mesh.add_box(float(c[0]+n[0]*depth*.5),float((y0+y1)*.5),float(c[1]+n[1]*depth*.5),
                 width,y1-y0,depth,yaw=math.atan2(v[1],v[0]),cap_bottom=True)


def fascia(mesh,a,b,y0,y1,depth):
    # Horizontal visible fascia, top and underside overhanging the glazing.
    v=b-a;length=np.linalg.norm(v)
    if length<.035:return
    n=np.array([-v[1],v[0]])/length*depth
    mesh.add_quad(xyz(a+n,y0),xyz(b+n,y0),xyz(b+n,y1),xyz(a+n,y1))
    mesh.add_quad(xyz(a,y1),xyz(a+n,y1),xyz(b+n,y1),xyz(b,y1))
    mesh.add_quad(xyz(a,y0),xyz(b,y0),xyz(b+n,y0),xyz(a+n,y0))


def balcony(m,a,b,y,depth=1.15):
    v=b-a;l=np.linalg.norm(v)
    if l<.7:return
    n=np.array([-v[1],v[0]])/l
    inset=(b-a)*.09;a=a+inset;b=b-inset
    c=a+n*depth;d=b+n*depth
    m['concrete'].add_quad(xyz(a,y),xyz(b,y),xyz(d,y),xyz(c,y))
    m['concrete'].add_quad(xyz(c,y-.2),xyz(d,y-.2),xyz(d,y),xyz(c,y))
    for aa,bb in ((a,c),(c,d),(d,b)):
        wall(m['rail'],aa,bb,y+.12,y+1.06)
        fascia(m['metal'],aa,bb,y+1.06,y+1.12,.045)


def distort(key,base,height,total):
    """Per-tower horizontal contours over the occupied storeys."""
    a=base.copy();t=height/total
    if key=='avery':
        # Lower and upper opposite sloping faces form the OMA fold above floor 33.
        yaxis=np.clip((a[:,1]-a[:,1].min())/max(np.ptp(a[:,1]),1),0,1)
        a[:,1]+=np.interp(t,[0,.58,1],[0,5.5,5.5])*(1-yaxis)
        a[:,1]-=np.interp(t,[0,.58,1],[0,0,5.0])*yaxis
        a[:,0]+=np.interp(t,[0,.58,1],[0,1.45,3.15])
    elif key=='mission':
        # Setbacks are biased to the southwest side; structural bays continue.
        f=np.interp(t,[0,.40,.405,.66,.665,1],[1,1,.88,.88,.79,.79])
        a[:,0]=(a[:,0]-a[:,0].max())*f+a[:,0].max()
        a[:,1]=(a[:,1]-a[:,1].min())*np.interp(t,[0,.40,.405,1],[1,1,.92,.92])+a[:,1].min()
    elif key=='folsom':
        # Four stacked maisonettes above the podium, alternating subtly.
        k=min(3,int(t*4))
        a*= [1-.014*k,1-.009*k]
        a[:,0]+=[0,.54,-.43,.48][k]
        a[:,1]+=[0,-.30,.42,-.38][k]
    elif key=='spera':
        # Broad base steps back at the western end per roof silhouette.
        f=np.interp(t,[0,.15,.16,1],[1,1,.84,.84])
        a[:,0]=(a[:,0]-a[:,0].min())*f+a[:,0].min()
    elif key=='jasper':
        a*=np.interp(t,[0,.13,.14,1],[1,1,.96,.96])
    elif key=='fremont340':
        a*=np.interp(t,[0,.13,.14,1],[1,1,.987,.987])
    return a


def facade(m,key,r0,r1,y0,y1,floor,nfloors):
    height=y1-y0
    for i,(a,b) in enumerate(zip(r0,np.roll(r0,-1,axis=0))):
        d=b-a;l=np.linalg.norm(d)
        if l<.055:continue
        c,e=r1[i],r1[(i+1)%len(r1)];u=d/l;normal=np.array([-u[1],u[0]])
        # True window bays are finer on straight broad facades, one on a
        # small curved segment; no checker texture is projected onto glass.
        spacing=1.45 if key=='folsom' else 1.9 if key in ('mission','avery') else 2.4
        nb=max(1,round(l/spacing))
        horizontal=SPECS[key][6]
        if key in ('rincon','harrison'):horizontal=.20
        if key=='folsom':horizontal=.10 if floor%10!=0 else .28
        p0=y0+horizontal;p1=y1-.09
        if p1-p0<.15:continue
        strip=m['concrete'] if key in ('jasper','fremont340') else m['metal']
        fascia(strip,a,b,y0,p0,.14 if key in ('rincon','harrison') else .075)
        for j in range(nb):
            t0=j/nb;t1=(j+1)/nb
            p=a+d*t0;q=a+d*t1
            rr=c+(e-c)*t0;ss=c+(e-c)*t1
            # Distinct architectural character: white precast vertical bays,
            # dark inset glass, and balconies occupying selected narrow sides.
            white=key=='fremont340' and abs(u[1])>.65
            white |= key=='jasper' and i%3!=0 and j%4==1
            deep=key=='folsom' and (j in (0,nb-1)) and floor%10 in (4,5,6,7)
            lip=.25 if deep else .035
            p-=normal*lip;q-=normal*lip;rr-=normal*lip;ss-=normal*lip
            pane=m['glassB'] if (floor*17+j*29+i*11)%8==1 else m['glassC'] if (floor+i+j)%11==5 else m['glass']
            if key=='spera' and abs(u[0])>.7 and (abs(j-nb*.27)<max(1.,nb*.07) or abs(j-nb*.56)<max(1.,nb*.045)):pane=m['deepglass']
            if (floor*floor*13+floor*19+j*43+j*j*7+i*13)%103==7:pane=m['glow']
            if key=='jasper' and white and nb>1:
                # The broad silver-white vertical piers remain continuous.
                m['concrete'].add_quad(xyz(p,p0),xyz(q,p0),xyz(ss,p1),xyz(rr,p1))
                fascia(m['concrete'],p,q,p0,p1,.20)
            elif white and nb>1:
                # True opaque frame posts flank each inset punched window.
                w=.20 if key=='fremont340' else .36
                lp=p+(q-p)*w;rp=q-(q-p)*w
                lr=rr+(ss-rr)*w;sr=ss-(ss-rr)*w
                m['concrete'].add_quad(xyz(p,p0),xyz(lp,p0),xyz(lr,p1),xyz(rr,p1))
                m['concrete'].add_quad(xyz(rp,p0),xyz(q,p0),xyz(ss,p1),xyz(sr,p1))
                if np.linalg.norm(rp-lp)>.04:
                    pane.add_quad(xyz(lp-normal*.10,p0+.12),xyz(rp-normal*.10,p0+.12),
                                  xyz(sr-normal*.10,p1-.10),xyz(lr-normal*.10,p1-.10))
                fascia(m['concrete'],lp,rp,p0,p0+.12,.025)
                fascia(m['concrete'],lp,rp,p1-.10,p1,.025)
            else:
                pane.add_quad(xyz(p,p0),xyz(q,p0),xyz(ss,p1),xyz(rr,p1))
            if deep:
                edge_frame(m['terra'],p,q,p0,p1,.55,.32)
            else:
                wid=.105 if key in ('avery','mission','folsom') else .12
                if key=='folsom':wid=.16
                if key=='rincon' or key=='harrison':wid=.13 if nb>1 else .19
                # Projecting fins subdivide every glazed panel.
                e0=a+d*t0;e1=e0+u*min(wid,l/nb*.35)
                edge_frame(m['metal'],e0,e1,p0,p1,.36 if key=='folsom' else .22 if key in ('avery','mission') else .11,wid)
            # Vertically continuous balconies visible on one or both sides.
            has=(key in ('rincon','harrison') and abs(u[1])>.85 and j==nb//2
                 or key=='fremont340' and abs(u[1])>.60 and j in (0,nb-1)
                 or key=='fremont399' and abs(u[1])>.78 and j==nb//2
                 or key=='jasper' and abs(u[1])>.78 and j==nb//2
                 or key=='spera' and abs(u[1])>.8 and j in (0,nb-1))
            if has and floor>1 and floor<nfloors-1:
                balcony(m,a+d*t0,a+d*t1,y0+.05,1.28 if key!='jasper' else 1.0)
        if key in ('rincon','harrison') and abs(u[1])>.83 and l>3:
            # Strong white end-wall pilasters alongside the narrow balcony stack.
            edge_frame(m['concrete'],a,a+u*.45,y0,y1,.42,.55)
        if key=='spera' and abs(u[0])>.7 and l>10:
            # White meandering reveal frames visible on the two broad faces.
            jj=.25 if floor<nfloors*.76 else .77
            p=a+d*jj
            edge_frame(m['metal'],p,p+u*.28,y0,y1,.22,.27)
            if abs(floor-round(nfloors*.76))<1:
                fascia(m['metal'],a+d*.25,a+d*.77,y1-.29,y1-.05,.19)


def podium(m,parent,tower,key,base,ground_min):
    if key=='harrison':return
    ph={'avery':23.0,'rincon':7.0,'fremont340':22.0,'folsom':25.4,'fremont399':22.,'jasper':17.0,'spera':8.0,'mission':5.0}[key]
    low=min(-2.8,ground_min-base-2.6)
    solid(m['roof'],m['concrete'],parent,low,0.)
    # Actual mapped podium, glazed/stone or terracotta as the source suggests.
    r=as_ring(parent)
    rows=max(1,round(ph/3.5))
    for i,(ya,yb) in enumerate(zip(np.linspace(0,ph,rows+1)[:-1],np.linspace(0,ph,rows+1)[1:])):
        for j,(a,b) in enumerate(zip(r,np.roll(r,-1,axis=0))):
            l=np.linalg.norm(b-a)
            if l<.05:continue
            d=(b-a)/l;n=np.array([-d[1],d[0]])
            count=max(1,round(l/3.0))
            stone=m['terra'] if key=='folsom' and j%2==0 else m['concrete']
            fascia(stone,a,b,ya,ya+.37,.16)
            for k in range(count):
                u=a+(b-a)*k/count;v=a+(b-a)*(k+1)/count
                width=min(.30,l/count*.25)
                m['glassB'].add_quad(xyz(u+n*-.10+d*width,ya+.40),xyz(v+n*-.10-d*width,ya+.40),
                                    xyz(v+n*-.10-d*width,yb-.14),xyz(u+n*-.10+d*width,yb-.14))
                edge_frame(stone,u,u+d*width,ya,yb,.30,width)
    roof(m['roof'],parent.difference(tower.buffer(.06)),ph)
    for a,b in edges(parent):
        fascia(m['concrete'],a,b,ph-.32,ph+.27,.18)
    return ph


def roof_detail(m,key,r,height,top):
    shape=Polygon(r);bound=shape.bounds
    minx,minz,maxx,maxz=bound
    cap=height-top
    roof(m['roof'],shape,top)
    # Visible screen or mechanical cap heights fitted to observed silhouette.
    if key in ('rincon','harrison'):
        rc=shape.intersection(box(minx-1,minz-1,maxx+1,minz+(maxz-minz)*.71))
    elif key=='jasper':
        rc=shape.intersection(box(minx+2,minz+.8,maxx-2,minz+(maxz-minz)*.73))
    elif key=='mission':
        rc=shape.buffer(-1.55)
    elif key=='fremont340':
        rc=shape.intersection(box(minx+.5,minz-1,maxx+1,minz+(maxz-minz)*.59))
    elif key=='fremont399':
        rc=shape
    elif key=='spera':
        # Asymmetric penthouse volumes visible in the Salesforce Park view.
        rc=shape.buffer(-1.2)
    else:
        rc=shape.buffer(-.25)
    cr=as_ring(rc)
    if key=='fremont399':
        # Curved crown parapet slopes seen from Harrison Street, not a flat box.
        h=height-3.7*(cr[:,0]-cr[:,0].min())/np.ptp(cr[:,0])
        for i,a in enumerate(cr):
            j=(i+1)%len(cr);b=cr[j]
            m['glass'].add_quad(xyz(a,top),xyz(b,top),xyz(b,h[j]),xyz(a,h[i]))
            fascia(m['metal'],a,b,top,top+.19,.14)
        roof(m['roof'],rc.buffer(-.25),height-5.2)
        return
    solid(m['dark'],m['roof'],rc,top,height-.55)
    if key=='spera':
        center=(minx+maxx)*.5
        m['dark'].add_box(center+2.,height-.9,(minz+maxz)*.5,2.8,1.7,maxz-minz-2.)
    # Perforated/louvered steel plant enclosure and copings, light screen colour
    # on Jasper and Fremont 340; blue/teal panels on glass-clad towers.
    for a,b in edges(rc):
        d=b-a;l=np.linalg.norm(d)
        if l<.08:continue
        n=np.array([-d[1],d[0]])/l
        skin=m['concrete'] if key in ('jasper','fremont340') else m['glassB']
        wall(skin,a,b,top,height-.22,.08)
        parts=max(1,round(l/(1.3 if key in ('avery','mission','folsom') else 2.0)))
        for j in range(parts):
            p=a+d*j/parts
            edge_frame(m['metal'],p,p+d/l*.12,top+.2,height-.2,.22,.14)
        for yy in np.arange(top+.5,height-.3,1.1 if key in ('rincon','harrison') else 1.8):
            fascia(m['metal'],a,b,yy,yy+.1,.15)
        fascia(m['metal'],a,b,height-.28,height,.19)
    if key in ('rincon','harrison'):
        for a,b in edges(rc):
            fascia(m['concrete'],a,b,height-1.65,height,.22)
    if key=='avery':
        # Fins on the upper east and west faces are visibly deeper at the crown.
        for a,b in edges(shape):
            d=b-a;l=np.linalg.norm(d)
            if l<2:continue
            for j in range(max(1,round(l/3.4))):
                p=a+d*j/max(1,round(l/3.4))
                edge_frame(m['metal'],p,p+d/l*.11,top-29,height-.30,.96,.32)


def make(key,record):
    _,_,_,h,floors,crown,_,_,_=SPECS[key]
    m=material_set(key)
    parent=Polygon(record['parent']).buffer(0);tower=Polygon(record['tower']).buffer(0)
    # Dedicated tower foundation under shared podium and cliffside ground.
    solid(m['roof'],m['concrete'],tower,-2.8,0.)
    ph=podium(m,parent,tower,key,record['base'],record['groundMin'])
    top=h-crown
    floor_y=0 if key=='harrison' else (ph or 0)
    floor_y=min(floor_y,top-15)
    # Most tower shafts rise out of the podium; independent north tower starts
    # within the single shared podium, which the south record owns.
    if key=='harrison':
        floor_y=max(0,30.997+7.-record['base'])
        solid(m['concrete'],m['concrete'],tower,-2.8,floor_y)
    rows=max(8,floors-round(floor_y/(top/max(floors,1))))
    yy=np.linspace(floor_y,top,rows+1)
    ring=as_ring(tower)
    for k in range(rows):
        a=distort(key,ring,yy[k],h);next_ring=distort(key,ring,yy[k+1],h)
        b=next_ring if key=='avery' else a
        facade(m,key,a,b,yy[k],yy[k+1],k,rows)
        if key!='avery' and not np.allclose(next_ring,a):
            exposed=Polygon(a).difference(Polygon(next_ring))
            roof(m['roof'],exposed,yy[k+1])
        if k==0 and floor_y>0:roof(m['roof'],Polygon(a),floor_y)
    roof_detail(m,key,distort(key,ring,top,h),h,top)
    # Correct surveyed street orientation baked into geometry. No additional
    # registry rotation, and local offsets remain Y-up ENU metres.
    ang=math.radians(record['angle']);rot=np.array([[math.cos(ang),math.sin(ang)],[-math.sin(ang),math.cos(ang)]])
    for value in m.values():
        for collection in (value.positions,value.normals):
            for v in collection:
                v[:,[0,2]]=v[:,[0,2]]@rot
    return list(m.values())


def main():
    data=load(REF)
    for key,rec in data['geometry'].items():
        slug=SPECS[key][0]
        print(slug,write_glb(REGION/'landmarks'/f'{slug}.glb',make(key,rec),scene_name=slug),flush=True)


if __name__=='__main__':main()
