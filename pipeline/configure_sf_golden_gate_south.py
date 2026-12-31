#!/usr/bin/env python3
"""Write the Golden Gate pilot metadata, local audit ledger and measured styles."""
import json
import hashlib
import math
import urllib.parse
import zipfile
from pathlib import Path
from build_sf_golden_gate_south import REGION, RAW, REF, ORIGIN, BOUNDS, WATER, load, write, bridge_roads
from build_region import RasterGrid
from sync_building_provenance import inspect_glb_provenance

RID='north-america/united-states/california/san-francisco/golden-gate-south'
SOURCES=RAW/'golden-gate-south'
OSM=load(SOURCES/'osm/attribution.json')
DATA=load(REF)
GRID=RasterGrid(load(SOURCES/'raster/ground.json'))
PHOTOS={}


def commons(key, filename, artist, license_name, date, viewpoint, observation, altitude='Unknown above-ground camera height'):
    u='https://commons.wikimedia.org/wiki/File:'+urllib.parse.quote(filename.replace(' ','_'))
    PHOTOS[key]=dict(source=u,title='File:'+filename,author=artist,license=license_name,date=date,
                     viewpoint=viewpoint,altitudeEvidence=altitude,observation=observation)


commons('bridge_aerial','Aerial view of Golden Gate Bridge from the south dllu.jpg','Daniel L. Lu (Dllu)','CC BY-SA 4.0','2018-04-14','Elevated aircraft view from the southern approach, north-facing','Full suspension span, Art Deco towers, two main cables, three-lane carriageways and south pier protective fender.','Aircraft Cessna 172M; AGL unverified.')
commons('bridge_east','Golden Gate Bridge, San Francisco, California LCCN2013630254.tif','Carol M. Highsmith','Public domain, Library of Congress','2012-06-05','Presidio east overlook toward the south tower','Two red tower legs, four crossbeams, suspension curves and lower X bracing.')
commons('bridge_night','Golden Gate Bridge by night.jpg','Daniel Schwen','CC BY-SA 3.0','2004-09-12','Elevated northern shore looking southwest','Warm amber deck light line and amber tower floods, red aviation lights; north and south towers visible.')
commons('bridge_rivets','Rivets on the Golden Gate bridge in San Francisco 106.jpg','Guillaume Paumier','CC BY-3.0','2010-09-25','East sidewalk close-up of southern tower','Rounded rivet heads rise from orange painted overlapping steel plates; visible bands and vertical seams.')
commons('bridge_cables','Cables of the Golden Gate bridge in San Francisco 125.jpg','Guillaume Paumier','CC BY-3.0','2010-09-25','East sidewalk detail of suspender cables','Paired red-orange wire ropes and rectangular connector plate with two large rounded bolt heads.')
commons('bridge_tower_pillar','Golden Gate bridge pillar.jpg','Calibas','CC BY-SA 4.0','2007-11-25','Deck-level viewpoint looking up tower','International Orange box columns, repeated raised chevrons, three stepped portal knees, vertical plate seams and narrow service ledges.')
commons('bridge_tower_detail','Golden Gate Bridge, detail South tower.jpg','Louis H. G.','CC BY-SA 4.0','2018-07-20','Upward close-up of southern tower steelwork','Overlapping riveted plate splices and deep chevron panel and bracket relief.')
commons('bridge_deck_high','Line2003 - Flickr - NOAA Photo Library.jpg','NOAA Photo Library','Public domain, U.S. Government','Date not recorded','View down from top of southern tower','Six road lanes, twin separate concrete pedestrian walkways, substantial outer railings and circular protective fender.','Elevated tower viewpoint; approximately the 227m tower elevation over water, AGL not established.')
commons('fort_aerial','Fort Point Aerial2.jpg','U.S. Army','Public domain','Unknown; archival photograph','High oblique above historic fort, facing west','Irregular brick outer walls, open central parade court, wall-top artillery emplacements, bridge arch straddles historic fort.','Elevated photograph; AGL unknown.')
commons('fort_inner','The interior of Fort Point.jpg','Mike Seager Thomas','CC BY-SA 4.0','2023-03-10','Courtyard, upper tier','Open internal brick casemate arches, deep reveals, granite piers and parapet; current bridge casts truss shadow.')
commons('fort_inner2','San Francisco (California, USA), Fort Point -- 2012 -- 2.jpg','Dietmar Rabich','CC BY-SA 4.0','2012-07-12','Courtyard facing upper fort and bridge arch','Three tiers of arched rooms, stone lower piers and upper brick arches, steel Fort Point arch beyond.')
commons('round','Roundhouse Cafe.jpg','Cullen328 (Jim Heaphy)','CC BY-SA 3.0','2019-04-03','Southeast foot of stairs looking northwest','Curved glass band in red mullions, deep round overhang, cream plinth and exterior terrace with red rail.')
commons('round_side','Garden near the Golden Gate Bridge, San Francisco, California LCCN2013630255.tif','Carol M. Highsmith','Public domain, Library of Congress','2012-06-05','From visitor plaza below the round house','Balcony, red fascia, rounded overhang and continuous panes.')
commons('round_road','Mapillary (jkl9dl411fov315x3vzqfq) (lvl5) 2018-07-15 16H51M30S365.jpg','lvl5 (Mapillary)','CC BY-SA 4.0','2018-07-15','Northbound road street photograph','West side partly solid, upper rear tier with circular vents, projecting roof, entrance glazing.')
commons('cafe','The Golden Gate National Recreation Area, San Francisco, California LCCN2013630479.tif','Carol M. Highsmith','Public domain, Library of Congress','2012-06-05','Strauss Plaza facing the Bridge Cafe','Cream and red Art Deco kiosk, long wrap-around glazing with mullions, rounded stepped overhang and two upper circular louvered vents.')
commons('welcome','The Golden Gate National Recreation Area, San Francisco, California LCCN2013630482.tif','Carol M. Highsmith','Public domain, Library of Congress','2012-06-05','Across street from south entrance plaza','Orange rectilinear panelled exterior, large glazed openings and raised glass clerestory with broad orange roof.')
commons('welcome_recent','Golden Gate Bridge Welcome Center 1 2024-06-27.jpg','Fastily','CC BY-SA 4.0','2024-06-01 (metadata)','Street-level camera across approach road','2024 exterior confirms roof strip, panels, street frontage and silhouette.')
commons('welcome_night','Golden Gate Bridge Welcome Center 2 2016-11-13.jpg','Fastily','CC BY-SA 4.0','2016-11-10 (metadata)','Visitor plaza at night','Warm area lighting and low interior glow, orange facade and glass entrance remain identifiable.')
commons('administration','Golden Gate Bridge North Traffic.jpg','ChunChe, Hung','CC BY-SA 4.0','2019-05-12','Across approach carriageway from east','Beige two-storey administration structure, deep flat roof overhang, tall dark windows above and attached garage/service wings.')
commons('warming_front','The Presidio - Warming Hut - March 2018 (0240).jpg','Gregory Varnum','CC BY-SA 4.0','2018-03-01','East-facing gable frontage from near plaza','Cream horizontal clapboard, centered double timber doors, individual upper sash window and pitched gable.')
commons('warming_side','The Presidio - Warming Hut - March 2018 (0241).jpg','Gregory Varnum','CC BY-SA 4.0','2018-03-01','Waterfront side of building','Cream lapped siding, vertically proportioned multi-pane sash, signage and regular horizontal courses.')

PROTOTYPES={
 'fort-point':dict(name='波因特堡',en='Fort Point National Historic Site',category='fort',height=15.0,floors=3,architect='U.S. Army Corps of Engineers',structure='Brick and granite Third System seacoast fort with vaulted casemates',features=['Irregular perimeter with bastions, three masonry tiers and open courtyard','Deep segmental arcade bays, granite stringcourses, thin exterior gun embrasures','Roof-level gun terraces and low parapet beneath bridge arch'],night='Restrained warm practical lighting; the exact night operation schedule is unverified.',photos=['fort_aerial','fort_inner','fort_inner2'],sources=['https://www.nps.gov/fopo/learn/historyculture/index.htm','https://www.nps.gov/goga/learn/historyculture/upload/2006-fopo-hsr.pdf'],notes='Outer and inner courtyard boundaries from OSM relation 5504536. Nominal 15 m height from OSM. Arch radii, apertures, mortar courses and gun emplacements were fitted to observed photographs; approximate architectural relief, not a detailed interior reconstruction.'),
 'round-house-cafe':dict(name='圆屋咖啡馆',en='Round House Cafe',category='commercial',height=6.82,floors=1,architect='Vincent G. Raney / Alfred Finnila (historical sources differ)',structure='Circular Streamline Moderne restaurant; stucco and glazed picture windows on cantilevered deck',features=['Approximately circular 18 m OSM roof envelope and deep cantilever','Red radial frames, continuous picture-window band on three quarters of facade','Upper rear roof sector with round ventilation openings and red terrace stair'],night='Warm interior glow and practical lamps; no verified night color program.',photos=['round','round_side','round_road'],sources=['https://presidio.gov/explore/attractions/round-house-cafe','https://www.goldengate.org/bridge/history-research/moments-events/key-dates/','https://www.goldengate.org/assets/1/6/suicide-deterrent-historic-resources-evaluation-report.pdf#page=80'],notes='Approximate vertical dimensions from facade photography and historical report describing 5–6 ft roof overhang and 4 ft raised roof. Lower plinth follows terrain.'),
 'golden-gate-welcome-center':dict(name='金门大桥游客中心',en='Golden Gate Bridge Welcome Center',category='commercial',height=5.27,floors=1,architect='Jensen Architects / Project Frog',structure='2012 prefabricated steel visitor pavilion',features=['Orange-painted flat fascia and wall panels, glazed plaza front','Raised longitudinal clerestory and secondary flat canopy','Recessed steel window and entry framing'],night='2016 photo confirms warm plaza lights and restrained glazing glow.',photos=['welcome','welcome_recent','welcome_night'],sources=['https://dev.jensen-architects.com/work/golden-gate-bridge-pavilion/','https://www.goldengate.org/bridge/visiting-the-bridge/','https://www.metalarchitecture.com/projects/golden-gate-bridge-pavilion/'],notes='OSM footprint approximately 338 m²; architectural source describes 3,500 sq ft pavilion. Heights estimated from open photos; facade bays and clerestory approximated.'),
 'bridge-cafe':dict(name='桥边咖啡馆',en='Bridge Cafe',category='commercial',height=4.37,floors=1,architect='Unknown; Streamline Moderne visitor plaza kiosk',structure='Small masonry and metal-framed cafe building with stepped rounded canopy',features=['Distinct 77.5 m² mapped building east of Round House Cafe','Red repetitive glazed transoms set back from cream lower wall','Broad rounded overhang and two circular roof-band ventilation grilles'],night='Warm interior/practical illumination is modelled; actual nighttime operation unverified.',photos=['cafe'],sources=['https://www.goldengate.org/bridge/visiting-the-bridge/public-transit/','https://www.oursausalito.com/golden-gate-bridge/golden-gate-bridge-southeast-parking-lot-strauss-plaza-south-vista-point/golden-gate-bridge-cafe.html'],notes='Verified distinct building in OSM and Highsmith 2012 plaza photograph. Exact construction date is disputed by secondary sources; height and vent arrangement estimated from photo.'),
 'golden-gate-administration':dict(name='金门大桥管理大楼',en='Toll Plaza Administration Building',category='civic',height=7.28,floors=2,architect='Irving F. Morrow; Hertzka & Knowles (1965 remodeling)',structure='Reinforced-concrete toll plaza administration and maintenance offices',features=['Long irregular two-storey footprint immediately west of toll plaza','Projecting flat roof, cream walls, vertical upper windows and shallow balconies introduced by 1965 addition','Wider service and garage doors on west wing'],night='Warm entrances and modest office interior glow, unverified operating hours.',photos=['administration'],sources=['https://www.goldengate.org/assets/1/6/suicide-deterrent-historic-resources-evaluation-report.pdf#page=91','https://www.goldengate.org/assets/1/25/2023-0223-bocomm-no5-admbldgdoorandwindowrehab.pdf'],notes='OSM tagged Bridge Patrol, 6 m nominal height. The 1937 reinforced-concrete Administration Building was enlarged in 1965. 2019 photograph confirms the present two-storey beige mass. Roof equipment and window/garage dimensions approximated. Attached toll canopy and eight surveyed small toll/roadside booth footprints are included as integral ancillary components, counted once in this civic complex.'),
 'warming-hut':dict(name='暖屋咖啡书屋',en='Warming Hut',category='commercial',height=7.27,floors=2,architect='1909 U.S. Army storehouse; Tom Bloszies Aguila Architects (adaptive reuse)',structure='Historic timber-clad engineering storehouse, adaptively reused as visitor kiosk',features=['Cream horizontal clapboard siding and red pitched roof','Vertically proportioned multipane sash windows, original wide double entrance','Rectangular surveyed footprint with wood trim'],night='Practical warm door and interior lighting, exact installed lights unverified.',photos=['warming_front','warming_side'],sources=['https://www.nps.gov/articles/2002-nps-environmental-achievement-awards.htm','https://www.nps.gov/places/000/17-enjoying-crissy-field.htm','https://www.nps.gov/places/000/crissy-field-warming-hut.htm'],notes='OSM height 7 m anchors roof; facade and eaves from 2018 photos and NPS factual roof description. Original building restored as a bookstore and café in 2001.'),
 'golden-gate-bridge':dict(name='金门大桥',en='Golden Gate Bridge',category='bridge',height=227.8,floors=0,architect='Joseph B. Strauss, Charles Alton Ellis, Leon Moisseiff; Irving Morrow (architectural styling)',structure='Two steel towers supporting two suspension cables, orthotropic roadway and stiffening trusses with approach viaduct and Fort Point arch',features=['Main span 1,280 m, side spans 343 m each, overall engineering length approximately 2,737 m','Tower height 227 m above water; 27 m deck width with six traffic lanes and separate sidewalks','Mapped tower/pylon/anchorage positions; classified lidar 50-station roadway profile, crossbracing, stiffening trusses, cable/vertical suspenders and Fort Point arch','Painted International Orange steel, stepped Art Deco portal haunches, chevron-shaped transom relief, representative riveted plate splices, double suspenders, I-section stiffening trusses, pedestrian balusters and protective net'],night='Open photo shows amber road lights and tower illumination with small obstruction beacons. Rendered practical lamps and subtle emissive tower ribs; four engine modes are artistic approximations.',photos=['bridge_aerial','bridge_east','bridge_night','fort_aerial','bridge_rivets','bridge_cables','bridge_deck_high','bridge_tower_pillar','bridge_tower_detail'],sources=['https://www.goldengate.org/bridge/history-research/statistics-data/design-construction-stats/','https://www.goldengate.org/bridge/history-research/statistics-data/faqs/','https://www.goldengate.org/bridge/history-research/bridge-features/color-art-deco-styling/','https://www.goldengate.org/bridge/history-research/bridge-features/foghorns-beacons/','https://www.goldengate.org/file.aspx?DocumentId=1202#page=16','https://www.loc.gov/item/ca1355/'],notes='Full span is a single non-building landmark. Centreline interpolates mapped OSM carriageways; USGS classified point-cloud roadway measured in NAVD88, median 50 sampled latitude stations. Main cable sag, tower taper, fender dimensions, anchorage mass and truss member sizes are visually fitted engineering approximations, not fabrication drawings. South tower foundation extends to reported approximate depth; other submerged supports are schematic, and no bathymetry is inferred. North end visually connects to shared city context rather than an artificial in-pilot terrain extension. Protective wire net geometry is coarsened at city scene scale. Detailed tower panels, stepped portal knees, pressed chevrons, representative rivet heads, rolled I-shaped beams and cable clamps reproduce photograph-observed assembly; rivet counts and steel section dimensions are visual approximations. Solid dielectric paint PBR avoids metallic silver reflections.')
}


def pos(name,lon,lat,alt,heading,pitch,end=None,distance=None):
    p=dict(name=name,lon=lon,lat=lat,altM=alt,headingDeg=heading,pitchDeg=pitch)
    if end:p.update(endLon=end[0],endLat=end[1],endAltM=end[2])
    if distance:p['distanceM']=distance
    return p


def main():
    dem=load(SOURCES/'raster/dem.json')
    land=load(SOURCES/'raster/landcover.json')
    original=dict(name='TheWorld Contributors',license='CC-BY-4.0',notes='Original procedural architectural geometry; photographs inspected as visual sources and not distributed.')
    attrib=[*OSM['sources'],dem['attribution'],land['attribution'],
            dict(name='NOAA Center for Operational Oceanographic Products and Services, Station 9414290',license='Public Domain (US Government)',url='https://tidesandcurrents.noaa.gov/datums.html?id=9414290',notes='MSL 0.969 m NAVD88; MLLW 0.018 m, MHHW 1.798 m. Static average surface; not current tide.'),
            dict(name='USGS Class 17 bridge deck elevations',license='Public Domain (USGS)',url='https://www.usgs.gov/3d-elevation-program',source=DATA['bridge']['profile']['source'],sha256=hashlib.sha256((RAW/'planning/golden-gate-road-profile.json').read_bytes()).hexdigest(),sourceChunkSha256=DATA['bridge']['profile']['sha256'],notes=DATA['bridge']['profile']['method']+' The south transition preceding the measured span is a short linear approximation.'),
            original]
    road_decks,deck_alt=bridge_roads(DATA['bridge'])
    write(RAW/'metro/bridge-road-decks.json',road_decks)
    # Four real geographic visitor routes; drone is below 100 m AGL throughout
    # this short approximately straight exploratory leg, clear of the bridge.
    walk_a=(-122.472294,37.808836);walk_b=(-122.472578,37.808897)
    drive_a=(-122.47744,37.81065);drive_b=(-122.47752,37.81128)
    spawn={
      'overview':pos('波因特堡与大桥南塔 · 岸外鸟瞰',-122.4659,37.8129,370,253,-15,distance=1260),
      'drone':pos('金门大桥南端 · 低空巡飞',-122.47425,37.80955,73,283,-8,(-122.4758,37.81085,77)),
      'walk':pos('滨海路 · 北岸步道',*walk_a,round(GRID.sample(*walk_a)+.4,2),285,-1,(*walk_b,round(GRID.sample(*walk_b)+.4,2))),
      'drive':pos('金门大桥 · 向北巡驾',*drive_a,round(deck_alt(drive_a[1])+.15,2),354,-2,(*drive_b,round(deck_alt(drive_b[1])+.15,2))),
      'cruise':pos('金门海峡 · 近岸观景',-122.4740,37.81142,WATER,229,6,(-122.4710,37.81160,WATER)),
      'rafting':pos('旧金山湾 · 栈桥外巡航',-122.4735,37.8111,WATER,220,4,(-122.4715,37.8115,WATER)),
    }
    manifest=dict(schemaVersion='theworld.region/v1',id=RID,adcode='06075',name='旧金山 · 金门大桥南岸与普雷西迪奥',nameEn='San Francisco · Golden Gate South and Presidio',description='金门大桥南端访客中心、波因特堡、普雷西迪奥海岸。金门大桥完整跨越海峡，作为独立线状地标登记。',
                  coordinateSystem=dict(frame='ENU-Y-UP',units='meters',crs='EPSG:4326',verticalDatum='NAVD88 orthometric'),
                  origin=dict(lon=ORIGIN[0],lat=ORIGIN[1],altM=0),bounds=BOUNDS,
                  minimumBuildingAreaM2=.1,
                  license='TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)',
                  attribution=attrib,spawnPoints=spawn,waterLevelM=WATER,
                  layers=dict(terrain=dict(low='terrain/terrain-low.glb',mid='terrain/terrain-mid.glb'),water='water/water.glb',roads='roads/roads.glb',buildings=dict(low='buildings/low.glb',mid='buildings/mid.glb'),landmarks='landmarks/registry.json'),
                  stats=dict(buildingsCount=112),roadDecks=road_decks,
                  cbdBoxes=[],scenicBoxes=[BOUNDS],
                  lighting=dict(glassGain=.25,facadeGain=.38,roadGain=.20))
    write(REGION/'manifest.json',manifest)
    reg=dict(schemaVersion='theworld.landmarks/v1',regionId=RID,landmarks=[],attribution=[OSM['sources'][0],original])
    reviewed=dict(usage='Photographs independently inspected visually. Numerical dimensions and façade features extracted; imagery is not embedded. Elevated viewpoints used where available; no verified <=100 m AGL aerial photographic survey.',photos=PHOTOS,landmarkViews={},overrides={})
    for name,proto in PROTOTYPES.items():
        is_bridge=name=='golden-gate-bridge'
        geo=DATA['bridge'] if is_bridge else DATA['buildings'][name]
        ids=[int(k.split('/')[-1]) for k in geo['parts']] if is_bridge else [int(geo['uid'].split('/')[-1])]
        if name=='golden-gate-administration':
            ids.extend(int(c['uid'].split('/')[-1]) for c in geo.get('tollPlaza',[]))
        feat=proto['features']
        stats=inspect_glb_provenance(REGION/'landmarks'/f'{name}.glb')
        entry=dict(id=name,name=proto['name'],nameEn=proto['en'],category=proto['category'],
                   file=f'landmarks/{name}.glb',lon=geo['lon'],lat=geo['lat'],baseAltM=geo['baseAltM'],
                   yawDeg=0,scale=1,cutoutRadiusM=0,replacesOsmIds=ids,
                   countsTowardBuildingCoverage=not is_bridge,heightM=proto['height'],description='; '.join(feat),
                   author='TheWorld Contributors (Codex)',generator='pipeline/build_sf_golden_gate_south.py',
                   license='CC-BY-4.0',stats={k:stats[k] for k in ['vertices','triangles','primitives','bytes']})
        if is_bridge:
            entry['extentRadiusM']=2600
            entry.update(focusLon=-122.47856,focusLat=37.81975,focusAltM=104,focusDistanceM=2100,focusYawDeg=42,focusPitchDeg=11)
        elif name=='fort-point':
            entry.update(focusLon=geo['lon'],focusLat=geo['lat'],focusAltM=geo['baseAltM']+6,focusDistanceM=176,focusYawDeg=82,focusPitchDeg=22)
        else:
            frame={'round-house-cafe':(52,45),'golden-gate-welcome-center':(71,-70),'bridge-cafe':(42,130),'golden-gate-administration':(160,70),'warming-hut':(63,130)}[name]
            entry.update(focusLon=geo['lon'],focusLat=geo['lat'],focusAltM=geo['baseAltM']+proto['height']*.45,focusDistanceM=frame[0],focusYawDeg=frame[1],focusPitchDeg=19)
        reg['landmarks'].append(entry)
        photo_refs=[PHOTOS[k] for k in proto['photos']]
        sources=proto['sources']+(['https://www.openstreetmap.org/way/'+uid for uid in geo['roadWays']] if is_bridge else ['https://www.openstreetmap.org/'+geo['uid']])
        audit=dict(officialName=proto['name'],officialNameEn=proto['en'],architect=proto['architect'],
                   architecturalHeightM=proto['height'],floors=proto['floors'],structuralSystem=proto['structure'],
                   keyFeaturesVerified=feat,nightLighting=dict(signature=proto['night'],supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
                   referenceSources=sources,photoReferences=photo_refs,modelingNotes=proto['notes'])
        write(REGION/'building'/f'{name}.json',dict(architecturalAudit=audit))
        reviewed['landmarkViews'][name]=proto['photos']
    write(REGION/'landmarks/registry.json',reg)
    write(REGION/'building/references/reviewed.json',reviewed)


def styles():
    p=REGION/'building/references/style-overrides.json'
    d=load(p) if p.exists() else {'overrides':{}}
    overrides=d.setdefault('overrides',{})
    for uid,extra in load(SOURCES/'osm/height-overrides.json')['overrides'].items():
        overrides.setdefault(uid,{}).update(extra)
    z=zipfile.ZipFile(SOURCES/'osm/golden-gate-south.zip')
    features=json.loads(z.read('golden-gate-south/building.geojson'))['features']
    measured={'288325566':(.98,'201006.0163291'),'288325567':(1.63,'201006.0163292'),
              '6247445':(1.25,'201006.0003167 (other same battery components range 0.9–1.96 m)'),
              '420287682':(3.56,'201006.0002590'),'420287705':(3.56,'201006.0002590'),
              '824720140':(9.69,'201006.0017836'),'824720141':(9.57,'201006.0024484'),
              '824720142':(7.5,'201006.0009430'),'824720145':(6.34,'201006.0009168')}
    from shapely.geometry import shape
    for f in features:
        t=f['properties'];uid=str(t.get('osm_id') or t.get('id') or f.get('id')).split('/')[-1]
        name=t.get('name','');h=t.get('height')
        ov=overrides.setdefault(uid,{})
        if h=='0.01':ov.update(heightM=.01,heightSource='OSM mapped near-zero-height footprint tag')
        elif uid=='420287682':ov.update(heightM=3.56,heightSource='Matched DataSF historic 2010 height record 201006.0002590')
        if not h and not t.get('building:levels') and 'heightM' not in ov:
            # The scene is a National Historic Landmark park with low-rise
            # military housing, coastal defenses and compact utility sheds.
            # Where a historic matching municipal record is credible, preserve
            # it. Otherwise estimate from footprint scale and photographed
            # local typology, never infer high-rise offices for huts/booths.
            if uid in measured:
                hh,rid=measured[uid]
                ov.update(heightM=hh,heightSource='Matched DataSF historic 2010 footprint '+rid,heightEvidence='historic measurement')
            elif uid.isdigit() and 1387335714<=int(uid)<=1387335721:
                ov.update(heightM=2.65,heightSource='Photographed toll booth size estimate',heightEvidence='photo-based approximation')
            elif name in ('Round House Café','Welcome Center','Bridge Café'):
                hh={'Round House Café':6.82,'Welcome Center':5.27,'Bridge Café':4.37}[name]
                ov.update(heightM=hh,heightSource='Photo-audited mapped landmark height estimate',heightEvidence='photo-based approximation')
            elif 'Pylon' in name or 'Anchor' in name:
                ov.update(heightM=5.0,heightSource='Simplified low LoD1 engineering footprint; covered by full bridge LoD3',heightEvidence='context approximation')
            else:
                area=shape(f['geometry']).area*9.75e9
                hh=2.5 if area<12 else 3.1 if area<40 else 4.4 if area<150 else 6.6 if area<400 else 7.6
                ov.update(heightM=hh,heightSource='Presidio low-rise context estimate from footprint size and local historic architecture; no survey height',heightEvidence='typological approximation')
        # Use actual local building tags, not invented CBD/tower typologies.
        if t.get('building') in ('bunker','fort') or 'Battery' in name:
            ov.update(archetype='academic_campus',facadeMaterial='mat_facade_office_stone',roofShape='flat',reference='OpenStreetMap historic fort/bunker tags; NPS Presidio history')
        elif t.get('roof:shape')=='gabled':
            ov.update(archetype='jiangnan_heritage',facadeMaterial='mat_facade_residential_warm',roofShape='gabled',reference='OpenStreetMap gabled roof tag; Warming Hut waterfront photographic evidence (regional low-rise material approximation)')
        elif t.get('amenity')=='cafe' or name in ('Welcome Center','Round House Café','Bridge Café','Warming Hut'):
            ov.update(archetype='commercial_mall',facadeMaterial='mat_facade_office_stone',roofShape='flat',reference='Reviewed visitor-plaza building photos')
        elif name=='Bridge Patrol' or 'Pylon' in name or 'Anchor' in name:
            ov.update(archetype='academic_campus',facadeMaterial='mat_facade_office_stone',roofShape='flat',reference='Golden Gate Bridge documented concrete infrastructure')
        elif t.get('addr:street') in ('Lincoln Boulevard','Armistead Road','Ramsel Court','Hoffman Street','Lendrum Court'):
            ov.update(archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_warm',reference='Presidio military housing blocks and mapped address; generic cream residential facade')
        else:
            ov.update(archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_modern',reference='Low-rise Presidio background typology; neutral material estimate')
    d['usage']='OSM roof tags and original height observations supplemented with matched GERS/DataSF heights. Presidio low-rise context; canonical archetype names are generator algorithm labels.'
    write(p,d)


if __name__=='__main__':
    import sys
    if '--styles-only' not in sys.argv:main()
    styles()
