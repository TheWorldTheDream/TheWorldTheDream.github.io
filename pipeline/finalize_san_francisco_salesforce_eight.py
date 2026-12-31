#!/usr/bin/env python3
"""Create the per-building source audit and registry entries for eight Transbay towers."""
import json,math,hashlib,argparse
from pathlib import Path
from urllib.parse import quote
import numpy as np
from build_region import RasterGrid,LocalENU
from build_san_francisco_salesforce_eight import BUILDINGS,ATTACH,main_shapes,REGION,BASE

AUTHOR='TheWorld contributors (Codex)'
GENERATOR='pipeline/build_san_francisco_salesforce_eight.py'
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--refined-only',action='store_true',help='Update only six revised dossiers and their photo citations')
args=parser.parse_args()
records=main_shapes()
dtm=RasterGrid(json.loads((BASE/'raster/ground.json').read_text()))
ref=json.loads((BASE/'eight-photos/refs.json').read_text())
items={
72963089:dict(cn='千禧大厦',architect='Handel Architects / DeSimone',struct='Cast-in-place concrete residential tower with faceted glass curtain wall.',feature='圆角切面之外的多折角玻璃体量、细银色水平和垂直幕墙构件、斜向晶体冠部。',en='Faceted blue-glazed residential skyscraper with chamfered corners and an angled glass crown.',detail='The 58-storey tower uses the original re-entrant exterior footprint; the crown rises obliquely above a recessed plant roof. USGS lidar P99.5 195.6m, maximum 197.0m relative to ground supports 196.6m height. The separate 44m Millennium Lofts parent remains background.',extra=['https://american-architects.com/en/projects/view/millennium-tower','https://www.sf.gov/sites/default/files/2021-11/MillenniumTowerSafetyReviewReport.pdf'],open=('Salesforce and Millennium towers, San Francisco 2023-07-18.jpg','The wub','CC BY-SA 4.0','2023-07-18 park view 37.790288,-122.395859; camera AGL unknown.')),
611390934:dict(cn='Transbay公园塔楼',architect='Goettsch Partners and Stevens + Associates',struct='Glass curtain wall on articulated stepped high-rise office mass, sky decks within the upper volume.',feature='真实三级建筑体量、上段一侧由多层开敞露台切入，较低退台与玻璃围护。',en='Three independently mapped floorplate tiers and open sky terraces recessed into the upper glass tower.',detail='Mapped building parts ways/693630045,693630047,693630048 define 43, 11 and 27 storeys. The developer reports 14 sky decks total. Six prominent double-height exposed terraces seen in the exterior photos are modelled, together with the actual lower setbacks; unobserved smaller terraces and interior layout are simplified. Lidar P99.5 184.1m and 188.3m maximum include roof equipment; published architectural height 184.5m.',extra=['https://www.tjbc.com/project/park-tower-at-transbay/','https://www.clarkconstruction.com/our-work/projects/park-tower-transbay'],open=('Park Tower at Transbay from ground.jpg','Dead.rabbit','CC BY-SA 4.0','April 2021 ground perspective 37.790439,-122.395156 heading130.34°; actual AGL unrecorded.')),
79377216:dict(cn='摩根大通大楼',architect='César Pelli & Associates',struct='Rectilinear steel office skyscraper with dark glass and exposed dark metal curtain-wall grid.',feature='墨灰玻璃幕墙、深色水平框与连续竖向细肋，整齐平顶和沿街基座。',en='Dark glazed office block with closely spaced horizontal bands, projecting metal mullions and flat roof.',detail='The 31-storey published count differs from the OSM 30 floor tag. The actual footprint, observed dark steel grid and recessed glazing establish facade articulation; rooftop apparatus is estimated. Lidar P99.5 128.9m and maximum 133.2m support the published 128m architectural roofline.',extra=[],open=('JPMorgan Chase Building from Salesforce Park.jpg','Dead.rabbit','CC BY-SA 4.0','2021-04-04 roof park 37.787900,-122.398383 heading286°; actual AGL not measured.')),
127460048:dict(cn='Mission街535号',architect='HOK',struct='Slender steel-framed office tower with four-sided structural silicone glazing and tapered faceted corners.',feature='通高蓝灰玻璃、细窄金属接缝、折面转角与斜向屋顶收口。',en='Slender blue structural glass prism with tapered corner planes and two slight sculptural crown facets.',detail='CVU counts 26 floors and 115.4m, while the city project packet says 27 storeys. Lidar P99.5 114.8 and maximum 115.3 supports height. The mapped ground plan and the tapered corner planes inform the envelope; individual facade modules and roof plant layout estimated.',extra=['https://www.hok.com/projects/view/535-mission-street/','https://commissions.sfplanning.org/cpcpackets/535%20Mission%20-%20Info%20Item%20-%20Public%20Art.pdf'],open=('535 Mission Street from Salesforce Park.jpg','Dead.rabbit','CC BY-SA 4.0','2021-04-04 roof park 37.788431,-122.398025 heading267.83°; AGL unrecorded.')),
80296717:dict(cn='Second街222号',architect='Thomas Phifer and Partners / Gensler',struct='Shingled glazed facade around three offset rectilinear office volumes.',feature='三段叠置的偏心几何体、宽裙层、上部明显退台，玻璃有细微方向变化。',en='Three offset glass masses with a broad lower block, wide intermediate setback and narrower upper volume.',detail='The aerial photograph confirms the broad intermediate terrace. Lidar section measurements in the street grid show upper mass U approx −18 to +17m, V approx −23 to +12m, relative to centroid; this informs the actual outline clipping above 69m. P99.5 114.1m, max 116.9m relative to grade include plant. Published height 112.8 and 26 floors.',extra=['https://www.heintges.com/featured-projects/222-second-street','https://commissions.sfplanning.org/cpcpackets/222%202nd%20Street.pdf'],open=('222 Second Street from Salesforce Tower.jpg','Mx. Granger','CC0 1.0','2025-08-04 tower-level camera 37.789661,-122.396894, file camera heading81°; exact floor/AGL unknown.')),
192883913:dict(cn='Fremont街199号',architect='Kaplan McLaughlin Diaz',struct='Stepped stone-clad tower with repetitive vertical piers and recessed glass window bays.',feature='浅灰石材竖向窗列、水平楼板带与不同层次的退台冠部，顶层细长柱式框。',en='Pale masonry-clad office tower with recessed dark bays, genuine stepped roofline and slim crown frames.',detail='CVU 111.3m & 27 storeys. Original irregular footprint, lidar p99.5 110.9m, and sectional contraction along V above 80m verify the stepped upper shape. Exact piers spacing, penthouse internals and individual ornamental details inferred visually.',extra=[]),
80296740:dict(cn='Second街101号',architect='Skidmore, Owings & Merrill',struct='Multiple offset tower wings combining stone panel masonry and transparent green-blue curtain wall; four-storey glass atrium.',feature='真实错层塔楼、浅暖色石材侧翼、绿色玻璃外立面和四层通高玻璃公共中庭。',en='Stepped stone-and-glass office volumes and a distinct four-storey glass atrium at the street corner.',detail='This one named building is mapped across ways/80296740,80296709,80296716,80296724. The two adjoining 99m volumes remain at approximately 99m; despite OSM height 99m on the entrance atrium, lidar P99.5 20.3m confirms that portion is only about 20m, consistent with the Hines four-storey atrium. Main tower lidar upper return about 111.5m includes roof elements; CVU 108m architectural top. The three associated footprints are merged and cut out once without extra landmark density credit.',extra=['https://www.hines.com/properties/101-second-street-san-francisco'],open=('101 Second Street from Salesforce Park.jpg','Dead.rabbit','CC BY-SA 4.0','2021-04-04 park 37.787978,-122.398322 heading225.34°; actual AGL unrecorded.')),
256065251:dict(cn='Beale街50号',architect='Skidmore, Owings & Merrill',struct='1967 modernist steel-frame rectilinear slab, bronzed anodized aluminum mullions and tinted glazing.',feature='青铜色真实竖向金属窗框、深灰棕玻璃、连续平顶及规则长方形塔身。',en='Rectilinear 1967 office slab with bronze anodized mullions, tinted windows and flat roof.',detail='The 2007 city DPR resource record identifies bronze anodized aluminium curtain wall with solar bronze windows, flat roof and 24 levels. CVU uses 23 above-ground floors, 100m architectural top. Lidar elevated returns P99.5 107.1m and anomalous 141m indicate adjacent/roof technical points; the published height is used. The street-level photograph in the municipal inventory verifies the bronzed exterior.',extra=['https://sfplanninggis.org/docs/DPRForms/3710018.pdf','https://commissions.sfplanning.org/cpcpackets/2019-005402CUA.pdf#page=29']),
}
# The geometry revision can update its six audits without resetting the source
# dossiers and registry of the existing Millennium and 101 Second assets.
DETAIL={
    611390934:(
        'Goettsch Partners / Solomon Cordwell Buenz',
        'Mapped ways 693630045, 693630047 and 693630048 identify three tiers of 43, 11 and 27 levels. The architectural design uses fins on a three-floor cadence. Photographs from opposite streets show two separate stacks of open terraces, a sharply inclined upper screen and a recessed entrance.',
        'Three-metre bins of USGS 3DEP Class 1 high returns extend the upper plate to roughly U −15 to +17 and V −17 to +26 m. This is wider than the 43-storey OSM part. The high side reaches roughly 179–183 m and the lower side around 174–177 m. The model retains 184.5 m overall. Of 14 reported sky decks, five lower and six upper corner recesses are represented, plus two planted tier transitions. Exact deck boundaries and remaining amenities are uncertain.',
        ['https://www.gpchicago.com/architecture/park-tower-transbay/','https://sfyimby.com/2021/10/number-12-park-tower-at-transbay-250-howard-street-soma-san-francisco.html','https://www.pmainc.com/project/park-tower-at-transbay/']),
    79377216:(
        None,
        'Nathaniel Lindsey’s close-up shows separate horizontal blades passing in front of the projecting dark uprights. Thin vertical glazing bars subdivide each large bay. The upper grid extends past the flat roof as an open screen.',
        'The 3DEP outside deck reads near 124 m. Returns around 126–129 m suggest an elongated service block with a higher segment towards Mission Street. Access and grille locations are approximate. The architectural top remains 128 m.',
        ['https://www.hines.com/properties/jpmorgan-chase-building-san-francisco']),
    127460048:(
        None,
        'The HOK design and Tim Griffith photographs show gradually widening corner facets and side wings above the recessed central cornice. The glass units have fine, sloping corner seams.',
        'A ruled eight-sided upper envelope is fitted to the OSM street footprint, retaining the low service projections. The corner cuts increase from about 1 to 6.4 m. The precise taper and 1.7 m cornice drop are estimates. USGS returns over most of the roof are around 110–112 m, with a narrow service strip at about 114 m.',
        ['https://architizer.com/projects/535-mission-street/']),
    80296717:(
        None,
        'Heintges describes overlapping floor-height glass panels that reverse direction at each change in volume. The model uses individual canted units with tapered metal edge caps, shadow boxes and partial horizontal transoms. The Salesforce Tower photo shows the broad intermediate terrace.',
        'The 3DEP 3 m bins include roof returns around 107–112 m, with higher machinery towards the centre. Condenser and grille positions are estimated. The panel offset of about 15 cm is estimated from visual scale.',
        ['https://www.turnerconstruction.com/projects/222-2nd-street']),
    192883913:(
        None,
        'The corner photograph shows two-storey stone surrounds, slim internal transoms and dark inset glass. The front has five groups of green-grey louvres between stepped stone uprights.',
        'The estimated crown sections use the central ridge in 3DEP returns at roughly 107–109 m above the flanking shoulders around 104–106 m. Louver counts and ornamental details are approximate.',
        []),
    256065251:(
        None,
        'The city record and Terri Meyer Boake view show a repeated fine bronze rib in front of dark solar-control glass. Projecting anodized mullions and recessed apron glazing are separate surfaces.',
        'The 3DEP Class 1 medians in 3 m cells cluster at 90–92 m along the perimeter and 97–100 m in the centre. The central enclosure is estimated at 21.3 by 54.45 m and the main roof is set at 91.12 m. The architectural height of 100 m includes the raised centre.',
        []),
}
def annotate(oid,a):
    architect,detail,method,links=DETAIL[oid]
    if architect:a['architect']=architect
    if oid==611390934:
        a['keyFeaturesVerified'][1]=detail
    else:
        a['keyFeaturesVerified'].append(detail)
    a['modelAssumptions'].extend([
        method,
        'Local axes U and V run northeast and southeast from the mapped centroid. Lidar values are indicative heights above the sampled USGS ground at that point. Grilles, fans, portal hardware and lighting were inferred. They are not surveyed mechanical installations.'
    ])
    a['referenceSources'].extend(links)
    for i,p in enumerate(a['photoReferences']):
        path=BASE/'eight-photos'/f'{oid}-{i}.jpg'
        if p.get('imageUrl') and path.is_file():
            p['imageSha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    if oid==611390934:
        for tail,text,digest in [
            ('image-by-Andrew-Campbell-Nelson-777x518',
             'Upper corner terraces form a second stack beyond the shoulder of the main tower.',
             'ddb41766231509ebab47e337bdb1c69cac300d14cda7b8076bdb69f3675fab55'),
            ('base-view-image-by-Andrew-Campbell-Nelson',
             'The lower stack is carved into the opposite corner above the podium. Exposed slabs and thin glass guardrails project from the glazed returns.',
             'f81fa9903ab5189176e28f7e4a7dfd6dcb52c9bbafe6d940e88614143d8d613c')]:
            a['photoReferences'].append(dict(author='Andrew Campbell Nelson / SF YIMBY',
                license='Reference only. Photographer retains rights. Image not redistributed.',
                url=links[1],imageUrl='https://sfyimby.com/wp-content/uploads/2021/10/250-Howard-Street-'+tail+'.jpg',
                imageSha256=digest,observation=text,cameraView='Street view. Height unknown.',cameraHeightAGLM=None))


entries=[]; reviewed=[]
for oid,(slug,h,n) in BUILDINGS.items():
    info=items[oid];d,geo=records[oid];r=ref[str(oid)];t=r['info'];lon=d['x'];lat=d['y']
    base=round(dtm.sample(lon,lat),3);enu=LocalENU(lon,lat)
    ids=[oid]+(ATTACH if oid==80296740 else [])
    rad=max(math.hypot(*enu.to_xz(x,y)) for i in ids for x,y in records[i][1].exterior.coords)
    rec=dict(id=slug,name=info['cn'],nameEn=t['name'],category='tower',file=f'landmarks/{slug}.glb',lon=lon,lat=lat,baseAltM=base,yawDeg=0,scale=1.,cutoutRadiusM=0,replacesOsmIds=ids,heightM=h,tallBuildingRank=t['rank'],extentRadiusM=math.ceil(rad)+3,focusYawDeg=125,focusDistanceM=round(max(230,h*2.3)),focusPitchDeg=10,description=info['feature'],descriptionEn=info['en'],author=AUTHOR,generator=GENERATOR,license='CC-BY-4.0')
    if oid in DETAIL:
        # Select open sight lines along streets and plazas rather than exposing
        # the back of a neighbouring tower in the centre of the viewer.
        az,pitch={8:(62,22),47:(-72,22),67:(20,23),72:(-155,23),74:(3,38),100:(-168,26)}[t['rank']]
        rec.update(focusYawDeg=az,focusPitchDeg=pitch,focusDistanceM=round(h*1.83))
    entries.append(rec)
    photos=[]
    for k,p in enumerate(r['photos'][:3 if oid in DETAIL else 2]):
        if not (BASE/f'eight-photos/{oid}-{k}.jpg').exists():continue
        obs=info['feature']
        a=dict(author=p['author']+' / CVU',license='Reference-only; photographer rights retained, no image redistribution',url=r['page'],imageUrl=p['url'],observation=obs,cameraView='Professional exterior view; actual time and height AGL unrecorded.',cameraHeightAGLM=None)
        photos.append(a)
    if info.get('open'):
        name,author,lic,view=info['open'];page='https://commons.wikimedia.org/wiki/File:'+quote(name.replace(' ','_'))
        photos.append(dict(author=author,license=lic,url=page,observation=info['feature'],cameraView=view,cameraHeightAGLM=None))
    if oid==192883913 and (BASE/'eight-photos/open-192883913.jpg').exists():
        photos.append(dict(author='Dead.rabbit',license='CC BY-SA 4.0',url='https://commons.wikimedia.org/wiki/File:199_Fremont_Street.jpg',observation=info['feature'],cameraView='2021-05-09 37.789647,-122.394906 heading352.77° ground perspective, AGL unknown.',cameraHeightAGLM=None))
    if oid==256065251:
        photos.append(dict(author='Tim Kelley, Kelley & VerPlanck / City and County of San Francisco',license='Reference-only public municipal record; photograph rights retained',url='https://sfplanninggis.org/docs/DPRForms/3710018.pdf',observation='2007 primary-record photograph shows the original continuous bronze metal mullions and bronze glass with repetitive facade bays.',cameraView='2007-09-18 westward ground perspective, actual AGL unrecorded.',cameraHeightAGLM=None))
    a=dict(officialName=t['name'],architect=info['architect'],architecturalHeightM=h,floors=n,structuralSystem=info['struct'],tallBuildingRank=t['rank'],
      keyFeaturesVerified=[f'CVU architectural height {h} m, {n} floors; OSM mapped footprint way/{oid}.',info['detail'],info['feature']],
      modelAssumptions=['Deterministic original geometry from complete real-world footprints. Lidar uses unclassified Class 1 returns from EPT; adjacent elements can influence upper percentiles. Estimated visible relief and roof detail follow the independently reviewed photos. Foundation buried into actual 1m USGS NAVD88 ground; individual facade occupancy and night lighting pattern approximated.'],
      referenceSources=[r['page']]+['https://www.openstreetmap.org/way/'+str(i) for i in ids]+info['extra']+['https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json'],
      photoReferences=photos,nightLighting=dict(signature='Individual warm interior window light subsets and architectural envelope lights; approximate original patterns.',supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_glass_clear_structural','mat_led_accent_secondary']))
    if oid in DETAIL:annotate(oid,a)
    audit_file=REGION/'building'/f'{slug}.json'
    if not args.refined_only or oid in DETAIL:
        dossier=json.loads(audit_file.read_text()) if audit_file.exists() else {}
        dossier['architecturalAudit']=a
        put(audit_file,dossier)
    reviewed.extend(photos)
if args.refined_only:
    reg_path=REGION/'landmarks/registry.json'
    reg=json.loads(reg_path.read_text())
    views={x['id']:x for x in entries if x['replacesOsmIds'][0] in DETAIL}
    refs=[]
    for lm in reg['landmarks']:
        slug=lm['id']
        if slug in views:
            for field in ('focusYawDeg','focusPitchDeg','focusDistanceM'):
                lm[field]=views[slug][field]
        dossier=json.loads((REGION/'building'/f'{slug}.json').read_text())
        for ref in dossier['architecturalAudit'].get('photoReferences',[]):
            refs.append({'landmarkId':slug,**ref})
    put(reg_path,reg)
    put(REGION/'building/references/scouted-references.json',
        {'regionId':reg['regionId'],'discoveryMode':'visualReview','references':refs})
put(BASE/'eight-entries.json',{'landmarks':entries})
put(REGION/'building/references/eight-reviewed.json',{'regionId':str(REGION.relative_to(REGION.parents[4])),'references':reviewed})
