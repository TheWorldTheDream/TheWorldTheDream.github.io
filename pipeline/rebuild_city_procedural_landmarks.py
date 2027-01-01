#!/usr/bin/env python3
"""Rebuild old city_builder_common procedural entries using their source polygons.

The default is a read-only plan. --apply replaces only legacy programmatically
built GLBs with their exact source footprint after per-asset staging and basic
geometry checks. Authored and reviewed models are outside this operation.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import time
import zipfile

import numpy as np
import shapely
from shapely.geometry import shape

from audit_city_builder_landmarks import CITY_PATHS, REPO, measure_glb, read_json
from build_region import RasterGrid
from procedural_footprint_landmark import build_procedural_footprint
from sync_building_provenance import sync_region_building_dir
from export_engine_package import export_region

VERSION = 'source polygon LoD2+'
SPECIAL_ID = ('xian', 'yanta', 1417903410)
SPECIAL_HEIGHT = 64.6
SPECIAL_SOURCE = 'https://www.ccgp-shaanxi.gov.cn/freecms/site/shaanxi/ggxx/info/2025/8a69c0a2967206000197a08fd3a45c15.html'
SPECIAL_SOURCE17 = 'https://m.zhipin.com/companys/3b8f3bb1c8f6e4fc1XZ83961FFs~.html'
SPECIAL_NOTE = ('OSM height=800m is implausible; government procurement records document occupants on floor 16, '
                'and a registered company address reports floor 17. At least 17 floors are documented; '
                '17 × 3.8m = 64.6m is a conservative visualization estimate, not a measured total height.')


def dump_atomic(path, value):
    tmp = path.with_name('.'+path.name+'.rebuild.tmp')
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def old_entry(lm):
    generator = lm.get('generator', '')
    return ('city_builder_common.py' in generator and VERSION not in generator
            and lm.get('qualityTier') != 'photo-reviewed' and lm.get('photoVerified') is not True)


def primary_id(lm):
    match = re.search(r'-lm-(\d+)',lm['id'])
    if match:
        return int(match.group(1))
    ids = lm.get('replacesOsmIds', [])
    return ids[0] if len(ids)==1 else None


def rebuild_region(task):
    city, district, apply, limit, only_id, skip_ids, compact_hk = task
    region = REPO / CITY_PATHS[city] / district
    raw = REPO / 'raw-sources' / city / district
    reg_path = region / 'landmarks/registry.json'
    original_reg = reg_path.read_bytes()
    reg = json.loads(original_reg)
    targets = [lm for lm in reg['landmarks'] if (old_entry(lm) or (compact_hk and VERSION in lm.get('generator','') and 'compact-HK' not in lm.get('generator',''))) and primary_id(lm) not in skip_ids
               and (only_id is None or primary_id(lm) == only_id)]
    selected = len(targets)
    if limit:
        targets = targets[:limit]
    if not targets:
        return {'city':city,'district':district,'eligible':0,'changed':0,'beforeBytes':0,'afterBytes':0,'skipped':[]}
    candidate_path = raw/'candidates.json'
    source_zip = raw/'osm.zip'
    if not candidate_path.exists() or not source_zip.exists():
        return {'city':city,'district':district,'eligible':selected,'changed':0,'beforeBytes':0,'afterBytes':0,'skipped':['missing raw source']}
    candidates = {int(c['osmId']):c for c in read_json(candidate_path)}
    with zipfile.ZipFile(source_zip) as archive:
        features = json.loads(archive.read(f'{district}/building.geojson'))['features']
    features_by_id = {(f['properties'].get('osm_type'), int(f['properties']['osm_id'])): f for f in features}
    dem = RasterGrid(read_json(raw/'dem.json'))
    before_bytes = after_bytes = changed = 0
    staged = []
    skipped = []
    height_correction = False
    try:
        for lm in targets:
            oid = primary_id(lm)
            cand = candidates.get(oid)
            feature = features_by_id.get((cand.get('osmType'),oid)) if cand else None
            if feature is None:
                skipped.append({'id':lm['id'],'why':'source footprint missing from frozen district geometry'})
                continue
            source_props = feature['properties']
            special = (city,district,oid)==SPECIAL_ID
            if special:
                height = SPECIAL_HEIGHT
                source_note = SPECIAL_NOTE
                feature = dict(feature, properties=dict(source_props, building='office', **{'building:levels':'17'}))
                height_correction = True
            else:
                if float(cand.get('explicitHeightM') or 0)>0:
                    height = float(cand['explicitHeightM'])
                    source_note = ('The mapped OSM height tag; independent architectural measurement pending.' if source_props.get('height') else
                                   'OSM building:levels-derived estimate; independent architectural measurement pending.')
                else:
                    height = float(lm['heightM'])
                    source_note = 'Retained previous compiler estimate; no mapped reliable architectural height.'
            if not math.isfinite(height) or height<=0 or height>700:
                skipped.append({'id':lm['id'],'why':'implausible/unresolved source height','heightM':height})
                continue
            height = round(height,2)
            base = float(lm['baseAltM'])
            coords = shapely.get_coordinates(shape(feature['geometry']))
            ground_min = min((dem.sample(float(x),float(y),base) for x,y in coords),default=base)
            footing = max(3., base-ground_min+2.8)
            path = region/lm['file']
            before = path.stat().st_size
            if not apply:
                before_bytes += before
                changed += 1
                continue
            temp = path.with_name('.'+path.stem+'.source-rebuild.glb')
            budget = 230 if compact_hk else (460 if city=='hong-kong' else 650)
            if special:budget=950
            try:
                stats, style, facts = build_procedural_footprint(temp,cand,feature,height,footing,triangle_budget=budget,compact=compact_hk)
                measured = measure_glb(temp)
                if measured['primitives']>16 or measured['bytes']>8*1024**2 or measured['triangles']>160000 or abs(measured['maxY']-height)>.002 or measured['minY']> -2.79:
                    raise ValueError(f'geometry budget or vertical bounds: {measured}')
            except Exception as error:
                temp.unlink(missing_ok=True)
                skipped.append({'id':lm['id'],'why':str(error)})
                continue
            osm_url=f'https://www.openstreetmap.org/{cand["osmType"]}/{oid}'
            name=cand.get('name') or f'{reg["regionId"].split("/")[-1]} 建筑 ({oid})'
            name_en=cand.get('nameEn') or f'Building {oid}'
            lm.update(name=name,nameEn=name_en,lon=cand['lon'],lat=cand['lat'],yawDeg=cand['yawDeg'],heightM=height,
                      heightSource=source_note,triangles=stats['triangles'],bytes=stats['bytes'],
                      qualityTier='procedural-footprint',photoVerified=False,
                      generator=f'pipeline/city_builder_common.py ({VERSION}; {style}{" compact-HK" if compact_hk else ""})',
                      description=f'{name}，按真实OSM轮廓及来源高度{height:.2f}m生成的程序化上下文建筑，照片未逐栋核验。')
            lm['category']='skyscraper' if height>=100 else style
            if 'stats' in lm:
                lm['stats'].update({k:stats[k] for k in ('triangles','vertices','primitives','bytes')})
            refs=[osm_url]
            if special:
                refs.append(SPECIAL_SOURCE)
                refs.append(SPECIAL_SOURCE17)
            lm['audit']={
                'officialName':name,'officialNameEn':name_en,'architect':'未核实',
                'architecturalHeightM':height,'heightSource':source_note,
                'structuralSystem':'原型建筑结构未核验；由实际OSM足迹和来源高度生成程序化几何体量。',
                'keyFeaturesVerified':facts,
                'nightLighting':{'signature':'通用低强度玻璃光感，实际楼宇灯光未核验。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
                'referenceSources':refs,'photoReferences':[], 'recentPhotoVerified':False,
                'modelingNotes':'程序化窗格、墙材及屋面为近似，包含实际源足迹孔洞与贴地基础。实际立面、屋面、结构、入口、灯光须个别照片复核。',
            }
            if special:
                lm['audit']['keyFeaturesVerified'].append(SPECIAL_NOTE)
                lm['audit']['originalOsmHeightTag']='800'
            staged.append((path,temp))
            changed+=1;before_bytes+=before;after_bytes+=stats['bytes']
        if apply and staged:
            if reg_path.read_bytes()!=original_reg:
                raise RuntimeError(f'{city}/{district} registry changed during staging; retry after concurrent update')
            for path,temp in staged:
                temp.replace(path)
            dump_atomic(reg_path,reg)
            if height_correction:
                override_path=region/'building/references/style-overrides.json'
                overrides=read_json(override_path) if override_path.exists() else {'overrides':{}}
                ov=overrides.setdefault('overrides',{}).setdefault(str(SPECIAL_ID[2]),{})
                ov.pop('highRiseRefinement',None)
                ov.update(heightM=SPECIAL_HEIGHT,heightSource=SPECIAL_NOTE,reference=SPECIAL_SOURCE,originalOsmHeightTag='800')
                dump_atomic(override_path,overrides)
            manifest_path=region/'manifest.json'; manifest=read_json(manifest_path)
            digest=hashlib.sha256()
            for p in sorted(region.glob('*/*.glb')):
                with p.open('rb') as stream:
                    for chunk in iter(lambda:stream.read(256*1024),b''):
                        digest.update(chunk)
            digest.update(reg_path.read_bytes())
            manifest['buildId']='v6-'+digest.hexdigest()[:12]
            dump_atomic(manifest_path,manifest)
            now=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            sync_region_building_dir(region,now)
            export_region(region)
    finally:
        for _,temp in staged:
            temp.unlink(missing_ok=True)
    return {'city':city,'district':district,'eligible':selected,'changed':changed,'beforeBytes':before_bytes,'afterBytes':after_bytes,'skipped':skipped}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cities',nargs='*',choices=list(CITY_PATHS),default=None)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--district')
    parser.add_argument('--skip-district',action='append',default=[])
    parser.add_argument('--only-osm-id',type=int)
    parser.add_argument('--skip-osm-id',type=int,action='append',default=[])
    parser.add_argument('--limit',type=int)
    parser.add_argument('--compact-hk',action='store_true',help='Use the smaller Hong Kong context budget and rebuild the first-pass assets')
    parser.add_argument('--workers',type=int,default=6)
    parser.add_argument('--output',type=Path,default=REPO/'raw-sources/china-geometry-rebuild.json')
    args=parser.parse_args()
    tasks=[]
    for city in args.cities or CITY_PATHS:
        for registry in sorted((REPO/CITY_PATHS[city]).glob('*/landmarks/registry.json')):
            district=registry.parent.parent.name
            if args.district and district!=args.district or district in args.skip_district:
                continue
            tasks.append((city,district,args.apply,args.limit,args.only_osm_id,set(args.skip_osm_id),args.compact_hk))
    started=time.monotonic(); results=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(rebuild_region,task):task[:2] for task in tasks}
        for future in as_completed(futures):
            city,district=futures[future]
            try:
                result=future.result()
            except Exception as error:
                result={'city':city,'district':district,'error':str(error)}
            results.append(result)
            print(f'{city}/{district}: {result.get("changed",0)} converted, {len(result.get("skipped",[]))} skipped {result.get("error", "")}',flush=True)
            dump_atomic(args.output,{'elapsedSec':round(time.monotonic()-started,2),'applied':args.apply,'regions':results})
    if any('error' in r for r in results):
        raise SystemExit(1)

if __name__=='__main__':
    main()
