#!/usr/bin/env python3
"""Verified eight waterfront towers, including separate One Market Plaza shafts.

Mapped OSM tower and lower-part outlines retain their real coordinates. Each
facade is original three-dimensional framing, not a photographic texture.
The source-backed total architectural heights include the documented roofline.
"""
from __future__ import annotations

import argparse
import json
import math
import zipfile
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import osmium
import shapely as sh

from build_region import LocalENU, RasterGrid
from build_san_francisco_ferry_landmarks import (
    REGION, RAW, local_geom, edges, polys, xyz, wall, band, roof, solid, materials, facade,
)
from gltf_util import MeshBuilder, write_glb, REPO_ROOT

CT = 'https://www.skyscrapercenter.com/building/'
PHOTO = 'https://s3.amazonaws.com/images.skyscrapercenter.com/thumbs/'
OPEN_BAY = 'https://commons.wikimedia.org/wiki/File:Ferry_Building_and_The_Embarcadero_from_the_Bay_Bridge,_August_2021.jpg'
SPECS = {
    'spear-tower': dict(name='Spear Tower', zh='斯皮尔塔楼', parent=132238424, part=132238423, height=172., floors=42, ct='spear-tower/2625', architect='Cesar Pelli & Associates; Welton Becket',
        form='白色混凝土方格框架、深玻璃窗和完整平顶冠带；与独立Steuart塔及低层六层裙房组成One Market Plaza。',
        verified=['Broad pale rectangular structural window grid, dark recessed glazing and a substantial continuous white parapet band.', 'Distinct 42-storey shaft mapped by part 132238423; adjacent 27-storey Steuart shaft has a separate measured outline.'],
        photos=[(17400,'Nathaniel Lindsey','Bayward street view identifies the taller white-grid shaft and shorter neighboring tower.'),(46249,'Dan Safarik','Both flat crowns and the shared low commercial podium are visible.')],
        extra=[OPEN_BAY], crown=2.0, bay=5.2, pier=.68, spandrel=.55, tint=(.89,.88,.84), glass=(.44,.59,.67), type='white-grid'),
    'steuart-tower': dict(name='Steuart Tower', zh='斯图尔特塔楼', parent=132238424, part=132238431, height=111., floors=27, ct='steuart-tower/16109', architect='Welton Becket',
        form='One Market Plaza独立较低白色方格塔楼，厚顶部冠带与深窗槽；真实轮廓独立于斯皮尔塔。',
        verified=['Shorter independent rectangular shaft with the same light concrete frame and dark glazing, measured from part 132238431.', 'Bay view distinguishes the lower flat white crown and separate shaft from Spear Tower.'],
        photos=[(46249,'Dan Safarik','Both independent towers stand over the same complex.'),(79118,'Nathaniel Lindsey','Shorter foreground shaft has dark glazing set in pale square frames.')], extra=[OPEN_BAY], crown=1.9, bay=5.15,pier=.66,spandrel=.56,tint=(.90,.89,.85),glass=(.44,.59,.67),type='white-grid'),
    '50-california-street': dict(name='50 California Street',zh='加利福尼亚街50号',parent=32612484,part=944093113,height=148.4,floors=37,ct='50-california-street/9929',architect='Welton Becket',
        form='密集的浅银白连续竖向翅片、深色玻璃条带与厚浅色平顶檐；低楼翼按 OSM 分部独立。',
        verified=['Tall narrow uninterrupted silver-white vertical fins across all tower faces, dark slim glass strips, broad white horizontal crown.', 'Mapped shaft and one-storey side wing 944093114 are distinct; preserve both outlines.'],
        photos=[(31055,'Nathaniel Lindsey','Waterfront view shows uniformly spaced narrow silver vertical strips and light flat roof edge.'),(47404,'Nathaniel Lindsey','Closer oblique view identifies deep vertical fins, corner strips and the broad topmost white band.')],extra=[],crown=2.8,bay=1.72,pier=.25,spandrel=.25,tint=(.85,.87,.86),glass=(.38,.48,.53),type='vertical-fins'),
    '100-pine-center': dict(name='100 Pine Center',zh='派恩街100号中心',parent=944025918,part=32946479,height=145.1,floors=34,ct='100-pine-center/12689',architect='Hertzka & Knowles',
        form='浅米色裙房、反复水平浅石层带和细金属窗梃，平直塔冠。',
        verified=['Emphatic continuous pale horizontal spandrels, narrow dark ribbon windows with finer vertical mullions, flat crown.', 'OSM main shaft and low side annex 944025919 preserve separate parts; primary CVU floor count is 34, OSM 32.'],
        photos=[(12113,'Nathaniel Lindsey','Cream ribbon spandrels and long black glass runs dominate, with fine vertical framing.'),(79018,'Nathaniel Lindsey','Opposing view confirms low annex and flat tower top.')],extra=[],crown=1.45,bay=2.38,pier=.20,spandrel=.84,tint=(.93,.87,.73),glass=(.35,.46,.53),type='ribbon-bands'),
    'one-california': dict(name='One California',zh='加利福尼亚街1号',parent=32612471,part=None,height=133.5,floors=32,ct='one-california/12783',architect='Welton Becket',
        form='白色通高竖肋围绕深玻璃窗带，顶部厚实体白色冠板。',
        verified=['Bright, broad full-height white masonry ribs frame deep dark vertical glass strips; subtle horizontal window seams sit behind the ribs.', 'Flat pale crown is raised as a continuous fascia; exact mapped nine-sided plan retains its chamfers.'],
        photos=[(47412,'Nathaniel Lindsey','Street view exposes long pale full-height ribs and dark glazing.'),(9100,'Terri Meyer Boake','Oblique view confirms the strong continuous verticals and pale top cornice.')],extra=[],crown=3.2,bay=3.15,pier=.74,spandrel=.31,tint=(.96,.95,.90),glass=(.32,.43,.50),type='broad-ribs'),
    'one-maritime-plaza': dict(name='One Maritime Plaza',zh='海事广场一号塔',parent=28240176,part=None,height=121.3,floors=25,ct='one-maritime-plaza/12805',architect='Skidmore, Owings & Merrill (Myron Goldsmith)',
        form='外露深青铜色结构X支撑、内退玻璃幕墙、顶部百叶设备格与抬高广场层。',
        verified=['SOM describes the diagonal external steel bracing offset from the curtain wall and the elevated public plaza over a parking garage.', 'Professional oblique and elevated photos show multistorey X-braces in separate vertical bays, corner columns, dark olive-bronze glass, upper ventilation-screen band and flat top.'],
        photos=[(8331,'Nathaniel Lindsey','Actual street-level external diagonal beams and inset dark glass are visible.'),(1226,'Nathaniel Lindsey','Higher viewpoint clearly shows the louvered top band, four-sided exterior cross-bracing and roof.')],extra=['https://www.som.com/projects/one-maritime-plaza/','https://www.onemaritimeplaza.com/building'],crown=5.1,bay=2.28,pier=.24,spandrel=.46,tint=(.41,.43,.40),glass=(.34,.42,.41),type='external-x'),
    '388-market-street': dict(name='388 Market Street',zh='市场街388号',parent=1279504526,part=288505730,height=114.3,floors=26,ct='388-market-street/14158',architect='Skidmore, Owings & Merrill',
        form='真实圆角楔形平面、深红花岗岩幕墙、不同深度窗面和顶部七层内退阳台。',
        verified=['SOM mixed-use flatiron; red granite cladding and continuously rounded triangular tip, distinct from surrounding pale office towers.', 'Architect Magazine describes projecting commercial windows, flush office windows and recessed residential balconies; upper photograph shows smaller dark openings and solid reddish top band.'],
        photos=[(6893,'Nathaniel Lindsey','Narrow rounded facade tip is visible against street; red granite frame.'),(20922,'Terri Meyer Boake','Rounded upper crown, inset dark residential balcony openings and red granite panel rhythm are unmistakable.')],extra=['https://www.architectmagazine.com/project-gallery/388-market-street-551/','https://388-market-street.cbre-properties.com/'],crown=2.9,bay=2.25,pier=.49,spandrel=.67,tint=(.52,.33,.29),glass=(.42,.61,.62),type='rounded-red'),
    '150-california-street': dict(name='150 California Street',zh='加利福尼亚街150号',parent=1279447597,part=260288462,height=100.6,floors=23,ct='150-california-street/17647',architect='HOK',
        form='浅灰石材和蓝玻璃竖列，五层、十八层与二十三层实测退台，屋顶细钢遮棚及竖向尖杆。',
        verified=['Mapped 5-, 18- and two 23-storey components have distinct outlines and create the photo-visible stepped silhouette.', 'Owner describes a rusticated limestone base, granite curtain wall and glazed 330-foot feature with rooftop spire; photos identify lattice-like roof projections and terrace ledges.'],
        photos=[(8773,'Nathaniel Lindsey','Pale stone window grid, blue vertical feature and fine projected crown frame.'),(47534,'Nathaniel Lindsey','Side view clearly shows the terrace setbacks and tall blue-glass corner strips.')],extra=['https://www.150californiastreet.com/','https://www.edcarpenter.net/portfolio/150-california/'],crown=4.0,bay=2.8,pier=.58,spandrel=.56,tint=(.79,.79,.74),glass=(.36,.59,.71),type='stepped-stone'),
}
PARTS = {132238423,132238431,944977178,944093113,944093114,32946479,944025919,1391009947,
         288505730,23157722,260288451,260288461,260288462,1279447598}
# Clear orbit bearings tested against the exact neighboring tower outlines.
FOCUS_YAW = {'spear-tower':-135, 'steuart-tower':-30, '50-california-street':45,
             '100-pine-center':-135, 'one-california':15, 'one-maritime-plaza':-135,
             '388-market-street':-30, '150-california-street':-60}


def load_sources(archive, pbf):
    with zipfile.ZipFile(archive) as z:
        data = json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))
    wanted = {s['parent'] for s in SPECS.values()}
    parents = {f['properties']['osm_id']: (sh.geometry.shape(f['geometry']), f['properties'])
               for f in data['features'] if f['properties'].get('osm_id') in wanted}
    factory = osmium.geom.WKBFactory()
    parts = {}
    source = osmium.FileProcessor(pbf).with_areas().with_filter(osmium.filter.EntityFilter(osmium.osm.AREA)).with_filter(osmium.filter.KeyFilter('building:part'))
    for a in source:
        if a.orig_id() in PARTS:
            parts[a.orig_id()] = (sh.from_wkb(factory.create_multipolygon(a)), {k:v for k,v in a.tags})
    if set(parents)!=wanted or set(parts)!=PARTS:
        raise ValueError(f'Missing mapped tower source: {wanted-set(parents)}, {PARTS-set(parts)}')
    return parents, parts


def frame_box(mesh, a, b, y, h, depth, offset=0):
    d=b-a; l=float(np.linalg.norm(d))
    if l<.035 or h<.035:return
    n=np.array([-d[1],d[0]])/l
    q=(a+b)/2+n*offset
    mesh.add_box(q[0],y,q[1],l,h,depth,yaw=math.atan2(d[1],d[0]),cap_bottom=True)


def glazing_frames(m,g,y0,y1,bay,pier,spandrel,rails=True,light=False):
    # Real metal framing sits in front of recessed panes. Broad grid bays
    # retain smaller glazed subdivisions seen in the source photographs.
    h=y1-y0; low=y0+min(spandrel*.58,h*.18); high=y1-min(spandrel*.42,h*.14)
    if high-low<.25:return
    for a,b in edges(g):
        d=b-a;l=float(np.linalg.norm(d));t=d/l
        if l<1.1:continue
        count=max(1,round(l/bay));span=l/count;pw=min(pier,span*.6)
        for k in range(count):
            c=a+d*k/count+t*(pw*.5+.06);e=a+d*(k+1)/count-t*(pw*.5+.06)
            if np.linalg.norm(e-c)<.3:continue
            if rails:
                for y in (low+.06,high-.06):frame_box(m['steel'],c,e,y,.085,.10,-.32)
            if span>3.4:
                for frac in (1/3,2/3):
                    p=c+(e-c)*frac;frame_box(m['steel'],p-t*.035,p+t*.035,(high+low)/2,high-low,.10,-.32)
            if light and k%4==1:
                wall(m['led'],c+t*.08,e-t*.08,low+.11,low+.19,-.32)


def facade_floor(m,g,y0,y1,s,k,*,extra=True):
    bay,pier,span=s['bay'],s['pier'],s['spandrel']
    if s['type']=='rounded-red' and k >= s['floors']-7:
        # Recessed residential balcony opening and front metal balustrade.
        facade(m,g,y0,y1,bay_width=bay,pier=max(.72,pier),spandrel=.95,light=k%4==0)
        for a,b in edges(g):
            d=b-a;l=np.linalg.norm(d);t=d/l
            if l<1.25:continue
            count=max(1,round(l/bay))
            for i in range(count):
                c=a+d*i/count+t*.30;e=a+d*(i+1)/count-t*.30
                if np.linalg.norm(e-c)>.2:
                    frame_box(m['steel'],c,e,y0+1.03,.085,.12,.09)
                    for v in (c,e):frame_box(m['steel'],v-t*.04,v+t*.04,y0+.58,.9,.10,.09)
    else:
        facade(m,g,y0,y1,bay_width=bay,pier=pier,spandrel=span,lobby=k==0,light=k==0 or k%8==3)
    if extra:
        glazing_frames(m,g,y0,y1,bay,pier,span,rails=s['type'] != 'vertical-fins',light=k%7==2)
    if s['type']=='ribbon-bands':
        for a,b in edges(g):frame_box(m['stone'],a,b,y0+.21,.36,.24,.055)


def podium(m,g,base,top,floors=1):
    if g.is_empty:return
    for k in range(floors):
        a=base+(top-base)*k/floors;b=base+(top-base)*(k+1)/floors
        facade(m,g,a,b,bay_width=4.,pier=.60,spandrel=.85,lobby=k==0,light=k==0)
    roof(m['roof'],g,top-.18)
    for a,b in edges(g):frame_box(m['concrete'],a,b,top-.08,.16,.22)


def beam(mesh, a, b, outward, width=.65, depth=.54):
    # Rectangular steel section aligned to three-dimensional diagonal axis.
    a,b=np.asarray(a,float),np.asarray(b,float)
    d=b-a;d/=np.linalg.norm(d)
    v=np.asarray(outward,float);v/=np.linalg.norm(v)
    u=np.cross(v,d);u/=np.linalg.norm(u)
    corners=[a-u*width/2-v*depth/2,a+u*width/2-v*depth/2,a+u*width/2+v*depth/2,a-u*width/2+v*depth/2,
             b-u*width/2-v*depth/2,b+u*width/2-v*depth/2,b+u*width/2+v*depth/2,b-u*width/2+v*depth/2]
    for ids in ((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):
        q=[corners[i] for i in ids]
        n=np.cross(q[1]-q[0],q[2]-q[0]);center=np.mean(q,axis=0);middle=(a+b)/2
        if np.dot(n,center-middle)<0:q=q[::-1]
        mesh.add_quad(*q)


def maritime_braces(m,g,y0,y1):
    external=MeshBuilder('mat_metal_anodized_silver',base_color=(.22,.20,.17,1))
    for a,b in edges(g):
        d=b-a;l=np.linalg.norm(d);t=d/l;n=np.array([-t[1],t[0]])
        count=max(2,round(l/12.5));o=n*.54;out=(n[0],0,n[1]);levels=np.linspace(y0,y1,6)
        for i in range(count+1):
            p=a+d*i/count+o
            beam(external,xyz(p,y0),xyz(p,y1),out,.76,.66)
        for j in range(len(levels)-1):
            low,high=levels[j],levels[j+1]
            for i in range(count):
                p=a+d*i/count+o;q=a+d*(i+1)/count+o
                beam(external,xyz(p,low),xyz(q,high),out,.53,.46)
                beam(external,xyz(q,low),xyz(p,high),out,.53,.46)
            frame_box(external,a,b,high,.62,.55,.50)
        frame_box(external,a,b,y0,.65,.55,.50)
    m['exterior_braces']=external


def crown(m,g,s,body):
    height=s['height'];kind=s['type']
    if kind=='external-x':
        # Continuous mechanical louver band, visible in elevated reference.
        for a,b in edges(g):
            d=b-a;l=np.linalg.norm(d)
            wall(m['steel'],a,b,body,height-.42,-.16)
            count=max(1,round(l/5.5));t=d/l
            for i in range(count+1):
                p=a+d*i/count;frame_box(m['exterior_braces'],p-t*.22,p+t*.22,(height+body)/2,height-body,.24,.28)
            for y in np.arange(body+.3,height-.6,.38):frame_box(m['steel'],a,b,float(y),.09,.22,.14)
            frame_box(m['exterior_braces'],a,b,height-.25,.50,.4,.30)
        roof(m['roof'],g,height-.48)
    elif kind=='stepped-stone':
        roof_y=height-2.65
        for a,b in edges(g):
            wall(m['stone'],a,b,body,roof_y)
            frame_box(m['steel'],a,b,roof_y+.18,.18,1.05,.30)
            d=b-a;l=np.linalg.norm(d);t=d/l
            for i in range(max(1,round(l/3.6))+1):
                p=a+d*i/max(1,round(l/3.6));frame_box(m['steel'],p-t*.07,p+t*.07,roof_y-.65,1.30,.12,.22)
        roof(m['roof'],g,roof_y)
        # Owner identifies the exposed rooftop spire on California Street.
        pts=np.array(max(polys(g),key=lambda p:p.area).exterior.coords[:-1]);tip=pts[np.argmin(pts[:,1])]
        m['steel'].add_cylinder(tip[0],roof_y,tip[1],.105,.065,height-roof_y,segments=8,cap_bottom=True)
    else:
        for a,b in edges(g):wall(m['stone'],a,b,body,height)
        roof(m['roof'],g,height-.90)
    # Keep estimated small service equipment below the architectural top.
    if kind!='stepped-stone':
        c=max(polys(g),key=lambda p:p.area).representative_point();size=min(5.3,math.sqrt(g.area)*.14)
        m['concrete'].add_box(c.x,height-.55,c.y,size,.55,size*.65)


def build_tower(slug,s,parent,parts,ground):
    main_geo=parts[s['part']][0] if s['part'] else parent
    centroid=main_geo.centroid;enu=LocalENU(centroid.x,centroid.y)
    grade=round(ground.sample(centroid.x,centroid.y),3)
    p=local_geom(parent,enu,.09);g=local_geom(main_geo,enu,.09)
    local={k:local_geom(v[0],enu,.09) for k,v in parts.items()}
    m=materials(s['tint'],s['glass']);kind=s['type']
    if kind in ('white-grid','vertical-fins','broad-ribs'):
        m['stone']=MeshBuilder('mat_concrete_architectural',base_color=(*s['tint'],1))
    if kind=='external-x':
        m['stone']=MeshBuilder('mat_metal_anodized_silver',base_color=(.35,.35,.31,1))
    if slug in ('spear-tower','steuart-tower'):
        solid(m['concrete'],m['roof'],g,-2.8,0.)
        if slug=='spear-tower':
            shared=local[944977178].difference(sh.union_all([local[132238423],local[132238431]]))
            solid(m['concrete'],m['roof'],shared,-2.8,0.)
            podium(m,shared,0.,23.0,6)
    elif kind=='external-x':
        # Plaza roof is elevated by two stories; mapped level-two lobby core
        # below the cross-braced tower leaves the exterior public way open.
        core=local[1391009947]
        solid(m['concrete'],m['roof'],core,-2.8,6.9)
        for a,b in edges(g):
            d=b-a;l=np.linalg.norm(d)
            for i in range(1,max(2,round(l/14))):
                q=a+d*i/max(2,round(l/14));m['concrete'].add_box(q[0],2.5,q[1],1.0,9.7,1.0,cap_bottom=True)
        solid(m['concrete'],m['roof'],g,6.9,8.0)
    else:
        solid(m['concrete'],m['roof'],p,-2.8,0.)
        if slug in ('50-california-street','100-pine-center','388-market-street'):
            wing={'50-california-street':944093114,'100-pine-center':944025919,'388-market-street':23157722}[slug]
            count=2 if slug=='388-market-street' else 1
            podium(m,local[wing].difference(g),0.,count*4.7,count)
    base=8.0 if kind=='external-x' else 0.
    body=s['height']-s['crown'];floors=s['floors']
    first=5.7 if base==0 else 4.3
    ys=[base]+[base+first+(body-base-first)*k/(floors-1) for k in range(floors)]
    # Height transitions follow each mapped building part, not a guessed taper.
    prev=None
    for k in range(floors):
        floor_geom=g
        if kind=='stepped-stone':
            levels={260288451:5,1279447598:18,260288461:23,260288462:23}
            floor_geom=sh.union_all([local[i] for i,n in levels.items() if n>k])
            if prev is not None:
                terrace=prev.difference(floor_geom)
                if terrace.area>.15:
                    roof(m['roof'],terrace,ys[k]);
                    for a,b in edges(terrace):frame_box(m['steel'],a,b,ys[k]+.5,.14,.20)
            prev=floor_geom
        facade_floor(m,floor_geom,ys[k],ys[k+1],s,k,extra=kind!='vertical-fins')
    tower_top=prev if kind=='stepped-stone' else g
    if kind in ('vertical-fins','broad-ribs'):
        for a,b in edges(g):
            d=b-a;l=np.linalg.norm(d);t=d/l;count=max(1,round(l/s['bay']))
            for i in range(count+1):
                q=a+d*i/count;w=s['pier']*.72
                frame_box(m['stone'],q-t*w/2,q+t*w/2,(base+body)/2,body-base,.42,.11)
    if kind=='external-x':maritime_braces(m,g,base,body)
    crown(m,tower_top,s,body)
    path=REGION/'landmarks'/f'{slug}.glb';stats=write_glb(path,list(m.values()),scene_name=slug)
    if not 25000<=stats['triangles']<=160000 or stats['bytes']>8*1024*1024 or stats['primitives']>16:
        raise ValueError(f'{slug}: geometry budget {stats}')
    extent=max(math.hypot(x,z) for poly in polys(p) for x,z in poly.exterior.coords)
    print(slug,stats,flush=True)
    return {'lon':centroid.x,'lat':centroid.y,'baseAltM':grade,'extentRadiusM':round(extent+3,2)},stats


def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def register(results,tall):
    path=REGION/'landmarks/registry.json';reg=json.loads(path.read_text());existing={r['id']:r for r in reg['landmarks']}
    by_name={d['name']:d for d in tall['buildings']}
    for item in tall['buildings']:
        if item.get('existingLandmarkId'):
            existing[item['existingLandmarkId']]['tallBuildingRank']=item['rank']
            dossier_path=REGION/'building'/f'{item["existingLandmarkId"]}.json'
            dossier=json.loads(dossier_path.read_text())
            dossier['architecturalAudit']['tallBuildingRank']=item['rank']
            save(dossier_path,dossier)
    styles_path=REGION/'building/references/style-overrides.json';styles=json.loads(styles_path.read_text())
    correction_file=RAW/'metro/osm/reviewed-height-overrides.json'
    if correction_file.is_file():
        correction=json.loads(correction_file.read_text())['overrides'].get('260291408')
        if correction:
            styles['overrides'].setdefault('260291408',{}).update(correction)
    reviewed_path=REGION/'building/references/reviewed.json';reviewed=json.loads(reviewed_path.read_text())
    scouted_path=REGION/'building/references/scouted-references.json';scouted=json.loads(scouted_path.read_text())
    scouted_by_id={r['id']:r for r in scouted['landmarks']}
    for slug,(pose,stats) in results.items():
        s=SPECS[slug];source=by_name[s['name']];rank=source['rank'];replaces=[s['parent']]+([s['part']] if s['part'] else [])
        entry={'id':slug,'name':s['zh'],'nameEn':s['name'],'category':'tower','file':f'landmarks/{slug}.glb',**pose,
               'yawDeg':0,'scale':1.,'cutoutRadiusM':0,'replacesOsmIds':replaces,'heightM':s['height'],
               'tallBuildingRank':rank,'focusYawDeg':FOCUS_YAW[slug],'focusDistanceM':round(max(210.,s['height']*1.95)),
               'focusPitchDeg':14,'description':s['form'],'descriptionEn':s['verified'][0],
               'author':'TheWorld contributors (Codex)','generator':'pipeline/build_san_francisco_ferry_towers.py','license':'CC-BY-4.0'}
        if slug in ('spear-tower','steuart-tower'):
            entry['towerPartId']=f'way/{s["part"]}'
            entry['sharedPodiumId']='way/132238424'
        existing[slug]=entry
        refs=[]
        for photo,author,observation in s['photos']:
            refs.append({'license':'Reference-only; photographer rights retained, no texture or image redistribution','observation':observation,
                         'cameraView':'Actual professional architectural photo; camera altitude and capture date unpublished.',
                         'cameraHeightAGLM':None,'url':CT+s['ct'],'imageUrl':PHOTO+f'{photo}_500x650.jpg',
                         'author':author+' / Council on Vertical Urbanism','usage':'Architectural observation only; no photograph pixels reused.'})
        if slug in ('spear-tower','steuart-tower'):
            refs.append({'license':'CC BY-SA 4.0','observation':'August 2021 Bay Bridge elevated photo distinguishes the two independent white-grid towers, their relative heights and shoreward context.',
                         'cameraView':'Bridge-level camera 37.792044,-122.384560, bearing 292.5°, actual AGL unknown.','cameraHeightAGLM':None,
                         'url':OPEN_BAY,'author':'Pi.1415926535','date':'2021-08-07','usage':'Reviewed actual image in raw cache. No pixels redistributed.'})
        assumptions=['Roof slab, bay spacing, glass recess dimensions, service rooftop equipment and floor-to-floor divisions are exterior approximations derived from the observed details. Architectural total uses CVU source height; actual interior/engineering dimensions are not represented.',
                     'Exact OSM mapped building parts provide horizontal massing, in NAVD88 ground sample coordinates. Original geometric façades use shared PBR surfaces, not image textures.',
                     'No source confirms the exact luminaire positions or capture AGL; warm internal and entrance lighting is a controllable original approximation.']
        if slug in ('spear-tower','steuart-tower'):assumptions.append('Both independently identified physical towers claim the same outer OSM podium footprint, plus their own distinct tower part. The shared six-level mapped podium is modeled once by Spear Tower. Steuart has its own foundation and shaft, avoiding duplicate geometry.')
        if slug=='one-maritime-plaza':assumptions.append('Official SOM description confirms a raised two-storey plaza over garages and external X braces. The 8 m visual lobby elevation, brace bay dimensions and grade-to-crown interpretation are estimated; the exact lobby core footprint is OSM level-2 part 1391009947.')
        if slug=='388-market-street':assumptions.append('Figures differ between source summaries: CVU 114.3m/26 floors, OSM 118m/24 levels and owner 27 storeys. This rendition uses the primary CVU architectural measurement and models the seven visually differentiated upper residential floors.')
        dossier={'schemaVersion':'theworld.building-provenance/v1','buildingId':f'06075-{slug}','slug':slug,'tier':'LoD3-Hero','regionId':REGION.relative_to(REPO_ROOT).as_posix(),'adcode':'06075','name':s['zh'],'nameEn':s['name'],'category':'tower',
                 'location':{'crs':'EPSG:4326','lon':pose['lon'],'lat':pose['lat'],'baseAltM':pose['baseAltM'],'yawDeg':0,'cutoutRadiusM':0,'replacesOsmIds':replaces},
                 'architecturalAudit':{'officialName':s['name'],'architect':s['architect'],'architecturalHeightM':s['height'],'floors':s['floors'],'structuralSystem':s['verified'][0],
                    'tallBuildingRank':rank,'keyFeaturesVerified':s['verified'],'modelAssumptions':assumptions,
                    'referenceSources':[CT+s['ct'],f'https://www.openstreetmap.org/way/{s["parent"]}',*([f'https://www.openstreetmap.org/way/{s["part"]}'] if s['part'] else []),*s['extra']],
                    'photoReferences':refs,'nightLighting':{'signature':'Warm controllable interior-window and entrance lighting, individual fixture positions estimated.',
                    'supportedModes':['daily','asian_games','golden_gala','cyber_pulse'],'emissiveMaterials':['mat_glass_clear_structural','mat_led_accent_secondary']}},
                 'modelArtifact':{'file':f'landmarks/{slug}.glb'},'provenance':{'author':'TheWorld contributors (Codex)','generator':'pipeline/build_san_francisco_ferry_towers.py','skill':'.agent/skills/craft-landmark-lod3/SKILL.md','license':'CC-BY-4.0','verifiedAt':datetime.now(timezone.utc).isoformat()}}
        save(REGION/'building'/f'{slug}.json',dossier)
        keys=[];open_views=[];professional_views=[]
        for i,ref in enumerate(refs):
            key=f'{slug}-verified-{i+1}';keys.append(key)
            photo={'title':f'{s["name"]} – verified exterior photograph','artistHtml':ref['author'],'license':ref['license'],
                   'descriptionUrl':ref['url'],'thumbUrl':ref.get('imageUrl',ref['url']),
                   'discoveryMode':'professionalVisualReview' if ref['license'].startswith('Reference-only') else 'visualReview',
                   'observation':ref['observation'],'cameraView':ref['cameraView'],'cameraHeightAGLM':None}
            reviewed['photos'][key]=photo
            (professional_views if photo['discoveryMode']=='professionalVisualReview' else open_views).append(photo)
        reviewed['landmarkViews'][slug]=keys
        scouted_by_id[slug]={'id':slug,'name':s['zh'],'nameEn':s['name'],'lon':pose['lon'],'lat':pose['lat'],
                            'wikimediaCommonsPhotos':open_views,'professionalPhotoReferences':professional_views,
                            'streetViewScout':{'osmInspectionUrl':f'https://www.openstreetmap.org/?mlat={pose["lat"]}&mlon={pose["lon"]}',
                                               'mapillaryViewerUrl':f'https://www.mapillary.com/app/?lat={pose["lat"]}&lng={pose["lon"]}&z=17',
                                               'mapillaryApiImages':[]}}
        if slug not in ('spear-tower','steuart-tower'):
            override=styles['overrides'].setdefault(str(s['parent']),{})
            override.update({'heightM':s['height'],'heightSource':CT+s['ct'],'reference':CT+s['ct']})
        else:
            styles['overrides'].setdefault(str(s['parent']),{})['sharedTallTowerParts']=['way/132238423','way/132238431']
    reg['landmarks']=list(existing.values());save(path,reg);save(styles_path,styles)
    scouted['landmarks']=list(scouted_by_id.values());save(scouted_path,scouted);save(reviewed_path,reviewed)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--osm-pbf',type=Path,default=RAW/'planning/SanFrancisco.osm.pbf');parser.add_argument('--footprints',type=Path,default=RAW/'ferry-building/osm/ferry-building.zip');parser.add_argument('--only',choices=SPECS);parser.add_argument('--no-register',action='store_true');args=parser.parse_args()
    parents,parts=load_sources(args.footprints,args.osm_pbf)
    ground=RasterGrid(json.loads((RAW/'ferry-building/raster/ground.json').read_text()));tall=json.loads((RAW/'ferry-building/osm/tall.json').read_text());results={}
    for slug,s in SPECS.items():
        if not args.only or args.only==slug:results[slug]=build_tower(slug,s,parents[s['parent']][0],parts,ground)
    if not args.no_register:register(results,tall)


if __name__=='__main__':main()
