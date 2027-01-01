#!/usr/bin/env python3
"""Audit the entire Shixin alignment from the actual city archive.

Count source polygons and recent models separately. A tower can occupy
several source ways and a podium can contain several independent towers.
This command does not create registrations or change the district quota.
"""
import argparse
from collections import defaultdict
import csv
from datetime import date
import json
from pathlib import Path
import zipfile

import numpy as np
import shapely as sh
from shapely.geometry import shape

from build_region import LocalENU
from photo_quality import quality_status
from plan_yuhang_wenyi_corridor import CITY, RAW, digest, measure, read, source_id

NAMES = ('市心北路', '市心中路', '市心桥', '市心南路')
RADIUS_M = 200
THRESHOLD_M = 60
LABELS = {
    'current': '近期实拍已核验',
    'support': '裙房或附属体',
    'height': '高度待核实',
    'below': '低于初筛高度',
    'source': '待核对位置与近期实拍',
    'model': '待补近期照片或精模',
}


def bindings(city):
    """Accept legacy numeric IDs only if unambiguous in the input."""
    result = defaultdict(list)
    for path in sorted(city.glob('*/landmarks/registry.json')):
        region = path.parent.parent
        for lm in read(path)['landmarks']:
            for key in lm.get('replacesOsmIds', []):
                result[str(key)].append((region, lm))
    return result


def current(region, item, as_of):
    path = region / 'building' / (item['id']+'.json')
    if not path.is_file():
        return False
    dossier = read(path)
    artifact = dossier.get('modelArtifact', {})
    audit = dossier.get('architecturalAudit', {})
    if quality_status(item, audit, artifact.get('triangles', 0), as_of) != 'verified-recent':
        return False
    actual = digest(region/item['file'])
    return (dossier.get('qualityStatus') == 'verified-recent'
            and actual == artifact.get('sha256') == audit.get('photoReviewedSha256'))


def plan(raw, city, as_of):
    provenance = read(raw/'source-audit.json')
    archive = raw/'osm.zip'
    if digest(archive) != provenance['osmZipSha256']:
        raise ValueError('Incorrect source archive')
    with zipfile.ZipFile(archive) as source:
        roads = defaultdict(list)
        for feature in json.loads(source.read('hangzhou/road.geojson'))['features']:
            name = feature['properties'].get('name')
            if name in NAMES:
                roads[name].append(feature)
        buildings = json.loads(source.read('hangzhou/building.geojson'))['features']
    if not all(roads[name] for name in NAMES):
        raise ValueError('Incomplete Shixin road data')

    frame = LocalENU(120.25, 30.18)
    def project(feature):
        return sh.transform(shape(feature['geometry']), lambda p:
                            (p-[frame.lon0,frame.lat0])*[frame.m_per_lon,-frame.m_per_lat])

    lines = [sh.union_all([project(f) for f in roads[k]]) for k in NAMES]
    matches = bindings(city)
    types = defaultdict(set)
    for f in buildings:
        p = f['properties']
        types[str(p['osm_id'])].add(p['osm_type'])
    rows, checked, active = [], {}, set()
    for f in buildings:
        p = f['properties']
        if 'xiaoshan' not in p.get('sourceDistricts', []):
            continue
        outline = project(f)
        dist, i = min((line.distance(outline),i) for i,line in enumerate(lines))
        if dist > RADIUS_M:
            continue
        sid, numeric = source_id(p), str(p['osm_id'])
        candidates = list(matches[sid])
        if len(types[numeric]) == 1:
            candidates.extend(matches[numeric])
        if len(candidates)>1:
            raise ValueError(f'Duplicate district registrations for {sid}')
        region,item = candidates[0] if candidates else (None,{})
        slug = item.get('id')
        height, levels = measure(p.get('height')), measure(p.get('building:levels'))
        model = item.get('heightM')
        tallest = max(height or 0, (levels or 0)*3.3, model or 0)
        candidate = tallest >= THRESHOLD_M
        if slug and slug not in checked:
            checked[slug] = current(region,item,as_of)
        if item.get('countsTowardBuildingCoverage') is False:
            state = 'support'
        elif checked.get(slug):
            state = 'current'
            if candidate:
                active.add(slug)
        elif candidate:
            state = 'model' if slug else 'source'
        elif not height and not levels:
            state = 'height'
        else:
            state = 'below'
        rows.append(dict(sourceId=sid, part=p.get('sourcePolygonPart',0), road=NAMES[i],
                         distanceM=round(dist,2), footprintM2=round(outline.area,1),
                         lon=p['centroidLon'],lat=p['centroidLat'],name=p.get('name'),
                         sourceHeightM=height, sourceFloors=levels, modelHeightM=model,
                         landmarkId=slug, modelName=item.get('name'),
                         candidate=candidate, status=state))
    rows.sort(key=lambda r: (-r['lat'],r['lon'],r['sourceId'],r['part']))
    if len({(r['sourceId'],r['part']) for r in rows}) != len(rows):
        raise ValueError('Duplicate source polygon')
    segments = {}
    for name in NAMES:
        selected = [r for r in rows if r['road']==name]
        segments[name] = dict(segments=len(roads[name]), footprints=len(selected),
                              candidates=sum(r['candidate'] for r in selected))
    summary = dict(footprints=len(rows), candidates=sum(r['candidate'] for r in rows),
                   currentModels=len(active),
                   pendingCandidateParts=sum(r['candidate'] and r['status'] in ('model','source')
                                             for r in rows),
                   sourceHeightUnknown=sum(r['status']=='height' for r in rows))
    return dict(schemaVersion='theworld.shixin-corridor/v1',reviewDate=as_of.isoformat(),
                source=provenance['source'],osmZipSha256=provenance['osmZipSha256'],
                radiusM=RADIUS_M,screenHeightM=THRESHOLD_M,segments=segments,
                method='按源面至各段市心路和市心桥的最短距离归类。OSM 高度、层数乘 3.3 米或登记模型高度任一达到筛查值即进入候选，筛查高度不等于实测值。',
                limits='共用裙房、上下部和合并轮廓可重复指向同一楼宇。近期模型按通过照片和文件摘要核对的登记项去重，不等于独栋数。原数据缺失的楼宇需另行核对。',
                labels=LABELS,summary=summary,footprints=rows)


def spreadsheet(result, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8-sig') as out:
        data = csv.writer(out)
        data.writerow(['道路','建筑或登记名','距道路（米）','OSM 高度（米）','OSM 层数',
                       '当前模型高度（米）','进入初筛','核对状态','经度','纬度','OSM 链接','模型编号'])
        for r in result['footprints']:
            name = r['modelName'] or r['name'] or ''
            if name.lstrip().startswith(('=', '+', '-', '@')):
                name = "'"+name
            data.writerow([r['road'],name,r['distanceM'],r['sourceHeightM'],r['sourceFloors'],
                           r['modelHeightM'],'是' if r['candidate'] else '否',LABELS[r['status']],
                           r['lon'],r['lat'],'https://www.openstreetmap.org/'+r['sourceId'],r['landmarkId']])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city-dir', type=Path, default=CITY)
    parser.add_argument('--raw-dir', type=Path, default=RAW)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--csv', type=Path)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--review-date', type=date.fromisoformat)
    args = parser.parse_args()
    path = args.output or args.city_dir/'shixin-corridor.json'
    old = read(path) if args.check else None
    as_of = args.review_date or (date.fromisoformat(old['reviewDate']) if old else date.today())
    result = plan(args.raw_dir,args.city_dir,as_of)
    if args.check:
        if result != old:
            raise ValueError('Stale Shixin inventory')
    else:
        path.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',
                        encoding='utf-8')
    if args.csv:
        spreadsheet(result,args.csv)
    print(result['summary'],result['segments'])


if __name__ == '__main__':
    main()
