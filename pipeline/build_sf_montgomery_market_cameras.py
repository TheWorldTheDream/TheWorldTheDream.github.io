import sys,json,math,zipfile
from pathlib import Path
import numpy as np,shapely as sh
from shapely.geometry import shape,LineString,Point
from shapely.affinity import scale
sys.path.insert(0,"pipeline")
from build_region import RasterGrid
p=Path("raw-sources/san-francisco/montgomery-market")
z=zipfile.ZipFile(p/"osm/montgomery-market.zip")
fs=json.loads(z.read("montgomery-market/building.geojson"))["features"]
grid=RasterGrid(json.load(open(p/"raster/ground.json")))
tall=json.load(open(p/"osm/tall.json"))["buildings"];by={r["uid"]:r for r in tall}
localx=111320*math.cos(math.radians(37.78975));localy=-110960
polys=np.array([scale(shape(f["geometry"]),localx,localy,origin=(0,0)) for f in fs],object)
tree=sh.STRtree(polys)
supp=json.load(open(p/"osm/height-overrides.json"))["overrides"]
heights=[]
for f in fs:
 v=f["properties"];uid=v["uid"]
 if uid in by:h=by[uid]["heightM"]
 elif uid.split("/")[-1] in supp:h=supp[uid.split("/")[-1]]["heightM"]
 elif v.get("height"):
  try:h=float(v["height"])
  except:h=30
 elif v.get("building:levels"):
  try:h=float(v["building:levels"])*3.8
  except:h=30
 else:h=30
 heights.append(h+grid.sample(v["centroidLon"],v["centroidLat"]))
out={}
details=json.load(open(p/"model-details.json"))
for r in tall:
 uid=r["uid"];idx=next(i for i,f in enumerate(fs) if f["properties"]["uid"]==uid)
 v=fs[idx]["properties"];lon,lat=v["centroidLon"],v["centroidLat"];h=r["heightM"];ground=details[uid]["baseAltM"]
 px,pz=lon*localx,lat*localy
 # The refined 88 Kearny cap is at the rounded street corner; favour
 # the southwest camera angle while retaining full source ray testing.
 round_corner=uid=="relation/3492880"
 targety=ground+h*(.64 if round_corner else .56)
 best=None
 distances=(170,190,210) if round_corner else [max(170,h*1.35),max(190,h*1.55),max(210,h*1.75)]
 pitches=(26,30,34,38) if round_corner else (16,22,28,34,40)
 yaws=range(195,256,5) if round_corner else range(0,360,5)
 for distance in distances:
  for pitch in pitches:
   rad=math.radians(pitch);length=distance*math.cos(rad);cy=targety+distance*math.sin(rad)
   for yaw in yaws:
    a=math.radians(yaw);cx=px+length*math.sin(a);cz=pz+length*math.cos(a)
    line=LineString([(px,pz),(cx,cz)])
    blocker=0;penalty=0
    for j in tree.query(line.buffer(1.5)):
     if j==idx:continue
     intersection=line.intersection(polys[j].buffer(1.0))
     if intersection.is_empty:continue
     d=line.project(intersection.centroid)/length if length else 0
     line_height=targety+(cy-targety)*d
     if heights[j]+4>line_height:blocker+=1;penalty+=max(0,heights[j]+4-line_height)
    # Prefer unobstructed centerline, two facade sides and modest pitch.
    angle=abs(((yaw+details[uid]["yaw"]+45)%90)-45)
    camera_preference=(abs(yaw-215)*.04+abs(pitch-28)*.25+abs(distance-185)*.02) if round_corner else abs(pitch-24)*.7+abs(distance-h*1.48)*.025+abs(angle-35)*.035
    score=(blocker,round(penalty,2),camera_preference)
    if best is None or score<best[0]:best=(score,yaw,pitch,distance,targety)
 _,yaw,pitch,distance,targety=best
 out[uid]={"yaw":yaw,"pitch":pitch,"distance":round(distance,2),"focusAltM":round(targety,2),"blockers":best[0][0]}
 print(r["name"],out[uid],flush=True)
(p/"focus-cameras.json").write_text(json.dumps(out,indent=2)+"\n")
