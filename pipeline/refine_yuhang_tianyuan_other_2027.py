#!/usr/bin/env python3
"""Photo-informed West Station school models; Hemu remains a placement review.

The West Station campus has no OSM building footprints in either the pinned
city source or the 2026-12-31 Zhejiang PBF. The two original models below use
independently authored dimensions and a georeferenced public site-plan anchor.
They are explicitly provisional, never recent-photo quota certificates.
No reference image pixels are embedded in the models.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np

from build_region import RasterGrid
from gltf_util import MeshBuilder, write_glb
from sync_building_provenance import inspect_glb_provenance

ROOT = Path(__file__).resolve().parents[1]
REGION = ROOT / 'asia/china/zhejiang/hangzhou/yuhang'
RAW = ROOT / 'raw-sources/hangzhou/yuhang/tianyuan-other-2027'
REVIEW = '2027-01-01'
WEST = 'https://www.tagold.net/projects/tianyuan-gongxue-west-station/'
EIA = 'https://www.zjshjkj.com/uploadfile/upfiles/2022061717031862ac435610fcf.pdf'
HEMU = 'https://www.tagold.net/projects/tianyuan-gongxue-hemu-campus/'


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def materials():
    return {
        'wall': MeshBuilder('mat_stone_travertine_warm', base_color=(.66, .24, .21, 1)),
        'glass': MeshBuilder('mat_glass_clear_structural', base_color=(.37, .43, .44, 1)),
        'metal': MeshBuilder('mat_metal_anodized_silver', base_color=(.22, .24, .25, 1)),
        'roof': MeshBuilder('mat_metal_champagne_bronze', base_color=(.55, .16, .18, 1)),
        'stone': MeshBuilder('mat_stone_granite_plaza', base_color=(.61, .59, .56, 1)),
        'concrete': MeshBuilder('mat_concrete_architectural', base_color=(.63, .60, .56, 1)),
    }


def box(mesh, x, y, z, w, h, d):
    if min(w, h, d) <= 0:
        raise ValueError('Non-positive component size')
    mesh.add_box(x, y, z, w, h, d, cap_bottom=True)


def wall_grid(m, a, b, y0, height, floors, bays, normal, glass_ratio=.66):
    """Real-depth openings and continuous piers; normals point away from rooms."""
    a, b, normal = np.array(a, float), np.array(b, float), np.array(normal, float)
    length = float(np.linalg.norm(b-a))
    direction = (b-a)/length
    along_x = abs(direction[0]) > .8
    step, pitch = height/floors, length/bays

    def component(mesh, p, y, length, h, depth):
        w, d = (length, depth) if along_x else (depth, length)
        box(mesh, p[0], y, p[1], w, h, d)

    # Continuous red piers and distinct floor spandrels leave actual holes.
    pier = pitch*(1-glass_ratio)
    for i in range(bays+1):
        p = a+direction*(i*pitch)
        component(m['wall'], p-normal*.29, y0+height/2, pier, height, .64)
    for row in range(floors+1):
        y = y0+row*step
        component(m['wall'], (a+b)/2-normal*.27, y, length+pier, .64, .68)
    for row in range(floors):
        low, high = y0+row*step+.38, y0+(row+1)*step-.36
        for i in range(bays):
            p = a+direction*((i+.5)*pitch)
            opening = pitch-pier
            component(m['glass'], p-normal*.49, (low+high)/2, opening-.04, high-low, .05)
            # Independent reveal liners, frame jambs and horizontal rails.
            for side in (-1, 1):
                edge = p+direction*side*(opening/2-.055)
                component(m['metal'], edge-normal*.26, (low+high)/2, .085, high-low, .51)
            for yy in (low+.045, (low+high)/2, high-.045):
                component(m['metal'], p-normal*.42, yy, opening, .075, .12)
            component(m['metal'], p-normal*.42, (low+high)/2, .065, high-low, .12)


def quad(mesh, *points):
    mesh.add_quad(*points)


def up_quad(mesh, *points):
    vertices = np.asarray(points, float)
    if np.cross(vertices[1]-vertices[0], vertices[2]-vertices[0])[1] < 0:
        vertices = vertices[::-1]
    mesh.add_quad(*vertices)


def roof_hip(m, width, depth, eave_y, peak_y):
    """The observed broad, shallow red hipped roof; no invented crown/spire."""
    x, z = width/2, depth/2
    ridge = max(0, (width-depth)*.5)
    if ridge < .1:
        ridge = width*.16
    a, b = (-ridge, peak_y, 0), (ridge, peak_y, 0)
    corners = [(-x,eave_y,-z),(x,eave_y,-z),(x,eave_y,z),(-x,eave_y,z)]
    m['roof'].add_mesh(np.array([corners[0],a,b,corners[1]]), np.array([0,1,2,0,2,3]))
    m['roof'].add_mesh(np.array([corners[2],b,a,corners[3]]), np.array([0,1,2,0,2,3]))
    m['roof'].add_mesh(np.array([corners[1],b,corners[2]]), np.array([0,1,2]))
    m['roof'].add_mesh(np.array([corners[3],a,corners[0]]), np.array([0,1,2]))
    for zz in (-z,z):box(m['roof'],0,eave_y-.14,zz,width,.28,.32)
    for xx in (-x,x):box(m['roof'],xx,eave_y-.14,0,.32,.28,depth)
    # Seams follow each actual sloped sheet plane.
    for xx in np.linspace(-ridge,ridge,27):
        for side in (-1,1):
            beam(m['roof'],(xx,eave_y,side*z),(xx,peak_y-.045,0),.042)


def beam(mesh, a, b, radius=.05):
    a,b=np.asarray(a,float),np.asarray(b,float)
    axis=b-a; axis/=np.linalg.norm(axis)
    u=np.cross(axis,[0,1,0])
    if np.linalg.norm(u)<.1:u=np.cross(axis,[1,0,0])
    u=u/np.linalg.norm(u)*radius;v=np.cross(axis,u)
    ca=[a-u-v,a+u-v,a+u+v,a-u+v]
    cb=[b-u-v,b+u-v,b+u+v,b-u+v]
    for i in range(4):quad(mesh,ca[i],cb[i],cb[(i+1)%4],ca[(i+1)%4])


def entry_plaza(m, width, front_z):
    for i in range(4):
        box(m['stone'],0,-.12+i*.12,front_z+2.6-i*.38,width*.6,.22,2.9-i*.45)
    for xx in (-width*.28,width*.28):
        box(m['metal'],xx,4.9,front_z+1.15,.16,.16,3.0)
        box(m['metal'],xx,2.48,front_z+2.55,.16,4.7,.16)
    box(m['roof'],0,5.02,front_z+1.4,width*.62,.2,3.3)


def tower():
    m=materials();w,d=36.0,32.0
    box(m['concrete'],0,-1.45,0,w+.8,3.1,d+.8)
    box(m['wall'],0,39.1,0,w-1.4,78.2,d-1.4)
    # The core is behind the pane plane, so the brick frame recess remains real.
    for a,b,n,bays in [((-w/2,d/2),(w/2,d/2),(0,1),10),
                        ((w/2,-d/2),(-w/2,-d/2),(0,-1),10),
                        ((w/2,d/2),(w/2,-d/2),(1,0),9),
                        ((-w/2,-d/2),(-w/2,d/2),(-1,0),9)]:
        wall_grid(m,a,b,5.0,72.8,14,bays,n)
        wall_grid(m,a,b,78.0,9.1,2,bays*2,n,.86)
    # Ground-level entrances and a continuous sheltered perimeter.
    for xx in np.linspace(-w/2+2,w/2-2,8):
        box(m['glass'],xx,2.4,d/2-.49,3.1,4.5,.06)
        box(m['wall'],xx-1.78,2.5,d/2-.28,.42,5,.64)
    box(m['roof'],0,5.05,d/2+.16,w+.5,.3,.8)
    roof_hip(m,w+2.2,d+2.2,87.4,91.25)
    entry_plaza(m,w,d/2)
    return m


def courtyard():
    m=materials();outer,inner=60.,34.;body=32.6
    # Four source-plan wings; the central court stays open to the sky.
    bar=(outer-inner)/2
    for zz in (-1,1):
        box(m['concrete'],0,-1.45,zz*(inner/2+bar/2),outer,3.1,bar)
        box(m['wall'],0,body/2,zz*(inner/2+bar/2),outer-1.3,body,bar-1.3)
    for xx in (-1,1):
        box(m['concrete'],xx*(inner/2+bar/2),-1.45,0,bar,3.1,inner)
        box(m['wall'],xx*(inner/2+bar/2),body/2,0,bar-1.3,body,inner+1.3)
    o,i=outer/2,inner/2
    for a,b,n,bays in [((-o,o),(o,o),(0,1),16),((o,-o),(-o,-o),(0,-1),16),
                        ((o,o),(o,-o),(1,0),16),((-o,-o),(-o,o),(-1,0),16),
                        ((-i,i),(-i,-i),(1,0),9),((i,-i),(i,i),(-1,0),9),
                        ((i,i),(-i,i),(0,-1),9),((-i,-i),(i,-i),(0,1),9)]:
        wall_grid(m,a,b,.45,31.7,9,bays,n,.65)
    # Eight sloped roof strips with a square ridge and an open court.
    e,r,h=(31.,23.5,16.)
    for s in (-1,1):
        up_quad(m['roof'],(-e,32.9,s*e),(e,32.9,s*e),(r,34.46,s*r),(-r,34.46,s*r))
        up_quad(m['roof'],(-r,34.46,s*r),(r,34.46,s*r),(h,32.9,s*h),(-h,32.9,s*h))
        up_quad(m['roof'],(s*e,32.9,e),(s*e,32.9,-e),(s*r,34.46,-r),(s*r,34.46,r))
        up_quad(m['roof'],(s*r,34.46,r),(s*r,34.46,-r),(s*h,32.9,-h),(s*h,32.9,h))
    # Roof apertures visible in the source photo are simple glass skylights.
    for xx in np.linspace(-20,20,11):
        box(m['glass'],xx,33.7,-23.5,1.25,.08,1.8)
    entry_plaza(m,outer,o)
    return m


def disable_unsourced_emission(path):
    data=path.read_bytes();length=struct.unpack_from('<I',data,12)[0]
    doc=json.loads(data[20:20+length]);tail=data[20+length:]
    for material in doc.get('materials',[]):
        material['emissiveFactor']=[0,0,0]
        material.pop('emissiveTexture',None)
    text=json.dumps(doc,separators=(',',':')).encode();text+=b' '*((-len(text))%4)
    path.write_bytes(struct.pack('<4sII',b'glTF',2,20+len(text)+len(tail))+struct.pack('<II',len(text),0x4e4f534a)+text+tail)


def photo():
    path=RAW/'west-tagold-0.jpg'
    return {
        'descriptionUrl':WEST,'imageUrl':json.loads((RAW/'west-tagold-images.json').read_text())[0],
        'sourceType':'camera-photo','viewType':'drone','captureDate':'2025-01-15',
        'dateEvidence':'Original DJI JPEG ExifIFD DateTimeOriginal and DateTimeDigitized both 2025:01:15 15:04:08; image metadata inspected directly.',
        'viewHeightEvidence':'DJI FC3582 exterior oblique camera; GPS altitude is negative and lacks a reliable local datum. Actual height above ground is unknown; no <=100m claim.',
        'observation':'The west-station campus tall red tower has two visible gridded brick facades, recessed rectangular windows, a taller glazed crown and a broad shallow red hipped roof. The lower courtyard building and red roof/skylights are visible in front and at left.',
        'imageSha256':sha(path),'usage':'Reference-only visual facts. Original image pixels are not included in a model or texture.',
    }


def plan_anchors():
    """Manual review points, not a surveyed or certified building footprint.

    Pixel coordinates refer to page 29 rendered at 1698 by 2400 pixels. The
    four control points align the published I-07 campus outline with the OSM
    school polygon. Roof centres are approximate reading points. This makes
    the estimated registration reviewable without claiming measurement.
    """
    control=[((918,285),(119.9728788,30.2893307)),
             ((1226,228),(119.9745124,30.2896398)),
             ((1226,1083),(119.97465,30.2867174)),
             ((940,1128),(119.9729423,30.2863163))]
    # Homography in a metre-like translated geographic plane avoids the
    # cancellation of raw longitude values near 120 degrees.
    origin=np.array([119.973,30.288]);scales=np.array([96000.,111000.])
    a=[];b=[]
    for (x,y),ll in control:
        east,north=(np.array(ll)-origin)*scales
        a.extend([[x,y,1,0,0,0,-east*x,-east*y],
                  [0,0,0,x,y,1,-north*x,-north*y]])
        b.extend([east,north])
    h=np.r_[np.linalg.solve(np.array(a),np.array(b)),1.].reshape(3,3)
    result={}
    for slug,pixel in [('tianyuan-west-tianyuan-tower',(1146,365)),
                       ('tianyuan-west-courtyard-building',(1000,350))]:
        q=h@[*pixel,1];xy=q[:2]/q[2];ll=origin+xy/scales
        result[slug]={'lon':float(ll[0]),'lat':float(ll[1]),'sourcePlanPixel':list(pixel)}
    save(RAW/'west-site-plan-registration.json',{
        'source':EIA,'sourcePdfSha256':sha(RAW/'west-eia-2022.pdf'),'sourcePage':29,
        'renderedPixelSize':[1698,2400],'controlPoints':[{'planPixel':list(p),'osmCampusWgs84':list(ll)} for p,ll in control],
        'buildingApproximateAnchors':result,'sourceCampusId':'way/1160646541',
        'status':'manual-estimate-pending-independent-building-footprint',
        'estimatedPlacementUncertaintyM':15,'note':'Control points and roof centre reading points are approximate. The diagram is a 2022 proposal, not an as-built survey. No building identity or refinement quota is certified by this transform.'})
    return result


def main():
    ground=RasterGrid(json.loads((ROOT/'raw-sources/hangzhou/metro/raster/ground-controlled.json').read_text()))
    anchors=plan_anchors()
    specs=[('tianyuan-west-tianyuan-tower','天元公学西站校区天元楼（1号楼）',91.25,17,tower),
           ('tianyuan-west-courtyard-building','天元公学西站校区庭院教学楼（2号楼）',34.46,9,courtyard)]
    entries=[]
    for slug,name,height,floors,builder in specs:
        lon,lat=anchors[slug]['lon'],anchors[slug]['lat']
        path=REGION/'landmarks'/f'{slug}.glb';path.parent.mkdir(parents=True,exist_ok=True)
        write_glb(path,list(builder().values()),scene_name=slug)
        disable_unsourced_emission(path)
        info=inspect_glb_provenance(path)
        if info['bytes']>8_000_000 or info['triangles']>160_000:raise ValueError('Landmark exceeds budget')
        entry={'id':slug,'name':name,'nameEn':name,'category':'civic','file':f'landmarks/{slug}.glb',
               'lon':lon,'lat':lat,'baseAltM':round(ground.sample(lon,lat),3),'heightM':height,'floors':floors,
               'yawDeg':12.0,'scale':1,'cutoutRadiusM':0.25,'replacesOsmIds':[],
               'qualityTier':'procedural-footprint','countsTowardBuildingCoverage':True,
               'independentBuildingId':slug,'author':'TheWorld Contributors','license':'CC-BY-4.0',
               'generator':'pipeline/refine_yuhang_tianyuan_other_2027.py','stats':info,
               'focusDistanceM':220 if height>50 else 155,'focusPitchDeg':20,'focusYawDeg':145,
               'placementReviewStatus':'provisional-public-site-plan-georeference',
               'description':'实拍支持的原创建筑工作模型；单栋位置与平面尺寸仍待更精确来源复核，不计近期实拍精修配额。'}
        entries.append(entry)
        audit={'officialName':name,'architecturalHeightM':height,'floors':floors,
               'photoReviewDate':REVIEW,'recentPhotoVerified':False,'photoReferences':[photo()],
               'structuralSystem':'Red terracotta clad concrete school building; gridded recessed openings and a red shallow hipped roof.',
               'keyFeaturesVerified':[],'observedFeatures':['2025-01-15真实外景的红色格栅立面、内凹窗洞、顶部玻璃层与红色浅坡屋顶。'],
               'modelAssumptions':['尚无真实OSM building足迹。经核对2026-12-31全量浙江PBF，学校与青少年中心范围仍无building轮廓。不得把school边界当作建筑替换ID。',
                   '位置、朝向与长宽由公开2022环评总平面与OSM校园边界作参数配准，尚未取得测量级单栋足迹；1号楼36×32m、2号楼60m外方/34m内院为可复审估算，非实测值。',
                   '楼高/楼层采用幕墙承包方已交付工程记录：1号楼91.25m/17层，2号楼34.46m/9层；未把和睦校区94.5m/19层混入。',
                   '背面立面、窗格净尺寸、坡屋顶坡度和机电细节未逐项测量；模型只作为placement和architectural review工作预览。',
                   'cutoutRadiusM=0.25仅提供非空登记位置提示，不挖除校园或邻楼；不存在可替换的源建筑，replacesOsmIds保留空列表。'],
               'nightLighting':{'signature':'No verified night-lighting programme; model emission explicitly disabled.','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
               'referenceSources':[WEST,EIA,'https://www.openstreetmap.org/way/1160646541'],
               'spatialAudit':{'status':'pending-precise-independent-building-footprint','sourceCampusId':'way/1160646541',
                   'sourcePlan':EIA,'sourcePlanPage':29,'estimatedPlacementUncertaintyM':15,
                   'replacementReview':'No valid mapped building lies inside the West Station campus in the pinned and 2026-12-31 PBF inventories; no radius-based building deletion.'}}
        dossier={'schemaVersion':'theworld.building/v1','regionId':'asia/china/zhejiang/hangzhou/yuhang','slug':slug,
                 'name':name,'qualityStatus':'procedural','modelArtifact':info,'architecturalAudit':audit,
                 'provenance':{'generator':entry['generator'],'geometry':'Original parameter geometry derived from published dimensions, a public site plan and independently inspected actual photo; no photo pixels embedded.'}}
        save(REGION/'building'/f'{slug}.json',dossier)
        print(slug,json.dumps(info,ensure_ascii=False))
    save(RAW/'entries.json',entries)
    save(RAW/'hemu-pending-review.json',{
        'id':'tianyuan-hemu-campus','name':'天元公学和睦校区','status':'pending-independent-building-identity-and-footprint',
        'sourceCampusId':'way/1315717904','sourceBoundaryOnly':True,'registeredAssets':[],
        'currentEvidence':{'sourcePhoto':'https://www.tygx.com/ajax/scenery_ajax/132','originalImage':'https://www.tygx.com/bocupload/2025/10/23/17612025776656wi3q5.jpg',
          'captureDate':'2025-07-11','dateEvidence':'Original Canon JPEG ExifIFD DateTimeOriginal=2025:07:11 17:30:55',
          'sourceType':'camera-photo','viewType':'ground','observation':'Outdoor six-storey red masonry courtyard, open galleries, dark metal railings and prominent zigzag stairs; exact independent building number remains unknown.'},
        'officialHeightReference':HEMU,'verifiedHeightM':94.5,'verifiedFloors':19,
        'limits':['The height reference belongs to the separate Hemu 1# Tianyuan tower, not the pictured courtyard or West Station 1# tower.',
                  'The 2025 handover article mixes renderings with actual interior/playing-field photography; renders were excluded from exterior photographic evidence.',
                  'No detailed tower or courtyard model is placed until its real footprint/identity and suitable exterior photographs are cross-checked.'],
        'countsTowardBuildingCoverage':False})


if __name__=='__main__':main()
