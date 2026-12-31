#!/usr/bin/env python3
"""Jiulongpo's bounded geographic extract and factual photographic review."""
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import quote
from build_region import RasterGrid
from gltf_util import REPO_ROOT

REGION_ID='asia/china/chongqing/chongqing/jiulongpo'
REGION=REPO_ROOT/REGION_ID
RAW=REPO_ROOT/'raw-sources/jiulongpo'
BOUNDS=[106.537,29.4821,106.551,29.4905]
LIGHT='https://sdj.alighting.com/Project/show/2641.html'
GOV='https://www.cq.gov.cn/ywdt/zwhd/qxdt/202401/t20240124_12858006.html'
MUSEUM='https://www.scfai.edu.cn/museum/zqddmsg/gywm.htm'
HERITAGE='https://www.cqjlp.gov.cn/zwxx/qxdt/202605/t20260519_15687510_jinglao.html'
SCHOOL='https://www.scfai.edu.cn/museum/gywm.htm'

def read(path):
    return json.loads(path.read_text())

def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')


def ext(title,source,url,obs,viewpoint,date=None):
    return dict(title=title,source=source,imageUrl=url,observation=obs,viewpoint=viewpoint,date=date,
                artistHtml='原发布方及其摄影者',license='公开可访问，许可未核实；仅用于事实观察，不分发影像。',
                cameraHeightAGLM=None,heightEvidence='图像及可取得元数据无可验证的离地高度。')


def main():
    dem=read(RAW/'raster/dem.json')
    ground=RasterGrid(read(RAW/'raster/ground.json'))
    cover=read(RAW/'raster/landcover.json')
    osm=dict(name='© OpenStreetMap contributors',license='ODbL-1.0',url='https://www.openstreetmap.org/copyright',
             source='https://download.geofabrik.de/asia/china/chongqing/chongqing-261230.osm.pbf',
             sha256='8012be8e31196de1d11da5da7b683a288507549630c1144654b6ae8d5130cb30',
             notes='Geofabrik 2026-12-30T21:21:26Z，建筑轮廓、道路、长江水域与中心线。')
    own=dict(name='TheWorld Contributors',license='CC-BY-4.0',url='https://github.com/TheWorldTheDream/TheWorldTheDream.github.io',
             notes='原创程序几何；考证照片仅记录事实观察与出处，未嵌入、分发图像或复刻壁画和投影作品。')
    attribution=[osm,*read(REPO_ROOT/'raw-sources/chongqing/overture/attribution.json'),dem['attribution'],cover['attribution'],own]
    def at(lon,lat):return round(ground.sample(lon,lat),2)
    def spawn(name,lon,lat,h,heading,pitch,**kw):
        return dict(name=name,lon=lon,lat=lat,altM=h,headingDeg=heading,pitchDeg=pitch,**kw)
    manifest=dict(schemaVersion='theworld.region/v1',id=REGION_ID,adcode='500107',
                  name='重庆市九龙坡区（黄桷坪 · 长江岸）',nameEn='Jiulongpo, Chongqing (Huangjueping and Yangtze Riverfront)',
                  description='黄桷坪山地、川美当代美术馆、原重庆发电厂和两座240米烟囱，沿长江岸眺望工业艺术景观。',
                  origin=dict(lon=106.544,lat=29.4863,altM=0),bounds=BOUNDS,
                  coordinateSystem=dict(frame='ENU-Y-UP',units='meters',crs='EPSG:4326',verticalDatum='EGM2008 orthometric'),
                  waterLevelM=169,maxShipOffsetM=20,attribution=attribution,
                  lighting=dict(glassGain=.10,facadeGain=.52,roadGain=.15,waterGlintGain=.23),
                  spawnPoints={
                    'overview':spawn('长江与黄桷坪工业艺术区',106.5371,29.4878,365,151,-6,distanceM=445),
                    'drone':spawn('黄桷坪江岸至川美山坡',106.542,29.4838,256,325,-16,endLon=106.5399,endLat=29.4896,endAltM=298),
                    'drive':spawn('杨九路黄桷坪正街',106.53758,29.48739,at(106.53758,29.48739)+.35,6,-4,endLon=106.5388976,endLat=29.4891692,endAltM=at(106.5388976,29.4891692)+.35),
                    'walk':spawn('川美校园入口附近',106.539133,29.48936,at(106.539133,29.48936)+1.6,11,2,endLon=106.5393753,endLat=29.4898563,endAltM=at(106.5393753,29.4898563)+1.6),
                    'cruise':spawn('长江水面 · 双子烟囱',106.5466904,29.4831288,169,277,10,endLon=106.5475988,endLat=29.4842495,endAltM=169),
                    'rafting':spawn('长江黄桷坪段中心线',106.5475988,29.4842495,169,18,0,endLon=106.5483284,endLat=29.4869019,endAltM=169),
                  })
    write(REGION/'manifest.json',manifest)
    photoName="Grafitti Street, Tuyajie, Jiulongpo, Huangjueping, Chongqing, People's Republic of China.jpg"
    filename=photoName.replace(' ','_')
    escaped=quote(filename)
    photos={'historic-street':dict(title='File:'+photoName,discoveryMode='visualReview',artistHtml='Davidmcbride',license='CC BY-SA 3.0',
                                descriptionUrl='https://commons.wikimedia.org/wiki/File:'+escaped,
                                thumbUrl='https://upload.wikimedia.org/wikipedia/commons/f/f5/'+escaped,
                                observation='2007年夜间地面全景：连续街沿多层住宅，矩形窗、平檐、沿街小店和玻璃橱窗、暖色招牌，局部有彩绘。仅参考街道尺度与建筑基底，不复刻壁画和商业招牌。',
                                date='2007-03-21',viewpoint='地面街道全景',cameraHeightAGLM=None,licenseUrl='https://creativecommons.org/licenses/by-sa/3.0/')}
    prefix='https://alighting-img1-1258245685.cos.ap-guangzhou.myqcloud.com/award/project/2026-1/'
    special={
      'pair-dawn':ext('照明工程图册，DJI_20250320064137_0017_D',LIGHT,prefix+'0_1768540717_DJI_20250320064137_0017_D-%E5%B7%B2%E5%A2%9E%E5%BC%BA-%E9%99%8D%E5%99%AA.jpg',
                      '双塔为细长锥形混凝土圆筒，顶部较细，共有五层以上环形平台。高段呈蓝白格栅发光，低段红色泛光；厂房屋顶为连续灰色长条屋面及两组方钢架锅炉房。','DJI航拍，向长江方向；离地高度未知','2025-03-20'),
      'pair-night':ext('照明工程图册，DJI_20250319192705_0044_D',LIGHT,prefix+'0_1768540030_DJI_20250319192705_0044_D-%E5%B7%B2%E5%A2%9E%E5%BC%BA-%E9%99%8D%E5%99%AA.jpg',
                     '双塔与厂区夜间相互映照，环向平台及顶部为独立发光段，近处锅炉房钢构和楼层轮廓灯可见。','DJI 夜间高位，朝厂区；离地高度未知','2025-03-19'),
      'factory-front':ext('照明工程图册，DJI_20250320063538_0003_D',LIGHT,prefix+'0_1768540706_DJI_20250320063538_0003_D.jpg',
                         '低位斜视厂房：横向带窗的矩形机房、两组开放式方钢架和锅炉弯管、高位斜廊、平台横纵杆及独立屋盖。轮廓红色 LED 包绕钢梁及窗檐。','DJI斜视，屋顶及侧立面清晰；离地高度未知','2025-03-20'),
      'factory-roof':ext('照明工程图册，DJI_20250319191906_0018_D',LIGHT,prefix+'0_1768540687_DJI_20250319191906_0018_D.jpg',
                        '厂区钢结构近景：独立钢架、多个高位设备管及层间平台，在钢架外沿和班台有明亮连续灯线。','DJI高位斜视，离地高度未知','2025-03-19'),
      'pair-ground':ext('重庆市政府公开报道照片',GOV,'https://www.cq.gov.cn/ywdt/zwhd/qxdt/202401/W020240124423867721190.jpg',
                       '低角度夜景，细长筒体、环向维护层与上部发光节段；两座原发电厂烟囱改造为双子塔。','地面或平台仰拍，离地高度未知','2024-01-24'),
      'museum-front':ext('九龙坡区政府历史建筑报道照片',HERITAGE,'https://imgcdnlc.cqliving.com/prod/res/33/202605/1779182963357_63.png?image_process=resize,w_1440',
                         '红褐色面砖、方形高耸中庭体量、低展厅平檐、深凹狭长窗及凹入玻璃门厅。门厅前有宽灰石阶梯，分段水平砖饰及深色顶收边。','地面入口正视','2026-05-19'),
      'museum-atrium':ext('四川美术学院当代美术馆官网横幅',MUSEUM,'https://www.scfai.edu.cn/museum/images/cqddmsg_banner2.png',
                          '通高中庭的内部照片有开敞上部采光。外部天窗形式未给出，模型采用低矮平顶天窗近似。','馆内仰视，离地高度未知'),
    }
    factoryIds=[1073035571,'f19c9db3-554a-402f-a9da-0e27239010f7','7ea626ed-ae4d-42ee-aec9-d2c42e6d74a3','5a18f00d-13af-4509-ad2d-bbd58b8568c3','eedfab35-becb-4176-a687-880a325f9aaa','d0b66893-c7fa-41c0-bf54-8e9d13194a2f','3e7b36f1-5cfb-4ac7-84a2-47052ebd3837','6e09fcfa-2f5a-42b5-9727-f8a6c7840c5e']
    entries=[
      dict(id='power-chimney-northeast',name='原重庆发电厂东北烟囱（双子塔）',nameEn='Former Chongqing Power Plant Northeast Chimney',
           lon=106.5397061,lat=29.4840918,heightM=240,modelAxisDeg=0,replacesOsmIds=[6636006602],
           description='240米锥形混凝土原烟囱，环形平台、外梯及高段通透LED点阵格栅。',focusYawDeg=-135,focusDistanceM=420,focusPitchDeg=10,category='industrial'),
      dict(id='power-chimney-southwest',name='原重庆发电厂西南烟囱（双子塔）',nameEn='Former Chongqing Power Plant Southwest Chimney',
           lon=106.5382431,lat=29.4828795,heightM=240,modelAxisDeg=0,replacesOsmIds=[6636006611,'889428fa-614c-4b9b-a2a4-04ceeea0160f'],
           description='独立的第二座240米原烟囱，维护平台及影院式投影照明设施改造。',focusYawDeg=-135,focusDistanceM=420,focusPitchDeg=10,category='industrial'),
      dict(id='former-power-station',name='原重庆发电厂厂房（重庆美术公园工业遗存）',nameEn='Former Chongqing Power Station Industrial Halls',
           lon=106.53895,lat=29.48479,heightM=47,modelAxisDeg=-23,replacesOsmIds=factoryIds,
           description='原发电机房长条屋面、双组钢结构锅炉框架、粗弯管、运料斜廊、辅助厂房与夜间轮廓灯。',
           focusYawDeg=-150,focusDistanceM=220,focusPitchDeg=24,extentRadiusM=200,category='industrial'),
      dict(id='chongqing-museum-contemporary-art',name='重庆当代美术馆（四川美术学院黄桷坪陈列馆）',nameEn='Chongqing Museum of Contemporary Art, Huangjueping',
           lon=106.5379575,lat=29.4898039,heightM=19.07,modelAxisDeg=-33,replacesOsmIds=[543831929],
           description='红砖低展厅围绕方形高耸中庭，真实凹进窗洞、水平砖饰、玻璃入口与石台阶。',
           focusYawDeg=145,focusDistanceM=96,focusPitchDeg=13,category='civic')]
    for item in entries:
        item.update(file=f"landmarks/{item['id']}.glb",baseAltM=at(item['lon'],item['lat']),cutoutRadiusM=0,scale=1,yawDeg=0,
                    author='TheWorld Contributors',license='CC-BY-4.0',generator='pipeline/build_chongqing_jiulongpo_landmarks.py')
    write(REGION/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=REGION_ID,landmarks=entries,attribution=attribution))
    viewmap={entries[0]['id']:['pair-dawn','pair-night','pair-ground'],entries[1]['id']:['pair-dawn','pair-night','pair-ground'],
             entries[2]['id']:['factory-front','factory-roof','pair-dawn'],entries[3]['id']:['museum-front','museum-atrium']}
    for item in entries:
        slug=item['id']
        audit=dict(officialName=item['name'],officialNameEn=item['nameEn'],architecturalHeightM=240 if slug.startswith('power-chimney') else None,
                   floors=None,photoReferences=[special[k] for k in viewmap[slug]],nightLighting=dict(supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],
                   emissiveMaterials=['mat_led_accent_primary','mat_led_accent_secondary','mat_glass_clear_structural']))
        if slug.startswith('power-chimney'):
            node=item['replacesOsmIds'][0]
            audit.update(structuralSystem='原煤电厂锥形钢筋混凝土烟囱及外伸维护平台。',
                         heightNote='重庆市政府公开资料明确两塔均为240米，1984年、1994年各建成一座。未找到年份与东北/西南塔的可靠对应关系。',
                         keyFeaturesVerified=['双塔均高240米，属原重庆发电厂保留结构。','照片确认圆形下粗上细的筒身及环向维护平台。承建方披露22、90、140、190、233米维护层实际灯具高度。','90米以上为超过90%透空率的 LED 格栅，低段投影。'],
                         referenceSources=[GOV,LIGHT,f'https://www.openstreetmap.org/node/{node}'],
                         modelingNotes='按 OSM 烟囱节点落位、DEM 地面估计定基座，半径和锥形剖面由实景照片比例估算。格栅用真实分离细杆和发光段，投影内容未复制。东北节点位于旧出渣房多边形中，厂房模型分段保留该外围低体量并为烟囱留空。西南节点由原 Overture 轮廓替换。')
            audit['nightLighting'].update(signature='高段独立蓝白色 LED 格栅点阵，平台及底部暖光，实际低段投影用简化灯具呈现。',evidence='施工方公开照明奖项目文本与2025年夜景图册。')
        elif slug=='former-power-station':
            audit.update(structuralSystem='矩形混凝土原机房，钢筋混凝土及钢构锅炉框架、连廊、管道和设备。',
                         keyFeaturesVerified=['高位照片可见长条低灰色机房屋面带两个独立突起条带；机房立面为上下深凹横窗。','双锅炉钢架平台和横向维护步道，方形顶部独立屋盖、上部弯曲风道及降低的运料连廊。','照明工程夜景为主机房与钢架沿梁水平轮廓灯，立面部分红色泛光。'],
                         referenceSources=[GOV,LIGHT,'https://www.openstreetmap.org/way/1073035571','https://doi.org/10.5281/zenodo.8174931'],
                         heightNote='厂房没有取得测绘高度，主机房约22米、钢构设备最高49.06米是照片尺度估算。',
                         modelingNotes='依照片比例及 OSM/Overture 可识别厂区轮廓估计机房、框架与辅助设备位置，保持实际工业屋面、钢架、管道和廊道形态。老出渣房标注覆盖东北烟囱点，采用分段围合低体量与中央留空近似，并记录被替换足迹；辅助体量高度及精确边线未测绘。')
            audit['nightLighting'].update(signature='根据公开夜景，在梁边、窗檐、廊边设置独立轮廓灯。',evidence='施工方公开工程照片。')
        else:
            audit.update(structuralSystem='低层砌体饰面矩形展厅及通高中央中庭，外围红褐色砖墙、狭长窗及宽入口。',
                         keyFeaturesVerified=['川美馆史记载该馆前身1984年建成，2001年重新开放，建筑面积约7800平方米、7个展厅。','区政府照片显示中庭塔体红褐砖平墙与深色顶沿、低层水平檐、深凹竖向窗、横向砖饰。','入口大片玻璃门厅凹入红砖框架，下设宽石台阶。'],
                         referenceSources=[MUSEUM,SCHOOL,HERITAGE,'https://www.openstreetmap.org/way/543831929'],
                         heightNote='馆体中央高体量约19米、低展厅6.5米为照片和OSM平面比例估算，无测绘高度。',
                         modelingNotes='十字形 OSM 轮廓近似分解为四翼及高方形中庭。窄窗、凹入门厅、阶梯和砖饰确认；入口方位与分翼局部尺度以及屋顶采光形态为估计。没有内部展馆及墙面字样复制。')
            audit['nightLighting'].update(signature='仅在入口设置暖色独立檐下灯，夜景灯位尚未实地核实。',evidence='入口图片可见檐底灯孔，实际夜间配光未知。')
        write(REGION/'building'/f'{slug}.json',dict(architecturalAudit=audit))
    write(REGION/'building/references/reviewed.json',dict(
        usage='历史Commons照片与政府、学校、照明承建方的公开照片用于建筑外观事实考证。原影像不打包分发，所有模型由原创几何生成。',
        photos=photos,externalReferencePhotos=special,landmarkViews={},landmarkExternalViews=viewmap,overrides={}))
if __name__=='__main__':main()
