#!/usr/bin/env python3
"""Build photo-informed working models for Tianyuan's original campus.

These source-footprint models remain procedural-footprint quality until current
roof views, individual-building identity and measured heights are reviewed.
No registry, manifest or refinement quota is changed by this authoring script.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import Polygon, mapping, shape

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb

ROOT = Path(__file__).resolve().parent.parent
REGION = ROOT / 'asia/china/zhejiang/hangzhou/yuhang'
RAW = ROOT / 'raw-sources/hangzhou/yuhang/tianyuan-2027'
SOURCE = RAW / 'qianxuesen-buildings.geojson'
DATE = '2027-01-01'
ENGINEERING = 'https://www.eol.cn/zhejiang/zhejiang_news/202003/t20200319_1717433.shtml'
CURRENT = 'https://edu.eastday.com/node2/jypd/n5/20261106/u1ai69678.html'
SPECS = [
    (16071479, 'liuyi-tower', '六艺天元楼', 12),
    (16071477, 'living-court', '西北生活楼', 7),
    (16071480, 'primary-court', '东北小学教学庭院', 5),
    (10780409, 'junior-court', '东南初中教学庭院', 5),
    (10780410, 'senior-court', '西南高中教学庭院', 5),
    (16071478, 'exchange-court', '西南国际交流中心', 5),
    (777894263, 'east-activity-volume', '东侧公共活动建筑体量（身份待核）', 3),
]


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def slot(material, tint):
    return MeshBuilder(material, material_id=material, base_color=(*tint, 1))


def clear_unverified_emission(path):
    """Keep shared textures but explicitly disable unsupported night emission."""
    data=path.read_bytes(); length=struct.unpack_from('<I',data,12)[0]
    document=json.loads(data[20:20+length])
    for material in document.get('materials',[]):
        material['emissiveFactor']=[0,0,0]
    payload=json.dumps(document,separators=(',',':')).encode()
    payload+=b' '*((-len(payload))%4)
    rest=data[20+length:]
    total=20+len(payload)+len(rest)
    path.write_bytes(struct.pack('<4sIIII',b'glTF',2,total,len(payload),0x4E4F534A)+payload+rest)


def slab(mesh, polygon, bottom, top):
    """Exact source shell and courtyard holes, closed with outward normals."""
    polygon = sh.orient_polygons(polygon, exterior_cw=False)
    triangles = sh.get_parts(sh.constrained_delaunay_triangles(polygon))
    for triangle in triangles:
        triangle = sh.orient_polygons(triangle, exterior_cw=False)
        xyz = np.array(triangle.exterior.coords)[:3]
        pos = np.column_stack((xyz[:, 0], np.full(3, top), xyz[:, 1]))
        # CCW in XZ points down in Y-up, so reverse the upper face.
        mesh.add_mesh(pos, np.array([0, 2, 1]), nor=np.tile([0, 1, 0], (3, 1)), uv=xyz/6)
        low = pos.copy(); low[:, 1] = bottom
        mesh.add_mesh(low, np.array([0, 1, 2]), nor=np.tile([0, -1, 0], (3, 1)), uv=xyz/6)
    for ring in [polygon.exterior, *polygon.interiors]:
        points = np.asarray(ring.coords)
        for a, b in zip(points, points[1:]):
            mesh.add_quad([a[0], bottom, a[1]], [a[0], top, a[1]],
                          [b[0], top, b[1]], [b[0], bottom, b[1]])


def bar(mesh, a, b, y, width, height):
    d = b-a; length = float(np.linalg.norm(d))
    if length < .02:
        return
    c = (a+b)/2
    mesh.add_box(float(c[0]), y, float(c[1]), length, height, width,
                 yaw=math.atan2(float(d[1]), float(d[0])), cap_bottom=True)


def facade(red, cream, glass, metal, ring, floors, step, inside=False):
    points = np.asarray(ring.coords)
    for a, b in zip(points, points[1:]):
        d = b-a; length = float(np.linalg.norm(d))
        if length < .5:
            continue
        t = d/length
        # Polygon orientation is CCW, so the right normal faces the exterior
        # (including the interior courtyard boundary's reversed winding).
        n = np.array([t[1], -t[0]])
        bays = max(1, round(length/4.5))
        bay = length/bays
        if length < 1.8:
            bar(red, a, b, floors*step/2, .50, floors*step)
            continue
        for floor in range(floors):
            y = floor*step
            for i in range(bays):
                p = a+t*bay*i; q = p+t*bay; center=(p+q)/2
                # Brick-coloured piers and broad sills/head beams make real
                # recesses; clear glazing is .40 m behind the outer face.
                for edge in [p]+([q] if i==bays-1 else []):
                    c=edge-n*.12
                    red.add_box(float(c[0]), y+step/2, float(c[1]), .42, step, .50,
                                yaw=math.atan2(float(t[1]), float(t[0])), cap_bottom=True)
                bar(cream if inside else red, p, q, y+.64, .50, 1.28)
                bar(red, p, q, y+step-.32, .50, .64)
                c=center-n*.40
                glass.add_box(float(c[0]), y+(step+.64)/2, float(c[1]),
                              max(.3, bay-.42), step-1.52, .10,
                              yaw=math.atan2(float(t[1]), float(t[0])), cap_bottom=True)
                # Observed dark window frames and horizontal window-head
                # louvers, rather than duplicated window-grid imagery.
                for u in [-.23, .23]:
                    cc=center+t*u*(bay-.42)-n*.29
                    metal.add_box(float(cc[0]), y+(step+.64)/2, float(cc[1]),
                                  .055, step-1.45, .12,
                                  yaw=math.atan2(float(t[1]), float(t[0])), cap_bottom=True)
                for offset in [0, .20]:
                    bar(metal, p+t*.21+n*.08, q-t*.21+n*.08,
                        y+step-.62-offset, .28, .055)
            bar(cream if inside else red, a+n*.12, b+n*.12, y+step-.06, .68, .18)
            if inside and floor:
                # The current visit photographs show cream gallery parapets
                # and metal rails. The widths are explicitly approximations.
                bar(cream, a+n*.45, b+n*.45, y+.12, .85, .22)
                bar(metal, a+n*.88, b+n*.88, y+1.08, .055, .055)
                for u in np.arange(.45, length, 1.5):
                    cc=a+t*u+n*.88
                    metal.add_box(float(cc[0]), y+.62, float(cc[1]), .045, .90, .045,
                                  cap_bottom=True)


def build(polygon, floors, generic=False):
    polygon=sh.orient_polygons(polygon, exterior_cw=False)
    red=slot('mat_concrete_architectural',(.98,.44,.36))
    cream=slot('mat_stone_travertine_warm',(.98,.94,.86))
    glass=slot('mat_glass_clear_structural',(.51,.64,.71))
    metal=slot('mat_metal_anodized_silver',(.29,.27,.24))
    roof=slot('mat_concrete_architectural',(.72,.31,.25))
    roof.roughness=.9
    step=3.8; height=floors*step
    slab(red, polygon, -3, 0)
    if generic:
        # No real exterior image has been matched to this eastern source shell.
        # Retain only its footprint and an explicitly estimated massing.
        slab(red, polygon, 0, height)
        slab(roof, polygon, height, height+.25)
        return [red, roof], height+.25
    facade(red,cream,glass,metal,polygon.exterior,floors,step)
    for inner in polygon.interiors:
        facade(red,cream,glass,metal,inner,floors,step,inside=True)
    for floor in range(1, floors+1):
        slab(red,polygon,floor*step-.18,floor*step)
    # The fifth facade is intentionally a restrained roof slab until current
    # roof-level camera evidence supports the actual pitched/hip geometry.
    slab(roof,polygon,height,height+.30)
    for ring in [polygon.exterior,*polygon.interiors]:
        pts=np.array(ring.coords)
        for a,b in zip(pts,pts[1:]):
            bar(red,a,b,height+.45,.45,.60)
    return [m for m in [red,cream,glass,metal,roof] if m.vertex_count], height+.75


def main():
    features=load(SOURCE)['features'] if SOURCE.exists() else []
    by_id={int(f['properties']['osm_id']):f for f in features}
    ground_path=ROOT/'raw-sources/hangzhou/metro/raster/ground-controlled.json'
    ground=RasterGrid(load(ground_path)) if ground_path.exists() else None
    reviewed=load(RAW/'reviewed-photo-evidence.json') if (RAW/'reviewed-photo-evidence.json').exists() else {'photos':[]}
    current=[p for p in reviewed['photos'] if p.get('captureDateRange')]
    historical=[p for p in reviewed['photos'] if p.get('campus')=='qianxuesen' and not p.get('captureDateRange')]
    entries=[]
    for oid,suffix,label,floors in SPECS:
        slug='tianyuan-qianxuesen-'+suffix
        dossier_path=REGION/'building'/f'{slug}.json'
        old=load(dossier_path) if dossier_path.exists() else {}
        current_refs=current or old.get('architecturalAudit',{}).get('photoReferences',[])
        historical_refs=historical or old.get('architecturalAudit',{}).get('historicalPhotoReferences',[])
        f=by_id.get(oid) or old.get('sourceFeature')
        if not f:
            raise FileNotFoundError(f'Restore {SOURCE} or the existing sourceFeature dossier for {oid}')
        geo=shape(f['geometry']); lon,lat=geo.centroid.x,geo.centroid.y
        enu=LocalENU(lon,lat)
        polygon=Polygon([enu.to_xz(*p[:2]) for p in geo.exterior.coords],
                        [[enu.to_xz(*p[:2]) for p in r.coords] for r in geo.interiors])
        meshes,height=build(polygon,floors,generic=suffix=='east-activity-volume')
        path=REGION/'landmarks'/f'{slug}.glb'; path.parent.mkdir(parents=True,exist_ok=True)
        stats=write_glb(path,meshes,scene_name=slug)
        clear_unverified_emission(path)
        stats['bytes']=path.stat().st_size
        if stats['bytes']>8_000_000 or stats['triangles']>160_000 or stats['primitives']>16:
            raise ValueError(f'{slug}: asset budget exceeded: {stats}')
        altitude=ground.sample(lon,lat) if ground else old.get('location',{}).get('baseAltM',0)
        extent=max(np.hypot(*enu.to_xz(*p[:2])) for p in geo.exterior.coords)+2
        typed=f"{f['properties']['osm_type']}/{oid}"
        entry={'id':slug,'name':'天元公学钱学森路校区 · '+label,
               'nameEn':'Tianyuan Qianxuesen Campus · '+suffix.replace('-',' ').title(),
               'category':'civic','file':f'landmarks/{slug}.glb','lon':lon,'lat':lat,
               'baseAltM':round(altitude,4),'yawDeg':0,'scale':1,'heightM':height,
               'replacesOsmIds':[typed],'cutoutRadiusM':0,'extentRadiusM':round(extent,2),
               'author':'TheWorld contributors','generator':'pipeline/refine_yuhang_tianyuan_2027.py',
               'license':'CC-BY-4.0','qualityTier':'procedural-footprint',
               'description':'OSM精确庭院足迹与现场照片启发的工作模型；楼栋身份、高度与屋面近照待逐栋复核，不计实拍精修配额。',
               'countsTowardBuildingCoverage':suffix!='east-activity-volume','stats':stats}
        dossier={'schemaVersion':'theworld.building-provenance/v1','buildingId':'cn-330110-'+slug,
                 'slug':slug,'tier':'LoD2-Procedural','qualityStatus':'procedural',
                 'regionId':'asia/china/zhejiang/hangzhou/yuhang','adcode':'330110',
                 'name':entry['name'],'nameEn':entry['nameEn'],'category':'civic',
                 'location':{k:entry[k] for k in ['lon','lat','baseAltM','yawDeg','cutoutRadiusM','replacesOsmIds']},
                 'sourceFeature':f,'modelArtifact':{'file':entry['file'],**stats},
                 'provenance':{'generator':entry['generator'],'license':'CC-BY-4.0',
                    'sourceLicense':'ODbL-1.0','attribution':'© OpenStreetMap contributors; original procedural geometry by TheWorld contributors.'},
                 'architecturalAudit':{'officialName':'天元公学钱学森路校区','floors':floors,
                    'floorsVerifiedForSourceFootprint':False,
                    'sourceFootprintIdentityStatus':'provisional-campus-position-match' if suffix!='east-activity-volume' else 'unidentified-source-building',
                    'architecturalHeightM':None,'modeledHeightM':height,
                    'structuralSystem':'有露天庭院的校园教学/生活楼；本工作模型保留原始外环及内孔。',
                    'photoReviewDate':DATE,'recentPhotoVerified':False,
                    'photoReferences':current_refs,'historicalPhotoReferences':historical_refs,
                    'referenceSources':[ENGINEERING,'https://www.tygx.com/contact_us.html',CURRENT,
                                        'https://www.openstreetmap.org/'+typed],
                    'keyFeaturesVerified':['2026年秋访校现场照片确认钱学森路校区红陶色外墙、深色窗头百叶、架空连廊和浅色庭院栏板。','源OSM外环和庭院孔洞完整保留，不用包围盒替代校园建筑。'],
                    'modelingAssumptions':['各栋身份按2020年官方报道的校园方位暂匹配，尚需逐栋标识或总平面复核；不能当作已认证单栋。','楼层来自公开校园介绍；未查到单栋测得建筑高度，统一3.8m层高只用于明确标注的工作体量。','近期照片遮挡屋面及多处外墙，本次保留克制的平屋面与压顶工作表示，不虚构未知坡屋顶、屋冠、设备及夜景灯光。','东侧不规则活动楼缺乏具体外景身份匹配，仅保留源轮廓体量，楼层3层是估计。'],
                    'nightLighting':{'status':'unverified-no-signature-emission','signature':'未增加未经核验的灯带、广告或整楼发光。'},
                    'outstandingEvidence':['逐栋近期完整外景与屋面照片','12层六艺楼与其余校园源轮廓的独立身份复核','每栋实测或可靠工程高度','夜景及地面入口细节'],
                    'modelReviewSha256':hashlib.sha256(path.read_bytes()).hexdigest()}}
        save(dossier_path,dossier);entries.append(entry)
        print(slug,stats,flush=True)
    save(RAW/'entries-qianxuesen.json',entries)


if __name__=='__main__':
    main()
