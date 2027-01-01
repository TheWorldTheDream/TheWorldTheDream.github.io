#!/usr/bin/env python3
"""Provisional independent Hongqiao air traffic control tower exterior.

Current aerial and archival CAAC photography identify the actual T1 tower.
The chart locates the attached structure, but no surveyed tower footprint is
available. Model remains provisional and does not add a building to coverage.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

from build_region import RasterGrid
from gltf_util import MeshBuilder, write_glb
from procedural_footprint_landmark import Surface, cap
from audit_city_builder_landmarks import measure_glb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'raw-sources/shanghai/hongqiao-airport'
OUT = ROOT / 'asia/china/shanghai/shanghai/hongqiao-airport'
ID = 'hongqiao-air-traffic-control-tower'
# Position digitised from public 8 Nov 2024 aerodrome diagram 10-9; the
# arrow symbol is approximate. This is not a surveyed aviation coordinate.
LON, LAT = 121.34156, 31.19684
HEIGHT = 46.0
YAW = -2.8
AERIAL = 'https://www.jetphotos.com/photo/12211805'
AERIAL_IMAGE = 'https://cdn.jetphotos.com/full/6/1565462_1787671067.jpg'
CAAC = 'https://www.sohu.com/a/414786688_774497'
CAAC_IMAGE = 'https://p5.itc.cn/q_70/images03/20200825/b72fd56c9b0a43f8bb5116b072c89809.jpeg'
CHART = 'https://portalpasha.ru/charts/filecharts/China/ZSSS.pdf#page=42'
T1 = 'https://www.shairport.com/xwg/info_itemid_19196.html'
LIGHT_REPORT = 'https://www.cqlite.com/uploads/42888/files/High-Mast-Light.pdf?rnd=22#page=1'


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def octagon(half_width, chamfer):
    """Clockwise XZ ring for the visibly chamfered tower head."""
    h = half_width
    c = chamfer
    return np.array([(-h+c,-h), (-h,-h+c), (-h,h-c), (-h+c,h),
                     (h-c,h), (h,h-c), (h,-h+c), (h-c,-h)])


def face_point(a,b,t,y):
    p = (1-t)*a+t*b
    return (float(p[0]), y, float(p[1]))


def transition(surface, bottom, y0, top, y1):
    for i in range(len(bottom)):
        j = (i+1)%len(bottom)
        surface.face(((bottom[i,0],y0,bottom[i,1]), (bottom[j,0],y0,bottom[j,1]),
                      (top[j,0],y1,top[j,1]), (top[i,0],y1,top[i,1])))


def build():
    foundation = RAW/'raster/ground-airfield.json'
    if not foundation.exists():
        foundation = RAW/'raster/ground.json'
    grid = RasterGrid(json.loads(foundation.read_text()))
    base = round(grid.sample(LON, LAT), 3)
    plaster = Surface('mat_concrete_architectural', (.80,.80,.77))
    shadow = Surface('mat_concrete_architectural', (.48,.51,.50))
    silver = Surface('mat_metal_anodized_silver', (.49,.52,.54), metallic=.46)
    glass = Surface('mat_glass_clear_structural', (.16,.29,.35), metallic=.38, emissive=(.035,.048,.050))
    glazing_light = Surface('mat_glass_clear_structural', (.29,.39,.43), metallic=.25, emissive=(.018,.024,.027))
    metal = MeshBuilder('mat_metal_anodized_silver', base_color=(.47,.50,.51,1), metallic=.50)
    roof = Surface('mat_metal_anodized_silver', (.34,.36,.37), metallic=.42)
    warm = MeshBuilder('mat_led_accent_primary', base_color=(.83,.84,.76,1), emissive=(.16,.17,.14))
    shaft = octagon(3.75,.20)
    # White central concrete shaft. A narrow vertical recessed dark slit and
    # occasional windows are apparent on the archival apron-side view.
    for i in range(8):
        a,b=shaft[i],shaft[(i+1)%8]
        length=np.linalg.norm(b-a)
        if length<1:
            plaster.face((face_point(a,b,0,-3),face_point(a,b,1,-3),face_point(a,b,1,30),face_point(a,b,0,30)))
            continue
        for y0,y1 in zip((-3,5,12,19,26,30),(5,12,19,26,30,30.5)):
            # The arcade-facing north/south wall has a slender dark recess.
            if i in (1,5) and y0>=5:
                t0,t1=.18,.29
                plaster.face((face_point(a,b,0,y0),face_point(a,b,t0,y0),face_point(a,b,t0,y1),face_point(a,b,0,y1)))
                plaster.face((face_point(a,b,t1,y0),face_point(a,b,1,y0),face_point(a,b,1,y1),face_point(a,b,t1,y1)))
                normal=np.array([-(b-a)[1],(b-a)[0]])/length
                aa=a-normal*.22;bb=b-normal*.22
                shadow.face((face_point(aa,bb,t0,y0),face_point(aa,bb,t1,y0),face_point(aa,bb,t1,y1),face_point(aa,bb,t0,y1)))
                for t in (t0,t1):
                    plaster.face((face_point(a,b,t,y0),face_point(aa,bb,t,y0),face_point(aa,bb,t,y1),face_point(a,b,t,y1)))
            else:
                plaster.face((face_point(a,b,0,y0),face_point(a,b,1,y0),face_point(a,b,1,y1),face_point(a,b,0,y1)))
    flared_head=octagon(8.6,1.7)
    # Inverted concrete pyramidal structural head with small inset service
    # openings in the upper white collar. Dimensions derived from photo ratios.
    lower_head=octagon(3.75,.20)
    mid_head=lower_head*.18+flared_head*.82
    transition(plaster, lower_head, 28.75, mid_head, 37.15)
    for i in range(8):
        j=(i+1)%8;a,b=mid_head[i],mid_head[j];c,d=flared_head[i],flared_head[j]
        columns=3 if np.linalg.norm(d-c)>5 else 1
        for k in range(columns):
            t0=k/columns;t1=(k+1)/columns;left=t0+(t1-t0)*.34;right=t0+(t1-t0)*.63
            # The tiny rectangular service windows sit in a physically thick
            # white frame, not a checkerboard texture.
            def p(t,v,inset=0):
                xz=(1-v)*((1-t)*a+t*b)+v*((1-t)*c+t*d)
                norm=np.linalg.norm(xz)
                xz=xz*(1-inset/max(norm,.001))
                return (float(xz[0]),37.15+v*(39.6-37.15),float(xz[1]))
            for ta,tb,va,vb in ((t0,t1,0,.38),(t0,t1,.79,1),(t0,left,.38,.79),(right,t1,.38,.79)):
                plaster.face((p(ta,va),p(tb,va),p(tb,vb),p(ta,vb)))
            glazing_light.face((p(left,.38,.19),p(right,.38,.19),p(right,.79,.19),p(left,.79,.19)))
            for ta,tb,va,vb in ((left,left,.38,.79),(right,right,.38,.79),(left,right,.38,.38),(left,right,.79,.79)):
                plaster.face((p(ta,va),p(tb,vb),p(tb,vb,.19),p(ta,va,.19)))
    cap(plaster,Polygon(flared_head),39.6)
    head_bottom=octagon(6.15,1.2)
    head_top=octagon(7.05,1.45)
    base_ring=octagon(6.65,1.2)
    transition(silver,base_ring,39.6,base_ring,40.15)
    transition(silver,head_bottom,40.15,head_bottom,40.4)
    # Dark outward-inclined uninterrupted control cab glazing. Actual window
    # subdivisions follow visible full-height mullion rhythm on the 2020 photo.
    for i in range(8):
        j=(i+1)%8;a,b=head_bottom[i],head_bottom[j];c,d=head_top[i],head_top[j]
        cols=5 if np.linalg.norm(d-c)>5 else 2
        def p(t,v,inset=0):
            xz=(1-v)*((1-t)*a+t*b)+v*((1-t)*c+t*d)
            xz=xz*(1-inset/max(np.linalg.norm(xz),.001))
            return (float(xz[0]),40.4+v*3.65,float(xz[1]))
        for k in range(cols):
            left,right=k/cols,(k+1)/cols
            edge=min(.065,(right-left)*.17)
            glass.face((p(left+edge,0,.12),p(right-edge,0,.12),p(right-edge,1,.12),p(left+edge,1,.12)))
            silver.face((p(left,0),p(left+edge,0),p(left+edge,1),p(left,1)))
            silver.face((p(right-edge,0),p(right,0),p(right,1),p(right-edge,1)))
            for t in (left+edge,right-edge):
                silver.face((p(t,0),p(t,0,.12),p(t,1,.12),p(t,1)))
            metal.add_tube(p(left+edge,.27),p(right-edge,.27),.039,5)
            # Very subtle lit interior bench-level edge behind the glazed panel.
            warm.add_tube(p(left+edge,.10,.28),p(right-edge,.10,.28),.018,4)
    roof_edge=octagon(7.35,1.5)
    transition(roof,head_top,44.05,roof_edge,44.28)
    transition(roof,roof_edge,44.28,roof_edge,44.65)
    cap(roof,Polygon(roof_edge),44.65)
    # Short thin perimeter safety railing and the row of visible roof rods.
    # A surveyed specification of their number and role is unavailable.
    railing=octagon(6.9,1.42)
    for i,a in enumerate(railing):
        b=railing[(i+1)%8]
        for y in (45.02,45.52):
            metal.add_tube((a[0],y,a[1]),(b[0],y,b[1]),.029,5)
        count=max(1,round(np.linalg.norm(b-a)/1.35))
        for t in np.linspace(0,1,count,endpoint=False):
            x,z=(1-t)*a+t*b
            metal.add_tube((x,44.65,z),(x,45.55,z),.038,5)
    for x,z in ((-3.6,-2.5),(-1.2,1.5),(1.9,-2.4),(3.4,2.1),(4.3,-.25),(-3.2,3.1)):
        metal.add_tube((x,44.65,z),(x,45.98,z),.020,4)
        metal.add_tube((x-.3,45.35,z),(x+.3,45.35,z),.018,4)
    materials=[m.finish() for m in (plaster,shadow,silver,glass,glazing_light,roof)]+[metal,warm]
    path=OUT/'landmarks'/f'{ID}.glb'
    path.parent.mkdir(parents=True,exist_ok=True)
    stats=write_glb(path,materials,scene_name='虹桥机场空管塔台（位置尺寸待测）')
    actual=measure_glb(path)
    assert 0<stats['triangles']<5000 and stats['bytes']<8*1024**2 and abs(actual['maxY']-HEIGHT)<.1
    facts=[
        '2026-07-24飞机实拍能辨认T1西翼的独立白色塔身和扩张塔冠，与2020年民航图一致。',
        '原虹桥机场T1改造项目资料明确保留原空管塔台；2024-11-08机场示意图标示Control Tower位于T1转角区域。两座框外OSM不明塔形设施未用作机场塔台。',
        '华东空管局摄影谭新宇的公开照片展示白色直立窄塔身、外扩倒锥形控制室下部、深蓝色外倾控制室玻璃、浅金属屋沿与杆状设备及栏杆。',
        '照明工程资料介绍约46m高塔位置。白色塔身与塔头横向估计分别7.5m/17.2m，均来自照片比例，未获得塔身测绘数据。'
    ]
    audit={
        'officialName':'上海虹桥国际机场空管塔台','officialNameEn':'Shanghai Hongqiao International Airport air traffic control tower',
        'architecturalHeightM':HEIGHT,'heightEvidence':'照明工程资料约46m；未经竣工图核实。',
        'referenceSources':[AERIAL,CAAC,CHART,T1,LIGHT_REPORT,'https://www.openstreetmap.org/way/93184730'],
        'keyFeaturesVerified':facts,
        'photoReferences':[{'descriptionUrl':AERIAL,'photoUrl':AERIAL_IMAGE,'sourceType':'camera-photo','viewType':'aircraft',
             'captureDate':'2026-07-24','dateEvidence':'JetPhotos Photo Date Jul 24, 2026; Leica SL2相机记录。',
             'author':'Qian','license':'公开可见摄影作品事实形态核查，不转载照片',
             'observation':'当前T1转角白色独立塔身可辨认；分辨率不足以独立核实窗格及尺寸，几何细节仍待实拍复核。',
             'viewHeightEvidence':'飞机相机斜视照片，高度未公开。','cameraHeightAGLM':None}],
        'historicalPhotoReferences':[{'descriptionUrl':CAAC,'photoUrl':CAAC_IMAGE,'author':'华东空管局 谭新宇',
             'observation':'官方2020-08-25文章刊出的真实机坪向塔台相机照片，原始拍摄日期未披露；塔冠和窗格清晰。',
             'publicationDate':'2020-08-25','sourceType':'camera-photo','viewType':'ground','license':'公开可见摄影作品事实形态核查，不转载照片'}],
        'recentPhotoVerified':False,'photoReviewDate':'2027-01-01',
        'geolocationEvidence':{'method':'2024-11-08 10-9公开机场示意图经纬刻度人工读取 Control Tower 指向位置，和2026斜摄中T1西翼塔台相对位置相符。',
           'estimatedHorizontalUncertaintyM':40,'source':CHART,'parentFootprintOsmId':93184730,'independentSurveyedFootprint':False},
        'modelingNotes':'独立附属构筑物，基底位于T1建筑面内、塔体局部被航站楼遮挡，未删除真实航站楼资产。位置、塔头宽度、屋面细设备均为近似，当前摄影分辨率有限，待获得近照和测量再升级。未模拟空管室实际内部设备。',
        'nightLighting':{'signature':'地标照片显示夜间控制室玻璃微弱光线；室内模拟微光；未测现有光强。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']}
    }
    entry={
      'id':ID,'name':'上海虹桥机场空管塔台（待测）','nameEn':'Hongqiao air traffic control tower (provisional)','category':'airport_control_tower',
      'file':f'landmarks/{ID}.glb','lon':LON,'lat':LAT,'baseAltM':base,'heightM':HEIGHT,'yawDeg':YAW,'scale':1,
      'replacesOsmIds':[],'cutoutRadiusM':0,'attachedToOsmId':93184730,'countsTowardBuildingCoverage':False,
      'qualityTier':'provisional','photoVerified':False,'extentRadiusM':13,'focusAltM':26,'focusDistanceM':100,'focusPitchDeg':13,'focusYawDeg':280,
      'author':'TheWorld Contributors (Codex)','generator':'pipeline/build_shanghai_hongqiao_atc.py','license':'CC-BY-4.0',
      'stats':{k:stats[k] for k in ('vertices','triangles','primitives','bytes')},
      'description':'现有T1实际空管塔台，独立附属设施。位置和塔体尺寸待精确测绘；航空照片及民航历史照片为外观依据。'
    }
    dump(OUT/'building'/f'{ID}.json',{'architecturalAudit':audit})
    dump(RAW/'atc-entry.json',{'landmarks':[entry]})
    print('ATC',stats,actual,'base EGM2008',base)

if __name__=='__main__':
    build()
