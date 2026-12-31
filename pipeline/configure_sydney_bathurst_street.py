#!/usr/bin/env python3
"""Combine eleven individually audited Bathurst Street high-rises and source city layers."""
from pathlib import Path
import json,math,zipfile
from build_region import RasterGrid
from build_sydney_bathurst_street import ROOT,REGION,RAW,OUT,AUTHOR,CONFIG,load,save,photo_records

CONSTRUCTION='https://www.billbergia.com.au/cpl-project-portal/'
EARLY='https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-10362-MOD-7%2120260825T055823.829+GMT#page=2'

def main():
    tall=load(RAW/'osm/tall.json');inv=load(RAW/'osm/inventory.json');raster=load(RAW.parent/'planning/raster-summary-extensions.json')
    g=RasterGrid(load(RAW/'raster/ground.json'));entries=load(RAW/'entries.json')['landmarks']
    with zipfile.ZipFile(RAW/'osm/bathurst-street.zip') as z:
        building=json.loads(z.read('bathurst-street/building.geojson'))['features']
        road=json.loads(z.read('bathurst-street/road.geojson'))['features']
    meta=load(RAW/'photos/ctbuh-meta.json')
    # Synchronize explicit photographer credits from the reviewed public
    # file pages, including the open photographic supplementary sources.
    for row,e in zip(tall['buildings'],entries):
        cfg=CONFIG[row['rank']];p=OUT/f'building/{e["id"]}.json';record=load(p)
        refs=photo_records(row,cfg,meta)
        record['architecturalAudit']['photoReferences']=refs;record['architecturalAudit']['visualReferences']=refs
        record['architecturalAudit']['referenceSources']=list(dict.fromkeys([row['heightUrl'],row['osmUrl'],*cfg['sources']]+[r['source'] for r in refs]))
        save(p,record)
    attribution=inv['sources']+raster['sourceCredits']+[
        {'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/',
         'notes':'Original architectural geometry; publicly viewable photo sources are cited, no photo pixels redistributed.'}]
    b=inv['bounds'];ways={x['properties'].get('osm_id'):x['geometry']['coordinates'] for x in road}
    def route(name,points,alt=None,pitch=0):
        a=points[0];e=points[-1]
        def h(p):return round(g.sample(*p)+.15,3) if alt is None else alt
        heading=math.degrees(math.atan2((points[1][0]-a[0])*math.cos(math.radians(a[1])),points[1][1]-a[1]))%360
        return dict(name=name,lon=a[0],lat=a[1],altM=h(a),headingDeg=heading,pitchDeg=pitch,endLon=e[0],endLat=e[1],
                    endAltM=h(e),path=[[q[0],q[1],h(q)] for q in points])
    points=[]
    for ident in (378599617,1312531800,635918872,1161210211,1161210210,551547079):
        coords=ways[ident]
        points.extend(coords if not points else coords[1:])
    cfg={'schemaVersion':'theworld.region/v1','id':REGION,'adcode':'17200','name':'悉尼 · 巴瑟斯特街高层建筑群','nameEn':'Sydney — Bathurst Street',
         'description':'悉尼巴瑟斯特街、Pitt Street和Kent Street之间的连续CBD片区，63个真实来源建筑轮廓与十一座已核实百米及以上独立高层。',
         'bounds':b,'origin':{'lon':round((b[0]+b[2])/2,8),'lat':round((b[1]+b[3])/2,8),'altM':0},
         'coordinateSystem':raster['coordinateSystem'],'waterLevelM':.03,'minimumBuildingAreaM2':.1,
         'lighting':{'glassGain':.16,'facadeGain':.72,'roadGain':.30},
         'spawnPoints':{'overview':{'name':'Bathurst Street · Sydney CBD天际线','lon':151.2114,'lat':-33.87745,'altM':278,'headingDeg':300,'pitchDeg':-23,'distanceM':455},
                        'drone':route('Bathurst Street低空巡飞',points,85,-8),
                        'drive':route('Bathurst Street实际街道',points,None,-1),
                        'walk':route('Pitt Street沿街历史商业街坊',ways[168248904],None,0)},
         'attribution':attribution}
    save(OUT/'manifest.json',cfg)
    save(OUT/'landmarks/registry.json',{'schemaVersion':'theworld.landmarks/v1','regionId':REGION,'landmarks':entries,'attribution':attribution})
    identity={row['uid']:row for row in tall['buildings']}
    style=load(RAW/'osm/height-overrides.json')['overrides']
    for ff in building:
        prop=ff['properties'];u=prop['uid'];key=u.split('/')[-1];o=style.setdefault(key,{})
        typ=prop.get('building','yes');name=prop.get('name','') or ''
        try:h=float(prop.get('height'))
        except (ValueError,TypeError):h=None
        try:level=float(prop.get('building:levels'))
        except (ValueError,TypeError):level=None
        if u in identity:
            row=identity[u];c=CONFIG[row['rank']]
            o.update(heightM=row['heightM'],heightSource=row['heightUrl'],
                     archetype='modern_curtain_tower' if c['cat']=='office_tower' else 'residential_balcony_tower',
                     facadeMaterial='mat_glass_curtain_charcoal' if c['cat']=='office_tower' else 'mat_facade_residential_modern',
                     roofShape='flat',reference=row['heightUrl'])
        elif typ=='construction' and name=='Castlereagh Place':
            # Frozen construction footprint remains in denominator. The
            # 82 storeys tag refers to approved future towers; 2026 evidence
            # records demolition and excavation, not a standing tower.
            o.update(heightM=.80,heightSource='2026 demolition/bulk excavation, existing site footprint represented by low platform; as-built height unmeasured.',
                     archetype='industrial_depot',facadeMaterial='mat_facade_industrial_metal',roofShape='flat',reference=CONSTRUCTION+'; '+EARLY)
        else:
            if not h and level and 'heightM' not in o:o.update(heightM=level*3.25,heightSource='Current OSM storey count times approximate 3.25m floor spacing')
            if not h and not level and 'heightM' not in o:
                from shapely.geometry import shape
                a=shape(ff['geometry']).area*1.025e10
                o.update(heightM=3.2 if a<30 else 6.6 if a<110 else 12 if a<350 else 18,heightSource='Low-to-midrise CBD mapped footprint estimate; individual height unmeasured')
            if name in ('Porter House','Edinburgh Castle Hotel','Sydney Water Head Office (former)','Sydney Central Local Court'):
                mat='mat_facade_brick_academic' if name in ('Porter House','Edinburgh Castle Hotel') else 'mat_facade_office_stone'
                ar='academic_campus'
            elif typ in ('hotel','apartments'):ar,mat='residential_balcony_tower','mat_facade_residential_modern'
            elif typ in ('retail','commercial'):ar,mat='office_mixed_use','mat_facade_retail_podium'
            elif typ in ('service','construction'):ar,mat='industrial_depot','mat_facade_industrial_metal'
            else:ar,mat='office_mixed_use','mat_facade_office_stone'
            o.update(archetype=ar,facadeMaterial=mat,roofShape='flat',
                     reference='Actual OSM structure, use and storey tags. Background material uses visible Bathurst Street local context; unmapped facade details approximate.')
    save(OUT/'building/references/style-overrides.json',{'overrides':style,'usage':'Exact CTBUH heights for 11 individual towers; preserve every source footprint. Castlereagh Place 2026 verified early demolition/bulk excavation site retained with low construction geometry and not counted as completed tower.'})
    save(OUT/'building/references/footprint-inventory.json',inv)
    save(OUT/'building/references/tall-inventory.json',tall)
    save(OUT/'building/references/reviewed.json',{'regionId':REGION,'note':'Documented factual photographic review, no photographs or photo textures redistributed.','landmarkViews':{
         e['id']:load(OUT/f'building/{e["id"]}.json')['architecturalAudit']['photoReferences'] for e in entries}})
    print('Registered',len(entries),'individual >=100m towers.')

if __name__=='__main__':main()
