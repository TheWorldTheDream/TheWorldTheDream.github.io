#!/usr/bin/env python3
"""Circular Quay East source registration, architectural audit and camera plan."""
from __future__ import annotations
import argparse
import hashlib
import json
import urllib.parse
from pathlib import Path
from build_region import RasterGrid
from build_sydney_circular_quay_east_landmarks import OUT, RAW, REGISTRY, load_features
from sync_building_provenance import inspect_glb_provenance

REGION='oceania/australia/new-south-wales/sydney/circular-quay-east'
AUTHOR='TheWorld contributors (Codex)'
OSM=RAW/'osm/circular-quay-east.zip'
SUMMARY=RAW.parent/'planning/raster-summary.json'
SOH='https://www.sydneyoperahouse.com/our-story/the-spherical-solution'
SOH_MAP='https://sydneyoperahouse.api.collaboro.com/media/SOH_Corporate_Events_Kit_July_2025.pdf#page=21'
QQ='https://www.archdaily.com/1003606/quay-quarter-tower-3xn'
GOV='https://dentoncorkermarshall.com/projects/governor-phillip-tower/'
AMP='https://jpw.com.au/projects/33-alfred-street/'
HOTEL_PLAN='https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-10454%2120200831T234019.971+GMT#page=29'
HOTEL_CT='https://www.skyscrapercenter.com/building/hotel-intercontinental/14732'
TALL_RANKS={'governor-phillip-tower':11,'quay-quarter-tower':15,'amp-building':107,'intercontinental-hotel':128}

def load(p):return json.loads(p.read_text())
def save(p,value):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def photo(title,author,license,obs,view,date=None,camera=None):
    q=title.replace(' ','_');h=hashlib.md5(q.encode()).hexdigest();e=urllib.parse.quote(q)
    record={'title':'File:'+title,'descriptionUrl':'https://commons.wikimedia.org/wiki/File:'+e,
            'artistHtml':author,'license':license,'discoveryMode':'visualReview',
            'thumbUrl':f'https://thumb.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{e}/500px-{e}',
            'observation':obs,'viewHeightEvidence':view,'usage':'Reference-only independent visual study. No photographic texture or source image in the GLB.'}
    if date:record['date']=date
    if camera:record.update(camera)
    return record
STREET='Street or promenade photograph; camera AGL unavailable.'
PHOTOS={
 'opera-west':photo('Sydney Opera House, 2017 (02).jpg','Bahnfrend','CC BY-SA 4.0','West water-side view: distinct white rising shell sequence, open dark glazing beneath the shell edges, broad terraced pink-gray podium.',STREET,'2017-11-12'),
 'opera-aerial':photo('Aerial view of the Sydney Opera House.jpg','James Cridland','CC BY 2.0','Elevated east view: parallel halls, staggered groups of shells and southern stair/plaza; smaller restaurant shells in front. Correct real orientation.','Aerial viewpoint in metadata; flight altitude or camera AGL not established.','2007-10-09',{'cameraLonLat':[151.226806,-33.866780]}),
 'opera-night':photo('Sydney Opera House - Dec 2008.jpg','Diliff','CC BY-SA 3.0','Evening view: warm-white floodlit ceramic roofs, dark separation between sail groups, amber foyer window bands.','Elevated viewpoint across harbour; altitude unknown.','2008-12-02'),
 'opera-roof':photo('Sydney (AU), Opera House -- 2019 -- 3054.jpg','Dietmar Rabich','CC BY-SA 4.0','Close oblique view: curved ceramic shell edges, tile seams, concrete rib forms and actual glazing mullions.','GPS altitude 10.2m above sea level per EXIF; exact AGL and camera calibration unavailable.','2019-10-25'),
 'opera-high':photo('Aerial view of Sydney landmarks.jpg','Michael Coghlan','CC BY-SA 2.0','Aerial overview establishes the Opera House on its narrow peninsula, halls relative to harbour and the stepped southern approach.','Aerial photograph; camera and geometry altitude unspecified.','2014-02-23'),
 'customs-high':photo('Customs House seen from Circular Quay railway station, Sydney, 2023, 01.jpg','Kgbo','CC BY-SA 4.0','Front symmetrical classical sandstone facade, central column portico and projecting cornices, modern glazed rooftop addition.','Railway station platform, elevated non-drone; metadata GPS altitude is not reliable AGL.','2023-03-04'),
 'customs-front':photo('Customs House seen from Circular Quay railway station, Sydney, 2023, 02.jpg','Chris Olszewski','CC BY-SA 4.0','Oblique north facade confirms repeated paired rows and modern dark glazed rooftop restaurant.','Elevated station view; published GPS altitude 18.17m ASL, true AGL unspecified.','2023-03-04'),
 'government-front':photo('(1)Government House Sydney-1.jpg','Sardaka','CC BY-SA 4.0','Garden facade: warm pale masonry, castellated parapets, long slate roof, chimneys and Gothic window arches.',STREET,'2017-10-29'),
 'government-roof':photo('Government House (4266956487).jpg','Photographic Collection from Australia','CC BY 2.0','Historic digitised photo confirms original Gothic estate massing, dark roof, chimneys and stone crenellated walls.','Historical ground view; actual capture date and camera altitude unknown. 2009 is scan/upload metadata.'),
 'government-2':photo('Government House (4266956493).jpg','Photographic Collection from Australia','CC BY 2.0','Historic entrance image confirms projecting Gothic porch, pointed opening and tower.','Historical ground view; actual capture date and AGL unknown. 2009 is scan/upload metadata.'),
 'conservatorium-front':photo('Conservatorium of Music - Sydney, NSW (7890012646).jpg','sv1ambo','CC BY 2.0','Castle-like former stables: sandstone crenellations, dark raised hipped roof, corner turrets with red caps and repeated Gothic apertures.',STREET,'2012-08-15'),
 'conservatorium-night':photo('Macquarie Night Lights 006.jpg','cedventure','CC BY-SA 2.5','Historic festival night lighting on the castellated sandstone facade. Mode colors stylized; no projection imagery reproduced.',STREET,'2006'),
 'qqt-west':photo('Sydney Quay Quarter Tower seen from Pitt Street.jpg','Ymblanter','CC BY-SA 4.0','Completed tower has five differently skewed, stacked clear-glass volumes and horizontal silver ledges.',STREET,'2024-04-01'),
 'qqt-high':photo('Sydney Quay Quarter Tower and Central Business District seen from Cumberland Street.jpg','Ymblanter','CC BY-SA 4.0','Elevated city view: roof edges and cascading dark terraces of completed stacked blocks.','Elevated street position; AGL unknown.','2024-04-01'),
 'qqt-east':photo('Quay Quarter Tower, Governor Phillip Tower, Sydney, 2023, 01.jpg','Kgbo','CC BY-SA 4.0','Completed Quay Quarter left of the darker Governor Phillip Tower and silvery projecting fin crown.','Ground/station-level view; nominal GPS altitude 13.926m ASL, actual AGL unknown.','2023-03-04'),
 'governor':photo('Governor Phillip Tower Sydney.jpg','MDRX','CC BY-SA 4.0','Dark granite shaft, narrow punched glazing strips, white-gray rooftop fins and glazed stepped crown.','Garden viewpoint; GPS altitude 30.5m ASL, actual AGL unknown.','2020-05-23',{'cameraLonLat':[151.216425,-33.861353]}),
 'amp':photo('(1)AMP Building.jpg','Sardaka','CC BY 3.0','Actual original double-curved tower facade: dark glass rectangles, gold spandrels, pale slender mullions, broad lower horizontal cornice. 2025 restoration preserves facade palette and curves.',STREET,'2013-09-15'),
 'hotel':photo('InterContinental Sydney, 117 Macquarie Street, Sydney, New South Wales (2011-06-06).jpg','OSX','Public domain','Former Treasury sandstone frontage with giant central column portico, pediment, arched entrance and gridded tall windows; modern concrete tower visible behind.','Ground viewpoint, actual AGL unknown.','2011-06-06',{'cameraLonLat':[151.213081,-33.862561]})
}
# Each line associates a physical building, original polygon(s), actual axes and photo evidence.
LANDMARKS=[
 {'id':'sydney-opera-house','ids':[9596872],'zh':'悉尼歌剧院','en':'Sydney Opera House','category':'opera_house','axis':13.3,'focus':(218,240,18),'height':67,'floors':'Two main performance halls; smaller restaurant and podium levels','architect':'Jørn Utzon; Peter Hall, Lionel Todd and David Littlemore','year':1973,
  'structure':'Spherical ceramic-clad precast reinforced-concrete shell ribs and monumental granite podium. Main Concert Hall on west, Joan Sutherland Theatre on east; smaller Bennelong restaurant at southeast.',
  'dimensions':'Common roof sphere radius 246 ft = 74.9808 m; plan from OSM, approximately 114×170 m. Highest shell around 67 m - vertical datum uncertain.',
  'features':['Two distinct parallel hall shell groups and smaller restaurant shells','Actual ceramic-clad spherical segments; differing shell apex and length; visible undershell ribs','Inclined glazed ends recessed behind exterior shell and actual mullions','Monumental southern stairs and irregular granite podium'],'night':'Warm white shell and foyer illumination with individually modeled lights; four viewer lighting modes.',
  'photos':['opera-west','opera-aerial','opera-night','opera-roof','opera-high'],'sources':[SOH,SOH_MAP,'https://pmc.ncbi.nlm.nih.gov/articles/PMC8883984/'],'approx':'Individual shell opening curves reconstructed from sightlines with true shared sphere radius; exact rib positions and hand-cut tile chevrons approximated, no interior auditorium. Shared white shell material is used as a visual ceramic-tile proxy; its emissive channel represents the real external floodlights. Actual skyline at ~67 m, pivot ground differs from tidal datum.','low':23,'style':'civic_arena_hub'},
 {'id':'customs-house','ids':[351374509],'zh':'悉尼海关大楼','en':'Customs House','category':'heritage','axis':5.6,'focus':(95,175,19),'height':None,'floors':'Five external floors with modern roof restaurant','architect':'Mortimer Lewis, James Barnet and later architects','year':1845,
  'structure':'Sandstone neoclassical facade with articulated pilasters, column entrance and modern rooftop glazed restaurant.',
  'dimensions':'OSM oriented plan approximately 45×42 m; height derived from photo proportion and floor count.',
  'features':['Symmetrical classical north elevation, giant central columns','Arched and rectangular recessed windows, cornices and entrance steps','Modern glazed roof restaurant and dark roof slab'],'night':'Warm sandstone and window lighting, subdued rooftop glow.',
  'photos':['customs-high','customs-front'],'sources':['https://www.cityofsydney.nsw.gov.au/history/history-customs-house','https://www.l-s.com.au/portfolio/p/customs-house'],'approx':'Ornaments, cafe interior and roof layout inferred from photographs; no measured heights.','low':24,'style':'civic_arena_hub'},
 {'id':'government-house','ids':[156581638],'zh':'新南威尔士州总督府','en':'Government House, Sydney','category':'heritage','axis':-12.3,'focus':(150,95,25),'height':None,'floors':'Multi-level residence, two principal storeys','architect':'Edward Blore; Mortimer Lewis','year':1845,
  'structure':'Gothic Revival sandstone mansion with battlements and slate roofing, raised turrets and projecting garden loggia.',
  'dimensions':'OSM oriented extent approximately 51×89m; ground roughly 16m AHD; modeled wing widths and roofs proportioned from views.',
  'features':['Crenellated perimeter and projecting tower turrets','Pointed window arches, stone porch and east garden veranda','Slate roof hips with tall stone chimneys'],'night':'Warm individual windows and entrance highlights.',
  'photos':['government-front','government-roof','government-2'],'sources':['https://www.parliament.nsw.gov.au/about-parliament/how-parliament-works/system-of-government-in-nsw/the-governor-of-nsw/government-house','https://www.hms.heritage.nsw.gov.au/App/Item/ViewItem?itemId=5051948'],'approx':'Wing intersections, individual turrets and roof heights reconstructed from GIS and visible exterior; historic photos do not establish current rooftop details.','low':17,'style':'civic_arena_hub'},
 {'id':'sydney-conservatorium','ids':[16750738],'zh':'悉尼音乐学院·格林韦大楼','en':'Sydney Conservatorium of Music / Greenway Building','category':'academic','axis':24.8,'focus':(120,207,23),'height':None,'floors':'Former stables with upper hall and later use','architect':'Francis Greenway','year':1821,
  'structure':'Castellated Gothic sandstone former Government House stables, now Conservatorium, with broad raised hipped hall and small projecting domed turrets.',
  'dimensions':'Mapped oriented plan approximately 60×43m; precise roof and turret heights unmeasured.',
  'features':['Real crenellated sandstone roof perimeter and gothic windows','Dark hipped central hall roof and reddish turret caps','Central projecting pointed-arch entry'],'night':'Warm window and uplight lighting, viewer festival modes are stylized.',
  'photos':['conservatorium-front','conservatorium-night'],'sources':['https://www.sydney.edu.au/music/about/our-history.html','https://www.sydney.edu.au/content/dam/corporate/documents/sydney-conservatorium-of-music/study/opera-productions/mass-program.pdf#page=2'],'approx':'Roof and turrets proportioned from photographs. Current internal concert facilities and below-ground extensions excluded.','low':17,'style':'academic_campus'},
 {'id':'quay-quarter-tower','ids':[312373859,387782063],'zh':'环形码头区大厦','en':'Quay Quarter Tower','category':'office_tower','axis':6.2,'focus':(390,133,16),'height':206,'floors':'49 storeys in five stacked volumes (architect)','architect':'3XN and BVN','year':2022,
  'structure':'Reused and expanded former AMP Centre core, five rotating skewed glass volumes with sunshade bands and carved terraces.',
  'dimensions':'Architectural height 206m; actual tower and podium contours referenced from OSM.',
  'features':['Five differently sloped and shifted glazed blocks','True segmented façade with slender silver shades and recessed windows','Flat irregular roof and inter-stack terraces; independent market podium geometry'],'night':'Subdued windows and slim terrace LED accents.',
  'photos':['qqt-west','qqt-high','qqt-east'],'sources':[QQ,'https://bgeeng.com/projects/quay-quarter-tower/','https://www.amp.com.au/about-amp/news/2022/april/keys-handed-over-for-quay-quarter-tower-unlocking-transformation-of-cbd-gateway'],'approx':'Exact per-floor panel lengths, angle shifts and roof mechanical layout not surveyed; model matches published overall height and five-volume silhouette. Podium part is included and not counted separately.','low':206,'style':'modern_curtain_tower'},
 {'id':'governor-phillip-tower','ids':[232511784],'zh':'菲利普总督大厦','en':'Governor Phillip Tower','category':'office_tower','axis':5.6,'focus':(425,120,16),'height':227,'floors':'62 mapped levels, engineering source counts 64 including plant','architect':'Denton Corker Marshall','year':1993,
  'structure':'Tall rectangular polished gray granite office shaft, separate glazing and roof fins of stainless steel over plant levels.',
  'dimensions':'OSM architectural height 227m; approximately 52×53m total podium plan with offset shoulders. Engineering foundation datum differs.',
  'features':['Dark granite shaft with narrow silver/blue glass grid','Plantroom separator rows and glazed stepped crown','Tall independent stainless-steel roof fins; bounded office podium'],'night':'Restrained interior windows and subdued roof lighting.',
  'photos':['governor','qqt-east'],'sources':[GOV,'https://www.arup.com/globalassets/downloads/arup-journal/the-arup-journal-1994-issue-3.pdf#page=15','https://www.openstreetmap.org/way/232511784'],'approx':'Crown fins, podium and plant bands approximate photo-based positions; actual 227m roof height enforced. Full footprint crosses southern tile edge and is retained.','low':227,'style':'modern_curtain_tower'},
 {'id':'amp-building','ids':[335687068],'zh':'AMP大厦·阿尔弗雷德街33号','en':'33 Alfred Street / AMP Building','category':'office_tower','axis':5.6,'focus':(185,178,20),'height':117,'floors':'26 storeys','architect':'Peddle Thorp & Walker; Johnson Pilton Walker (restoration)','year':1962,
  'structure':'Mid-century H-plan office tower of two curved wings connected centrally; heritage gold-colored facade and vertical pale mullions preserved in the restoration.',
  'dimensions':'Published height 117m; OSM actual curved footprint about 51×42m.',
  'features':['Real double-curved wing and central connector outline','Gold spandrel bands, narrow pale mullions and dark glazing','Broad lower horizontal cornice and flat roof'],'night':'Warm lower foyer and sparse office illumination.',
  'photos':['amp'],'sources':[AMP,'https://ndy.com/experience/33-aflred-street-sydney-nsw-australia/','https://www.33alfredstreet.com.au/our-heritage.html'],'approx':'2013 street photo documents original restored style; 2025 project description confirms retention. Exact recent façade divisions and roof plant approximated.','low':117,'style':'modern_curtain_tower'},
 {'id':'intercontinental-hotel','ids':[387782064],'zh':'悉尼洲际酒店·原财政大楼','en':'InterContinental Sydney / Former Treasury','category':'hotel','axis':5.6,'focus':(190,95,21),'height':100,'floors':'30 storeys CTBUH; NSW planning report counts 32 including podium/roof levels','architect':'Treasury designed by Mortimer Lewis and Walter Liberty Vernon era; hotel tower Kann Finch','year':1985,
  'structure':'Historic sandstone former Treasury base, modern hotel tower behind with heavyweight precast concrete grid, relocated rooftop lounge.',
  'dimensions':'CTBUH 100m; OSM parent plan approximately 67×64m. Actual subsidiary tower polygon 547758503, retained only as component evidence.',
  'features':['Former Treasury sandstone frontage, columned portico, pediment and arched entry','Smaller exact offset tower footprint on heritage podium','Heavy concrete grid with half-height recessed glazing and glass roof lounge'],'night':'Interior window light across hotel levels and subdued heritage frontage.',
  'photos':['hotel'],'sources':[HOTEL_CT,HOTEL_PLAN,'https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-10454%2120200831T234009.576+GMT#page=5'],'approx':'Facade later hotel tower profile based on NSW planning documentation; photographed ground street frontage mostly establishes historic base. Roof lounge details and floors approximate, height fixed at 100m.','low':100,'style':'modern_curtain_tower'}
]

def main(audit=False):
    g=RasterGrid(load(RAW/'raster/ground.json'))
    r=load(SUMMARY);inv=load(RAW/'osm/inventory.json');b=inv['bounds']
    tall_inventory=OUT.parent/'tall-building-inventory.json'
    tall_by_rank={t['rank']:t for t in load(tall_inventory)['buildings']} if tall_inventory.is_file() else {}
    credits=inv['sources']+r['sourceCredits']+[{'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/','notes':'Independent procedural and hand-modeled architectural assets. External imagery solely factual reference.'}]
    if not audit:
        def point(name,lon,lat,alt,head,pitch,end=None,distance=None):
            d={'name':name,'lon':lon,'lat':lat,'altM':round(g.sample(lon,lat)+.27,3) if alt is None else alt,'headingDeg':head,'pitchDeg':pitch}
            if end:
                x,y,h=end;d.update(endLon=x,endLat=y,endAltM=round(g.sample(x,y)+.27,3) if h is None else h)
            if distance:d['distanceM']=distance
            return d
        cfg={'schemaVersion':'theworld.region/v1','id':REGION,'adcode':'17200',
             'name':'悉尼 · 环形码头东岸（歌剧院与皇家植物园）','nameEn':'Sydney — Circular Quay East / Bennelong Point',
             'description':'悉尼歌剧院、环形码头东岸与皇家植物园西部的连续港湾地形、真实街道和建筑。','coordinateSystem':r['coordinateSystem'],
             'origin':{'lon':round((b[0]+b[2])/2,8),'lat':round((b[1]+b[3])/2,8),'altM':0},'bounds':b,'waterLevelM':.03,
             'minimumBuildingAreaM2':.1,'maxShipOffsetM':8,'lighting':{'glassGain':.19,'facadeGain':.85,'roadGain':.4},
             'spawnPoints':{
                'overview':point('环形码头西侧港湾 · 歌剧院与城市天际线',151.2099,-33.8535,310,145,-27,distance=780),
                'drone':point('歌剧院西侧低空航拍',151.2124,-33.8581,86,75,-15,(151.2127,-33.8557,91)),
                'drive':point('Macquarie Street · 总督府与音乐学院',151.2132225,-33.8605861,None,187,-3,(151.2130865,-33.8617002,None)),
                'walk':point('歌剧院南侧滨水步行',151.21445,-33.85837,None,25,-2,(151.21482,-33.85805,None)),
                'cruise':point('Circular Quay 港湾渡轮航道',151.2119876,-33.8584566,.03,25,-1,(151.2148794,-33.8545097,.03))},
             'attribution':credits}
        save(OUT/'manifest.json',cfg);save(RAW/'region-config.json',cfg)
    f=load_features()
    entries=load(REGISTRY)['landmarks'] if audit else []
    overrides={}
    for index,item in enumerate(LANDMARKS):
        p=f[item['ids'][0]]['properties'];lon,lat=p['centroidLon'],p['centroidLat']
        slug=item['id'];path=f'landmarks/{slug}.glb';distance,yaw,pitch=item['focus']
        if not audit:
            entries.append({'id':slug,'name':item['zh'],'nameEn':item['en'],'category':item['category'],'file':path,
                'lon':lon,'lat':lat,'baseAltM':round(g.sample(lon,lat),3),'yawDeg':0,'modelAxisDeg':item['axis'],'scale':1,
                'heightM':item['height'] or item['low'],'cutoutRadiusM':0,'replacesOsmIds':item['ids'],
                'focusDistanceM':distance,'focusYawDeg':yaw,'focusPitchDeg':pitch,
                'description':item['structure'],'descriptionEn':item['structure'],'author':AUTHOR,'license':'CC-BY-4.0',
                'generator':'pipeline/build_sydney_circular_quay_east_landmarks.py'})
        else:
            record=entries[index];stat=inspect_glb_provenance(OUT/path);record['stats']=stat
            pr=[PHOTOS[k] for k in item['photos']]
            tower=tall_by_rank.get(TALL_RANKS.get(slug))
            tower_ref={'cityTallBuildingInventory':{'rank':tower['rank'],'inventoryHeightM':tower['heightM'],'source':tower['heightUrl'],'status':tower['status']}} if tower else {}
            save(OUT/'building'/f'{slug}.json',{'architecturalAudit':{
               'officialName':item['zh'],'officialNameEn':item['en'],'architect':item['architect'],'yearCompleted':item['year'],
               'architecturalHeightM':item['height'] if item['height'] else record['heightM'],
               'heightNote':'Published/OSM architectural figure. Exact datum and modeled top can differ.' if item['height'] else 'Approximate visual reconstruction, no surveyed height located.',
               'modelHeightM':record['heightM'],'floors':item['floors'],'structuralSystem':item['structure'],'realDimensions':item['dimensions'],
               'keyFeaturesVerified':item['features'],'materialIds':sorted(set(stat['materialSlots'])),
               'referenceSources':list(dict.fromkeys(item['sources']+[x['descriptionUrl'] for x in pr]+([tower['heightUrl']] if tower else []))),'photoReferences':pr,
               **tower_ref,
               'nightLighting':{'signature':item['night'],'supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
               'coordinateAudit':{'osmUids':[f[n]['properties']['uid'] for n in item['ids']],
                  'pivotWGS84':[lon,lat],'baseAltM':record['baseAltM'],'groundDatum':r['coordinateSystem']['verticalDatum'],
                  'method':'GA bare-earth bilinear centroid ground sample; full original plan retained; baked plan orientation; foundation extends below lowest perimeter sample.'},
               'modelAssumptions':[item['approx'],'Independent mesh creation; source photos for factual study only. No photo pixels reproduced.']}})
        if slug in TALL_RANKS:
            entries[index]['tallBuildingRank']=TALL_RANKS[slug]
        overrides[str(item['ids'][0])]={'reference':item['photos'][0],'archetype':item['style'],
             'facadeMaterial':'mat_glass_curtain_sky' if item['style']=='modern_curtain_tower' else 'mat_facade_office_stone',
             'roofMaterial':'mat_concrete_architectural','roofShape':'flat','heightM':item['low'],
             'heightSource':'Actual documented height for the four towers; low body estimate for historic civic buildings. See audit.'}
    overrides['335687130']={'reference':'qqt-east','archetype':'residential_balcony_tower','heightM':95,'heightSource':'CTBUH architectural height https://www.skyscrapercenter.com/pdf/building/9451','roofShape':'flat','facadeMaterial':'mat_facade_residential_modern'}
    overrides['387782063']={'reference':'qqt-west','archetype':'commercial_mall','heightM':10,'heightSource':'Connected Quay Quarter podium visual estimate','roofShape':'flat','facadeMaterial':'mat_facade_office_stone'}
    save(REGISTRY,{'schemaVersion':'theworld.landmarks/v1','regionId':REGION,'landmarks':entries,'attribution':credits})
    save(OUT/'building/references/reviewed.json',{'usage':'Independent architectural research using inspected public photos and factual sources. Camera heights are qualified whenever possible.',
      'photos':PHOTOS,'landmarkViews':{it['id']:it['photos'] for it in LANDMARKS},'overrides':overrides})
    save(OUT/'building/references/source-lineage.json',{'vector':inv,'raster':r['regions']['circular-quay-east'],
        'rasterMethod':r['method'],'attribution':credits,'sourceArchiveHash':digest(OSM),
        'coverage':'85 complete unique source outlines; 8 independent photo-reviewed landmark buildings replace 9 source footprint outlines. Two linked Quay Quarter parts represent one actual building. 9.41% independent landmark coverage.'})

def local_styles():
    from collections import Counter
    from shapely.geometry import shape
    p=OUT/'building/references/style-overrides.json';data=load(p);over=data['overrides']
    for ident,feat in load_features().items():
        key=str(ident);pr=feat['properties'];bt=pr.get('building','yes');name=pr.get('name','')
        if any(ident in it['ids'] for it in LANDMARKS):continue
        area=shape(feat['geometry']).area*111000*92000
        ov=over.setdefault(key,{'osmId':key,'name':name})
        if ident!=335687130:
            if bt in ('service','toilets','guardhouse','garage','greenhouse') or area<75 and bt!='house':
                ov.update(archetype='industrial_depot' if bt in ('service','garage') else 'civic_arena_hub',
                          facadeMaterial='mat_concrete_architectural' if bt=='service' else 'mat_facade_office_stone',
                          roofMaterial='mat_concrete_architectural',roofShape='flat',
                          rationale='Observed footprint and service/kiosk/ancillary semantic; exterior and form approximate.')
                if not pr.get('height') and not pr.get('building:levels'):
                    ov.update(heightM=2.8 if area<20 else 3.6,
                              heightSource='Typology estimate from very small mapped ancillary building, not measured.')
            elif bt in ('house','apartments'):
                ov.update(archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_warm',
                          roofMaterial='mat_concrete_architectural',roofShape='flat',
                          rationale='Actual residential land use; masonry/stone massing proxy.')
            elif bt in ('government','civic','college') or any(k in name for k in ('House','Lodge','Court','Museum','Secretary','Department','Pavilion')):
                ov.update(archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',
                          roofMaterial='mat_concrete_architectural',roofShape='flat',
                          rationale='Mapped historic civic or stone institutional building; individual envelope approximate.')
            elif bt=='retail':
                ov.update(archetype='commercial_mall',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',roofShape='flat')
            elif bt=='yes' and not name and area<450:
                ov.update(archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',roofShape='flat',
                          rationale='Neutral masonry approximation for unidentified local small building.')
                if not pr.get('height') and not pr.get('building:levels'):
                    ov.update(heightM=3.6 if area<100 else 6.8,heightSource='Unmeasured local typology estimate for untagged small footprint.')
        if 'archetype' not in ov:
            ov.update(archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',roofShape='flat',rationale='Neutral local masonry proxy for unclassified footprint.')
        if ov.get('facadeMaterial')=='mat_concrete_architectural':
            ov['facadeMaterial']='mat_facade_industrial_metal'
    data['summary']['totalOverrides']=len(over);data['summary']['byArchetype']=dict(Counter(v['archetype'] for v in over.values()));save(p,data)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--audit',action='store_true');ap.add_argument('--styles',action='store_true');args=ap.parse_args()
    if args.styles:local_styles()
    else:main(args.audit)
