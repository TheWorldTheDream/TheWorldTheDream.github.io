#!/usr/bin/env python3
"""Audit and rebuild Chongqing's >100 m source footprints without touching terrain/roads.

Run from the repository root after the ordinary district and city compilation.
Requires NumPy and Shapely. The input snapshots are pinned in metro/provenance.json.
"""
from collections import Counter
from pathlib import Path
import hashlib
import math
import zipfile

from build_region import (LocalENU, _infer_building_height, _clean_ring, _ring_signed_area_xz,
                          _det_hash01, RasterGrid, build_buildings_lods)
from build_chongqing_metro_context import CITY, METRO, RAW, DISTRICTS, layer, district_footprints, apply_stadium_grading
from build_shanghai_metro_context import (MeshENU, read, save, digest, raster_grids, footprint,
                                         assign_districts, partition, district_variants)

OSM = 'https://www.openstreetmap.org/way/'
WFC = 'https://commons.wikimedia.org/wiki/File:Chongqing_World_Financial_Center%2C_July2019%28edit%29.jpg'
CBD = 'https://commons.wikimedia.org/wiki/File:Jiangbei_District_20240722.jpg'
RES = 'https://commons.wikimedia.org/wiki/File:来福士望向江北嘴.jpg'
LANDSEA = 'https://www.kpf.com/news/retail-podium-opens-at-mixed-use-chongqing-100'
GUOHAO = 'https://18t-mansion.cn/product.php'
CTBUH = 'https://www.skyscrapercenter.com/index.php/city/chongqing'

# Observation parameters, not downloaded textures. Unknown exact details are
# recorded in the generated audit rather than treated as photo-verified features.
# Each tuple of section data describes end height fraction/start scale/end scale.
LANDSEA_PROFILE = dict(kind='curtain', glassTint='sky', sections=[[.30,1,1],[.73,1,.88],[1,.88,.68]],floors=98)
WFC_PROFILE = dict(kind='curtain', glassTint='sky', mechanicalBands=[.26,.49,.72],crown='faceted',floors=72)
REFERENCES = {
    '1379102418': ('陆海国际中心', LANDSEA_PROFILE, [LANDSEA,'https://www.forcitis.com/about/news/55','https://zfcxjw.cq.gov.cn/zwxx_166/jdtp/202504/t20250410_14510592.html'], '弧形银蓝玻璃、曲面随高度内收、成对幕墙单元；冠部曲率近似。'),
    '1379102419': ('陆海国际中心181米副塔',dict(kind='curtain',glassTint='charcoal',floors=38),[LANDSEA,'https://en.cscec.com/CompanyNews/CorporateNews/202207/3548379.html'],'副塔为较矮深蓝灰玻璃办公体量。'),
    '1314075403': ('重庆环球金融中心',WFC_PROFILE,[WFC,'https://www.worthyland.com/index.php?a=type&c=article&tid=12'],'冷蓝玻璃、三条深色设备层、角切玻璃塔冠。'),
    '1339048867': ('天和国际中心',dict(kind='curtain',glassTint='charcoal',sections=[[.82,1,1],[1,1,.92]],floors=64),['https://www.skyscrapercenter.com/building/concord-international-centre/14604','https://kknews.cc/zh-hk/design/rpzpojv.html'],'CTBUH 建筑高290米；深灰玻璃和几何塔冠。'),
    '704026256': ('英利国际金融中心',dict(kind='curtain',glassTint='teal',sections=[[.72,1,1],[.87,.95,.95],[1,.86,.80]],floors=58),['https://links.sgx.com/FileOpen/Ying%20Li%20-%20Annual%20Report%20FYE20251231.ashx?App=Announcement&FileID=883668#page=11','https://en.wikipedia.org/wiki/Yingli_Tower'],'蓝绿色玻璃、分段退台及竖向冠顶。'),
    '486221582': ('海航保利国际中心',dict(kind='curtain',glassTint='teal',sections=[[.7,1,1],[1,1,.96]],floors=61),['https://megaconstrucciones.net/?construccion=chongqing-poly-tower','https://en.wikipedia.org/wiki/Chongqing_Poly_Tower'],'圆弧轮廓和连续蓝灰玻璃幕墙。'),
    '1430534886': ('重庆世界贸易中心塔身',dict(kind='curtain',glassTint='sky',spireM=21.1,floors=60),['https://zh.wikipedia.org/wiki/重庆世界贸易中心'],'子轮廓为主体262米、建筑总高283.1米；屋面与尖顶分开。'),
    '1479510814': ('解放碑新华中心',dict(kind='curtain',glassTint='sky',sections=[[.80,1,1],[1,1,.90]],floors=63),['https://cq.people.com.cn/BIG5/n2/2025/1013/c365412-41378877.html',CTBUH],'300米书页形折叠立面；用渐收折面近似。'),
    '464928512': ('联合国际大厦',dict(kind='curtain',glassTint='charcoal'),[OSM+'412612158'],'源建筑部件确认287米，云端之眼观景台位于同一轮廓；立面色为估计。'),
    '412612151': ('解放碑威斯汀酒店',dict(kind='curtain',glassTint='neutral',shaftScale=.60,podiumM=15,floors=55),['https://www.switch-asia.eu/site/assets/files/2288/energy_performance_contract_cases_in_chongqing.pdf#page=17'],'245.3米、55层酒店；父轮廓含裙房，塔身范围近似。'),
    '1309512033': ('复星国际中心',dict(kind='curtain',glassTint='sky',shaftScale=.66,podiumM=15,sections=[[.72,1,1],[1,1,.86]]),['https://m.sidd.com.cn/yanjie/1010.html'],'山形折线玻璃及零售裙房；资料约200米、OSM213米，保留源高度并标注差异。'),
    '412612144': ('重庆时代广场',dict(kind='stone-office',glassTint='neutral',shaftScale=.62,podiumM=15),['https://bbs.zol.com.cn/dcbbs/d33987_11752.html'],'解放碑照片可辨立面石材分格及商业裙房；塔身位置尺度近似。'),
    '486221622': ('中国农业银行重庆市分行',dict(kind='stone-office',glassTint='sky',shaftScale=.65,podiumM=12),[CBD,OSM+'486221622'],'江北嘴办公楼与较大裙房组合，上部尺度近似。'),
    '584541733': ('华宇广场合并轮廓',dict(kind='residential',glassTint='neutral',shaftScale=.34,podiumM=12),['https://house.leju.com/cq/26844/xinxi/','https://www.thepaper.cn/newsDetail_forward_32599944'],'资料说明该广场为多楼综合体，源仅有合并轮廓；保留裙房和保守体量示意，独立塔楼位置/数量未核实。'),
    '584541717': ('南开苑B区',dict(kind='residential',glassTint='neutral',shaftScale=.76,podiumM=7),['https://m.fang.com/xiaoqu/cq/3110878970.html'],'住宅约32层；源平面较长，收进尺度近似。'),
    '1133763612': ('平伟国际商业中心T1',dict(kind='curtain',glassTint='charcoal',floors=65),[CBD],'江北嘴照片中蓝灰深色玻璃金融塔林，单塔窗格近似。'),
    '486221628': ('重庆农村商业银行大厦',dict(kind='curtain',glassTint='sky',floors=42),[CBD],'江北嘴实际照片的蓝灰金融塔林；楼体幕墙分格近似。'),
}
for oid in ('1374780313','1374780314','1374780315','1374780316'):
    REFERENCES[oid] = ('国浩·18T住宅塔楼',dict(kind='residential-glass',glassTint='teal',frameMaterial='bronze',sections=[[.5,.97,1],[1,1,1.015]]),[GUOHAO,'https://cq.cri.cn/2022-01-07/bbc0793a-9c33-d4b8-aeb1-625fdb92c751.html'],'大面积Low-E玻璃、银金铝板横向边缘，楼层随高度微变；精确扭转和窗格未测。')
for oid in ('704006928','704006926','486221605'):
    REFERENCES[oid] = ('日月光中心住宅塔楼',dict(kind='residential',glassTint='neutral'),['https://zh.wikipedia.org/wiki/日月光中心广场_(重庆)'],'日月光上盖超高住宅，按真实独立足迹；未逐面核实窗色。')
for oid in ('1133763614','1133763615','1133763611','1133763613','1133763610','1133763609'):
    REFERENCES[oid] = ('江北嘴金融塔楼',dict(kind='curtain',glassTint='sky'),[CBD],'江北嘴区域实景为蓝灰玻璃办公塔楼，具体窗格与楼冠估计。')
for oid in ('673531495','673531496','673531497','673531498'):
    REFERENCES[oid] = ('荣鼎国际塔楼（位置匹配）',dict(kind='residential',glassTint='neutral',floors=33),['https://cq.zu.anjuke.com/gfangyuan/4862011760387073'],'附近住宅资料显示四栋、33层，源商业标签和200米与层数冲突，保留源200米作为待核高度。')

HEIGHTS = {'1314075403':(339.0,'https://www.worthyland.com/index.php?a=type&c=article&tid=12'),
           '1339048867':(290.0,'https://www.skyscrapercenter.com/building/concord-international-centre/14604'),
           '1430534886':(283.1,'https://zh.wikipedia.org/wiki/重庆世界贸易中心'),
           '412612151':(245.3,'https://www.switch-asia.eu/site/assets/files/2288/energy_performance_contract_cases_in_chongqing.pdf#page=17')}


def profiles_and_audit(buildings, owners, styles, grids):
    dem, ground, _ = grids
    enu=LocalENU(106.51,29.61)
    registries={slug:read(CITY/slug/'landmarks/registry.json')['landmarks'] for slug in DISTRICTS}
    replaced={str(oid):(slug,lm) for slug,lms in registries.items() for lm in lms for oid in lm.get('replacesOsmIds',[])}
    audit=[]; changes={}
    for key,feature in buildings.items():
        p=feature['properties'];oid=str(key[1]);lon,lat=key[2:]
        points=_clean_ring(feature['geometry']['coordinates'][0],enu,min_dist=.9)
        area=abs(_ring_signed_area_xz(points));ov=dict(styles.get(oid,{}))
        if area<18:continue
        original,source=_infer_building_height(p,oid,lon,lat,area,dem,ground.arr)
        if original<=100 and ov.get('heightSource') and isinstance(ov.get('heightM'),(float,int)): original,source=ov['heightM'],'reference'
        # Always recognize the matching WTCC parent as a podium on repeat runs.
        if oid=='64902246': original=262.;source='osm'
        if original<=100:continue
        source_height=original;district=owners.get(key);name=p.get('name') or f'OSM {oid}'
        item={'sourceId':oid,'sourceUrl':OSM+oid,'name':name,'centroid':[lon,lat],'district':district,
              'sourceHeightM':round(source_height,2),'heightBasis':'height tag' if p.get('height') else 'levels × typical floor height' if p.get('building:levels') else source,
              'footprintAreaM2':round(area,1)}
        if oid in replaced:
            slug,lm=replaced[oid];item.update(status='existing-landmark',asset=f'{slug}/{lm["file"]}',landmarkId=lm['id'],
                note='水晶连廊为非独立建筑结构' if oid=='661717188' else '已有实景考证高模覆盖')
            audit.append(item);continue
        if oid=='64902246':
            changes[oid]={**ov,'heightM':18.0,'heightSource':'WTCC parent/child overlap; modeled podium height estimate',
                'archetype':'commercial_mall','facadeMaterial':'mat_facade_retail_podium','reference':OSM+'1430534886'}
            item.update(status='podium-parent',modelHeightM=18.0,duplicateOf='1430534886',note='同一世贸大厦主体与裙房父轮廓；283.1米子轮廓独立精修，裙房18米为近似。')
            audit.append(item);continue
        if oid in REFERENCES:
            name,profile,refs,note=REFERENCES[oid];profile=dict(profile);evidence='building-or-area-reference'
        else:
            btype=p.get('building','yes'); levels=p.get('building:levels');facade=ov.get('facadeMaterial','')
            # 32–37-storey anonymous towers in residential groups are treated
            # as apartment blocks unless tags identify business use.
            residential=btype in ('apartments','residential') or 'residential' in facade or (btype=='yes' and levels and float(levels)<=40 and original<130)
            stone_office='office_stone' in facade
            kind='residential' if residential else 'stone-office' if stone_office else 'curtain'
            tint={'mat_glass_curtain_sky':'sky','mat_glass_curtain_teal':'teal','mat_glass_curtain_charcoal':'charcoal','mat_glass_curtain_gold':'gold'}.get(facade,'neutral' if residential else 'sky')
            profile=dict(kind=kind,glassTint=tint)
            refs=[OSM+oid];note='依据足迹、楼层和用途进行材质及构件近似；缺少该栋逐面实景照片，颜色与冠顶待核。';evidence='source-typology-estimate'
        model_height,height_source=HEIGHTS.get(oid,(original,None))
        if height_source: ov.update(heightM=model_height,heightSource=height_source)
        if p.get('building:levels') and 'floors' not in profile:profile['floors']=int(float(p['building:levels']))
        if profile['kind']=='residential':
            # Neighboring tagged apartment blocks share plausible warm stone
            # with slight deterministic tint differences, rather than random gold glass.
            variation=_det_hash01(str(round(lon,3))+':'+str(round(lat,3)))
            profile.setdefault('wallTint',[round(v,3) for v in (.86+variation*.11,.81+variation*.10,.74+variation*.09)])
        profile['phase']=round(_det_hash01(oid)*math.tau,4)
        changes[oid]={**ov,'highRiseRefinement':profile}
        item.update(name=name,status='refined',modelHeightM=round(model_height,2),profile=profile,
                    evidence=evidence,referenceUrls=refs,notes=note,viewpoint='公开实景/建筑资料；拍摄高度未证实，地理与立面参数近似。')
        audit.append(item)
    return changes,sorted(audit,key=lambda item:(-item['sourceHeightM'],item['sourceId']))


def update_district(slug,manifest,features,styles):
    folder=CITY/slug; raw=RAW.parents[1]/slug/'raster'
    dem,ground,cover=(RasterGrid(read(raw/f'{name}.json')) for name in ('dem','ground','landcover'))
    o=manifest['origin'];path=folder/'building/references/style-overrides.json';payload=read(path)
    updated={oid:style for oid,style in styles.items() if oid in {str(footprint(f)[1]) for f in features}}
    payload['overrides'].update(updated);save(path,payload)
    low,mid,stats=build_buildings_lods(folder/'buildings/low.glb',folder/'buildings/mid.glb',features,dem,ground.arr,cover,
        LocalENU(o['lon'],o['lat']),manifest['bounds'],folder/'landmarks/registry.json',path,region_cfg={**manifest, "preserveSourceInventory": True})
    old=manifest['stats']; assert stats['buildingsLow']==old['buildingsCount'], (slug,stats,old)
    assert stats['buildingsMid']+stats['landmarkCutouts']==stats['buildingsLow'], (slug,stats)
    old.update(buildingsMidCount=stats['buildingsMid'],landmarkCutouts=stats['landmarkCutouts'])
    old.update(heightSources=stats['heightSources'],buildingArchetypes=stats['archetypes'],maxBuildingHeightM=stats['maxHeightM'],
               refinedHighRiseCount=len(stats.get('refinedHighRiseIds',[])),unmodeledOver100mCount=stats['unmodeledOver100mCount'])
    for k,value in [('buildingsLow',low),('buildingsMid',mid)]:
        old['bytes'][k]=value['bytes'];old['triangles'][k]=value['triangles']
    manifest['buildId']='v5-'+digest(folder/'buildings/mid.glb')[:12]
    save(folder/'manifest.json',manifest)
    local_audit={oid for oid in stats.get('refinedHighRiseIds',[])};print(slug,len(local_audit),mid,flush=True)
    return local_audit


def main():
    manifest=read(CITY/'metro.json');ledger=read(CITY/manifest['provenance'])
    grids=raster_grids(RAW);apply_stadium_grading(RAW,grids[1]);dem,ground,cover=grids
    with zipfile.ZipFile(RAW/'corridor.zip') as archive: buildings={footprint(f):f for f in layer(archive,'building')['features']}
    keys,_=district_footprints(RAW,buildings);districts={slug:read(CITY/slug/'manifest.json') for slug in DISTRICTS}
    owners,kept,removed,_,styles=assign_districts(buildings,districts,city=CITY,district_keys=keys)
    changes,audit=profiles_and_audit(buildings,owners,styles,grids)
    completed=set()
    for slug in DISTRICTS:
        if not any(str(key[1]) in changes for key in keys[slug]):continue
        completed.update(update_district(slug,districts[slug],[buildings[key] for key in keys[slug]],changes))
    variants=district_variants(RAW,kept,districts,removed,grids,city=CITY,building_config={"preserveSourceInventory":True})
    for slug,entry in variants.items():
        path=METRO/'districts'/f'{slug}-low.glb';path.write_bytes((RAW/path.name).read_bytes());entry['buildings']['low']='../'+path.relative_to(CITY).as_posix()
    manifest['districtLayers']=variants;ledger['districtVariants']=variants
    styles.update(changes);style_path=RAW/'district-styles.json';save(style_path,{'overrides':styles})
    parts=partition(manifest['bounds'],buildings,owners,[],[],cols=4,rows=10)
    tiles={tile['id']:tile for tile in manifest['contextTiles']}
    for part in parts:
        if not any(str(footprint(f)[1]) in changes for f in part['buildings']):continue
        tile=tiles[part['id']];o=tile['origin'];frame=MeshENU(o['lon'],o['lat']);bounds=part['bounds'];layers=tile['layers']['buildings']
        low_path=CITY/layers['low'];mid_path=low_path.with_name('mid.glb')
        low,_,summary=build_buildings_lods(low_path,None,part['buildings'],dem,ground.arr,cover,frame,bounds,
                    low_path.parent.parent/'landmarks/registry.json',style_path,region_cfg={"preserveSourceInventory":True},low_only=True)
        _,mid,details=build_buildings_lods(None,mid_path,part['outside'],dem,ground.arr,cover,frame,bounds,
                    mid_path.parent.parent/'landmarks/registry.json',style_path,region_cfg={'contextRefinedOnly':True,'preserveSourceInventory':True})
        assert summary['buildingsLow']==tile['stats']['buildingsCount'] and details['buildingsMid']==tile['stats']['contextBuildingsCount']
        layers['mid']=mid_path.relative_to(CITY).as_posix();stats=tile['stats'];stats['heightSources']=summary['heightSources'];stats['maxBuildingHeightM']=summary['maxHeightM']
        stats['triangles'].update(low=low['triangles'],mid=mid['triangles']);refined=details.get('refinedHighRiseIds',[]);stats['refinedHighRiseCount']=len(refined)
        completed.update(refined);print(part['id'],len(refined),mid,flush=True)
        for asset in audit:
            if asset['sourceId'] in refined:asset['asset']=layers['mid']
    for asset in audit:
        if asset['status']=='refined' and asset.get('district'):asset['asset']=f'{asset["district"]}/buildings/mid.glb'
    expected={item['sourceId'] for item in audit if item['status']=='refined'}
    if completed!=expected:raise ValueError(f'High-rise coverage mismatch: missing {expected-completed}, unexpected {completed-expected}')
    for asset in audit:
        if asset.get('asset'):asset['sha256']=digest(CITY/asset['asset'])
    counts=Counter(a['status'] for a in audit)
    report={'schemaVersion':'theworld.high-rise-refinement/v1','thresholdExclusiveM':100,'scope':'Published Chongqing metropolitan footprint corpus, not the entire municipality',
            'sourceSnapshotSHA256':digest(RAW/'corridor.zip'),'method':'Screen every valid source footprint using the same height inference as the compiler. Compare source parent/child overlaps and existing landmark cutouts. Individually parametric window reveals, frame geometry, facade colors, base and rooftop volumes; preserve image-free shared PBR materials. References-only images are not redistributed.',
            'counts':dict(counts),'entries':audit}
    audit_path=METRO/'high-rise-refinement.json';save(audit_path,report)
    for slug in DISTRICTS:
        district_entries=[item for item in audit if item.get('district')==slug]
        if district_entries:
            save(CITY/slug/'building/references/high-rise-refinement.json',{'schemaVersion':report['schemaVersion'],'sourceSnapshotSHA256':report['sourceSnapshotSHA256'],'entries':district_entries})
    # Track the exact resulting context layer paths and checksums. Terrain,
    # water and roads are kept byte-identical to the previous verified build.
    paths={uri for tile in tiles.values() for layer in tile['layers'].values() for uri in (layer.values() if isinstance(layer,dict) else [layer])}
    paths.update(f'metro/districts/{slug}-{lod}.glb' for slug in variants for lod in ('low','mid'))
    ledger['artifacts']={uri:{'bytes':(CITY/uri).stat().st_size,'sha256':digest(CITY/uri)} for uri in sorted(paths)}
    ledger['highRiseRefinement']={'path':audit_path.relative_to(CITY).as_posix(),'sha256':digest(audit_path),'counts':dict(counts)}
    ledger['stats']['refinedHighRiseCount']=len(completed)
    for key in ('districtBuildingsMidCount','landmarkCutouts'):
        stat_key='buildingsMidCount' if key=='districtBuildingsMidCount' else key
        total=sum(variants.get(slug,{}).get('stats',{}).get(stat_key,d['stats'][stat_key]) for slug,d in districts.items())
        manifest['stats'][key]=ledger['stats'][key]=total
    save(CITY/manifest['provenance'],ledger)
    heights=Counter();[heights.update(tile['stats']['heightSources']) for tile in tiles.values()]
    manifest['stats'].update(refinedHighRiseCount=len(completed),heightSources=dict(heights),maxBuildingHeightM=max(t['stats']['maxBuildingHeightM'] for t in tiles.values()),contextBytes=sum(a['bytes'] for a in ledger['artifacts'].values()))
    manifest['highRiseRefinement']=audit_path.relative_to(CITY).as_posix();manifest['buildId']='metro-'+digest(CITY/manifest['provenance'])[:12];save(CITY/'metro.json',manifest)
    print('Completed',dict(counts),flush=True)

if __name__=='__main__':main()
