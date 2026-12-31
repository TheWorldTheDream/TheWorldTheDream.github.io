#!/usr/bin/env python3
"""Photo-audited former Chongqing power plant and Sichuan Fine Arts Institute.

Metric Y-up ENU geometry; camera observations and estimates are in the dossiers.
Original surface geometry with shared PBR maps, no photographic imagery.
"""
from math import cos, sin, pi, radians
import json
from pathlib import Path
import numpy as np
from build_region import RasterGrid, LocalENU
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

REGION=REPO_ROOT/'asia/china/chongqing/chongqing/jiulongpo'
GROUND=REPO_ROOT/'raw-sources/jiulongpo/raster/ground.json'
REGISTRY=REGION/'landmarks/registry.json'


def box(mat,x1,x2,y1,y2,z1,z2):
    mat.add_box((x1+x2)/2,(y1+y2)/2,(z1+z2)/2,x2-x1,y2-y1,z2-z1,cap_bottom=True)


class Site:
    def __init__(self,info,raster):
        self.info=info
        self.raster=raster
        self.enu=LocalENU(info['lon'],info['lat'])
        self.a=radians(info.get('modelAxisDeg',0))
        self.base=round(self.grade(0,0),2)
        self.conc=MeshBuilder('mat_concrete_architectural',base_color=(.83,.80,.73,1))
        self.stone=MeshBuilder('mat_stone_granite_plaza')
        self.brick=MeshBuilder('mat_concrete_architectural',base_color=(.53,.21,.15,1))
        self.brick_edge=MeshBuilder('mat_concrete_architectural',base_color=(.45,.16,.11,1))
        self.silver=MeshBuilder('mat_metal_anodized_silver',base_color=(.74,.76,.77,1))
        self.steel=MeshBuilder('mat_metal_anodized_silver',base_color=(.27,.31,.32,1))
        self.black=MeshBuilder('mat_metal_anodized_silver',base_color=(.115,.13,.14,1))
        self.glass=MeshBuilder('mat_glass_clear_structural',base_color=(.48,.61,.63,1),emissive=(.07,.085,.09))
        self.led=MeshBuilder('mat_led_accent_primary',base_color=(.74,.86,.94,1),emissive=(.53,.80,1.0))
        self.warm=MeshBuilder('mat_led_accent_secondary',base_color=(.91,.73,.37,1),emissive=(1,.54,.18))

    def grade(self,x,z):
        lon=self.enu.lon0+(x*cos(self.a)-z*sin(self.a))/self.enu.m_per_lon
        lat=self.enu.lat0-(x*sin(self.a)+z*cos(self.a))/self.enu.m_per_lat
        return self.raster.sample(lon,lat)

    def foundation(self,x1,x2,z1,z2,top=0):
        below=min(self.grade(x,z)-self.base for x in np.linspace(x1,x2,8) for z in np.linspace(z1,z2,5))
        bottom=min(top-2.6,below-2.6)
        box(self.conc,x1,x2,bottom,top,z1,z2)

    def rail(self,x1,z1,x2,z2,y):
        count=max(1,round(np.hypot(x2-x1,z2-z1)/2.15))
        for t in np.linspace(0,1,count+1):
            x=x1+t*(x2-x1);z=z1+t*(z2-z1)
            self.steel.add_tube((x,y,z),(x,y+1.12,z),.046,6)
        for dy in (.53,1.12):
            self.steel.add_tube((x1,y+dy,z1),(x2,y+dy,z2),.042,6)

    def publish(self):
        info=self.info
        a=self.a
        rot=np.array([[cos(a),0,-sin(a)],[0,1,0],[sin(a),0,cos(a)]],dtype=np.float32)
        mats=[b for b in vars(self).values() if isinstance(b,MeshBuilder) and b.vertex_count]
        for mat in mats:
            mat.positions=[p@rot.T for p in mat.positions]
            mat.normals=[n@rot.T for n in mat.normals]
        info['baseAltM']=self.base
        info['heightM']=round(max(float(p[:,1].max()) for m in mats for p in m.positions),2)
        print(info['id'],info['baseAltM'],info['heightM'],write_glb(REGION/info['file'],mats,info['nameEn']))


class Chimney(Site):
    def build(self):
        # The actual 240 m tapered reinforced-concrete stack retains service
        # platforms, access rungs and a transparent LED grid above 90 m.
        profile=[(13.0,0),(12.3,22),(10.2,60),(8.8,90),(7.3,140),(6.15,190),(5.45,233),(5.25,240)]
        def radius(y):
            return float(np.interp(y,[h for _,h in profile],[r for r,_ in profile]))
        lowest=min(self.grade(x,z)-self.base for x in (-12,0,12) for z in (-12,0,12))-2.65
        self.conc.add_cylinder(0,min(lowest,-2.65),0,13.6,13.6,max(-lowest,2.65),segments=96,cap_bottom=True)
        self.conc.add_lathe(0,0,profile,96,u_scale=18,v_scale=60,flip_winding=False)
        def ring(mat,y,r,w,h):
            mat.add_lathe(0,0,[(r-w,y),(r,y),(r,y+h),(r-w,y+h)],96,flip_winding=False)
        def point(angle,r,y):return r*cos(angle),y,r*sin(angle)
        # Open dark flue aperture, with top lip and inward-facing lining.
        self.black.add_lathe(0,0,[(5.25,239),(5.27,240),(4.62,240),(4.62,236)],96,flip_winding=False)
        for y in np.arange(3,239,3.7):
            r=radius(y)
            ring(self.steel,y,r+.025,.045,.036)
        for y in (22,90,140,190,233):
            r=radius(y)
            ring(self.steel,y-.36,r+1.45,1.64,.39)
            ring(self.black,y+.72,r+1.47,.075,.075)
            ring(self.black,min(y+1.27,239),r+1.47,.075,.075)
            for t in np.arange(0,2*pi,2*pi/48):
                self.steel.add_tube(point(t,r+1.38,y),point(t,r+1.38,y+1.22),.05,6)
                self.steel.add_tube(point(t,r,y-1.55),point(t,r+1.39,y-.31),.105,6)
                if y==22 or y==233:
                    self.warm.add_box(*point(t,r+.10,y+.16),.24,.14,.37,yaw=t)
                else:
                    self.led.add_box(*point(t,r+.09,y+.12),.28,.16,.36,yaw=t)
        # Thin, separate vertical diode bars on a metal support framework.
        # The light points retain the documented open screen around the stack.
        for row in range(25):
            low=90.6+row*5.67; high=min(low+5.32,232.1)
            if high<=low:continue
            for t in np.arange(0,2*pi,2*pi/64):
                a=point(t,radius(low)+.24,low)
                b=point(t,radius(high)+.24,high)
                self.steel.add_tube(a,b,.056,5)
                for f in (.18,.57):
                    y=low+(high-low)*f
                    self.led.add_box(*point(t,radius(y)+.30,y),.065,1.48,.09,yaw=t)
            ring(self.steel,low,radius(low)+.26,.13,.075)
        # Below 90 m the real illumination is a projected wash. Sparse
        # modeled base-mounted fixtures and maintenance platform lights
        # produce an original static night-light approximation.
        for t in np.arange(0,2*pi,2*pi/24):
            self.black.add_box(*point(t,14,.35),.52,.7,.52,yaw=t)
            self.warm.add_box(*point(t,13.92,.77),.34,.12,.24,yaw=t)
        # Ladder cage and visible service rungs.
        a=pi*.84
        for k in range(208):
            y=1+k*1.12
            r=radius(y)+.36
            self.steel.add_tube(point(a-.036,r,y),point(a+.036,r,y),.045,6)
        for y in np.arange(2,235,4):
            r=radius(y)+.4
            for da in (-.038,.038):
                self.steel.add_tube(point(a+da,r,y),point(a+da,radius(y+4)+.4,y+4),.053,6)
        self.publish()


class Factory(Site):
    def band(self,x1,x2,z1,z2,y,top,window_bays,depth=.28,sides=('north','south','east','west')):
        # The hall walls retreat behind actual steel frames in the horizontal
        # ribbon glazing. Mullions and lintels are separate geometry.
        for side in sides:
            along=side in ('north','south')
            lo,hi=(x1,x2) if along else (z1,z2)
            fixed={'north':z1,'south':z2,'east':x2,'west':x1}[side]
            sign=-1 if side in ('north','west') else 1
            def insert(mat,a,b,y1,y2,d1,d2):
                t,u=sorted((fixed+sign*d1,fixed+sign*d2))
                if along:box(mat,a,b,y1,y2,t,u)
                else:box(mat,t,u,y1,y2,a,b)
            for a,b in zip(np.linspace(lo,hi,window_bays+1)[:-1],np.linspace(lo,hi,window_bays+1)[1:]):
                insert(self.glass,a+.10,b-.10,y+.08,top-.08,-depth-.08,-depth)
                insert(self.silver,a-.06,a+.06,y,top,-depth,.025)
            for h in (y,top):
                insert(self.steel,lo,hi,h-.06,h+.06,-depth,.04)

    def hall(self,x1,x2,z1,z2,h):
        self.foundation(x1,x2,z1,z2)
        # Main original generator hall: low, long grey concrete volume,
        # recessed strip windows and continuous horizontal roof monitor.
        box(self.conc,x1+.34,x2-.34,.04,h-.25,z1+.34,z2-.34)
        for ya,yb in [(0,4.0),(7.0,h-5.1),(h-2.7,h)]:
            box(self.conc,x1,x2,ya,yb,z1,z2)
        for y0,y1 in [(4,7),(h-5.1,h-2.7)]:
            self.band(x1,x2,z1,z2,y0,y1,36,sides=('north','south'))
            self.band(x1,x2,z1,z2,y0,y1,9,sides=('east','west'))
        box(self.steel,x1-.22,x2+.22,h-.14,h+.36,z1-.22,z2+.22)
        for z in (z1+7,z2-8):
            box(self.conc,x1+4,x2-4,h+.36,h+.95,z-2.75,z+2.75)
            box(self.black,x1+4,x2-4,h+.95,h+1.5,z-2.2,z+2.2)
            self.band(x1+4,x2-4,z-2.2,z+2.2,h+.95,h+1.5,32,sides=('north','south'))
            box(self.steel,x1+3.6,x2-3.6,h+1.49,h+1.68,z-2.5,z+2.5)
        for x in np.arange(x1+2,x2-1,3):
            box(self.silver,x-.025,x+.025,h+.37,h+.405,z1+.4,z2-.4)
        for z in (z1-.07,z2+.07):
            box(self.warm,x1,x2,h-.5,h-.37,z-.09,z+.09)
            box(self.warm,x1,x2,3.55,3.67,z-.08,z+.08)
        for x in (x1+.7,x2-.7):
            box(self.warm,x-.07,x+.07,h-.5,h-.37,z1,z2)

    def boiler(self,x,z):
        # The two open steel-framed boiler houses stand behind the generator
        # hall. Five catwalk levels and diagonal bracing preserve open views.
        x1,x2=x-18,x+18;z1,z2=z-13,z+13
        self.foundation(x1,x2,z1,z2)
        box(self.conc,x1+5,x2-5,0,12,z1+3,z2-3)
        for u in np.linspace(x1,x2,5):
            for v in [z1,z2]:
                box(self.steel,u-.52,u+.52,0,44,v-.54,v+.54)
        for v in (z1,z,z2):
            for u in (x1,x2):
                box(self.steel,u-.54,u+.54,0,44,v-.55,v+.55)
        for y in (8.8,16.4,24,31.6,39.2,43):
            for v,sign in [(z1,1),(z2,-1)]:
                box(self.steel,x1,x2,y-.64,y+.23,v-.55,v+.55)
                box(self.silver,x1,x2,y-.04,y+.15,v-2.0,v+2.0)
                self.rail(x1,v+sign*1.96,x2,v+sign*1.96,y+.15)
                box(self.warm,x1,x2,y+.07,y+.18,v-.59,v-.48)
                for a,b in zip(np.linspace(x1,x2,5)[:-1],np.linspace(x1,x2,5)[1:]):
                    if y<=39:
                        self.steel.add_tube((a,y+.25,v),(b,y+7.1,v),.18,6)
            for u in (x1,x2):
                box(self.steel,u-.56,u+.56,y-.64,y+.23,z1,z2)
                box(self.silver,u-1.8,u+1.8,y-.04,y+.15,z1,z2)
                self.rail(u,z1,u,z2,y+.15)
                box(self.warm,u-.61,u-.49,y+.07,y+.18,z1,z2)
        # Boiler body and bent steel flues visible above open frame.
        for p in (-7.8,0,7.8):
            self.silver.add_cylinder(x+p,12,z,3.3,3.3,22,32)
            self.silver.add_polyline_tube([(x+p,34,z),(x+p,40,z-3),(x+p,46,z-9),(x+p,47,z-14)],2.1,24)
            self.steel.add_cylinder(x+p,32,z,3.5,3.5,.44,32)
        box(self.silver,x1-1.8,x2+1.8,44,44.4,z1-1.8,z2+1.8)
        for u in np.arange(x1-1,x2+1,1.5):
            box(self.steel,u-.035,u+.035,44.41,44.49,z1-1.7,z2+1.7)
        for v in (z1-1.9,z2+1.9):
            box(self.warm,x1-1.8,x2+1.8,44.14,44.25,v-.07,v+.07)

    def build(self):
        self.base=round(max(self.grade(x,z) for x in (-50,0,50) for z in (-13,13)),2)
        self.hall(-52,89,-17,5,22)
        for x,z in [(-3,49),(47,28)]:
            self.boiler(x,z)
        for x1,x2,z1,z2 in [(-20,14,5,36),(31,63,5,15)]:
            self.foundation(x1,x2,z1,z2)
            box(self.conc,x1,x2,0,13,z1,z2)
            box(self.steel,x1-.18,x2+.18,13,13.2,z1-.18,z2+.18)
        # The older OSM outslag footprint encompasses the northeastern
        # chimney node. Retain the auxiliary plant volume as segmented
        # low halls with a clear central stack aperture, not overlapping
        # the independently modeled tapered stack.
        for x1,x2,z1,z2 in [(-16.7,19,73.4,140.2),(55.5,90.3,73.4,140.2),
                            (19,55.5,73.4,82),(19,55.5,118,140.2)]:
            h0=self.grade((x1+x2)/2,(z1+z2)/2)-self.base
            self.foundation(x1,x2,z1,z2,h0)
            box(self.conc,x1,x2,h0,h0+9.5,z1,z2)
            box(self.steel,x1-.10,x2+.10,h0+9.5,h0+9.8,z1-.10,z2+.10)
            for x in np.arange(x1+2,x2-1,2.4):
                box(self.silver,x-.026,x+.026,h0+9.80,h0+9.86,z1+.15,z2-.15)
        # Roofed elevated conveyor and service corridor run from the steel
        # frame down to the lower transfer house, as seen in elevated photos.
        for x,offset in [(-3,20),(47,0)]:
            pts=[(x,23,42+offset),(x,19,49+offset),(x,10,69+offset)]
            self.steel.add_polyline_tube(pts,1.35,8)
            for sign in (-1,1):
                off=sign*1.52
                self.warm.add_polyline_tube([(p[0]+off,p[1]+.9,p[2]) for p in pts],.07,6)
            for z in np.arange(44,70,2):
                y=23-(z-42)*13/27
                box(self.steel,x-1.6,x+1.6,y-1.1,y-.7,z+offset-.45,z+offset+.45)
            self.foundation(x-5.5,x+5.5,64+offset,77+offset,-.15)
            box(self.conc,x-5.5,x+5.5,-.15,9,64+offset,77+offset)
            box(self.steel,x-5.8,x+5.8,9,9.32,63.7+offset,77.3+offset)
        # Piping, air intake screens, vents and roof maintenance walkways.
        for x in np.arange(-50,88,5.0):
            box(self.steel,x-.19,x+.19,22.4,23.0,-9,-7.9)
            self.silver.add_cylinder(x,22.35,4,.48,.48,.9,16)
            self.silver.add_cylinder(x,23.20,4,.65,.65,.12,16)
        self.publish()


class Museum(Site):
    def panels(self,x1,x2,z1,z2,y0,y1,wall='solid',step=.72):
        # Red horizontal terracotta masonry bands. Actual slit bays are
        # recessed into a glazed back wall, with projecting layered piers.
        for side in ('north','south','east','west'):
            along=side in ('north','south')
            lo,hi=(x1,x2) if along else (z1,z2)
            fixed={'north':z1,'south':z2,'east':x2,'west':x1}[side]
            sign=-1 if side in ('north','west') else 1
            def surface(mat,a,b,loy,hiy,front,back):
                d1,d2=sorted((fixed+front*sign,fixed+back*sign))
                if along:box(mat,a,b,loy,hiy,d1,d2)
                else:box(mat,d1,d2,loy,hiy,a,b)
            # Panel courses are visually separated by tiny mortar recesses.
            rows=max(1,round((y1-y0)/step)); columns=max(1,round((hi-lo)/1.7))
            if wall=='solid':
                ys=np.linspace(y0,y1,rows+1);xs=np.linspace(lo,hi,columns+1)
                for j,(a,b) in enumerate(zip(ys,ys[1:])):
                    for u,v in zip(xs,xs[1:]):
                        surface(self.brick,u+.009,v-.009,a+.012,b-.012,-.065,.02)
            else:
                surface(self.brick,lo,hi,y0,y0+1.2,-.05,.07)
                surface(self.brick,lo,hi,y1-1.42,y1,-.05,.07)
                bays=max(2,round((hi-lo)/2.55))
                xs=np.linspace(lo,hi,bays+1)
                for a,b in zip(xs,xs[1:]):
                    surface(self.glass,a+.35,b-.35,y0+1.15,y1-1.40,-.31,-.21)
                    surface(self.brick,a-.38,a+.38,y0+1.15,y1-1.40,-.23,.10)
                    for h in np.arange(y0+2,y1-1.5,.18):
                        if 2.0<=h-y0<2.74 or 4.0<=h-y0<4.74:
                            surface(self.brick_edge,a-.42,a+.42,h,h+.056,.09,.17)
                surface(self.brick,hi-.38,hi+.04,y0+1.15,y1-1.40,-.23,.10)

    def wing(self,x1,x2,z1,z2,h):
        self.foundation(x1,x2,z1,z2,0)
        box(self.stone,x1,x2,-.04,.72,z1,z2)
        # The masonry backs are 0.3 m inward to give a true recessed slit.
        box(self.brick,x1+.40,x2-.40,.72,h,z1+.40,z2-.40)
        self.panels(x1,x2,z1,z2,.72,h,'slits')
        box(self.black,x1-.15,x2+.15,h-.12,h+.18,z1-.15,z2+.15)
        box(self.conc,x1+.30,x2-.30,h+.18,h+.25,z1+.30,z2-.30)
        for x in np.arange(x1+2,x2-1,4.2):
            box(self.steel,x-.023,x+.023,h+.25,h+.282,z1+.35,z2-.35)

    def build(self):
        # Central atrium and offset low galleries occupy the cross-shaped
        # mapped plan. A terracotta tower dominates the photographed entrance.
        self.base=round(max(self.grade(x,z) for x in (-24,0,24) for z in (-10,10)),2)
        self.wing(-38,-12,-12,12,6.5)
        self.wing(-13,35,-13,9,6.5)
        self.wing(-10,18,9,26,6.7)
        self.wing(-9,7,-29,-13,6.6)
        self.foundation(-12,14,-15,11)
        box(self.brick_edge,-12,14,0,18,-15,11)
        self.panels(-12,14,-15,11,6.5,18,'solid',.38)
        box(self.black,-12.23,14.23,17.88,18.28,-15.23,11.23)
        box(self.conc,-11.7,13.7,18.28,18.36,-14.7,10.7)
        # Interior school photographs reveal an atrium skylight. Exterior
        # skylight configuration is an estimated unobtrusive roof projection.
        box(self.steel,-6.5,7.0,18.36,18.64,-8.8,4.7)
        box(self.glass,-6.25,6.75,18.64,19.0,-8.55,4.45)
        for x in np.arange(-6.4,7.0,1.15):
            box(self.silver,x-.045,x+.045,18.98,19.07,-8.65,4.55)
        for z in np.arange(-8.6,4.7,1.15):
            box(self.silver,-6.4,6.9,18.98,19.07,z-.045,z+.045)
        # The photographic front has a broad, recessed glazed entrance,
        # under a deep lintel, at the east end of the low gallery.
        x1,x2,z1,z2=35.02,40.5,-9.5,6.5
        self.foundation(x1,x2,z1,z2)
        box(self.brick_edge,x1,x2,4.95,6.52,z1,z2)
        for z in (z1,z2-1.4):
            box(self.brick,x1,x2,.58,5.0,z,z+1.4)
        box(self.glass,x1+.10,x1+.22,.7,4.75,z1+1.5,z2-1.5)
        for z in np.linspace(z1+1.5,z2-1.5,10):
            box(self.black,x1+.23,x1+.35,.7,4.75,z-.052,z+.052)
        for h in (.73,3.8,4.75):
            box(self.silver,x1+.23,x1+.36,h-.05,h+.05,z1+1.4,z2-1.4)
        for i in range(5):
            box(self.stone,x2-(i+1)*.58,x2-i*.58,0,.15*(i+1),z1-.7,z2+.7)
        for z in np.linspace(z1+1.7,z2-1.7,6):
            self.warm.add_cylinder(37.6,4.86,z,.18,.18,.08,14)
            box(self.warm,37.48,37.74,4.79,4.84,z-.11,z+.11)
        box(self.black,x1-.12,x2+.12,6.52,6.73,z1-.12,z2+.12)
        self.publish()


def main():
    data=json.loads(REGISTRY.read_text())
    raster=RasterGrid(json.loads(GROUND.read_text()))
    for item in data['landmarks']:
        if item['id'].startswith('power-chimney'):
            Chimney(item,raster).build()
        elif item['id']=='former-power-station':
            Factory(item,raster).build()
        elif item['id']=='chongqing-museum-contemporary-art':
            Museum(item,raster).build()
    REGISTRY.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
