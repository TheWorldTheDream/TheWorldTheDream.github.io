#!/usr/bin/env python3
"""Compile Shanghai Hongqiao public road geometry and topologically connected traffic.

OSM references, not XY proximity, define junctions. Bridge/tunnel layers are
preserved; their approximate elevations transition with bounded road grades.
Aeroways are intentionally owned by the independent airport surface compiler.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from heapq import heappop, heappush
import json
import math
import os
from pathlib import Path
import re
import struct

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

from build_region import RasterGrid, ROAD_STYLES
from gltf_util import MeshBuilder, write_glb
from build_hongqiao_airfield import (ROOT,RAW,REGION,PBF,BOUNDS,ENU,REFINED,PBF_URL,
                                    load,save,file_sha,project,unproject)

OUT=RAW/'transport-output/roads'
ROADS=set(ROAD_STYLES)-{'runway','taxiway'}
PUBLIC_MAIN={'motorway','motorway_link','trunk','trunk_link','primary','primary_link','secondary','secondary_link','tertiary','tertiary_link'}
MAX_GRADE=.07
STEP_M=12.
ROAD_OFFSET=.18
LEVEL_M=5.4
BOUNDARY_MINIMUMS=RAW.parent/'metro-hongqiao/airport-boundary-minimums.json'


def extract_ways(pbf):
    import osmium
    box=sh.box(*BOUNDS)
    f=osmium.geom.WKBFactory()
    ways=[]
    proc=(osmium.FileProcessor(pbf).with_locations()
          .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
          .with_filter(osmium.filter.KeyFilter('highway')))
    for w in proc:
        t=dict(w.tags)
        if t.get('highway') not in ROADS or any(k in t for k in ('aeroway','area:aeroway','construction:aeroway','proposed:aeroway')):
            continue
        try:
            line=sh.from_wkb(f.create_linestring(w))
        except (ValueError,RuntimeError):
            continue
        if line.intersects(box):
            ways.append(dict(id=w.id,tags=t,nodes=[[n.ref,n.lon,n.lat] for n in w.nodes]))
    return sorted(ways,key=lambda w:w['id'])


def support_obstacles(pbf):
    """Mapped building shells and rail rights of way are excluded from piers."""
    import osmium
    bbox=sh.box(*BOUNDS)
    factory=osmium.geom.WKBFactory()
    obstacles=[]
    proc=(osmium.FileProcessor(pbf).with_areas()
          .with_filter(osmium.filter.KeyFilter('building','railway','natural','water')))
    for obj in proc:
        tags=obj.tags
        try:
            if obj.is_area() and (tags.get('building') or tags.get('natural')=='water' or tags.get('water')):
                geom=sh.from_wkb(factory.create_multipolygon(obj))
                if geom.intersects(bbox):
                    obstacles.append(sh.transform(sh.make_valid(geom),project).buffer(.8))
            elif obj.is_way() and tags.get('railway') in ('rail','light_rail','subway','tram') and tags.get('tunnel')!='yes':
                geom=sh.from_wkb(factory.create_linestring(obj))
                if geom.intersects(bbox):
                    obstacles.append(sh.transform(geom,project).buffer(2.7))
        except (RuntimeError,ValueError,sh.GEOSException):
            continue
    return obstacles


def level(tags):
    try:
        lay=int(tags.get('layer',0))
    except ValueError:
        lay=0
    tunnel=tags.get('tunnel') in ('yes','true','building_passage','culvert') or lay<0
    bridge=tags.get('bridge') in ('yes','viaduct','true','movable') or lay>0
    if tunnel:
        return min(-1,lay)
    return max(1,lay) if bridge else 0


def direction(tags):
    tag=tags.get('oneway')
    if tag in ('-1','reverse'):
        return -1
    if tag in ('no','false','0'):
        return 0
    if tag in ('yes','true','1') or tags.get('junction') in ('roundabout','circular') or tags.get('highway')=='motorway':
        return 1
    return 0


def access(tags):
    for key in ('motorcar','motor_vehicle','vehicle','access'):
        if key in tags:
            return tags[key]
    return 'unspecified'


def visible(tags):
    if level(tags)<0:
        return False
    # Covered ground-level passages remain part of the network; geometry
    # inside terminals or other enclosed structures is intentionally omitted.
    return tags.get('covered')!='yes' or level(tags)>0


def public(tags):
    return access(tags) not in ('no','private','permit','emergency','delivery','agricultural','forestry','customers')


def width_lanes(tags):
    hw=tags['highway']
    hw_width=ROAD_STYLES[hw][0]*2.
    try:
        lanes=max(1,min(10,int(tags.get('lanes'))))
        lane_source='OSM'
    except (TypeError,ValueError):
        lanes=(max(1,round(hw_width/3.35*.72)) if direction(tags) else max(1,round(hw_width/3.35)))
        lane_source='road-class estimate'
    value=str(tags.get('width','')).strip()
    match=re.fullmatch(r'(\d+(?:\.\d+)?)\s*m?',value)
    if match and 1.5<=float(match[1])<=40:
        return float(match[1]),lanes,'OSM',lane_source
    if lane_source=='OSM':
        return max(2.8,lanes*(3.35 if hw in PUBLIC_MAIN else 3.0)+.55),lanes,'OSM lanes estimate',lane_source
    return max(2.8,hw_width*(.72 if direction(tags) else 1.0)),lanes,'road-class estimate',lane_source


# Liang–Barsky clipping retains precise boundary coordinates and original
# endpoint identity. Intersection of two unrelated ways never creates a node.
local_bounds=project([[BOUNDS[0],BOUNDS[3]],[BOUNDS[2],BOUNDS[1]]])
lo=local_bounds[0];hi=local_bounds[1]

def clip(a,b):
    d=b-a
    t0=0.;t1=1.
    for p,q in [(-d[0],a[0]-lo[0]),(d[0],hi[0]-a[0]),(-d[1],a[1]-lo[1]),(d[1],hi[1]-a[1])]:
        if abs(p)<1e-12:
            if q<0:return None
        else:
            t=q/p
            if p<0:t0=max(t0,t)
            else:t1=min(t1,t)
            if t0>t1:return None
    return t0,t1


def endpoint_key(way_id,index,t,ids):
    if abs(t)<1e-10:return 'osm/'+str(ids[0])
    if abs(t-1.)<1e-10:return 'osm/'+str(ids[1])
    return f'clip/{way_id}/{index}/{t:.12f}'


def dense_parts(ways):
    points={}
    parts=[]
    for w in ways:
        nodes=w['nodes'];xy=project([v[1:] for v in nodes])
        current=[]
        for i,(a,b) in enumerate(zip(xy[:-1],xy[1:])):
            cut=clip(a,b)
            if cut is None:
                if len(current)>1:parts.append(dict(way=w,keys=current))
                current=[]
                continue
            t0,t1=cut
            aa=a+(b-a)*t0;bb=a+(b-a)*t1
            length=float(np.linalg.norm(bb-aa))
            if length<.005:
                continue
            key_a=endpoint_key(w['id'],i,t0,[nodes[i][0],nodes[i+1][0]])
            key_b=endpoint_key(w['id'],i,t1,[nodes[i][0],nodes[i+1][0]])
            length_steps=max(1,math.ceil(length/STEP_M))
            keys=[key_a]+[f'sample/{w["id"]}/{i}/{j}' for j in range(1,length_steps)]+[key_b]
            for key,p in zip(keys,np.linspace(aa,bb,len(keys))):
                if key in points and np.linalg.norm(points[key]-p)>.005:
                    raise ValueError(f'OSM node {key} has inconsistent coordinates')
                points[key]=p
            if current and current[-1]!=key_a:
                if len(current)>1:parts.append(dict(way=w,keys=current))
                current=[]
            current.extend(keys[1:] if current else keys)
            if t1<1.-1e-10:
                if len(current)>1:parts.append(dict(way=w,keys=current))
                current=[]
        if len(current)>1:parts.append(dict(way=w,keys=current))
    return points,parts


def elevations(points,parts,ground,boundary_minimums):
    baseline={key:ground.sample(*unproject(xz))+ROAD_OFFSET for key,xz in points.items()}
    targets=defaultdict(list)
    adjacency=defaultdict(dict)
    for part in parts:
        lev=level(part['way']['tags'])
        for k in part['keys']:
            targets[k].append(baseline[k]+lev*LEVEL_M)
        for a,b in zip(part['keys'][:-1],part['keys'][1:]):
            d=float(np.linalg.norm(points[a]-points[b]))
            if d<.005:continue
            adjacency[a][b]=d
            adjacency[b][a]=d
    # The city compiler independently follows actual OSM ways across the
    # rectangle. Its three measured-by-propagation seam constraints apply to
    # these exact clipped way vertices, without coordinate snapping.
    for row in boundary_minimums.get('corrections',[]):
        expected=project(row['lonLat'])
        candidates={k for part in parts if str(part['way']['id'])==str(row['osmWayId']) for k in part['keys']
                    if np.linalg.norm(points[k]-expected)<.12}
        if len(candidates)!=1:
            raise ValueError(f'Boundary constraint must match one actual waypoint: {row}')
        k=next(iter(candidates))
        targets[k].append(float(row['minimumAltM']))
    # At all actual OSM junctions choose a shared height. Extend each elevated
    # approach downward no faster than 7%, including transition ways whose
    # OSM layer tag has already changed. Tunnels remain hidden geometry.
    y={k:max(targets[k]) for k in points}
    heap=[(-height,k) for k,height in y.items()]
    import heapq
    heapq.heapify(heap)
    while heap:
        val,k=heappop(heap)
        if -val<y[k]-1e-8:continue
        for other,d in adjacency[k].items():
            candidate=y[k]-MAX_GRADE*d
            if candidate>y[other]+1e-8:
                y[other]=candidate
                heappush(heap,(-candidate,other))
    max_grade=max(abs(y[a]-y[b])/d for a,ns in adjacency.items() for b,d in ns.items())
    return baseline,y,adjacency,max_grade


def xyz(points,y,key,offset=0.):
    a=points[key]
    return [float(a[0]),float(y[key]+offset),float(a[1])]


def normals(pts):
    xy=pts[:,[0,2]]
    direction=np.diff(xy,axis=0)
    length=np.linalg.norm(direction,axis=1)
    unit=direction/np.maximum(length[:,None],1e-6)
    tangent=np.vstack([unit[0],unit[:-1]+unit[1:],unit[-1]])
    tangent/=np.maximum(np.linalg.norm(tangent,axis=1,keepdims=True),1e-6)
    n=np.column_stack([-tangent[:,1],tangent[:,0]])
    return n,np.concatenate([[0],np.cumsum(length)])


def add_strip(mesh,pts,n,dist,left,right,raise_y=0.,uv_range=(0.,1.)):
    a=pts.copy();b=pts.copy()
    a[:,[0,2]]+=n*left;b[:,[0,2]]+=n*right
    a[:,1]+=raise_y;b[:,1]+=raise_y
    p=np.empty((len(pts)*2,3),dtype=float);p[0::2]=a;p[1::2]=b
    idx=[]
    for i in range(len(pts)-1):
        idx.extend((i*2,i*2+1,i*2+3,i*2,i*2+3,i*2+2))
    face=np.asarray(idx,dtype=np.uint32).reshape(-1,3)
    tri=p[face];normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    flipped=normal[:,1]<0
    face[flipped]=face[flipped][:,[0,2,1]]
    valid=np.linalg.norm(normal,axis=1)>1e-8
    uv=np.column_stack([np.tile(uv_range,len(pts)),np.repeat(dist*.1,2)])
    mesh.add_mesh(p,face[valid].reshape(-1),nor=np.tile([0.,1.,0.],(len(p),1)),uv=uv)
    return a,b


def road_uv(tags,lanes,width):
    # Sample different sections of the shared painted asphalt texture.
    # The selected lanes are a visual approximation; exact OSM lane counts
    # remain available in the network, including irregular merge markings.
    if tags['highway'] not in PUBLIC_MAIN or lanes<=1 or width<4.5:
        return (.06,.14)
    if direction(tags):
        return (.55,.79) if lanes==2 else (.52,.96)
    if lanes<=2:return (.36,.64)
    if lanes<=4:return (.23,.77)
    return (.025,.975)


def profile_indices(pts,keys,tolerance=.12):
    # Preserve every original OSM node (including grade-separated junctions)
    # while removing intermediate samples on effectively straight 3D spans.
    mandatory=[i for i,k in enumerate(keys) if not k.startswith('sample/')]
    keep=set(mandatory)
    for i,j in zip(mandatory[:-1],mandatory[1:]):
        stack=[(i,j)]
        while stack:
            a,b=stack.pop()
            if b<=a+1:continue
            line=pts[b]-pts[a]
            length2=float(line@line)
            if length2<1e-12:continue
            q=pts[a+1:b]-pts[a]
            fraction=np.clip(q@line/length2,0.,1.)
            deviation=np.linalg.norm(q-fraction[:,None]*line,axis=1)
            k=int(np.argmax(deviation))+a+1
            if deviation[k-a-1]>tolerance:
                keep.add(k);stack.extend([(a,k),(k,b)])
    return sorted(keep)


def deck_wall(mesh,edge,depth,upper=0.):
    for a,b in zip(edge[:-1],edge[1:]):
        a1=a.copy();b1=b.copy();a0=a.copy();b0=b.copy()
        a1[1]+=upper;b1[1]+=upper;a0[1]-=depth;b0[1]-=depth
        if np.linalg.norm(a-b)>.005:
            mesh.add_quad(a0,b0,b1,a1)


def external_material_paths(glb_path, reference_dir):
    """Resolve each external texture from the supplied GLB reference directory."""
    raw=Path(glb_path).read_bytes()
    json_length,chunk_type=struct.unpack_from('<II',raw,12)
    if raw[:4]!=b'glTF' or chunk_type!=0x4E4F534A:
        raise ValueError(f'Not a glTF 2.0 JSON chunk: {glb_path}')
    gltf=json.loads(raw[20:20+json_length])
    material_root=(ROOT/'materials').resolve()
    for image in gltf.get('images',[]):
        if 'uri' not in image:
            continue
        target=(Path(reference_dir)/image['uri']).resolve()
        if not target.is_relative_to(material_root) or not target.is_file():
            raise ValueError(f'Invalid shared material URI {image["uri"]}: {target}')
        yield image,target


def retarget_material_uris(glb_path,installed_dir):
    """Staging output must reference shared materials from the installed directory.

    Rebuild only the padded glTF JSON chunk. The original geometry binary
    stays byte-for-byte unchanged.
    """
    glb_path=Path(glb_path)
    raw=glb_path.read_bytes()
    json_length,chunk_type=struct.unpack_from('<II',raw,12)
    gltf=json.loads(raw[20:20+json_length])
    targets=[target for _,target in external_material_paths(glb_path,glb_path.parent)]
    external=[image for image in gltf.get('images',[]) if 'uri' in image]
    for image,target in zip(external,targets):
        image['uri']=Path(os.path.relpath(target,Path(installed_dir).resolve())).as_posix()
    chunk=json.dumps(gltf,separators=(',',':')).encode('utf-8')
    chunk+=b' '*((-len(chunk))%4)
    tail=raw[20+json_length:]
    output=struct.pack('<4sII',b'glTF',2,20+len(chunk)+len(tail))+struct.pack('<II',len(chunk),chunk_type)+chunk+tail
    glb_path.write_bytes(output)
    if len(list(external_material_paths(glb_path,installed_dir)))!=len(targets):
        raise ValueError('Road material URI count changed during installation retargeting')
    return len(output)


def road_mesh(points,y,baseline,parts,out,pbf):
    asphalt=MeshBuilder('road_asphalt',material_id='mat_asphalt_road_lanes',base_color=(1.,1.,1.,1),roughness=.96)
    structure=MeshBuilder('mat_concrete_architectural',base_color=(.75,.76,.77,1),double_sided=True,roughness=.89)
    ways_rendered=set();segments=0
    # Obstacles at ground level block inferred generic bridge-support columns.
    lower=support_obstacles(pbf)
    for part in parts:
        t=part['way']['tags']
        if level(t)==0 and visible(t):
            line=sh.LineString([points[k] for k in part['keys']])
            lower.append(line.buffer(width_lanes(t)[0]/2+1.8,cap_style='round'))
    occupied=sh.STRtree(lower)
    support_count=0
    support_cells=defaultdict(list)
    join_edges=defaultdict(list)
    join_ways=defaultdict(set)
    apron_mask=sh.transform(shape(load(RAW/'raster/airfield-grade.json')['pavementMask']),project)

    for part in parts:
        w=part['way'];t=w['tags'];keys=part['keys']
        if not visible(t):continue
        dense=np.array([xyz(points,y,k) for k in keys])
        use=profile_indices(dense,keys)
        pts=dense[use]
        n,dist=normals(pts)
        width,lanes,_,_=width_lanes(t);half=width/2.
        # A mapped restricted service path across an existing concrete apron
        # shares that paved appearance rather than creating an asphalt island.
        pavement_service=(t['highway']=='service' and not public(t) and t.get('surface')!='asphalt'
                          and level(t)==0)
        if pavement_service:
            xy=pts[:,[0,2]]
            inside=sh.intersects(apron_mask,sh.points((xy[:-1]+xy[1:])*.5))
            boundaries=[0]+[i for i in range(1,len(inside)) if inside[i]!=inside[i-1]]+[len(inside)]
            for a,b in zip(boundaries[:-1],boundaries[1:]):
                mat=structure if inside[a] else asphalt
                add_strip(mat,pts[a:b+1],n[a:b+1],dist[a:b+1],-half,half,uv_range=road_uv(t,lanes,width))
            l=pts.copy();r=pts.copy();l[:,[0,2]]-=n*half;r[:,[0,2]]+=n*half
        else:
            l,r=add_strip(asphalt,pts,n,dist,-half,half,uv_range=road_uv(t,lanes,width))
        for j,i in enumerate(use):
            key=keys[i]
            if key.startswith('osm/'):
                join_edges[key].extend([l[j],r[j]])
                join_ways[key].add(w['id'])

        lev=level(t)
        if lev>0:
            deck_wall(structure,l,.64);deck_wall(structure,r,.64)
            add_strip(structure,pts,n,dist,-half,half,-.63)
            # Simple continuous concrete deck guard edges, batched with fascia.
            for sign in (-1,1):
                side0=sign*(half-.22);side1=sign*half
                a,b=add_strip(structure,pts,n,dist,min(side0,side1),max(side0,side1),.67)
                deck_wall(structure,a,.67)
            # Sparse estimated piers, omitted where another mapped surface road
            # passes below. Exact support positions are not in the source.
            if dist[-1]>=60:
                for at in np.arange(25.,dist[-1]-20.,45.):
                    pos=np.array([np.interp(at,dist,pts[:,k]) for k in range(3)])
                    if len(occupied.query(sh.Point(pos[0],pos[2]),predicate='intersects')):continue
                    cell=(math.floor(pos[0]/4),math.floor(pos[2]/4))
                    if any(np.linalg.norm(pos[[0,2]]-q)<3. for dx in (-1,0,1) for dz in (-1,0,1)
                           for q in support_cells[(cell[0]+dx,cell[1]+dz)]):continue
                    idx=int(np.argmin(np.linalg.norm(dense[:,[0,2]]-pos[[0,2]],axis=1)))
                    floor=baseline[keys[idx]]-ROAD_OFFSET-.75
                    height=pos[1]-.64-floor
                    if height<2.3:continue
                    structure.add_cylinder(pos[0],floor,pos[2],.50,.54,height,segments=6,cap_top=True,cap_bottom=True,smooth=False)
                    support_cells[cell].append(pos[[0,2]].copy())
                    support_count+=1
        segments+=1;ways_rendered.add(w['id'])
    # At true shared OSM nodes connect the incident strip cross-sections.
    # No junction is invented for two ways crossing at different layers.
    join_count=0
    for key,lateral in join_edges.items():
        if len(join_ways[key])<2:continue
        xz=np.asarray(lateral)[:,[0,2]]
        hull=sh.MultiPoint(xz).convex_hull
        if hull.geom_type!='Polygon' or hull.area<.02:continue
        c=np.array(hull.centroid.coords[0]);rr=np.asarray(sh.orient_polygons(hull,exterior_cw=True).exterior.coords)[:-1]
        p=np.array([[c[0],y[key]+.013,c[1]],*[[q[0],y[key]+.013,q[1]] for q in rr]])
        faces=np.array([[0,i+1,1+(i+1)%len(rr)] for i in range(len(rr))],dtype=np.uint32)
        uv=np.column_stack([.06+(p[:,0]-p[:,0].min())/max(.1,np.ptp(p[:,0]))*.08,p[:,2]*.1])
        asphalt.add_mesh(p,faces.reshape(-1),nor=np.tile([0.,1.,0.],(len(p),1)),uv=uv)
        join_count+=1
    builders=[m for m in [asphalt,structure] if m.vertex_count]
    result=write_glb(out/'roads.glb',builders,scene_name='Hongqiao roads')
    result['bytes']=retarget_material_uris(out/'roads.glb',REGION/'roads')
    result.update(renderedWays=len(ways_rendered),renderedClippedSegments=segments,estimatedSupports=support_count,exactNodeJunctionSurfaces=join_count)
    return result

def feature_for_part(part,points,y):
    w=part['way'];t=w['tags'];keys=part['keys'];ll=unproject(np.array([points[k] for k in keys]))
    return dict(type='Feature',id=f'way/{w["id"]}',properties=dict(osm_id=w['id'],**t,
                altitudesM=[round(y[k],3) for k in keys],surfaceVisible=visible(t)),
                geometry=dict(type='LineString',coordinates=np.round(ll,8).tolist()))


def routing_graph(points,y,parts):
    degree=Counter()
    ways_at=defaultdict(set)
    for part in parts:
        w=part['way']
        for a,b in zip(part['keys'][:-1],part['keys'][1:]):
            degree[a]+=1;degree[b]+=1
        for key in part['keys']:
            ways_at[key].add(w['id'])
    graph_edges=[]
    nodes={}
    for i,part in enumerate(parts):
        w=part['way'];t=w['tags'];keys=part['keys']
        breaks=[0]+[j for j in range(1,len(keys)-1) if degree[keys[j]]!=2 or len(ways_at[keys[j]])>1]+[len(keys)-1]
        if len(breaks)==2 and keys[0]==keys[-1]: breaks.insert(1,len(keys)//2)
        for k,(a,b) in enumerate(zip(breaks[:-1],breaks[1:])):
            seq=keys[a:b+1]
            if len(seq)<2 or seq[0]==seq[-1]:continue
            d=float(np.sum(np.linalg.norm(np.diff([points[q] for q in seq],axis=0),axis=1)))
            if d<.01:continue
            for q in (seq[0],seq[-1]):
                nodes[q]=dict(id=q,lonLat=np.round(unproject(points[q]),8).tolist(),
                              position=np.round(xyz(points,y,q),3).tolist(),
                              boundary=q.startswith('clip/'))
            width,lanes,width_source,lane_source=width_lanes(t)
            graph_edges.append(dict(id=f'{w["id"]}/{i}/{k}',osmWayId=w['id'],
                    fromNode=seq[0],toNode=seq[-1],lengthM=round(d,3),
                    highway=t['highway'],name=t.get('name',''),layer=level(t),
                    bridge=level(t)>0,tunnel=level(t)<0,oneway=direction(t),
                    access=access(t),public=public(t),surfaceVisible=visible(t),widthM=round(width,2),
                    widthSource=width_source,lanes=lanes,lanesSource=lane_source,
                    pts=np.round([xyz(points,y,q) for q in seq],3).tolist()))
    return nodes,graph_edges


def make_adj(edges,visible_only=False):
    adj=defaultdict(list);reverse=defaultdict(list)
    for e in edges:
        if not e['public'] or (visible_only and not e['surfaceVisible']):continue
        a,b=e['fromNode'],e['toNode'];d=e['lengthM']
        if e['oneway']!=-1:
            adj[a].append((b,d,e,False));reverse[b].append((a,d,e,False))
        if e['oneway']!=1:
            adj[b].append((a,d,e,True));reverse[a].append((b,d,e,True))
    return adj,reverse


def shortest(adj,start,targets):
    d={start:0.};parent={}
    heap=[(0.,start)]
    found=None
    while heap:
        distance,k=heappop(heap)
        if distance>d[k]+1e-8:continue
        if k in targets and k!=start:
            found=k;break
        for other,l,e,rev in adj.get(k,[]):
            candidate=distance+l
            if candidate<d.get(other,float('inf'))-1e-8:
                d[other]=candidate
                parent[other]=(k,e,rev);heappush(heap,(candidate,other))
    if found is None:return None
    route=[];k=found
    while k!=start:
        a,e,rev=parent[k];route.append((e,rev));k=a
    return route[::-1],found,d[found]


def components(adj):
    undirected=defaultdict(set)
    for a,links in adj.items():
        for b,*_ in links:
            undirected[a].add(b);undirected[b].add(a)
    seen=set();sizes=[]
    for a in sorted(undirected):
        if a in seen:continue
        stack=[a];seen.add(a);count=0
        while stack:
            k=stack.pop();count+=1
            for b in undirected[k]:
                if b not in seen:seen.add(b);stack.append(b)
        sizes.append(count)
    return sorted(sizes,reverse=True)


def ambient_and_audit(nodes,edges,out,base_path=None):
    adj,reverse=make_adj(edges)
    visible_adj,visible_rev=make_adj(edges,True)
    boundary={k for k,a in nodes.items() if a['boundary']}
    # Anchor only known named road approaches, no synthetic coordinates.
    source_names={
        'T1 terminal-front access':('虹桥路',[93182227,861043486,861043487]),
        'T1 south approach':('迎宾一路',[140822895,861285813]),
        'T2 departure':('2号航站楼出发',[183941702,1206873283]),
        'T2 arrival and parking':('到达/停车库',[449059613,228190801]),
        'Hongqiao railway station departure':('虹桥火车站出发',[449211390]),
        'North airport arterial':('虹翟高架路',[]),
        'South airport arterial':('虹渝高架路',[]),
        'West airport arterial':('建虹高架路',[]),
    }
    selected=[];audit=[];verified=[]
    for label,(name,preferred) in source_names.items():
        named=[e for e in edges if e['name']==name and e['public'] and e['surfaceVisible']
               and (not preferred or e['osmWayId'] in preferred)]
        if not named:
            audit.append(dict(name=label,sourceName=name,status='not mapped'));continue
        # Check a complete directed path passing through the actual named
        # approach edge, rather than a route ending at its nearest endpoint.
        chosen=None
        for anchor in sorted(named,key=lambda e:e['lengthM'],reverse=True):
            reversed_anchor=anchor['oneway']==-1
            start=anchor['toNode'] if reversed_anchor else anchor['fromNode']
            end=anchor['fromNode'] if reversed_anchor else anchor['toNode']
            inbound=shortest(reverse,start,boundary)
            outbound=shortest(adj,end,boundary)
            if inbound and outbound:
                chosen=anchor,reversed_anchor,start,end,inbound,outbound
                break
        if not chosen:
            audit.append(dict(name=label,sourceName=name,status='no complete directed route'));continue
        anchor,anchor_rev,start,end,inbound,outbound=chosen
        route_record=dict(name=label,sourceName=name,anchorWayId=anchor['osmWayId'],
                          anchorEdge=anchor['id'],anchorLengthM=anchor['lengthM'])
        for desc,result,point in [('outbound',outbound,end),('inbound',inbound,start)]:
            route,boundary_node,length=result
            if desc=='inbound':route=route[::-1]
            route_record[desc]=dict(lengthM=round(length,1),boundaryNode=boundary_node,anchorNode=point,
                  wayIds=[e['osmWayId'] for e,_ in route],tunnelEdges=sum(e['tunnel'] for e,_ in route))
        audit.append(route_record)
        route=inbound[0][::-1]+[(anchor,anchor_rev)]+outbound[0]
        verified.append(dict(id='hub-'+str(len(verified)+1),name=label,
                             startNode=inbound[1],endNode=outbound[1],
                             sections=[dict(edgeId=e['id'],reversed=rev) for e,rev in route],
                             lengthM=round(sum(e['lengthM'] for e,_ in route),2),
                             includesTunnel=any(e['tunnel'] for e,_ in route)))
        a=shortest(visible_rev,start,boundary);b=shortest(visible_adj,end,boundary)
        if a and b:
            selected.append((label+' through route',a[0][::-1]+[(anchor,anchor_rev)]+b[0]))
        elif a:
            selected.append((label+' inbound',a[0][::-1]+[(anchor,anchor_rev)]))
        elif b:
            selected.append((label+' outbound',[(anchor,anchor_rev)]+b[0]))
    # Additional real named major road strips offer local traffic on both
    # sides of the airport and help coverage beyond the hub test paths.
    existing={tuple((e['id'],rev) for e,rev in r) for _,r in selected}
    for e in sorted(edges,key=lambda a:a['lengthM'],reverse=True):
        if len(selected)>=90:break
        if not e['public'] or not e['surfaceVisible'] or e['highway'] not in PUBLIC_MAIN or e['lengthM']<130:
            continue
        rev=e['oneway']==-1
        key=((e['id'],rev),)
        if key not in existing:
            selected.append((e['name'] or e['highway'],[(e,rev)]))
            existing.add(key)
    roads=[]
    for name,route in selected:
        pts=[]
        for e,rev in route:
            p=e['pts'][::-1] if rev else e['pts']
            if pts and np.linalg.norm(np.array(pts[-1])-p[0])>.015:
                raise ValueError(f'Discontinuous traffic at {e["id"]}')
            pts.extend(p[1:] if pts else p)
        if len(pts)<2:continue
        roads.append(dict(name=name,routeId='ambient-'+str(len(roads)+1),pts=[[round(x,3),round(y+.14,3),round(z,3)] for x,y,z in pts],
                          oneway=True,laneOffsetM=0,speedMps=9.5))
        verified.append(dict(id=roads[-1]['routeId'],name=name,
                             startNode=route[0][0]['toNode' if route[0][1] else 'fromNode'],
                             endNode=route[-1][0]['fromNode' if route[-1][1] else 'toNode'],
                             sections=[dict(edgeId=e['id'],reversed=rev) for e,rev in route],
                             lengthM=round(sum(e['lengthM'] for e,_ in route),2),includesTunnel=False))
    edge_by_id={e['id']:e for e in edges}
    for route in verified:
        cursor=route['startNode']
        for section in route['sections']:
            e=edge_by_id[section['edgeId']];rev=section['reversed']
            if not e['public'] or (rev and e['oneway']==1) or (not rev and e['oneway']==-1):
                raise ValueError(f"Invalid directed route {route['id']} on edge {e['id']}")
            if (e['toNode'] if rev else e['fromNode'])!=cursor:
                raise ValueError(f"Disconnected directed route {route['id']} at {e['id']}")
            cursor=e['fromNode'] if rev else e['toNode']
        if cursor!=route['endNode']:
            raise ValueError(f"Incorrect end for route {route['id']}")
    old=load(base_path) if base_path and Path(base_path).exists() else {}
    airport_geom=next((shape(f['geometry']) for f in load(RAW/'airfield-sources.geojson')['features']
                      if f['id']=='relation/21913346'),None)
    trees=[]
    for t in old.get('trees',[]):
        if not isinstance(t,list) or len(t)<3:continue
        ll=unproject([t[0],t[2]])
        if airport_geom is None or not airport_geom.covers(sh.Point(*ll)):
            trees.append(t)
    payload=dict(roads=roads,trees=trees,riverPath=old.get('riverPath',[]))
    if 'maxShipOffsetM' in old:payload['maxShipOffsetM']=old['maxShipOffsetM']
    save(out/'ambient-paths.json',payload)
    return dict(airportAccess=audit,publicConnectedComponentSizes=components(adj),
                visiblePublicComponentSizes=components(visible_adj),ambientRoads=len(roads),
                boundaryNodes=len(boundary)),verified


def compile_roads(pbf=PBF,ground_path=REFINED,out=OUT,base_path=None,boundary_path=BOUNDARY_MINIMUMS):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    ground=RasterGrid(load(ground_path))
    ways=extract_ways(pbf);points,parts=dense_parts(ways)
    boundary_path=Path(boundary_path)
    if not boundary_path.exists():boundary_path=REGION/'roads/boundary-minimums.json'
    boundary_minimums=load(boundary_path) if boundary_path.exists() else dict(corrections=[])
    save(out/'boundary-minimums.json',boundary_minimums,pretty=True)
    baseline,y,adj,max_grade=elevations(points,parts,ground,boundary_minimums)
    mesh=road_mesh(points,y,baseline,parts,out,pbf)
    nodes,edges=routing_graph(points,y,parts)
    qa,verified=ambient_and_audit(nodes,edges,out,base_path)
    features=[feature_for_part(part,points,y) for part in parts if visible(part['way']['tags'])]
    save(out/'owned-centrelines.geojson',dict(type='FeatureCollection',features=features))
    network=dict(schema='theworld.road-network/v1',crs='EPSG:4326 and ENU-Y-UP metres',
                 origin=dict(lon=ENU.lon0,lat=ENU.lat0,altM=ENU.alt0),
                 source=dict(url=PBF_URL,sha256=file_sha(pbf),license='ODbL-1.0',attribution='© OpenStreetMap contributors'),
                 terrainSourceSHA256=file_sha(ground_path),
                 elevationModel=dict(method='Terrain sample plus level-specific approximate 5.4m decks; 7% bounded approach gradients, unified at exact OSM shared nodes',
                                     maxGradePercent=round(max_grade*100,5),layerSpacingM=LEVEL_M,
                                     roadOffsetM=ROAD_OFFSET,boundaryMinimums=boundary_minimums,limitations='Road heights and lanes without surveyed values are estimates. Underground segments remain routable but are not rendered.'),
                 nodes=list(nodes.values()),edges=edges,verifiedRoutes=verified,
                 stats=dict(sourceWays=len(ways),clippedWays=len(parts),renderedWays=mesh['renderedWays'],
                            nodes=len(nodes),edges=len(edges),restrictedEdges=sum(not e['public'] for e in edges),
                            bridges=sum(e['bridge'] for e in edges),tunnels=sum(e['tunnel'] for e in edges),
                            maxGradePercent=round(max_grade*100,4),**qa),
                 asset=dict(path='roads.glb',sha256=file_sha(out/'roads.glb'),**mesh))
    save(out/'network.json',network)
    save(out/'road-audit.json',dict(mesh=network['asset'],stats=network['stats']),pretty=True)
    print('Roads:',{k:v for k,v in network['stats'].items() if not isinstance(v,list)})
    for q in qa['airportAccess']:
        print(q['name'],q.get('anchorWayId'),('in',q.get('inbound') and q['inbound']['lengthM']),('out',q.get('outbound') and q['outbound']['lengthM']))
    print('Mesh:',mesh)
    return network


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pbf',type=Path,default=PBF)
    parser.add_argument('--ground-json',type=Path,default=REFINED)
    parser.add_argument('--out-dir',type=Path,default=OUT)
    parser.add_argument('--ambient-base',type=Path,default=REGION/'roads/ambient-paths.json')
    parser.add_argument('--boundary-minimums',type=Path,default=BOUNDARY_MINIMUMS)
    a=parser.parse_args()
    compile_roads(a.pbf,a.ground_json,a.out_dir,a.ambient_base,a.boundary_minimums)


if __name__=='__main__':
    main()
