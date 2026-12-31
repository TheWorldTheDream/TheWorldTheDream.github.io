#!/usr/bin/env python3
"""Source-backed 12-building Circular Quay West registry and block metadata."""
import json,math
from pathlib import Path
from urllib.parse import quote
import shapely as sh
from build_region import RasterGrid,LocalENU
from build_sydney_circular_quay_west import REGION,RAW,SLUGS,sources
AUTHOR='TheWorld contributors (Codex)'
GEN='pipeline/build_sydney_circular_quay_west.py'
REF=REGION/'building/references'
REGION_ID=str(REGION.relative_to(REGION.parents[4]))
MODES=['daily','asian_games','golden_gala','cyber_pulse']
def read(path):return json.loads(path.read_text())
def put(path,doc):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
raw=read(RAW/'osm/attribution.json');raster=read(RAW.parent/'planning/raster-summary.json')
dtm=RasterGrid(read(RAW/'raster/ground.json'));w,s,e,n=dtm.bounds
attr=[]
for it in raw['sources']:
    o={k:v for k,v in it.items() if k not in ('ranges','queries','groups')};o['notes']=f"Frozen zone archive SHA-256 {raw['sha256']}; exact source inventory in building/references."
    attr.append(o)
attr+=raster['sourceCredits']
attr.append({'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/','notes':'Original exterior geometry, material detailing and lighting. Photographs used as visual factual reference only.'})
lic='TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)'
m={'schemaVersion':'theworld.region/v1','id':REGION_ID,'adcode':'17200','name':'悉尼市 · 环形码头西与Bridge Street金融区','nameEn':'Sydney, New South Wales — Circular Quay West · Bridge Street','description':'悉尼环形码头西至Bridge Street金融高楼群，真实连续街区及独立的十座竣工百米塔楼、两座已封顶在建塔楼。','coordinateSystem':raster['coordinateSystem'],'origin':{'lon':round((w+e)*.5,7),'lat':round((s+n)*.5,7),'altM':0},'bounds':dtm.bounds,'license':lic,'attribution':attr,'waterLevelM':.03,'minimumBuildingAreaM2':.1,'cbdBoxes':[dtm.bounds],'scenicBoxes':[],'lighting':{'glassGain':.14,'facadeGain':.66,'roadGain':.22}}
def route(name,a,b,alt,pitch):
    x=(b[0]-a[0])*math.cos(math.radians(a[1]));y=b[1]-a[1]
    q,r=(dtm.sample(*a)+.4,dtm.sample(*b)+.4) if alt is None else (alt,alt)
    return dict(name=name,lon=a[0],lat=a[1],altM=round(q,3),headingDeg=round(math.degrees(math.atan2(x,y))%360,2),pitchDeg=pitch,endLon=b[0],endLat=b[1],endAltM=round(r,3))
m['spawnPoints']={
 'overview':dict(name='悉尼港北望 · 环形码头西摩天楼群',lon=151.20965,lat=-33.8585,altM=270,headingDeg=187,pitchDeg=-20,distanceM=760),
 'drone':route('Bridge Street金融楼群低空观察',(151.2076,-33.86365),(151.21055,-33.86349),93.,-5),
 'drive':route('Bridge Street · CBD城市道路',(151.20760,-33.86366),(151.21055,-33.86349),None,3),
 'walk':route('Pitt Street · 港湾办公区',(151.20919,-33.86194),(151.20898,-33.86359),None,4)}
put(REGION/'manifest.json',m)
rows,fmap,parts=sources()
refs=read(RAW/'photos/refs.json')
more=read(RAW/'photos/more-refs.json')
part_shapes={p['properties']['uid']:sh.geometry.shape(p['geometry']) for p in parts}
details={
2:dict(cn='悉尼Salesforce大厦',architect='Foster + Partners',struct='High-rise framed office tower with stress-derived external cross-braces, offset south-side service core and triple lift banks.',feature='深蓝玻璃幕墙、沿层银线、特有白色树枝状外露巨撑、偏置服务核心与框景式玻璃顶屏。',en='Dark blue glass office tower with branching external megabracing, offset core and slim screened crown.',notes='Developer and architect document 263m/55 main storeys; CVU gives 263.1m/56 floors. The distinctive external branches and three service zones along the south elevation follow the actual completed north, bridge-height and street views. Exact brace end positions and the upper return setback are visual approximations; OSM parent footprint kept.',urls=['https://www.fosterandpartners.com/projects/salesforce-tower-at-sydney-place/','https://www.sydneyplace.com/workplace/workplace/','https://www.lendlease.com/siteassets/lendlease/shared/media-centre/media-releases/2022/221123_sydneys-tallest-office-tower-marks-official-completion.pdf']),
16:dict(cn='One Circular Quay住宅塔',architect='Kerry Hill Architects',struct='Narrow high-rise concrete residential tower with pale stone/metal and glazed facade, slim upper roof screen.',feature='独立狭长塔部、连续浅银水平与竖向框线、宽度较小的玻璃幕墙及屋面顶屏。',en='Slender independent residential tower with light facade grid, narrow mapped high tower part and inset rooftop screen.',notes='Parent way/544255597 and actual tower part way/544255599 provide separate podium and high slab. CVU 194m and 60 floors; OSM nominal 198m includes different measuring datum or technical element. Owner confirms completed residence in late 2026; February 2026 photo includes scaffolding and cranes which are temporary and omitted from completed model. Actual narrow tower proportions and pale façade verified from current professional photos.',urls=['https://www.onecircularquay.com/']),
30:dict(cn="O’Connell街1号",architect='Peddle Thorp & Walker (PTW)',struct='Postmodern office tower with pink-toned stone grid, stepped glazed circular dome and slender spire.',feature='浅红石材深窗塔身、连续圆形收分深玻璃屋顶穹顶与细尖顶，底部真实低裙房。',en='Pink stone framed office tower with glazed tapering spherical crown, ascending mapped rings and slim spire.',notes='The actual OSM shaft way/544464092 and crown sections ways/544465609–612 control the dome geometry; 166m CVU architectural top. City planning report specifically identifies rooftop dome, spire and blue nightlighting. Original frame and dome’s glazed ribs are fitted to mapped sections.',urls=['https://www.ptw.com.au/project/no-1-oconnell-street-refurbishment','https://meetings.cityofsydney.nsw.gov.au/documents/s85864/Attachment%20A1%20-%20Planning%20Proposal%20Justification%20Report.pdf#page=18']),
32:dict(cn='Gateway Plaza海港门户大厦',architect='Peddle Thorp & Walker',struct='Dark glass diamond-shaped high office shaft and two mapped retail podium wings, with narrow pale side strips and crown.',feature='不同独立菱形塔部平面、蓝绿深色连续玻璃、两侧细长暖灰石材竖面与低商业裙房。',en='Distinct glass diamond office shaft, full-height bronze-grey side returns and separate low retail podiums.',notes='Tower-part way/537514607 and podium subparts 1159883632, 1159883633 reproduce actual principal mass and distinct low podium areas. CVU 164m/46 floors, council record around 165m and office-level count 39 (different level convention). Building’s exterior dark glass and light edges verified by two directions of actual photos.',urls=['https://eplanning.cityofsydney.nsw.gov.au/Common/Integration/FileDownload.ashx?ext=PDF&filesize=777451&id=%21%219t9q7%2BKQipZlqnN6Je4TWHGwGYRKBZM1sDM0%2Bg%3D%3DThMHDaaU%2FQ%3D%3D&modified=2008-06-04T04%3A31%3A16Z']),
37:dict(cn='安永中心',architect='Francis-Jones Morehen Thorp (fjmt / FJC Studio)',struct='Curved office tower with bronze-colored timber and glass facade, expressed horizontal fins and inclined ground-level structural columns.',feature='真实圆角折面、琥珀色木质遮阳夹玻璃、深金属分层线及地面V形白柱。',en='Warm amber rounded double-lobed office tower with timber shade glazing, floor bands and inclined entrance supports.',notes='Exact irregular OSM floorplate way/537523565. Completed photo from Sydney Harbour Bridge confirms the golden facade and comparatively darker ribs, while ground views show exposed V supports. CVU 155m/38 floors; individual exterior modules and canopy detail inferred from photographs.',urls=['https://www.skyscrapercenter.com/building/the-ey-centre/13290']),
75:dict(cn='悉尼海港万豪酒店',architect='Original architect not independently confirmed; CVU project record',struct='Triangular hotel slab with pale solid facade and deep square windows; open triangular rooftop structural framework.',feature='真实狭长三角地块的浅色立面、深方窗、顶层开放三角钢桁架与设备。',en='Triangular pale hotel slab with individual recessed square windows, white triangular roof truss and service plant.',notes='Mapped main parent way/335687066 and low building-part outlines (way/841102553 and /841971461). CVU 130m/32 floors. Actual elevated exterior photo by Richard Braddish exposes triangular service roof frame and rooftop equipment, and confirms the three-sided hotel mass. Low attached forms remain within parent geometry.',urls=[]),
99:dict(cn='麦格理银行大楼',architect='Original architect unconfirmed; PTW documented later refurbishment',struct='Rectangular reinforced office tower with tall narrow beige external vertical fins in front of dark blue curtain glazing.',feature='20 Bond Street真实长方形塔身、整幅浅米竖肋和深色凹玻璃、清晰平顶。',en='Slab office tower with continuous pale full-height piers, dark glazing and flat roof.',notes='CVU 118m/30 floors matches 20 Bond Street Macquarie Bank. Actual photographs show white-beige projecting continuous fins and deep dark glazing. Original OSM way/85690882 gives exact rectangular plan. PTW refurbishment document identifies existing external work and frontage, not proof of original architect.',urls=['https://projectinnovations.com.au/Portfolio/PDS/Commercial%20-%2020%20Bond%20Street.pdf']),
111:dict(cn='悉尼四季酒店',architect='Michael Dysart & Partners',struct='Hotel tower with accurately mapped stepped sawtooth guestroom plan, brown stone piers and dark blue windows.',feature='独立锯齿形真实酒店塔部、棕色石柱和深蓝连续凹窗，顶部高度不一的竖向塔冠。',en='Distinct stepped-sawtooth hotel core with warm brown piers, dark blue recessed windows and uneven crown.',notes='Main podium way/477239070; tower building part way/538102315 gives the actual sawtooth perimeter. CVU 110m/30 floors; hotel operator documents 1982 completion and architect. The exact small crown-step sequence and glazing occupancy estimated from actual day and street photos.',urls=['https://press.fourseasons.com/sydney/hotel-facts/','https://www.architecture.org.au/news/1469-the-extraordinary-design-life-of-michael-dysart']),
116:dict(cn='Poly Centre保利中心',architect='Grimshaw Architects',struct='Tripartite office tower with 27-storey central glazed mass, east-facing service core and eleven-storey cantilevered western arched wing.',feature='真实连体旧地块轮廓、东侧实体服务核心、圆角西侧高玻璃塔与十一层悬挑拱肋。',en='Tripartite office tower with rounded glazing, east opaque service core and low cantilevered arch-lined wing.',notes='City planning explicitly combines the former 210–214 and 218–232 George Street plots, with site area 1434m² and west George frontage 50.62m, south Dalley frontage 33.13m; actual source ways/544269354 and /335697851 are therefore one rebuilt physical building and both replaced. CVU 106.7m/25 floors, architect describes 27-storey central tower and 11-storey cantilever; modular floor and arch spacing approximate. Separate volumes fitted to this actual merged footprint, no extra landmark count.',urls=['https://grimshaw.global/projects/workplace/210-george-street/','https://www.wsp.com/en-gb/projects/210-george-street','https://meetings.cityofsydney.nsw.gov.au/documents/s14206/Development%20Application%20210-214%20and%20218-232%20George%20Street%20Sydney.pdf#page=4']),
127:dict(cn='皇家交易所大楼',architect='Original architect not independently confirmed; CVU project record',struct='Regular light masonry/concrete office tower with alternating wide dark recessed glazed bays.',feature='56 Pitt Street实体办公塔：白灰石材格构、深凹横窗及平屋顶。',en='Light sandstone/concrete facade grid, dark recessed broad windows and flat commercial roof.',notes='CVU 101m, 28 floors, exact OSM way/335687878. Actual exterior photos show pale structural grid, strong horizontal bands and dark window rows. Historic Royal Exchange Assurance building at a different location/date is not used to model this modern 56 Pitt tower.',urls=['https://www.mmj.com.au/properties/level-10-16-56-pitt-street-sydney-nsw']),
136:dict(cn='Pitt街55号（已封顶在建）',architect='SHoP Architects and Woods Bagot',struct='Structurally topped-out twin articulated office volumes with terracotta shading facade and unfinished upper floor structures.',feature='已封顶真实办公塔，错层双体量，棕暖陶板与玻璃外墙，未完成顶部保留可见结构层。',en='Structurally topped-out office development with interlocking mass, terracotta exterior panels and partially unfinished upper zone.',notes='Mirvac announced September 2026 structural topping out, Nov 2026 publication, with completion in 2027. CVU provisional architectural height 238.1m and 56 floors; developer counts 55 storeys. Real Future Form construction photograph confirms structural volumes, installed partial cladding and tower core during construction. Approved design imagery only informs anticipated facade/upper silhouette. Exact exterior cladding progress at 2026-12-26 not independently re-surveyed; upper structural zone shown as indicative incomplete work, no occupied window lighting.',urls=['https://www.mirvac.com/about/news-and-media/2026/55-pitt-tops-out','https://www.shoparc.com/projects/55-pitt-street/','https://futureform.com.au/55-pitt-street-sydney-tower-formwork/']),
140:dict(cn='悉尼华尔道夫酒店（已封顶在建）',architect='Kengo Kuma & Associates / Crone Architects',struct='Structurally topped-out hotel with multiple mapped podium setbacks, glazed mosaic curtain wall and sandstone/green-wall elements.',feature='独立封顶酒店塔，逐层退台真实建筑部件、蓝银玻璃块面及未完成顶部结构。',en='Structurally topped-out hotel with mapped tiered setbacks and mosaic-like glazing; unfinished roof detailing.',notes='Topped out in February 2025, hotel scheduled 2027. CVU provisional 109.3m/29 floors; developer/press refers to 26 hotel storeys. Actual February 2026 open Commons panorama and Robert Bird Group construction photos verify the smaller hotel mass beside One Circular Quay and partial facade installation. 2025 site rooftop photograph documents unfinished works. Mapped part ways/1116329931–35 establish the actual stacked lower outline; structural panel placement at model top is indicative, no claim of precise current fit-out status. No occupied light patterns.',urls=['https://www.commercialrealestate.com.au/news/welcome-to-the-waldorf-forrests-luxury-hotel-rises-in-circular-quay-1355606/','https://larevuedeshotels.com/en/waldorf-astoria-sydney-hotel-opening-2027']),
}
# Additional visible details reconstructed from the individually reviewed
# project photographs. Panel dimensions and placements remain approximate.
refinement={
2:'The day and blue-hour CVU photographs show closely spaced dark glazing pressure caps, white narrow horizontal slab lines and divided window panels behind the structural brace. Three exposed jamb faces and horizontal pressure plates now give these members physical depth.',
16:'The actual completed narrow tower photographs show dense ivory horizontal bands and narrow pale upright window framing. Individual recessed jambs, slab-line pressure plates and joints across the mapped tower part are physically modeled.',
32:'CVU close exterior views show very fine dark glazing framing, panel subdivisions and rectangular dark mechanical glazing slots at two heights beside the pale side return. The actual physical jambs and horizontal plates are modeled with approximate widths and positions.',
75:'CVU views show repeated deep inset square window bays and a white triangular roof truss. The elevated project photograph also shows a white round service-deck radio dish and adjacent roof equipment. Individual recessed metal window surrounds, curved dish reflector, feed/support and roof truss are modeled; their exact dimensions are visual estimates.',
99:'The upward photographs of 20 Bond Street show a particularly fine vertical fin rhythm, plus narrow dark glass spandrels between contrasting pale continuous fins. Matching individual recessed mullions and substantial projecting pale vertical members reproduce that physical rhythm; spacing estimated from the photographs.',
111:'Close actual hotel photos show dark blue multisection windows in the stepped masonry bays, bronze-colored vertical piers and horizontal divisions. The physical three-dimensional glazing frames, upper/lower pressure plates and horizontal transoms are modeled inside the actual sawtooth outline.',
116:'Actual street and elevated views show continuous dark recessed glazing pressure caps on the rounded tower and white ribs around the lower cantilever. Individual physical glazing jambs and slab-level rails were added behind the separate arch structure.',
127:'The street and low-angle photographs show deep rectangular beige frames around wide, subdivided dark glazing. Separate inset window surrounds, side and center mullions and sill/head sections reproduce the photographed bays; exact spacing is approximate.',
140:'The 2026 construction photographs reveal installed irregular mosaic glazing groups and their real recessed seams on the lower hotel enclosure. The modeled relief consists of the observed pressure caps, panel-edge frames and existing stepped construction volumes; the open incomplete roof retains exposed members and no occupied lighting. Cladding completion in late 2026 is unverified.',
}

def commons(title,author,lic,view,obs):
    return dict(author=author,license=lic,url='https://commons.wikimedia.org/wiki/File:'+quote(title.replace(' ','_')),imageUrl='https://commons.wikimedia.org/wiki/Special:FilePath/'+quote(title.replace(' ','_')),observation=obs,cameraView=view,cameraHeightAGLM=None)
def professional(author,page,url,view,obs,kind='Reference-only; photographer rights retained; no image redistribution'):
    return dict(author=author,license=kind,url=page,imageUrl=url,observation=obs,cameraView=view,cameraHeightAGLM=None)
extras={
2:[commons('Salesforce Tower, Sydney, 2023, 02 (2).jpg','Chris Olszewski','CC BY-SA 4.0','2023-03-04 -33.859386,151.210036 heading156.98°, AGL unknown.','Complete blue shaft with distinctive repeated branching white exterior structural frames, slight crown return setback.'),commons('Salesforce Tower Sydney.jpg','JustARandomEditor123','CC BY-SA 4.0','2024-12-31 -33.86212,151.20772 near street plaza; actual AGL unknown.','Ground-level outer canopy, glass entrance and white structural branching frames.'),commons('AUS Sydney, Central Business District, Sydney Harbour Bridge, View 008.jpg','-wuppertaler','CC BY 4.0','Bridge elevated view; actual AGL not published.','The white giant braces fan out around the tall dark north façade, with an adjacent narrower lower roof return.')],
16:[commons('One Circular Quay & Waldorf Astoria, February 2026.jpg','Gage Skidmore','CC BY-SA 4.0','2026-02-01 Circular Quay harbor ground/elevated terrace perspective; exact AGL unknown.','Narrow pale residential tower and dark lower adjacent hotel identified separately. Temporary crane remains in this earlier photo.' )],
30:[commons('AUS Sydney, Central Business District, Bent Street 004.jpg','-wuppertaler','CC BY 4.0','Actual city street view, height unknown.','Warm stone shaft and characteristic dark glass dome/spire at right; left curved building is separate.')],
32:[commons('Gateway Plaza Tower Sydney.jpg','MDRX','CC BY-SA 4.0','Camera -33.859942,151.210675, actual AGL unknown.','Tall dark blue-green diamond glass slab with thin light edge and flat upper crown.')],
37:[commons('Sydney EY Centre building seen from Sydney Harbour Bridge.jpg','Ymblanter','CC BY-SA 4.0','2024-04-01 bridge elevated camera -33.856734,151.208130; height unmeasured.','Amber reflective rounded tower with continuous dark horizontal bands in its distinct completed form.')],
111:[commons('Four Seasons Hotel Sydney.jpg','JustARandomEditor123','CC BY-SA 4.0','2024-12-31 ground view -33.862380,151.207610 AGL unknown.','Actual brown stone vertical sawtooth piers and recessed blue window rows; stepped crown remains visible.')],
136:[professional('Future Form / project photograph','https://futureform.com.au/55-pitt-street-sydney-tower-formwork/',more['pitt-built'],'Elevated construction photograph, page published Dec 2026, actual shooting date and AGL unrecorded.','Real concrete structural slabs, exposed core formwork and fitted glass in adjacent sections. The exact upper completed cladding state cannot be inferred from this photo.'),professional('Mirvac project image','https://www.mirvac.com/about/news-and-media/2026/55-pitt-tops-out',more['pitt-off'],'Approved completion visualisation, not an as-built photograph.','Design establishes twin articulated tower forms and vertical facade shading, consulted only for anticipated finished form.')],
140:[commons('One Circular Quay & Waldorf Astoria, February 2026.jpg','Gage Skidmore','CC BY-SA 4.0','2026-02-01 Circular Quay perspective; exact AGL unknown.','Actual in-construction hotel is shorter dark glazed mass beside completed-height white residence.'),professional('Fiveight / project photograph','https://larevuedeshotels.com/en/waldorf-astoria-sydney-hotel-opening-2027',more['waldorf-roof'],'February 2025 structural topping ceremony roof, AGL unknown.','Real incomplete top slab with workers, construction protection and harbor context.')],
}
entries=[];scouted=[]
for row in rows:
    rank=row['rank'];slug=SLUGS[rank];uid=row['sourceIds'][0];oid=int(uid.split('/')[-1]);h=row['heightM'];n=row['referenceFloors'];info=details[rank]
    f=fmap[uid];prop=f['properties'];lon=prop['centroidLon'];lat=prop['centroidLat'];enu=LocalENU(lon,lat)
    replace=[oid]+([335697851] if rank==116 else [])
    gs=[sh.geometry.shape(fmap[f'way/{i}']['geometry']) for i in replace]
    ext=max(math.hypot(*enu.to_xz(x,y)) for g0 in gs for x,y in g0.exterior.coords)
    entry=dict(id=slug,name=info['cn'],nameEn=row['name'],category='tower',file=f'landmarks/{slug}.glb',lon=lon,lat=lat,baseAltM=round(dtm.sample(lon,lat),3),yawDeg=0,scale=1.,cutoutRadiusM=0,replacesOsmIds=replace,heightM=h,tallBuildingRank=rank,extentRadiusM=math.ceil(ext)+4,focusYawDeg=15,focusDistanceM=max(235,h*2.35),focusPitchDeg=11,description=info['feature'],descriptionEn=info['en'],author=AUTHOR,generator=GEN,license='CC-BY-4.0')
    if row['status']=='topped-out':entry['constructionStatus']='structurally-topped-out'
    if rank in (16,30,32,111):
        pid={16:544255599,30:544464092,32:537514607,111:538102315}[rank]
        c=part_shapes[f'way/{pid}'].centroid;entry['focusLon']=c.x;entry['focusLat']=c.y
    elif rank==116:
        c=sh.union_all(gs).centroid;entry['focusLon']=c.x;entry['focusLat']=c.y;entry['focusYawDeg']=-90
    # Across-harbour focus is on the broad distinctive side for Salesforce.
    if rank==2:entry.update(focusYawDeg=160,focusDistanceM=640,focusPitchDeg=12)
    entries.append(entry)
    photos=[]
    project=refs[str(rank)]
    for j,r in enumerate(project['photos'][:2]):
        # 55 Pitt image set consists of design renderings; Waldorf first image
        # is a design illustration and second actual site photograph.
        if rank==136 or (rank==140 and j==0):
            view='Published completed-design illustration; not a built photograph; actual camera height not applicable.'
            observation='Anticipated material and massing; used as secondary design evidence only.'
        elif rank==140:
            view='Actual construction-site exterior photo, AGL unknown.'
            observation='Observed partial glass cladding and independent smaller hotel tower beside One Circular Quay.'
        else:
            view='Actual professional architectural exterior photograph, date/AGL not recorded.';observation=info['feature']
        photos.append(professional(r['author']+' / CVU',project['page'],r['url'],view,observation))
    photos+=extras.get(rank,[])
    all_refs=[row['heightUrl']]+info['urls']+['https://www.openstreetmap.org/way/'+str(i) for i in replace]+['https://www.openstreetmap.org/'+v for v in row.get('osmPartIds',[])]
    audit=dict(officialName=row['name'],architect=info['architect'],architecturalHeightM=h,floors=n,structuralSystem=info['struct'],tallBuildingRank=rank,keyFeaturesVerified=[info['feature'],info['notes']],modelAssumptions=['Original deterministic exterior geometry fitted to complete OSM parent and tagged actual parts. Actual individual module spacing, rooftop equipment, frame thickness and ground frontage are visual estimates from the cited photographs.','Ground from government GA LiDAR 5m bare earth, approximate AHD71 datum. Each foundation is buried below the minimum available local grade.',info['notes']],referenceSources=all_refs,photoReferences=photos,nightLighting={'signature':'Warm individual office/residential glazing and building-specific geometric light patterns. Blue dome luminaires on 1 O’Connell Street follow city planning evidence. Topped-out buildings remain without occupied window lighting.','supportedModes':MODES,'emissiveMaterials':[] if rank in (136,140) else ['mat_glass_clear_structural','mat_led_accent_secondary']})
    if rank in refinement:
        audit['keyFeaturesVerified'].append(refinement[rank])
        audit['modelAssumptions'].append(refinement[rank])
    if rank==30:audit['nightLighting']['emissiveMaterials'].append('blue_dome_architectural_luminaire')
    if row['status']=='topped-out':audit['constructionStatus']='structurally-topped-out; facade/interior incomplete'
    put(REGION/'building'/f'{slug}.json',{'architecturalAudit':audit})
    scouted.extend({'landmarkId':slug,**p} for p in photos)

put(REGION/'landmarks/registry.json',{'schemaVersion':'theworld.landmarks/v1','regionId':REGION_ID,'landmarks':entries,'attribution':[attr[0],attr[-1]]})
put(REF/'footprint-inventory.json',read(RAW/'osm/inventory.json'))
put(REF/'tall-inventory.json',read(RAW/'osm/tall.json'))
put(REF/'scouted-references.json',{'regionId':REGION_ID,'discoveryMode':'visualReview','references':scouted})

styles=read(RAW/'osm/height-overrides.json')['overrides']
for cand in read(RAW/'osm/inventory.json')['candidates']:
    t=cand['tags'];key=cand['uid'].split('/')[-1];building=t.get('building','yes')
    if building in ('hotel','apartments','residential'):typ='residential_balcony_tower';mat='mat_facade_residential_modern'
    elif building in ('industrial','warehouse','parking','service'):typ='industrial_depot';mat='mat_facade_industrial_metal'
    elif building in ('commercial','retail'):typ='commercial_mall';mat='mat_facade_office_stone'
    elif building in ('church','government','civic','museum') or 'heritage' in t:typ='academic_campus';mat='mat_facade_brick_academic'
    elif 'glass' in t.get('building:material','') or building=='office':typ='modern_curtain_tower';mat='mat_glass_curtain_sky'
    else:typ='modern_curtain_tower';mat='mat_facade_office_stone'
    styles.setdefault(key,{}).update(reference='Circular Quay street architecture and OSM building use',archetype=typ,facadeMaterial=mat,roofShape='flat',roofMaterial='mat_concrete_architectural')
for r in rows:
    key=r['sourceIds'][0].split('/')[-1];style=styles[key]
    mat='mat_facade_office_stone' if r['rank'] in (30,75,99,111,127) else 'mat_glass_curtain_sky'
    style.update(heightM=r['heightM'],heightSource=r['heightUrl'],reference=r['heightUrl'],archetype='modern_curtain_tower',facadeMaterial=mat)
styles['335697851'].update(heightM=43.5,heightSource='Published 11-storey Poly Centre lower cantilevered wing (approximate height)',reference='https://grimshaw.global/projects/workplace/210-george-street/')
put(REF/'style-overrides.json',{'overrides':styles})
print(len(entries),'independent tower entries',len(scouted),'photo/design evidence records; 10 completed and 2 topped out.')
