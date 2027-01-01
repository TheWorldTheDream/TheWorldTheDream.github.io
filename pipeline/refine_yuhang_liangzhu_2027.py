#!/usr/bin/env python3
"""Model inspected present-day Liangzhu entrance architecture; never ancient palaces.

The two OSM source rectangles are retained, but their individual entrance
identity remains provisional until a current georeferenced view confirms it.
No registry or manifest is mutated and no asset receives refinement credit.
"""
from __future__ import annotations
import hashlib
import json
import math
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape, Polygon, mapping
from vector_shoreline import _mesh
from gltf_util import MeshBuilder, write_glb
from build_region import LocalENU, RasterGrid

ROOT=Path(__file__).resolve().parents[1]
REGION=ROOT/'asia/china/zhejiang/hangzhou/yuhang'
RAW=ROOT/'raw-sources/hangzhou/yuhang/liangzhu-review-2027'
SOURCE=RAW/'osm-context.json'
REVIEW='2027-01-01'
SOURCE_RECTS={
 'liangzhu-south-gate-hall':('良渚古城南入口开敞门厅（足迹身份待复核）','Liangzhu South Entrance Gate Hall',639634243),
 'liangzhu-south-visitor-centre':('良渚古城南入口访客中心（足迹身份待复核）','Liangzhu South Entrance Visitor Centre',639634244),
}


def save(p,d):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def slot(k,tint=None,roughness=1):
 return MeshBuilder(k,material_id=k,base_color=(*(tint or (1,1,1)),1),roughness=roughness)


def frame(rect):
 # Recover the source's rectangle axes without altering the actual centre.
 ll=np.array(rect,dtype=float)[:-1]; o=ll.mean(axis=0);enu=LocalENU(*o)
 p=np.array([enu.to_xz(*a) for a in ll]);s=p[1]-p[0];t=p[2]-p[1]
 if np.linalg.norm(t)>np.linalg.norm(s):s,t=t,-s
 u=s/np.linalg.norm(s);v=np.array([-u[1],u[0]])
 return o,float(np.linalg.norm(s)),float(np.linalg.norm(t)),u,v


def entrance(w,d,gate):
 stone=slot('mat_stone_granite_plaza',(.76,.76,.72));earth=slot('mat_facade_jiangnan_whitewall',(.88,.67,.35))
 metal=slot('mat_metal_champagne_bronze',(.22,.16,.105),roughness=.82)
 roof=slot('mat_stone_travertine_warm',(.73,.57,.35),roughness=1.0); roof.metallic=.02; roof.normal_scale=.28
 glass=slot('mat_glass_clear_structural',(.20,.24,.22)); glass.metallic=.18; mats=[stone,earth,metal,roof,glass]
 ground=.15;wall=3.20;ridge=4.92
 stone.add_box(0,-1.42,0,w,3.15,d,cap_bottom=True)
 stone.add_box(0,.075,0,w+.34,.15,d+.34)
 # Only the observed south facade is articulated. Back/service elevations
 # use restrained opaque massing instead of invented ornamental windows.
 if not gate:
  earth.add_box(0,1.67,-d/2+.13,w,3.04,.26)
  for x in [-w/2+.13,w/2-.13]:earth.add_box(x,1.67,0,.26,3.04,d)
  earth.add_box(0,2.96,d/2-.10,w,.48,.30)
  n=max(3,round(w/3.5));span=(w-1.8)/n
  for i in range(n):
   x=-w/2+.9+(i+.5)*span
   glass.add_box(x,1.52,d/2-.44,span-.18,2.62,.075)
   for dx in [-span/2+.04,span/2-.04]:metal.add_box(x+dx,1.52,d/2-.16,.09,2.70,.16)
   metal.add_box(x,2.82,d/2-.16,span,.09,.18)
   metal.add_box(x,.21,d/2-.16,span,.08,.18)
  # Current photo's broad recessed doorway and a plain lintel fascia.
  earth.add_box(0,3.05,d/2+.03,w+.04,.55,.32)
 else:
  # The gateway is an open passage: never fill it with a solid facade box.
  for x in np.linspace(-w/2+.28,w/2-.28,9):
   for z in [-d/2+.20,d/2-.20]:metal.add_box(x,1.68,z,.18,3.08,.22)
  for x in np.linspace(-w/2+.15,w/2-.15,max(4,round(w/.47))):
   metal.add_box(x,1.70,d/2-.23,.065,3.10,.15)
  # Keep clear central openings and simple security gate leaves.
  for x in [-w*.28,w*.28]:
   glass.add_box(x,1.20,0,w*.13,2.05,.06)
   for sign in [-1,1]:metal.add_box(x+sign*w*.065,1.2,0,.07,2.12,.10)
 # Exposed rafters beneath each roof slope; those are visible from the gate.
 for x in np.arange(-w/2-.35,w/2+.36,.80):
  metal.add_tube((x,ridge-.22,0),(x,wall-.10,d/2+.65),.065,6)
  metal.add_tube((x,ridge-.22,0),(x,wall-.10,-d/2-.65),.065,6)
 metal.add_box(0,wall-.07,d/2+.20,w+1.05,.16,.22)
 metal.add_box(0,wall-.07,-d/2-.20,w+1.05,.16,.22)
 # Narrow overlapping rough roof bundles give the photographed coarse roof
 # relief. Their exact fibre pattern is an approximation, not a measured map.
 rw,rd=w+1.40,d+1.30
 for sign in [-1,1]:
  for x in np.arange(-rw/2,rw/2-.001,.17):
   xx=min(x+.173,rw/2)
   n=12
   rows=[]
   for t in np.linspace(0,1,n+1):
    z=sign*t*rd/2; y=ridge+(wall-ridge)*t+.018*math.sin(t*math.pi*9)
    rows.append([[x,y,z],[xx,y+.008,z]])
   grid=np.array(rows)
   roof.add_grid_surface(grid,u_scale=.07,v_scale=1.25,flip_winding=sign<0)
  # Real thickness at the eaves, returned soffit and closed gable edges.
  roof.add_box(0,wall-.055,sign*rd/2,rw,.18,.13)
  # A separate thin underside avoids doubled surfaces with matching normals.
  roof.add_quad((-rw/2,wall-.18,sign*rd/2),(rw/2,wall-.18,sign*rd/2),(rw/2,ridge-.18,0),(-rw/2,ridge-.18,0)) if sign<0 else roof.add_quad((-rw/2,ridge-.18,0),(rw/2,ridge-.18,0),(rw/2,wall-.18,sign*rd/2),(-rw/2,wall-.18,sign*rd/2))
 for x,flip in [(-rw/2,False),(rw/2,True)]:
  q=[(x,wall-.12,-rd/2),(x,wall-.12,rd/2),(x,ridge,0)]
  if flip:q=q[::-1]
  earth.add_mesh(np.array(q),np.array([0,1,2]))
 return mats,ridge


def rotate(mats,u,v):
 for b in mats:
  for i,arr in enumerate(b.positions):
   out=arr.copy();out[:,0]=arr[:,0]*u[0]+arr[:,2]*v[0];out[:,2]=arr[:,0]*u[1]+arr[:,2]*v[1];b.positions[i]=out
  for i,arr in enumerate(b.normals):
   out=arr.copy();out[:,0]=arr[:,0]*u[0]+arr[:,2]*v[0];out[:,2]=arr[:,0]*u[1]+arr[:,2]*v[1];b.normals[i]=out


def sculpture():
 stone=slot('mat_stone_travertine_warm',(.80,.85,.82));bronze=slot('mat_metal_champagne_bronze',(.21,.18,.15),roughness=.76)
 stone.add_box(0,-1.5,0,4,3,4,cap_bottom=True)
 stone.add_box(0,2.2,0,2.1,4.4,2.1)
 # The supported half moon/trident form and central ceramic disc are read
 # from the 2026 front photograph. Rear depth/relief remain unmeasured.
 angles=np.linspace(math.pi,2*math.pi,81)
 for a,b in zip(angles,angles[1:]):
  r0,r1=1.6,3.0
  stone.add_quad((r0*math.cos(a),7+r0*math.sin(a),-.42),(r1*math.cos(a),7+r1*math.sin(a),-.42),(r1*math.cos(b),7+r1*math.sin(b),-.42),(r0*math.cos(b),7+r0*math.sin(b),-.42))
  stone.add_quad((r0*math.cos(b),7+r0*math.sin(b),.42),(r1*math.cos(b),7+r1*math.sin(b),.42),(r1*math.cos(a),7+r1*math.sin(a),.42),(r0*math.cos(a),7+r0*math.sin(a),.42))
  for r in [r0,r1]:
   stone.add_quad((r*math.cos(a),7+r*math.sin(a),.42),(r*math.cos(b),7+r*math.sin(b),.42),(r*math.cos(b),7+r*math.sin(b),-.42),(r*math.cos(a),7+r*math.sin(a),-.42))
 # Curled bronze rings and ascending flame ribbons, with empty gaps retained.
 for r,y in [(1.20,8.5),(.82,8.5)]:
  pts=[(r*math.cos(a),y+r*math.sin(a),0) for a in np.linspace(0,2*math.pi,97)]
  bronze.add_polyline_tube(pts,.15,8)
 # Curving branches follow the photographed asymmetric silhouette; this is
 # deliberately not a generic helix. Depth remains a documented estimate.
 paths=[
  [(-.7,9.7),(.2,10.5),(1.0,11.8),(.6,13.0),(-.6,14.4),(-.5,15.5),(.4,16.5),(.8,18.0),(.2,19.4)],
  [(.1,9.6),(1.1,10.5),(1.3,11.6),(.4,12.6),(-.7,13.8),(-.9,15.4),(-.4,17.0),(.4,18.3),(.1,19.0)],
  [(-.4,9.8),(-1.0,11.2),(-.1,12.4),(.9,13.3),(1.0,14.6),(.4,16.1),(1.3,17.5),(1.5,18.9),(1.2,19.8)],
  [(-.3,11.0),(-1.2,11.8),(-1.5,12.7),(-1.1,13.1),(-.3,12.9)],
  [(.0,12.4),(1.1,12.0),(1.8,12.3),(1.8,13.1),(1.2,13.6)],
  [(-.2,13.4),(-1.5,14.0),(-1.9,15.2),(-1.6,16.2),(-1.8,17.2)],
  [(.4,14.4),(1.4,14.8),(1.7,15.6),(1.3,16.3),(.9,16.4)],
  [(-.5,15.8),(-1.4,16.6),(-1.4,17.9),(-.8,18.7),(-.6,19.3)],
  [(.5,17.1),(1.7,17.4),(2.3,18.1),(2.2,19.0),(2.4,19.6)],
  [(-.1,10.0),(-1.2,10.3),(-1.6,10.8),(-1.4,11.2),(-.8,11.2)],
  [(.2,12.6),(.5,13.4),(.1,14.0),(-.7,14.2),(-1.0,14.0)],
 ]
 for k,coords in enumerate(paths):
  p=np.array(coords,float);curve=[]
  for i in range(len(p)-1):
   a,b,c,d=p[max(0,i-1)],p[i],p[i+1],p[min(len(p)-1,i+2)]
   for t in np.linspace(0,1,12,endpoint=False):
    q=.5*((2*b)+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)
    curve.append((q[0],q[1],(.12*math.sin(k*1.7))+.06*math.sin(t*math.pi)))
  curve.append((p[-1,0],p[-1,1],.12*math.sin(k*1.7)))
  bronze.add_polyline_tube(curve,.12 if k<3 else .085,8)
 return [stone,bronze],20


def base_alt(lon,lat):
 p=ROOT/'raw-sources/hangzhou/metro/raster/ground-controlled.json'
 if not p.exists():p=p.with_name('ground.json')
 return round(RasterGrid(json.loads(p.read_text())).sample(lon,lat),3)


def dossier(slug,name,name_en,origin,stats,mats,refs,source_ids,source_geom=None,building=True,height=5):
 path=REGION/'landmarks'/f'{slug}.glb';dig=hashlib.sha256(path.read_bytes()).hexdigest()
 return {'schemaVersion':'theworld.building-provenance/v1','buildingId':'cn-330110-'+slug,'slug':slug,'tier':'LoD3-Unverified','qualityStatus':'legacy-unverified','regionId':'asia/china/zhejiang/hangzhou/yuhang','adcode':'330110','name':name,'nameEn':name_en,'category':'heritage' if building else 'sculpture',
  'location':{'crs':'EPSG:4326','lon':float(origin[0]),'lat':float(origin[1]),'baseAltM':base_alt(*origin),'yawDeg':0,'replacesOsmIds':source_ids,'placementStatus':'provisional-source-identity-match'},
  'countsTowardBuildingCoverage':building,
  'architecturalAudit':{'officialName':name,'architecturalHeightM':height,'heightStatus':'approximate-photo-ratio' if building else 'published-20m-total-height','floors':1 if building else 0,'structuralSystem':'现存低矮南入口游客服务建筑；坡屋面、土黄色围护和开敞/通透入口。' if building else '现存《良月流晖》20m主题雕塑；玉琮柱、半月玉器、陶器圆盘和空隙火焰构架。','keyFeaturesVerified':['2026-10-19真实外景可见灰棕粗纹缓坡屋面、土黄色墙面、深色落地入口与竖向木框。' if building else '2026-10-19真实外景可辨中央高雕塑的浅色下段、半月形玉器、深铜色圆盘和向上空隙火焰。'],'photoReviewDate':REVIEW,'recentPhotoVerified':False,'photoReferences':refs,'sourceFootprints':source_geom,'sourceFootprintMatchStatus':'provisional','assumptions':['近期照片只确定实际南入口建筑组外观；具体每栋与OSM矩形足迹的身份对应尚待有地理定位的外景确认，不能计入建筑精修率。','屋檐高、坡度、背面、内部和屋面纤维细部未实测，按前立面比例克制近似。共享库暂无茅草材料，以低金属浅色粗糙材质与三维纤维近似；不宣称屋面为石材或瓦。','图像只供研究，任何相机图像像素未进入材质和模型。'] if building else ['雕塑高度20m来自官方介绍；横向尺寸和背侧深度按2026前视照片近似，火焰分枝非逐构件测量。','雕塑暂以南入口足迹邻域为提议位置；须有地理证据后确认最终坐标，不按半径删除背景。','非建筑雕塑不计入建筑精修率。'],'nightLighting':{'status':'pending-current-night-camera-evidence','signature':'未添加未经核实的灯带或自发光墙。'},'referenceSources':['https://app.xinhuanet.com/news/article.html?articleId=2026102087e2072bbaef44f9a35f87bfc0cda13d','https://www.guoturen.com/guihua-329.html','https://www.lzsite.cn/wap/details.aspx?id=3250']},
  'modelArtifact':{'file':'landmarks/'+slug+'.glb','regionPath':str(path.relative_to(ROOT)),'sha256':dig,**stats,'materialSlots':[m.name for m in mats]},
  'provenance':{'author':'TheWorld Contributors','generator':'pipeline/refine_yuhang_liangzhu_2027.py','source':'OpenStreetMap contributors via Geofabrik Zhejiang; public camera photographs used as factual references only','sourceTimestamp':'2026-12-31T21:24:20Z','sourcePbfSha256':json.loads(SOURCE.read_text())['sourceSha256'],'license':'TheWorld-Reciprocal-1.0 (CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant · Attribution Required)','sourceLicense':'ODbL-1.0'},
  'registrationProposal':{'id':slug,'file':'landmarks/'+slug+'.glb','name':name,'nameEn':name_en,'category':'civic' if building else 'sculpture','lon':float(origin[0]),'lat':float(origin[1]),'baseAltM':base_alt(*origin),'heightM':height,'yawDeg':0,'scale':1,'replacesOsmIds':source_ids,'countsTowardBuildingCoverage':building,'qualityTier':'procedural-footprint','author':'TheWorld Contributors','generator':'pipeline/refine_yuhang_liangzhu_2027.py','license':'TheWorld-Reciprocal-1.0','placementStatus':'provisional-source-identity-match'}}


def mojiaoshan(source_feature):
 geom=shape(source_feature['geometry']);centre=geom.centroid
 origin=(centre.x,centre.y);enu=LocalENU(*origin)
 def local(coords):
  arr=np.asarray(coords,float);return np.array([enu.to_xz(*p) for p in arr])
 outline=Polygon(local(geom.geoms[0].exterior.coords))
 left,top,right,bottom=outline.bounds
 xs=np.arange(math.floor(left/8)*8,right+8,8);zs=np.arange(math.floor(top/8)*8,bottom+8,8)
 cells=sh.box(xs[:-1],zs[:-1,None],xs[1:],zs[1:,None]).ravel()
 cells=sh.intersection(cells[sh.intersects(cells,outline)],outline)
 xz,idx=_mesh(cells[sh.area(cells)>.0001])
 ll=xz/[enu.m_per_lon,-enu.m_per_lat]+np.array(origin)
 raw=RasterGrid(json.loads((ROOT/'raw-sources/hangzhou/metro/raster/dem.json').read_text()))
 ground=RasterGrid(json.loads((ROOT/'raw-sources/hangzhou/metro/raster/ground-controlled.json').read_text()))
 g=np.array([ground.sample(*p) for p in ll]);dsm=np.array([raw.sample(*p) for p in ll])
 # This is a source-derived landform surface, not surveyed bare earth or an
 # invented reconstruction of the ancient palace. Fade smoothly at the real
 # mapped terrace boundary, and retain a foundation skirt below that surface.
 fade=np.clip(sh.distance(sh.points(xz),outline.boundary)/28,0,1)
 elevation=g+.12+np.maximum(0,dsm-g)*fade
 base=float(g.min()-.05);pos=np.insert(xz,1,elevation-base,axis=1)
 grass=slot('mat_foliage_canopy_lush',(.68,.74,.50),roughness=1);grass.metallic=.01
 soil=slot('mat_stone_travertine_warm',(.52,.43,.29),roughness=1);soil.metallic=.01
 grass.add_mesh(pos,idx.ravel(),uv=xz/28)
 ring=local(geom.geoms[0].exterior.coords)
 for a,b in zip(ring,ring[1:]):
  la=np.array([enu.lon0+a[0]/enu.m_per_lon,enu.lat0-a[1]/enu.m_per_lat]);lb=np.array([enu.lon0+b[0]/enu.m_per_lon,enu.lat0-b[1]/enu.m_per_lat])
  ya=ground.sample(*la)+.12-base;yb=ground.sample(*lb)+.12-base
  # A downward skirt sits inside the mapped terrain and is not an exposed
  # ancient wall. Its exact base never contributes a new building count.
  soil.add_quad((a[0],ya,a[1]),(b[0],yb,b[1]),(b[0],yb-2.5,b[1]),(a[0],ya-2.5,a[1]))
 return [grass,soil],origin,base,float(elevation.max()-base),source_feature['geometry']


def south_wall_section():
 soil=slot('mat_concrete_architectural',(.72,.55,.34),roughness=1);soil.metallic=.01;soil.normal_scale=.35
 bed=slot('mat_stone_granite_plaza',(.39,.34,.28),roughness=1);bed.metallic=.01
 grass=slot('mat_foliage_canopy_lush',(.70,.76,.51),roughness=1);grass.metallic=.01
 grey=slot('mat_concrete_architectural',(.46,.43,.36),roughness=1);grey.metallic=.01
 # A research model of the observed cut section. No protective-shelter roof,
 # palace, ancient masonry gate or undocumented walls are reconstructed.
 soil.add_box(0,-3.45,0,8.8,.3,23.2,cap_bottom=True)
 for sign in [-1,1]:
  # Two excavation benches expose the observed compacted soil section.
  soil.add_box(sign*3.55,-1.15,0,1.65,2.3,23.2)
  soil.add_box(sign*3.05,-2.75,0,.65,1.3,23.2)
  grass.add_box(sign*4.0,.025,0,.7,.05,23.2)
 soil.add_box(0,-1.15,-11.1,7.0,2.3,1.1)
 soil.add_box(0,-2.72,-10.65,5.6,1.35,.55)
 for i in range(18):
  # The narrow earth stair at the end of the exposure is actually visible
  # in the 2025 photograph. Step count/dimensions remain photo estimates.
  y=-3.30+(i+1)*.183;z=-8.1-i*.185
  soil.add_box(-1.35,(y-3.6)/2,z,1.1,y+3.6,.20)
 # Irregular stone bedding is observed, but these are original approximate
 # rock meshes, never traced photo pixels or a claim of stone-by-stone survey.
 for j,z in enumerate(np.arange(-8.1,11,.57)):
  for i,x in enumerate(np.arange(-2.65,2.7,.59)):
   v=(math.sin(i*2.3+j*7.1)+1)*.5;r=.20+.16*v;h=.19+.16*((i+j)%3)/2
   xx=x+.16*math.sin(j*1.9+i);zz=z+.14*math.cos(i*1.7+j)
   b=bed if (i+j)%3 else grey
   pb=[];pt=[]
   for k in range(7):
    a=k*math.tau/7;rr=r*(.83+.18*math.sin(k*1.87+i*.53+j))
    pb.append((xx+rr*1.26*math.cos(a),-3.29,zz+rr*.77*math.sin(a)))
    pt.append((xx+rr*.86*1.26*math.cos(a+.08),-3.24+h*(.72+.23*math.sin(k*1.3+j*.4)),zz+rr*.86*.77*math.sin(a+.08)))
   for k in range(7):
    q=(k+1)%7
    b.add_quad(pb[q],pb[k],pt[k],pt[q])
    b.add_mesh(np.array([(xx,-3.24+h,zz),pt[q],pt[k]]),np.array([0,1,2]))
    b.add_mesh(np.array([(xx,-3.29,zz),pb[k],pb[q]]),np.array([0,1,2]))
 # Avoid the shared architectural texture's false masonry seams on soil.
 # One broad sample preserves only the non-photographic micro-surface tone.
 soil.uvs=[uv*.006 for uv in soil.uvs]
 return [soil,bed,grass,grey],3.6


def site_dossier(slug,name,origin,base,height,mats,stats,refs,geometry,ids,limits):
 d=dossier(slug,name,name,origin,stats,mats,refs,[],geometry,False,height)
 d['category']='heritage';d['tier']='LoD2-ProceduralLandform';d['qualityStatus']='procedural'
 d['location']['baseAltM']=base;d['location']['placementStatus']='source-boundary-verified' if slug.endswith('terrace') else 'source-point-known-exposure-extent-pending'
 d['countsTowardBuildingCoverage']=False
 a=d['architecturalAudit'];a['floors']=0;a['architecturalHeightM']=height;a['heightStatus']='source-derived-landform-and-explicit-photo-estimates'
 a['structuralSystem']='现存考古遗址地表与剖面；不存在的古代宫殿不重建。'
 a['keyFeaturesVerified']=['近期实拍可辨现存遗址的地表展示、黄土剖面/垫石或台地现场；近期照片不被当作古代建筑存留。']
 a['sourceFeatureIds']=ids;a['sourceFootprintMatchStatus']='known-source-boundary' if slug.endswith('terrace') else 'known-site-point-only'
 a['assumptions']=limits;a['referenceSources']=['https://www.openstreetmap.org/'+i for i in ids]+[r['descriptionUrl'] for r in refs]
 a['photoReviewedSha256']=d['modelArtifact']['sha256']
 r=d['registrationProposal'];r.update(category='heritage',baseAltM=base,qualityTier='procedural-footprint',countsTowardBuildingCoverage=False,replacesOsmIds=[],sourceFeatureIds=ids)
 if slug.endswith('section'):
  r['activationStatus']='disabled-pending-exposure-footprint-and-terrain-cutout';r['requiresTerrainCutout']=True
 else:r['activationStatus']='review-source-derived-terrain-overlay-before-activation';r['requiresTerrainCutout']=True;r['terrainFootprint']=geometry;r['terrainVerticalRangeM']=[base-2.5,base+height]
 return d


def main():
 source=json.loads(SOURCE.read_text())
 f={x['id']:x for x in source['features'] if x['geometry']['type']=='MultiPolygon'}
 proof=json.loads((RAW/'reviewed-photo-evidence.json').read_text())['references']
 ref=[r for r in proof if r['id']=='liangzhu-entrance-xinhua-20261019']
 for slug,(name,en,uid) in SOURCE_RECTS.items():
  geometry=f['way/'+str(uid)]['geometry'];rect=geometry['coordinates'][0][0]
  origin,w,d,u,v=frame(rect);mats,height=entrance(w,d,'gate-hall' in slug);rotate(mats,u,v)
  stats=write_glb(REGION/'landmarks'/f'{slug}.glb',mats,scene_name=slug)
  if stats['bytes']>8_000_000 or stats['triangles']>160000 or stats['primitives']>16:raise ValueError('GLB budget exceeded')
  save(REGION/'building'/f'{slug}.json',dossier(slug,name,en,origin,stats,mats,ref,[uid],geometry,True,height))
  print(slug,stats,'sourceRectM',round(w,2),round(d,2),flush=True)
 slug='liangzhu-liangyue-liuhui';mats,height=sculpture();origin=(119.98265,30.38249)
 stats=write_glb(REGION/'landmarks'/f'{slug}.glb',mats,scene_name=slug)
 save(REGION/'building'/f'{slug}.json',dossier(slug,'良渚古城《良月流晖》主题雕塑（定位待复核）','Liangyue Liuhui Sculpture at Liangzhu Ruins',origin,stats,mats,ref,[],None,False,height))
 print(slug,stats,flush=True)
 # Actual archaeological subjects are delivered separately from the modern
 # entrance. The non-building identity remains explicit in every proposal.
 slug='liangzhu-mojiaoshan-terrace';mats,origin,base,height,geo=mojiaoshan(f['relation/9760777'])
 stats=write_glb(REGION/'landmarks'/f'{slug}.glb',mats,scene_name=slug)
 refs=[r for r in proof if r['id'] in ['liangzhu-xinhua-202504-0','liangzhu-xinhua-202504-6','liangzhu-zisu-camp-20260709']]
 d=site_dossier(slug,'良渚莫角山现存宫殿台地（无古宫殿复原）',origin,base,height,mats,stats,refs,geo,['relation/9760777','node/5313114185'],[
  '台地平面直接取OSM relation9760777，不把historic=castle误作仍在世的宫殿建筑。',
  '地表高程由Terrarium z13 DEM/共享ground估计，实际源像元约16m、城区重采样网格约77–85m；8m三角网只是插值和轮廓裁切，不是8m测量精度。',
  '展示当前草覆土台；不发明宫殿屋顶、古城楼或无法实证的基址排布。近期近景不能完整核验台地各坡面，故仍为程序化地貌而非已认证精模。',
  '叠加层含0.12m防闪烁偏移与2.5m向下裙边，启用前须核对城市地表和现有背景建筑的基础，不能宣称全部无穿插。'])
 save(REGION/'building'/f'{slug}.json',d);print(slug,stats,flush=True)
 slug='liangzhu-south-wall-section';mats,height=south_wall_section();origin=(119.9868272,30.3852236);base=base_alt(*origin)
 stats=write_glb(REGION/'landmarks'/f'{slug}.glb',mats,scene_name=slug)
 refs=[r for r in proof if r['id'] in ['liangzhu-xinhua-202504-12','liangzhu-xinhua-202504-13','liangzhu-xinhua-202504-15']]
 d=site_dossier(slug,'良渚南城墙现存阶梯剖面及垫石（探坑范围待测）',origin,base,height,mats,stats,refs,None,['node/5844138156','relation/9757343'],[
  '新华社2025-04-18现场照片明确显示阶梯状黄土剖面、窄土台阶和不规则石垫层，本模型按这些可见结构制作，不添加未经证实的保护棚屋顶。',
  '源节点是南城墙遗址位置，不是探坑边界；模型8.8×23.2m平面和约3.3m深度为人物比例近似，不能视作实测。',
  '需要精确探坑足迹和城市地形开口后方能启用；当前reviewProposal禁用，避免在完整地面下埋模或凭半径删除邻近遗迹。',
  '垫石分布、土阶数量与剖面纹理是依据观察的独立近似几何，并非逐石测绘，不计建筑精修率。'])
 save(REGION/'building'/f'{slug}.json',d);print(slug,stats,flush=True)
 proposals=[]
 for p in sorted((REGION/'building').glob('liangzhu*.json')):
  d=json.loads(p.read_text())
  if 'registrationProposal' in d:
   r=d['registrationProposal'];r.setdefault('activationStatus','disabled-pending-placement-identity');save(p,d);proposals.append(r)
 save(RAW/'entry-fragment.json',{'schemaVersion':'theworld.landmark-review-proposals/v1','reviewDate':REVIEW,'note':'Only proposals; the task does not mutate the production registry. No candidate receives recent-photo refinement credit.','landmarks':proposals})


if __name__=='__main__':main()
