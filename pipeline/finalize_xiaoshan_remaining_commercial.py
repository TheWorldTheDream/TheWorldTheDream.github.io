#!/usr/bin/env python3
"""Attach independently checked source evidence to the three Xiaoshan geometry patches."""
from pathlib import Path
import json,math,struct
from gltf_util import REPO_ROOT
from sync_building_provenance import inspect_glb_provenance
P=REPO_ROOT/'raw-sources/xiaoshan/review-yuzhong';REGION=REPO_ROOT/'asia/china/zhejiang/hangzhou/xiaoshan'

def load(p):return json.loads(p.read_text())
def save(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')

def commons(title,observed):
    if title=='Facade of Hangzhou Aoti InCity, 202607.jpg':p=load(P/'aoti-commons.json');src='https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fc/Facade_of_Hangzhou_Aoti_InCity%2C_202607.jpg/1280px-Facade_of_Hangzhou_Aoti_InCity%2C_202607.jpg'
    else:
        p=load(P/'commercial-commons-meta.json');src=next(x[2] for x in load(P/'commercial-commons-downloads.json') if x[1]==title)
    v=next(v for v in p['query']['pages'].values() if v['title']=='File:'+title)['imageinfo'][0];e=v['extmetadata'];dt=e['DateTimeOriginal']['value'];author='Benteds' if '202606' in title or '202607' in title else 'Huandy618'
    return {'descriptionUrl':v['descriptionurl'],'url':v['descriptionurl'],'imageUrl':src,'originalUrl':v['url'],'author':author,'license':e['LicenseShortName']['value']+'；仅视觉参考，照片不写进GLB或仓库。','captureDate':dt,'dateEvidence':'Wikimedia Commons作者原创作品及描述中的实拍日期；2025组照片画面同时有原始日期时间水印。','cameraHeightAGLM':None,'viewHeightEvidence':'街面或现场相机视角。没有精确相机离地高度记录，未宣称≤100m。','observation':observed}

def unresolved(name,author,observation):
    row=next(x for x in load(P/'photos.json') if x['file']==name)
    return {'descriptionUrl':row['page'],'url':row['page'],'imageUrl':row['url'],'author':author,'license':'摄影者权利保留，仅视觉观察，不复制图片。','captureDate':None,'dateEvidence':'来源于2025/2026刊载资料；公开图片未提供摄制日期或EXIF，日期政策下待核验。','cameraHeightAGLM':None,'viewHeightEvidence':'高位城市斜视图，拍摄高度及确切AGL未知。','observation':observation}

def model_peaks(path):
    b=path.read_bytes();size=struct.unpack_from('<I',b,12)[0];doc=json.loads(b[20:20+size]);acc=[doc['accessors'][p['attributes']['POSITION']] for m in doc['meshes'] for p in m['primitives']]
    return round(min(i['min'][1] for i in acc),3),round(max(i['max'][1] for i in acc),3)

def main():
    data=load(P/'three-geometry-patch.json')
    evidence={
    'aoti-impression-city':dict(architect='PHA湃昂国际建筑设计顾问有限公司；景观设计LCO',floors='地上6层、B1山姆；38m级屋面高度为照片和层数估算，无正式实测高度。',description='采用真实曲线不规则商场足迹，白色波形斜缝金属立面、深色玻璃开口、两层通透商业入口、六层屋顶采光构架与高层景观跑道。',en='Irregular source footprint, curved pale aluminum facade, diagonal panel joints, broad glass entrance, glazed roof canopy and rooftop running track. Sams Club is a tenant within the same actual building.',
      features=['2025-01-19实际多视角与2026-07官网照显示白色波形铝板壳体、细密倾斜接缝、斜向深色开口、连续低层玻璃入口，以及有机曲面顶部蓝玻璃。','2021开业前实际探营报道确认六层商业体、400米屋顶彩色跑道、天空之镜、山姆B1商户。设计机构公布屋顶飞鹰形构架、层层景观退台。','OSM 992184074商场外轮廓覆盖994290593山姆铺面100%；嵌套商户同一实体，独立体量只建一次，cutoutRadiusM=0。'],
      assumptions=['当前屋顶全景无2025后精确拍摄日期资料；屋面跑道路径、顶棚尺寸、楼层高度均依据早期验收实景和设计资料估算，不能视作测绘值。2025/2026门面照片用于准确验证现存外观。','公共标牌、广告不复制。商场暖色外部玻璃入口光源是模拟灯效。'],
      photos=[commons('Hangzhou Olympic Incity 04.jpg','2025年1月19日：圆润白色主门外壳、大幅浅灰斜线格、玻璃入口和蓝色屋顶玻璃。'),commons('Hangzhou Olympic Incity 07.jpg','2025年1月19日：东北/东向外立面斜向深色玻璃大开口，连续玻璃商业入口和弯曲白色幕墙。'),commons('Hangzhou Olympic Incity 10.jpg','2025年1月19日：多层弧形层叠商业侧墙、屋顶曲面玻璃采光小体量。'),commons('Facade of Hangzhou Aoti InCity, 202607.jpg','2026年7月：一号门连片白色波形斜缝外壳、深色斜玻璃开口、蓝色顶缘、两层高透明门厅。'),commons('6F of Hangzhou Aoti InCity, 202606.jpg','2026年6月实景：从六层室内可见钢构双向玻璃采光顶与大尺度天窗。')],uncertain=[],sources=['https://www.archina.com/index.php?a=show&g=works&id=4377&m=index','https://zzhz.zjol.com.cn/ycpd/zhwgrym/202109/t20210922_23129363.shtml','https://www.scpgroup.com/uploads/2022-01-11/61dd4387eb7b0.pdf#page=76']),
    'infoport-bay-hq':dict(architect='原建筑设计单位未独立证实',floors='A约5层、B13层、D25层、E18层；BDE依官网招商表同名座号对应冻结OSM幢估算。未独立测绘总高度。',description='杭州湾信息港一二期中的四栋独立不规则研发办公建筑，南侧低层石材窗框建筑、内院蓝玻璃幕墙，带橘铜细竖肋及不同高度的研发办公翼楼。',en='Four separately mapped research and office buildings A/B/D/E at Hangzhou Bay InfoPort; low pale stone window structure, higher blue-glazed wings and bronze vertical mullions, and an open courtyard.',
      features=['政府经开区招商资料2026年公开图表记录B座13层、3.6m层高；D座25层、3.8m层高；E座18层、3.8m层高，C/F两栋系实际独立实体并由现有单体资产保留。','2025杭州日报与2026经开区政府招商页照片展示真实开放院落、低层石框窗、深蓝玻璃、橘铜色细竖肋、高低错落，未见跨院天桥或大面积虚构镜池。','冻结OSM四栋A/B/D/E分别保留原精确边界与独立垂直体量；D/E仅有约13平方米的源足迹小重叠，E几何剔除D的重叠；删除旧半径误切逻辑。'],
      assumptions=['2025及2026发表的实景图未公布确切拍摄时间与原始EXIF，因此recentPhotoVerified=false，需补同期照片。','A层数由南向照片估算。B/D/E为官网一二期合并招商表的同名座号，具体座与冻结OSM幢对应暂无单栋竣工测绘，估高分别46.8、95、68.4m；不声称总建筑高度经过测量。上部塔身相对复杂裙楼的收进比例据招商每层面积和照片近似。','四栋是同址建筑组但没有虚构连接；保留C/F和独立车站、临近高层不受切除。夜间暖色办公窗与入口光为模拟。'],photos=[],uncertain=[unresolved('infoport-2025-1.jpg','杭州日报 / 方亮、吴雨佳、冯佳程报道','高位斜视公开资料展示杭州湾信息港南向服务大楼、后方玻璃办公组团与开敞院落。'),unresolved('infoport-official-3.jpg','萧山经济技术开发区官方网站招商资料','正南向高位照片；左侧低层浅石窗框与M6酒店标识，后方深蓝玻璃，右侧高层玻璃立面配橘铜细纵肋，开放绿化与地面庭院。')],sources=['https://www.xetznet.cn/company-pc/kong-jian/content?id=39300','https://hzdaily.hangzhou.com.cn/hzrb/2025/03/27/article_detail_1_20250327A065.html','https://hznews.hangzhou.com.cn/chengshi/content/2021-02/23/content_7914869_0.html']),
    'hangzhou-mixc-one':dict(architect='CallisonRTKL，汉嘉设计集团等',floors='商业主体地上约6层；西侧办公体量据实际办公室塔楼照片与28层租赁资料推算至98m，东塔另有独立原始足迹，未纳入本单体。',description='金城路与市心中路交汇的万象汇，真实长向暖金石材围护、深蓝玻璃入口、附接西侧玻璃办公体量；保留东侧独立办公楼和商业街。',en='Actual elongated irregular MixC One mall in warm pale gold stone, broad glass entrances and the attached west office volume. The eastern independent office building and separate retail streets remain in the source population.',
      features=['2025-01-18六张实际地面照片证实暖金米色石材拼接平面、错位矩形广告位、灰色水平收边、首层玻璃门窗，以及一侧实际存在的玻璃高层办公塔；无中央椭圆形外置穹顶证据。','2020华润万象生活上市文件确认萧山万象汇2018年运营，约9.2万平方米管理面积；建筑师报道确认双地铁上盖、商场与两栋写字楼、金城路/市心路实际选址。','冻结992等其它邻居不涉及本楼。OSM 1002484843为商场主体、1002484844为全部覆盖在主体内的西侧附接商业/办公体量，按原址同一复合体处理。东塔1002484842、其它商业步行街独立足迹未切除。'],
      assumptions=['办公楼实际总高与标准层面积未查到独立竣工资料；98m是28层×3.5m租赁信息的粗估，西塔实际楼层/高度待测绘验证，不应认定其真实高度恰为98m。2015东塔104m设计资料不能当作西塔实测值。','上部办公塔轮廓由冻结嵌套足迹和实景照片近似；若独立塔楼部分被日后OSM细分，可进一步单独精修。屋面缺近期俯拍，平顶和设备近似。广告区域用几何空白板位示意，无原图或商标。'],photos=[commons('Xiaoshan MIXC 01.jpg','2025年1月18日：玻璃高层办公塔与低层商业基部同框、真实纵向金属框与灰白侧面结构。'),commons('Xiaoshan MIXC 02.jpg','2025年1月18日：弧形主入口石材金色围护、玻璃入口、附接办公高层。'),commons('Xiaoshan MIXC 03.jpg','2025年1月18日：道路对面金色大块石材幕墙、宽长主体尺度。'),commons('Xiaoshan MIXC 06.jpg','2025年1月18日：街面完整宽长浅金墙体、广告位布局、楼上两座可辨的商务办公塔体。')],uncertain=[],sources=['https://jiaju.sina.cn/zixun/20180621/6415394874866336021.shtml','https://www1.hkexnews.hk/listedco/listconews/sehk/2020/1125/2020112500008_c.pdf#page=181','https://m.leju.com/hangzhou/house/124490/options.html','https://m.dcbbs.com/p-103051.html','https://wapforum.baidu.com/home/main?lp=home_main_follow_main&un=%E6%9D%AD%E5%B7%9E%E5%86%99%E5%AD%97%E6%A5%BC%E6%8B%9B%E5%95%86'])}
    # Public government table on same-letter B, D and E office inventory.
    table=next(x['url'] for x in load(P/'photos.json') if x['file']=='infoport-official-6.jpg')
    evidence['infoport-bay-hq']['sources'].append(table)
    for lm in data['landmarks']:
        slug=lm['id'];e=evidence[slug];model=data['geometry'][slug];bottom,peak=model_peaks(REGION/lm['file']);lm['description']=e['description'];lm['descriptionEn']=e['en'];lm['heightM']=peak;lm['stats']=inspect_glb_provenance(REGION/lm['file'])
        refs=e['sources']+[f'https://www.openstreetmap.org/way/{id}' for id in lm['replacesOsmIds']]+[p['descriptionUrl'] for p in e['photos']+e['uncertain']]
        lm['audit']={'officialName':lm['name'],'officialNameEn':lm['nameEn'],'architect':e['architect'],'architecturalHeightM':peak,'heightEvidence':'模型几何最高点（m）；真实未测部分见modelAssumptions和独立资料，非宣称实测建筑高。','floors':e['floors'],'structuralSystem':e['description'],'photoReviewDate':'2027-01-01','recentPhotoVerified':bool(e['photos']),'keyFeaturesVerified':e['features'],'modelAssumptions':e['assumptions'],'photoReferences':e['photos'],'historicalPhotoReferences':e['uncertain'],'referenceSources':list(dict.fromkeys(refs)),
          'coordinateAudit':{'pivotWGS84':model['origin'],'sourceComponentIds':lm['replacesOsmIds'],'componentAreasM2':model['componentAreaM2'],'componentOutlinesXZ':model['componentOutlinesXZ'],'groundDatum':'冻结萧山共享DEM，基底取真实轮廓周边样本中位数。','baseAltM':lm['baseAltM'],'minimumModelY':bottom,'perimeterGroundM':model['perimeterGroundM'],'cutoutRadiusM':0,'method':'直接转换冻结OSM矢量到ENU米制，实际不规则轮廓、独立物体和相邻足迹都保留。嵌套商户或同一复合体内部幢单独注明。'},
          'nightLighting':{'signature':'根据可见真实入口商业/办公照明布局的暖色发光几何。永久灯光具体运作未知，季节性或节庆灯效为仿真。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},'materialIds':sorted(set(lm['stats']['materialSlots']))}
        # Dossiers are staged locally for parent-controlled merge, whose sync
        # prefers the registry's authoritative architecturalAudit payload.
        save(P/'dossiers'/(slug+'.json'),{'architecturalAudit':lm['audit'],'modelArtifact':{'file':lm['file'],'regionPath':f'asia/china/zhejiang/hangzhou/xiaoshan/{lm["file"]}',**lm['stats']}})
    save(P/'three-final-patch.json',data)
    print('Final patch',P/'three-final-patch.json')
    for lm in data['landmarks']:print(lm['id'],lm['audit']['recentPhotoVerified'],lm['heightM'],lm['stats']['triangles'],lm['stats']['sha256'])
if __name__=='__main__':main()
