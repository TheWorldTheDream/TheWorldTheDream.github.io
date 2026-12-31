"""Add documented land-use style cues that the OSM name/tag classifier misses."""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'asia/china/shanghai/shanghai/hongkou/building/references/style-overrides.json'
payload = json.loads(PATH.read_text(encoding='utf-8'))
styles = payload['overrides']

# These are semantic morphology choices for LoD2, with approximate materials.
# The existing scout report separately records actual photographs inspected.
cues = {
    '1318376930': ('白玉兰广场商业裙房（西）','commercial_mall','mat_facade_office_stone',
                  'podium', 'mat_concrete_architectural',
                  '该商业裙房轮廓覆盖白玉兰广场西侧，按低层商业综合体处理。OSM 招商银行 POI 位于裙房内，确认零售服务用途。',
                  ['https://www.openstreetmap.org/way/1318376930','https://www.openstreetmap.org/node/9660436114',
                   'https://www.somchina.cn/projects/%E9%87%91%E5%85%89%E4%B8%AD%E5%BF%83/']),
    '1318376929': ('白玉兰广场商业裙房（东）','commercial_mall','mat_facade_office_stone',
                  'podium','mat_concrete_architectural',
                  '主塔东侧商场裙房，按连贯商业区体量处理；表面色彩为参数化近似。',
                  ['https://www.openstreetmap.org/way/1318376929','https://www.somchina.cn/projects/%E9%87%91%E5%85%89%E4%B8%AD%E5%BF%83/']),
    '446937830': ('中国联通上海北外滩局','tech_headquarters','mat_glass_curtain_charcoal',
                  'flat','mat_concrete_architectural',
                  'OSM 标注中国联通北外滩局、15层且高60米，归为通信运营楼；幕墙颜色未实测。',
                  ['https://www.openstreetmap.org/way/446937830']),
    '656626139': ('上海港国际客运中心','civic_arena_hub','mat_glass_curtain_teal',
                  'curved canopy','mat_concrete_architectural',
                  '滨水轮廓标注为交通建筑，属于上海港国际客运中心区域；按公共交通枢纽的玻璃大厅近似。',
                  ['https://www.openstreetmap.org/way/656626139','https://gkzx.portshanghai.com.cn/gsgk/index.jhtml',
                   'https://www.shhk.gov.cn/xwzx/002008/002008040/20240506/7589743f-ba28-4989-a5a0-c41834340641.html']),
    '744535408': ('宝矿国际大厦','financial_gold_tower','mat_glass_curtain_sky',
                  'stepped','mat_concrete_architectural',
                  '虹口区资料确认36层5A级高智能商办楼。公开招租资料列德邦基金、中意人寿、华安基金等金融机构入驻，因此使用金融办公塔生成类别；公开文字确认玻璃窗材质，采用中性蓝灰玻璃近似，银灰/香槟色不能通过名称推定。',
                  ['https://www.openstreetmap.org/way/744535408','https://www.shhk.gov.cn/003/003007/003007001/20110513/3f18f7af-3685-413e-a5b7-967f6c29c50d.html',
                   'https://www.biwuke.com/019/']),
    '744268775': ('OSM school POI','academic_campus','mat_facade_brick_academic','flat','mat_concrete_architectural',
                  '该建筑轮廓内含学校 POI，归入校舍类型；立面为近似。',
                  ['https://www.openstreetmap.org/way/744268775','https://www.openstreetmap.org/node/4450117996']),
}
for oid,(name,archetype,facade,roof_shape,roof,rationale,urls) in cues.items():
    styles[oid] = dict(osmId=oid,name=name,archetype=archetype,facadeMaterial=facade,
                       roofShape=roof_shape,roofMaterial=roof,rationale=rationale,
                       sourceType='documented use / approximate material',referenceSources=urls)
counts={}
for style in styles.values():
    k=style['archetype'];counts[k]=counts.get(k,0)+1
payload['summary']={'totalOverrides':len(styles),'byArchetype':counts}
PATH.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
