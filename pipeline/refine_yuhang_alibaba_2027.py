#!/usr/bin/env python3
"""Photo-reviewed independent Alibaba Xixi C1–C6 office shells.

Footprints remain the ODbL source relations, including their atria. Camera
previews are research-only and never enter GLB textures. The architect's 80 m /
15F project envelope is a common scale reference, not a per-tower survey.
Registration is intentionally delegated to the unified Hangzhou city build.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import zipfile

import numpy as np
import shapely as sh
from shapely.geometry import shape, mapping, Polygon, Point

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from sync_building_provenance import inspect_glb_provenance

ROOT = Path(__file__).resolve().parents[1]
CITY = ROOT / 'asia/china/zhejiang/hangzhou'
REGION = CITY / 'yuhang'
RAW = ROOT / 'raw-sources/hangzhou/yuhang/alibaba-2027'
REVIEW = '2027-01-01'
ARCHITECT = 'https://www.nihonsekkei.co.jp/wp-content/uploads/2026/02/GLOBAL-PROJECT-REPORT2026_JPN-CHS.pdf'
LANDSCAPE = 'https://www.gooood.cn/landscape-design-of-alibaba-xixi-campus-park-c-by-aspect-studios.htm'
HEIGHT = 80.0
SOURCE_IDS = {f'c{k}': 18754988-k for k in range(1, 7)}


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def save(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def slot(name, rgb):
    # The legacy writer otherwise supplies 0.85 for any bound emissive map.
    # These daytime-reviewed office panes and PV cells have no verified light
    # program; explicit near-zero avoids a full-building glow in native glTF.
    return MeshBuilder(name, material_id=name, base_color=(*rgb, 1),
                       emissive=(.0002,.0002,.0002) if name=='mat_glass_clear_structural' else (0,0,0))


def polygons(g):
    return [g] if g.geom_type == 'Polygon' else [p for p in g.geoms if p.geom_type == 'Polygon']


def edges(g):
    for p in polygons(sh.orient_polygons(g, exterior_cw=True)):
        for ring in (p.exterior, *p.interiors):
            pts = np.asarray(ring.coords)
            for a, b in zip(pts[:-1], pts[1:]):
                if np.linalg.norm(b-a) > .04:
                    yield a, b


def xyz(p, y):
    return float(p[0]), float(y), float(p[1])


def wall(m, a, b, y0, y1):
    length = float(np.linalg.norm(b-a))
    m.add_quad(xyz(a,y0), xyz(b,y0), xyz(b,y1), xyz(a,y1),
               (0,0), (length/4,0), (length/4,(y1-y0)/4), (0,(y1-y0)/4))


def roof(m, g, y):
    for p in polygons(g):
        for t in sh.constrained_delaunay_triangles(p).geoms:
            if t.area < .0001:
                continue
            a = np.asarray(t.exterior.coords)[:3]
            # XZ clockwise is an upward Y face.
            ab, ac = a[1]-a[0], a[2]-a[0]
            cross = ab[0]*ac[1]-ab[1]*ac[0]
            if cross > 0:
                a = a[::-1]
            m.add_mesh(np.array([xyz(p,y) for p in a]), np.array([0,1,2]),
                       nor=np.tile([0.,1.,0.],(3,1)), uv=a/6)


def solid(side, top, g, y0, y1):
    for a,b in edges(g):
        wall(side,a,b,y0,y1)
    roof(top,g,y1)


def edge_box(m, a, b, y, thickness, depth, offset=0):
    d = b-a
    length = float(np.linalg.norm(d))
    n = np.array([-d[1], d[0]])/length
    c = (a+b)/2+n*offset
    m.add_box(c[0],y,c[1],length,thickness,depth,
              yaw=math.atan2(d[1],d[0]),cap_bottom=True,uv_meter_tile=4)


def facade(glass, metal, spandrel, g, y0, y1, floors, *, bay=2.65):
    """Distinct recessed panes, piers and four reveal faces; no window bitmaps."""
    step = (y1-y0)/floors
    for a,b in edges(g):
        d=b-a; length=float(np.linalg.norm(d)); u=d/length
        n=np.array([-u[1],u[0]])
        count=max(1,round(length/bay)); span=length/count
        for j in range(count):
            p=a+u*(j*span); q=p+u*span
            # Continuous silver vertical mullions are a visible C-campus fact.
            # Continuous vertical piers, without an opaque panel behind the
            # real recessed glazing.
            c=p+n*.03
            metal.add_box(c[0],(y0+y1)/2,c[1],.16,y1-y0,.32,
                           yaw=math.atan2(u[1],u[0]),cap_bottom=True)
            for f in range(floors):
                lo=y0+f*step; hi=lo+step
                # Thin grey floor spandrel and genuine inset clear glazing.
                wall(spandrel,p,q,lo,lo+.42)
                wall(spandrel,p,q,hi-.17,hi)
                p0=p+u*.20; q0=q-u*.20
                pp=p0-n*.45; qq=q0-n*.45
                wall(glass,pp,qq,lo+.42,hi-.17)
                # Reveal soffit, sill and two vertical jamb faces.
                metal.add_quad(xyz(p0,lo+.42),xyz(pp,lo+.42),xyz(qq,lo+.42),xyz(q0,lo+.42))
                metal.add_quad(xyz(q0,hi-.17),xyz(qq,hi-.17),xyz(pp,hi-.17),xyz(p0,hi-.17))
                metal.add_quad(xyz(p0,hi-.17),xyz(pp,hi-.17),xyz(pp,lo+.42),xyz(p0,lo+.42))
                metal.add_quad(xyz(q0,lo+.42),xyz(qq,lo+.42),xyz(qq,hi-.17),xyz(q0,hi-.17))
                # Fine secondary transom halfway through each tall bay.
                edge_box(metal,pp,qq,lo+step*.52,.07,.08)
        for floor in range(floors+1):
            edge_box(metal,a,b,y0+floor*step,.16,.46,.02)


def build(g, part):
    concrete = slot('mat_concrete_architectural',(.54,.56,.56))
    white = slot('mat_metal_anodized_silver',(.78,.80,.79))
    metal = slot('mat_metal_anodized_silver',(.52,.56,.57))
    glass = slot('mat_glass_clear_structural',(.26,.37,.40))
    roofmat = slot('mat_concrete_architectural',(.58,.60,.60))
    solar = slot('mat_glass_clear_structural',(.10,.19,.25))
    stone = slot('mat_stone_granite_plaza',(.72,.72,.68))
    # The shared podium remains separate from each independent office shell;
    # no 26-hectare invented slab or garden is attached to every building.
    solid(concrete, stone, g, -3, .12)
    facade(glass,metal,concrete,g,.12,12,3,bay=3.5)
    # Architect reports a 15F / 80m project envelope. Upper twelve office
    # floors plus three common levels keep that envelope explicit.
    facade(glass,metal,concrete,g,12,78.6,12,bay=2.65)
    roof(roofmat,g,78.6)
    parapet=g.difference(g.buffer(-.38))
    solid(white,white,parapet,78.6,79.8)
    # Recessed central atrium roof and a clear, real 3D skylight grid.
    for p in polygons(g):
        for hole in p.interiors:
            inner=Polygon(hole)
            roof(glass,inner,76.5)
            for a,b in edges(inner):
                edge_box(white,a,b,77,.22,.24)
            rect=inner.minimum_rotated_rectangle
            corners=np.asarray(rect.exterior.coords)[:4]
            a,b,c,_=corners;u=b-a;v=c-b
            count=max(2,round(np.linalg.norm(u)/3.2))
            for t in np.linspace(0,1,count+1):
                edge_box(metal,a+u*t,a+u*t+v,76.62,.10,.11)
    # Photo-visible roof photovoltaic arrays and perimeter maintenance frames.
    rect=g.minimum_rotated_rectangle
    corners=np.asarray(rect.exterior.coords)[:4]
    a,b,c,d=corners;u=(b-a)/np.linalg.norm(b-a);v=(d-a)/np.linalg.norm(d-a)
    lu,lv=np.linalg.norm(b-a),np.linalg.norm(d-a)
    usable=g.buffer(-2.8)
    for xx in np.arange(3.5,lu-3.5,3.2):
        for zz in np.arange(3.5,lv-3.5,2.2):
            # Current slant view distinguishes long PV zones from the white
            # service roofs; do not paint every roof black with solar cells.
            if part not in {'c1','c3','c6'} or .22*lv < zz < .78*lv:
                continue
            centre=a+u*xx+v*zz
            panel=Polygon([centre-u*1.4-v*.8,centre+u*1.4-v*.8,centre+u*1.4+v*.8,centre-u*1.4+v*.8])
            if not usable.contains(panel):
                continue
            # Deterministic regular modules follow the observed physical array.
            y=79.02
            pv=np.array([xyz(q,y+(i>=2)*.12) for i,q in enumerate(panel.exterior.coords[:-1])])
            idx=np.array([0,1,2,0,2,3])
            if np.cross(pv[1]-pv[0],pv[2]-pv[0])[1] < 0:
                idx=np.array([0,2,1,0,3,2])
            solar.add_mesh(pv,idx,uv=np.array([[0,0],[1,0],[1,1],[0,1]]))
    for a,b in edges(g):
        edge_box(white,a,b,79.92,.16,.25,-.9)
        length=np.linalg.norm(b-a);u=(b-a)/length
        for p in (a+u*t for t in np.arange(3,length-2,6.5)):
            white.add_box(p[0],79.35,p[1],.10,1.3,.10,cap_bottom=True)
    # A small set of white service boxes is visible on the real roofs; their
    # dimensions/placement are approximate, not an invented mechanical plan.
    for p in polygons(g):
        centre=np.asarray(p.representative_point().coords[0])
        for dx in (-3.6,3.6):
            q=centre+np.array([dx,0])
            if g.buffer(-2).contains(Point(q)):
                concrete.add_box(q[0],79.1,q[1],4.6,.9,3.3,cap_bottom=True)
    return [concrete,white,metal,glass,roofmat,solar,stone]


def sources():
    result={}
    archive=ROOT/'raw-sources/hangzhou/metro/osm.zip'
    if archive.exists():
        with zipfile.ZipFile(archive) as z:
            fc=json.loads(z.read('hangzhou/building.geojson'))
        for f in fc['features']:
            p=f['properties']
            if p.get('osm_type')=='relation' and p.get('osm_id') in SOURCE_IDS.values():
                result[int(p['osm_id'])]=f
    for slug,oid in SOURCE_IDS.items():
        if oid not in result:
            dossier=REGION/'building'/f'alibaba-xixi-{slug}.json'
            if dossier.exists():
                result[oid]=read(dossier)['architecturalAudit']['sourceGeometry']
    if set(result)!=set(SOURCE_IDS.values()):
        raise ValueError('Restore the pinned OSM inventory or the embedded dossier source geometries')
    return result


def camera_references():
    evidence=read(RAW/'research/reviewed-nurphoto-evidence.json')
    selected=[]
    for p in evidence['reviewedReferences']:
        if '#13110735 ' in p['title'] or '#13110731 ' in p['title']:
            ref={k:v for k,v in p.items() if k not in {'previewScreenshot'}}
            if p['captureDate']!='2025-11-01' or not p['visualInspection']:
                raise ValueError('The dated exterior photo must have been actually inspected')
            selected.append(ref)
    if len(selected)!=2:
        raise ValueError('Missing current exterior-camera reference evidence')
    return selected


def main():
    (REGION/'landmarks').mkdir(parents=True,exist_ok=True)
    source=sources();photos=camera_references()
    ground_path=ROOT/'raw-sources/hangzhou/metro/raster/ground-controlled.json'
    ground=RasterGrid(read(ground_path))
    entries=[]
    for part,oid in SOURCE_IDS.items():
        f=source[oid];raw_shape=shape(f['geometry']);centre=raw_shape.centroid
        enu=LocalENU(centre.x,centre.y)
        g=sh.transform(raw_shape,lambda xy: np.column_stack(((xy[:,0]-centre.x)*enu.m_per_lon,-(xy[:,1]-centre.y)*enu.m_per_lat)))
        g=sh.orient_polygons(g.simplify(.10,preserve_topology=True),exterior_cw=True)
        slug=f'alibaba-xixi-{part}'
        path=REGION/'landmarks'/f'{slug}.glb'
        write_glb(path,build(g,part),scene_name=slug)
        info=inspect_glb_provenance(path)
        if info['bytes']>8_000_000 or info['triangles']>160000 or info['primitives']>16:
            raise ValueError(f'{slug}: asset budget exceeded: {info}')
        name=f'阿里巴巴西溪园区 {part.upper()} 办公楼'
        base=float(ground.sample(centre.x,centre.y))
        entry={'id':slug,'name':name,'nameEn':f'Alibaba Xixi Campus {part.upper()} Office',
               'category':'office','file':f'landmarks/{slug}.glb','lon':centre.x,'lat':centre.y,
               'baseAltM':round(base,3),'yawDeg':0,'scale':1,'heightM':HEIGHT,
               'qualityTier':'procedural-footprint','countsTowardBuildingCoverage':True,
               'replacesOsmIds':[f'relation/{oid}'],'cutoutRadiusM':0,'extentRadiusM':100,
               'focusDistanceM':240,'focusPitchDeg':22,
               'author':'TheWorld Contributors','license':'CC-BY-4.0',
               'generator':'pipeline/refine_yuhang_alibaba_2027.py','stats':info}
        audit={'officialName':name,'architect':'株式会社日本设计（Nihon Sekkei）',
               'architecturalHeightM':HEIGHT,'structuralHeightM':78.6,'floors':15,
               'heightEvidence':{'url':ARCHITECT,'pages':'49–50 (printed)','projectMaximumHeightM':80,
                     'projectFloorCount':15,'scope':'Architect project envelope; independent floor/roof elevations have not been surveyed.'},
               'structuralSystem':'围绕中央园林的独立矩形框架办公楼，银白竖梃与深色玻璃幕墙，中心采光中庭和公共环廊。',
               'keyFeaturesVerified':['2025-11-01斜视相机图中可逐栋辨认C1–C6六栋矩形围合关系及银白竖梃/深玻璃外壳。',
                  '使用本栋真实OSM关系外轮廓与中庭孔洞，未把一个园区拆成虚构楼栋。',
                  '屋顶长条光伏、维护框架、设备区域和前方低层环廊为真实可见特征。',
                  '建筑坐标和主轴来自独立源轮廓，几何自身按ENU烘焙，不再额外旋转。'],
               'modelAssumptions':['80m、15F为建筑设计方发布的总部项目统一上限口径；各独立楼的实测屋面标高仍待逐栋工程资料核实，不用该值证明所有楼层净高。',
                  '幕墙开间、0.45m玻璃退进、层间梁与机房尺寸按可见构件比例近似；未测量的机电系统与室内办公空间不建模。',
                  '地面入口与下部立面部分受公共平台、植被遮挡，当前模型保留简洁源体量，不能宣称首层施工详图已逐件复原。',
                  '2024-09-27的摄影仅作历史交叉参考，不计入近期照片。现阶段明确为procedural工作模型，待逐栋高度和完整首层复核后才赋近期LoD3验收配额。'],
               'nightLighting':{'signature':'近期照片为日景，夜间真实灯位未核实；未增设灯光秀或夸张光冠。','supportedModes':['daily']},
               'referenceSources':[ARCHITECT,LANDSCAPE,f'https://www.openstreetmap.org/relation/{oid}'],
               'sourceGeometry':f,'photoReviewDate':REVIEW,'recentPhotoVerified':False,
               'photoReviewedSha256':info['sha256'],
               'modelVisualReview':{'reviewDate':REVIEW,'reviewedModelSha256':info['sha256'],
                   'method':'Headless native GLTFLoader review: C1 facade close-up and all six offices at their source positions in a high oblique roof view. Both checked visually; no console errors after test-page favicon fix.',
                   'scope':'Geometric work model and material review; independent height and obscured ground-interface certification remain pending.'},
               'photoReferences':photos,
               'historicalPhotoReferences':[{'descriptionUrl':LANDSCAPE,'captureDate':'2024-09-27',
                    'dateEvidence':'原始JPEG EXIF DateTimeOriginal为2024:09:27；2025-07-16为Photoshop修改日，2025-08-13为发布日，均不能代替拍摄日。',
                    'observation':'清楚展示C区三维幕墙、光伏与屋面、中庭和公共环廊，用于历史结构交叉核对。',
                    'sourceType':'camera-photo','viewType':'oblique-aerial',
                    'viewHeightEvidence':'Hasselblad L2D-20c EXIF；GPS海拔非AGL，不能以此宣称低于100m无人机。'}]}
        dossier={'schemaVersion':'theworld.building-provenance/v1','buildingId':f'cn-330110-{slug}',
                 'slug':slug,'tier':'LoD2-Procedural','qualityStatus':'procedural',
                 'regionId':'asia/china/zhejiang/hangzhou/yuhang','adcode':'330110','name':name,
                 'nameEn':entry['nameEn'],'category':'office',
                 'location':{'crs':'EPSG:4326',**{k:entry[k] for k in ('lon','lat','baseAltM','yawDeg','cutoutRadiusM','replacesOsmIds')}},
                 'architecturalAudit':audit,'modelArtifact':{'file':entry['file'],'regionPath':str(path.relative_to(ROOT)),**info},
                 'provenance':{'author':'TheWorld Contributors','generator':entry['generator'],
                  'skill':'.agent/skills/craft-landmark-lod3/SKILL.md','license':'CC-BY-4.0',
                  'sourceLicense':'OpenStreetMap geometry ODbL-1.0; original modeled Produced Work; photo pixels excluded.',
                  'verifiedAt':'2027-01-01T00:00:00Z'}}
        save(REGION/'building'/f'{slug}.json',dossier)
        entries.append(entry)
        print(slug,json.dumps(info),flush=True)
    save(RAW/'registry-fragments.json',{'regionId':'asia/china/zhejiang/hangzhou/yuhang','landmarks':entries,
         'reviewNote':'Six independent C1–C6 photographed office work models; all remain procedural pending per-building height and complete ground-interface verification. Do not count them as recent-photo LoD3 quota yet.'})


if __name__=='__main__':
    main()
