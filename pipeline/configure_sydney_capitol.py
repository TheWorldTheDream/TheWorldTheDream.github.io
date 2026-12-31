#!/usr/bin/env python3
"""Register and audit Haymarket's four distinct photo-reviewed buildings."""
import collections,hashlib,json,math,struct,urllib.parse
import numpy as np
from build_sydney_capitol import REGION,RAW,REF,load,write
from build_region import RasterGrid
RID='oceania/australia/new-south-wales/sydney/capitol-sydney-central'
DATUM='Approximate AHD71 metres. Vertical CRS unconfirmed in the GA WCS GeoTIFF.'
INV=load(RAW/'osm/inventory.json')
TALL=load(RAW/'osm/tall.json')
GEO=load(REF)
PHOTOS=load(RAW/'photos/pitt-urls.json')
AUTHOR='TheWorld contributors (Codex)'


def photo(title,author,license,date,obs,view='Street level; AGL unknown.'):
    q=urllib.parse.quote(title.replace(' ','_'))
    return dict(author=author,license=license,url='https://commons.wikimedia.org/wiki/File:'+q,
                imageUrl='https://commons.wikimedia.org/wiki/Special:FilePath/'+q,date=date,
                observation=obs,cameraView=view,cameraHeightAGLM=None)


def pitt(key,obs):
    return dict(author='Wardle / project photographer (name not stated)',license='Reference-only professional photo; no image redistribution',
                url='https://wardle.studio/projects/477-pitt-street/',imageUrl=PHOTOS[key],date='Completed renovation gallery; exact capture date unknown',
                observation=obs,cameraView='Elevated DJI project photograph; exact altitude/AGL not available.',cameraHeightAGLM=None)


A={
 'sydney-central':dict(name='悉尼中心大厦',en='Sydney Central (477 Pitt Street)',type='tower',architect='Original 1991 Commonwealth development; Wardle adaptive re-cladding; Buildcorp',
  floors=31,height=152.3,struct='Reinforced-concrete office tower with 2023–2024 warm glass-reinforced concrete rainscreen, stepped midrise wings and original street heritage buildings.',
  features=['CVU architectural height 152.3 m and 31 floors; separate mapped 33/31/17/10/8-level parts identify physical core and attached office wings.','Original 1991 complex refurbished by Wardle: new thick warm GRC rainscreen and deep tapered rectangular grid framing, dark narrow glazed strips at corners. 2,405 piece GRC installation documented by Buildcorp.','Actual podium footprint retained except two separately mapped heritage entities (fire station cafe and Ennui), which remain independent in context. Raised roof terrace at top of the 10-floor north wing.'],
  photo=[pitt('pitt-aerial1','Actual elevated project photo reveals renovated warm projecting structural grid of tower, lower wing and partially planted podium terrace.'),
         pitt('pitt-aerial2','Front elevated detail photo verifies deep inward tapered recesses, cream/tan square cells, narrow glass corner strips, dark upper mechanical enclosure and facade cap.'),
         pitt('pitt-aerial3','Actual close oblique facade photo verifies the projecting geometry, 3D side reveal depth and dark glass. No window photograph is baked into the model.')],
  refs=['https://wardle.studio/projects/477-pitt-street/','https://buildcorp.com.au/project/477-on-pitt/','https://www.477pitt.com.au/discover/','https://www.skyscrapercenter.com/building/sydney-central/3861'],
  night='Restrained selected window occupancy simulation; modern lighted lobby and architectural warm accents. Exact operation not known.'),
 'capitol-theatre':dict(name='悉尼国会剧院',en='Capitol Theatre',type='cultural',architect='George McRae market architecture, later municipal Hippodrome conversion and 1928 theatre',
  floors=5,height=22.,struct='State Heritage Register theatre on the former 1892 New Belmore Markets, brick-and-masonry decorated exterior and auditorium stage volume.',
  features=['Original market facade features arched masonry bays, repeated decorative recessed panels, red brick and pale stone trim, central Campbell Street triangular gable.','Actual broad projecting black/gold theatre marquee, street doors and empty illuminated poster boxes. Proprietary show artwork deliberately excluded from original model.','2023 photograph verifies colourful event uplighting and warm marquee. Current 2023 day photo confirms actual Campbell Street front, arches and projecting awning.'],
  photo=[photo('Capitol Theatre Sydney 002a.jpg','Sardaka','CC BY-SA 4.0','2023-09-18','Modern theatre street-level exterior shows the actual recessed arched brickwork, long canopy lights and theatre entrance/canopy.'),
         photo('AUS Sydney, Central Business District, Campbell Street 009.jpg','-wuppertaler','CC BY 4.0','2023-02-28','Real 2023 evening image shows main central pediment, arched upper window, multicoloured event floodlighting, marquee lights and dark ground-floor bays.')],
  refs=['https://www.capitoltheatre.com.au/about/our-history','https://archives.cityofsydney.nsw.gov.au/nodes/view/63002','https://news.cityofsydney.nsw.gov.au/photos/historic-haymarket-landmark-returned-to-its-former-glory'],
  night='Warm marquee bulbs and independent blue/purple event accent lights inspired by documented 2023 festival photo. Daily vs event lighting exact program not known.'),
 'christ-church-st-laurence':dict(name='圣劳伦斯基督教堂',en='Christ Church St Laurence',type='church',architect='Henry Robertson; Edmund Blacket, later John Burcham Clamp',
  floors=3,height=41.,struct='1845 Gothic Revival Anglican church, sandstone walls, pointed tracery, steep slate nave roof, west bell tower and slate steeple.',
  features=['Church consecrated 1845; actual western George Street sandstone belfry with pointed Gothic entrance and tall pointed windows.','Mapped narrow site, tall tapered slate spire with separate metal cross, square sandstone tower, cornice bands.','Nave body with steep gable roof, side buttresses and dark recessed pointed stained glazing following actual irregular footprint. Spire height visual estimation; no survey figure asserted.'],
  photo=[photo('Christ Church St Laurence Sydney 001.jpg','J Bar','CC BY-SA 3.0','2006-12-17','Actual street exterior confirms the west sandstone square tower, pointed arched entrance/win­dows, cornice ledges, dark tall slate spire and cross.'),
         photo('(1)Christ Church St Laurence 034.jpg','Sardaka','CC BY-SA 4.0','2018-06-03','Sunset silhouette confirms steep slate steeple and distinctive metal cross profile.')],
  refs=['https://ccsl.org.au/','https://ausmed.arts.uwa.edu.au/items/show/1291','https://meetings.cityofsydney.nsw.gov.au/documents/s31043/Presentation%20for%20Item%203.pdf#page=15'],
  night='Subtle stained-glass and entry ambient light simulation; no verified daily lighting pattern.'),
 'great-southern-hotel':dict(name='大南方酒店',en='Great Southern Hotel',type='hotel',architect='Virgil D. Cizzio (later Renshaw), 1939',
  floors=5,height=19.,struct='Five-storey reinforced-concrete hotel, Interwar Stripped Classical brick exterior on George Street.',
  features=['City heritage impact statement explicitly describes a 1939 five-storey face-brick building, not OSM nine-storey tag.','Repeated brick pilasters, regularly spaced rectangular metal-framed windows, shallow stucco/cornice edges and central historic white metal hotel signage.','Actual street facade with trachyte/tiled lower wall, glazed entrance and dark projecting marquee.'],
  photo=[photo('The Great Southern Hotel on George St in Sydney.jpg','Bidgee','CC BY-SA 3.0','2013-03-13','Actual front street-level photo confirms five-storey brick structure, symmetrical white hotel signage, tall brick piers, upper sash windows and ground-level awning.','Camera -33.880833,151.205000; street view, exact AGL unknown.')],
  refs=['https://greatsouthernhotel.com.au/great-southern-hotel-sydney/','https://eplanning.cityofsydney.nsw.gov.au/Common/Integration/FileDownload.ashx?ext=PDF&filesize=301779&id=%21%21C2G9xFVGxjXvyU5GdlvuTqbGqGDdBB4BB%2FXT2g%3D%3DJTPSP8PWAA%3D%3D&modified=2009-10-09T16%3A02%3A33Z#page=3','https://eplanning.cityofsydney.nsw.gov.au/Common/Integration/FileDownload.ashx?ext=PDF&filesize=599534&id=%21%21e%2F3zg1nvkGY2OesONX%2B7xLBT%2BniqXqSnKsZn5w%3D%3Ds0WKTqpU3A%3D%3D&modified=2009-09-29T11%3A07%3A27Z#page=5'],
  night='Warm practical canopy and doorway lights plus subtle individual windows. Exact daily operation unknown.')
}


def asset_bounds(path):
    b=path.read_bytes();n=struct.unpack_from('<I',b,12)[0];d=json.loads(b[20:20+n]);ids={p['attributes']['POSITION'] for m in d['meshes'] for p in m['primitives']}
    return np.min([d['accessors'][i]['min'] for i in ids],axis=0),np.max([d['accessors'][i]['max'] for i in ids],axis=0)


def main():
    dem=load(RAW/'raster/dem.json');lc=load(RAW/'raster/landcover.json');grid=RasterGrid(load(RAW/'raster/ground.json'))
    su=load(RAW.parent/'planning/raster-summary.json');b=INV['bounds']
    authors=INV['sources']+[dem['attribution'],lc['attribution'],dict(name=AUTHOR,license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/')]
    def cam(name,a,heading,pitch,alt=None,end=None):
        lon,lat=a;d=dict(name=name,lon=lon,lat=lat,altM=round(grid.sample(lon,lat)+.35,3) if alt is None else alt,headingDeg=heading,pitchDeg=pitch)
        if end:
            x,y=end;d.update(endLon=x,endLat=y,endAltM=round(grid.sample(x,y)+.35,3) if alt is None else alt)
        return d
    m=dict(schemaVersion='theworld.region/v1',id=RID,adcode='17200',name='悉尼 · 海市场与国会剧院',nameEn='Sydney · Haymarket & Capitol Theatre',
      description='Haymarket真实连续街区，Capitol Theatre、悉尼中心大厦477 Pitt Street、Christ Church St Laurence、Great Southern Hotel。',
      coordinateSystem=dict(frame='ENU-Y-UP',units='meters',crs='EPSG:4326',verticalDatum=DATUM),origin=dict(lon=(b[0]+b[2])/2,lat=(b[1]+b[3])/2,altM=0.),bounds=b,
      waterLevelM=.03,minimumBuildingAreaM2=.1,lighting=dict(glassGain=.15,facadeGain=.60,roadGain=.45),
      spawnPoints=dict(overview=cam('Haymarket历史街区鸟瞰',(151.2085,-33.883),320,-28,255),
      drone=cam('Pitt Street低空巡飞',(151.20718,-33.88201),357,-14,66,(151.20704,-33.87965)),
      drive=cam('Pitt Street沿街',(151.20714,-33.88167),354,-1,None,(151.20703,-33.88015)),
      walk=cam('George Street历史建筑步道',(151.20491,-33.88097),195,-2,None,(151.20487,-33.88169))),
      attribution=authors)
    write(REGION/'manifest.json',m);write(RAW/'region-config.json',m)
    entries=[];review={};overrides={}
    for k,s in A.items():
        r=GEO[k];path=REGION/'landmarks'/f'{k}.glb';lo,hi=asset_bounds(path);height=round(float(hi[1]),3)
        ex=round(float(np.linalg.norm(np.maximum(np.abs(lo[[0,2]]),np.abs(hi[[0,2]]))))+2,2)
        e=dict(id=k,name=s['name'],nameEn=s['en'],category=s['type'],file=f'landmarks/{k}.glb',
          lon=r['lon'],lat=r['lat'],baseAltM=r['baseAltM'],yawDeg=0,scale=1.,heightM=s['height'] if k=='sydney-central' else height,
          cutoutRadiusM=0,replacesOsmIds=[r['uid']],extentRadiusM=ex,description=s['struct'],descriptionEn=s['struct'],author=AUTHOR,
          generator='pipeline/build_sydney_capitol.py',license='CC-BY-4.0')
        foc={'sydney-central':(85,10,340),'capitol-theatre':(174,9,95),'christ-church-st-laurence':(-85,7,84),'great-southern-hotel':(75,7,90)}[k]
        e.update(focusYawDeg=foc[0],focusPitchDeg=foc[1],focusDistanceM=foc[2])
        if k=='sydney-central':e['tallBuildingRank']=40
        entries.append(e);review[k]=s['photo']
        notes=['Actual parent OSM outlines, mapped tower parts where available, sampled GA local ground elevation and foundations at least 2.6m below the sampled terrain. Geometry is independently made and does not contain reference image pixels.',
               'Photographic dimensions, roof plant heights, external window reveal depth and detailed positions estimated. No exact calibrated AGL measurements for professional project photographs.']
        if k=='sydney-central':
            notes.append('CVU 31 occupied floors and 152.3m architectural height. Actual OSM mapped core 33 levels, 31-level main tower, 17/10/8-level wings; height stepping based on level tags and architectural dimensions. The separately mapped Fire Station Cafe and Ennui heritage footprints are excluded physically from the modeled podium; other heritage locations embedded in the mapped site may remain approximate.')
        if k=='great-southern-hotel':notes.append('OSM level count 9 disagrees with official heritage statement and the actual front photograph, both show a five-storey 1939 heritage main hotel. Model uses 5 levels and estimated 19m total height.')
        if k=='capitol-theatre':notes.append('Pride-colour event photo specifically shows 2023 temporary illumination; scene lighting is an original approximate scenario. No show art, ticket artwork or performance title reproduced.')
        refs=s['refs']+['https://www.openstreetmap.org/way/'+str(r['uid'])]+['https://www.openstreetmap.org/'+v['uid'] for v in r['parts']]
        write(REGION/'building'/f'{k}.json',dict(architecturalAudit=dict(officialName=s['en'],architect=s['architect'],architecturalHeightM=e['heightM'],floors=s['floors'],structuralSystem=s['struct'],keyFeaturesVerified=s['features'],modelAssumptions=notes,referenceSources=refs,photoReferences=s['photo'],nightLighting=dict(signature=s['night'],supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_glass_clear_structural','warm_marquee_bulb','theatre_blue_uplight','theatre_purple_uplight']))))
        overrides[str(r['uid'])]=dict(osmId=str(r['uid']),name=s['en'],heightM=e['heightM'],
           heightSource=s['refs'][0],archetype='modern_curtain_tower' if k=='sydney-central' else 'civic_arena_hub' if k=='capitol-theatre' else 'jiangnan_heritage',
           facadeMaterial='mat_facade_office_stone' if k=='sydney-central' else 'mat_facade_brick_academic',roofShape='gabled' if k=='christ-church-st-laurence' else 'flat',reference=s['photo'][0]['url'])
    write(REGION/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=RID,landmarks=entries,attribution=authors))
    for f in INV['candidates']:
        uid=f['uid'].split('/')[-1];t=f['tags'];name=t.get('name','');kind=t.get('building','');area=f['approximateAreaM2']
        if uid in overrides:continue
        if kind in ('apartments','residential'):
            arch='residential_balcony_tower';mat='mat_facade_residential_modern';roof='flat'
        elif kind in ('house','terrace') or t.get('historic') or 'Hotel' in name and t.get('building:levels','1') in ('1','2','3','4'):
            arch='jiangnan_heritage';mat='mat_facade_residential_warm';roof='gabled'
        elif kind in ('retail','restaurant'):
            arch='commercial_mall';mat='mat_facade_retail_podium';roof='flat'
        elif kind in ('commercial','office','hotel','yes') and area>350:
            arch='modern_curtain_tower';mat='mat_facade_office_stone';roof='flat'
        elif kind in ('public','church','civic','government'):
            arch='civic_arena_hub';mat='mat_facade_office_stone';roof='flat'
        elif kind in ('school','university'):
            arch='academic_campus';mat='mat_facade_brick_academic';roof='flat'
        else:arch='industrial_depot';mat='mat_facade_industrial_metal';roof='flat'
        ov=dict(osmId=uid,name=name,archetype=arch,facadeMaterial=mat,roofShape=t.get('roof:shape',roof),reference='OSM tag and local Haymarket photo evidence; individual context appearance is approximate.')
        try:
            h=float(t.get('height',''));ov.update(heightM=h,heightSource='OSM height tag')
        except ValueError:
            try:
                n=float(t.get('building:levels',''));ov.update(heightM=round(n*(3.05 if kind in ('apartments','residential','hotel') else 3.6),2),heightSource='OSM floor levels and estimated local story height')
            except ValueError:
                h=3.5 if area<60 else 6.0 if area<180 else 10.5
                ov.update(heightM=h,heightSource='Contextual size and use estimate; actual height unverified')
        # Preservation of the two small heritage properties inside Central complex.
        if uid in ('485291597','485291598'):ov.update(archetype='jiangnan_heritage',facadeMaterial='mat_facade_brick_academic',roofShape='gabled')
        overrides[uid]=ov
    write(REGION/'building/references/style-overrides.json',dict(schemaVersion='theworld.building-style-overrides/v1',regionId=RID,generatedAt='2027-01-01T00:00:00+08:00',summary=dict(totalOverrides=len(overrides),byArchetype=dict(collections.Counter(v['archetype'] for v in overrides.values()))),overrides=overrides))
    write(REGION/'building/references/reviewed.json',dict(usage='Open and publicly accessible photo references visually verified; use only architectural observations. No photography redistribution.',photos=review))
    write(REGION/'building/references/footprint-inventory.json',INV);write(REGION/'building/references/tall-inventory.json',TALL)
    write(REGION/'building/references/source-lineage.json',dict(vector=INV['sources'],sourceArchiveSha256=INV['sha256'],
      raster=dict(ground=dem['attribution'],landcover=lc['attribution'],verticalDatum=DATUM,valueHashes=su['valueHashes'],sourceHashes=su['sourceHashes']),
      coverage='67 valid OSM parent building outlines, four independent landmark buildings (5.97%) including all one >=100m ranked tower. No water features in the block.',
      geometrySha256=hashlib.sha256(REF.read_bytes()).hexdigest(),verticalPhotoNote='Professional elevated DJI pictures document current 477 Pitt Street finish; exact AGL unknown.'))


if __name__=='__main__':main()
