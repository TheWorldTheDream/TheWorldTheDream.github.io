#!/usr/bin/env python3
"""Two neighbouring, non-overlapping Sydney Financial District blocks.
Run from the repository root after restoring the shared survey extracts.
"""
import argparse
import hashlib
import math
from pathlib import Path

import numpy as np
import shapely as sh

from build_sydney_millers_point_grosvenor import (
    Tower, MeshBuilder, LocalENU, RasterGrid, band, beam, edges, facade, garden,
    inset, ledge, load, lobby, normal, oriented, pier, roof, save, service,
    solid, trim, unit, wall, xyz, compile_region, source, LIC, CREDIT,
)

WEST="west-wynyard"
SOUTH="sussex-kent-towers"
NAMES={31:("westpac-place","西太平洋银行广场",169),109:("awa-building","澳大利亚无线电大厦",97),
       125:("321-kent-street","肯特街321号",251),0:("transport-house","交通大厦",102),
       70:("one-market-street","市场街1号",126),82:("darling-park-one","达令公园一号楼",238),
       83:("darling-park-two","达令公园二号楼",280),118:("meriton-suites-sussex","苏塞克斯街美利通酒店",69)}
TRANSPORT=dict(name="Transport House",uid="way/85690918",rank=0,referenceFloors=12,heightM=54.,parts=[],
               heightUrl="https://www.skyscrapercenter.com/building/transport-house/28470")


def prepare(raw,out,rows,data,grid):
    slug=raw.name
    ref=out/"building/references"
    info=load(raw/"osm/inventory.json")
    assert info["counts"]["building"]==(61 if slug==WEST else 35)
    assert hashlib.sha256((raw/"osm"/(slug+".zip")).read_bytes()).hexdigest()==info["sha256"]
    rs=load(raw.parent/"planning/raster-summary-extensions.json")
    save(ref/"footprint-inventory.json",dict(info,raster=rs["regions"][slug],rasterMethod=rs["method"]))
    save(ref/"tower-inventory.json",load(raw/"osm/tall.json"))
    save(ref/"building-parts.geojson",load(raw/"osm/building-parts.geojson"))
    credit=[dict(name="© OpenStreetMap contributors via BBBike Sydney",license="ODbL-1.0",
                 url="https://www.openstreetmap.org/copyright",notes="Frozen extract digests in building/references/footprint-inventory.json."),
            *rs["sourceCredits"][:2],dict(name=CREDIT,license="CC-BY-4.0",url="https://creativecommons.org/licenses/by/4.0/",
                    notes="Original geometric reconstruction. Architectural reference images belong to their credited photographers.")]
    w,s,e,n=grid.bounds
    def route(name,a,b,pitch,h=None):
        angle=math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1]))%360
        def y(p):
            return h if h else round(grid.sample(*p)+.38,3)
        return dict(name=name,lon=a[0],lat=a[1],altM=y(a),endLon=b[0],endLat=b[1],endAltM=y(b),
                    headingDeg=round(angle,2),pitchDeg=pitch)
    if slug==WEST:
        title,en="温亚德西区","West Wynyard"
        desc="从无线电塔的钢格架到西太平洋银行的天气灯塔，漫步约克街与肯特街之间。"
        spawn=dict(overview=dict(name="从约克街以东眺望无线电塔",lon=151.2098,lat=-33.86648,altM=231,
                                headingDeg=272,pitchDeg=-15.5,distanceM=492),
            walk=route("巴拉克街",(151.205901,-33.867692),(151.205173,-33.867719),19),
            drive=route("肯特街",(151.204459,-33.867728),(151.204356,-33.866756),9),
            drone=route("向北飞越肯特街",(151.20446,-33.867757),(151.204229,-33.86564),-9,89))
    else:
        title,en="苏塞克斯街与肯特街","Sussex and Kent Streets"
        desc="两座三角形平面的达令公园大厦和市场街1号的尖斜玻璃幕墙沿坡地展开。"
        spawn=dict(overview=dict(name="从东南眺望苏塞克斯街四座高楼",lon=151.20605,lat=-33.87588,altM=201,
                                headingDeg=338,pitchDeg=-15,distanceM=442),
            walk=route("德鲁伊特街",(151.20481,-33.872855),(151.204134,-33.873034),21),
            drive=route("苏塞克斯街",(151.204235,-33.87412),(151.204122,-33.87308),9),
            drone=route("从市场街飞向达令公园",(151.203885,-33.87099),(151.204036,-33.872284),-7,91))
    save(out/"manifest.json",dict(schemaVersion="theworld.region/v1",id=str(out),adcode="17200",
        name="悉尼 · "+title,nameEn="Sydney · "+en,description=desc,
        coordinateSystem=rs["coordinateSystem"],origin=dict(lon=(w+e)/2,lat=(s+n)/2,altM=0),bounds=grid.bounds,
        license=LIC,attribution=credit,waterLevelM=.03,minimumBuildingAreaM2=.1,
        spawnPoints=spawn,cbdBoxes=[grid.bounds],scenicBoxes=[],lighting=dict(glassGain=.14,facadeGain=.67,roadGain=.25)))
    registry=[]
    overrides,photos,views={},{},{}
    for t in rows:
        rank=t["rank"]
        name,zh,yaw=NAMES[rank]
        rec=load(out/"building"/(name+".json"))["architecturalAudit"]
        assert t["heightM"]==rec["architecturalHeightM"] and t["uid"]==rec["sourceFootprint"]
        p=data[t["uid"]]["properties"]
        x,y=p["centroidLon"],p["centroidLat"]
        enu=LocalENU(x,y)
        extent=max(math.hypot(*enu.to_xz(*a)) for key in (t["uid"],*t["parts"])
                   for a in data[key]["geometry"]["coordinates"][0])
        entry=dict(id=name,name=zh,nameEn=t["name"],category="tower" if rank else "civic",file="landmarks/"+name+".glb",
            lon=x,lat=y,baseAltM=round(grid.sample(x,y),3),yawDeg=0,scale=1.,cutoutRadiusM=0,
            replacesOsmIds=[int(t["uid"][4:])],heightM=t["heightM"],extentRadiusM=math.ceil(extent+7),
            focusYawDeg=yaw,focusDistanceM=round(t["heightM"]*2.61),focusPitchDeg=18,
            description=f"{zh}，建筑高度 {t['heightM']:g} 米。",descriptionEn=rec["structuralSystem"],
            author=CREDIT,generator="pipeline/build_sydney_wynyard_sussex.py",license="CC-BY-4.0")
        if rank:
            entry["tallBuildingRank"]=rank
        if t["parts"]:
            entry["towerPartId"]=t["parts"][0]
        registry.append(entry)
        views[name]=[]
        for j,photo in enumerate(rec["photoReferences"]):
            key=name+"-"+str(j+1)
            photos[key]=photo
            views[name].append(key)
        overrides[t["uid"][4:]]=dict(reference=views[name][0],heightM=t["heightM"],heightSource=t["heightUrl"],
            archetype="modern_curtain_tower" if rank not in [109,0] else "academic_campus",
            facadeMaterial="mat_glass_curtain_sky" if rank in [31,125,70] else "mat_facade_office_stone",
            roofMaterial="mat_concrete_architectural",roofShape="flat")
    save(out/"landmarks/registry.json",dict(schemaVersion="theworld.landmarks/v1",regionId=str(out),landmarks=registry,
                                           attribution=[credit[0],credit[-1]]))
    save(ref/"reviewed.json",dict(photos=photos,landmarkViews=views,overrides=overrides,
        financialGlass="mat_glass_curtain_charcoal",usage="Architectural evidence only. No photographic textures. No inferred drone heights."))


def westpac(m):
    """Three adjacent volumes, the low podium and barometer base are
    independently mapped parts. Keep the west wing as the sole registry pivot.
    """
    east,podium,core,beacon,screen=m.parts
    lobby(m,podium,7.06,m.dark)
    facade(m,podium,7.,18.4,3,3.35,.31,.47,m.silver,.68,"grid")
    ledge(m,podium,18.4)
    for j,(g,top,stories) in enumerate([(m.poly,87.,16),(core,128.4,27),(east,144.83,29)]):
        g=g.simplify(.13)
        facade(m,g,18.26,top,stories,2.62,.09,.23,m.dark,.32,"grid")
        for a,b in edges(g):
            length=np.linalg.norm(b-a)
            if length<5:
                continue
            n,t=normal(a,b),unit(b-a)
            pier(m.white,a+n*.3,(top+19.8)/2,top-14.11,.38,.78,t)
            for k in range(1,stories+1,1 if j==1 else 4 if j==2 else 2):
                y=18.26+(top-18.26)*k/stories
                band(m.white,a+n*.51,b+n*.51,y,.39 if j==1 else .24,1.05)
                band(m.dark,a+n*.71,b+n*.71,y-.29,.18,1.39)
                if k%8==1:
                    band(m.led,a+n*.97,b+n*.97,y+.11,.065,.28)
            if j==2 and length<24:
                # Bright red letter on the two main end blades.
                c=(a+b)/2+n*.36
                for k in range(4):
                    p,q=c+t*(k-2)*1.9,c+t*(k-1)*1.9
                    beam(m.red,xyz(p,143.2 if k%2==0 else 140.42),xyz(q,140.42 if k%2==0 else 143.2),1.21)
        service(m,g,top+.04,1.82)
    # The visible portion is a stylised fixed state of a weather display.
    solid(m.silver,m.stone,screen,128.3,144.96)
    solid(m.blue,m.silver,beacon,128.3,165.82)
    for a,b in edges(beacon):
        n,t=normal(a,b),unit(b-a)
        for j in range(17):
            p=a+(b-a)*j/17+n*.16
            pier(m.white,p,147.05,37.78,.146,.34,t)
        for i in range(20):
            band(m.led if i%4 else m.warm,a+n*.36,b+n*.36,146.3+i*.961,.21,.15)
    trim(m.silver,beacon,165.79,.42,.58)


def awa(m):
    """Art Deco masonry, AWA medallions and a flared radio mast."""
    g=m.poly
    brick=MeshBuilder("mat_concrete_architectural",base_color=(.58,.35,.24,1),normal_scale=.49)
    m.brick=brick
    lobby(m,g,6.39,m.timber)
    facade(m,g,6.33,49.92,11,2.15,.59,1.64,brick,.76,"grid")
    c=np.array(g.centroid.coords[0])
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        z=(a+b)/2+n*.21
        for position in (-6.1,-3.52,-1.59,1.59,3.52,6.1):
            pier(brick,z+t*position,29.41,46.3,.37,.89,t)
        for y in np.arange(6.1,49.9,.61):
            band(brick,z-t*3.76+n*.03,z+t*3.76+n*.03,y,.049,.16)
        for j in [0,1]:
            band(brick,a+n*.19,b+n*.19,49.91+j*.49,.26,.64)
    for y0,y1,f in [(49.88,54.56,.86),(54.49,59.14,.79),(59.09,64.55,.66)]:
        h=inset(g,f)
        solid(brick,brick,h,y0,y1)
        trim(m.timber,h,y1-.12,.33,.48)
        for a,b in edges(h):
            n,u=normal(a,b),unit(b-a)
            for sign in [-1,1]:
                pier(brick,(a+b)/2+sign*(b-a)*.44+n*.24,(y0+y1)/2,y1-y0+.67,.51,.67,u)
    for a,b in edges(inset(g,.66)):
        u,n=unit(b-a),normal(a,b)
        p=(a+b)/2+.31*n
        def mark(x,y):
            return xyz(p+x*u,61.65+y)
        for k in range(36):
            angle=2*math.pi*k/36
            end=angle+math.pi/18
            m.warm.add_tube(mark(2.38*math.cos(angle),2.38*math.sin(angle)),
                            mark(2.38*math.cos(end),2.38*math.sin(end)),.115,7)
        for x in (-1.31,1.31):
            for sign in (-1,1):
                beam(m.white,mark(x+sign*.46,-.98),mark(x,1.1),.13)
            beam(m.white,mark(x-.22,-.21),mark(x+.22,-.21),.13)
        for k in range(4):
            beam(m.white,mark((k-2)*.42,1 if k%2==0 else -1),mark((k-1)*.42,-1 if k%2==0 else 1),.12)
    # 48 m open lattice. Historical viewing deck at 97 m above the street.
    a,b=max(edges(g),key=lambda pair:pair[1][0]-pair[0][0])
    u=unit(b-a)
    v=np.array([-u[1],u[0]])
    def pos(x,z,y):
        t=max(0,(y-64.5)/46.6)
        b=1.32+4.59*(1-t)**2.2
        return xyz(c+b*(x*u+z*v),y)
    stages=np.r_[np.linspace(64.53,97.,15),np.linspace(98.6,108.,7)]
    for k in range(4):
        a,b=[(1,1),(1,-1),(-1,-1),(-1,1),(1,1)][k:k+2]
        def pt(t,y):
            return pos((1-t)*a[0]+t*b[0],(1-t)*a[1]+t*b[1],y)
        for z0,z1 in zip(stages,stages[1:]):
            beam(m.white,pt(0,z0),pt(0,z1),.226)
            for t in [0,.5]:
                for y0,y1 in [(z0,z1),(z1,z0)]:
                    m.white.add_tube(pt(t,y0),pt(t+.5,y1),.058,6)
            m.white.add_tube(pt(.5,z0),pt(.5,z1),.073,6)
            m.white.add_tube(pt(0,z1),pt(1,z1),.073,6)
            m.led.add_tube(pt(.015,z0),pt(.015,z1),.057,6)
        rim=[c+3.61*(q[0]*u+q[1]*v) for q in (a,b)]
        beam(m.white,pt(0,94.45),xyz(rim[0],96.98),.14)
        band(m.white,*rim,97,.18,.16)
        band(m.white,*rim,98.09,.079,.12)
        band(m.led,*rim,96.91,.063,.165)
        for i in range(12):
            p=rim[0]+i*(rim[1]-rim[0])/12
            m.silver.add_cylinder(*xyz(p,97),.053,.053,1.11,6)
    m.silver.add_box(*xyz(c,96.91),7.3,.21,7.3,math.atan2(u[1],u[0]),cap_bottom=True)
    m.silver.add_cylinder(*xyz(c,107.65),1.28,.89,2.87,10)
    m.led.add_cylinder(*xyz(c,110.42),.86,.64,.63,10)
    m.dark.add_cylinder(*xyz(c,111.),.128,.069,1.3,8)
    m.red.add_cylinder(*xyz(c,112.28),.14,.145,.22,8)


def kent(m):
    g=m.poly.simplify(.21)
    lobby(m,g,8.24,m.dark)
    # The two glazed arcs share a recessed centre bay and a curved
    # penthouse. Densify the mapped west chord into two curved lobes.
    pts=[]
    for j,(a,b) in enumerate(edges(g)):
        if j!=0:
            pts.append(a)
            continue
        n=normal(a,b)
        for center in [0,.54]:
            for t in np.linspace(0,1,13):
                s=center+t*.46
                pts.append(a+(b-a)*s+n*(1.16*math.sin(math.pi*t)))
            if not center:
                pts.append(a+(b-a)*.46-n*1.22)
                pts.append(a+(b-a)*.54-n*1.22)
    tower=sh.Polygon(pts)
    facade(m,tower,8.21,96.67,22,1.84,.086,.11,m.dark,.23,"grid")
    head=inset(tower,.86)
    facade(m,head,96.62,102.8,1,1.41,.113,.31,m.frost,.29,"grid")
    trim(m.silver,head,102.84,.32,.45)
    for j,(a,b) in enumerate(edges(head)):
        if j>24:
            continue
        n=normal(a,b)
        if j in range(4,20):
            band(m.led,a+n*.46,b+n*.46,100.27,.44,.1)
            pier(m.led,a+n*.44,100.19,1.36,.082,.13,unit(b-a))
    # Bright vertical fins separate the return bays. Fine horizontal
    # silver caps follow only every third floor on the blue drum.
    for a,b in edges(tower):
        n=normal(a,b)
        if np.linalg.norm(b-a)>5:
            pier(m.silver,a+n*.17,52.42,88.33,.115,.32,unit(b-a))
        for j in range(7):
            band(m.silver,a+n*.14,b+n*.14,12.4+j*12.07,.079,.22)


def transport(m):
    g=m.poly.simplify(.4)
    tile=MeshBuilder("mat_concrete_architectural",base_color=(.31,.61,.42,1),normal_scale=.114)
    m.tile=tile
    lobby(m,g,6.37,m.timber)
    facade(m,g,6.31,45.97,10,1.96,.205,1.45,tile,.63,"grid")
    for a,b in edges(g):
        u,n=unit(b-a),normal(a,b)
        length=np.linalg.norm(b-a)
        if length<13:
            continue
        for j in range(10):
            y=6.34+j*3.966
            for h in [.14,.41,.69,1.02,1.4]:
                band(tile,a+n*.43,b+n*.43,y+h,.113,.24)
            band(m.dark,a+n*.262,b+n*.262,y+2.66,.078,.088)
        if n[0]>.82:
            # The higher York Street bay sits on the north end, with
            # independently raised green fins and a secondary entrance.
            c=a+(b-a)*.8
            band(tile,c-u*6.63,c+u*6.63,49.21,7.76,6.1)
            for j in [-6.1,-4.26,-1.6,1.6,4.26,6.1]:
                pier(tile,c+j*u+n*.66,30.22,47.56,.57,1.21,u)
                pier(m.led,c+j*u+n*1.29,49.77,5.42,.081,.073,u)
            for j in range(3):
                band(m.dark,c-u*3.35+n*3.16,c+u*3.35+n*3.16,47.2+1.45*j,.93,.15)
            for j in [0,.21,.39,.61,.83,.91]:
                p=a+(b-a)*j
                pier(m.timber,p+n*.59,2.43,7.31,.72,.98,u)
                for k in [-1,1]:
                    pier(m.gold,p+.19*k*u+n*1.08,2.65,6.16,.075,.045,u)
            # Recessed brass storefronts and a stepped Art Deco canopy.
            for z in [c,a+(b-a)*.37]:
                for j in range(9):
                    p=z+u*(j-4)*.78+n*.62
                    pier(m.gold,p,2.45,3.99,.081,.14,u)
                    if j in (1,3,5,7):
                        for sign in [-1,1]:
                            q=p+sign*u*.56+n*.125
                            pier(m.timber,q,1.76,.97,.065,.14,u)
                for j in range(18):
                    q=z+u*(j-8.5)*.39+n*1.17
                    band(m.timber,q-n*1.41,q+n*1.66,4.22,.137,.094)
                    if j%3==0:
                        m.warm.add_cylinder(*xyz(q,4.04),.127,.162,.12,10)
                for off in range(3):
                    band(m.gold,z-4*u+n*1.3,z+4*u+n*1.3,4.38+.128*off,.086,3.05+.127*off)
                band(m.warm,z-4*u+n*2.89,z+4*u+n*2.89,4.33,.092,.13)
        if length>48:
            for z in np.arange(.34,length,1.2):
                q=a+z*u+n*.448
                for j in range(10):
                    pier(tile,q,7.05+j*3.966,1.34,.024,.061,u)
    trim(tile,g,45.96,.36,.75)
    solid(tile,m.stone,inset(g,.72),45.85,49.13)
    service(m,g,49.1,2.92,1.43)


def market(m):
    main=m.poly.simplify(.18)
    lobby(m,main,6.81,m.stone)
    facade(m,main,6.79,15.84,3,4.13,.71,.68,m.stone,.69,"grid")
    for a,b in edges(main):
        u,n=unit(b-a),normal(a,b)
        ln=np.linalg.norm(b-a)
        if ln<5.:
            continue
        for t in np.linspace(0,ln,max(2,round(ln/4.13)+1)):
            pier(m.timber,a+u*t+n*.48,11.37,8.77,.17,.31,u)
        for y in [7.31,10.34,13.31,15.58]:
            band(m.timber,a+n*.45,b+n*.45,y,.21,.29)
    # Two actual triangles meet along the diagonal of the mapped parent.
    southwest=m.parts[0].simplify(.56)
    northeast=m.parts[-3].simplify(.52)
    for j,(g,h,floors) in enumerate([(southwest,121.3,28),(northeast,114.61,26)]):
        facade(m,g,15.79,h,floors,1.64,.113,.41,m.frost,.37,"grid")
        for a,b in edges(g):
            t,n=unit(b-a),normal(a,b)
            length=np.linalg.norm(b-a)
            if length<1.4:
                continue
            for k in range(floors):
                y=15.79+(h-15.79)*k/floors
                band(m.white,a+n*.27,b+n*.27,y+.36,.72 if j==1 else .37,.37)
            # A sloping glazed crest meets the narrow corner blade. Both
            # ends have recessed black bands with a perimeter metal frame.
            def peak(p):
                return min(131.97,h+1.5+(9.3 if not j else 5.42)*np.clip((21.-p[0])/42,0,1))
            p,q=xyz(a,peak(a)),xyz(b,peak(b))
            oriented(m.glass,[xyz(a,h-.01),xyz(b,h-.01),q,p],xyz(n,0))
            for u in np.arange(.12,length,1.41):
                pt=a+t*u+n*.12
                pier(m.silver,pt,(h+peak(pt))/2,peak(pt)-h,.089,.17,t)
            m.silver.add_tube(p,q,.12,7)
            m.led.add_tube(xyz(a+n*.15,peak(a)-.18),xyz(b+n*.15,peak(b)-.18),.063,6)
            if length>8.31:
                band(m.dark,a+t*.59+n*.12,b-t*.59+n*.12,h+.75,.82,.34)
            c=np.array(g.centroid.coords[0])
            oriented(m.silver,[p,q,xyz(c,peak(c))],(0,1,0))
    mast=m.parts[-1]
    solid(m.dark,m.silver,inset(mast,.69),114.,121.81)


def darling(m,second):
    """Two distinct, rotated triangular floorplates at 201 Sussex.
    The longest sides have deep beam-and-pier bays and sunken terraces.
    """
    g=m.poly.simplify(.55)
    lobby(m,g,7.09,m.pale)
    high=115.88
    pitch=(high-7.02)/29
    for i,(a,b) in enumerate(edges(g)):
        n,t=normal(a,b),unit(b-a)
        length=np.linalg.norm(b-a)
        count=5 if length>25 else 1
        for j in range(count):
            p=a+(b-a)*j/count
            q=a+(b-a)*(j+1)/count
            pier(m.pale,p+n*.33,61.78,109.43,1.19,1.22,t)
            for k in range(29):
                y=7.02+pitch*k
                terrace=length>25 and ((k in (23,24) and j==(3 if second else 1)) or
                                       (k in (8,9) and j==(1 if second else 3)))
                if terrace:
                    wall(m.blue,p,q,y,y+pitch,-3.05)
                    for x in (p,q):
                        band(m.pale,x,x-3.09*n,y+pitch/2,pitch,.37)
                    if k in (8,23):
                        wall(m.glass,p,q,y,y+1.15,.13)
                        band(m.silver,p+n*.11,q+n*.11,y+1.19,.13,.15)
                    continue
                pane=m.lightglass if (i+j*4+3*k+k*j)%17<4 else m.blue
                wall(pane,p,q,y,y+pitch)
                for v in [.21,.41,.61,.81]:
                    pier(m.dark,p+(q-p)*v+n*.21,y+pitch/2,pitch,.094,.23,t)
                band(m.pale,p+n*.26,q+n*.26,y+.61,1.26,1.04)
                band(m.silver,p+n*.83,q+n*.83,y+1.23,.086,.33)
                if k%10==3:
                    band(m.warm,p+n*.83,q+n*.83,y+.27,.074,.114)
    roof(m.stone,g,high)
    trim(m.stone,g,high-.25,.58,.75)
    # Rounded ridges taper along three sides around one rooftop plant room.
    # Both roofs rotate with the separate OSM plates.
    c=np.array(g.centroid.coords[0])
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        length=np.linalg.norm(b-a)
        def arc(x):
            return 116.31+9.59*math.sin(math.pi*(x**(1.32 if second else .84))) if length>20 else 116.31
        for k in range(23):
            x0,x1=k/23,(k+1)/23
            p=a+(b-a)*x0
            q=a+(b-a)*x1
            y0,y1=arc(x0),arc(x1)
            oriented(m.pale,[xyz(p,high-.04),xyz(q,high-.04),xyz(q,y1),xyz(p,y0)],xyz(n,0))
            oriented(m.white,[xyz(p,y0),xyz(q,y1),xyz(c,122.4)],(0,1,0))
            m.silver.add_tube(xyz(p,y0),xyz(q,y1),.078,6)
            if length>22:
                pier(m.stone,p+n*.06,(high+y0)/2,y0-high,.071,.12,t)
        if length>20:
            p=a+(b-a)*(.59 if second else .45)+.19*n
            band(m.red if second else m.warm,p-t*.92,p+t*.92,122.53,1.47,.23)
            for k in range(4):
                band(m.dark,p-t*(2.9+1.27*k),p-t*(2.+1.27*k),121.91,.52,.14)
            band(m.led,a+n*.45,b+n*.45,115.94,.073,.13)


def meriton(m):
    g=m.poly
    lobby(m,g,6.3,m.timber)
    facade(m,g,6.26,14.19,3,3.37,.69,.58,m.timber,.57,"grid")
    # Vertical notch and raised corner blade on the west side.
    tower=inset(g,.93).difference(sh.box(-25,-6.14,-14.13,2.61))
    for j,(lo,hi,n) in enumerate([(14.08,48.1,10),(48.,80.16,10),(80.05,99.,5)]):
        plate=inset(tower,1-j*.027)
        facade(m,plate,lo,hi,n,2.65,.26,.31,m.dark,.47,"grid")
        trim(m.timber,plate,hi-.14,.41,.7,.23)
        for a,b in edges(plate):
            length=np.linalg.norm(b-a)
            if length<5.64:
                continue
            u,v=unit(b-a),normal(a,b)
            for q in np.arange(1.41,length-.72,5.36):
                tone=m.rose if int(q*6+j)%4==2 else m.timber
                pier(tone,a+q*u+v*.38,(lo+hi)/2,hi-lo,.59,.53,u)
                if q>2.4 and j==2:
                    band(m.pale,a+(q-1.46)*u+v*.37,a+q*u+v*.37,90.68,3.32,.31)
            if j<2:
                band(m.stone,a+v*.34,b+v*.34,hi+.21,.58,1.1)
                for q in np.arange(1.14,length,2.08):
                    m.foliage.add_sphere(*xyz(a+q*u+v*.35,hi+.72),.88,.41,.53,5,7)
    for j in range(2):
        plate=inset(tower,.88-j*.24)
        facade(m,plate,98.9+j*3.51,102.4+j*3.51,1,1.79,.124,.59,m.dark,.36,"grid")
        trim(m.silver,plate,102.33+j*3.51,.22,.41)
    a,b=max(edges(tower),key=lambda p:normal(*p)[0]*-1)
    p=(a+b)/2+normal(a,b)*.36
    t=unit(b-a)
    for k in range(4):
        u,v=[(94.,97.),(97.,95.31),(95.31,97.),(97.,94.)][k]
        beam(m.led,xyz(p+t*(k-2),u),xyz(p+t*(k-1),v),.32)


MODELS={31:westpac,109:awa,125:kent,0:transport,70:market,
        82:lambda m:darling(m,False),83:lambda m:darling(m,True),118:meriton}


def build(slug,all_layers,only):
    raw=Path("raw-sources/sydney")/slug
    out=Path("oceania/australia/new-south-wales/sydney")/slug
    rows=load(raw/"osm/tall.json")["buildings"]
    if slug==WEST:
        rows.append(TRANSPORT)
    data,_=source(raw)
    grid=RasterGrid(load(raw/"raster/ground.json"))
    if all_layers:
        prepare(raw,out,rows,data,grid)
    for row in rows:
        rank=row["rank"]
        if only and rank not in only:
            continue
        m=Tower(row,data,grid,slug=NAMES[rank][0],output=out)
        MODELS[rank](m)
        m.export()
    if all_layers:
        compile_region(raw,out)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--all",action="store_true",help="Rebuild metadata, meshes and district geography")
    ap.add_argument("--only",type=int,nargs="+",help="Limit regeneration to selected ranks. 0 selects Transport House.")
    ap.add_argument("--district",choices=[WEST,SOUTH],help="Only build this district")
    args=ap.parse_args()
    for name in ([args.district] if args.district else [WEST,SOUTH]):
        build(name,args.all,args.only)
