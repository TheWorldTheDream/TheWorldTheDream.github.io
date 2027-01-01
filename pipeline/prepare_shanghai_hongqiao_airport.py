#!/usr/bin/env python3
"""Freeze the mapped Hongqiao Airport and railway passenger hub functional site.

Uses the same 2026-12-30 Shanghai OSM PBF as the city build. All building
footprints retained by the shared 18 m² footprint extraction are classified by
the actual aviation/railway/transport parcel union. A footprint whose majority
of area is within that union belongs to the detailed airport functional block;
other buildings remain in the metro context. This is a transportation precinct,
not a Shanghai administrative district.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import zipfile
from pathlib import Path

import osmium
import shapely as sh
from shapely.geometry import mapping, shape

from prepare_pudong_osm import extract, write_layers
from build_region import LocalENU

BASE = Path('raw-sources/shanghai/hongqiao-airport')
PBF = Path('raw-sources/pudong/osm/shanghai.osm.pbf')
REGION = Path('asia/china/shanghai/shanghai/hongqiao-airport')
BOUNDS = (121.3125,31.174,121.349,31.221)
ORIGIN = (121.33075,31.1975)
MINIMUM_AREA = .1
# Actual aviation boundary, two railway landuse parcels, railway/bus
# buildings and the transit/airport parking facilities visible in OSM.
SITE_IDS = {
    ('relation',21913346):'上海虹桥国际机场实际边界',
    ('way',70364443):'上海虹桥站站房',
    ('way',449054625):'虹桥2号航站楼站（市域铁）',
    ('way',392964430):'上海虹桥客运站',
    ('way',768014762):'虹桥站高速场铁路用地',
    ('way',768016435):'虹桥站综合场铁路用地',
    ('way',450772881):'出租车蓄车场',
    ('way',71898265):'机场立体停车楼',
    ('way',861029085):'机场停车场',
    ('way',93184730):'一号航站楼完整建筑轮廓',
    ('relation',21913345):'二号航站楼完整建筑轮廓',
}


def write_json(path, doc):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n')


def source_id(props):
    return f"{props['osm_type']}/{props['osm_id']}"


def airport_site(source, extra_aviation=None):
    """Assemble actual published OSM area geometries, with no synthetic buffer."""
    requested={**SITE_IDS}
    if extra_aviation:
        for row in extra_aviation:
            requested[(row['osm_type'],int(row['osm_id']))]=row['description']
    processor=(osmium.FileProcessor(source).with_areas()
               .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
               .with_filter(osmium.filter.KeyFilter('landuse','aeroway','building','amenity','public_transport','man_made')))
    factory=osmium.geom.WKBFactory()
    geoms={}
    for obj in processor:
        typ='way' if obj.from_way() else 'relation'
        key=(typ,obj.orig_id())
        if key not in requested or obj.num_rings()[0]==0:continue
        g=sh.from_wkb(factory.create_multipolygon(obj))
        if not g.is_empty:geoms[key]=g
    missing=set(requested)-set(geoms)
    if missing:raise ValueError(f'Mapped transport parcel geometries not found: {sorted(missing)}')
    union=sh.make_valid(sh.union_all(list(geoms.values()))).intersection(sh.box(*BOUNDS))
    source_parcels=[{'osmType':key[0],'osmId':key[1],'description':requested[key]}
                    for key in sorted(requested)]
    props=dict(name='上海虹桥国际机场及虹桥铁路客运枢纽功能区',
               nameEn='Shanghai Hongqiao Airport and railway passenger hub functional site',
               scope='Transport precinct spanning Changning and Minhang, not an administrative district.',
               membership='Majority of complete eligible building polygon area lies inside this mapped transport-site union.',
               sourceIds=[f'{key[0]}/{key[1]}' for key in sorted(requested)],
               sourceParcels=source_parcels,license='ODbL-1.0',source='https://www.openstreetmap.org/copyright')
    return union,props


def classify(rectangle_zip, site):
    """Keep the shared compiler's complete footprint rings, never crop them."""
    enu=LocalENU(*ORIGIN)
    with zipfile.ZipFile(rectangle_zip) as z:
        name=next(n for n in z.namelist() if n.endswith('/building.geojson'))
        layer=json.loads(z.read(name))
        timestamp=layer['timestamp']
        all_candidates=layer['features']
        chosen=[];inside=[];outside=[]
        for f in all_candidates:
            g=shape(f['geometry']);p=f['properties']
            ratio=site.intersection(g).area/g.area
            # Concave buildings can have geometric centroids in a courtyard
            # or outside the polygon (as Terminal 1 does), so use full area.
            record={'uid':source_id(p),'osmType':p['osm_type'],'osmId':p['osm_id'],
                    'centroidLon':round(g.centroid.x,7),'centroidLat':round(g.centroid.y,7),
                    'areaM2':round(g.area*enu.m_per_lon*enu.m_per_lat,2),
                    'inFunctionalSiteFraction':round(float(ratio),6),'tags':p}
            if ratio>.5:
                chosen.append(f);inside.append(record)
            else:outside.append(record)
        layers={'building':chosen}
        for name in ('road','water','channel'):
            n=next(n for n in z.namelist() if n.endswith(f'/{name}.geojson'))
            layers[name]=json.loads(z.read(n))['features']
    return layers,inside,outside,timestamp,len(all_candidates)


def audit_raw_structures(source,site,chosen):
    """Examine every source building area in the functional site, even below 18 m².

    This independent pass prevents the inherited mainland-China bulk
    extraction's area threshold from silently removing airport service huts.
    Only explicitly open roofs, underground areas, duplicates, and building
    parts covered by an existing physical parent are excluded.
    """
    enu=LocalENU(*ORIGIN)
    factor=enu.m_per_lon*enu.m_per_lat
    retained=[(source_id(f['properties']),shape(f['geometry'])) for f in chosen]
    retained_keys={k for k,_ in retained}
    processor=(osmium.FileProcessor(source).with_areas()
               .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
               .with_filter(osmium.filter.KeyFilter('building','building:part')))
    factory=osmium.geom.WKBFactory()
    extra=[];records=[];excluded=[];small=[];seen=set()
    for obj in processor:
        if obj.num_rings()[0]==0:continue
        typ='way' if obj.from_way() else 'relation'
        key=f'{typ}/{obj.orig_id()}';tags=dict(obj.tags)
        if key in seen:continue
        try:g=sh.from_wkb(factory.create_multipolygon(obj))
        except (RuntimeError,ValueError):continue
        if g.is_empty or g.area<=0 or not site.intersects(g):continue
        if site.intersection(g).area/g.area<=.5:continue
        seen.add(key)
        area=g.area*factor
        if key in retained_keys:
            records.append({'uid':key,'areaM2':round(area,2),'status':'retained','tags':tags})
            continue
        overlaps=[(k,g.intersection(other).area/g.area) for k,other in retained if other.intersects(g)]
        parents=[k for k,ratio in overlaps if ratio>.98]
        b=tags.get('building','')
        reason=None
        if b in ('no','roof'):
            reason='open roof/shelter or not a closed independent building, retained as separate structure evidence'
        elif b=='underground' or tags.get('location')=='underground' or str(tags.get('layer','')).startswith('-'):
            reason='mapped underground facility'
        elif tags.get('building:part') and not b and parents:
            reason='building part physically covered by mapped parent'
        elif parents:
            reason='duplicate or contained physical footprint already represented by parent'
        elif area<.1:
            reason='non-renderable source area below 0.1 square metres'
        elif str(tags.get('level','0'))!='0' or str(tags.get('building:min_level','0'))!='0':
            reason='elevated or interior building component, no independent ground footprint'
        elif not b:
            reason='unresolved standalone building:part without an independent building tag'
        props={'osm_type':typ,'osm_id':obj.orig_id(),**tags}
        rec={'uid':key,'areaM2':round(area,2),'tags':tags}
        if reason:
            rec.update(status='excluded',reason=reason,parentIds=parents)
            excluded.append({'type':'Feature','properties':{**props,'auditReason':reason,'parentIds':parents},'geometry':mapping(g)})
        else:
            # Genuine independent building omitted by the inherited compiler
            # (e.g. a small closed gate room). Preserve it whole and add a
            # normal source entry rather than changing the membership test.
            c=g.centroid
            props.update(centroidLon=round(c.x,7),centroidLat=round(c.y,7))
            extra.append({'type':'Feature','properties':props,'geometry':mapping(g)})
            rec.update(status='retainedAdditional')
            if area<18:small.append(rec)
        records.append(rec)
    return extra,records,excluded,small


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pbf',type=Path,default=PBF)
    parser.add_argument('--reuse-rectangle',action='store_true')
    parser.add_argument('--extra-aviation',type=Path,help='Independently verified aviation facilities outside the mapped aerodrome boundary, represented by actual source areas only.')
    args=parser.parse_args()
    BASE.mkdir(parents=True,exist_ok=True)
    extra=json.loads(args.extra_aviation.read_text()) if args.extra_aviation else None
    site,attrib=airport_site(args.pbf,extra)
    rectangle=BASE/'full-rectangle.zip'
    if not args.reuse_rectangle or not rectangle.exists():
        all_layers,ts=extract(args.pbf,BOUNDS,None,1.5)
        write_layers(rectangle,'full-rectangle',all_layers,ts)
    layers,inside,outside,ts,total=classify(rectangle,site)
    extra_buildings,raw_structure_audit,excluded_structures,small_buildings=audit_raw_structures(args.pbf,site,layers['building'])
    enu=LocalENU(*ORIGIN)
    for f in extra_buildings:
        p=f['properties'];g=shape(f['geometry'])
        layers['building'].append(f)
        inside.append({'uid':source_id(p),'osmType':p['osm_type'],'osmId':p['osm_id'],
                       'centroidLon':p['centroidLon'],'centroidLat':p['centroidLat'],
                       'areaM2':round(g.area*enu.m_per_lon*enu.m_per_lat,2),
                       'inFunctionalSiteFraction':round(site.intersection(g).area/g.area,6),'tags':p})
    total+=len(extra_buildings)
    attrib['snapshot']=ts
    aoi={'type':'FeatureCollection','features':[{'type':'Feature','properties':attrib,'geometry':mapping(site)}]}
    write_json(BASE/'aoi.geojson',aoi)
    out=BASE/'osm/hongqiao-airport.zip'
    write_layers(out,'hongqiao-airport',layers,ts)
    digest=hashlib.sha256(args.pbf.read_bytes()).hexdigest()
    archive_digest=hashlib.sha256(out.read_bytes()).hexdigest()
    record={'regionId':str(REGION),'bounds':BOUNDS,'source':'OpenStreetMap contributors','sourceLicense':'ODbL-1.0',
            'sourceUrl':'https://download.geofabrik.de/asia/china/shanghai/shanghai-261230.osm.pbf',
            'sourceSnapshot':ts,'sourcePbfSha256':digest,'regionArchiveSha256':archive_digest,
            'minimumBuildingAreaM2':MINIMUM_AREA,'simplificationM':1.5,
            'filterDescription':'Shared Shanghai OSM extraction supplemented by a direct unthresholded PBF audit within the actual functional site. All independent closed building polygons with >50% footprint area in mapped aerodrome/rail/transit/parking union are retained, including small genuine ones. Only tagged open roof, explicit underground, duplicated or overlapping components and geometry below 0.1m² are excluded. Complete footprints preserved; outside candidates belong to city context.',
            'rectangleEligibleCount':total,'functionalSiteCount':len(inside),'contextCount':len(outside),
            'minimumLandmarksAtFivePercent':math.ceil(len(inside)*.05),'candidates':inside,'outsideContextCandidates':outside,'rawFunctionalSiteStructureAudit':raw_structure_audit,'independentBuildingsBelow18M2':small_buildings,'excludedStructureCount':len(excluded_structures)}
    write_json(BASE/'footprint-inventory.json',record)
    write_json(BASE/'excluded-structure-geometries.geojson',{'type':'FeatureCollection','features':excluded_structures})
    write_json(BASE/'functional-building-keys.json',{'regionId':str(REGION),'keys':[v['uid'] for v in inside],'count':len(inside)})
    refs=REGION/'building/references'
    write_json(refs/'functional-site.geojson',aoi)
    write_json(refs/'footprint-inventory.json',record)
    write_json(refs/'excluded-structure-geometries.geojson',{'type':'FeatureCollection','features':excluded_structures})
    print(f'Airport transport-site buildings {len(inside)}/{total}; city context {len(outside)}; threshold {math.ceil(len(inside)*.05)}')

if __name__=='__main__':
    main()
