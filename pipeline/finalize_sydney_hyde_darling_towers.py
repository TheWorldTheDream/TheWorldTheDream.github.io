#!/usr/bin/env python3
"""Source-backed metadata for the eight verified Hyde/Darling towers."""
import json
import math
import shapely as sh

from build_region import LocalENU, RasterGrid
from build_sydney_hyde_darling_towers import SYDNEY, RAW, REGIONS, SLUGS, sources

AUTHOR='TheWorld contributors (Codex)'
GEN='pipeline/build_sydney_hyde_darling_towers.py'
MODES=['daily','asian_games','golden_gala','cyber_pulse']
LICENSE='TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)'

def read(p):return json.loads(p.read_text())
def put(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')

FACADE_REVIEW={
    86: 'One30 has pale projecting fretwork with irregularly spaced crossbars in front of finer dark glazing frames.',
    94: 'The Hyde has a dark balcony grille above a street facade with pale full-height blades and contrasting short light panels.',
    97: 'The crown openings contain recessed louvres. Paired pale sill edges and dark infill alternate below them.',
    130: 'Pale vertical piers frame inclined brown spandrels, dark recessed panes and a wider intermediate service band.',
    62: 'The residential terraces have light slab edges, inset glazed doors, end screens and glass balustrades. White roof frames cap the lower wings.',
    67: 'The close completed facade view shows pale projecting balcony returns with glass guards. Narrow dark slots border the yellow accent.'
}


def record_facade_review(audit):
    rank=audit['tallBuildingRank']
    if rank in FACADE_REVIEW and FACADE_REVIEW[rank] not in audit['keyFeaturesVerified']:
        audit['keyFeaturesVerified'].append(FACADE_REVIEW[rank])
        audit['modelAssumptions'].append(
            'Frame and railing sections, entry canopy position and servicing details are inferred. '
            'The photographs establish the exterior pattern but do not give construction dimensions or equipment layouts.')


DETAILS={
86:dict(cn='海德公园130号',architect='Bates Smart',struct='Stepped high-rise residential frame, pale projecting fret facade and recessed glazing',feature='实际独立高低建筑部件，北面浅灰矩形格框、玻璃和逐层退台。',en='Stepped residential shaft with strong pale geometric fret and deep glazed bays.',notes='Architect identifies six stacked volumes of varying depth and the legislated solar plane. Developer confirms 38 levels. Actual two tower parts plus 15-level parent control the lower shoulders, upper intermediate setbacks and fret spacing estimated from actual photographs.',urls=['https://www.batessmart.com/projects/one30-hyde-park','https://www.built.com.au/projects/one30-hyde/']),
94:dict(cn='海德住宅大厦',architect='WOHA and KannFinch',struct='Slender residential concrete-framed tower with modulating laminated facade strip and external bris-soleil',feature='深色玻璃高塔、连续外置遮阳竖肋、玻璃阳台和局部绿化。实拍夜景呈整层暖光。',en='Dark glazed residential slab, layered sunshades and slender vertical fins with balcony relief.',notes='Actual professional dusk and night photos establish warm lit glazing between a dark outer frame. Designer and contractor describe modulating laminated façade, outward shading and exterior plantings. CVU 34 floors, contractor 35 storeys; model uses CVU convention. Planting position approximate.',urls=['https://kilargo.com.au/projects/post-0','https://sja.com.au/case_study/2750/','https://rw-media.s3.amazonaws.com/residential-offices/wp-content/blogs.dir/729/files/2014/02/The-Hyde-version-22.pdf']),
97:dict(cn='利物浦街175号',architect='Original architect unconfirmed; CVU and building-owner record',struct='Twin-offset framed commercial office slab with pale concrete grid, deep windows and tall mechanical roof enclosures',feature='两个实景错层办公体，连续浅灰横带、深色窗行及顶部呈长方形凹槽的高设备层。',en='Twin offset office forms with repetitive horizontal cream bands and distinctive tall crown openings.',notes='Actual photographed twin masses and roof-height difference fitted to the offset OSM plan. Owner documents 30 occupied upper office levels plus retail; CVU counts 33 including other levels. The crown louvers and frame positioning from photographs.',urls=['https://www.175liverpoolstreet.com.au/the-building']),
122:dict(cn='康诺特中心',architect='Original architect not independently confirmed; CVU record',struct='Residential high-rise with recessed glass and continuous projecting rounded ivory concrete balcony slabs',feature='真实不规则长条平面、左右圆弧形阳台与中部错位弧线、连续浅色楼板及深色窗。',en='Wide residential block with continuous ivory balcony ribbons, rounded end bays and central stepped balcony outlines.',notes='Actual OSM polygon captures the irregular rounded corners and staggered central terrace outline. Actual CVU ground photos establish cream bands and distinct glazed recesses. Exact balcony dimensions and rooftop equipment are visual estimates.',urls=[]),
130:dict(cn='牛津街1号',architect='Original architect not independently confirmed; CVU record',struct='Large commercial corner tower with projecting pale masonry piers and wide recessed horizontal dark windows',feature='实际街角多边形、暖灰棕楼层梁与浅色纵向柱、深色连续凹入窗和收分平顶。',en='Irregular commercial corner slab with broad dark recessed bays, brown spandrels and pale vertical piers.',notes='Actual street photograph by Jagonal establishes pale vertical concrete frame and deep dark horizontal window bays. Frozen OSM plan records irregular corner footprint. Upper shaft inset is estimated from exterior image. CVU 27 floors vs OSM parent levels 23; architectural height 100m.',urls=[]),
29:dict(cn='The Peak住宅塔与Market City',architect='Crone & Associates',struct='High-rise residential tower with cream stone articulated stepped crown, turquoise balconies, central roof lantern and tall spire; attached Market City podium',feature='真实大型市场裙房、建筑部件确定的四段收分塔身、暖色石材与蓝绿阳台、塔冠玻璃亭及细尖杆。',en='Market City podium and cream high-rise shaft with turquoise balcony strips, mapped tiered roof and small crown lantern/spire.',notes='Council/NSW documents and owner confirm the multi-storey retail Market City/Paddy’s Market podium and residential tower above. Actual 46-storey CVU record and five nested mapped parts establish roof geometry. The sixth-floor leisure podium is represented with indicative planted areas; exact recreational fixtures are not measured.',urls=['https://www.kentng.com.au/thepeak','https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-5878%2120190227T051327.949+GMT#page=22','https://www.apartments.com.au/buildings/the-peak-apartments-2-quay-street-haymarket-nsw-2000']),
62:dict(cn='Darling Square北塔',architect='Tzannes',struct='Three residential wings plus a masonry apartment-wrapped parking podium with roof gardens; principal tall tower has pale balcony ribs',feature='真正四块建筑部件：百米住宅塔、60m中层及低层翼楼，18m共用裙房与屋顶花园。白色阳台边梁和深窗。',en='Distinct tall white balcony-framed shaft, intermediate and low mapped wings, masonry podium and shared landscaped roof.',notes='Tzannes confirms completed 2019 mixed-use garden-podium and balcony shielding. Actual CVU elevated photo (camera AGL unknown) shows white high shaft, subordinate forms and nearby Exchange library (separate footprint). OSM min_height 18 and subsidiary 60/30m heights used; CVU 134.96m for main tower supersedes OSM 120m. Podium garden layout approximate.',urls=['https://tzannes.com.au/projects/darling-square-north/','https://www.darlingsq.com/discover/darling-square-residences/']),
67:dict(cn='Darling One住宅塔',architect='Denton Corker Marshall',struct='Three different-height concrete residential towers connected to a common five-storey podium, gray projecting balconies and a high white/yellow facade stripe',feature='独立百米塔与St Leon、Wirth House共裙房，白银阳台、深玻璃、明黄色竖向带和棕色低层构件。',en='Distinct white and yellow striped 40-storey tower, dark St Leon wing and low Wirth House on five-storey podium.',notes='DCM documents 40/25/8-storey towers and common landscaped podium. RBG confirms built three towers plus 5-storey podium. Actual DCM elevated and street photographs identify the tall tower’s yellow accent, white fins and different dark middle tower, with the finished podium. The exact placement of interior planters is an exterior approximation. CVU architectural height 132.45m and 40 floors, OSM 36 levels excludes some levels.',urls=['https://dentoncorkermarshall.com/projects/darling-square-stage-one-2/','https://www.robertbird.com/rbg-projects/darling-square/','https://www.darlingsq.com/discover/darling-square-residences/','https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-6011-MOD-2%2120190228T020751.073+GMT#page=12']),
}

REGION_INFO={
'hyde-park-south':('悉尼市 · 海德公园南','Sydney, New South Wales — Hyde Park South','海德公园南、Liverpool Street与Oxford Street真实地形及五栋百米实景塔楼。'),
'darling-square-haymarket':('悉尼市 · Darling Square与干草市场','Sydney, New South Wales — Darling Square · Haymarket','Darling Square新住宅与Haymarket市场的混合街区，三座真实百米塔楼及连接裙房。'),
}
LOOKS={
'hyde-park-south':{'overview':dict(name='海德公园北侧眺望南缘塔群',lon=151.21125,lat=-33.87335,altM=185,headingDeg=180,pitchDeg=-10,distanceM=530),
'drone':('海德公园南缘',(151.2096,-33.8757),(151.2126,-33.8757),85,-5),
'drive':('Liverpool Street',(151.20960,-33.876871),(151.21169,-33.876904),None,3),
'walk':('Elizabeth Street',(151.20962,-33.87557),(151.20952,-33.87635),None,4)},
'darling-square-haymarket':{'overview':dict(name='Darling Square北侧俯览住宅塔群',lon=151.2021,lat=-33.8752,altM=230,headingDeg=182,pitchDeg=-13,distanceM=530),
'drone':('Darling Drive低空观察',(151.20100,-33.87880),(151.20168,-33.88045),81,-5),
'drive':('Darling Drive',(151.2010636,-33.8791208),(151.2016511,-33.8803941),None,3),
'walk':('Quay Street',(151.2025513,-33.8799457),(151.2028331,-33.8807653),None,4)},
}
REF_PHOTOS=read(RAW/'hyde-darling-photos/refs.json')
DCM=read(RAW/'hyde-darling-photos/dcm-urls.json')
COMMONS=read(RAW/'hyde-darling-photos/commons.json')

def photo(page,img,author,view,obs,license='Reference-only; photographer rights retained; no image redistribution'):
    return dict(url=page,imageUrl=img,author=author,license=license,cameraView=view,cameraHeightAGLM=None,observation=obs)

def build(district):
    region=SYDNEY/district;raw_dir=RAW/district;ref=region/'building/references'
    info=REGION_INFO[district];rid=str(region.relative_to(SYDNEY.parents[3]))
    sources_attribution=read(raw_dir/'osm/attribution.json');raster=read(RAW/'planning/raster-summary.json')
    dtm=RasterGrid(read(raw_dir/'raster/ground.json'));w,s,e,n=dtm.bounds
    attr=[]
    for it in sources_attribution['sources']:
        o={k:v for k,v in it.items() if k not in ('ranges','queries','groups')}
        o['notes']=f"Frozen zone archive SHA-256 {sources_attribution['sha256']}; exact inventory in building/references."
        attr.append(o)
    attr+=raster['sourceCredits']
    attr.append({'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/','notes':'Original exterior geometry and lighting. Photo references viewed for architectural facts only.'})
    def route(name,a,b,alt,pitch):
        x=(b[0]-a[0])*math.cos(math.radians(a[1]));y=b[1]-a[1]
        q,r=(dtm.sample(*a)+.4,dtm.sample(*b)+.4) if alt is None else (alt,alt)
        return dict(name=name,lon=a[0],lat=a[1],altM=round(q,3),headingDeg=round(math.degrees(math.atan2(x,y))%360,2),pitchDeg=pitch,endLon=b[0],endLat=b[1],endAltM=round(r,3))
    look=LOOKS[district]
    sp={k:(v if k=='overview' else route(*v)) for k,v in look.items()}
    m={'schemaVersion':'theworld.region/v1','id':rid,'adcode':'17200','name':info[0],'nameEn':info[1],'description':info[2],
       'coordinateSystem':raster['coordinateSystem'],'origin':{'lon':round((w+e)*.5,7),'lat':round((s+n)*.5,7),'altM':0},
       'bounds':dtm.bounds,'license':LICENSE,'attribution':attr,'waterLevelM':.03,'minimumBuildingAreaM2':.1,
       'cbdBoxes':[dtm.bounds],'scenicBoxes':[],'lighting':{'glassGain':.22,'facadeGain':.66,'roadGain':.22},'spawnPoints':sp}
    put(region/'manifest.json',m)
    rows,fmap,parts=sources(district)
    part_shapes={p['properties']['uid']:sh.geometry.shape(p['geometry']) for p in parts}
    entries=[];scouted=[]
    for r in rows:
        rank=r['rank'];slug=SLUGS[rank];uid=r['sourceIds'][0];oid=int(uid.split('/')[-1]);h=r['heightM'];n=r['referenceFloors'];d=DETAILS[rank]
        f=fmap[uid];p=f['properties'];lon=p['centroidLon'];lat=p['centroidLat'];enu=LocalENU(lon,lat)
        g=sh.geometry.shape(f['geometry']);ext=max(math.hypot(*enu.to_xz(x,y)) for x,y in g.exterior.coords)
        entry=dict(id=slug,name=d['cn'],nameEn=r['name'],category='tower',file=f'landmarks/{slug}.glb',lon=lon,lat=lat,
                   baseAltM=round(dtm.sample(lon,lat),3),yawDeg=0,scale=1.,cutoutRadiusM=0,replacesOsmIds=[oid],
                   heightM=h,tallBuildingRank=rank,extentRadiusM=math.ceil(ext)+4,
                   focusYawDeg=160 if district=='hyde-park-south' else -30,focusDistanceM=max(165,h*1.80),
                   focusPitchDeg=8,description=d['feature'],descriptionEn=d['en'],author=AUTHOR,generator=GEN,license='CC-BY-4.0')
        if rank in (86,29,62,67):
            pid={86:581469048,29:173170864,62:614603734,67:545749184}[rank]
            c=part_shapes[f'way/{pid}'].centroid
            entry['focusLon']=c.x;entry['focusLat']=c.y
        if rank==67:entry['focusYawDeg']=-145
        if rank==29:entry['focusDistanceM']=320
        entries.append(entry)
        project=REF_PHOTOS[str(rank)];photos=[]
        for j,im in enumerate(project['photos']):
            if rank==86 and j==2:continue
            if rank==67 and j==1:
                continue # design rendering excluded, actual DCM photos used
            if rank==62 and j==2:continue
            view='Actual exterior professional photograph, camera height/date unspecified.'
            obs=d['en']
            if rank==94 and j==1:
                view='Actual night exterior photograph by Patrick Bingham-Hall; AGL unknown.'
                obs='Warm continuous residential glazing and dark outer shade-frame on occupied tower.'
            if rank==62 and j==1:
                view='Actual elevated completed-building architectural photo, camera AGL not recorded.'
                obs='Principal pale residential tower, subordinate attached wings, roof garden, and nearby distinct separate Exchange library.'
            if rank==67:
                view='Actual site photo during construction, AGL unknown; consult completed DCM photo for final detail.'
            photos.append(photo(project['page'],im['url'],im['author']+' / CVU',view,obs))
        if rank==67:
            for j in (0,3):
                photos.append(photo(d['urls'][0],DCM[j],'Denton Corker Marshall project photograph',('Actual elevated completed facade detail, camera AGL not recorded.' if j==0 else 'Actual completed project street photograph, camera AGL unknown.'),'White balcony bands, strong white/yellow vertical stripe of tallest tower, separate dark mid-height St Leon and low podium.'))
        for key,prank,author,lic,view,obs in [
            ('connaught',122,'Mx. Granger','CC0 1.0','2022-06-04 park-side street-view photograph, AGL unknown.','Rounded ivory balconies, projecting midsection and blue glass.'),
            ('liverpool',97,'Ymblanter','CC BY-SA 4.0','2024-03-31 actual photograph from ANZAC Memorial, -33.875992,151.210907, AGL unknown.','Stepped twin block and tall roof frames.'),
            ('peak',29,'Danausi','Public domain','2008-11-28 eastward elevated photograph from level 23 of UTS tower; actual AGL unrecorded.','Actual Peak turret and stepped top toward the eastern city.'),
        ]:
            c=COMMONS.get(key)
            if rank==prank and c and 'thumb.wikimedia.org' in c['imageUrl']:
                photos.append(photo(c['url'],c['imageUrl'],author,view,obs,lic))
        refs=[r['heightUrl']]+d['urls']+['https://www.openstreetmap.org/'+uid]+['https://www.openstreetmap.org/'+i for i in r['osmPartIds']]
        audit=dict(officialName=r['name'],architect=d['architect'],architecturalHeightM=h,floors=n,structuralSystem=d['struct'],
                   tallBuildingRank=rank,keyFeaturesVerified=[d['feature'],d['notes']],
                   modelAssumptions=[d['notes'],'Frozen OSM full parent and building parts in local ENU meters; GA 5m bare-earth raster approximate AHD71, foundation below local minimum grade.','Facade module spacing, plant fixtures and roof service details are approximations from the viewed exterior photographs.'],
                   referenceSources=refs,photoReferences=photos,nightLighting={'signature':'Individual warm office and residence window highlights, shared glass and facade lighting channels, no claimed live occupancy schedule.','supportedModes':MODES,'emissiveMaterials':['mat_glass_clear_structural','mat_led_accent_secondary']+(['occupied_room_luminaire'] if rank in (86,94,122,62,67) else [])})
        record_facade_review(audit)
        put(region/'building'/f'{slug}.json',{'architecturalAudit':audit})
        scouted.extend({'landmarkId':slug,**ph} for ph in photos)
    put(region/'landmarks/registry.json',{'schemaVersion':'theworld.landmarks/v1','regionId':rid,'landmarks':entries,'attribution':[attr[0],attr[-1]]})
    put(ref/'footprint-inventory.json',read(raw_dir/'osm/inventory.json'))
    put(ref/'tall-inventory.json',read(raw_dir/'osm/tall.json'))
    put(ref/'scouted-references.json',{'regionId':rid,'discoveryMode':'visualReview','references':scouted})
    styles=read(raw_dir/'osm/height-overrides.json')['overrides']
    for cand in read(raw_dir/'osm/inventory.json')['candidates']:
        t=cand['tags'];key=cand['uid'].split('/')[-1];building=t.get('building','yes')
        if building in ('hotel','apartments','residential'):typ='residential_balcony_tower';mat='mat_facade_residential_modern'
        elif building in ('industrial','warehouse','parking','service'):typ='industrial_depot';mat='mat_facade_industrial_metal'
        elif building in ('commercial','retail'):typ='commercial_mall';mat='mat_facade_office_stone'
        elif building in ('church','government','civic','museum') or 'heritage' in t:typ='academic_campus';mat='mat_facade_brick_academic'
        elif 'glass' in t.get('building:material','') or building=='office':typ='modern_curtain_tower';mat='mat_glass_curtain_sky'
        else:typ='modern_curtain_tower';mat='mat_facade_office_stone'
        styles.setdefault(key,{}).update(reference=f'{district} local street architecture and OSM building use',archetype=typ,facadeMaterial=mat,roofMaterial='mat_concrete_architectural',roofShape='flat')
    for r in rows:
        key=r['sourceIds'][0].split('/')[-1]
        residential=r['rank'] not in (97,130)
        styles[key].update(heightM=r['heightM'],heightSource=r['heightUrl'],reference=r['heightUrl'],
                           archetype='residential_balcony_tower' if residential else 'modern_curtain_tower',
                           facadeMaterial='mat_facade_residential_modern' if residential else 'mat_facade_office_stone')
    put(ref/'style-overrides.json',{'overrides':styles})
    print(district,rid,len(entries),'towers',len(scouted),'photo records',flush=True)

if __name__=='__main__':
    for district in REGIONS:build(district)
