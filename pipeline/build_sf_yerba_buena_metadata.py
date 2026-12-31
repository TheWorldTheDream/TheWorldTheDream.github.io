#!/usr/bin/env python3
"""Register all nine source-backed 100m+ Yerba Buena towers and review their individual forms."""
from __future__ import annotations
import argparse,json,hashlib,urllib.parse
from collections import Counter
from pathlib import Path
from build_region import RasterGrid
from build_sf_yerba_buena_landmarks import OUT,RAW,REG,features,load
from sync_building_provenance import inspect_glb_provenance
REGION='north-america/united-states/california/san-francisco/yerba-buena'
AUTHOR='TheWorld contributors (Codex)'
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def photo(title,author,date,obs,view='Ground-level photograph; exact AGL unknown.',license='CC BY-SA 4.0'):
    q=title.replace(' ','_');h=hashlib.md5(q.encode()).hexdigest();e=urllib.parse.quote(q)
    return {'title':'File:'+title,'descriptionUrl':'https://commons.wikimedia.org/wiki/File:'+e,
      'artistHtml':author,'date':date,'license':license,'discoveryMode':'visualReview',
      'thumbUrl':f'https://thumb.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{e}/500px-{e}',
      'viewHeightEvidence':view,'observation':obs,'usage':'Factual architectural visual inspection only; no photographs copied into model.'}
PHOTOS={
 '706':photo('706 Mission Street 2021 02.jpg','Dead.rabbit','2021-04-02','Light pale stone vertical fins and narrow dark glass windows, tall offset glazed section, low base with dark diamond-pattern screen.'),
 '706b':photo('706 Mission Street 2021 03.jpg','Dead.rabbit','2021-04-02','Completed tower from a second street corner showing contrasting stone and blue glass vertical bays; low dark podium mesh.'),
 'stregis':photo('The St. Regis San Francisco from Yerba Buena Gardens.jpg','Dead.rabbit','2021-05-21','Tall rectangular pale precast grid with teal blue corner glazing and top glass enclosure.'),
 'stregis2':photo('The St. Regis San Francisco 2021.jpg','Dead.rabbit','2021-04-02','Full completed tower, pale horizontal punched grid and glass top crown; historic lower neighbor is separate.'),
 'marriott':photo('San Francisco Marriott Marquis 2021.jpg','Dead.rabbit','2021-04-02','Pyramid of stepped beige wings and tall sculpted center, glazed half-rounded jukebox crown and vertical stone stripes.'),
 'marriott2':photo('2017 Marriott Marquis San Francisco from Market Street top.jpg','Beyond My Ken','2017-04-22','Upward view of the unmistakable curved gridded glass barrel crown and smaller rounded shoulder volumes.'),
 '140':photo('140 New Montgomery from Salesforce Park.jpg','Dead.rabbit','2021-04-04','Elevated close view of pale Art Deco shaft, deep rows of narrow dark windows, top Gothic ornament, vertical setbacks and mast.','Elevated rooftop-park viewpoint; precise camera altitude unavailable.'),
 '140b':photo('140 New Montgomery 2021.jpg','Dead.rabbit','2021-04-03','Street view confirms carved pale terracotta, narrow windows and vertical piers, monumental entrance arch.'),
 'natoma':photo('415 Natoma Street Under Construction 02.jpg','Dead.rabbit','2021-04-19','Construction-stage vertical dark metal fins, reflective deep blue glass panels and projecting lower setback volumes. Roof not complete; official completed photos checked separately.'),
 'natoma-final':{'title':'Enclos 415 Natoma completion photograph 09','descriptionUrl':'https://enclos.com/project/415-natoma/',
    'thumbUrl':'https://enclos.com/wp-content/uploads/2022/11/ENCLOS_Projects_415_Natoma-09_3000x1500-1024x534.jpg',
    'artistHtml':'Enclos project photography; photographer not individually credited','license':'Copyrighted public architectural reference; no image rights claimed',
    'discoveryMode':'visualReview','date':'Project page uploaded November 2022; capture date unavailable','viewHeightEvidence':'Elevated adjacent building view; altitude and AGL not published.',
    'observation':'Completed dark glazed tower with distinct intersecting, offset volumes, sloping facade and lower roof terraces. The slender white-fin building behind it is a separate tower.','usage':'Viewed public photograph solely as factual research; no redistribution or texture.'},
 'natoma-detail':{'title':'Enclos 415 Natoma completion photograph 32','descriptionUrl':'https://enclos.com/project/415-natoma/',
    'thumbUrl':'https://enclos.com/wp-content/uploads/2022/11/ENCLOS_Projects_415_Natoma-32_3000x1500-1024x512.jpg',
    'artistHtml':'Enclos project photography; photographer not individually credited','license':'Copyrighted public architectural reference; no image rights claimed',
    'discoveryMode':'visualReview','viewHeightEvidence':'Street view upward, camera AGL unspecified.','observation':'Completed facade blue glazing, dark tall ribbed mullions, protruding horizontal ventilated bands and terraces.',
    'usage':'Viewed public photograph solely as factual research; no redistribution or texture.'},
 'paramount':photo('The Paramount, San Francisco from Yerba Buena Gardens.jpg','Dead.rabbit','2021-05-21','Central elevated narrow rectangle, symmetric lower shoulders, regularly projecting white balcony-like horizontal bands and broad roof cornice.'),
 'paramount2':photo('The Paramount, San Francisco 2021 corner.jpg','Dead.rabbit','2021-04-02','Street corner verifies protruding upper roof and terraced shoulder towers, strong horizontal façade bands.'),
 'fourseasons':photo('Four Seasons Hotel San Francisco from Mission Street.jpg','Dead.rabbit','2021-04-02','Large blue-green glass/pale concrete matrix, projecting shallow glazed spine, flat stepped roof and low street frontage.'),
 'fourseasons2':photo('Four Seasons Hotel San Francisco May 2021.jpg','Dead.rabbit','2021-05-02','Wider opposite view verifies asymmetrical slab and recessed panel zones.'),
 'gardens':photo('San Francisco skyscrapers seen from Yerba Buena gardens.jpg','Dllu','2016-12-17','Hyatt SOMA on left: broad rose-beige angled slab, narrow vertically stacked punched dark windows, raised square step in roof line. The Paramount and St Regis are separately visible.','Garden-level broad view; camera AGL unknown.'),
 'garden2':photo('View over Yerba Buena Gardens.jpg','Nino Verde','2011-06-05','Hyatt SOMA/then Westin Market Street leftmost broad rose-beige slab and narrow punched grid, with separate rooftop structures.','Elevated garden overlook; altitude not documented.'),
 'yf-station-entrance':photo('Entrance to Yerba Buena Moscone station, November 2022.jpg','Pi.1415926535','2022-11-19','Above-ground low broad steel fascia, glazed entrance and escalator access; approximately one storey tall. Station tunnel lies below grade.'),
 'intercontinental':photo('InterContinental San Francisco.jpg','Dead.rabbit','2021-06-14','Deep teal curved glass face and white narrow vertical structural bands, street-level podium setback, flat crown.')
}
D={
 23:('four-seasons-706-mission','四季私人公寓·教会街706','residential','Handel Architects / Glenn Rescalvo',2020,
     'Contemporary residential shaft with light stone vertical fins, contrasting floor-to-ceiling glazed bays, and dark diamond-screened podium.',
     ['Distinct light stone strips, dark vertical glass slot and offset tower sides','Dark low podium and diamond grille','Flat stepped roof and top parapet'],
     ['706','706b'],['https://handelarchitects.com/project/four-seasons-private-residences-706-mission?pagi=residential-for-sale','https://706sf.com/the-tower/'],(315,220,18),'Tall new tower only; separately mapped heritage Aronson building remains independent. Panel dimensions and roof service placement are approximate.'),
 30:('st-regis-museum-tower','瑞吉博物馆大厦','hotel','Skidmore, Owings & Merrill',2005,
     'Concrete tower clad with architectural punched precast panels, two-tone grid and teal-glazed corner bays above separate low podium.',
     ['Exact mapped tower part inside larger podium','Pale precast grid alternating textured/punched windows','Teal glazing and glazed top mechanical crown'],
     ['stregis','stregis2'],['https://www.clarkpacific.com/project/st-regis-hotel-and-museum-tower/'],(300,210,17),'Photographs establish crown profile and exterior; window tint, rooftop equipment details and podium levels approximate.'),
 38:('marriott-marquis','旧金山万豪侯爵酒店','hotel','Anthony J. Lumsden / DMJM (design)',1989,
     'Postmodern hotel with stepped stone wings and the glazed curved jukebox sky lounge crown, real wide podium footprint.',
     ['Recessed irregular tall footprint part and lower hotel podium','Multiple stepped wings and stone vertical piers','Signature rounded glass barrel crown with real curved grids and shoulder arches'],
     ['marriott','marriott2'],['https://www.marriott.com/en-us/hotels/sfodt-san-francisco-marriott-marquis/overview/','https://commons.wikimedia.org/wiki/Category:San_Francisco_Marriott_Marquis'],(315,220,18),'Curved segments based on verified photographs, exact radii and terrace boundaries not surveyed.'),
 39:('140-new-montgomery','新蒙哥马利街140号·太平洋电话大楼','office_tower','Miller and Pflueger; Alexander Cantin (associate)',1925,
     'Historic Art Deco steel structure with ornamental cream terra cotta cladding, deep vertical piers, narrow window rows and tiered roof.',
     ['Historic elongated mapped corner outline and recessed windows','Vertical ornament and pale masonry spandrels','Raised multi-tier upper crown, projecting finials and mast'],
     ['140','140b'],['https://www.loc.gov/item/ca3887/','https://sah-archipedia.org/buildings/CA-01-075-0003','https://www.sgh.com/project/140-new-montgomery-street/'],(285,140,19),'Photo-proportioned historic upper setbacks, decorative finials and entrance details. No sculptures copied.'),
 42:('415-natoma','纳托马街415号办公楼','office_tower','Kohn Pedersen Fox Associates / House & Robertson',2022,
     'Dark blue vertical and sloped unitized curtainwall on two intersecting and progressively contracting volumes, forming distinct terraces.',
     ['Dark metal mullions, reflective blue glazing and horizontal projecting bands','Offset volumes with stepped/cantilevered terrace roof levels','Flat upper crown, real podium outline'],
     ['natoma','natoma-final','natoma-detail'],['https://enclos.com/project/415-natoma/','https://www.kpf.com/project/415-natoma','https://www.enr.com/articles/54976-best-office-retail-mixed-use-415-natoma'],(300,245,18),'Open construction photo verifies material; completed contractor photos verify final geometry. Upper east-west slope represented by a continuous taper of the facade and terrace offsets.'),
 49:('the-paramount','派拉蒙公寓大厦','residential','Anshen + Allen/AD Architects design team',2001,
     'Tall central residential block with lower side shoulders, light horizontal balcony bands, projecting roof cornice and dark glazed bays.',
     ['Mapped central tower component and lower podium','Distinct central elevated volume and stepped lower side shoulders','Real projecting balcony bands and upper roof cornice'],
     ['paramount','paramount2'],['https://www.adarch.com/the-paramount'],(280,210,19),'Balcony depth and shoulder positions approximated from two real views; actual height maintained.'),
 63:('four-seasons-hotel','旧金山四季酒店及公寓','hotel','Handel Architects',2001,
     'Broad irregular hotel and residence tower with pale concrete rectangular panels, teal blue glazing and offset vertical bays above low podium.',
     ['Mapped irregular tower part separated from wide hotel podium','Glazed vertical spine and mixed panel tint','Flat stepped roof and pale parapet'],
     ['fourseasons','fourseasons2'],['https://www.handelarchitects.com/project/four-seasons-hotel-residences'],(275,215,19),'Actual mapped plan retained, floor divisions and upper mechanical enclosure approximate.'),
 71:('hyatt-regency-downtown-soma','旧金山市中心索玛凯悦酒店','hotel','Architect attribution not established in reviewed primary documentation',1984,
     'Broad diagonal rose-beige slab with narrow punched windows and flat roof, formerly Park Central/Westin Market Street hotel.',
     ['Mapped diagonal tower part and separate broader podium','Rose-beige narrow punched grid shown in garden photographs','Small raised rooftop mechanical step'],
     ['gardens','garden2'],['https://newsroom.hyatt.com/news-releases?item=124202','https://www.hyatt.com/content/dam/hotel/propertysites/assets/regency/sford/documents/news-and-events/Hyatt_Regency_Sustainability_Press_Release.pdf#page=1'],(265,205,18),'Architect/planning records not established beyond current official use and height database. Rooftop step and precise panel divisions approximate.'),
 92:('intercontinental-san-francisco','旧金山洲际酒店','hotel','Patri Merker Architects; Hornberger + Worstell (architect of record)',2008,
     'Blue-green curtain wall with narrow pale vertical fins above low asymmetric podium, rounded protruding glass corner.',
     ['Actual source part narrower than podium','Continuous white full-height projecting fins and teal glazing','Setback podium and flat mechanical crown'],
     ['intercontinental'],['https://www.hornbergerworstell.com/projects/intercontinental-san-francisco/','https://www.ihg.com/intercontinental/hotels/us/en/san-francisco/sfohb/hoteldetail'],(230,235,18),'Exact curvature and rooftop service hardware estimated from photo and available footprint.')
}

def main(audit=False):
    f=features();g=RasterGrid(load(RAW/'raster/ground.json'));inv=load(RAW/'osm/attribution.json');tall=load(RAW/'osm/tall.json');b=inv['bounds']
    credits=inv['sources']+[load(RAW/'raster/dem.json')['attribution'],load(RAW/'raster/landcover.json')['attribution'],
       {'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/','notes':'Independent geometry and photo observation; no photos reused.'}]
    if not audit:
        def point(n,x,y,alt,heading,pitch,end=None,distance=None):
            p={'name':n,'lon':x,'lat':y,'altM':round(g.sample(x,y)+.27,3) if alt is None else alt,'headingDeg':heading,'pitchDeg':pitch}
            if end:
                a,b,h=end;p.update(endLon=a,endLat=b,endAltM=round(g.sample(a,b)+.27,3) if h is None else h)
            if distance:p['distanceM']=distance
            return p
        cfg={'schemaVersion':'theworld.region/v1','id':REGION,'adcode':'06075','name':'旧金山 · 芳草地（Yerba Buena）','nameEn':'San Francisco — Yerba Buena',
          'description':'芳草地花园及市场街南侧的九座百米以上高楼、真实街区与 USGS 地形。',
          'coordinateSystem':{'frame':'ENU-Y-UP','units':'meters','crs':'EPSG:4326','verticalDatum':'NAVD88 orthometric'},
          'origin':{'lon':round((b[0]+b[2])/2,7),'lat':round((b[1]+b[3])/2,7),'altM':0},'bounds':b,'waterLevelM':.969,'minimumBuildingAreaM2':.1,
          'lighting':{'glassGain':.22,'facadeGain':.72,'roadGain':.45},
          'spawnPoints':{'overview':point('Howard Street 东南侧俯瞰芳草地和高层建筑',-122.3980,37.7802,360,315,-28,distance=720),
             'drone':point('芳草地广场低空巡飞',-122.40183,37.78435,97,320,-10,(-122.40175,37.7850,99)),
             'drive':point('Howard Street · 市中心',-122.4037711,37.7824198,None,50,-2,(-122.4027076,37.7832509,None)),
             'walk':point('芳草地花园至 Mission Street',-122.40342,37.78504,None,45,-2,(-122.40295,37.78538,None))},
          'attribution':credits}
        save(OUT/'manifest.json',cfg);save(RAW/'region-config.json',cfg)
    entries=load(REG)['landmarks'] if audit else [];over={}
    for index,row in enumerate(tall['buildings']):
        rk=row['rank'];h=row['heightM'];uid=row['uid'];p=f[uid]['properties'];lon,lat=p['centroidLon'],p['centroidLat']
        slug,zh,cat,arch,year,struct,feats,photos,sources,focus,assumption=D[rk];distance,yaw,pitch=focus
        path=f'landmarks/{slug}.glb'
        if not audit:
            ent={'id':slug,'name':zh,'nameEn':row['name'],'category':cat,'file':path,'sourceUid':uid,
                'tallBuildingRank':rk,'lon':lon,'lat':lat,'baseAltM':round(g.sample(lon,lat),3),'yawDeg':0,'scale':1,'heightM':h,
                'replacesOsmIds':[int(uid.split('/')[-1])],'cutoutRadiusM':0,'focusDistanceM':distance,'focusYawDeg':yaw,'focusPitchDeg':pitch,
                'description':struct,'descriptionEn':struct,'author':AUTHOR,'license':'CC-BY-4.0','generator':'pipeline/build_sf_yerba_buena_landmarks.py'}
            if row['parts']:ent['towerPartId']=row['parts'][0]
            entries.append(ent)
        else:
            ent=entries[index];stat=inspect_glb_provenance(OUT/path);ent['stats']=stat
            pr=[PHOTOS[k] for k in photos]
            bounds=shape_dims(f[uid]['geometry'],lon,lat)
            save(OUT/'building'/f'{slug}.json',{'architecturalAudit':{'officialName':zh,'officialNameEn':row['name'],'architect':arch,'yearCompleted':year,
               'tallBuildingRank':rk,'architecturalHeightM':h,'heightNote':'Architectural height from the source-backed city inventory / CTBUH; OSM heights may represent another component.',
               'modelHeightM':ent['heightM'],'floors':row['referenceFloors'],'structuralSystem':struct,'realDimensions':bounds,
               'keyFeaturesVerified':feats,'materialIds':sorted(set(stat['materialSlots'])),
               'referenceSources':row['references']+sources+[x['descriptionUrl'] for x in pr]+[row['osmUrl']],
               'photoReferences':pr,'nightLighting':{'signature':'Sparse warm windows and individually modeled glazing or crown trim; four mode palettes.','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
               'coordinateAudit':{'parentUid':uid,'towerPartIds':row['parts'],'pivotWGS84':[lon,lat],'baseAltM':ent['baseAltM'],'groundDatum':'NAVD88 orthometric','method':'USGS 1m bare-earth centroid sample; complete source parent outline, separate actual tower plan when mapped; foundation >2.8m below local minimum ground. Baked 45° street-grid axis.'},
               'modelAssumptions':[assumption,'Source heights are exact inputs; individual facade bay widths, construction details and floor divisions reconstructed as approximations. Photos for factual reference only.']}})
        over[uid.split('/')[-1]]={'reference':photos[0],'archetype':'modern_curtain_tower' if cat!='residential' else 'residential_balcony_tower',
          'facadeMaterial':'mat_glass_curtain_sky' if rk in (23,30,42,63,92) else 'mat_facade_office_stone',
          'roofMaterial':'mat_concrete_architectural','roofShape':'flat','heightM':h,'heightSource':'CTBUH architectural height '+row['references'][0]}
    over['1108078698']={'reference':'yf-station-entrance','includeAboveGround':True,'archetype':'civic_arena_hub','facadeMaterial':'mat_glass_curtain_teal','roofMaterial':'mat_concrete_architectural','roofShape':'flat','heightM':8.4,'heightSource':'Overture Maps 2026-12-16.0 / USGS Lidar (exact polygon match); physical above-ground entrance confirmed by SFMTA 2021 exterior photo and 2022 Commons entrance. https://www.sfmta.com/sites/default/files/reports-and-documents/2021/08/cs_transmittal_no_2612_may_2021_monthly_progress_report.pdf#page=24'}
    save(REG,{'schemaVersion':'theworld.landmarks/v1','regionId':REGION,'landmarks':entries,'attribution':credits})
    save(OUT/'building/references/reviewed.json',{'usage':'Actual photographs visually inspected and geometry cross-referenced against OSM and technical sources. No photo pixels reproduced.',
      'photos':PHOTOS,'landmarkViews':{D[rk][0]:[k for k in D[rk][7] if k not in ('natoma-final','natoma-detail')] for rk in D},'overrides':over})
    save(OUT/'building/references/source-lineage.json',{'vector':inv,'raster':load(RAW/'raster/sources.json'),'attribution':credits,'sourceArchiveHash':sha(RAW/'osm/yerba-buena.zip'),
      'tallBuildingInventory':tall,'towerPartsSha256':sha(RAW/'osm/building-parts.geojson'),
      'coverage':'172 incoming source footprint outlines, 171 actual aboveground meshes after excluding one negative-layer parking footprint; 9 independent >=100m buildings, 5.23% of all source outlines and 5.26% of aboveground meshes. Part IDs retained as tower envelopes.',
      'excludedAboveGround':[{'uid':'way/256029752','reason':'OSM amenity parking, layer=-1. No independent above-ground structure confirmed. Adjacent named buildings retained; source candidate denominator stays 172.','source':'https://www.openstreetmap.org/way/256029752'}],
      'reviewedHeightCorrection':load(RAW.parent/'metro/osm/reviewed-height-overrides.json')['overrides']['436648857']})

def shape_dims(geo,x,y):
    from shapely.geometry import shape
    from shapely.affinity import scale,translate,rotate
    from build_region import LocalENU
    e=LocalENU(x,y);p=rotate(scale(translate(shape(geo),-x,-y),xfact=e.m_per_lon,yfact=-e.m_per_lat,origin=(0,0)),-45,origin=(0,0))
    x1,z1,x2,z2=p.bounds
    return f'Mapped complete parent footprint (45° street axes): {x2-x1:.2f}×{z2-z1:.2f}m. Actual taller component shape used where explicit.'

def styles():
    p=OUT/'building/references/style-overrides.json';d=load(p);o=d['overrides'];h=load(RAW/'osm/height-overrides.json')['overrides']
    tall=set(str(v['properties']['osm_id']) for v in features().values() if v['properties'].get('uid') in [r['uid'] for r in load(RAW/'osm/tall.json')['buildings']])
    for uid,f in features().items():
        p0=f['properties']
        if 'parentUid' in p0:continue
        id=uid.split('/')[-1]
        style=o.setdefault(id,{'osmId':id,'name':p0.get('name',''),'archetype':'modern_curtain_tower','facadeMaterial':'mat_facade_office_stone','roofMaterial':'mat_concrete_architectural','roofShape':'flat',
            'rationale':'Unverified exterior: neutral stone local massing estimate.'})
        if id in h and id not in tall:style.update(h[id])
        if style.get('archetype')=='jiangnan_heritage' or style.get('facadeMaterial')=='mat_facade_jiangnan_whitewall':
            style.update(archetype='modern_curtain_tower',facadeMaterial='mat_facade_office_stone',roofShape='flat',roofMaterial='mat_concrete_architectural')
        if style.get('facadeMaterial')=='mat_facade_retail_podium':style['facadeMaterial']='mat_facade_office_stone'
    o['1108078698'].update(load(OUT/'building/references/reviewed.json')['overrides']['1108078698'])
    o['436648857'].update(load(RAW.parent/'metro/osm/reviewed-height-overrides.json')['overrides']['436648857'])
    d['summary']['totalOverrides']=len(o);d['summary']['byArchetype']=dict(Counter(v['archetype'] for v in o.values()));save(OUT/'building/references/style-overrides.json',d)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--audit',action='store_true');a.add_argument('--styles',action='store_true');args=a.parse_args()
    if args.styles:styles()
    else:main(args.audit)
