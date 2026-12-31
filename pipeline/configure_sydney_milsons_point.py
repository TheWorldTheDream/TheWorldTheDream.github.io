#!/usr/bin/env python3
"""Metadata, audited styles, and placement for North Sydney harbour assets."""
import collections,json,hashlib,math,struct,zipfile
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from build_sydney_milsons_point import ROOT,REGION,LOCAL,RAW,REF,ORIGIN,BOUNDS,WATER,KEYS,load,write,bridge_decks
from build_region import RasterGrid

RID='oceania/australia/new-south-wales/sydney/milsons-point'
DATUM='Approximate AHD71 metres. Vertical CRS unconfirmed in the GA WCS GeoTIFF.'
GEO=load(REF)
PHOTOS=load(LOCAL/'photos/photo-meta.json')
INV=load(LOCAL/'osm/inventory.json')
DECKS=bridge_decks(GEO['bridge'])
SPECS={
 'crystal-palace':dict(name='月神公园水晶宫',en='Luna Park Crystal Palace',type='cultural',height=12.9,floors=2,
  architect='Historic 1935 Luna Park precinct; Luna Park building design team',structure='Rectangular 13-bay steel-framed heritage hall with hip roof and tall parapet walls.',
  features=['Cream-yellow plaster wall with recessed pointed-arch window bays, body pilasters and horizontal cornices.','The actual dark hipped roof rises behind crenellated walls and red conical turrets.','Original steel-frame hall, 1935; elevations visually estimated from contemporary NSW heritage photograph.'],
  photos=[('crystal','NSW heritage exterior shows yellow plaster, grey hipped roof, pointed arches and red conical turrets.'),('park-dusk','2024 ferry panorama verifies continued waterfront entertainment precinct and Crystal Palace context.')],
  refs=['https://en.wikipedia.org/wiki/Luna_Park_Sydney','https://www.oscarsgroup.com.au/oscars-group-acquires-sydney-icon/']),
 'luna-park-big-top':dict(name='月神公园大帐篷剧场',en='Luna Park Big Top',type='cultural',height=12.5,floors=2,
  architect='Luna Park Sydney redevelopment',structure='Large-span entertainment venue with curved lightweight roof, glazed frontage and brightly coloured awnings.',
  features=['Yellow/cream cladding and red/white/yellow decorative projecting awnings.','Wide curved roof and glazed shopfront/entrance with dark red support frames.','Two actual OSM footprint parts describe one building volume; counted once.'],
  photos=[('bigtop','2013 park-level exterior confirms sweeping curved canopy, bright yellow cladding and glazing.'),('seidler2','2024 photograph shows Big Top canopy and the adjacent concrete Seidler office buildings in use.')],
  refs=['https://www.oscarsgroup.com.au/oscars-group-acquires-sydney-icon/','https://www.lunaparksydney.com/']),
 'coney-island':dict(name='科尼岛游乐馆',en='Coney Island Funny Land',type='cultural',height=16.7,floors=2,
  architect='Luna Park Sydney heritage precinct',structure='1930s timber-frame entertainment hall with decorated fantasy/Art Deco entrance.',
  features=['Red and cream-orange entrance elevations and pointed twin flanking decorative towers.','Central red circular crest, ornate stepped cap details, recessed main entrance and playful awning.','Body mass follows actual elongated irregular footprint; roof and tower dimensions estimated from observed exterior.'],
  photos=[('coney','2008 exterior confirms fantasy towers, stepped spires, warm yellow-red stripes and central opening.'),('park-dusk','2024 ferry panorama corroborates operating heritage theme park; exact recent Coney Island paint scheme is not separately resolved.')],
  refs=['https://en.wikipedia.org/wiki/Luna_Park_Sydney','https://www.oscarsgroup.com.au/oscars-group-acquires-sydney-icon/']),
 'north-sydney-olympic-pool':dict(name='北悉尼奥林匹克泳池',en='North Sydney Olympic Pool',type='civic',height=17.3,floors=2,
  architect='North Sydney Council redevelopment team',structure='Redeveloped modern public aquatic centre with retained Art Deco brick features.',
  features=['Reopened 7 August 2026, new 25m indoor pool, 50m outdoor pool and spectator seating.','Contemporary white/tiled structure and geometric screen bands; dark glass and historic reddish masonry retained.','Five mapped building components represent one aquatic facility; actual outdoor 50m pool polygon way/23717445 is a non-building feature.'],
  photos=[('pool2026','September 2026 post-reopening photograph of the exterior/roof screen with the bridge above.'),('pool2026b','Post-reopening stair and pale blue/cream cladding geometry.'),('pool2026c','Post-reopening concession/retained brick-facing elevation.')],
  refs=['https://www.northsydney.nsw.gov.au/news/article/464/10-000-visitors-celebrate-north-sydney-olympic-pool-reopening','https://northsydneyolympicpool.com.au/swim/our-pools/the-olympic-pool/']),
 'seidler-offices':dict(name='哈里·塞德勒办公室与顶层公寓',en='Harry Seidler Offices and Penthouses',type='office',height=27.,floors=7,
  architect='Harry Seidler and Associates',structure='Successive office/penthouse additions from 1973, 1988 and 1994; exposed concrete elements and pre-stressed beam slabs on steep site.',
  features=['Concrete sunblades and expressed deep horizontal slab bands; glazed window bays recessed behind a rectilinear facade grid.','Three mapped components at 2, 2A and 4 Glen Street follow independently sampled steep grade.','Additional white office-grid bays and balcony elements; visible board-formed concrete.'],
  photos=[('seidler1','2019 exterior confirms deep exposed concrete slab bands, bracing and repetitive grey concrete fins.'),('seidler2','2024 park viewpoint shows adjoining stepped pale concrete office masses and grid bay pattern above Big Top.')],
  refs=['https://seidler.net.au/earlier/projects/016.html']),
 'aqualuna':dict(name='Aqualuna 波浪公寓',en='Aqualuna',type='residential',height=27.92,floors=8,
  architect='Koichi Takada Architects; Ceerose builder',structure='Residential apartment block with wave-shaped balconies and transparent glass balustrades.',
  features=['Eight residential levels, 63 apartments and five retail tenancies; construction account calls building nine levels including service/ground.','Distinctive flowing dark/gray balcony ribbons, sculpted transparent glass railings and recessed full-height glazing.','Exact mapped footprint, custom geometric wave bands; rooftop plant dimensions and wave amplitude visual approximations.'],
  photos=[('park-dusk','2024 harbour panorama provides Milsons Point street and coastal setting; precise facade comes from the builder construction photograph.')],
  refs=['https://ceerose.com.au/project/aqualuna/','https://ancr.com.au/wp-content/uploads/project_gallery/aqualuna.pdf#page=1','https://axiomgroup.com.au/products/download/suite_system_drawing_pdf/productcatalogue#page=9']),
 'sydney-harbour-bridge':dict(name='悉尼海港大桥',en='Sydney Harbour Bridge',type='bridge',height=135.6,floors=0,
  architect='J. J. C. Bradfield; Dorman Long and Co.; Ralph Freeman',structure='Two-hinged steel arch with twin 28-panel arch trusses, deep deck girder, railway and highway approaches, four granite-clad concrete pylons.',
  features=['Published arch span 503 m, full steel approach length 1,149 m, crown 134 m and pylon height 89 m above reference sea level.','Arch truss depth 57 m at ends, 18 m at crown; actual mapped paired pylon coordinates and bridge alignment.','Measured map axes and published engineering roadway top about 52 m, navigation clearance about 49 m; deck profile modeled 1:40 historical bridge approach grades and terrain-matched end transitions.','Eight road lanes, two railway tracks, pedestrian/cyclist walkways, physical deck steelwork, suspenders, diagonal/lateral struts, riveted plates, masonry pylons and open portals.'],
  photos=[('bridge-close','2024 close shore view confirms dark painted arch trusses, tall stone-clad pylon and visible hinge position.'),('bridge-pylons','2012 walkway photograph shows granite-faced towers with stepped cornices, passage portals and rail enclosure.'),('park-aerial','Elevated view from Luna Park Ferris wheel: side-by-side arches, vertical suspension rods, lattice diagonals, deck and river. Luna Park official height of the wheel is 40 m; camera lies within the wheel height range, exact AGL unknown.'),('bridge-aerial','Aircraft photograph shows whole bridge span, arch, four stone pylons and adjacent north/south shores; exact AGL unknown.'),('bridge-night','2019 Vivid Sydney shows programmed coloured accent lights along the arch and road light row.'),('park-night','2024 waterfront night view confirms warm illumination of bridge and pylon plus surrounding buildings.')],
  refs=['https://portal.engineersaustralia.org.au/heritage/sydney-harbour-bridge-1932','https://www.transport.nsw.gov.au/system/files/media/documents/2023/sydney-harbour-bridge-conservation-management-plan_0.pdf#page=133','https://www.transport.nsw.gov.au/system/files/media/documents/2023/harbour-bridge-history.pdf#page=3','https://www.lunaparksydney.com/blog/history-of-the-iconic-ferris-wheel','https://railknowledgebank.com/Presto/content/GetDoc.axd?attchmnt=True&ctID=MjE1ZTI4YzctZjc1YS00MzQ4LTkyY2UtMDJmNTgxYjg2ZDA5&pID=MTQ3Ng%3D%3D&rID=NTcwMA%3D%3D&rIdx=MTAxNjE%3D&uSesDM=False#page=4'])
}


def actual_bounds(path):
    b=path.read_bytes();l=struct.unpack_from('<I',b,12)[0];g=json.loads(b[20:20+l]);ids={p['attributes']['POSITION'] for m in g['meshes'] for p in m['primitives']}
    lo=np.min([g['accessors'][i]['min'] for i in ids],axis=0);hi=np.max([g['accessors'][i]['max'] for i in ids],axis=0)
    return lo,hi


def photos_for(k,spec):
    refs=[]
    for key,observation in spec['photos']:
        d=PHOTOS[key]
        assert d.get('url') and d.get('license'),d
        refs.append(dict(author=d['author'].strip(),license=d['license'],url=d['url'],
            imageUrl=d['url'].replace('/wiki/File:','/wiki/Special:FilePath/'),date=d['date'],observation=observation,
            cameraView='Photo metadata '+d['date']+'; camera position '+str(d['cameraCoordinates'])+'; absolute AGL unknown.',cameraHeightAGLM=None))
    if k=='sydney-harbour-bridge':
        for item in refs:
            if 'ferris_wheel' in item['url']:
                item.update(cameraHeightUpperBoundM=40.,altitudeEvidence='Camera on Luna Park Ferris wheel; operator states maximum ride height 40 metres. Exact elevation unknown. https://www.lunaparksydney.com/blog/history-of-the-iconic-ferris-wheel')
    if k=='aqualuna':
        refs.append(dict(author='ANCR project photographer / Ceerose',license='Reference-only professional photo; redistribution not licensed',url='https://ancr.com.au/wp-content/uploads/project_gallery/aqualuna.pdf#page=1',
            imageUrl='https://ancr.com.au/wp-content/uploads/project_gallery/aqualuna.pdf#page=1',date='2020, project completion report',
            observation='Actual post-completion blue-hour photo confirms broad wave-shaped balcony ribbons, full-height glazing and bright warm room interiors. The photo was visually inspected and no pixels were reused.',
            cameraView='Street-level oblique built-project photo; AGL unknown.',cameraHeightAGLM=None))
    return refs


def write_region():
    dem=load(LOCAL/'raster/dem.json');ground=RasterGrid(load(LOCAL/'raster/ground.json'));lc=load(LOCAL/'raster/landcover.json')
    authors=INV['sources']+[dem['attribution'],lc['attribution'],dict(name='TheWorld contributors (Codex)',license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/')]
    def spawn(name,coords,heading,pitch,alt=None,end=None):
        lon,lat=coords
        out=dict(name=name,lon=lon,lat=lat,altM=round(ground.sample(lon,lat)+.35,3) if alt is None else alt,headingDeg=heading,pitchDeg=pitch)
        if end:
            x,y=end;out.update(endLon=x,endLat=y,endAltM=round(ground.sample(x,y)+.35,3) if alt is None else alt)
        return out
    meta=dict(schemaVersion='theworld.region/v1',id=RID,adcode='15950',name='悉尼 · 米尔森角与月神公园',nameEn='Sydney · Milsons Point & Luna Park',
        description='北悉尼滨水、月神公园历史建筑和2026年重开的奥林匹克泳池，贯通悉尼海港大桥的真实 3D 区块。',
        coordinateSystem=dict(frame='ENU-Y-UP',units='meters',crs='EPSG:4326',verticalDatum=DATUM),
        origin=dict(lon=ORIGIN[0],lat=ORIGIN[1],altM=0.),bounds=BOUNDS,waterLevelM=WATER,minimumBuildingAreaM2=.1,
        lighting=dict(glassGain=.14,facadeGain=.56,roadGain=.46),roadDecks=DECKS,
        spawnPoints=dict(
            overview=spawn('薰衣草湾与海港桥西侧鸟瞰',(151.2057,-33.8515),50,-26,190),
            drone=spawn('月神公园滨水低空飞行',(151.2083,-33.8498),17,-12,35,(151.2086,-33.8475)),
            drive=spawn('海港大桥北岸桥面',(151.21193,-33.8500),207,-3,49.5,(151.21113,-33.8511)),
            walk=spawn('月神公园滨水步道',(151.21012,-33.84878),331,-2,None,(151.20947,-33.84745))),
        attribution=authors)
    write(REGION/'manifest.json',meta);write(LOCAL/'region-config.json',meta)
    entries=[];review={};overrides={}
    for k,spec in SPECS.items():
        bridge=k=='sydney-harbour-bridge';record=GEO['bridge'] if bridge else GEO['buildings'][k]
        ids=[156584774,382401361] if bridge else KEYS[k]
        path=REGION/'landmarks'/f'{k}.glb'
        lo,hi=actual_bounds(path);height=round(float(hi[1]),3)
        extent=float(np.linalg.norm(np.maximum(np.abs(lo[[0,2]]),np.abs(hi[[0,2]]))))+2
        e=dict(id=k,name=spec['name'],nameEn=spec['en'],category=spec['type'],file=f'landmarks/{k}.glb',
            lon=record['lon'],lat=record['lat'],baseAltM=record['baseAltM'],yawDeg=0,scale=1.0,heightM=height,
            extentRadiusM=round(extent,2),cutoutRadiusM=0,replacesOsmIds=ids,
            focusDistanceM=900 if bridge else max(55.,extent*2.1),focusYawDeg=86 if bridge else 145,focusPitchDeg=11 if bridge else 19,
            description='；'.join(spec['features']),descriptionEn=spec['structure'],author='TheWorld contributors (Codex)',generator='pipeline/build_sydney_milsons_point.py',license='CC-BY-4.0')
        view={'crystal-palace':(-88,14,105),'luna-park-big-top':(-105,8,94),
              'coney-island':(-18,7,84),'north-sydney-olympic-pool':(-112,20,112),
              'seidler-offices':(-86,4,94),'aqualuna':(25,16,78)}
        if not bridge:
            yaw,pitch,distance=view[k]
            e.update(focusYawDeg=yaw,focusPitchDeg=pitch,focusDistanceM=distance)
            if k=='north-sydney-olympic-pool':e.update(focusLon=151.21113,focusLat=-33.84927,focusAltM=9.)
        if bridge:
            e.update(countsTowardBuildingCoverage=False,focusLon=151.2106758,focusLat=-33.8522825,focusAltM=77.,focusDistanceM=970.,focusYawDeg=102.,focusPitchDeg=11)
        entries.append(e)
        photo=photos_for(k,spec);review[k]=photo
        notes=['Mapped OSM outline and ground samples supply model proportions, not photographic geometry. No reference photograph pixels are embedded. Observed external features, window widths, fine details and site grade are reproducible original approximations.',
               f'Ground placement is in metres ({DATUM}); below local ground foundation skirts and separate physical building parts present. No exact AGL measurement is claimed; the bridge Ferris wheel viewpoint is bounded by operator-published 40 m ride height.']
        if bridge:notes+=['Full bridge represented independently; excluded bridge components do not contribute to building numerator. Official 503m main span, 1,149m approach length, 89m pylon and 134m arch crown used; actual axes anchored to OSM. Approximate engineering deck curve uses 52m centre and 1:40 gradients with GA terrain-connected transition endpoints; source data not surveyed bridge deck. The same absolute height profile covers all road ways used by the city connector. Model truss member section sizes, curvatures, ramp steel supports, opening details and submerged support depths are visual engineering approximations.',
                         'Actual daily lights and Vivid festival lights are visually distinguished in sources. Per-model simulated blue accent points are optional artistic four-mode lighting, not a claim of the exact Vivid choreography.']
        if k=='north-sydney-olympic-pool':notes.append('Current reopening photos confirm the facility as of September 2026. Outdoor water level estimated from neighbouring DTM, not surveyed; historical shapes are not rebuilt where current appearance is unknown. Pool surface does not count as a building.')
        if k=='aqualuna':notes.append('Professional project completion photograph (reference-only) provides precise facade evidence and separate open panorama provides neighbourhood context. No photo material reused.')
        write(REGION/'building'/f'{k}.json',dict(architecturalAudit=dict(
            officialName=spec['en'],architect=spec['architect'],architecturalHeightM=height,floors=spec['floors'],structuralSystem=spec['structure'],
            keyFeaturesVerified=spec['features'],modelAssumptions=notes,
            referenceSources=spec['refs']+['https://www.openstreetmap.org/way/'+str(i) for i in ids],
            photoReferences=photo,nightLighting=dict(signature='Daily practical warm lighting with scene-based emissive variants; exact daily operating pattern unknown.' if not bridge else 'Warm roadway/pylon lighting with approximate Vivid accent emissions.',
            supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_glass_clear_structural','mat_led_accent_secondary']))))
        if not bridge:
            for uid in ids:overrides[str(uid)]=dict(osmId=str(uid),name=spec['en'],heightM=height,heightSource='Measured exterior proportions estimated from architectural source and observed photos; actual terrain-relative height approximate.',archetype='residential_balcony_tower' if k=='aqualuna' else 'modern_curtain_tower' if k=='seidler-offices' else 'civic_arena_hub',facadeMaterial='mat_facade_residential_modern' if k in ('aqualuna','seidler-offices') else 'mat_facade_office_stone',roofShape='flat' if k not in ('crystal-palace','coney-island') else 'gabled',reference=photo[0]['url'])
    write(REGION/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=RID,landmarks=entries,attribution=authors))
    write(REGION/'building/references/reviewed.json',dict(usage='All referenced photographs visually inspected; no imagery included in distributed meshes.',photos=review))
    write(REGION/'building/references/footprint-inventory.json',INV)
    summ=load(RAW/'planning/raster-summary.json')
    write(REGION/'building/references/source-lineage.json',dict(vector=INV,raster=dict(ground=dem['attribution'],landcover=lc['attribution'],verticalDatum=DATUM,valueHashes=summ['valueHashes'],sourceHashes=summ['sourceHashes']),
       coverage='107 valid independent building footprints, six photo-verified building landmarks plus one non-building full bridge. All valid background records retained unless replaced by modeled physical structure.',
       sourceArchiveHash=INV['sha256'],buildingParts='Multiple connected components of Big Top, Pool and Seidler follow separate mapped footprints, replacing only recorded IDs.',waterReference=summ['waterReference'],
       bridgeProfile=dict(source='Published engineering and approximate GA DTM endpoints; not measured lidar bridge deck.',file='building/references/model-geometry.json',sha256=hashlib.sha256(REF.read_bytes()).hexdigest()),
       sourcePhotoNote='All photos are references only and have no redistributed pixels.'))
    for f in INV['candidates']:
        tag=f['tags'];uid=f['uid'].split('/')[-1]
        if uid in overrides:continue
        name=tag.get('name','');kind=tag.get('building','');a=f['approximateAreaM2']
        if kind in ('apartments','residential'):
            arch='residential_balcony_tower';mat='mat_facade_residential_warm' if tag.get('building:levels','1') in ('1','2','3') else 'mat_facade_residential_modern';roof='flat'
        elif kind in ('house','detached','semidetached_house','terrace') or tag.get('historic')=='building':
            arch='jiangnan_heritage';mat='mat_facade_residential_warm';roof='gabled'
        elif kind in ('commercial','office'):
            arch='modern_curtain_tower';mat='mat_glass_curtain_sky';roof='flat'
        elif kind in ('retail','kiosk') or name in ('Hungry Horse','Luna Lounge','Milson Village','Milsons Landing'):
            arch='commercial_mall';mat='mat_facade_retail_podium';roof='flat'
        elif name or kind in ('public','civic','toilets'):
            arch='civic_arena_hub';mat='mat_facade_office_stone';roof='flat'
        elif a<50 or kind in ('shed','service','garage'):
            arch='industrial_depot';mat='mat_facade_industrial_metal';roof='flat'
        else:
            arch='residential_balcony_tower';mat='mat_facade_residential_modern';roof='flat'
        ov=dict(osmId=uid,name=name,archetype=arch,facadeMaterial=mat,roofShape=tag.get('roof:shape',roof),
                reference='OpenStreetMap building type, roof tag where available, and reviewed Milsons Point photographs. Canonical type label identifies generator family, not historical regional style.')
        try:
            h=float(tag.get('height',''))
            if h>0:ov.update(heightM=h,heightSource='OSM height tag')
        except ValueError:
            try:
                levels=float(tag.get('building:levels',''))
                if levels>0:ov.update(heightM=round(levels*(3.05 if kind in ('residential','apartments') else 3.35),2),heightSource='OSM building:levels; approximate floor-to-floor height')
            except ValueError:
                # A recurring small amusement-park footprint must not become a tall tower.
                h=2.9 if a<20 else 4.1 if a<90 else 6.6 if a<350 else 9.0
                ov.update(heightM=h,heightSource='Contextual footprint size and reviewed low-rise architecture; actual individual height unknown')
        overrides[uid]=ov
    write(REGION/'building/references/style-overrides.json',dict(schemaVersion='theworld.building-style-overrides/v1',regionId=RID,
              generatedAt=datetime.now(timezone.utc).isoformat(),summary=dict(totalOverrides=len(overrides),byArchetype=dict(collections.Counter(v['archetype'] for v in overrides.values()))),overrides=overrides))


if __name__=='__main__':write_region()
