#!/usr/bin/env python3
"""Source-backed ledger, context styles and registry for the ten North Sydney towers."""
import collections,hashlib,json,math,struct,zipfile
from pathlib import Path
import numpy as np
from build_sydney_north_sydney_cbd import REGION,RAW,REF,SPECS,load,write
from build_region import RasterGrid
RID='oceania/australia/new-south-wales/sydney/north-sydney-cbd'
DATUM='Approximate AHD71 metres. Vertical CRS unconfirmed in the GA WCS GeoTIFF.'
INV=load(RAW/'osm/inventory.json')
TALL=load(RAW/'osm/tall.json')
GEOM=load(REF)
URLS=load(RAW/'photos/selected-urls.json')
AUTHOR='TheWorld contributors (Codex)'


def professional(author,url,image,obs,date='Publication date not stated',view='Architectural photograph; AGL unknown.'):
    return dict(author=author,license='Reference-only professional photo; no image redistribution',url=url,
                imageUrl=image,date=date,observation=obs,cameraView=view,cameraHeightAGLM=None)


def commons(author,title,date,license,obs,view='AGL unknown.',agl=None):
    import urllib.parse
    encoded=urllib.parse.quote(title.replace(' ','_'));u='https://commons.wikimedia.org/wiki/File:'+encoded
    return dict(author=author,license=license,url=u,imageUrl='https://commons.wikimedia.org/wiki/Special:FilePath/'+encoded,
                date=date,observation=obs,cameraView=view,cameraHeightAGLM=agl)


A={
 21:dict(name='沃克街88号',architect='Fitzpatrick + Partners; WSP structural engineering',struct='Two slender curved glass hotel/office volumes cantilevered over the separate historic Firehouse Hotel.',
  details=['50-storey mixed-use tower of two slender rounded curtain-wall volumes.','A 10m cantilever transfer structure supports 45 stories above independent heritage Firehouse Hotel. The airspace above the old building remains an open void at lower levels.','Professional dusk photo verifies petal-like illuminated soffit and warm hotel lobby, dark vertical servant volume, and horizontal architectural light bands.'],
  refs=['https://www.fitzpatrickpartners.com/work/88-walker','https://www.istructe.org/structural-awards/projects/2025/88-walker-street/','https://good-design.org/projects/88walker-exterior-feature-lighting/'],
  photo=[professional('Billbergia / project photographer','https://www.billbergia.com.au/proudly-showcasing-88-walker/',URLS['21-12'],'Completed dusk streetscape shows paired rounded glass stacks, strong projecting cantilever over conserved heritage firehouse and illuminated geometric soffit.','2023–2024 completed project report'),
         commons('Mx. Granger','86-88 Walker Street 3.jpg','2022-10-15','CC0','Construction-era image shows the slender 88 Walker mass and its historic Firehouse interface; cranes excluded.')]),
 27:dict(name='维多利亚十字地铁上盖大厦',architect='Bates Smart; Cox Architecture station; Lendlease',struct='2025 completed metro-integrated office tower, two stacks of asymmetrically cantilevered glass boxes above retail station podium.',
  details=['42 floors in independent OSD development completed 2025. The volume breaks into 8–12-storey asymmetrical stacked glass modules.','Completed street photograph shows tall white/silver vertical fins and clear planar divisions, different roof heights in adjacent modules, broad deep shadowed transfer seams.','Bates Smart station interface and Lendlease photo show golden soffit accents, translucent large station canopy and three-storey retail podium.'],
  refs=['https://www.batessmart.com/projects/victoria-cross','https://www.lendlease.com/projects/victoria-cross/'],
  photo=[professional('Bates Smart / project photographer','https://www.batessmart.com/projects/victoria-cross','https://www.batessmart.com/_next/image?q=75&url=https%3A%2F%2Fwp.batessmart.com%2Fapp%2Fuploads%2F2022%2F09%2FS12188_N143_print-scaled.jpg&w=1080','Verified completed exterior: vertically ribbed silver glazed boxes, different adjacent upper cap heights and two deep black horizontal recesses; photographed from real street.','Completed project photograph, date not published'),
         professional('Lendlease project gallery','https://www.lendlease.com/projects/victoria-cross/',URLS['27-2'],'Published February 2026 street composite shows built station entry, golden illuminated soffit, glazing and pedestrian frontage; used for street interface only.','2026-02-13 file identifier')]),
 34:dict(name='丹尼森街1号',architect='Bates Smart; Multiplex',struct='Tapered office tower with curved corners, horizontal curtain wall and open pedestrian podium.',
  details=['39 floors according to CVU; builder reports 37 commercial levels and about 158m height.','Linear horizontal slab and glass bands, tapered north facade, curved corners and subtle upper rounded metal cap.','Broad podium site contains 2-level lifestyle precinct and pedestrian link, narrowed upper tower modeled according to documented floor areas and photos.'],
  refs=['https://www.batessmart.com/projects/1-denison','https://1denison.com.au/architecture/','https://www.multiplex.global/projects/1-denison-street/'],
  photo=[commons('MDRX','1 Denison Street North Sydney.jpg','2020-08-12','CC BY-SA 4.0','Street view shows sloped glazed elevation, rounded corners, fine horizontal bands and darker lower glazing.'),
         professional('Bates Smart / professional photographer','https://www.batessmart.com/projects/1-denison',URLS['34-7'],'Completed high-view project photo shows upper curved profile, tapered broad face and roof/transition geometry.','Published project gallery; exact date/AGL unknown','Elevated building view; exact camera AGL unknown.')]),
 42:dict(name='芒特街100号',architect='SOM / Architectus; WSP',struct='2019 office tower with exposed east facade cross-braced steel exoskeleton and offset core.',
  details=['CVU 151.8m architectural top and 38 above-ground floors; architect lists 147m occupied building and 34 storeys under alternate convention.','Multi-level X-shaped exposed diagonal steel bracing, projecting edge members, silver glazing and integrated permanent side core.','Tall transparent entrance lobby and recessed crown enclosure.' ],
  refs=['https://www.som.com/projects/100-mount-street/','https://www.som.com/news/100-mount-street-opens-in-sydney/','https://www.wsp.com/en-au/projects/100-mount-street'],
  photo=[commons('MDRX','100 Mount Street.jpg','2020-08-12','CC BY-SA 4.0','Cropped real skyline photo shows complete upper exposed braces, rectangular roof enclosure and true skyline proportions.','Camera EXIF 116.29m above sea; GA DTM 76.40m at 151.210889,-33.834011 gives approximate 39.89m above ground; phone GPS uncertainty and datum mismatch acknowledged.',39.89),
         professional('Brett Boardman / SOM','https://www.som.com/news/100-mount-street-opens-in-sydney/',URLS['42-som'],'Low angle construction-complete photograph confirms heavy diagonal X frame, silver steel and glazed panels.','2019 project opening publication')]),
 72:dict(name='北角大厦',architect='Original 1977 Northpoint; nettletontribe redevelopment',struct='Original slab office tower above refurbished 2018 retail and hotel podium.',
  details=['Existing tall Northpoint landmark originally 1977, renewed 2018. Published 131m architectural height, 35 floors.','Very distinctive projecting pale horizontal bands surrounding the blue/dark glazed shaft, beveled mapped footprint.','Multi-floor lower commercial podium with a contemporary glass shard and roof terrace; only measured parent and mapped tower part modeled.'],
  refs=['https://northpointsydney.com.au/discover-northpoint/','https://www.nettletontribe.com.au/project/northpoint-tower-vibe-hotel/','https://aus.watermangroup.com/project/northpoint-tower/'],
  photo=[professional('JLL property photographer','https://property.jll.com.au/office-lease/north-sydney/100-miller-street-48437',URLS['72-jll'],'Completed contemporary Northpoint tower shown from intersection: white horizontal ribbons, dark-blue horizontal glazing, flat roof and original strong slab profile.')]),
 84:dict(name='太平洋公路177号',architect='Bates Smart; CPB Contractors',struct='Interlocked cantilevered office volumes with a south-side core and glass wintergarden podium.',
  details=['32-story CVU tower, 125m architectural height. 2016 completion and published 15m tall light-filled podium.','Unequal stacked dark blue glazed boxes, deep west projection, narrow shadowed edges and raised public wintergarden.','2016 design photographed from street and aerial: distinct multiple facades and vertical framing.'],
  refs=['https://177pacific.com.au/the-building/','https://wp.batessmart.com/app/uploads/2022/11/Journal-04_Mix-Two.pdf#page=24','https://www.ancr.com.au/177_pacific_highway.pdf#page=1'],
  photo=[professional('177 Pacific / building owner photographer','https://177pacific.com.au/the-building/',URLS['84-1'],'Completed dusk ground view shows dark asymmetric interlocking slabs, projecting top block, narrow side core and transparent high portal podium.'),
         professional('177 Pacific property photographer','https://177pacific.com.au/the-building/',URLS['84-9'],'Elevated aerial panorama verifies site and surrounding skyline; camera height not stated.')]),
 95:dict(name='Optus广场（米勒街101号）',architect='Original 101–103 Miller Street / Greenwood Plaza integrated development',struct='Premium office tower and low integrated retail plaza; red-brown vertical exterior piers and dark glazing.',
  details=['Independent high-rise at 101 Miller Street, parent OSM mapped as Greenwood Plaza and tower OSM part way/437889960.','Prominent red-brown vertical ribs/stone bands and dark glass bays contrasted with nearby glass towers in actual aerial image.','Lower two-storey broad shopping plaza and independent mapped low roof components; retained real shape and top screen.'],
  refs=['https://www.cict.com.sg/integrated-development/101-103-miller-street-and-greenwood-plaza.html','https://www.mirvac.com/retail/our-assets/greenwood-plaza','https://links.sgx.com/FileOpen/Slides_Acquisition_Miller_St_Greenwood_Plaza_20211223.ashx?App=Announcement&FileID=695451#page=8'],
  photo=[professional('CICT / property photographer','https://www.cict.com.sg/integrated-development/101-103-miller-street-and-greenwood-plaza.html',URLS['95-6'],'Actual aerial photo identifies central taller reddish-brown ribbed office tower and low broad Greenwood retail podium.','Current owner property page','Elevated aerial oblique; AGL unknown.')]),
 104:dict(name='贝里广场（Alexander公寓）',architect='DEM; Brookfield Multiplex',struct='Curved white concrete high-rise residential tower with projecting balconies and lower commercial podium.',
  details=['One physical tower also called Beau Monde and The Alexander, in Berry Square integrated development. CVU 36 floors and 115m.','Actual white facade, continuous stacked curved centre balconies, white piers framing recessed apartment glass windows and lower broad white podium over brown street-base.','Five mapped tower/podium tier polygons preserve 36/34/33 and six-floor part levels.'],
  refs=['https://excelbm.com.au/portfolio/the-alexander/','https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-82599709%2120260130T021319.070+GMT#page=16','https://www.skyscrapercenter.com/building/berry-square/13395'],
  photo=[professional('Excel Building Management / property photographer','https://excelbm.com.au/portfolio/the-alexander/','https://excelbm.com.au/wp-content/uploads/2023/01/excelbm-51-717x1024.jpg','Actual oblique street-level exterior confirms white rounded tiered central balcony stack, windowed white masonry piers, lower wider six-level podium and beige street entrance.','Gallery asset uploaded Jan 2023; photo date unknown'),
          professional('Excel Building Management / property photographer','https://excelbm.com.au/portfolio/the-alexander/','https://excelbm.com.au/wp-content/uploads/2023/01/TheAlexander1.webp','Second front perspective confirms wider curved podium and narrow upper white geometry.')]),
 108:dict(name='苏黎世大厦',architect='FJMT / fjcstudio; Northrop',struct='Curved twin glass forms with warm bronze metal profile and glazings; offset structural core.',
  details=['29-storey Zurich Tower completed 2020; warm bronze/copper tinted facade, rounded forms, central dark vertical recess.','Distinct vertical composition and dark continuous curved roofscreen; two-level public base and sky terrace.','Floorplate follows surveyed parent footprint and visually fitted rounded twin form.'],
  refs=['https://dev.fjcstudio.com/projects/118-mount-street/','https://northrop.com.au/projects/118-mount-street-north-sydney/','https://118mount.com.au/'],
  photo=[professional('fjcstudio / project photographer','https://dev.fjcstudio.com/projects/118-mount-street/',URLS['108-0'],'Completed actual photo at expressway confirms warm gold/rose bronze glass and vertical shadowed central groove, twin rounded ends and charcoal crown.'),
         professional('fjcstudio / project photographer','https://dev.fjcstudio.com/projects/118-mount-street/',URLS['108-15'],'Elevated oblique DJI photo verifies roof proportions, warm copper glass, side facade and location.','Completed project gallery','DJI filename, no verified AGL.')]),
 110:dict(name='创新广场大厦',architect='Original Innovation Place project architect; Lendlease construction',struct='Curved blue-green glazed office tower with projecting white horizontal/vertical facade bands and stacked rooftop plant.',
  details=['25 floors and 112m CVU architectural height, 100 Arthur Street.','Actual completed photos show bowed transparent teal frontage, fine silver/white structural bands, secondary projecting shading rails and stepped roof plant.','Construction report shows open layered crown; current property photo corroborates completed curved tower appearance.'],
  refs=['https://www.skyscrapercenter.com/building/innovation-place/13396','https://ancr.com.au/wp-content/uploads/project_gallery/innovation_place.pdf#page=1'],
  photo=[professional('Australian National Construction Review / project photographer','https://ancr.com.au/wp-content/uploads/project_gallery/innovation_place.pdf#page=1','https://ancr.com.au/wp-content/uploads/project_gallery/innovation_place.pdf#page=1','Construction-period photograph shows the curved blue-green glazing, white floor ribbons and separated steel rooftop framework. No scaffolding or temporary crane modeled.'),
         professional('CICT / property photographer','https://www.cict.com.sg/images/portfolio/office/100arthurstreet.jpg','https://www.cict.com.sg/images/portfolio/office/100arthurstreet.jpg','Actual property photo confirms the curved teal body, light bands and crown rising above the main roof.')])
}


def bounds_of(path):
    b=path.read_bytes();n=struct.unpack_from('<I',b,12)[0];g=json.loads(b[20:20+n]);ids={p['attributes']['POSITION'] for m in g['meshes'] for p in m['primitives']}
    lo=np.min([g['accessors'][i]['min'] for i in ids],axis=0);hi=np.max([g['accessors'][i]['max'] for i in ids],axis=0)
    return lo,hi


def main():
    d=load(RAW/'raster/dem.json');lc=load(RAW/'raster/landcover.json');ground=RasterGrid(load(RAW/'raster/ground.json'))
    raster=load(RAW.parent/'planning/raster-summary.json')
    g=INV['bounds'];origin=[(g[0]+g[2])*.5,(g[1]+g[3])*.5]
    attribution=INV['sources']+[d['attribution'],lc['attribution'],dict(name=AUTHOR,license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/')]
    def spawn(name,lon,lat,alt,heading,pitch,second=None):
        out=dict(name=name,lon=lon,lat=lat,altM=alt,headingDeg=heading,pitchDeg=pitch)
        if second:
            x,y=second;out.update(endLon=x,endLat=y,endAltM=alt if pitch<-8 else round(ground.sample(x,y)+.3,3))
        return out
    meta=dict(schemaVersion='theworld.region/v1',id=RID,adcode='15950',name='悉尼 · 北悉尼商务中心',nameEn='Sydney · North Sydney CBD',
      description='北悉尼商务中心的十座真实百米以上高层建筑及相邻完整街区，悉尼地铁Victoria Cross、88 Walker、100 Mount Street等。',
      coordinateSystem=dict(frame='ENU-Y-UP',units='meters',crs='EPSG:4326',verticalDatum=DATUM),
      origin=dict(lon=origin[0],lat=origin[1],altM=0.),bounds=g,waterLevelM=.03,minimumBuildingAreaM2=.1,
      lighting=dict(glassGain=.19,facadeGain=.58,roadGain=.46),
      spawnPoints=dict(
        overview=spawn('北悉尼商务中心鸟瞰',151.2120,-33.8420,390,312,-32),
        drone=spawn('北悉尼米勒街低空巡飞',151.20650,-33.84012,143,3,-14,(151.20689,-33.83722)),
        drive=spawn('太平洋公路沿线',151.20619,-33.83850,round(ground.sample(151.20619,-33.83850)+.32,3),350,-1,(151.20633,-33.83687)),
        walk=spawn('Walker Street',151.20853,-33.83909,round(ground.sample(151.20853,-33.83909)+.32,3),10,-1,(151.20876,-33.83821))),
      attribution=attribution)
    write(REGION/'manifest.json',meta);write(RAW/'region-config.json',meta)
    entries=[];review={};overrides={}
    for row in TALL['buildings']:
        rank=row['rank'];spec=A[rank];r=GEOM[str(rank)];slug,h,n,*_=SPECS[rank]
        file=f'landmarks/{slug}.glb';lo,hi=bounds_of(REGION/file)
        ex=float(np.linalg.norm(np.maximum(np.abs(lo[[0,2]]),np.abs(hi[[0,2]]))))+2
        ids=[int(x.split('/')[-1]) for x in row['sourceIds']]
        e=dict(id=slug,name=spec['name'],nameEn=row['name'],category='tower',tallBuildingRank=rank,
            file=file,lon=r['lon'],lat=r['lat'],baseAltM=r['base'],yawDeg=0,scale=1.,
            heightM=h,extentRadiusM=round(ex,2),cutoutRadiusM=0,replacesOsmIds=ids,
            focusDistanceM=round(h*2.1,1),focusYawDeg=85 if rank==42 else 115 if rank in (27,108,110) else 30,focusPitchDeg=8,
            description=spec['struct'],descriptionEn=spec['struct'],author=AUTHOR,generator='pipeline/build_sydney_north_sydney_cbd.py',license='CC-BY-4.0')
        entries.append(e);review[slug]=spec['photo']
        notes=['OpenStreetMap deduplicated geometry, exact WGS84 footprint and parts where mapped; surveyed terrain origin elevation in approximate AHD71. Footprint and measured source profiles retained in model-geometry.json.',
               'Original modeled exterior, physical facade frames, glass planes and bay relief. Detailed dimensions, exact roof mechanical layouts, floorband spacing, glazing reflectance and LED placement are visual engineering approximations. Professional photographs were visually examined as factual references only; no pixels redistributed.',
               'Published CVU rank height and reference floor count used consistently. Other primary sources use alternative floor counting datum and occupied-floor definitions. No DSM-derived building-top claim.',
               'Night lighting selectively illuminates a subset of window bays as a simulated practical effect. Exact daily lighting schedules unknown.']
        if rank in (27,34):notes.append('No separate official upper tower outline is mapped; the upper setbacks, size and position are fitted inside the mapped development site based on published floor areas and actual photographs. Lower podium follows parent outline.')
        if rank==21:notes.append('Separate 1896 heritage firehouse mapped footprint way/500190164 preserved in context and not cut out. The parent mapped 88 Walker air-rights upper envelope is maintained, with a real clear lower cantilever.')
        if rank==42:notes.append('The open 2020 elevated image records 116.29m EXIF elevation and camera location. GA DTM sample is 76.402m at that point; likely 39.89m AGL, estimated with uncertain datum and consumer GPS accuracy, not calibrated drone survey.')
        if rank==104:notes.append('Berry Square, Beau Monde and The Alexander refer to the same 241-apartment building. Rank and parent record retain inventory identity; five independently tagged building:parts model the surveyed level-dependent outline.')
        refs=spec['refs']+[row['heightUrl']]+['https://www.openstreetmap.org/'+uid for uid in row['sourceIds']+row['osmPartIds']]
        write(REGION/'building'/f'{slug}.json',dict(architecturalAudit=dict(officialName=row['name'],architect=spec['architect'],architecturalHeightM=h,
             floors=n,structuralSystem=spec['struct'],keyFeaturesVerified=spec['details'],modelAssumptions=notes,referenceSources=refs,
             photoReferences=spec['photo'],nightLighting=dict(signature='Documented petal soffit and five facade horizontal feature light bands; selective simulated window lighting.' if rank==21 else 'Restrained individual glazing and lobby glow based on building exterior typology; exact operating pattern unknown.',supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_glass_clear_structural','concealed_architecture_LED']))))
        for uid in ids:overrides[str(uid)]=dict(osmId=str(uid),name=row['name'],archetype='residential_balcony_tower' if rank==104 else 'modern_curtain_tower',
              facadeMaterial='mat_facade_residential_balcony' if rank==104 else 'mat_glass_curtain_gold' if rank==108 else 'mat_glass_curtain_sky',
              roofShape='flat',heightM=h,heightSource=row['heightUrl'],reference=spec['photo'][0]['url'])
    write(REGION/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=RID,landmarks=entries,attribution=attribution))
    for f in INV['candidates']:
        uid=f['uid'].split('/')[-1];t=f['tags'];kind=t.get('building','');name=t.get('name','');area=f['approximateAreaM2']
        if uid in overrides:continue
        if kind in ('apartments','residential'):
            arch='residential_balcony_tower';mat='mat_facade_residential_modern';roof='flat'
        elif kind in ('house','detached','terrace','fire_station') or t.get('historic'):
            arch='jiangnan_heritage';mat='mat_facade_residential_warm';roof='gabled'
        elif kind in ('retail','commercial') and area<800:
            arch='commercial_mall';mat='mat_facade_retail_podium';roof='flat'
        elif kind in ('office','commercial','hotel','yes') and area>250:
            arch='modern_curtain_tower';mat='mat_glass_curtain_sky';roof='flat'
        elif kind in ('public','civic','church'):
            arch='civic_arena_hub';mat='mat_facade_office_stone';roof='gabled' if kind=='church' else 'flat'
        elif kind in ('university','school'):
            arch='academic_campus';mat='mat_facade_brick_academic';roof='flat'
        else:
            arch='industrial_depot';mat='mat_facade_industrial_metal';roof='flat'
        ov=dict(osmId=uid,name=name,archetype=arch,facadeMaterial=mat,roofShape=t.get('roof:shape',roof),
                reference='Actual OSM tags and local reviewed North Sydney CBD commercial/heritage architectural character. Non-hero facade details are approximated.')
        try:
            h=float(t.get('height',''));ov.update(heightM=h,heightSource='OSM height tag')
        except ValueError:
            try:
                n=float(t.get('building:levels',''));ov.update(heightM=round(n*(3.04 if kind in ('apartments','residential') else 3.58),2),heightSource='OSM level count; estimated local metre-per-storey')
            except ValueError:
                h=3.2 if area<30 else 5.4 if area<100 else 8.4 if area<350 else 12.
                ov.update(heightM=h,heightSource='Building use and footprint size context estimate; unverified')
        if uid=='499459214':
            # The 30-level serviced apartment is physically 97m; WSP records
            # 3.05m floor-to-floor and CTBUH the independent architectural top.
            ov.update(heightM=97.0,heightSource='https://www.skyscrapercenter.com/sydney/80-arthur-street/16559/; independently corroborated by WSP https://www.wsp.com/en-au/projects/80-arthur-street',archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_modern')
        overrides[uid]=ov
    write(REGION/'building/references/style-overrides.json',dict(schemaVersion='theworld.building-style-overrides/v1',regionId=RID,
          generatedAt='2027-01-01T00:00:00+08:00',summary=dict(totalOverrides=len(overrides),byArchetype=dict(collections.Counter(v['archetype'] for v in overrides.values()))),overrides=overrides))
    write(REGION/'building/references/reviewed.json',dict(usage='Actual public photos, independently visually verified; professional photographs are reference-only and are not distributed.',photos=review))
    write(REGION/'building/references/footprint-inventory.json',INV)
    write(REGION/'building/references/tall-inventory.json',TALL)
    write(REGION/'building/references/source-lineage.json',dict(vector=INV['sources'],sourceArchiveSha256=INV['sha256'],raster=dict(ground=d['attribution'],landcover=lc['attribution'],verticalDatum=DATUM,valueHashes=raster['valueHashes'],sourceHashes=raster['sourceHashes']),
          coverage='110 valid independent footprints including all 10 confirmed city >=100m ranked buildings. All ten individually modeled; no bridge or shared-parent dual rank in this block. No water polygons in this inland CBD block.',
          geometrySha256=hashlib.sha256(REF.read_bytes()).hexdigest(),tallSource='Sydney tall-building inventory and individual CVU pages; exact heights reported by source.',
          altitudeEvidence='100 Mount Street cropped 2020 skyline image has EXIF 116.29m altitude, local GA DTM 76.402m, estimated ~39.89m AGL; not survey accuracy. Other AGL unknown.'))


if __name__=='__main__':main()
