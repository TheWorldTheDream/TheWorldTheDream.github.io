#!/usr/bin/env python3
"""Correct the mapped PICC tower/podium overlap in Guangzhou Yuexiu.

Original OSM source: way/985082317 = five-storey podium, way/985082314 =
26-storey overall height and min_level=5. The extract had mistakenly
propagated 26 storeys to both. Build a contiguous, two-footprint context
asset with a 19m estimated podium and 19–98.8m estimated tower, anchored
at actual source coordinates. This remains procedural, without photos.
"""
from pathlib import Path
import json
import zipfile
import shutil

from audit_city_builder_landmarks import measure_glb
from procedural_footprint_landmark import build_procedural_cluster
from rebuild_city_procedural_landmarks import dump_atomic

ROOT=Path(__file__).resolve().parents[1]
REGION=ROOT/'asia/china/guangdong/guangzhou/yuexiu'
RAW=ROOT/'raw-sources/guangzhou/yuexiu'
TOWER=985082314
PODIUM=985082317
TOWER_ID=f'yuexiu-lm-{TOWER}'
PODIUM_ID=f'yuexiu-lm-{PODIUM}'


def main():
    registry_path=REGION/'landmarks/registry.json'
    registry=json.loads(registry_path.read_text());entries=registry['landmarks']
    item=next(m for m in entries if m['id']==TOWER_ID)
    duplicate=next((m for m in entries if m['id']==PODIUM_ID),None)
    with zipfile.ZipFile(RAW/'osm.zip') as archive:
        fs=json.loads(archive.read('yuexiu/building.geojson'))['features']
    source={int(f['properties']['osm_id']):f for f in fs if int(f['properties']['osm_id']) in (PODIUM,TOWER)}
    components=[]
    for oid,levels,height,min_height,foundation in ((PODIUM,5,19.,0.,3.0),(TOWER,21,79.8,19.,.08)):
        f=source[oid];f=dict(f,properties=dict(f['properties'],**{'building:levels':str(levels)}))
        cand={'osmId':oid,'osmType':'way','lon':item['lon'],'lat':item['lat'],'yawDeg':0.}
        components.append(dict(cand=cand,feature=f,height_m=height,foundation_depth=foundation,base_offset=min_height,compact=False))
    path=REGION/item['file'];temp=path.with_name('.'+path.stem+'.source-rebuild.glb')
    try:
        stats,facts=build_procedural_cluster(temp,components,triangle_budget=730)
        geom=measure_glb(temp)
        assert abs(geom['maxY']-98.8)<.01 and geom['minY']<=-2.8 and geom['primitives']<=16
        temp.replace(path)
    finally:temp.unlink(missing_ok=True)
    refs=[f'https://www.openstreetmap.org/way/{PODIUM}',f'https://www.openstreetmap.org/way/{TOWER}']
    note='原始PBF记录同一人保大厦裙房5层、塔楼总26层且min_level=5。旧提取将层数26重复赋给两轮廓。采用3.8m/层估算裙房19m、塔楼19–98.8m。两者为同一建筑的物理构件，真实建筑高度未独立测量。'
    item.update(name='人保大厦（塔楼及裙房）',nameEn='PICC Tower and Podium',category='commercial_procedural',heightM=98.8,
                yawDeg=0.,scale=1.,replacesOsmIds=[TOWER,PODIUM],triangles=stats['triangles'],bytes=stats['bytes'],
                qualityTier='procedural-footprint',photoVerified=False,sourceFootprintCount=2,
                generator='pipeline/rebuild_guangzhou_picc_podium.py (source polygon LoD2+)',heightSource=note,
                description='原始OSM高低构件统一建立为一处程序化建筑，基于明确层数估算体量。')
    item['audit']={'officialName':'人保大厦','officialNameEn':'PICC Tower and Podium','architect':'未核实','architecturalHeightM':98.8,
                   'heightSource':note,'structuralSystem':'实际资料仅含原始OSM建筑组成及层数，真实结构未核实。',
                   'sourceFootprints':[{'sourceId':str(PODIUM),'minHeightM':0,'heightM':19,'originalLevels':5},
                                       {'sourceId':str(TOWER),'minHeightM':19,'heightM':98.8,'originalLevels':26,'originalMinLevel':5}],
                   'keyFeaturesVerified':[note,*facts],'photoReferences':[],'recentPhotoVerified':False,'referenceSources':refs,
                   'nightLighting':{'signature':'程序化低强度窗面光感，夜景实际布置待查。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']}}
    entries[:]=[m for m in entries if m['id']!=PODIUM_ID]
    dump_atomic(registry_path,registry)
    if duplicate:
        archive=RAW/'superseded-picc-podium';archive.mkdir(parents=True,exist_ok=True)
        (archive/'registry-entry.json').write_text(json.dumps(duplicate,ensure_ascii=False,indent=2)+'\n')
        for old in (REGION/duplicate['file'], REGION/'building'/f'{PODIUM_ID}.json'):
            if old.exists():shutil.move(old,archive/old.name)
    manifest_path=REGION/'manifest.json';manifest=json.loads(manifest_path.read_text());manifest['stats']['landmarksCount']=len(entries)
    manifest['stats']['landmarkBuildingsCount']=sum(m.get('countsTowardBuildingCoverage') is not False and m.get('category') not in ('bridge','ship','vessel','sculpture') for m in entries)
    dump_atomic(manifest_path,manifest)
    print(TOWER_ID,stats,'merged',TOWER,PODIUM)

if __name__=='__main__':main()
