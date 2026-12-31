#!/usr/bin/env python3
"""Compile The Rocks Waterfront's source ledger, routes and curated LoD2 styles."""
import math
import zipfile
import json
from build_region import RasterGrid
from build_sydney_rocks_waterfront import ROOT, REGION, OUT, RAW, BOUNDS, SPECS, AUTHOR, load, save

def main():
    g=RasterGrid(load(RAW/'raster/ground.json'))
    inventory=load(RAW/'osm/inventory.json')
    raster=load(RAW.parent/'planning/raster-summary.json')
    entries=load(RAW/'entries.json')['landmarks']
    with zipfile.ZipFile(RAW/'osm/the-rocks-waterfront.zip') as z:
        layers={k:json.loads(z.read(f'the-rocks-waterfront/{k}.geojson'))['features'] for k in ('building','road','channel')}
    attribution=inventory['sources']+raster['sourceCredits']+[
         {'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/',
          'notes':'Original geometry; open or publicly visible architecture photographs used for factual reference only.'}]
    def route(name,points,alt=None,pitch=0):
        a=points[0];b=points[-1]
        def h(q):return round(g.sample(*q)+.15,3) if alt is None else alt
        heading=math.degrees(math.atan2((points[1][0]-a[0])*math.cos(math.radians(a[1])),points[1][1]-a[1]))%360
        return {'name':name,'lon':a[0],'lat':a[1],'altM':h(a),'headingDeg':heading,'pitchDeg':pitch,
                'endLon':b[0],'endLat':b[1],'endAltM':h(b),'path':[[q[0],q[1],h(q)] for q in points]}
    def line(k,i):
        return next(f['geometry']['coordinates'] for f in layers[k] if f['properties'].get('osm_id')==i)
    drive=route('Hickson Road · 滨海实测坡道',line('road',354830407),None,-2)
    walk=route('Circular Quay West · 沿港步行',line('road',784968342),None,0)
    cruise=route('Walsh Bay 至 Circular Quay 客轮航线',line('channel',1582189709),.03,1)
    drone=route('沿码头和岩石区屋顶低空飞行',[(151.21055,-33.86065),(151.21055,-33.85870),(151.21042,-33.8568),(151.21035,-33.8541)],62,-16)
    cfg={'schemaVersion':'theworld.region/v1','id':REGION,'adcode':'17200','name':'悉尼 · 岩石区滨海历史街坊',
         'nameEn':'Sydney — The Rocks Waterfront',
         'description':'从环形码头西岸到Dawes Point和Walsh Bay，以实际地形、港湾边界、真实历史建筑和滨海码头酒店塑造连续滨水片区。',
         'coordinateSystem':raster['coordinateSystem'],'bounds':BOUNDS,
         'origin':{'lon':round((BOUNDS[0]+BOUNDS[2])/2,8),'lat':round((BOUNDS[1]+BOUNDS[3])/2,8),'altM':0},
         'waterLevelM':.03,'minimumBuildingAreaM2':.1,'maxShipOffsetM':2.0,
         'spawnPoints':{'overview':{'name':'岩石区港湾及砂岩历史街坊','lon':151.21130,'lat':-33.85733,'altM':102,'headingDeg':275,'pitchDeg':-23,'distanceM':240},
                        'drone':drone,'drive':drive,'walk':walk,'cruise':cruise,'rafting':cruise},
         'lighting':{'glassGain':.15,'facadeGain':.68,'roadGain':.28},'attribution':attribution}
    save(OUT/'manifest.json',cfg)
    save(OUT/'landmarks/registry.json',{'schemaVersion':'theworld.landmarks/v1','regionId':REGION,'landmarks':entries,'attribution':attribution})
    overrides=load(RAW/'osm/height-overrides.json')['overrides']
    known={str(s['uid']):s for s in SPECS}
    for feature in layers['building']:
        p=feature['properties'];i=str(p.get('osm_id') or p.get('id') or feature.get('id')).split('/')[-1]
        a=overrides.setdefault(i,{})
        name=(p.get('name') or '').lower();typ=(p.get('building') or '').lower()
        try:h=float(p.get('height'))
        except (ValueError,TypeError):h=None
        try:levels=float(p.get('building:levels'))
        except (ValueError,TypeError):levels=None
        if i in known:
            s=known[i]
            a.update(heightM=s['height'],heightSource='Individually audited real landmark; see building dossier',
                     archetype='civic_arena_hub' if s['kind'] in ('mca','asn','cadman') else 'residential_balcony_tower',
                     facadeMaterial='mat_facade_office_stone' if s['kind']!='sirius' else 'mat_facade_residential_modern',
                     roofShape='flat',reference=s['sources'][0])
            continue
        if not h and not levels and 'heightM' not in a:
            # Real local housing and converted warehouse typologies; unknown
            # individual facade and roof height remain explicit approximations.
            from shapely.geometry import shape
            area=shape(feature['geometry']).area*1.035e10
            inferred=2.5 if area<10 else 3.5 if area<35 else 6.5 if area<135 else 9.8 if area<330 else 13.5
            a.update(heightM=inferred,heightSource='Local Rocks low-rise footprint/heritage scale estimate; individual height unmeasured')
        if typ in ('shed','service','roof') or any(k in name for k in ('pump','toilet')):
            ar,mat='industrial_depot','mat_facade_industrial_metal'
        elif typ in ('retail','commercial') or any(k in name for k in ('ezy','sushi','espresso','yogur','cruises')):
            ar,mat='office_mixed_use','mat_facade_retail_podium'
        elif typ in ('apartments','residential','house','terrace') or 'hotel' in name:
            ar,mat='residential_balcony_tower','mat_facade_residential_warm'
        elif (p.get('building:material')=='brick' or 'police' in name or 'rock' in name):
            ar,mat='academic_campus','mat_facade_brick_academic'
        else:
            ar,mat='office_mixed_use','mat_facade_office_stone'
        a.update(archetype=ar,facadeMaterial=mat,roofShape='flat',
                 reference='OSM building type, levels and named site; The Rocks sandstone/masonry typology as inspected in open street photographs. Unseen elevations approximate.')
    save(OUT/'building/references/style-overrides.json',{'usage':'Complete source footprint inventory; genuine named landmark heights and local Rocks low-scale sandstone, brick, residential and waterfront commercial types. Unobserved background geometry is an approximation. No photograph textures.', 'overrides':overrides})
    save(OUT/'building/references/footprint-inventory.json',inventory)
    save(OUT/'building/references/tall-inventory.json',load(RAW/'osm/tall.json'))
    save(OUT/'building/references/reviewed.json',{'regionId':REGION,'note':'Independent architecture; photos visually inspected for factual features and cited individually.','landmarkViews':{
         e['id']:load(OUT/f'building/{e["id"]}.json')['architecturalAudit']['photoReferences'] for e in entries}})
    print('Registered',len(entries),'actual landmark footprints.')

if __name__=='__main__':main()
