"""Yangshupu Waterworks historic streetfront, independent exterior LoD3.

The seven outline polygons are from Geofabrik Shanghai (2026-12-30,
ODbL). Architectural relief is interpreted from Poiuytre's CC0 photographs
and the Shanghai heritage description. Heights are visual estimates.
No photographs, water-treatment equipment or operational interiors are used.
Requires NumPy and Shapely >=2.1.
"""
import math

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from build_region import LocalENU
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

LON, LAT = 121.52298, 31.2545
OUTPUT = REPO_ROOT / "asia/china/shanghai/shanghai/yangpu/landmarks/yangshupu-waterworks.glb"
FOOTPRINTS = [
    (481725192, 15.4, [(121.5218938,31.254626),(121.5219488,31.2543106),(121.5221668,31.2543384),(121.5221515,31.2544262),(121.5223623,31.254453),(121.5223502,31.2545224),(121.5224146,31.2545306),(121.5224031,31.2545962),(121.5223007,31.2545832),(121.5222913,31.2546374),(121.5221243,31.2546161),(121.5221176,31.2546545)]),
    (481725193, 8.9, [(121.5227041,31.2546832),(121.5227343,31.2544229),(121.5228617,31.2544338),(121.5228314,31.254694)]),
    (481725194, 9.8, [(121.5225414,31.25463),(121.5225682,31.2544312),(121.5227189,31.2544461),(121.5226875,31.2546792),(121.5226009,31.2546707),(121.5226056,31.2546363)]),
    (481725195, 12.2, [(121.522403,31.2543735),(121.5224178,31.2542715),(121.5227878,31.2543107),(121.522773,31.2544127)]),
    (481725196, 9.7, [(121.5229321,31.2544728),(121.5229503,31.2543418),(121.5232683,31.2543741),(121.5232501,31.2545051)]),
    (481725197, 10.8, [(121.5230355,31.2546113),(121.5230528,31.2544945),(121.5233938,31.2545315),(121.5233764,31.2546483)]),
    (481725198, 14.1, [(121.5233986,31.2546564),(121.5234348,31.2544066),(121.5236156,31.2544257),(121.5236086,31.2544739),(121.5241291,31.254529),(121.5240999,31.2547306)]),
]
ENU = LocalENU(LON, LAT)

# Shared plain masonry PBR slot, distinct color factors. All window openings,
# brick-colored trim, crenellation and structural relief are actual geometry.
brick = MeshBuilder("mat_concrete_architectural", base_color=(.30,.27,.25,1), metallic=.08)
red = MeshBuilder("mat_concrete_architectural", base_color=(.52,.20,.13,1), metallic=.04)
mortar = MeshBuilder("mat_concrete_architectural", base_color=(.69,.63,.53,1), metallic=.04)
roof = MeshBuilder("mat_roof_clay_tile_jiangnan", base_color=(.54,.24,.14,1))
glass = MeshBuilder("mat_glass_clear_structural", base_color=(.47,.55,.57,1))
iron = MeshBuilder("mat_metal_anodized_silver", base_color=(.18,.21,.23,1))
stone = MeshBuilder("mat_stone_granite_plaza", base_color=(.61,.57,.51,1))
led = MeshBuilder("mat_led_accent_secondary", base_color=(1,.72,.46,1), emissive=(1,.65,.30))
materials = [brick, red, mortar, roof, glass, iron, stone, led]


def cap(slot, poly, y, top=True):
    """Constrained triangles preserve concave corners in the OSM plan."""
    for tri in sh.get_parts(sh.constrained_delaunay_triangles(poly)):
        pts = list(tri.exterior.coords)[:3]
        area = (pts[1][0]-pts[0][0])*(pts[2][1]-pts[0][1])-(pts[1][1]-pts[0][1])*(pts[2][0]-pts[0][0])
        if (area > 0) == top:
            pts.reverse()
        p = np.array([(x,y,z) for x,z in pts])
        slot.add_mesh(p, [0,1,2], uv=p[:,[0,2]]/3)


class Wall:
    """Counterclockwise XZ boundary, positive depth outside the footprint."""
    def __init__(self, a, b):
        self.a = np.asarray(a, dtype=float)
        t = np.asarray(b, dtype=float)-self.a
        self.length = np.linalg.norm(t)
        self.t = t/self.length
        self.n = self.t[::-1]*[1,-1]
        self.yaw=math.atan2(self.t[1], self.t[0])

    def pt(self,u,y,d=0):
        p=self.a+u*self.t+d*self.n
        return (float(p[0]),y,float(p[1]))

    def patch(self,slot,points,side=1):
        """A planar 3D panel, filtering coincident arc-end vertices."""
        p=np.array([self.pt(*v) for v in points],float)
        uv=np.array([(v[0]/2,v[1]/2) for v in points])
        indices=[]
        for i in range(1,len(p)-1):
            ids=[0,i,i+1]
            tri=p[ids]
            normal=np.cross(tri[1]-tri[0],tri[2]-tri[0])
            if np.linalg.norm(normal)<1e-7:
                continue
            # Face winding is explicit; the side argument is used on reveals.
            dot=np.dot(normal[[0,2]],self.n)
            if (abs(dot)>1e-7 and dot*side<0):
                ids.reverse()
            indices.extend(ids)
        if indices:
            # Reuse the common vertices across adjacent triangles.
            unique, inverse=np.unique(indices,return_inverse=True)
            slot.add_mesh(p[unique],inverse,uv=uv[unique])

    def rect(self,slot,u0,y0,u1,y1,d=0):
        if u1-u0>1e-5 and y1-y0>1e-5:
            self.patch(slot,[(u0,y0,d),(u1,y0,d),(u1,y1,d),(u0,y1,d)])

    def box(self,slot,u,y,w,h,d,depth):
        slot.add_box(*self.pt(u,y,d),w,h,depth,yaw=self.yaw,cap_bottom=True,uv_meter_tile=1.)

    def arched_bay(self,left,right,low,high,bottom,shoulder,span):
        """Cut an actual arch-shaped hole through the exterior wall."""
        center=(left+right)/2
        half=span/2
        l,r=center-half,center+half
        self.rect(brick,left,low,l,high)
        self.rect(brick,r,low,right,high)
        self.rect(brick,l,low,r,bottom)
        theta=np.linspace(math.pi,0,9)
        arch=[(center+half*math.cos(a),shoulder+half*.73*math.sin(a)) for a in theta]
        self.rect(glass,l,bottom,r,shoulder,-.48)
        for (a,ya),(b,yb) in zip(arch[:-1],arch[1:]):
            self.patch(brick,[(a,ya,0),(b,yb,0),(b,high,0),(a,high,0)])
            self.patch(glass,[(a,shoulder,-.48),(b,shoulder,-.48),(b,yb,-.48),(a,ya,-.48)])
            self.patch(red,[(a,ya,0),(a,ya,-.48),(b,yb,-.48),(b,yb,0)],side=-1)
        self.patch(red,[(l,bottom,0),(l,bottom,-.48),(l,shoulder,-.48),(l,shoulder,0)])
        self.patch(red,[(r,bottom,-.48),(r,bottom,0),(r,shoulder,0),(r,shoulder,-.48)])
        self.patch(mortar,[(l,bottom,0),(r,bottom,0),(r,bottom,-.48),(l,bottom,-.48)])
        for x in [l-.10,r+.10]:
            self.box(red,x,(bottom+shoulder)/2,.20,shoulder-bottom,.045,.16)
        # The exposed voussoir arches and pale lime-colored moulding are
        # individual raised masonry segments, matching the street photographs.
        for a,b in zip(theta[:-1],theta[1:]):
            for slot,thickness,offset,depth in [(red,.23,0,.10),(mortar,.07,.22,.15)]:
                def arc(t,radius):
                    return center+radius*math.cos(t),shoulder+.73*radius*math.sin(t)
                p,q=arc(a,half+offset),arc(b,half+offset)
                v,w=arc(a,half+offset+thickness),arc(b,half+offset+thickness)
                self.patch(slot,[(*p,depth),(*q,depth),(*w,depth),(*v,depth)])
                if slot is red:
                    self.patch(slot,[(*v,depth),(*w,depth),(*w,0),(*v,0)])
        self.box(mortar,center,bottom-.04,span+.28,.12,.08,.24)
        for u in (center,l+.08,r-.08):
            self.box(iron,u,(shoulder+bottom)/2,.065,shoulder-bottom,-.37,.09)
        for y in (bottom+.06,shoulder-.04,(bottom+shoulder)/2):
            self.box(iron,center,y,span-.10,.055,-.37,.09)
        self.box(led,center,bottom+.045,span*.56,.035,-.34,.04)

    def oculus(self,u,y,r):
        """Octagonal blank clerestory surround seen in the waterworks photos."""
        pts=[]
        for i in range(9):
            a=math.pi/8+2*math.pi*i/8
            pts.append((u+r*math.cos(a),y+r*math.sin(a)))
        for (a,b),(c,d) in zip(pts[:-1],pts[1:]):
            f=(r+.16)/r
            p=(u+(a-u)*f,y+(b-y)*f)
            q=(u+(c-u)*f,y+(d-y)*f)
            self.patch(red,[(a,b,.06),(c,d,.06),(*q,.14),(*p,.14)])

    def facade(self,height,two_tiers):
        self.rect(stone,0,-2.6,self.length,.55)
        if self.length<2.8:
            self.rect(brick,0,.55,self.length,height)
            return
        count=max(1,round(self.length/4.65))
        width=self.length/count
        tiers=[(.55,height-2.6)] if not two_tiers else [(.55,6.3),(6.3,height-1.6)]
        for lo,hi in tiers:
            for j in range(count):
                l=j*width; r=(j+1)*width
                span=min(width-.60,1.72)
                shoulder=hi-1.02-span*.36
                bottom=lo+.72
                if shoulder-bottom<1.2:
                    self.rect(brick,l,lo,r,hi)
                else:
                    self.arched_bay(l,r,lo,hi,bottom,shoulder,span)
                # Individual raised quoin details at each pilaster.
                for k in range(0,int((hi-lo)/.66),2):
                    if (j==0 or j==count-1) and l+.17<r-.1:
                        self.box(red,l+.17,lo+.21+k*.66,.23,.16,.035,.095)
        upper=tiers[-1][1]
        self.rect(brick,0,upper,self.length,height)
        if not two_tiers:
            for j in range(count):
                self.oculus((j+.5)*width,height-1.53,min(.48,width*.22))
        belts=[.67,upper+.18,height-.32] if not two_tiers else [.67,6.24,height-1.45,height-.32]
        for y in belts:
            self.box(red,self.length/2,y,self.length,.24,.08,.17)
        self.box(mortar,self.length/2,height-.01,self.length+.08,.15,.09,.22)
        n=max(1,round(self.length/1.12))
        for j in range(n):
            x=(j+.5)*self.length/n
            self.box(brick,x,height+.24,min(.52,self.length/n*.57),.47,.035,.37)
            if j%2 == 0:
                self.box(red,x,height+.50,min(.58,self.length/n*.63),.10,.045,.42)
        # Sparse lanterns at street level and restrained architectural uplight.
        for x in np.arange(2.4,self.length,12.0):
            self.box(iron,float(x),1.1,.32,.8,.15,.23)
            self.box(led,float(x),1.49,.16,.14,.20,.16)


def building(points,height):
    p=sh.orient_polygons(Polygon(points))
    ring=list(p.exterior.coords)
    for a,b in zip(ring[:-1],ring[1:]):
        Wall(a,b).facade(height,height>=12)
    cap(stone,p,-2.6,False)
    cap(roof,p,height-.48)
    inset=p.buffer(-.62,join_style=2)
    for geom in sh.get_parts(inset):
        if geom.geom_type=="Polygon":
            cap(roof,geom,height-.33)


def gate():
    # Public street-facing site entrance between the historic buildings.
    x,z=ENU.to_xz(121.522475,31.254672)
    ang=-.105
    t=np.array([math.cos(ang),math.sin(ang)])
    n=np.array([-t[1],t[0]])
    c=np.array([x,z])
    for sign in [-1,1]:
        center=c+sign*4.35*t
        ring=[tuple(center+2.22*np.array([math.cos(2*math.pi*i/8+math.pi/8+ang),math.sin(2*math.pi*i/8+math.pi/8+ang)])) for i in range(8)]
        building(ring,8.1)
        for i in range(8):
            a=2*math.pi*i/8+ang
            px,pz=center+2.05*np.array([math.cos(a),math.sin(a)])
            red.add_box(px,8.54,pz,.86,.64,.58,yaw=a-math.pi/2)
    # Iron gate panels and pale squared gate posts.
    for sign in [-1,1]:
        px,pz=c+sign*2.08*t
        stone.add_box(px,2.45,pz,.72,4.9,.85,yaw=ang,cap_bottom=True)
        stone.add_box(px,4.99,pz,.88,.22,1.03,yaw=ang)
    for i in range(27):
        u=-1.70+i*3.4/26
        px,pz=c+u*t
        top=2.5+.38*math.cos(u/1.7*math.pi/2)
        iron.add_box(px,top/2+.30,pz,.045,top,.07,yaw=ang)
        iron.add_tube((px,top+.30,pz),(px,top+.42,pz),.038,segments=6)
    for y in [.55,1.05,2.45]:
        iron.add_box(x,y,z,3.52,.055,.075,yaw=ang)
    stone.add_box(x,-1.20,z,9.0,2.6,2.1,yaw=ang,cap_bottom=True)
    for sign in [-1,1]:
        pos=c+sign*2.1*t-.6*n
        iron.add_box(pos[0],4.13,pos[1],.38,.52,.38,yaw=ang)
        led.add_box(pos[0],4.12,pos[1],.27,.30,.28,yaw=ang)


def main():
    for _,height,coords in FOOTPRINTS:
        building([ENU.to_xz(*pt) for pt in coords],height)
    gate()
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    print(write_glb(OUTPUT,materials,scene_name="Yangshupu Waterworks - historic streetfront"))


if __name__=="__main__":
    main()
