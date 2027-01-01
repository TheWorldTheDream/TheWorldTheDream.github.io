#!/usr/bin/env python3
"""Original parameter geometry for the actual Hemu 4# and 5# buildings.

Footprint dimensions/connection topology come from the public 2025 completion
survey, interpreted as factual measurements. No drawing vectors or pixels are
embedded. Exterior appearance was independently inspected in actual photos.
The dated courtyard photograph still has an ambiguous building number, so the
two assets remain provisional and do not add to the recent-photo quota.
"""
from __future__ import annotations
import json
import math
from pathlib import Path
import numpy as np
from build_region import RasterGrid
from gltf_util import write_glb
from sync_building_provenance import inspect_glb_provenance
from refine_yuhang_tianyuan_other_2027 import (
    ROOT, REGION, RAW, REVIEW, materials, box, wall_grid, up_quad,
    disable_unsourced_emission, save, sha,
)

PLAN = ROOT/'raw-sources/hangzhou/yuhang/corridor-photo-audit-2027/hemu-plan-search'
ASBUILT = 'https://ghzy.hangzhou.gov.cn/art/2025/8/28/art_1228968948_182352.html'
ARCHINA = 'https://www.archina.com/index.php?a=show&g=works&id=159140&m=index'
GAL = 'https://www.tygx.com/ajax/scenery_ajax/132'


def rail(m, a, b, y, height=1.06):
    a,b=np.array(a,float),np.array(b,float)
    v=b-a; length=float(np.linalg.norm(v)); v/=length
    mid=(a+b)/2
    along_x=abs(v[0])>.9
    for yy in (y+.08,y+height):
        w,d=(length,.055) if along_x else (.055,length)
        box(m['metal'],mid[0],yy,mid[1],w,.055,d)
    for s in np.arange(0,length+.01,.8):
        p=a+v*s;box(m['metal'],p[0],y+height/2,p[1],.035,height,.035)


def school_grid(m,a,b,y0,height,floors,bays,normal):
    """Continuous real-depth brick reveals, slim window rails and glazing.

    Shared jambs/spandrels avoid modeling the same reveal twice for adjoining
    school bays. This keeps the connected 4# within the single-asset budget.
    """
    a,b,n=np.array(a,float),np.array(b,float),np.array(normal,float)
    direction=(b-a)/np.linalg.norm(b-a);length=float(np.linalg.norm(b-a))
    along_x=abs(direction[0])>.9;pitch=length/bays;step=height/floors
    def comp(mesh,p,y,l,h,d):
        w,depth=(l,d) if along_x else (d,l)
        box(mesh,p[0],y,p[1],w,h,depth)
    for i in range(bays+1):
        comp(m['wall'],a+direction*(i*pitch)-n*.27,y0+height/2,.38,height,.68)
    for j in range(floors+1):
        comp(m['wall'],(a+b)/2-n*.27,y0+j*step,length+.35,.48,.68)
    for j in range(floors):
        low,high=y0+j*step+.30,y0+(j+1)*step-.30
        for i in range(bays):
            p=a+direction*((i+.5)*pitch)
            comp(m['glass'],p-n*.5,(low+high)/2,pitch-.44,high-low,.05)
            # Slim inset rail faces, backed by the actual glass thickness.
            # Structural reveals/piers above retain the important 3D depth.
            def face(center,ww,hh):
                v1=center-direction*ww/2;v2=center+direction*ww/2
                m['metal'].add_quad((v1[0],(low+high)/2-hh/2,v1[1]),
                  (v2[0],(low+high)/2-hh/2,v2[1]),(v2[0],(low+high)/2+hh/2,v2[1]),
                  (v1[0],(low+high)/2+hh/2,v1[1]))
            face(p-n*.45,.065,high-low)
            face(p-n*.45,pitch-.4,.06)


def roof_ring(m,cx,cz,w,d,iw,id_,y):
    """Observed red shallow pitched ring, retaining the actual courtyard hole."""
    ox,oz=w/2+.65,d/2+.65;ix,iz=iw/2-.18,id_/2-.18
    rx,rz=(ox+ix)/2,(oz+iz)/2;rise=1.45
    for s in (-1,1):
        up_quad(m['roof'],(cx-ox,y,cz+s*oz),(cx+ox,y,cz+s*oz),(cx+rx,y+rise,cz+s*rz),(cx-rx,y+rise,cz+s*rz))
        up_quad(m['roof'],(cx-rx,y+rise,cz+s*rz),(cx+rx,y+rise,cz+s*rz),(cx+ix,y,cz+s*iz),(cx-ix,y,cz+s*iz))
        up_quad(m['roof'],(cx+s*ox,y,cz-oz),(cx+s*ox,y,cz+oz),(cx+s*rx,y+rise,cz+rz),(cx+s*rx,y+rise,cz-rz))
        up_quad(m['roof'],(cx+s*rx,y+rise,cz-rz),(cx+s*rx,y+rise,cz+rz),(cx+s*ix,y,cz+iz),(cx+s*ix,y,cz-iz))
    # Factual roof surface, with original sparse standing seam geometry.
    for x in np.arange(cx-ox,cx+ox+.01,2.2):
        for s in (-1,1):
            box(m['roof'],x,y-.05,cz+s*oz,.055,.14,.09)


def ring(m,cx,cz,w,d,iw,id_,floors,top,roof=True):
    """Building room wings plus the observed open inner gallery system."""
    bx,bz=(w-iw)/2,(d-id_)/2
    for zz in (-1,1):
        c=cz+zz*(id_/2+bz/2)
        box(m['concrete'],cx,-1.5,c,w,3,bz)
        box(m['wall'],cx,top/2,c,w-1.2,top,bz-1.2)
    for xx in (-1,1):
        c=cx+xx*(iw/2+bx/2)
        box(m['concrete'],c,-1.5,cz,bx,3,id_)
        box(m['wall'],c,top/2,cz,bx-1.2,top,id_+1.2)
    ox,oz,ix,iz=w/2,d/2,iw/2,id_/2
    for a,b,n in [((cx-ox,cz+oz),(cx+ox,cz+oz),(0,1)),((cx+ox,cz-oz),(cx-ox,cz-oz),(0,-1)),
                   ((cx+ox,cz+oz),(cx+ox,cz-oz),(1,0)),((cx-ox,cz-oz),(cx-ox,cz+oz),(-1,0))]:
        length=np.linalg.norm(np.array(a)-b)
        school_grid(m,a,b,.4,top-.4,floors,max(3,round(length/4.5)),n)
    # These are physical open galleries, not opaque curtain walls.
    pitch=top/floors
    for side in (-1,1):
        for level in range(floors):
            y=level*pitch
            box(m['wall'],cx,y+.11,cz+side*iz,iw+.22,.22,2.8)
            box(m['wall'],cx+side*ix,y+.11,cz,2.8,.22,id_+.22)
            rail(m,(cx-ix,cz+side*(iz-1.4)),(cx+ix,cz+side*(iz-1.4)),y+.22)
            rail(m,(cx+side*(ix-1.4),cz-iz),(cx+side*(ix-1.4),cz+iz),y+.22)
        for pos in np.linspace(-ix,ix,max(3,round(iw/5))):
            box(m['wall'],cx+pos,top/2,cz+side*iz,.4,top,.4)
        for pos in np.linspace(-iz,iz,max(3,round(id_/5))):
            box(m['wall'],cx+side*ix,top/2,cz+pos,.4,top,.4)
        # Recessed classroom doors/windows behind the accessible galleries.
        for level in range(floors):
            y=level*pitch+pitch*.49
            box(m['concrete'],cx,y,cz+side*(iz+.58),iw,pitch-.28,.08)
            box(m['concrete'],cx+side*(ix+.58),y,cz,.08,pitch-.28,id_)
            for x in np.arange(-ix+2,ix-1,4.8):
                box(m['glass'],cx+x,y,cz+side*(iz+.52),2.6,pitch*.64,.055)
            for z in np.arange(-iz+2,iz-1,4.8):
                box(m['glass'],cx+side*(ix+.52),y,cz+z,.055,pitch*.64,2.6)
    if roof:roof_ring(m,cx,cz,w,d,iw,id_,top+.28)


def teaching4():
    m=materials()
    # One official building number encompasses the two north secondary wings,
    # two lower primary-school courts and the central six-arts connection.
    # Dimensions are rounded research readings, not reproduced source vectors.
    ring(m,-37,-41,72,58,46,33.34,6,21.85)
    ring(m,37,-41,72,58,46,33.34,6,21.85)
    box(m['wall'],0,8.8,-64,6,17.6,12)
    box(m['roof'],0,17.9,-64,6.8,.24,12.8)
    ring(m,-40,37,65,62,40,39,5,17.9)
    ring(m,40,37,65,62,40,39,5,17.9)
    # A real, open central court and its lower linking roofs.
    # Keep the north-south public axis and courtyard voids open.
    for z,d in [(-8,16),(60,16)]:
        box(m['concrete'],0,-1.5,z,20,3,d)
        for x in (-8,8):box(m['wall'],x,7,z,4,14,d-1)
        # The documented public axis remains a real, ground-level opening.
        box(m['wall'],0,11,z,12,6,d-1)
        box(m['roof'],0,14.3,z,21,.32,d+1)
        for xx in (-10,10):
            wall_grid(m,(xx,z-d/2),(xx,z+d/2),.4,13.5,4,4,(1 if xx>0 else -1,0))
    for x in (-10,10):
        box(m['concrete'],x,-1.5,27,3,3,55)
        box(m['wall'],x,6.8,27,2.5,13.6,55)
        box(m['roof'],x,14.0,27,3.2,.3,55)
    roof_ring(m,0,29,26,84,17,58,14.3)
    return m


def highschool5():
    m=materials();ring(m,0,0,59,61,35.5,33.28,6,21.85)
    return m


def photo_references():
    return [
      {'descriptionUrl':GAL,'imageUrl':'https://www.tygx.com/bocupload/2025/10/23/17612025776656wi3q5.jpg',
       'sourceType':'camera-photo','viewType':'ground','captureDate':'2025-07-11',
       'dateEvidence':'Original Canon JPEG ExifIFD DateTimeOriginal and DateTimeDigitized=2025:07:11 17:30:55; XMP CreateDate agrees.',
       'viewHeightEvidence':'Ground courtyard view; actual camera height unknown, no AGL claim.',
       'observation':'Hemu red masonry courtyard with open galleries, metal railings and a large reversing stair. Both 4# and 5# have six-storey courts; the photo cannot yet be bound uniquely to either building. Campus-level material reference only.',
       'imageSha256':sha(ROOT/'raw-sources/hangzhou/yuhang/tianyuan-2027/campus-132-1.jpg'),
       'certifiesSpecificBuilding':False},
      {'descriptionUrl':ARCHINA,'imageUrl':json.loads((RAW/'hemu-archina-project-images.json').read_text())[18],
       'sourceType':'camera-photo','viewType':'oblique-aerial','captureDate':None,
       'dateEvidence':'The article is dated 2025-09-02, but the original photo has no retained capture metadata. Publication date is not used as a capture date.',
       'viewHeightEvidence':'Actual oblique aerial camera, height above ground unknown.',
       'observation':'Actual south-facing campus photograph independently identifies 4# by its connected primary/secondary courts and central front axis, 5# as the separate square high-school court east of 4#, the red shallow hip roofs, gridded facades and physical open galleries.',
       'imageSha256':sha(RAW/'hemu-archina-18.jpg'),'certifiesSpecificBuilding':True,
       'usage':'Historical/undated supplementary exterior identity and massing; no recent certification. No source pixels included.'}]


def main():
    ground=RasterGrid(json.loads((ROOT/'raw-sources/hangzhou/metro/raster/ground-controlled.json').read_text()))
    reg=json.loads((RAW/'hemu-site-plan-registration.json').read_text())
    entries=[]
    for slug,num,name,w,d,fn in [
       ('tianyuan-hemu-connected-teaching',4,'天元公学和睦校区整体教学楼（4号楼）',148,145,teaching4),
       ('tianyuan-hemu-highschool',5,'天元公学和睦校区高中教学楼（5号楼）',59,61,highschool5)]:
        loc=reg['buildings'][str(num)]
        path=REGION/'landmarks'/f'{slug}.glb'
        write_glb(path,list(fn().values()),scene_name=slug);disable_unsourced_emission(path)
        info=inspect_glb_provenance(path)
        if info['bytes']>8_000_000 or info['triangles']>160_000:raise ValueError(f'{slug} exceeds budget: {info}')
        entry={'id':slug,'name':name,'nameEn':name,'category':'civic','file':f'landmarks/{slug}.glb',
          'lon':loc['lon'],'lat':loc['lat'],'baseAltM':round(ground.sample(loc['lon'],loc['lat']),3),
          'heightM':23.58,'floors':6,'yawDeg':reg['yawDeg'],'scale':1,'cutoutRadiusM':.25,'replacesOsmIds':[],
          'qualityTier':'procedural-footprint','countsTowardBuildingCoverage':True,'independentBuildingId':f'tianyuan-hemu-official-building-{num}',
          'author':'TheWorld Contributors','license':'CC-BY-4.0','generator':'pipeline/refine_yuhang_tianyuan_hemu_2027.py',
          'stats':info,'focusDistanceM':250 if num==4 else 135,'focusPitchDeg':35,'focusYawDeg':150,
          'placementReviewStatus':'official-asbuilt-plan-aligned-to-osm-site-boundary',
          'description':'2025年官方竣工总图与实际外景支持的教学楼工作模型；近期庭院照片的独栋楼号待核，不计近期实拍精修配额。'}
        entries.append(entry)
        audit={'officialName':name,'architecturalHeightM':23.58,'floors':6,'photoReviewDate':REVIEW,
          'recentPhotoVerified':False,'photoReferences':[photo_references()[0]],
          'historicalPhotoReferences':[photo_references()[1]],'keyFeaturesVerified':[],
          'structuralSystem':'Concrete room wings surrounding open courts, terracotta/red envelope, shallow red metal pitched roofs.',
          'observedFeatures':['官方竣工总图的独立栋号、教学功能、院落/连接关系和最高六层。','实际航拍的红色浅坡屋顶、通透院落、实体窗框及内院廊道。'],
          'modelAssumptions':['造型采用原创建筑参数，不嵌入图纸像素，也不逐线复制原始矢量图。',
             '总图为杭州坐标系、1985国家高程；图中H为绝对顶标高，建筑模型高度采用H约28.88m与地面约5.30m的差作相对估算23.58m，未宣称等于许可建筑高度。',
             '场景基底沿用杭州统一受控地形；因1985国家高程与地形垂直基准未完整转换，模型向下延伸3m。',
             '位置由真实竣工图与OSM校园边界作局部拟合，误差及点位见raw registration；未宣称测绘级WGS84转换。',
             '窗格宽度、栏杆间距、廊道深度、局部坡屋顶坡度为有外景支持的合理近似；未编造校名牌或夜景灯带。',
             '未将尚未定位的近期照片折返楼梯复制到所有院落。该细节与独栋认证继续待核。',
             'cutoutRadiusM=0.25仅提供非空位置提示；当前OSM源校园内无building足迹，不删除校园边界或相邻建筑。'],
          'nightLighting':{'signature':'No verified night lighting; emissive factors explicitly zero.',
             'supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
          'referenceSources':[ASBUILT,ARCHINA,GAL,'https://www.openstreetmap.org/way/1315717904'],
          'spatialAudit':{'sourceCampusId':'way/1315717904','officialBuildingNumber':num,'sourcePlan':ASBUILT,
             'sourcePlanSha256':sha(PLAN/'asbuilt-drawing.pdf'),'status':'boundary-alignment-reviewed-provisional',
             'placementUncertaintyM':reg['estimatedPlacementUncertaintyM'],'registrationFile':str((RAW/'hemu-site-plan-registration.json').relative_to(ROOT)),
             'sourceFootprintAvailability':'Official as-built facts available; no OSM building polygon in pinned or 2026-12-31 regional source.'}}
        dossier={'schemaVersion':'theworld.building/v1','regionId':'asia/china/zhejiang/hangzhou/yuhang','slug':slug,'name':name,
            'qualityStatus':'procedural','modelArtifact':info,'architecturalAudit':audit,
            'provenance':{'generator':entry['generator'],'geometry':'Original parameter geometry from factual measurements in the official completion survey and independently inspected real exterior views; reference images/vectors are not embedded.'}}
        save(REGION/'building'/f'{slug}.json',dossier)
        print(slug,json.dumps(info,ensure_ascii=False))
    save(RAW/'hemu-entries.json',entries)


if __name__=='__main__':main()
