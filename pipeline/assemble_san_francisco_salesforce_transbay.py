#!/usr/bin/env python3
"""Assemble independently photo-reviewed Transbay landmarks into one complete block."""
import json
import re
from pathlib import Path

REGION=Path('north-america/united-states/california/san-francisco/salesforce-transbay')
RAW=Path('raw-sources/san-francisco/salesforce-transbay')
REF=REGION/'building/references'

def read(path):return json.loads(path.read_text())
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')

ranked={x['rank']:x for x in read(RAW/'osm/tall.json')['buildings']}
landmarks=[]
for name in ['core','eight','swfc','wuhanbridge']:
    landmarks.extend(read(RAW/f'{name}-entries.json')['landmarks'])
assert len(landmarks)==len({a['id'] for a in landmarks})==32
by_rank={a['tallBuildingRank']:a for a in landmarks if 'tallBuildingRank' in a}
assert len(by_rank)==31 and set(by_rank)==set(ranked)
for rank,entry in by_rank.items():
    expected=ranked[rank]
    replaced={str(v).split('/')[-1] for v in entry['replacesOsmIds']}
    assert replaced.intersection([v.split('/')[-1] for v in expected['sourceIds']]),(rank,entry)
    if expected.get('physicalTowerPart'):
        assert entry.get('towerPartId')==expected['physicalTowerPart'],(rank,entry)
for a in landmarks:
    assert (REGION/a['file']).is_file()
    assert (REGION/'building'/f"{a['id']}.json").is_file()

manifest=read(REGION/'manifest.json')
put(REGION/'landmarks/registry.json',{'schemaVersion':'theworld.landmarks/v1','regionId':str(REGION),'landmarks':landmarks,'attribution':manifest['attribution']})
styles=read(REF/'style-overrides.json')['overrides']
inventory=read(RAW/'osm/inventory.json')
# General exterior material classifications follow OSM building use and tagged
# materials, supported by the open park/skyline photos. Unverified individual
# colors are visual estimates, not building-level photo claims.
reference='San Francisco General Plan urban design; Commons Salesforce and Millennium towers, San Francisco 2023-07-18; Salesforce Park and bus bridge, seen from Salesforce Tower'
for c in inventory['candidates']:
    tag=c['tags'];key=c['uid'].split('/')[-1]
    btype=tag.get('building','yes')
    if btype in ('residential','apartments','house','hotel'):
        archetype='residential_balcony_tower';mat='mat_facade_residential_modern'
    elif btype in ('industrial','warehouse','garage','parking','service'):
        archetype='industrial_depot';mat='mat_facade_industrial_metal'
    elif btype in ('school','university','church','civic'):
        archetype='academic_campus';mat='mat_facade_brick_academic'
    elif 'glass' in str(tag.get('building:material','')) or btype=='office':
        archetype='modern_curtain_tower';mat='mat_glass_curtain_sky'
    elif btype in ('commercial','retail'):
        archetype='commercial_mall';mat='mat_facade_office_stone'
    elif 'brick' in str(tag.get('building:material','')):
        archetype='academic_campus';mat='mat_facade_brick_academic'
    elif re.match(r'^\d+(?:\.\d+)?(?:\s*m)?$',str(tag.get('height',''))) and float(re.match(r'^\d+(?:\.\d+)?',str(tag['height'])).group(0))<21:
        archetype='commercial_mall';mat='mat_facade_office_stone'
    else:
        archetype='modern_curtain_tower';mat='mat_facade_office_stone'
    current=styles.setdefault(key,{})
    current.setdefault('reference',reference)
    current['archetype']=archetype
    current['facadeMaterial']=mat
    current.setdefault('roofShape','flat')
    current['roofMaterial']='mat_concrete_architectural'

for rank,a in by_rank.items():
    t=ranked[rank];oid=t['uid'].split('/')[-1]
    o=styles[oid]
    current=o.get('heightM',0)
    # A shared podium footprint is represented in LoD1 by the taller tower,
    # while the two distinct high-detail tower parts each appear in LoD3.
    siblings=[same for same in ranked.values() if same['uid']==t['uid']]
    h=max([by_rank[s['rank']]['heightM'] for s in siblings])
    o.update(heightM=h,heightSource=t['references'][0],reference=ranked[rank]['references'][0],archetype='modern_curtain_tower',facadeMaterial='mat_glass_curtain_sky',roofShape='flat')
for oid,h in [('80296709',99.1),('80296716',99.1),('80296724',20.3)]:
    o=styles[oid]
    o.update(heightM=h,heightSource='USGS 3DEP lidar actual component envelope and Hines four-storey atrium description',reference='https://www.hines.com/properties/101-second-street-san-francisco')
for oid in ['256065251','192883913','80296740','260291405','32946526','32946570','288716396','192026933','192026935']:
    styles[oid]['facadeMaterial']='mat_facade_office_stone'
for oid in ['72963089','693629257','260320982','359267373','438098525','227689990','251587650','441638842']:
    styles[oid]['archetype']='residential_balcony_tower'
corrections=read(RAW.parent/'metro/osm/reviewed-height-overrides.json')['overrides']
for oid in ['159280395','945361247']:
    c=corrections[oid]
    styles[oid].update(heightM=c['heightM'],heightSource=c['heightSource'],reference=c['source'],sourceIds=c['sourceIds'])
styles['542375290'].update(heightM=30.,reference='https://pcparch.com/work/salesforce-transit-center',includeAboveGround=True,archetype='civic_arena_hub',roofShape='flat')
put(REF/'style-overrides.json',{'overrides':styles})

# Consolidate the actual dossier photo evidence for discovery/QA.
refs=[]
for a in landmarks:
    dossier=read(REGION/'building'/f"{a['id']}.json")
    audit=dossier.get('architecturalAudit',{})
    for photo in audit.get('photoReferences',[]):
        refs.append({'landmarkId':a['id'],**photo})
put(REF/'scouted-references.json',{'regionId':str(REGION),'discoveryMode':'visualReview','references':refs})
print(f'Assembled {len(by_rank)} / {len(ranked)} tall buildings and Transit Center, {len(refs)} reviewed reference records.')
