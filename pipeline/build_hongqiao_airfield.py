#!/usr/bin/env python3
"""Shanghai Hongqiao's public geographic airfield geometry and consistent ground grade.

The grade is a fit to Copernicus-derived terrain, not a certified airport survey.
It is shared with the city terrain compiler to prevent pavement/terrain overlap.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

from build_region import LocalENU, RasterGrid
from airport_surfaces import extract_airfield, airfield_plan

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'raw-sources/shanghai/hongqiao-airport'
REGION = ROOT / 'asia/china/shanghai/shanghai/hongqiao-airport'
PBF = ROOT / 'raw-sources/pudong/osm/shanghai.osm.pbf'
BOUNDS = [121.3125,31.174,121.349,31.221]
ORIGIN = [121.33075,31.1975,0]
ENU = LocalENU(*ORIGIN)
PBF_URL = 'https://download.geofabrik.de/asia/china/shanghai/shanghai-261230.osm.pbf'
WIDTH_SOURCE = 'https://swj.sh.gov.cn/cmsres/d8/d83e36c4582b43aca51787b1f3575e20/d3594c1f09ded41cf8fa477d20fbe8ca.pdf#page=4'
LENGTH_SOURCE = 'https://static.sse.com.cn/bond/bridge2/disclosure/announcement/c/202509/bf16f4_20250911_FJL4.pdf#page=59'
THRESHOLD_SOURCE = 'https://www.guanyazhuo.cn/index.php/announcement-detail/view?id=23808'
GRADE = RAW/'raster/airfield-grade.json'
SOURCE = RAW/'raster/ground.json'
REFINED = RAW/'raster/ground-airfield.json'
FEATURES = RAW/'airfield-sources.geojson'
STAGING = RAW/'transport-output/airfield'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path,data,pretty=False):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2 if pretty else None,
                               separators=None if pretty else (',',':'))+'\n',encoding='utf-8')


def file_sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as src:
        for block in iter(lambda:src.read(2**20),b''):
            h.update(block)
    return h.hexdigest()


def project(xy):
    return (np.asarray(xy)-[ENU.lon0,ENU.lat0])*[ENU.m_per_lon,-ENU.m_per_lat]


def unproject(xz):
    return np.asarray(xz)/[ENU.m_per_lon,-ENU.m_per_lat]+[ENU.lon0,ENU.lat0]


def facts(features):
    by_id={f['id']:f for f in features}
    configs=[
        ('18L/36R','way/16714125',3400.,45.,6.3,100.),
        ('18R/36L','way/1477848219',3300.,60.,0.,300.),
    ]
    rows=[]
    for name,uid,length,width,shoulder,threshold in configs:
        feature=by_id[uid]
        coords=feature['geometry']['coordinates']
        if feature['properties'].get('ref')!=name:
            raise ValueError(f'{uid}: runway reference changed')
        a,b=coords[0],coords[-1]
        north,south=sorted([a,b],key=lambda c:c[1],reverse=True)
        mapped_length=float(np.linalg.norm(project(south)-project(north)))
        rows.append(dict(ref=name,status='operational',lengthM=length,widthM=width,
                         shoulderM=shoulder,endpoints=[north,south],
                         thresholdOffsetM=threshold,
                         sourceUrls=[WIDTH_SOURCE,LENGTH_SOURCE,THRESHOLD_SOURCE,'https://www.openstreetmap.org/'+uid],
                         osmIds=[uid],osmPavementLengthM=round(mapped_length,2),
                         widthEvidence='Shanghai water authority airport drainage report; widths include no shoulders',
                         shoulderEvidence=('OSM mapped paved width 57.6m minus documented 45m, centered estimate' if shoulder else 'No independent extra-width geometry identified'),
                         thresholdEvidence='Public 2021 light-system design procurement. Historical values used for schematic visual markings; not operational data.'))
    return rows


def taxi_width(tags):
    return 18. if (tags.get('aeroway')=='taxilane' or tags.get('taxilane')=='yes') else 23.


def terminal_mask(features):
    areas=[]
    for f in features:
        if f['properties'].get('aeroway') not in ('terminal','hangar'):
            continue
        g=shape(f['geometry'])
        if g.geom_type in ('Polygon','MultiPolygon'):
            areas.append(sh.transform(g,project))
    return sh.union_all(areas,grid_size=.01)


def prepare(pbf=PBF):
    features=extract_airfield(pbf,BOUNDS)
    save(FEATURES,dict(type='FeatureCollection',features=features))
    runways=facts(features)
    masks,rows=airfield_plan(features,ENU,runways,taxiway_width=taxi_width,exclude=terminal_mask(features))
    pavement=sh.union_all([masks[k] for k in ('runway','shoulder','taxiway','apron')],grid_size=.05)
    # Sample the actual paved runway axes rather than terminal roofs or drains.
    ground=RasterGrid(load(SOURCE))
    xy=np.vstack([np.linspace(project(r['endpoints'][0]),project(r['endpoints'][1]),100) for r in runways])
    lonlat=unproject(xy)
    observed=np.array([ground.sample(*c,default=np.nan) for c in lonlat])
    matrix=np.column_stack([np.ones(len(xy)),xy])
    valid=np.isfinite(observed)
    if np.count_nonzero(valid)<100:
        raise ValueError('Too few ground observations for the two mapped runway axes')
    fit=np.linalg.lstsq(matrix[valid],observed[valid],rcond=None)[0]
    for _ in range(3):
        residual=observed-matrix@fit
        med=float(np.median(residual[valid]))
        sigma=max(.06,1.4826*float(np.median(np.abs(residual[valid]-med))))
        accepted=valid & (np.abs(residual-med)<2.5*sigma)
        fit=np.linalg.lstsq(matrix[accepted],observed[accepted],rcond=None)[0]
    fit[1:]=np.clip(fit[1:],-.002,.002)
    fit[0]=np.median((observed-matrix[:,1:]@fit[1:])[valid])
    resid=(matrix@fit-observed)[valid]
    # The inner buffer spans several 30m cells; low/mid TIN interpolation
    # should remain below pavement even where sampled long taxiways are narrow.
    mask=sh.transform(pavement.simplify(.20,preserve_topology=True),unproject)
    model=dict(schema='theworld.airfield-grade/v1',origin=dict(lon=ORIGIN[0],lat=ORIGIN[1],altM=0),
               bounds=BOUNDS,datum='EGM2008 orthometric, approximate Copernicus-derived bare-earth',
               plane=dict(yAtOriginM=float(fit[0]),slopeEast=float(fit[1]),slopeSouth=float(fit[2])),
               pavementMask=mapping(mask),coreBufferM=75.,blendWidthM=85.,
               groundSourceSHA256=file_sha(SOURCE),groundSource=load(SOURCE)['attribution'],
               sourceOSM=dict(url=PBF_URL,sha256=file_sha(pbf),license='ODbL-1.0'),
               observationStats=dict(count=int(valid.sum()),sourceMinM=float(np.min(observed[valid])),
                                     sourceMaxM=float(np.max(observed[valid])),fitRMSEM=float(np.sqrt(np.mean(resid**2))),
                                     pavedAreaM2=float(pavement.area)),
               limitations='Terrain-fit grade supports 3D simulation only. The older published aerodrome elevation 3m uses an unconfirmed local datum; no surveyed runway profile is asserted. Grass and surrounding terrain retain blended DEM values.',
               runways=runways)
    save(GRADE,model,pretty=False)
    apply_grade(SOURCE,REFINED,GRADE)
    print('Hongqiao grade:',model['plane'],model['observationStats'])
    return model


def evaluate_grade(model,xz):
    p=model['plane']
    return p['yAtOriginM']+np.asarray(xz)@np.array([p['slopeEast'],p['slopeSouth']])


def apply_grade(source,destination,grade_path=GRADE):
    model=load(grade_path);source_data=load(source);grid=RasterGrid(source_data)
    enu=LocalENU(model['origin']['lon'],model['origin']['lat'])
    w,s,e,n=grid.sample_bounds
    xs=w+(np.arange(grid.w)+.5)*(e-w)/grid.w
    ys=n-(np.arange(grid.h)+.5)*(n-s)/grid.h
    lon,lat=np.meshgrid(xs,ys)
    coords=np.column_stack([(lon.ravel()-enu.lon0)*enu.m_per_lon,-(lat.ravel()-enu.lat0)*enu.m_per_lat])
    def to_local(xy):
        return (xy-[enu.lon0,enu.lat0])*[enu.m_per_lon,-enu.m_per_lat]
    mask=sh.transform(shape(model['pavementMask']),to_local)
    near=mask.buffer(model['coreBufferM']+model['blendWidthM'])
    points=sh.points(coords)
    hit=sh.intersects(near,points)
    changed=np.asarray(grid.arr,dtype=float).ravel().copy()
    if np.any(hit):
        d=sh.distance(mask,points[hit])
        t=np.clip(1-(d-model['coreBufferM'])/model['blendWidthM'],0,1)
        weight=t*t*(3-2*t)
        changed[hit]=changed[hit]*(1-weight)+evaluate_grade(model,coords[hit])*weight
    source_data['values']=np.round(changed,4).tolist()
    source_data['stats']=dict(source_data.get('stats',{}),minM=float(changed.min()),maxM=float(changed.max()))
    source_data['airfieldGrade']={'sourceSHA256':file_sha(grade_path),'method':'Robust plane across mapped paved surfaces, 75m core with 85m smooth transition','affectedPixels':int(hit.sum())}
    save(destination,source_data)
    print(f'{destination}: {int(hit.sum())} affected terrain cells')


def compile_airfield(out=STAGING):
    from airport_surfaces import compile_surfaces
    model=load(GRADE)
    features=load(FEATURES)['features']
    ground_sha=file_sha(REFINED)
    grade=lambda xz:evaluate_grade(model,xz)+.10
    future=[dict(ref='Unfinished taxiway works (OSM)',status='under-construction',
                 osmIds=[f['id']],sourceUrls=['https://www.openstreetmap.org/'+f['id']],
                 geometry=f['geometry']) for f in features
            if f['properties'].get('aeroway')=='construction' and f['properties'].get('construction')=='taxiway']
    result=compile_surfaces(features,ENU,model['runways'],grade,Path(out),
                            taxiway_width=taxi_width,exclude=terminal_mask(features),
                            provenance={'sourceUrl':PBF_URL,'sourceSHA256':model['sourceOSM']['sha256'],
                                        'gradeSHA256':file_sha(GRADE),'refinedGroundSHA256':ground_sha,
                                        'gradeDatum':model['datum'],'pavementOffsetM':.10},
                            future=future,lighting=True,textured=True)
    result['photoReview']={
        'reviewDate':'2027-01-01',
        'scope':'Recent ground photographs confirm apron surface cues and the active airfield; not exact marking geometry or fixture positions.',
        'photoReferences':[
            dict(descriptionUrl='https://www.chinanews.com/tp/2025/08-06/10460435.shtml',
                 imageUrl='https://i2.chinanews.com.cn/simg/ypt/2025/250806/70f52ce4-8001-4240-bcb2-912917e5a96d_zsite.JPG',
                 captureDate='2025-08-06',dateEvidence='China News Service caption identifies the Hongqiao airport apron on 6 August 2025, photo by Yin Liqin.',
                 observation='Pale gray concrete apron with pavement joints, adjacent terminal and painted service-area boundaries.',viewHeightEvidence='Ground-level staff viewpoint; no exact camera height stated.',license='Copyright remains with photographer; visual reference only.'),
            dict(descriptionUrl='https://www.chinanews.com/tp/2025/08-06/10460435.shtml',
                 imageUrl='https://i2.chinanews.com.cn/simg/ypt/2025/250806/3a2a17e6-0400-461d-8c58-af20e2be3a0e_zsite.JPG',
                 captureDate='2025-08-06',dateEvidence='Dated China News Service caption explicitly identifies a China Eastern aircraft departing Hongqiao on 6 August 2025, photo by Yin Liqin.',
                 observation='Operational runway environment, terminal and open flat airport surroundings.',viewHeightEvidence='Telephoto ground-side framing, no AGL or surveyed viewpoint.',license='Copyright remains with photographer; visual reference only.')],
        'recentPhotoVerifiedFor':'Apron material family and active airport setting; geometry uses OSM and published factual runway dimensions, not photo measurement.'}
    save(Path(out)/'network.json',result)
    print('Airport surface export:',result['asset'])
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pbf',type=Path,default=PBF)
    parser.add_argument('--grade-only',action='store_true')
    parser.add_argument('--compile-only',action='store_true')
    parser.add_argument('--apply-grade',nargs=2,metavar=('INPUT','OUTPUT'))
    parser.add_argument('--out-dir',type=Path,default=STAGING)
    a=parser.parse_args()
    if a.apply_grade:
        apply_grade(*a.apply_grade);return
    if not a.compile_only:
        prepare(a.pbf)
    if not a.grade_only:
        compile_airfield(a.out_dir)

if __name__=='__main__':
    main()
