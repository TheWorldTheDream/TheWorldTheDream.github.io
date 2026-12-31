#!/usr/bin/env python3
"""Barangaroo South manifest, source credit, eight independent photo audits and registry."""
import json,zipfile,math
from pathlib import Path
from urllib.parse import quote
import numpy as np
import shapely as sh
from build_region import RasterGrid,LocalENU
from build_sydney_barangaroo_landmarks import MODELS,PARTS,cladding_audit

REGION=Path('oceania/australia/new-south-wales/sydney/barangaroo-south')
RAW=Path('raw-sources/sydney/barangaroo-south')
PLAN=RAW.parent/'planning'
REF=REGION/'building/references'
AUTHOR='TheWorld contributors (Codex)'
GEN='pipeline/build_sydney_barangaroo_landmarks.py'
MODES=['daily','asian_games','golden_gala','cyber_pulse']
def read(path):return json.loads(path.read_text())
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
src=read(RAW/'osm/attribution.json');raster=read(PLAN/'raster-summary.json');g=RasterGrid(read(RAW/'raster/ground.json'))
attr=[]
for item in src['sources']:
    v={k:a for k,a in item.items() if k not in ('ranges','queries','groups')}
    v['notes']=f"Frozen source archive SHA-256 {src['sha256']}; full source record in footprint-inventory.json."
    attr.append(v)
attr+=raster['sourceCredits']
attr.append({'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/','notes':'Original deterministic exterior geometry and PBR material use. Photo pixels are not redistributed.'})
attr.append({'name':'Barangaroo South finished grade approximation','license':'CC-BY-4.0','url':raster['siteGrade']['evidence'][0],'notes':raster['siteGrade']['method']+' Source: '+raster['siteGrade']['evidence'][1]})
license='TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)'
w,s,e,n=g.bounds
m={'schemaVersion':'theworld.region/v1','id':str(REGION),'adcode':'17200','name':'悉尼市 · 巴兰加鲁南部滨水商务区','nameEn':'Sydney, New South Wales — Barangaroo South','description':'悉尼港 Barangaroo South 整体精细滨水商务区，真实港湾地形、路网和地块，七座百米以上真建筑精模及滨水餐厅。','coordinateSystem':raster['coordinateSystem'],'origin':{'lon':round((w+e)/2,7),'lat':round((s+n)/2,7),'altM':0.0},'bounds':g.bounds,'license':license,'attribution':attr,'waterLevelM':.03,'maxShipOffsetM':8.,'minimumBuildingAreaM2':.1,'cbdBoxes':[g.bounds],'scenicBoxes':[],'lighting':{'glassGain':.14,'facadeGain':.66,'roadGain':.22}}
def route(name,a,b,alt,pitch):
    dlon=(b[0]-a[0])*math.cos(math.radians(a[1]));dlat=b[1]-a[1]
    aa,bb=(g.sample(*a)+.4,g.sample(*b)+.4) if alt is None else (alt,alt)
    return dict(name=name,lon=a[0],lat=a[1],altM=round(aa,3),headingDeg=round(math.degrees(math.atan2(dlon,dlat))%360,2),pitchDeg=pitch,endLon=b[0],endLat=b[1],endAltM=round(bb,3))
m['spawnPoints']={
 'overview':dict(name='悉尼港西岸 · 巴兰加鲁天际线',lon=151.1958,lat=-33.86396,altM=300,headingDeg=89,pitchDeg=-15,distanceM=720),
 'drone':route('巴兰加鲁滨水低空航线',(151.19935,-33.86755),(151.19925,-33.86065),83.,-5),
 'drive':route('Hickson Road · 巴兰加鲁商务区',(151.20307,-33.86411),(151.20279,-33.86136),None,2),
 'walk':route('Barangaroo Avenue 滨水步行',(151.201725,-33.865849),(151.201536,-33.862018),None,3),
 'cruise':route('Barangaroo至Circular Quay 港湾航段',(151.2000656,-33.8633592),(151.1992,-33.8606),.03,3),
 'rafting':route('Barangaroo港湾巡游',(151.2000656,-33.8633592),(151.1992,-33.8606),.03,3)}
put(REGION/'manifest.json',m)
with zipfile.ZipFile(RAW/'osm/barangaroo-south.zip') as z:
    fs=json.loads(z.read('barangaroo-south/building.geojson'))['features']
fmap={f['properties']['osm_id']:f for f in fs if f['properties'].get('osm_id')}
ranks={581013658:1,1068760240:3,1068760241:9,468557019:14,423824985:22,423824984:28,1068760242:119}
tall={x['rank']:x for x in read(PLAN/'tall/preliminary.json')}
part_map={f['properties']['id']:sh.geometry.shape(f['geometry']) for f in read(RAW/'photos/parts.geojson')['features'] if 'id' in f['properties']}
items={
 'crown-sydney':dict(cn='悉尼皇冠大厦',en='Crown Sydney / One Barangaroo',architect='WilkinsonEyre',category='tower',form='三叶扭升玻璃塔身、斜切曲面顶端、低翼及六层白色裙楼立面。',desc='Sculptural three-petal twisted glass tower, sloping crown, lower wing and white veiled podium.',source=['https://wilkinsoneyre.com/projects/one-barangaroo','https://www.boral.com.au/projects/crown-sydney'],assumption='The exact mapped tower-part outlines ways/786410713 and /786410714 and 40 m podium way/581013658 establish the separate attached high and lower wings. The high shaft twisting profile is a visual architectural reconstruction of the three-lobed outline, with the upper taper and crest approximated from the completed photographs. OSM 40m tag refers to the podium; 271.3m CVU height represents the whole building.'),
 'international-tower-one':dict(cn='巴兰加鲁国际塔楼一号',en='International Towers Sydney Tower 1',architect='Rogers Stirk Harbour + Partners',category='tower',form='真实偏置服务核心、红色端部遮阳翅片、玻璃幕墙与多层设备层分带。',desc='Independent glass office tower with offset service core, red end fins and expressed plant floors.',source=['https://rshp.com/projects/office/international-towers-sydney/','https://www.wsce.com.au/project/international-towers/'],assumption='Actual high tower outline way/581013659 and parent podium way/468557019. Height 217m, 49 floors as shown in CVU and Sydney city planning report. Individual fins and transfer floor spacings estimated from real images.'),
 'international-tower-two':dict(cn='巴兰加鲁国际塔楼二号',en='International Towers Sydney Tower 2',architect='Rogers Stirk Harbour + Partners',category='tower',form='不同的独立办公室圆弧翼楼、深色竖向晒遮、偏置设备核心及底部三层商业空间。',desc='Distinct central tower with rounded wings, muted dark fins, off-centre core and three-storey podium.',source=['https://rshp.com/projects/office/international-towers-sydney/','https://www.wsce.com.au/project/international-towers/'],assumption='Tower-part way/581013663 and its independently mapped parent way/423824985 define the podium and upper tower. 178m, 43 storeys according to CVU and engineering consultant. Precise glass panel and mechanical element dimensions estimated.'),
 'international-tower-three':dict(cn='巴兰加鲁国际塔楼三号',en='International Towers Sydney Tower 3',architect='Rogers Stirk Harbour + Partners',category='tower',form='三塔中较低的独立圆弧体量、暖色竖条、顶部设施屏和沿街裙房。',desc='Lower independent office tower with its own rounded floorplate, warm-hued end fins and rooftop service screen.',source=['https://rshp.com/projects/office/international-towers-sydney/','https://www.wsce.com.au/project/international-towers/'],assumption='Way/581013661 upper tower part and parent way/423824984 ground polygon. CVU architectural height 169m and engineering consultant 168m, both 39 storeys; 169m used to follow the published architectural-height convention.'),
 'barangaroo-house':dict(cn='巴兰加鲁之家',en='Barangaroo House',architect='Collins and Turner',category='civic',form='三层连续圆弧悬挑木质露台、炭化木条外壳、底层玻璃与绿植。',desc='Three organically rounded dining terraces, charred timber screen and planted balcony edges.',source=['https://www.collinsandturner.com/projects/barangaroo-house/','https://www.woodsolutions.com.au/case-studies/barangaroo-house-0'],assumption='Architect publishes three levels and cantilevered decks; 15.5m body height is inferred from visible proportions, not surveyed. Vegetation reaches approximately 16.35m; registry records model maximum. Organic curved overhangs and wooden screens are original exterior approximations.'),
 'one-sydney-harbour-one':dict(cn='悉尼港一号住宅楼',en='One Sydney Harbour Tower 1',architect='Renzo Piano Building Workshop, PTW and Guernier Architecture',category='tower',form='真实独立三角晶体平面、蓝银双层玻璃、细白层间挑檐、冬园与透明顶屏。',desc='Independent tall triangular crystalline residence, double-skin blue-silver glazing and open rooftop terrace screen.',source=['https://www.rpbw.com/project/one-sydney-harbour','https://www.ptw.com.au/project/one-sydney-harbour-apartments-completion','https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-6964-MOD-4%2120211201T053615.359+GMT'],assumption='Actual OSM way/1068760240 defines the elongated triangular plan. CVU architectural 247m and Lendlease 247m, 72 floors; PTW completed project quotes 250m (different datum or roof/technical dimension). Independent mapped corridor way/1414635219 shown in real architect photo spans the two tower lobbies at the third level; model includes physical bridge at the approximately 7.75–11.60m level.'),
 'one-sydney-harbour-two':dict(cn='悉尼港二号住宅楼',en='One Sydney Harbour Tower 2',architect='Renzo Piano Building Workshop, PTW and Guernier Architecture',category='tower',form='较低独立削角三角平面、蓝灰双层玻璃、连续浅银层线与退进顶部。',desc='Independent second crystalline residence with its own chamfered triangular plan, blue glass and rooftop screen.',source=['https://www.rpbw.com/project/one-sydney-harbour','https://www.ptw.com.au/project/one-sydney-harbour-apartments-completion','https://www.lendlease.com/projects/one-sydney-harbour/'],assumption='Exact OSM way/1068760241; CVU architectural 229.95m, 68 floors; OSM nominal 230m and PTW 235m datum-specific dimension. The tower remains independently placed and scaled, not a copy of Tower 1.'),
 'watermans-residences':dict(cn='Watermans滨水住宅楼',en='Waterman’s Residences',architect='Renzo Piano Building Workshop, PTW and Guernier Architecture',category='tower',form='第三座独立近三角体量、较厚浅色层间带、浅色底座与蓝绿色冬园玻璃。',desc='Distinct lower triangular residence with pale horizontal glass framing and two-storey sculpted street podium.',source=['https://www.rpbw.com/project/one-sydney-harbour','https://www.ptw.com.au/project/one-sydney-harbour-apartments-completion','https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-6966-MOD-4%2120220831T060605.671+GMT'],assumption='Independent plan way/1068760242, 104m CVU architectural height; PTW 107m RL/technical dimension. 29 floors chosen per published architectural count. Podium and roof screen details estimated from actual three-tower images and public design report.'),
}

def commons(title,author,license,view,obs):
    return dict(author=author,license=license,url='https://commons.wikimedia.org/wiki/File:'+quote(title.replace(' ','_')),imageUrl='https://commons.wikimedia.org/wiki/Special:FilePath/'+quote(title.replace(' ','_')),cameraView=view,cameraHeightAGLM=None,observation=obs)
official=read(RAW/'photos/official-refs.json');harbour=read(RAW/'photos/osh-refs.json')
def prof(author,page,url,view,obs):
    return dict(author=author,license='Reference-only; photographer rights retained; no image distribution',url=page,imageUrl=url,cameraView=view,cameraHeightAGLM=None,observation=obs)
crown_c=commons('Crown Sydney, One Sydney Harbour Tower 1 and 2, Barangaroo, NSW, 2026 01.jpg','Chris Olszewski','CC BY-SA 4.0','2026-10-31 waterfront street perspective -33.861008,151.202928; camera AGL unknown.','Completed Crown has curved, tapering blue glass upper shaft, lower curved wing and white vertical podium fins. Adjacent One Sydney Harbour residences are independently shaped and sized.')
it_c=commons('International Towers Sydney complete.jpg','MDRX','CC BY-SA 4.0','2016-12-25 camera -33.859769,151.200694 heading61°; AGL unknown.','Three completed towers show distinct heights, rounded ends, side service cores, red/dark/warm exterior fins, regular plant floors and full podiums.')
osh_c=commons('One Sydney Harbour Tower 1 and 2, Barangaroo, NSW, 2026 04.jpg','Chris Olszewski','CC BY-SA 4.0','2026-10-31 -33.859419,151.202147 heading173.46°. EXIF sea-level altitude 21.71m, actual AGL unknown.','The two taller independent apartments have crystal-thin triangular outlines, blue-silver glass, fine white horizontal floors and transparent rooftop screens; third tower stands farther south.')
house_c=commons('AUS Sydney, Central Business District, Darling Harbour 052.jpg','-wuppertaler','CC BY 4.0','2023-02-26 ground exterior, actual AGL unknown.','Rounded dark charred wood bowls stack in three layers, green planted terrace edges separate each, glass at base opens to waterfront walkway.')
entries=[];all_photos=[]
for slug,(oid,height,floors) in MODELS.items():
    info=items[slug];f=fmap[oid];a=f['properties'];lon=a['centroidLon'];lat=a['centroidLat'];enu=LocalENU(lon,lat)
    geom=sh.geometry.shape(f['geometry'])
    radius=math.ceil(max(math.hypot(*enu.to_xz(*c[:2])) for c in geom.exterior.coords))+4
    rheight=16.35 if slug=='barangaroo-house' else height
    entry=dict(id=slug,name=info['cn'],nameEn=info['en'],category=info['category'],file=f'landmarks/{slug}.glb',lon=lon,lat=lat,baseAltM=round(g.sample(lon,lat),3),yawDeg=0,scale=1.,cutoutRadiusM=0,replacesOsmIds=[oid],heightM=rheight,extentRadiusM=radius,focusYawDeg=-90,focusDistanceM=max(90,height*2.2),focusPitchDeg=10,description=info['form'],descriptionEn=info['desc'],author=AUTHOR,generator=GEN,license='CC-BY-4.0')
    if oid in ranks:
        entry['tallBuildingRank']=ranks[oid]
        if oid in (581013658,468557019,423824985,423824984):
            pid=PARTS[oid][0];entry['towerPartId']=f'way/{pid}'
            if pid in part_map:
                c=part_map[pid].centroid;entry['focusLon']=c.x;entry['focusLat']=c.y
    entries.append(entry)
    if slug=='crown-sydney':
        photos=[crown_c,prof('WilkinsonEyre project photographer','https://wilkinsoneyre.com/projects/one-barangaroo',official['crown1'],'Harbour wide completed view, AGL unknown.','Tower tapers and twists smoothly against bay, lower wing and podium form connected separate volumes.'),prof('WilkinsonEyre project photographer','https://wilkinsoneyre.com/projects/one-barangaroo',official['crown2'],'Elevated dusk terrace photo, AGL unknown.','Angled diagrid glazing, terrace railings and warm internal illumination visible.'),prof('WilkinsonEyre project photographer','https://wilkinsoneyre.com/projects/one-barangaroo',official['crown3'],'Promenade ground view, AGL unknown.','Long tapering tower with lower attached wing and pale silver-blue glass.')];struct='Twisted reinforced concrete hotel/residential tower with glazed three-petal sculptural form and veiled podium.'
    elif slug.startswith('international-tower'):
        photos=[it_c,prof('RSHP project photographer','https://rshp.com/projects/office/international-towers-sydney/',official['towers3'],'Completed across-harbour view, height unknown.',info['form']),prof('RSHP project photographer','https://rshp.com/projects/office/international-towers-sydney/',official['towers5'],'Elevated facade/crown close-up, AGL unknown.','Rounded wings, dense real projecting fins and expressed horizontal service bands with distinct red and muted palettes.')];struct='Post-tensioned concrete flat slab with offset service/stability core, glass curtain wall, cantilevered wings and expressed plant floors.'
    elif slug=='barangaroo-house':
        photos=[house_c,prof('Rory Gardiner / Collins and Turner','https://www.collinsandturner.com/projects/barangaroo-house/',official['house2'],'Actual exterior ground photo, AGL unknown.','Three suspended black timber-clad decks and planted outer edges are clearly distinguishable.'),prof('Rory Gardiner / Collins and Turner','https://www.collinsandturner.com/projects/barangaroo-house/',official['house4'],'Actual balcony and underside at sunset, AGL unknown.','Exposed charred timber linear fins beneath cantilevered deck, recessed glass dining area and warm lighting.')];struct='Cantilevered three-storey restaurant around a central core, charred timber dowel enclosure, glazed rooms and vegetated terrace edges.'
    else:
        photos=[osh_c,crown_c,prof('Rex Whiticker / Renzo Piano Building Workshop','https://www.rpbw.com/project/one-sydney-harbour',harbour[5],'Elevated upper terrace dusk photo, AGL unknown.','Actual independent triangular towers have facade glass modules, rooftop transparent screen, and warm individual occupied windows.'),prof('Rex Whiticker / Renzo Piano Building Workshop','https://www.rpbw.com/project/one-sydney-harbour',harbour[6],'Ground exterior across the street, AGL unknown.','All three towers show independent forms, pale horizontal divisions and glazed facades; the shorter Watermans residence is clearly distinguishable.')]
        if slug=='one-sydney-harbour-one':photos.append(prof('Renzo Piano Building Workshop','https://www.rpbw.com/project/one-sydney-harbour',harbour[8],'Ground built photograph, AGL unknown.','Transparent elevated walkway spans shared street-level circulation between the two independently mapped buildings.'))
        struct='Triangular concrete residential tower with articulated double-skin facade, wintergardens, transparent roof screening and sculpted GRC podium.'
    references=info['source']+['https://www.openstreetmap.org/way/'+str(oid)]+['https://www.openstreetmap.org/way/'+str(x) for x in PARTS.get(oid,[])]
    if oid in ranks:references.append(tall[ranks[oid]]['url'])
    a=dict(officialName=info['en'],architect=info['architect'],architecturalHeightM=height,floors=floors,structuralSystem=struct,keyFeaturesVerified=[info['form'],info['assumption']],modelAssumptions=['Original exterior geometry from exact frozen OSM footprint and tagged building parts where available. Detailed spacing and rooftop equipment interpreted from reviewed photos; no survey of individual facade modules.','Local ground aligned to GA raster with approximate AHD71 datum; former excavation is an estimated finished site grade constrained by Barangaroo development design guidance, not an as-built survey.',info['assumption']],referenceSources=references,photoReferences=photos,nightLighting={'signature':'Original warm occupied glazing and actual crown, entrance and external architectural accent lighting; exact luminaire design estimated visually.','supportedModes':MODES,'emissiveMaterials':['mat_glass_clear_structural','mat_led_accent_secondary']})
    if oid in ranks:a['tallBuildingRank']=ranks[oid]
    cladding_audit(slug,a)
    put(REGION/'building'/f'{slug}.json',{'architecturalAudit':a})
    all_photos.extend({'landmarkId':slug,**photo} for photo in photos)

put(REGION/'landmarks/registry.json',{'schemaVersion':'theworld.landmarks/v1','regionId':str(REGION),'landmarks':entries,'attribution':[attr[0],attr[-2]]})
put(REF/'footprint-inventory.json',read(RAW/'osm/inventory.json'))
put(REF/'scouted-references.json',{'regionId':str(REGION),'discoveryMode':'visualReview','references':all_photos})
put(REF/'elevation-reference.json',{'siteGrade':raster['siteGrade'],'waterReference':raster['waterReference'],'waterSource':raster['waterSource'],'region':raster['regions']['barangaroo-south']})
styles=read(RAW/'osm/height-overrides.json')['overrides']
for c in read(RAW/'osm/inventory.json')['candidates']:
    tag=c['tags'];k=c['uid'].split('/')[-1];b=tag.get('building','yes')
    if b in ('apartments','residential','hotel'):typ='residential_balcony_tower';fac='mat_facade_residential_modern'
    elif b in ('industrial','warehouse','garage','parking','service'):typ='industrial_depot';fac='mat_facade_industrial_metal'
    elif b in ('retail','commercial'):typ='commercial_mall';fac='mat_facade_office_stone'
    elif 'glass' in tag.get('building:material','') or b=='office':typ='modern_curtain_tower';fac='mat_glass_curtain_sky'
    else:typ='modern_curtain_tower';fac='mat_facade_office_stone'
    o=styles.setdefault(k,{});o.update(reference='Barangaroo observed streetscape and OSM building use/material',archetype=typ,facadeMaterial=fac,roofShape='flat',roofMaterial='mat_concrete_architectural')
for entry in entries:
    oid=entry['replacesOsmIds'][0];o=styles[str(oid)]
    if oid in ranks:
        o.update(heightM=entry['heightM'],heightSource=tall[ranks[oid]]['url'],reference=tall[ranks[oid]]['url'],archetype='modern_curtain_tower' if oid in (468557019,423824985,423824984) else 'residential_balcony_tower',facadeMaterial='mat_glass_curtain_sky')
    else:
        o.update(heightM=15.5,heightSource='Published three-storey count and measured-looking exterior photo proportions, estimated',reference='https://www.collinsandturner.com/projects/barangaroo-house/',archetype='commercial_mall',facadeMaterial='mat_facade_industrial_metal')
put(REF/'style-overrides.json',{'overrides':styles})
print(f'{len(entries)} independent landmarks with {len(all_photos)} reviewed photo references; seven >=100m.')
