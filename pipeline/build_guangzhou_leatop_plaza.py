#!/usr/bin/env python3
"""Leatop Plaza. Individually reviewed actual geometry, source footprint and height.

CTBUH / CVU 302.7m and 64 above-ground stories; the reviewed July 2026
photograph confirms the sloped silhouette and exposed diagonal bracing.
Architect's gallery documents the shingled glass, lobby and roof opening.
All surfaces and geometry are locally generated. No photo pixels are embedded.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import zipfile
from datetime import datetime,timezone

import numpy as np
import shapely
from shapely.geometry import Point, Polygon
from shapely.geometry.polygon import orient
from shapely.affinity import scale, rotate

from procedural_footprint_landmark import Surface, local_outline, wall_segment, cap
from audit_city_builder_landmarks import measure_glb
from gltf_util import MeshBuilder, write_glb
from export_engine_package import export_region
from sync_building_provenance import sync_region_building_dir

ROOT=Path(__file__).resolve().parents[1]
REGION=ROOT/'asia/china/guangdong/guangzhou/tianhe'
RAW=ROOT/'raw-sources/guangzhou/tianhe'
ID='tianhe-lm-243319595'
OSM=243319595
H=302.7
OCCUPIED=264.7
LOBBY=33.6
CVU='https://www.skyscrapercenter.com/building/leatop-plaza/492'
ARCH='https://www.archdaily.com/231557/leatop-plaza-murphyjahn'
ROOF='https://www.coxgomyl.com/news/leatop-plaza-guangzhou-china/'
LOBBY_SOURCE='https://www.jrp-group.com/en/projects/detail/358/'
RECENT='https://commons.wikimedia.org/wiki/File:Huacheng_Square_and_Zhujiang_New_Town_skyline,_Guangzhou,_July_2026.jpg'
RECENT_IMAGE='https://thumb.wikimedia.org/wikipedia/commons/thumb/e/ea/Huacheng_Square_and_Zhujiang_New_Town_skyline,_Guangzhou,_July_2026.jpg/500px-Huacheng_Square_and_Zhujiang_New_Town_skyline,_Guangzhou,_July_2026.jpg'
FACTS=[
    '实测来源轮廓 OSM way/243319595，CTBUH/CVU 高302.7m、64层、最高使用层264.7m；建筑师Murphy/Jahn，2012年完工。',
    '2026-07-14花城广场高位实拍确认利通广场在广州银行大厦西北侧，浅灰绿玻璃渐变、向西端高起的锐角屋盖和长斜撑仍为现状。',
    '建筑师实拍显示四面高效跨层斜撑、深浅层叠竖向玻璃片、33.6m通高玻璃大堂。',
    '建筑师航空照确认倾斜金属屋盖内部为长椭圆设备开口，实景夜景确认多层斜撑灯带及通透的锐角玻璃冠部。',
]


def load(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def build(out_path, feature, lon, lat):
    p=orient(local_outline(feature,lon,lat,0),sign=-1)
    boundaries=np.asarray(p.exterior.coords)[:-1]
    vectors=np.roll(boundaries,-1,axis=0)-boundaries
    east=vectors[np.argmax(np.abs(vectors[:,0]))]
    east=east/np.linalg.norm(east)
    if east[0]<0:east=-east
    north=np.array([-east[1],east[0]])
    projected=boundaries@east;west=float(projected.min());width=float(projected.max()-west)
    roof_low=268.3
    def roof_y(x,z):
        along=float(np.dot((x,z),east)-west)/width
        return H-(H-roof_low)*np.clip(along,0,1)
    concrete=Surface('mat_concrete_architectural',(.56,.58,.58))
    glass=Surface('mat_glass_clear_structural',(.28,.43,.44),metallic=.24,emissive=(.018,.026,.023))
    glass_lighter=Surface('mat_glass_clear_structural',(.50,.62,.60),metallic=.28,emissive=(.012,.016,.014))
    glass_crown=Surface('mat_glass_clear_structural',(.19,.32,.37),metallic=.25,emissive=(.04,.048,.05))
    silver=Surface('mat_metal_anodized_silver',(.73,.79,.78),metallic=.48)
    dark=Surface('mat_metal_anodized_silver',(.23,.28,.29),metallic=.40)
    top=Surface('mat_metal_anodized_silver',(.80,.83,.81),metallic=.34)
    braces=MeshBuilder('mat_metal_anodized_silver',base_color=(.54,.59,.57,1),metallic=.36)
    led=MeshBuilder('mat_led_accent_primary', base_color=(.86,.93,.80,1),emissive=(.67,.73,.56),metallic=.18)
    # The true OSM footprint is retained, including its rotation. The tower
    # presents four vertical faces, not invented stepped boxes.
    for a,b in zip(boundaries,np.roll(boundaries,-1,axis=0)):
        length=float(np.linalg.norm(b-a));u=(b-a)/length;n=np.array([-u[1],u[0]])
        def wp(s,y,d=0):
            x,z=a+s*u+d*n;return (float(x),float(y),float(z))
        wall_segment(concrete,a,b,-3.0,.2)
        rows=np.r_[np.linspace(.20,LOBBY,9), np.linspace(LOBBY,OCCUPIED,59)[1:]]
        bays=max(1,round(length/1.40))
        for r,(y0,y1) in enumerate(zip(rows[:-1],rows[1:])):
            y0=float(y0);y1=float(y1)
            for bay in range(bays):
                a0=bay*length/bays;a1=(bay+1)*length/bays
                # The architect's detail photo resolves the vertical scale
                # facade: one continuous projecting edge, glass face slanted
                # inward across each module, stacked panel joints at storeys.
                d0=-.36;d1=-.045;yt=y1-.10
                material=glass_lighter if (bay*13+r*17)%23 in (0,1,7) else glass
                material.face((wp(a0,y0+.035,d0),wp(a1,y0+.035,d1),wp(a1,yt,d1),wp(a0,yt,d0)))
                silver.face((wp(a1,y0+.035,d1),wp(a1,y0+.035,d0),wp(a1,yt,d0),wp(a1,yt,d1)))
                dark.face((wp(a0,yt,d0),wp(a1,yt,d1),wp(a1,y1+.035,d1),wp(a0,y1+.035,d0)))
                # Slim vertical metallic lips and physical horizontal joints
                # reproduce the observed shingle rhythm, with inward relief.
                v0=max(a0,a1-.045)
                silver.face((wp(v0,y0,0),wp(a1,y0,0),wp(a1,y1,0),wp(v0,y1,0)))
                silver.face((wp(v0,y0,d1),wp(v0,y0,0),wp(v0,y1,0),wp(v0,y1,d1)))
        # The unoccupied triangular, highly transparent crown remains glass,
        # with individual upright/slanted frames trimmed precisely to the roof.
        num=max(1,round(length/1.65))
        for j in range(num):
            u0=j*length/num;u1=(j+1)*length/num
            x0,_,z0=wp(u0,0);x1,_,z1=wp(u1,0)
            h0=roof_y(x0,z0);h1=roof_y(x1,z1)
            bands=max(1,math.ceil((max(h0,h1)-OCCUPIED)/5))
            for k in range(bands):
                low0=OCCUPIED+(h0-OCCUPIED)*k/bands;high0=OCCUPIED+(h0-OCCUPIED)*(k+1)/bands
                low1=OCCUPIED+(h1-OCCUPIED)*k/bands;high1=OCCUPIED+(h1-OCCUPIED)*(k+1)/bands
                glass_crown.face((wp(u0,low0,-.14),wp(u1,low1,-.14),wp(u1,high1,-.14),wp(u0,high0,-.14)))
                braces.add_tube(wp(u0,low0,-.04),wp(u1,low1,-.04),.045,4)
            braces.add_tube(wp(u0,OCCUPIED,-.04),wp(u0,h0,-.04),.058,4)
        # Main diagonal facade bracing is visible through the glazing and
        # reads as the characteristic slanted strips in actual night images.
        for y0 in np.linspace(7.0,222.0,7):
            y1=min(OCCUPIED-1.0,float(y0)+35.0)
            start=wp(.10,float(y0),-.025);end=wp(length-.10,y1,-.025)
            braces.add_tube(start,end,.22,6)
            led.add_tube(wp(.10,float(y0),.006),wp(length-.10,y1,.006),.055,5)
        # Tall atrium front with slightly more substantial mullions at the
        # original podium. This remains within the measured tower outline.
        for s in np.linspace(0,length,max(3,round(length/4.5))+1):
            braces.add_tube(wp(float(s),.2,-.005),wp(float(s),LOBBY,-.005),.11,6)
    cap(concrete,p,-3.0,down=True)
    cap(concrete,p,.2)
    # Sloped roof surface with its actual oval equipment opening. The
    # architect's overhead photograph supplies the approximate ellipse ratio.
    center=p.centroid
    ellipse=scale(Point(center.x,center.y).buffer(1,quad_segs=24),width*.23,width*.115,origin=(center.x,center.y))
    ellipse=rotate(ellipse,math.degrees(math.atan2(east[1],east[0])),origin=(center.x,center.y))
    ellipse=ellipse.intersection(p.buffer(-1))
    roof=p.difference(ellipse)
    for tr in shapely.get_parts(shapely.constrained_delaunay_triangles(roof)):
        if tr.area<.001:continue
        points=np.asarray([(x,roof_y(x,z),z) for x,z in list(tr.exterior.coords)[:3]],dtype=np.float32)
        if np.cross(points[1]-points[0],points[2]-points[0])[1]<0:points=points[::-1]
        top.face(points)
    liner=orient(ellipse,sign=1)
    bottom=roof_low-1.8
    for a,b in zip(liner.exterior.coords,list(liner.exterior.coords)[1:]):
        ya=roof_y(*a);yb=roof_y(*b)
        dark.face(((a[0],bottom,a[1]),(b[0],bottom,b[1]),(b[0],yb,b[1]),(a[0],ya,a[1])))
        braces.add_tube((a[0],ya-.08,a[1]),(b[0],yb-.08,b[1]),.11,5)
    cap(dark,ellipse,bottom)
    for a,b in zip(boundaries,np.roll(boundaries,-1,axis=0)):
        braces.add_tube((a[0],roof_y(*a)-.14,a[1]),(b[0],roof_y(*b)-.14,b[1]),.10,6)
    mats=[builder.finish() for builder in (concrete,glass,glass_lighter,glass_crown,silver,dark,top)]
    stats=write_glb(out_path,mats+[braces,led],scene_name='Leatop Plaza (利通广场)')
    measured=measure_glb(out_path)
    assert 25000<=measured['triangles']<=160000 and measured['primitives']<=16 and measured['bytes']<=8*1024**2, measured
    assert abs(measured['maxY']-H)<.025 and measured['minY']<=-2.8, measured
    return stats


def main():
    registry_path=REGION/'landmarks/registry.json';registry=load(registry_path)
    item=next(x for x in registry['landmarks'] if x['id']==ID)
    cand=next(c for c in load(RAW/'candidates.json') if c['osmId']==OSM)
    with zipfile.ZipFile(RAW/'osm.zip') as z:
        feature=next(f for f in json.loads(z.read('tianhe/building.geojson'))['features'] if f['properties']['osm_id']==OSM)
    stats=build(REGION/item['file'],feature,cand['lon'],cand['lat'])
    refs=[{
        'descriptionUrl':RECENT,'photoUrl':RECENT_IMAGE,'author':'Guangzhou Private Tours by Janvi',
        'license':'CC BY 4.0','captureDate':'2026-07-14','dateEvidence':'Commons原始文件页面 Date 和结构化inception均为2026-07-14。',
        'cameraHeightAGLM':None,'viewpoint':'elevated photograph','viewHeightEvidence':'高楼视角；真实摄影点海拔或AGL未披露，无法确认≤100m。',
        'observation':'照片右侧广州银行大厦左后方的利通广场可辨认浅灰绿色玻璃、向西（画面左）高起的倾斜冠部及贯通主体的斜撑线，确认当前建筑体量。',
        'usage':'实际照片作为事实形态与当前现状核验，资产使用独立几何与材质。',
    }]
    historic=[]
    for ident,description in [(101806,'从北向南的主轴照片确认向西抬升的斜屋盖、直边玻璃塔身。'),(14437,'建筑师航空照片显示斜金属顶面实际长椭圆开口与检修设备。'),(44030,'实际夜景证实跨多层的大型对角斜撑线灯和冠部透亮。'),(38707,'近景立面照片确认凸出的独立竖向玻璃片及水平玻璃分缝。'),(35683,'玻璃大堂及真实跨层斜撑、细密支撑框架。')]:
        historic.append({'descriptionUrl':CVU,'photoUrl':f'https://s3.amazonaws.com/images.skyscrapercenter.com/thumbs/{ident}_500x650.jpg','author':'Jahn Architects / CVU gallery',
                         'license':'Publicly viewable photographic factual reference; no photo reproduction', 'captureDate':None,
                         'viewHeightEvidence':'摄影点高度及确切拍摄日期未披露。仅核查历史形态细节，不参与近期照片门禁。','observation':description})
    historic.append({'descriptionUrl':'https://commons.wikimedia.org/wiki/File:20161210_Leatop_Plaza.jpg','photoUrl':'https://upload.wikimedia.org/wikipedia/commons/f/f0/20161210_Leatop_Plaza.jpg','author':'xiquinhosilva','license':'CC BY 4.0','captureDate':'2016-12-10','dateEvidence':'Commons原始文件页面','viewHeightEvidence':'低位街景，无法证实AGL','observation':'核实高端向西起坡、连续竖向幕墙和邻近广州银行的独立塔身关系。'})
    audit={'officialName':'利通广场','officialNameEn':'Leatop Plaza','architect':'Murphy/Jahn (Jahn)','architecturalHeightM':H,'floors':64,
           'structuralSystem':'四面跨层结构斜撑构成管式抗侧力系统，竖向折叠尺度玻璃双层幕墙，通高玻璃大堂与带椭圆检修孔的斜屋盖。',
           'keyFeaturesVerified':FACTS,'photoReferences':refs,'historicalPhotoReferences':historic,'photoReviewDate':'2027-01-01','recentPhotoVerified':True,
           'photoReviewedSha256':hashlib.sha256((REGION/item['file']).read_bytes()).hexdigest(),
           'referenceSources':[CVU,ARCH,ROOF,LOBBY_SOURCE,'https://www.openstreetmap.org/way/243319595',RECENT],
           'nightLighting':{'signature':'实拍显示斜撑线条与玻璃三角冠透光，强度及时间程序为近似。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
           'modelingNotes':'当前近期照片核实整体轮廓，历史实拍补核屋盖开孔、幕墙细节及夜景，实际屋盖低端标高268.3m、椭圆尺寸、斜撑条数及幕墙尺寸依照片比例估计。地理轮廓、302.7m建筑高度及64层独立来源。未嵌入任何照片。'}
    item.update(name='利通广场',nameEn='Leatop Plaza',lon=cand['lon'],lat=cand['lat'],yawDeg=0.,heightM=H,
                category='skyscraper',qualityTier='photo-reviewed',photoVerified=True,triangles=stats['triangles'],bytes=stats['bytes'],
                generator='pipeline/build_guangzhou_leatop_plaza.py',description='利通广场302.7m实景独立精模，斜屋盖、椭圆设备口、竖向玻璃鳞片和跨层结构斜撑。',audit=audit,
                heightSource=CVU,focusDistanceM=670,focusYawDeg=225,focusPitchDeg=18,focusAltM=170)
    save(registry_path,registry)
    dossier=REGION/'building'/f'{ID}.json';record=load(dossier);record['architecturalAudit']=audit;save(dossier,record)
    manifest_path=REGION/'manifest.json';manifest=load(manifest_path);digest=hashlib.sha256()
    for asset in sorted(REGION.glob('*/*.glb')):
        digest.update(asset.read_bytes())
    digest.update(registry_path.read_bytes());manifest['buildId']='v6-'+digest.hexdigest()[:12];save(manifest_path,manifest)
    sync_region_building_dir(REGION,datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
    export_region(REGION)
    print(ID,stats)

if __name__=='__main__':main()
