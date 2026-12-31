#!/usr/bin/env python3
"""Audit and configure East Bridge/Chifley and Australia Square/Wynyard."""
from __future__ import annotations
import argparse,json,hashlib,urllib.parse,math
from collections import Counter
from pathlib import Path
from build_region import RasterGrid
from build_sydney_cbd_towers import ROOT,RAW_ROOT,SLUGS,features,load
from sync_building_provenance import inspect_glb_provenance
AUTHOR='TheWorld contributors (Codex)'
REGION='oceania/australia/new-south-wales/sydney'
SUMMARY=RAW_ROOT/'planning/raster-summary-extensions.json'
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
DA='https://meetings.cityofsydney.nsw.gov.au/documents/s79290/Development%20Application%202%20Chifley%20Square%20Sydney%20-%20D2023453.pdf'
CHIFLEY_SOUTH='https://www.batessmart.com/projects/chifley-south'
CHIFLEY_Built='https://www.built.com.au/news/a-standout-address-a-standout-build-chifley-south-tops-out/'
IND='https://www.batessmart.com/news-ideas/chifley-south-is-rising'
BM='https://www.makearchitects.com/projects/brookfield-place-sydney/'
BLIGH='https://architectus.com.au/projects/1-bligh-street/'
def commons(title,artist,lic,date,obs,vg='Ground/street or distant view; precise AGL unknown.'):
    q=title.replace(' ','_');h=hashlib.md5(q.encode()).hexdigest();e=urllib.parse.quote(q)
    return {'title':'File:'+title,'descriptionUrl':'https://commons.wikimedia.org/wiki/File:'+e,
            'artistHtml':artist,'license':lic,'date':date,'discoveryMode':'visualReview',
            'thumbUrl':f'https://thumb.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{e}/500px-{e}',
            'observation':obs,'viewHeightEvidence':vg,'usage':'Independent factual architectural observation only. No photographs embedded.'}
def official(title,page,url,author,obs,view='Street-level photograph; precise camera AGL unknown.',date=None):
    d={'title':title,'descriptionUrl':page,'thumbUrl':url,'artistHtml':author,
       'license':'Publicly viewable factual reference; image reproduction rights not claimed',
       'discoveryMode':'visualReview','observation':obs,'viewHeightEvidence':view,
       'usage':'External factual reference only; photograph and its pixels are not redistributed.'}
    if date:d['date']=date
    return d
def ctbuh(name,id,photoid,author,obs,view='Street-level architectural photo; exact camera altitude unknown.'):
    return official(name,f'https://www.skyscrapercenter.com/building/{name.lower().replace(" ","-")}/{id}',
         f'https://s3.amazonaws.com/images.skyscrapercenter.com/thumbs/{photoid}_500x650.jpg',author,obs,view)
P={
'chifley':commons('Chifley Tower, August 2010.jpg','Ernest McGray Jr.','CC BY-SA 2.0','2010-08-09','North tower glass curvature, bright stepped stone crown, slender antenna, punched window side.'),
'chifley-other':commons('Chifley Tower 2017.jpg','Wpcpey','CC BY-SA 4.0','2017-08-16','Actual street view shows pale stone-framed podium and dominant vertical punched western tower façade.'),
'aurora':commons('Aurora Place, August 2010.jpg','Ernest McGray Jr.','CC BY-SA 2.0','2010-08-09','Blue reflective office tower with curved sides, white inclined roof sail and projecting vertical mast.'),
'gov-mac':ctbuh('Governor Macquarie Tower',4178,49637,'Richard Braddish','Elevated urban view shows lower distinct rectilinear stepped granite-glass Macquarie office tower in front of the taller Governor Phillip.','Elevated building viewpoint; no camera altitude published.'),
'gov-mac-detail':ctbuh('Governor Macquarie Tower',4178,873,'Roberto Portolese','Individual triangular curved projecting outdoor terraces on glazed side, gray granite horizontal spandrels and reflective windows.'),
'south-progress':official('Chifley South construction photo, façade close up',IND,'https://wp.batessmart.com/app/uploads/2026/06/S12713_N31_print-scaled.jpg','Sara Vita / Bates Smart','Actual installed vertical fins, blue-gray glazed units, concrete edge and upper construction activity.','Close construction view; precise AGL unknown.','2026-06'),
'south-progress2':official('Chifley South construction photo, street corner',IND,'https://wp.batessmart.com/app/uploads/2026/06/S12713_N25_print-scaled.jpg','Sara Vita / Bates Smart','Actual curving glass wall alongside retained older stone podium and nearby separate building.','Street view; height unspecified.','2026-06'),
'south-progress3':official('Chifley South construction photo, projecting louvres',IND,'https://wp.batessmart.com/app/uploads/2026/06/S12713_N26_print-scaled.jpg','Sara Vita / Bates Smart','Glazing between pale vertical stone and metal fins, dark horizontal mechanical trim.','Close-up; exact camera altitude not recorded.','2026-06'),
'australia-2007':commons('Australia Square Sydney 2007.JPG','Elekhh','CC BY-SA 3.0','2007 (2009 upload)','Looking through circular plaza roof up at exact round tower, blue ribbon glazing and radial concrete ribs.'),
'australia-2021':commons('Australia Square 003.jpg','Sardaka','CC BY-SA 4.0','2021-04-16','Contemporary view of cylinder and repeating horizontal floor bands, twenty broad external concrete piers.'),
'met-face':ctbuh('Met Centre',9371,38168,'Antony Wood, CTBUH','Black-blue ribbon glazing in two wide stacked wings with pale exposed central spine, underside ledges and glass podium.'),
'met-core':ctbuh('Met Centre',9371,13713,'Roberto Portolese','Clear view of cream mechanical spine and diagonal box-like projections at each floor between dark office ribbons.'),
'met-side':ctbuh('Met Centre',9371,32121,'Roberto Portolese','Alternate view confirms angular paired wing planes, deeply recessed windows and pale central frame.'),
'brookfield':official('Brookfield Place Sydney 2022 completed elevated view',BM,'https://www.makearchitects.com/wp-content/uploads/2022/09/Brookfield-Place-Sydney-2022-5-scaled.jpg','Make Architects project photography','Completed tall dark grid, terraces and elevated flat crown with separate rooftop sign. The pale historic clocktower belongs to Shell House next to the tall building.','Elevated adjacent building; camera height unspecified.','2022'),
'one-bligh-context':commons('Quay Quarter Tower, Governor Phillip Tower, 1 Bligh Street, Sydney, 2023, 02.jpg','Kgbo','CC BY-SA 4.0','2023-03-04','The rightmost rounded blue-green glass high-rise is 1 Bligh Street, with curved envelope and broad horizontal terrace divisions.','Harbour-side ground/water viewpoint, height unknown.'),
'one-bligh-atrium':commons('1 One Bligh Street2.jpg','Sardaka','CC BY 3.0','2011','Real elliptical vertical atrium with many whole-height ring-floor openings and metal inner balustrades.','Interior upward viewpoint, camera AGL not established.'),
'one-bligh-exterior':commons('Space 1 Bligh 001.jpg','Gareth Edwards','CC BY-SA 3.0','2012-06-09','Street-level view of elliptical office stack and clear double-skin façade.'),
'mulpha-a':ctbuh('Bligh Chambers',4631,13832,'Roberto Portolese','Tall dark glass tower with vertical dark ribs, flat thick crown and dark recessed entrance.'),
'mulpha-b':ctbuh('Bligh Chambers',4631,49726,'Richard Braddish','Full street silhouette shows narrow flat rectangular dark office mass alongside independent orange Norwich House.'),
'norwich-a':ctbuh('Norwich House',14257,16607,'Roberto Portolese','Orange-tan masonry angular office wings with deeply recessed dark windows, pronounced horizontal bands and vertical strips.'),
'norwich-b':ctbuh('Norwich House',14257,17961,'Roberto Portolese','Side view confirms masonry-red party wall with light horizontal stripes and flat parapet.'),
'norwich-c':ctbuh('Norwich House',14257,57139,'Roberto Portolese','Second street angle verifies distinct sandstone colored near wing and recessed glass strips.'),
}
# Name, ID, category, architect, date, model axis, focus(distance/yaw/pitch),
# verified facts, observations, and sources for physical shape.
D={
4:('chifley-north','希夫利大厦北塔','office_tower','Kohn Pedersen Fox / Travis Partners',1992,8,(520,135,18),
   'Art Deco-inspired office tower with curved east facade, sandstone punched windows, stepped tower crown and spire. Part geometry follows the lower main tower, narrower upper terraces and west wing.',
   ['Actual 5-storey common podium','Large curved glass east facade and punched stone-side windows','Actual mapped rooftop stepped tiers at 183, 195, 210 and 217m with antenna reaching 244m'],
   ['chifley','chifley-other'],['https://www.kpf.com/project/chifley-tower','https://dictionaryofsydney.org/entry/chifley_tower','https://archival.sl.nsw.gov.au/Details/archive/110642299',DA+'#page=40'],
   'Original tower separate from Chifley South. Shared podium is generated exactly once in North model. Former 85m connector part is clipped above podium wherever approved South trace overlaps it. Window bay divisions and detailed spire fittings reconstructed approximately.',31),
13:('aurora-place','极光广场大厦','office_tower','Renzo Piano Building Workshop',2000,9.6,(430,110,17),
   'Curving blue-glass office envelope with white outward horizontal fins and a lightweight tilted rooftop sail/mast.',
   ['Actual full curved office parent footprint','White projecting roof sail structure','Narrow spire and upper edge parts, physical 218.85m height'],
   ['aurora'],['https://www.auroraplace.com.au/','https://www.rpbw.com/project/aurora-place','https://www.skyscrapercenter.com/building/aurora-place/1275'],
   'OSM 160m body and mapped 188m roof-edge sail, 218m mast; exact roof panel spans visually reconstructed. Neither narrow part is misused as whole main tower footprint.',160),
45:('governor-macquarie-tower','麦考瑞总督大厦','office_tower','Denton Corker Marshall',1994,5.45,(250,100,18),
   'Independent lower office companion to Governor Phillip Tower; granite spandrels and dark strip glazing, sculpted stepped upper shaft and projecting outdoor terraces.',
   ['Separate surveyed parent footprint from Governor Phillip Tower','Stepped granite shaft with dense horizontal windows','Stacked curved projecting triangular outdoor terraces and darker roof'],
   ['gov-mac','gov-mac-detail'],['https://dentoncorkermarshall.com/projects/governor-macquarie-tower/','https://www.skyscrapercenter.com/building/governor-macquarie-tower/4178'],
   'Terrace face and upper plant location estimated from source photos and plan. Floor tags differ (CTBUH 36, OSM 41); model divisions approximate.',145),
137:('chifley-south','希夫利广场南塔（已封顶）','office_tower','Bates Smart',2027,8,(285,310,18),
   'Separate southern tower, structurally topped out November 2026; curved and tapered terrace edge with glass-and-metal façade modules. New upper structure sits above shared podium with distinct tiered crown.',
   ['Distinct southern tower in approved plan figure 32/33, registered to actual North footprint','Actual construction photographs confirm installed blue glazing and pale vertical fins','Terrace tiers and mechanical roof drawn from approved figures 34–43; structural top reached 168m'],
   ['south-progress','south-progress2','south-progress3'],[CHIFLEY_SOUTH,IND,CHIFLEY_Built,'https://ebsa.com.au/chifley-south-is-continuing-to-take-shape-at-chifley-square/',DA+'#page=37',DA+'#page=40',DA+'#page=42'],
   'Not commercially delivered; topped-out physical shell evidenced Nov 2026. Detailed cladding in upper levels and crown according to approved 2023 drawings and installed 2026 module photo, approximation not confirmed as-built. Separate plan trace based on North component reference; podium rendered by North and buried core supports South.',20),
26:('australia-square-tower','澳大利亚广场圆形大厦','office_tower','Harry Seidler; Pier Luigi Nervi (structural engineering)',1967,4.63,(360,150,18),
   'Circular concrete high-rise with twenty radial structural columns and ribbon glazing above open plaza, separate low Plaza Building.',
   ['Real round footprint from mapped tower part','Twenty modeled radial concrete columns and rounded recessed glazing','Flat circular roof and cylindrical service crown; actual pedestrian plaza'],
   ['australia-2007','australia-2021'],['https://www.skyscrapercenter.com/building/australia-square-tower/2741','https://www.environment.nsw.gov.au/news/australia-square-sydneys-modern-icon-added-nsw-state-heritage-register','https://www2.sl.nsw.gov.au/archive/discover_collections/society_art/seidler/australia_square/index.html'],
   'Circular plan source-derived about 40.6m diameter. Roof/facade bay sub-divisions approximated from photo; adjacent Plaza Building remains distinct.',170),
63:('met-centre','大都会中心大厦','office_tower','Designer not independently established in reviewed primary public record',1980,5.34,(245,115,18),
   'Wide angular office tower with two dark blue glazed wings, projecting horizontal window bands and pale structural core/spine. Ground retail podium follows actual mapped footprint.',
   ['Separate mapped podium and tower component','Two angular reflective office wings with deep dark horizontal bands','Pale central spine and projecting pale support boxes; flat roof'],
   ['met-face','met-core','met-side'],['https://www.skyscrapercenter.com/building/met-centre/9371','https://www.metcentre.com.au/'],
   'Official CTBUH 134m; CTBUH floor count 19 differs from OSM tower-part 34 and visually many floor bands; model follows approximate 34 visible/OSM bands. Exact upper plant locations estimated.',134),
64:('brookfield-place','布鲁克菲尔德广场大厦','office_tower','Make Architects and Architectus',2021,4.85,(245,230,19),
   'Modern dark blue-gray office tower above the Wynyard Station redevelopment; restored surrounding heritage buildings stand beside tower.',
   ['Real mapped large lower podium and high-rise outline','Dark vertical curtainwall fins, inset terraces and stepped rooftop volumes','Flat roof and understated rooftop sign structure, neighboring heritage Shell House not copied as part of the tower'],
   ['brookfield'],[BM,'https://architectus.com.au/projects/brookfield-place-sydney/','https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=PDA-45654713%2120220704T001215.903+GMT#page=27'],
   'Terraces approximated from architect project photos, exact roof plant and sign graphic not reproduced. Adjacent independent heritage outlines retained as separate source massing.',133.18),
66:('one-bligh-street','布莱街1号大厦','office_tower','ingenhoven architects and Architectus',2011,-12.03,(245,130,21),
   'Elliptical double-skin transparent glass structure with central full-height curving atrium, curved floor edges, external louvers and true ring floors.',
   ['Actual separately mapped ellipse tower footprint','Curving glazing bands and physical mullions','Ring-shaped floor plates surrounding real open atrium and upper elliptical roof opening'],
   ['one-bligh-context','one-bligh-atrium','one-bligh-exterior'],[BLIGH,'https://www.christophingenhovenarchitects.com/projects/1bligh','https://projects.bureauveritas.com.au/projects/1-bligh-street-sydney','https://www.skyscrapercenter.com/building/1-bligh-street/10711'],
   'Upper skylight is represented by a transparent curved glass rim and open aperture; screen dimensions and rooftop terrace approximate. Actual atrium captured as ring structure; no internal fitout. Clear glass uses structural shared material.',132.95),
79:('bligh-chambers','布莱街25号·布莱大厦','office_tower','Designer not independently established in primary public sources',1978,44.26,(220,130,18),
   'Dark blue rectangular high-rise with dense reflective square bays, blank party wall and flat thick roof fringe. Lower recessed glass entrance.',
   ['Actual rotated rectangular plan','Dense dark blue glass windows divided by narrow vertical fins','Dark flat crown and blank party-wall side'],
   ['mulpha-a','mulpha-b'],['https://www.kingsmede.com.au/wp-content/uploads/2021/03/Bligh-Street-IM-2023.pdf#page=2','https://raywhitesydneyleasing.com.au/Upload/News/247/Sydney%20Office%20Update%20October%20Edition.pdf#page=55'],
   'Photo-proportioned glass bands and crown; old Mulpha sign text not reproduced. CTBUH 35 floors versus current owner 31 office levels; model visually approximates panel counts.',127),
101:('norwich-house','诺里奇大厦','office_tower','Designer not independently established in primary public sources',1970,39.54,(210,120,18),
   'Orange-tan masonry tower with cross-like plan, deeply recessed horizontal window strips and darker reddish-brown blank party walls with bright bands.',
   ['Actual distinctive cross-like plan','Warm masonry bay frames and horizontal window rows','Recessed blank side wall strips and stepped flat top'],
   ['norwich-a','norwich-b','norwich-c'],['https://raywhitesydneyleasing.com.au/listing/PrintListingDetail.aspx?listingID=5766','https://www.skyscrapercenter.com/building/norwich-house/14257'],
   'Actual color and geometry independently inspected in CTBUH photographs; exact panel division and roof plant placement approximate.',117)
}
def anchor(g,name,lon,lat,alt,heading,pitch,end=None,distance=None):
    p={'name':name,'lon':lon,'lat':lat,'altM':round(g.sample(lon,lat)+.27,3) if alt is None else alt,'headingDeg':heading,'pitchDeg':pitch}
    if end:
        x,y,h=end;p.update(endLon=x,endLat=y,endAltM=round(g.sample(x,y)+.27,3) if h is None else h)
    if distance:p['distanceM']=distance
    return p
def main(slug,audit=False):
    raw=RAW_ROOT/slug;out=ROOT/slug;reg=out/'landmarks/registry.json'
    g=RasterGrid(load(raw/'raster/ground.json'));summary=load(SUMMARY);inv=load(raw/'osm/attribution.json')
    tall=load(raw/'osm/tall.json');b=tall['bounds'];f=features(slug);ids={v['uid'] for v in tall['buildings']}
    credits=inv['sources']+summary['sourceCredits']+[{'name':AUTHOR,'license':'CC-BY-4.0','url':'https://creativecommons.org/licenses/by/4.0/','notes':'Original geometry; independently verified factual reference photos only.'}]
    if not audit:
        if slug==SLUGS[0]:
            name='悉尼 · 希夫利广场与东桥街';en='Sydney — East Bridge Street / Chifley Square'
            spawn={'overview':anchor(g,'皇家植物园西侧俯瞰希夫利塔群',151.2160,-33.8650,335,270,-25,distance=650),
              'drone':anchor(g,'Macquarie Street 上空，低于100m AGL',151.2126255,-33.8651646,103,282,-12,(151.212785899,-33.8641,102)),
              'drive':anchor(g,'Macquarie Street · 希夫利广场',151.2126255,-33.8651646,None,188,-3,(151.2124667,-33.8661349,None)),
              'walk':anchor(g,'Phillip Street · 极光广场',151.2115798,-33.865091,None,15,-2,(151.2116994,-33.8645081,None))}
        else:
            name='悉尼 · 澳大利亚广场与温亚德';en='Sydney — Australia Square / Wynyard'
            spawn={'overview':anchor(g,'温亚德西部俯瞰办公楼与圆形大厦',151.2028,-33.866,255,79,-24,distance=650),
              'drone':anchor(g,'Pitt Street 上空的低空巡飞',151.208778,-33.8649672,100,188,-12,(151.2086932,-33.8657058,100)),
              'drive':anchor(g,'Pitt Street · 澳大利亚广场',151.208778,-33.8649672,None,187,-1,(151.2086932,-33.8657058,None)),
              'walk':anchor(g,'Curtin Place · 澳大利亚广场',151.207555,-33.8651779,None,90,-2,(151.2087402,-33.8652586,None))}
        cfg={'schemaVersion':'theworld.region/v1','id':REGION+'/'+slug,'adcode':'17200','name':name,'nameEn':en,
            'description':'悉尼 CBD 实际办公楼群、公开地形与街道；各座百米高楼分别以实景资料和真实足迹重建。',
            'coordinateSystem':summary['coordinateSystem'],'origin':{'lon':round((b[0]+b[2])/2,8),'lat':round((b[1]+b[3])/2,8),'altM':0},
            'bounds':b,'waterLevelM':.03,'minimumBuildingAreaM2':.1,'lighting':{'glassGain':.19,'facadeGain':.76,'roadGain':.42},
            'spawnPoints':spawn,'attribution':credits}
        save(out/'manifest.json',cfg);save(raw/'region-config.json',cfg)
    entries=load(reg)['landmarks'] if audit else [];over={}
    for i,row in enumerate(tall['buildings']):
        rk=row['rank'];h=row['heightM'];uid=row['uid'];lon,lat=row['referencePoint']
        id,zh,cat,arch,year,axis,focus,struct,observed,photos,sources,assumption,low=D[rk];distance,yaw,pitch=focus
        filepath=f'landmarks/{id}.glb'
        part=row.get('towerPartId')
        if rk in (26,63,66):part=row['parts'][0]
        if not audit:
            ent={'id':id,'district':slug,'name':zh,'nameEn':row['name'],'category':cat,'file':filepath,'sourceUid':uid,
              'tallBuildingRank':rk,'lon':lon,'lat':lat,'baseAltM':round(g.sample(lon,lat),3),'yawDeg':0,'modelAxisDeg':axis,'scale':1,
              'heightM':h,'replacesOsmIds':[int(uid.split('/')[-1])],'cutoutRadiusM':0,
              'focusDistanceM':distance,'focusYawDeg':yaw,'focusPitchDeg':pitch,'description':struct,'descriptionEn':struct,
              'author':AUTHOR,'license':'CC-BY-4.0','generator':'pipeline/build_sydney_cbd_towers.py','physicalStatus':row['status']}
            if part:ent['towerPartId']=part
            if row.get('sharedPodium'):ent['sharedPodium']=row['sharedPodium']
            entries.append(ent)
        else:
            ent=entries[i];stat=inspect_glb_provenance(out/filepath);ent['stats']=stat
            ph=[P[k] for k in photos]
            save(out/'building'/f'{id}.json',{'architecturalAudit':{'officialName':zh,'officialNameEn':row['name'],'architect':arch,
                'yearCompleted':year if row['status']=='completed' else None,'plannedCompletionYear':year if row['status']!='completed' else None,
                'tallBuildingRank':rk,'physicalStatus':row['status'],'physicalStatusEvidence':row.get('statusEvidence'),
                'architecturalHeightM':h,'heightNote':'City source-backed CTBUH architectural height. Individual model crown tips may vary by a few centimetres.',
                'modelHeightM':ent['heightM'],'floors':row['referenceFloors'],'structuralSystem':struct,'keyFeaturesVerified':observed,
                'realDimensions':'Mapped original parent and verified tower components. Exact upper envelope and floor details approximated where surveying unavailable.',
                'materialIds':sorted(set(stat['materialSlots'])),'referenceSources':row['references']+sources+[x['descriptionUrl'] for x in ph]+[row['osmUrl']],
                'photoReferences':ph,'nightLighting':{'signature':'Sparse real window mullion lights and crown accent bands; four viewer modes.','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
                'coordinateAudit':{'parentUid':uid,'towerPartIds':row['parts'],'pivotWGS84':[lon,lat],'baseAltM':ent['baseAltM'],
                    'groundDatum':summary['coordinateSystem']['verticalDatum'],'method':'GA LiDAR 5m raster centroid/pivot bilinear ground; full source outline and verified tower part. Baked local rotation. Shared podium rendered once.'},
                'modelAssumptions':[assumption,'Independent mesh generation, official photos used solely for visual architectural fact-checking.']}})
        if str(uid).split('/')[-1] not in over:
            over[str(uid).split('/')[-1]]={'reference':photos[0],'archetype':'modern_curtain_tower',
             'facadeMaterial':'mat_facade_office_stone' if rk in (4,45,101) else 'mat_glass_curtain_sky',
             'roofMaterial':'mat_concrete_architectural','roofShape':'flat','heightM':low,'heightSource':('Documented tower body/parent podium approximate. See separate detailed tower records.' if low!=h else row['heightUrl'])}
    save(reg,{'schemaVersion':'theworld.landmarks/v1','regionId':REGION+'/'+slug,'landmarks':entries,'attribution':credits})
    used=set(k for r in tall['buildings'] for k in D[r['rank']][9])
    # Open photos only go in the Wikimedia discovery list; complete photo
    # evidence also includes external public primary source observations.
    save(out/'building/references/reviewed.json',{'usage':'Visual review with open Wikimedia photos and public factual technical photographs; no photos embedded or redistributed.',
      'photos':{k:P[k] for k in sorted(used)},'landmarkViews':{D[r['rank']][0]:[k for k in D[r['rank']][9] if P[k]['title'].startswith('File:')] for r in tall['buildings']},
      'physicalSourceViews':{D[r['rank']][0]:D[r['rank']][9] for r in tall['buildings']},'overrides':over})
    save(out/'building/references/source-lineage.json',{'vector':inv,'raster':summary['regions'][slug],'attribution':credits,
      'rasterMethod':summary['method'],'sourceArchiveHash':sha(raw/'osm'/f'{slug}.zip'),'partsSha256':sha(raw/'osm/building-parts.geojson'),
      'tallBuildingInventory':tall,'coverage':f"{tall['count']} incoming mapped footprints and {len(entries)} independently identified tower models. All completed and structurally topped-out rows included. Chifley South shares podium with North." if slug==SLUGS[0] else f"{tall['count']} incoming mapped footprints and {len(entries)} independently identified tower models; all source-backed >=100m."})
def styles(slug):
    raw=RAW_ROOT/slug;out=ROOT/slug;path=out/'building/references/style-overrides.json';d=load(path);o=d['overrides'];f=features(slug)
    for uid,a in f.items():
        p=a['properties']
        if 'parentUid' in p or p.get('building:part')=='yes':continue
        k=uid.split('/')[-1]
        if k in o and 'reference'in o[k]:continue
        bt=p.get('building','yes');name=p.get('name','')
        v=o.setdefault(k,{'osmId':k,'name':name,'archetype':'modern_curtain_tower','facadeMaterial':'mat_facade_office_stone','roofMaterial':'mat_concrete_architectural','roofShape':'flat','rationale':'Neutral local office masonry approximation.'})
        if bt in ('apartments','house'):v.update(archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_modern')
        elif bt in ('government','civic','university','public') or any(w in name for w in ('Court','Club','Hotel','House')):v.update(archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone')
        if v.get('facadeMaterial') in ('mat_facade_jiangnan_whitewall','mat_facade_retail_podium'):v['facadeMaterial']='mat_facade_office_stone'
        if v.get('archetype')=='jiangnan_heritage':v['archetype']='civic_arena_hub'
        v['roofShape']='flat'
    for k,v in load(raw/'osm/height-overrides.json').get('overrides',{}).items():
        if k in o and 'reference'not in o[k]:o[k].update(v)
    d['summary']['totalOverrides']=len(o);d['summary']['byArchetype']=dict(Counter(v['archetype'] for v in o.values()));save(path,d)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--slug',choices=SLUGS,action='append')
    a.add_argument('--audit',action='store_true');a.add_argument('--styles',action='store_true');args=a.parse_args()
    for slug in args.slug or SLUGS:
        if args.styles:styles(slug)
        else:main(slug,args.audit)
