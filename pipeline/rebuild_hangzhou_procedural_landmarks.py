#!/usr/bin/env python3
"""Replace exclusively the historical Hangzhou enrichment program's context meshes.

Individually authored or reviewed assets and the protected civic halls are
outside scope. Preserve every cutout ID even for pre-existing grouped models,
while constructing each mapped building footprint at its own ground/height.
The default is a read-only plan; --apply stages and replaces only this cohort.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import zipfile

import shapely
from shapely.geometry import shape

from audit_city_builder_landmarks import measure_glb
from build_region import LocalENU, RasterGrid, compute_bare_ground, compute_water_elevation_field, _ground_at_lonlat, _infer_building_height, _parse_height
from procedural_footprint_landmark import build_procedural_cluster
from rebuild_city_procedural_landmarks import dump_atomic

ROOT=Path(__file__).resolve().parents[1]
CITY=ROOT/'asia/china/zhejiang/hangzhou'
RAW=ROOT/'raw-sources/hangzhou'
DISTRICTS=('xiaoshan','binjiang','shangcheng','xihu')
ZH={'xiaoshan':'萧山','binjiang':'滨江','shangcheng':'上城','xihu':'西湖'}
GENERATOR='pipeline/enrich_hangzhou_tall_and_mega_landmarks.py'
PROTECTED_OSM={'604681796','604681797','604681815'}
PROTECTED_HALL_NUMBERS={'050','051','053','054','060','071','081','084'}
SCHOOL_SOURCE='https://www.eol.cn/zhejiang/zhejiang_news/201804/t20180418_1595952.shtml'
SCHOOL_SOURCE2='https://zhejiang.eol.cn/zhejiang_news/201804/t20180402_1593409.shtml'
# School interview documents a 17-storey exchange centre. The OSM campus
# height tags of 100/70m do not independently establish actual dimensions.
SCHOOL_HEIGHTS={
    '604675382':(64.6, 'The principal describes a 17-storey international exchange centre. The compact tower footprint is represented with 17 × 3.8m = 64.6m estimated height; its exact surveyed height and footprint-to-tower identity are unconfirmed.'),
}


def load(path):return json.loads(path.read_text(encoding='utf-8'))


def candidate_entry(lm):
    id=lm.get('id','')
    if GENERATOR not in lm.get('generator','') or 'source polygon LoD2+' in lm.get('generator',''):
        return False
    if lm.get('photoVerified') is True or lm.get('qualityTier') in {'photo-reviewed','provisional'}:
        return False
    if not re.match(r'^hz-(?:tall-|mega-|xs-refined-)',id):
        return False
    if set(map(str,lm.get('replacesOsmIds',[]))) & PROTECTED_OSM:
        return False
    if id.startswith('hz-mega-xiaoshan-') and id.split('-')[3] in PROTECTED_HALL_NUMBERS:
        return False
    return True


def planned_height(props, override, previous, dem, ground, lon, lat, area):
    oid=str(props['osm_id']); kind=str(props.get('building','')).lower();name=str(props.get('name') or '')
    refs=[]; correction=False
    if 'heightM' in override:
        h=float(override['heightM'])
        reference=override.get('reference')
        if isinstance(reference,str) and reference.startswith('https://'):refs.append(reference)
        return h, str(override.get('heightSource') or 'Existing district source height override; see style ledger.'), refs, False
    if oid in SCHOOL_HEIGHTS:
        h,note=SCHOOL_HEIGHTS[oid];return h,note,[SCHOOL_SOURCE,SCHOOL_SOURCE2],True
    raw_height=str(props.get('height') or '')
    explicit=_parse_height(props)
    try:levels=float(props.get('building:levels'))
    except (ValueError,TypeError):levels=0.
    if explicit and raw_height and levels>=4 and explicit>=75:
        residential=kind in ('apartments','residential','dormitory')
        education=kind in ('school','college','university') or props.get('amenity') in ('school','college','university') or any(w in name for w in ('教学楼','学校','中学','小学'))
        if (residential or education) and explicit/levels > 5.5:
            floor_pitch=3.2 if residential else 3.8
            h=round(levels*floor_pitch,2)
            return h,(f'Conflicting OSM height={raw_height} and building:levels={levels:g}: {explicit/levels:.1f}m per storey. '
                       f'Use {levels:g} × {floor_pitch:g}m = {h:g}m as conservative floor-count-based context estimate; architectural height not measured.'),[],True
    if explicit and 0<explicit<=650:
        return float(explicit),('OSM height tag; individual architectural measurement pending.' if raw_height else 'OSM storey count × compiler floor-spacing estimate; individual actual height pending.'),[],False
    props_for_estimate=dict(props)
    props_for_estimate.pop('height',None)
    h,source=_infer_building_height(props_for_estimate,oid,lon,lat,area,dem,ground)
    h=round(float(h),2)
    return h,f'Local DSM/terrain compiler {source} estimate; individually surveyed architectural height missing.',[],bool(raw_height)


def rebuild(district,apply):
    region=CITY/district;raw=RAW/district
    reg_path=region/'landmarks/registry.json';snapshot=reg_path.read_bytes();registry=json.loads(snapshot)
    targets=[m for m in registry['landmarks'] if candidate_entry(m)]
    protected=[m for m in registry['landmarks'] if not candidate_entry(m)]
    protected_ids={str(oid) for m in protected for oid in m.get('replacesOsmIds',[])}
    protected_sha={m['id']:hashlib.sha256((region/m['file']).read_bytes()).hexdigest() for m in protected if (region/m['file']).is_file()}
    with zipfile.ZipFile(raw/'osm.zip') as z:
        path=next(x for x in z.namelist() if x.endswith('/building.geojson'))
        features=json.loads(z.read(path))['features']
    feature_lookup={str(f['properties'].get('osm_id')):f for f in features}
    dem=RasterGrid(load(raw/'dem.json'));lc=RasterGrid(load(raw/'landcover.json'))
    ground=compute_bare_ground(dem,lc,compute_water_elevation_field(dem,lc))
    override_path=region/'building/references/style-overrides.json';override_pack=load(override_path) if override_path.exists() else {'overrides':{}}
    overrides=override_pack.setdefault('overrides',{})
    staged=[]; changes=[]; skips=[]; corrections=[]
    try:
        for m in targets:
            ids=list(dict.fromkeys(str(oid) for oid in m.get('replacesOsmIds',[])))
            if not ids or not all(oid in feature_lookup for oid in ids):
                skips.append({'id':m['id'],'reason':'Source outline missing','sourceIds':ids});continue
            collision=sorted(set(ids)&protected_ids)
            if collision:
                skips.append({'id':m['id'],'reason':'Source IDs shared with protected independently authored asset','sourceIds':collision});continue
            anchor_lon=float(m['lon']);anchor_lat=float(m['lat']);enu=LocalENU(anchor_lon,anchor_lat)
            anchor_base=round(_ground_at_lonlat(dem,ground,anchor_lon,anchor_lat),2)
            components=[]; height_records=[]; extent=0
            seen_geometry=[]; pending_corrections=[]
            for oid in ids:
                feature=feature_lookup[oid];props=feature['properties'];g=shape(feature['geometry'])
                if any(g.equals_exact(p,1e-10) for p in seen_geometry):continue
                seen_geometry.append(g)
                center=g.centroid;lon=float(center.x);lat=float(center.y)
                base=round(_ground_at_lonlat(dem,ground,lon,lat),2)
                coords=shapely.get_coordinates(g)
                bottom=min((_ground_at_lonlat(dem,ground,float(x),float(y)) for x,y in coords),default=base)
                area=g.area*enu.m_per_lon*enu.m_per_lat
                for x,y in coords:
                    e,n=enu.to_xz(float(x),float(y));extent=max(extent,math.hypot(e,n))
                height,source_note,refs,changed_height=planned_height(props,overrides.get(oid,{}),m['heightM'],dem,ground,lon,lat,area)
                if not math.isfinite(height) or height<=0 or height>650:
                    skips.append({'id':m['id'],'reason':'Implausible unresolved height','sourceId':oid,'heightM':height});components=[];break
                height=round(height,2)
                cand={'osmId':int(oid),'osmType':props.get('osm_type','way'),'lon':anchor_lon,'lat':anchor_lat,'yawDeg':0.}
                components.append(dict(cand=cand,feature=feature,height_m=height,foundation_depth=max(3.,base-bottom+2.8),base_offset=base-anchor_base,compact=False))
                src_url=f'https://www.openstreetmap.org/{cand["osmType"]}/{oid}'
                record={'sourceId':oid,'sourceUrl':src_url,'heightM':height,'heightSource':source_note,'baseAltM':base,'additionalSources':refs,'originalHeightTag':props.get('height'), 'sourceLevels':props.get('building:levels')}
                height_records.append(record)
                if changed_height:
                    pending_corrections.append(record)
            if not components:continue
            actual_height=max(c['height_m'] for c in components)
            local_top=max(c['height_m']+c['base_offset'] for c in components)
            asset=region/m['file'];old_bytes=asset.stat().st_size
            if not apply:
                changes.append({'id':m['id'],'sourceCount':len(components),'oldHeightM':m['heightM'],'newHeightM':actual_height,'beforeBytes':old_bytes})
                corrections.extend(pending_corrections);continue
            temp=asset.with_name('.'+asset.stem+'.procedural-rebuild.glb')
            try:
                stats,facts=build_procedural_cluster(temp,components,triangle_budget=730)
                measured=measure_glb(temp)
                if abs(measured['maxY']-local_top)>.01 or measured['primitives']>16 or measured['bytes']>8*1024**2 or measured['triangles']>160000:
                    raise ValueError(f'Invalid compiled bounds or budget {measured}')
            except Exception as exc:
                temp.unlink(missing_ok=True);skips.append({'id':m['id'],'reason':str(exc)});continue
            if len(components)==1:
                props=components[0]['feature']['properties'];name=props.get('name') or props.get('name:zh') or f'{ZH[district]}建筑 ({ids[0]})'
                en=props.get('name:en') or f'Building {ids[0]}'
            else:
                name=f'{ZH[district]}建筑组 ({len(components)}个源轮廓)';en=f'{district.title()} context building group ({len(components)} source outlines)'
            before_height=m['heightM']
            m.update(name=name,nameEn=en,baseAltM=anchor_base,yawDeg=0.,scale=1.,heightM=actual_height,extentRadiusM=round(extent+2,2),
                     triangles=stats['triangles'],bytes=stats['bytes'],category='skyscraper' if actual_height>=100 else 'procedural_building',
                     qualityTier='procedural-footprint',photoVerified=False,
                     generator='pipeline/rebuild_hangzhou_procedural_landmarks.py (source polygon LoD2+)',
                     description=f'{name}按实际OSM足迹和来源高度建立的程序化上下文建筑，照片未个别核验。',
                     focusDistanceM=round(max(140,extent*2,actual_height*1.9),1))
            # Preserve source replacement IDs exactly, including historical
            # grouped IDs. Authored assets and parent-part registrations are
            # owned by the GIS agent and unaffected by this mesh update.
            m['sourceFootprintCount']=len(components)
            m['heightSource']='See individual sourceFootprints records in architecturalAudit.'
            source_refs=list(dict.fromkeys(url for h in height_records for url in [h['sourceUrl'],*h['additionalSources']]))
            m['audit']={'officialName':name,'officialNameEn':en,'architect':'未核实','architecturalHeightM':actual_height,
                        'sourceFootprints':height_records,'modelLocalTopM':round(local_top,2),
                        'structuralSystem':'按实际源建筑轮廓、地面和来源高度生成的程序化背景，原型结构未核实。',
                        'keyFeaturesVerified':facts,'photoReferences':[],'recentPhotoVerified':False,'referenceSources':source_refs,
                        'modelingNotes':'程序化窗条、凹入玻璃、真实足迹与孔洞。按源建筑类型进行紧凑立面处理，屋面类型、幕墙、出入口、结构和照明须逐栋照片核验。多足迹组中的各建筑体量和高度分别建模。',
                        'nightLighting':{'signature':'近似低强度窗面光感，建筑真实夜景尚未核验。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']}}
            if 'stats' in m:m['stats'].update({k:stats[k] for k in ('triangles','vertices','primitives','bytes')})
            for record in pending_corrections:
                oid=record['sourceId'];ov=overrides.setdefault(oid,{})
                ov.pop('highRiseRefinement',None)
                ov.update(heightM=record['heightM'],heightSource=record['heightSource'],originalOsmHeightTag=record['originalHeightTag'],reference=record['additionalSources'][0] if record['additionalSources'] else record['sourceUrl'])
            corrections.extend(pending_corrections)
            staged.append((asset,temp))
            changes.append({'id':m['id'],'sourceCount':len(components),'oldHeightM':before_height,'newHeightM':actual_height,'beforeBytes':old_bytes,'afterBytes':stats['bytes']})
        if apply and staged:
            if reg_path.read_bytes()!=snapshot:
                raise RuntimeError(f'{district} registry was updated concurrently; no staged replacements installed')
            for asset,temp in staged:temp.replace(asset)
            dump_atomic(reg_path,registry)
            if corrections:dump_atomic(override_path,override_pack)
            assert all(hashlib.sha256((region/m['file']).read_bytes()).hexdigest()==protected_sha[m['id']] for m in protected if m['id'] in protected_sha)
    finally:
        for _,temp in staged:temp.unlink(missing_ok=True)
    return {'district':district,'eligible':len(targets),'protected':len(protected),'changed':len(changes),'sourceBuildingCount':sum(x['sourceCount'] for x in changes),
            'beforeBytes':sum(x['beforeBytes'] for x in changes),'afterBytes':sum(x.get('afterBytes',0) for x in changes),
            'heightCorrections':corrections,'skipped':skips,'changes':changes}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('districts',nargs='*',choices=DISTRICTS,default=None)
    parser.add_argument('--apply',action='store_true');parser.add_argument('--output',type=Path,default=RAW/'procedural-rebuild.json')
    args=parser.parse_args();out=[]
    for district in args.districts or DISTRICTS:
        report=rebuild(district,args.apply);out.append(report)
        print(district, {k:v for k,v in report.items() if k not in ('changes','heightCorrections','skipped')},'corrections',len(report['heightCorrections']),'skipped',len(report['skipped']),flush=True)
    dump_atomic(args.output,{'applied':args.apply,'districts':out})

if __name__=='__main__':main()
