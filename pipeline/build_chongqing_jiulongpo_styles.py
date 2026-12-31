#!/usr/bin/env python3
"""Refine canonical LoD2 archetypes from the district's architectural cues.

Anonymous footprints remain inferred. Rare glass/office presets describe
material variation only; there is no claim of a financial or tech headquarters
at the corresponding anonymous outline.
"""
import collections,json
from pathlib import Path
from gltf_util import REPO_ROOT

P=REPO_ROOT/'asia/china/chongqing/chongqing/jiulongpo/building/references'
F=P/'style-overrides.json'
payload=json.loads(F.read_text())
styles=payload['overrides']

def setstyle(id,archetype,facade,roof,shape,rationale,source):
    entry=styles.setdefault(str(id),dict(osmId=str(id),name=''))
    entry.update(archetype=archetype,facadeMaterial=facade,roofMaterial=roof,roofShape=shape,
                 rationale=rationale,inferenceSource=source)

HIST="https://commons.wikimedia.org/wiki/File:Grafitti_Street,_Tuyajie,_Jiulongpo,_Huangjueping,_Chongqing,_People%27s_Republic_of_China.jpg"
LIGHT='https://sdj.alighting.com/Project/show/2641.html'
MUSEUM='https://www.scfai.edu.cn/museum/zqddmsg/gywm.htm'
setstyle('543831929','civic_arena_hub','mat_facade_brick_academic','mat_concrete_architectural','flat',
         '川美当代美术馆实际红褐色砖面与平顶，LoD3中进一步复原。',MUSEUM)
setstyle('bd7d4cbd-b1f8-4478-9e8b-614bb5036c71','civic_arena_hub','mat_facade_brick_academic','mat_concrete_architectural','flat',
         '501艺术基地与多个艺术展览场所的相邻大体量；按改造画廊建筑风貌的类型推断，具体用途未知。','https://www.openstreetmap.org/node/2722779514')
setstyle('d3556824-9eaa-4cbc-9ea1-93bdceba34be','academic_campus','mat_facade_brick_academic','mat_concrete_architectural','flat',
         '原川美黄桷坪校区内邻近美术馆的教学用地建筑，按红砖学术建筑风貌近似。',MUSEUM)
setstyle('b8ebc4fc-ed2c-48e3-b612-07b895278762','commercial_mall','mat_facade_office_stone','mat_concrete_architectural','flat',
         '黄桷坪正街邻接的大面积沿街楼体，以实景沿街建筑的低层商业和上部石色墙面为风貌线索；未验证商场身份。',HIST)
setstyle('7d8ffac4-8951-45ca-95dd-f06bf41b324a','modern_curtain_tower','mat_facade_office_stone','mat_concrete_architectural','flat',
         '艺术区相邻建筑采用现代低层石面及条窗类型，实际立面未逐栋核实。',HIST)
setstyle('2dbe7234-9276-4a57-8851-339555e5ee8f','financial_gold_tower','mat_facade_residential_warm','mat_concrete_architectural','flat',
         '本地较大多层楼体的暖杏色墙面预设，依据黄桷坪历史街照风貌推断。使用九类型中的暖色预设，具体建筑功能未确认。',HIST)
setstyle('90cf2cd5-96aa-4487-8f85-f1ef6bfcafd9','tech_headquarters','mat_facade_office_stone','mat_concrete_architectural','flat',
         '铁路及艺术工业区较规整的多层楼体，采用灰白石面办公室预设作可视类型变化。未验证科技总部用途。',LIGHT)
setstyle('1073035572','industrial_depot','mat_facade_industrial_metal','mat_metal_anodized_silver','flat',
         '实际为发电厂吸收塔的工业构筑物，金属结构和封闭屋面按用途近似。','https://www.openstreetmap.org/way/1073035572')
setstyle('a2634b0c-120f-431c-a0f7-f1f44dfa8b9a','industrial_depot','mat_facade_industrial_metal','mat_metal_anodized_silver','low_gable_metal',
         '厂区临近老工业建筑，灰色金属屋面与低层窗列类型推断。',LIGHT)
# The 2025 elevated photographs document low-rise plant buildings around
# the chimneys. Apply conservative approximate roof heights, not survey values.
for id,h in {
    '90bef885-79f7-436f-b564-f0b04a5b60d3':10,
    'cf00a112-cfbb-4d6f-9374-76216ce54820':12,
    '7675323b-c416-4a9a-8e2d-e49a457bba44':9,
    'ce27ec8c-3d26-4c0f-8aae-ba37b6d5e8ce':7.5,
    'cf526d42-1e76-40ec-8932-6a32ce5f1ae1':7.5,
    '5b276640-30c5-4146-bc70-e1501038c337':7.5,
    '45b080ce-5b8b-49c6-a0a1-90885d9bb675':9,
    'e1bf08b0-b890-43d0-9c1b-ededfc7c1c89':10,
    '1073035572':13,
    'a2634b0c-120f-431c-a0f7-f1f44dfa8b9a':11
}.items():
    setstyle(id,'industrial_depot','mat_facade_industrial_metal','mat_metal_anodized_silver','flat',
             '原电厂周边低层工业厂房风貌，按2025高位实景的体量比例粗估屋高，具体建筑未逐栋量测。',LIGHT)
    styles[id].update(heightM=h,heightSource='2025年电厂公开航拍工业附属厂房比例估计；非测绘高度。')

payload['summary']={'totalOverrides':len(styles),'byArchetype':dict(collections.Counter(v['archetype'] for v in styles.values()))}
F.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
review=json.loads((P/'reviewed.json').read_text())
scout=json.loads((P/'scouted-references.json').read_text())
scout['districtStreetPhotos']=list(review['photos'].values())
for lm in scout['landmarks']:
    lm['publicArchitectureEvidence']=[review['externalReferencePhotos'][k] for k in review['landmarkExternalViews'][lm['id']]]
(P/'scouted-references.json').write_text(json.dumps(scout,ensure_ascii=False,indent=2)+'\n')
