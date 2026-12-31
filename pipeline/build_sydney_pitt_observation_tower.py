#!/usr/bin/env python3
"""Sydney Tower independent communications/observation structure (not a building).

Official operator 309m, shaft 6.7m, turret 31m, 56 cables and 420 windows.
Exact WGS84 axis from the mapped turret. Geometry independent of the Westfield parent.
"""
from pathlib import Path
import json,math
import numpy as np
from shapely.geometry import shape
from build_region import RasterGrid
import build_sf_civic_plaza_landmarks as kit
from gltf_util import REPO_ROOT,write_glb
from build_sydney_town_hall_towers import mesh
ROOT=REPO_ROOT;RAW=ROOT/'raw-sources/sydney/pitt-street-sydney-tower';OUT=ROOT/'oceania/australia/new-south-wales/sydney/pitt-street-sydney-tower';KING=ROOT/'raw-sources/sydney/king-street-north'
IDS=['way/197801072','way/197801074','way/273960049']

def main():
    f={v['properties']['uid']:v for v in json.loads((KING/'osm/building-parts.geojson').read_text())['features']}
    axis=shape(f[IDS[0]]['geometry']).centroid;lon,lat=axis.x,axis.y
    feature={'type':'Feature','properties':{'centroidLon':lon,'centroidLat':lat},'geometry':f[IDS[0]]['geometry']}
    kit.YAW=0;kit.COS=1;kit.SIN=0;m=kit.Model(feature,'Sydney Tower')
    m.shaft=mesh('mat_metal_anodized_silver',(.25,.23,.19),metal=.33)
    m.gold=mesh('mat_metal_champagne_bronze',(.91,.69,.25),metal=.46)
    m.cable=mesh('mat_metal_anodized_silver',(.76,.72,.59),metal=.42)
    m.glass=mesh('mat_glass_clear_structural',(.15,.21,.23),metal=.16)
    m.lit=mesh('mat_glass_clear_structural',(.30,.27,.18),(.15,.10,.04),metal=.12)
    m.dark=mesh('mat_metal_anodized_silver',(.12,.13,.12),metal=.32)
    m.white=mesh('mat_metal_anodized_silver',(.89,.86,.72),metal=.42)
    m.led=mesh('mat_led_accent_secondary',(1,.82,.4),(1,.65,.18))
    m.signal=mesh('mat_led_accent_primary',(1,.35,.2),(1,.12,.04))
    # Foundation passes through the independently modeled Westfield lower building.
    m.cylinder(m.shaft,0,-3.2,0,3.35,3.35,242.5,56)
    for i in range(18):
        a=i*2*math.pi/18;x=3.36*math.cos(a);z=3.36*math.sin(a)
        m.tube(m.dark,(x,45,z),(x,240,z),.10,5)
    def polar(r,y,a):return (r*math.cos(a),y,r*math.sin(a))
    # 56 continuous visual stay lines: lower fan to collar, then opposed
    # asymptotically waisted hyperboloid of straight cables supporting turret.
    for i in range(56):
        a=i*2*math.pi/56;b=a+((1 if i%2 else -1)*math.radians(124))
        m.tube(m.cable,polar(25.2,47,a),polar(10.1,131,a),.075,6)
        m.tube(m.cable,polar(10.1,131,a),polar(12.0,239,b),.075,6)
    m.ring(m.gold,0,0,[(3.36,129),(10.2,130.5),(10.2,131.7),(3.36,133.3)],segments=112)
    m.ring(m.gold,0,0,[(3.44,178.8),(5.75,180),(5.85,181.1),(3.44,182.1)],segments=84)
    # Lower dark conical soffit and gold outer ring surrounding four occupied stories.
    m.ring(m.dark,0,0,[(3.35,237),(7.0,239),(12.8,242),(15.1,246)],segments=105)
    for i in range(28):
        a=i*2*math.pi/28;m.tube(m.cable,polar(4.2,237.5,a),polar(14.8,245.9,a),.22,6)
    # Four bands of exactly 105 window openings embody the operator's 420 window total.
    for k in range(4):
        lo=246+k*5.45;hi=lo+5.45;r=15.5 if k<3 else 14.9
        m.ring(m.gold,0,0,[(r-.35,lo),(r,lo+.18),(r,lo+1.28)],segments=105)
        m.ring(m.gold,0,0,[(r,hi-.74),(r,hi-.08),(r-.28,hi)],segments=105)
        for i in range(105):
            a=(i+.08)*2*math.pi/105;b=(i+.91)*2*math.pi/105
            def quad(mat,r0,a0,a1,y0,y1):
                m.quad(mat,polar(r0,y0,a0),polar(r0,y1,a0),polar(r0,y1,a1),polar(r0,y0,a1))
            quad(m.lit if (k*13+i*7)%19<4 else m.glass,r-.13,a,b,lo+1.28,hi-.74)
            quad(m.gold,r,(i-.09)*2*math.pi/105,a,lo+1.28,hi-.74)
            if i%7==0:quad(m.gold,r+.06,b,(i+1.08)*2*math.pi/105,lo+1.28,hi-.74)
        if k%2==0:m.ring(m.led,0,0,[(r+.03,lo+.12),(r+.03,lo+.19)],segments=105)
    m.ring(m.gold,0,0,[(14.9,267.8),(13.2,269.3),(10.2,270.6),(7.9,270.9)],segments=105)
    m.cylinder(m.gold,0,270.9,0,8.0,8.0,5.7,72)
    m.ring(m.signal,0,0,[(8.04,272.6),(8.04,272.81)],segments=72)
    m.ring(m.gold,0,0,[(8,276.6),(8,277.0),(6.4,278.3),(6.0,279.8),(4.6,280.7),(3.0,281.7)],segments=72)
    m.cylinder(m.white,0,281.7,0,1.42,1.1,6.3,28)
    m.cylinder(m.white,0,288,0,.85,.25,18.5,24)
    m.cylinder(m.white,0,306.5,0,.22,.08,2.5,12)
    for i in range(4):
        a=i*math.pi/2;m.tube(m.white,polar(.18,299.8,a),polar(1.2,303.9,a),.067,6)
    slots=[m.shaft,m.gold,m.cable,m.glass,m.lit,m.dark,m.white,m.led,m.signal]
    stats=write_glb(OUT/'landmarks/sydney-tower.glb',slots,'Sydney Tower — 309m independent structure')
    g=RasterGrid(json.loads((RAW/'raster/ground.json').read_text()));base=round(g.sample(lon,lat),3)
    detail={'lon':lon,'lat':lat,'baseAltM':base,'parentUid':'way/214485654','componentIds':IDS,'heightM':309,'shaftDiameterM':6.7,'turretDiameterM':31,'cables':56,'turretWindows':420,'stats':stats}
    (RAW/'sydney-tower-details.json').write_text(json.dumps(detail,indent=2)+'\n');print(detail)
if __name__=='__main__':main()
