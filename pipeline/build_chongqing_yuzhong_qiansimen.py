#!/usr/bin/env python3
"""Qiansimen bridge: OSM alignment, photo-reviewed double-deck steel truss."""
from math import cos,sin,pi
from pathlib import Path
import numpy as np
from gltf_util import MeshBuilder,write_glb
from build_region import LocalENU
OUT=Path(__file__).resolve().parent.parent/'asia/china/chongqing/chongqing/yuzhong/landmarks/qiansimen-bridge.glb'
LON,LAT,BASE=106.574425,29.569881,156.
SOUTH=(106.57643,29.56525,232.83);NORTH=(106.57319,29.57262,229.63)
enu=LocalENU(LON,LAT)
s,n=(np.array(enu.to_xz(*p[:2])) for p in (SOUTH,NORTH))
axis=(n-s)/np.linalg.norm(n-s);cross=np.array([axis[1],-axis[0]])
z0,z1=float(s@axis),float(n@axis)
def road(z):
    t=np.clip((z-z0)/(z1-z0),0,1)
    return SOUTH[2]*(1-t)+NORTH[2]*t-BASE
def material(name,color,**kw):return MeshBuilder(name,base_color=(*color,1.),**kw)
concrete=material('mat_concrete_architectural',(.85,.86,.84))
paint=material('qiansimen_painted_structural_steel',(.82,.19,.07),metallic=.35,roughness=.58)
steel=material('mat_metal_anodized_silver',(.58,.62,.63))
cables=material('qiansimen_orange_cables',(.65,.21,.1),metallic=.45,roughness=.59)
asphalt=material('mat_asphalt_road_lanes',(.70,.73,.76))
walk=material('mat_stone_granite_plaza',(.78,.78,.75))
marks=material('qiansimen_road_markings',(.91,.90,.81),metallic=.02,roughness=.9)
led=material('mat_led_accent_secondary',(1,.26,.08),emissive=(1,.12,.025))
lamps=material('qiansimen_warm_luminaires',(1,.91,.69),emissive=(1,.76,.35))
builders=[concrete,paint,steel,cables,asphalt,walk,marks,led,lamps]
def graded_box(m,x,width,a,b,top,thick):
    if b<=a:return
    y0,y1=road(a)+top,road(b)+top;l,r=x-width/2,x+width/2
    p=[(l,y0,a),(r,y0,a),(r,y1,b),(l,y1,b)];bot=[(u,v-thick,w) for u,v,w in p]
    m.add_quad(p[0],p[3],p[2],p[1]);m.add_quad(bot[0],bot[1],bot[2],bot[3])
    for i in range(4):
        j=(i+1)%4;m.add_quad(p[i],p[j],bot[j],bot[i])
def tube(m,a,b,r,seg=8):m.add_tube(a,b,r,seg)
def loft(m,profiles,seg=24):
    rings=[[(cx+rx*cos(t),y,rz*sin(t)) for t in np.linspace(0,2*pi,seg,endpoint=False)] for y,cx,rx,rz in profiles]
    for a,b in zip(rings[:-1],rings[1:]):
        for i in range(seg):
            j=(i+1)%seg;m.add_quad(a[i],b[i],b[j],a[j])
    for ring,top in [(rings[0],False),(rings[-1],True)]:
        center=tuple(np.mean(ring,axis=0))
        for i in range(seg):
            j=(i+1)%seg;tri=[center,ring[i],ring[j]]
            if top:tri=tri[::-1]
            m.add_mesh(np.asarray(tri),np.array([0,1,2],dtype=np.uint32))
loft(concrete,[(-2.6,0,9.5,6.8),(0,0,10,7),(13,0,10.2,6.9),(26,0,11.9,7.1),(37,0,12.2,6.5)])
for sign in (-1,1):
    loft(concrete,[(28,sign*4.9,6.7,6.6),(40,sign*8.1,5.7,5.9),(58,sign*12.1,4.4,5.),(76,sign*14.8,3.5,4.5),(92,sign*14.5,3.6,4.4),(111,sign*11.7,3.2,4.),(132,sign*7.8,2.8,3.4),(154,sign*4.,2.4,3.),(174.5,sign*1.8,1.5,2.2),(182,sign*1.34,1.1,1.6)])
    for k in range(10):
        y=174-k*4.;target=sign*(304-k*18. if sign<0 else 235-k*16.7)
        steel.add_box(0,y,sign*2.25,3.,.78,2.)
        tube(cables,(0,y,sign*3.1),(0,road(target)+.6,target),.16,12)
        steel.add_box(0,road(target)+.35,target,1.2,.7,1.45)
main_start,main_end=-400.,320.
graded_box(asphalt,0,18.,z0,z1,0,.6)
for sign in (-1,1):
    graded_box(walk,sign*10.5,3.,z0,z1,.16,.78)
    for x in (sign*9.05,sign*11.98):
        tube(steel,(x,road(z0)+.5,z0),(x,road(z1)+.5,z1),.08)
    tube(steel,(sign*11.98,road(z0)+1.46,z0),(sign*11.98,road(z1)+1.46,z1),.065)
    for i,z in enumerate(np.arange(z0,z1,2.4)):
        steel.add_box(sign*11.98,road(z)+.78,z,.10,1.30,.10,cap_bottom=True)
        if i%12==0:
            steel.add_box(sign*11.6,road(z)+3.9,z,.18,7.1,.18)
            steel.add_box(sign*10.9,road(z)+7.2,z,1.44,.12,.13)
            lamps.add_box(sign*10.35,road(z)+7.13,z,.38,.16,.30)
graded_box(concrete,0,.72,z0,z1,.75,.75)
for z in np.arange(z0+1,z1-4,9):
    for x in (-4.5,4.5):graded_box(marks,x,.15,z,z+3.7,.015,.025)
graded_box(concrete,0,13.,main_start,main_end,-10.2,.65)
for xc in (-2.3,2.3):
    for x in (xc-.7175,xc+.7175):
        tube(steel,(x,road(main_start)-9.95,main_start),(x,road(main_end)-9.95,main_end),.075)
    for z in np.arange(main_start+.5,main_end,1.7):
        steel.add_box(xc,road(z)-10.04,z,2.7,.14,.20)
for sign in (-1,1):
    for z in np.arange(main_start,main_end,16):
        end=z+16
        graded_box(paint,sign*7.65,1.15,z,end,-.83,1.2)
        graded_box(paint,sign*7.25,1.2,z,end,-9.14,1.6)
        tube(paint,(sign*7.25,road(z)-9.9,z),(sign*7.65,road(z+8)-1.45,z+8),.55)
        tube(paint,(sign*7.65,road(z+8)-1.45,z+8),(sign*7.25,road(end)-9.9,end),.55)
        steel.add_box(sign*7.25,road(z)-9.3,z,.80,.72,.88)
        tube(led,(sign*7.83,road(z)-.96,z),(sign*7.83,road(end)-.96,end),.095,6)
        tube(led,(sign*7.6,road(z)-9.48,z),(sign*7.6,road(end)-9.48,end),.095,6)
        for zz in (z,z+8):lamps.add_box(sign*7.92,road(zz)-9.15,zz,.22,.32,.42)
for z in np.arange(main_start,main_end+.1,4):
    paint.add_box(0,road(z)-1.35,z,15.4,.55,.42)
    paint.add_box(0,road(z)-10.3,z,14.6,.58,.42)
    if (z-main_start)%16==0 and z<main_end:
        tube(paint,(-7.25,road(z)-10,z),(7.65,road(z+8)-1.3,z+8),.20)
        tube(paint,(7.25,road(z)-10,z),(-7.65,road(z+8)-1.3,z+8),.20)
for z,wid,bottom in [(-400,23,11),(-312,14,-2.6),(240,15,17),(320,20,55),(z0+65,14,25)]:
    if road(z)-10.8>bottom:
        concrete.add_box(0,(bottom+road(z)-10.8)/2,z,wid*.62,road(z)-10.8-bottom,5.5,cap_bottom=True)
        concrete.add_box(0,road(z)-11.2,z,wid,1.5,8.,cap_bottom=True)
for a,b in [(z0,main_start),(main_end,z1)]:graded_box(concrete,0,23.4,a,b,-.58,2.)
mat=np.array([[cross[0],0,axis[0]],[0,1,0],[cross[1],0,axis[1]]],dtype=np.float32)
assert np.linalg.det(mat)>.999
for builder in builders:
    builder.positions=[p@mat.T for p in builder.positions]
    builder.normals=[n@mat.T for n in builder.normals]
if __name__=='__main__':print(write_glb(OUT,builders,scene_name='Qiansimen Jialing River Bridge'))
