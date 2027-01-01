#!/usr/bin/env python3
"""Compile the mapped operational airfield at HGH in the district's metre ENU.

Uses the OSM PBF, public capacity and historical engineering facts and both
meshes already produced by rebuild_district_water.py. The airport patch does not
replace the river model. Only the airside surfaces, their shoulders and the
mapped road portal openings are graded. All outputs default to ignored staging.

From the repository root:
  python3 pipeline/build_xiaoshan_airfield.py           # stage, audit
  python3 pipeline/build_xiaoshan_airfield.py --publish # update only this layer

Use the dated Zhejiang PBF listed in SOURCE under raw-sources/pbf-cache/.
The road compiler supplies the ten portal axes. Run again after replacing the
ungraded district terrain, passing --source <ungraded district folder>.
"""
import argparse
import hashlib
import json
import shutil
import struct
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape

from airport_surfaces import extract_airfield, airfield_plan, compile_surfaces, project, _run
from build_region import LocalENU
from district_hydrology import _bary, _cross, cover_depth
from gltf_util import REPO_ROOT, MeshBuilder, compute_vertex_normals, write_glb
from validate_district_water import mesh
from vector_shoreline import _mesh

REGION=REPO_ROOT/'asia/china/zhejiang/hangzhou/xiaoshan'
RAW=REPO_ROOT/'raw-sources/xiaoshan/airfield'
PBF=REPO_ROOT/'raw-sources/pbf-cache/zhejiang.osm.pbf'
PORTALS=REPO_ROOT/'raw-sources/hangzhou/xiaoshan/airport-roads/portal.json'
BOUNDS=[120.38,30.195,120.48,30.271]
SOURCE='https://download.geofabrik.de/asia/china/zhejiang/zhejiang-261231.osm.pbf'
ARCHIVE='https://upload.wikimedia.org/wikipedia/commons/e/e6/ZSHC-1A.pdf'
OPERATOR='https://www.hzairport.com/survey/capability.html'
CODES='https://www.hzairport.com/media/detail/id/6051.html'
LIGHTS='https://www.hzairport.com/party/detail/id/5295.html'
ZDATUM='https://zfgb.hangzhou.gov.cn/10/105220253/t125220253054/520123.shtml'
PHASE4='https://www.hzairport.com/tender/detail/id/5752.html'
MASTER='https://stb.hangzhou.gov.cn/art/2020/11/13/art_1229052380_58894276.html'
ALT=6.7
STAGE=RAW/'staged'


def datum():
    origin=json.loads((REGION/'manifest.json').read_bytes())['origin']
    return LocalENU(origin['lon'],origin['lat'],origin.get('altM',0.))


class TerrainSampler:
    """Exact barycentric terrain GLB sampler. __call__(xz) or .sample(lon,lat)."""
    def __init__(self, root=REGION, lod='mid'):
        self.enu=datum()
        self.p,self.idx=mesh(Path(root)/f'terrain/terrain-{lod}.glb')
        self.tri=self.p[:,[0,2]].astype(float)[self.idx]
        self.polygons=sh.polygons(self.tri)
        self.tree=sh.STRtree(self.polygons)

    def coordinates(self,xz):
        xz=np.asarray(xz,dtype=float).reshape(-1,2)
        a,b=self.tree.query(sh.points(xz),predicate='intersects')
        faces=np.full(len(xz),-1,np.int32)
        faces[a]=b
        if np.min(faces)<0:
            raise ValueError('Ground coordinates outside terrain GLB')
        return self.idx[faces],_bary(xz,self.tri[faces])

    def __call__(self,xz):
        ids,weights=self.coordinates(xz)
        return np.sum(weights*self.p[:,1][ids],axis=1)

    def sample(self,lon,lat):
        return float(self([self.enu.to_xz(lon,lat)])[0])


def colors(path):
    data=path.read_bytes()
    start=20+struct.unpack_from('<I',data,12)[0]
    doc=json.loads(data[20:start])
    prim=doc['meshes'][0]['primitives'][0]
    attr=doc['accessors'][prim['attributes']['COLOR_0']]
    view=doc['bufferViews'][attr['bufferView']]
    assert attr['componentType']==5126 and attr['type']=='VEC3'
    return np.frombuffer(data,dtype='<f4',count=3*attr['count'],
                         offset=start+8+view.get('byteOffset',0)+attr.get('byteOffset',0)).reshape(-1,3)


def runways_from_osm(features,enu):
    out=[]
    for f in features:
        t=f['properties']
        if t.get('aeroway')!='runway':
            continue
        length,width={'06/24':(3400,60),'07/25':(3600,45)}[t['ref']]
        if (float(t['length']),float(t['width']))!=(length,width):
            raise ValueError('Check changed OSM dimensions against airport sources')
        xy=shape(f['geometry']).coords
        ends=sorted([xy[0],xy[-1]])
        dx,dz=np.diff(project(enu,ends),axis=0)[0]
        out.append(dict(ref=t['ref'],lengthM=length,widthM=width,shoulderM=7.5 if width==45 else 0,
                        osmIds=[f['id']],endpoints=ends,sourceUrls=[OPERATOR,CODES,ARCHIVE],
                        status='operational',elevationM=[ALT,ALT],stripLengthM=length+120,
                        stripWidthM=300,surface='concrete',mappedAxisLengthM=round(float(np.hypot(dx,dz)),3),
                        trueBearingDeg=round(float(np.degrees(np.arctan2(dx,-dz))),3)))
    assert len(out)==2
    return out


def taxi_width(t):
    return 25. if str(t.get('ref','')).startswith(('C','D')) else 23.


def _portals(enu):
    if not PORTALS.exists():
        # Reuse exactly the axes used to build the road surface. This only
        # prepares source JSON and never modifies the district road GLB.
        import build_xiaoshan_airport_roads as roads
        if not (roads.WORK/'source.json').is_file():
            roads.extract()
        roads.make_portals(roads.read(roads.WORK/'source.json')['ways'],enu)
    cfg=json.loads(PORTALS.read_bytes())
    out=[]
    for row in cfg['portals']:
        line=sh.LineString(project(enu,row['coordinates']))
        half=row.get('portalWidthM',cfg['portalWidthM'])*.5
        inner=line.buffer(half,cap_style='flat',join_style='mitre')
        outer=inner.buffer(.7,join_style='mitre')
        out.append((line,row,inner,outer))
    return out


def terrain_patch(lod,source,target,airfield,water,portals,shore):
    """Split only intersecting TIN faces, keeping the original remote vertices."""
    sampled=TerrainSampler(source,lod)
    path=f'terrain/terrain-{lod}.glb'
    original=colors(source/path)
    platform=airfield
    # Flatten only the actual paved/graded area. The narrow apron of
    # transition faces connects to the original slopes on the landside.
    transition=platform.buffer(30.,quad_segs=1).simplify(7.)
    transition=transition.difference(shore.buffer(1.,quad_segs=1).simplify(.35))
    footprint=sh.union_all([transition]+[p[3] for p in portals])
    keep=np.ones(len(sampled.idx),bool)
    keep[sampled.tree.query(footprint,predicate='intersects')]=False
    selected=sampled.polygons[~keep]
    for g in [platform,transition]+[g for _,_,inner,outer in portals for g in (inner,outer)]:
        cut=sh.intersects(selected,g)&~sh.within(selected,g)
        if not np.any(cut):
            continue
        inside=sh.intersection(selected[cut],g)
        outside=sh.difference(selected[cut],g)
        selected=np.concatenate((selected[~cut],inside[sh.area(inside)>.001],outside[sh.area(outside)>.001]))
    points,indices=_mesh(selected)
    xz=points.astype(float)
    geoms=sh.points(xz)
    known,bary=sampled.coordinates(xz)
    height=(bary*sampled.p[:,1][known]).sum(axis=1)
    color=np.einsum('ij,ijk->ik',bary,original[known])
    # A vertex at the outer ring keeps the existing elevation. The transition
    # width is modelled, not a measured airport drainage section.
    dist=sh.distance(geoms,platform)
    weight=np.clip((22.-dist)/22.,0,1)
    weight[sh.dwithin(geoms,shore,1.7)]=0.
    height+=(ALT-.11-height)*weight
    color+=weight[:,None]*(np.array([.173,.228,.119])-color)
    for line,row,inner,outer in portals:
        ids=np.flatnonzero(sh.dwithin(geoms,inner,.002))
        if not len(ids): continue
        station=sh.line_locate_point(line,geoms[ids],normalized=True)
        height[ids]-=(1-station)*row['startDepthM']+station*row['endDepthM']
        color[ids]=[.14,.15,.16]
    # Collapse shared original boundary vertices so neighbouring triangles
    # use the exact same position and normal.
    old=sampled.idx[keep]
    all_idx=np.vstack([old,indices+len(sampled.p)])
    xyz=np.vstack([sampled.p,np.insert(points,1,height,axis=1)])
    col=np.vstack([original,color])
    unique,back=np.unique(all_idx.ravel(),return_inverse=True)
    _,u,rev=np.unique(xyz[unique][:,[0,2]],axis=0,return_index=True,return_inverse=True)
    p=xyz[unique[u]].copy()
    col=col[unique[u]].copy()
    idx=rev.ravel()[back.ravel()].reshape(-1,3).astype(np.uint32)
    tri=p[:,[0,2]].astype(float)[idx]
    cross=_cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    idx=idx[cross<0]
    wp,wi=water
    deficit=cover_depth(p,idx,wp,wi)
    p[:,1]-=np.where(deficit>1.e-5,deficit,0.)
    if np.any(cover_depth(p,idx,wp,wi,.07)>1.e-5):
        raise ValueError('Water clearance lost')
    normals=compute_vertex_normals(p,idx.ravel())
    a,b,c=p[idx].transpose(1,0,2)
    flip=np.einsum('ij,ikj->ik',np.cross(b-a,c-a),normals[idx])<=0
    normals[idx[flip]]=(0,1,0)
    mb=MeshBuilder('terrain_surface',metallic=.02,roughness=.92,use_vertex_color=True)
    mb.add_mesh(p,idx.ravel(),nor=normals,uv=p[:,[0,2]]/30.,col=col)
    stats=write_glb(target/path,[mb],scene_name='terrain-'+lod,compact_vertex_colors=True)
    stats['changedTriangleCount']=int(np.count_nonzero(~keep))
    stats['inputSHA256']=hashlib.sha256((source/path).read_bytes()).hexdigest()
    stats['sha256']=hashlib.sha256((target/path).read_bytes()).hexdigest()
    print(lod,len(sampled.p),len(p),stats['bytes'],'budget',
          int((1.5 if lod=='low' else 6)*1024**2), 'water corrections',sum(deficit>1.e-5),float(deficit.max()),flush=True)
    if stats['bytes']>(1.5 if lod=='low' else 6)*1024**2:
        raise ValueError(f'Terrain {lod} budget')
    return stats


def build(features,source=REGION,target=STAGE):
    enu=datum()
    runways=runways_from_osm(features,enu)
    water=mesh(REGION/'water/water.glb')
    wp,wi=water
    wet=sh.polygons(wp[:,[0,2]].astype(float)[wi])
    near=sh.transform(sh.box(*BOUNDS),lambda xy:project(enu,xy))
    shore=sh.union_all(wet[sh.intersects(wet,near)],grid_size=.001)
    masks,rows=airfield_plan(features,enu,runways,taxi_width,exclude=shore.buffer(5.))
    pavement=sh.union_all([masks[k] for k in ('runway','shoulder','taxiway','apron')])
    print('Pavement',pavement.area,'water overlap',pavement.intersection(shore).area,flush=True)
    portals=_portals(enu)
    all_surfaces=sh.union(pavement,masks['grass'],grid_size=.01)
    reserve=sh.union_all([outer.buffer(3.) for _,_,_,outer in portals])
    platform=(all_surfaces.buffer(23.,quad_segs=1).simplify(7.)
              .difference(shore.buffer(4.,quad_segs=1).simplify(1.))
              .difference(reserve))
    print('Control area',round(platform.area),len(sh.get_coordinates(platform)),flush=True)
    print('Uncovered pavement',pavement.difference(platform).area,'uncovered grass',
          masks['grass'].difference(platform).area,flush=True)
    terrain={lod:terrain_patch(lod,source,target,platform,water,portals,shore) for lod in ('low','mid')}
    if pavement.intersection(shore).area>.01 or pavement.difference(platform).area>.01:
        raise ValueError('Check changed airport outline for water or missing support')
    # Replication date is read from the actual PBF header, not the file mtime.
    import osmium
    with osmium.io.Reader(str(PBF)) as reader:
        timestamp=reader.header().get('osmosis_replication_timestamp')
    doc=compile_surfaces(features,enu,runways,lambda xz:ALT,target/'airfield',
        plan=(masks,rows),lighting=True,textured=True,
        provenance={
            'sourceUrl':SOURCE,'sourceSHA256':hashlib.sha256(PBF.read_bytes()).hexdigest(),
            'sourceTimestamp':timestamp,'sourceBounds':BOUNDS,
            'fieldReferences':[OPERATOR,CODES,ARCHIVE,ZDATUM,LIGHTS],
            'evidence':[
                'Operational pavement uses the two OSM axes and lengths, with designators confirmed by the airport. The northern width 60 m is from OSM and the airport chart. The capacity web page repeats the taxiway width breakdown on the north runway row.',
                'The 2017 historical chart supplies dimensions and threshold elevations only. Newer terminal, apron and taxiway geometry comes from OSM, including the western connectors. Disused ways are excluded from the rendered network.',
                'The official Phase IV feasibility notice and long-term four-runway plan are distinct. No proposed runway geometry is rendered.',
                'Runway numbers, edge lines and threshold bars are modelled from MH 5001 conventions. Approximate steady white lights and decorative concrete joints are visual effects, without surveyed lighting positions or approach signalling.'
            ]},
        future=[{'name':'第三跑道（南二跑道）','status':'planned','lengthM':3400,
                 'sourceUrls':[PHASE4,MASTER],'rendered':False,
                 'notes':'Phase IV feasibility proposal south of the existing runway. No commissioned pavement or verified endpoints assumed.'}],
        metadata={'airport':{'name':'杭州萧山国际机场','icao':'ZSHC','iata':'HGH'},
                  'terrain':terrain,'waterSHA256':hashlib.sha256((REGION/'water/water.glb').read_bytes()).hexdigest(),
                  'grade':{'referenceM':ALT,'datum':'Yellow Sea elevation per published airport reference',
                           'sources':[ARCHIVE,OPERATOR,ZDATUM],
                           'method':'The four published threshold elevations are 6.7 m. The interior grade is a local approximation at the same elevation. The underlying mesh is 0.11 m lower. Retain adjacent original TIN heights via a transition up to 22 m outside the buffered flight surfaces. No verified vertical transformation to the Terrarium grid. No survey of local crossfalls.',
                           'airportSurfaceAreaM2':round(pavement.area,3),'adjustmentMaskAreaM2':round(platform.area,3),
                           'portalSourceSHA256':hashlib.sha256(PORTALS.read_bytes()).hexdigest(),
                           'portalWays':[{'osmId':'way/'+str(r['way']),'depthM':[r['startDepthM'],r['endDepthM']],
                                         'estimatedWidthM':r['portalWidthM']} for _,r,_,_ in portals],
                           'portalNote':'Road layer supplies mapped approach axes and estimated cut depths. The covered sections of tunnels are left intact.'}})
    return doc


def check(target,source,features):
    """Check projected coverage, clearances, runway grades and tunnel mouths."""
    doc=json.loads((target/'airfield/network.json').read_bytes())
    air=target/'airfield/airfield.glb'
    assert hashlib.sha256(air.read_bytes()).hexdigest()==doc['asset']['sha256']
    data=air.read_bytes()
    start=20+struct.unpack_from('<I',data,12)[0]
    gltf=json.loads(data[20:start])
    def data_array(i,cols):
        acc=gltf['accessors'][i]
        view=gltf['bufferViews'][acc['bufferView']]
        return np.frombuffer(data,dtype={5126:'<f4',5125:'<u4'}[acc['componentType']],
                             count=acc['count']*cols,offset=start+8+view['byteOffset']).reshape(-1,cols)
    air_layers=[]
    for prim in gltf['meshes'][0]['primitives']:
        p=data_array(prim['attributes']['POSITION'],3)
        ids=data_array(prim['indices'],1).reshape(-1,3)
        assert np.isfinite(p).all()
        tri=p[:,[0,2]].astype(float)[ids]
        if not np.all(_cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])<0):
            raise ValueError('Folded or degenerate pavement')
        air_layers.append((p,ids))
    enu=datum()
    checks={}
    wp,wi=mesh(REGION/'water/water.glb')
    points=[project(enu,sh.get_coordinates(shape(f['geometry']))) for f in features
            if f['properties'].get('aeroway') in ('taxiway','runway','apron','parking_position')]
    for r in doc['runways']:
        p,d,z=_run(r,enu)
        points.append(p+np.arange(0,r['lengthM'],5)[:,None]*d)
    points=np.vstack(points)
    for lod in ('low','mid'):
        s=TerrainSampler(target,lod)
        initial=TerrainSampler(source,lod)
        h=s(points)
        assert np.max(abs(h-(ALT-.11)))<.002
        assert not np.any(cover_depth(s.p,s.idx,wp,wi,.07)>1.e-5)
        for p,i in air_layers:
            assert not np.any(cover_depth(s.p,s.idx,p,i,.045)>1.e-5)
        errors=[]
        for line,row,inner,outer in _portals(enu):
            t=np.linspace(.001,.999,32)
            pts=sh.get_coordinates(sh.line_interpolate_point(line,t,normalized=True))
            expected=(1-t)*row['startDepthM']+t*row['endDepthM']
            errors.extend(abs(initial(pts)-s(pts)-expected))
        assert max(errors,default=0.)<.08
        checks[lod]=dict(groundSamples=len(h),groundRangeM=[float(h.min()),float(h.max())],
                         waterClearanceTestM=.07,airfieldClearanceTestM=.045,
                         portalSamples=len(errors),maxPortalDepthErrorM=float(max(errors,default=0.)))
    (RAW/'check.json').write_text(json.dumps(checks,indent=2)+'\n')
    print(json.dumps(checks,indent=2))


def publish(target,doc):
    path=REGION/'manifest.json'
    for lod in ('low','mid'):
        prev=hashlib.sha256((REGION/f'terrain/terrain-{lod}.glb').read_bytes()).hexdigest()
        if prev not in (doc['terrain'][lod]['inputSHA256'],doc['terrain'][lod]['sha256']):
            raise ValueError(f'{lod} terrain changed since grading')
    for rel in ('airfield/airfield.glb','airfield/network.json',
                'terrain/terrain-low.glb','terrain/terrain-mid.glb'):
        output=REGION/rel
        output.parent.mkdir(exist_ok=True)
        tmp=output.with_suffix('.airfield-new')
        shutil.copyfile(target/rel,tmp)
        tmp.replace(output)
    current=path.read_bytes()
    m=json.loads(current)
    m['layers'].update(airfield='airfield/airfield.glb',airfieldNetwork='airfield/network.json')
    for field in ('triangles','bytes'):
        for lod in ('low','mid'):
            m['stats'][field]['terrain'+lod.title()]=doc['terrain'][lod][field]
        m['stats'][field]['airfield']=doc['asset'][field]
    name='OpenStreetMap contributors (HGH airfield)'
    m['attribution']=[v for v in m['attribution'] if v['name']!=name]
    m['attribution'].append(dict(name=name,license='ODbL-1.0',url='https://www.openstreetmap.org/copyright',
        notes='Two existing runway axes, taxiways, parking guides, apron outlines and road approaches. See airfield/network.json for grading assumptions, the 6.7 m local airport reference, sources and plans.'))
    m['buildId']='airfield-'+hashlib.sha256((REGION/'airfield/network.json').read_bytes()).hexdigest()[:12]
    tmp=path.with_suffix('.airfield-new')
    tmp.write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n')
    if current!=path.read_bytes():
        raise ValueError('Concurrent change to manifest, retry')
    tmp.replace(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true',help='Apply after validation instead of staging only')
    parser.add_argument('--source',type=Path,help='District with the ungraded terrain GLBs')
    args=parser.parse_args()
    RAW.mkdir(parents=True,exist_ok=True)
    source=args.source or RAW/'baseline'
    if args.source is None and not (source/'terrain/terrain-mid.glb').is_file():
        if (REGION/'airfield/network.json').exists():
            from rebuild_district_water import repair_region
            repair_region('hangzhou','xiaoshan',out=RAW/'original')
            base=RAW/'original/hangzhou/xiaoshan'
        else:
            base=REGION
        (source/'terrain').mkdir(parents=True,exist_ok=True)
        for lod in ('low','mid'):
            rel=f'terrain/terrain-{lod}.glb'
            shutil.copyfile(base/rel,source/rel)
    features=extract_airfield(PBF,BOUNDS)
    doc=build(features,source)
    check(STAGE,source,features)
    if args.publish:
        publish(STAGE,doc)
    print(doc['asset'])


if __name__=='__main__':
    main()
