#!/usr/bin/env python3
"""Original landmark meshes, local ENU meters, based on reviewed photographs and
OSM-derived polygon anchors in building/references/model-geometry.json."""
from math import atan2
from pathlib import Path
import json
import numpy as np
from build_region import triangulate_polygon_xz
from gltf_util import MeshBuilder,write_glb
ROOT=Path(__file__).resolve().parents[1]/'asia/china/chongqing/chongqing/liangjiang'
G=json.loads((ROOT/'building/references/model-geometry.json').read_text())

def mat(name,c=(1.,1.,1.),**kw):
    return MeshBuilder(name,material_id=name,base_color=(*c,1.),**kw)

def lamp(name,c):
    return MeshBuilder(name,base_color=(*c,1.),emissive=c,roughness=.65,metallic=.05)

def P(x,y,z): return np.array((x,y,z),dtype=float)

def ring(part):
    r=np.array(part['ringXZGround']);x,z=r[:,0],r[:,1]
    return r if np.sum(x*np.roll(z,-1)-z*np.roll(x,-1))<0 else r[::-1]

def quad(m,v):
    a,b,c,d=map(np.asarray,v)
    w=np.linalg.norm(b-a)/4.;h=np.linalg.norm(d-a)/4.
    m.add_quad(a,b,c,d,(0,0),(w,0),(w,h),(0,h))

def cap(m,r,y,bottom=False):
    xy=r[:,:2]
    v=np.column_stack((xy[:,0],np.broadcast_to(y,len(r)),xy[:,1]))
    ix=np.array(triangulate_polygon_xz([tuple(p) for p in xy]),dtype=np.uint32)
    for j,t in enumerate(ix):
        a,b,c=v[t]
        if (np.cross(b-a,c-a)[1]>0)==bottom:ix[j]=t[::-1]
    m.add_mesh(v,ix.ravel(),uv=xy/5.)

def skirt(m,part,h):
    r=ring(part)
    for a,b in zip(r,np.roll(r,-1,axis=0)):
        quad(m,[P(a[0],a[2]-2.6,a[1]),P(b[0],b[2]-2.6,b[1]),P(b[0],h,b[1]),P(a[0],h,a[1])])
    cap(m,r,h);cap(m,r,r[:,2]-2.6,bottom=True)

def band(m,part,y,h,ext=.18):
    r=ring(part);d=r[:,:2]-r[:,:2].mean(axis=0)
    r[:,:2]+=ext*d/np.maximum(1.,np.linalg.norm(d,axis=1)[:,None])
    for a,b in zip(r,np.roll(r,-1,axis=0)):quad(m,[P(a[0],y,a[1]),P(b[0],y,b[1]),P(b[0],h,b[1]),P(a[0],h,a[1])])
    cap(m,r,h)

def panelled(v,facade,frame,nx,ny,selector=None,width=.06):
    """Project each glass panel behind physical 3D horizontal/vertical framing."""
    a,b,c,d=map(np.asarray,v)
    n=np.cross(b-a,d-a);length=np.linalg.norm(n)
    if length<.0001:return
    n/=length
    def p(s,t):return (a*(1-s)+b*s)*(1-t)+(d*(1-s)+c*s)*t
    for i in range(nx):
        for j in range(ny):
            s0,s1=i/nx,(i+1)/nx;t0,t1=j/ny,(j+1)/ny
            m=selector(i,j) if selector else facade
            quad(m,[p(s0,t0)-n*.045,p(s1,t0)-n*.045,p(s1,t1)-n*.045,p(s0,t1)-n*.045])
    for i in range(nx+1):frame.add_tube(p(i/nx,0),p(i/nx,1),width,4)
    for j in range(ny+1):frame.add_tube(p(0,j/ny),p(1,j/ny),width,4)

def face_panels(v,facade,frame,sx,sy,selector=None,width=.06):
    a,b,c,d=map(np.asarray,v)
    nx=max(1,round(np.linalg.norm(b-a)/sx))
    ny=max(1,round((np.linalg.norm(d-a)+np.linalg.norm(c-b))/(2*sy)))
    panelled(v,facade,frame,nx,ny,selector,width)

def theatre():
    p=G['theatre']['parts'][0]
    stone=mat('mat_stone_travertine_warm',(.82,.80,.74))
    plaza=mat('mat_stone_granite_plaza')
    glass=mat('mat_glass_clear_structural',(.35,.75,.65),roughness=.79)
    glass2=mat('mat_glass_clear_structural',(.62,.87,.77),roughness=.78)
    shade=mat('mat_metal_anodized_silver',(.32,.45,.43),roughness=.80)
    frame=mat('mat_metal_anodized_silver',(.73,.83,.81))
    led=lamp('mat_led_accent_primary',(.44,1.,.74));warm=lamp('theatre_luminaires',(1.,.76,.45))
    skirt(stone,p,10.0);band(plaza,p,9.6,10.08,.52)
    # Foundations follow the measured terrain, stone plinth capped at a single
    # promenade level. The eleven angular glass volumes form a stepped profile.
    spans=[(-116,-99,20,35,20),(-99,-79,30,41,26),(-79,-58,35,49,29),(-58,-37,41,64,31),(-37,-15,46,64,30),(-15,6,50,64,29),(6,28,49,54,30),(28,49,47,54,30),(49,70,40,45,26),(70,91,34,36,22),(91,110,26,28,19)]
    for i,(left,right,w,ridge,eave) in enumerate(spans):
        l,r=left+.33,right-.33
        profile=[(-w,10.08),(-w*.95,eave),(-w*.54,ridge-9),(-w*.24,ridge),(-w*.02,ridge),(.17*w,ridge-2),(.43*w,max(eave+4,ridge-12)),(.95*w,eave),(w,10.08)]
        aa=[P(l+1.0*(y-10)/54,y,z) for z,y in profile];bb=[P(r-1.0*(y-10)/54,y,z) for z,y in profile]
        for j in range(len(aa)-1):
            v=[aa[j],aa[j+1],bb[j+1],bb[j]]
            # Rotate order to make the longitudinal bay subdivision across the ridge.
            v=[v[3],v[0],v[1],v[2]]
            if np.cross(v[1]-v[0],v[3]-v[0])[1]<0:v=v[::-1]
            face_panels(v,glass,frame,1.55,1.45,lambda s,t: glass2 if (s+2*t+i)%9==1 else glass,width=.075)
            frame.add_tube(aa[j],aa[j+1],.30,6);frame.add_tube(bb[j],bb[j+1],.30,6)
            if j in (1,2,5,6):led.add_tube(aa[j]+[0,.05,0],aa[j+1]+[0,.05,0],.055,5)
        for side,pts in ((-1,aa),(1,bb)):
            xy=np.array([(q[2],q[1]) for q in pts])
            ix=np.array(triangulate_polygon_xz([tuple(q) for q in xy]),dtype=np.uint32)
            pp=np.array(pts)
            for k,t in enumerate(ix):
                a,b,c=pp[t]
                if np.cross(b-a,c-a)[0]*side<0:ix[k]=t[::-1]
            shade.add_mesh(pp,ix.ravel(),uv=xy/5)
        for z in (-w+.75,w-.75):
            for y in np.arange(12.5,eave-1.15,3.25):
                shade.add_box((l+r)/2,y,z,(r-l)*.89,1.08,.34)
                frame.add_box((l+r)/2,y+.63,z,(r-l)*.89,.22,.38)
        warm.add_box((l+r)/2,10.44,w+.08,(r-l)*.72,.10,.18)
    rr=ring(p)
    for a,b in zip(rr,np.roll(rr,-1,axis=0)):
        d=b[:2]-a[:2];L=np.linalg.norm(d)
        if L<5:continue
        u=d/L;n=np.array([-u[1],u[0]])
        for x in np.arange(2,L-1,3.9):
            q=a[:2]+u*x+n*.07
            if max(a[2],b[2])<3.2:
                glass.add_box(q[0],4.7,q[1],1.9,2.8,.16,yaw=atan2(d[1],d[0]))
                stone.add_box(q[0],6.2,q[1],2.2,.19,.33,yaw=atan2(d[1],d[0]))
    return [stone,plaza,glass,glass2,shade,frame,led,warm]

def museum():
    stone=mat('mat_stone_travertine_warm',(.79,.75,.66))
    grey=mat('mat_concrete_architectural',(.48,.53,.53))
    dark=mat('mat_stone_travertine_warm',(.47,.48,.45))
    blue=mat('mat_glass_clear_structural',(.36,.61,.82))
    teal=mat('mat_glass_clear_structural',(.48,.76,.76))
    silver=mat('mat_metal_anodized_silver',(.58,.66,.69))
    plaza=mat('mat_stone_granite_plaza')
    led=lamp('mat_led_accent_primary',(.40,.72,1.));warm=lamp('museum_luminaires',(1.,.78,.42))
    for k,part in enumerate(G['museum']['parts']):
        r=ring(part); x=r[:,0]; t=(x-x.min())/(x.max()-x.min())
        # Main fan-shaped hall ranges from 24 to 57 m; auxiliary block is lower.
        height=24+33*(1-t) if k==0 else 22+5.5*t
        base=6.4;skirt(stone,part,base)
        for i,(a,b) in enumerate(zip(r,np.roll(r,-1,axis=0))):
            h0=height[i];h1=height[(i+1)%len(r)]
            v=[P(a[0],base,a[1]),P(b[0],base,b[1]),P(b[0],h1,b[1]),P(a[0],h0,a[1])]
            L=np.linalg.norm(b[:2]-a[:2])
            def select(c,t):
                seq=(c*17+t*7+i*13)%21
                if L>35:return blue if seq<13 else teal if seq<16 else stone if seq<19 else dark
                return stone if seq<14 else dark if seq<17 else blue
            face_panels(v,blue,silver,1.45,1.23,select,width=.055)
            silver.add_tube(v[2],v[3],.18,6)
            silver.add_tube(v[0],v[1],.16,6)
            d=b[:2]-a[:2];u=d/max(L,.1);n=np.array([-u[1],u[0]])
            for j in range(max(1,int(L/3.5))):
                q=a[:2]+u*(j+.5)*L/max(1,int(L/3.5))+n*.07
                if max(a[2],b[2])<2.5:
                    blue.add_box(q[0],3.7,q[1],1.9,2.6,.15,yaw=atan2(d[1],d[0]))
                if j%3==0:led.add_box(q[0],base+.4,q[1],.30,.13,.15,yaw=atan2(d[1],d[0]))
        cap(grey,r,height)
        # The separate entrance canopy and terrace service the public plaza.
        a,b=max(zip(r,np.roll(r,-1,axis=0)),key=lambda q:np.linalg.norm(q[0][:2]-q[1][:2]))
        d=b[:2]-a[:2];u=d/np.linalg.norm(d);n=np.array([-u[1],u[0]])
        c=(a[:2]+b[:2])/2+n*1.9; yaw=atan2(u[1],u[0])
        teal.add_box(c[0],base+.30,c[1],17,.24,4.6,yaw=yaw)
        for s in (-1,1):
            q=c+s*7.3*u+n*.80
            silver.add_box(q[0],3.6,q[1],.42,5.7,.42,yaw=yaw)
        for j in range(7):
            q=c+n*(2+.4*j)
            plaza.add_box(q[0],3.7-.19*j,q[1],17.1,.38,.43,yaw=yaw)
        warm.add_box(c[0],base+.15,c[1],14,.10,.13,yaw=yaw)
    return [stone,grey,dark,blue,teal,silver,plaza,led,warm]

def ifs():
    parts=G['ifs']['parts']
    stone=mat('mat_stone_travertine_warm',(.78,.78,.75))
    concrete=mat('mat_concrete_architectural',(.67,.70,.72))
    glass=mat('mat_glass_clear_structural',(.55,.73,.86))
    dark=mat('mat_glass_clear_structural',(.28,.46,.60))
    metal=mat('mat_metal_anodized_silver',(.80,.83,.85))
    frame=mat('mat_metal_anodized_silver',(.55,.62,.69))
    plaza=mat('mat_stone_granite_plaza')
    led=lamp('mat_led_accent_primary',(.68,.88,1.));warm=lamp('ifs_luminaires',(1.,.79,.40))
    p=parts[0];podium=13.;skirt(stone,p,podium);band(plaza,p,podium-.10,podium+.12,.20)
    r=ring(p)
    for a,b in zip(r,np.roll(r,-1,axis=0)):
        d=b[:2]-a[:2];L=np.linalg.norm(d)
        if L<4:continue
        n=np.array([-d[1],d[0]])/L
        y=max(a[2],b[2],podium-10.8)
        if y>podium-2:continue
        a2=a[:2]+n*.25;b2=b[:2]+n*.25
        v=[P(a2[0],y,a2[1]),P(b2[0],y,b2[1]),P(b2[0],podium-.45,b2[1]),P(a2[0],podium-.45,a2[1])]
        face_panels(v,glass,metal,2.1,2.7,width=.085)
        warm.add_tube(v[2]+[0,-.14,0],v[3]+[0,-.14,0],.06,5)
    # The 5 tower shafts sit on one 3-level shopping podium. All shaft plans
    # are the actual surveyed OSM building part polygons.
    for k,p in enumerate(parts[1:]):
        r=ring(p);h=float(p['heightM']);top=h+float(p['baseY'])
        if k==0:top=300.
        drop=16 if k==0 else 3.
        end=top-drop;start=podium+.14
        rows=max(12,int(p['floors'])-3)
        for i,(a,b) in enumerate(zip(r,np.roll(r,-1,axis=0))):
            d=b[:2]-a[:2];L=np.linalg.norm(d)
            if L<.2:continue
            n=np.array([-d[1],d[0]])/L;u=d/L
            v=[P(a[0],start,a[1]),P(b[0],start,b[1]),P(b[0],end,b[1]),P(a[0],end,a[1])]
            panelled(v,glass,frame,max(1,round(L/2.6)),rows,
                     lambda c,j:dark if (j in (13,28,46,55) and k==0) or (c+11*j+k)%41==3 else glass,width=.065)
            # Prominent continuous picture frame and mechanical-floor louvers.
            for q in (a,b):
                q=q[:2]+n*.20
                metal.add_box(q[0],(start+end)/2,q[1],.82 if k==0 else .46,end-start,.65,yaw=atan2(d[1],d[0]),cap_bottom=True)
            if L>10:
                q=(a[:2]+b[:2])/2+n*.20;yaw=atan2(d[1],d[0])
                for yy in (start+.55,start+10.1,end-.75):metal.add_box(q[0],yy,q[1],L,.62,.72,yaw=yaw)
                for row in ((13,28,46,55) if k==0 else (12,)):
                    if row>=rows:continue
                    y=start+(end-start)*row/rows
                    for s in np.arange(.8,L-.5,.7 if k==0 else 1.5):
                        q=a[:2]+u*s+n*.09
                        metal.add_box(q[0],y+.95,q[1],.12,1.90,.24,yaw=yaw)
                led.add_tube(v[3]+n[[0,0,1]]*np.array([.24,0,.24])+[0,-1.1,0],
                             v[2]+n[[0,0,1]]*np.array([.24,0,.24])+[0,-1.1,0],.06,5)
            span=max(1.,float(np.ptp(r[:,0])))
            ya=top-drop*(a[0]-r[:,0].min())/span;yb=top-drop*(b[0]-r[:,0].min())/span
            v=[P(a[0],end,a[1]),P(b[0],end,b[1]),P(b[0],yb,b[1]),P(a[0],ya,a[1])]
            if min(ya,yb)-end<.08:
                if max(ya,yb)-end>.08:
                    points=[v[0],v[1],v[2]] if ya-end<.08 else [v[0],v[1],v[3]]
                    metal.add_mesh(np.asarray(points),np.array([0,1,2],dtype=np.uint32))
            else:face_panels(v,metal,frame,2.4,2.0,width=.055)
            metal.add_tube(P(a[0],ya,a[1]),P(b[0],yb,b[1]),.11,6)
        yy=top-drop*(r[:,0]-r[:,0].min())/max(1.,float(np.ptp(r[:,0])))
        cap(concrete,r,yy)
    return [stone,concrete,glass,dark,metal,frame,plaza,led,warm]

def main():
    for slug,fn in [('chongqing-grand-theatre',theatre),('chongqing-science-museum',museum),('chongqing-ifs',ifs)]:
        print(slug,json.dumps(write_glb(ROOT/'landmarks'/f'{slug}.glb',fn(),scene_name=slug)))
if __name__=='__main__':main()
