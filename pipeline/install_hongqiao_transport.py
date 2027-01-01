#!/usr/bin/env python3
"""Install the independently compiled Hongqiao transport overlays after build_region."""
import argparse
from pathlib import Path
import shutil

import shapely as sh
from shapely.geometry import shape

from build_hongqiao_airfield import REGION,RAW,load,save,file_sha,unproject
from build_hongqiao_roads import external_material_paths


def install(region=REGION,stage=RAW/'transport-output'):
    region=Path(region);stage=Path(stage)
    manifest=load(region/'manifest.json')
    network=load(stage/'roads/network.json')
    aviation=load(stage/'airfield/network.json')
    # The staged road mesh is already addressed to its final region path.
    # Validate before copying so an invalid staged package cannot replace a good file.
    list(external_material_paths(stage/'roads/roads.glb',region/'roads'))
    previous=load(region/'roads/ambient-paths.json')
    ambient=load(stage/'roads/ambient-paths.json')
    airport=next(shape(f['geometry']) for f in load(RAW/'airfield-sources.geojson')['features']
                 if f['id']=='relation/21913346')
    # Background trees and water paths remain independently owned by the
    # district terrain compiler. Never plant generic boulevard trees airside.
    trees=[]
    for tree in previous.get('trees',[]):
        if isinstance(tree,list) and len(tree)>=3:
            ll=unproject([tree[0],tree[2]])
            if not airport.covers(sh.Point(*ll)):trees.append(tree)
    ambient['trees']=trees
    ambient['riverPath']=previous.get('riverPath',[])
    if 'maxShipOffsetM' in previous:
        ambient['maxShipOffsetM']=previous['maxShipOffsetM']
    for folder,files in [('roads',['roads.glb','network.json','road-audit.json','boundary-minimums.json']),
                         ('airfield',['airfield.glb','network.json'])]:
        (region/folder).mkdir(exist_ok=True,parents=True)
        for name in files:
            shutil.copyfile(stage/folder/name,region/folder/name)
    list(external_material_paths(region/'roads/roads.glb',region/'roads'))
    grade_src=RAW/'raster/airfield-grade.json'
    shutil.copyfile(grade_src,region/'airfield/grade.json')
    save(region/'roads/ambient-paths.json',ambient)
    manifest['layers'].update(roads='roads/roads.glb',ambientPaths='roads/ambient-paths.json',
        roadNetwork='roads/network.json',airfield='airfield/airfield.glb',airfieldNetwork='airfield/network.json')
    for key,asset in [('roads',network['asset']),('airfield',aviation['asset'])]:
        manifest['stats']['bytes'][key]=asset['bytes']
        manifest['stats']['triangles'][key]=asset['triangles']
    manifest['airportInfrastructure']={
        'roadNetwork':dict(path='roads/network.json',sha256=file_sha(region/'roads/network.json'),
                           assetSHA256=network['asset']['sha256'],
                           sourceWays=network['stats']['sourceWays'],nodes=network['stats']['nodes'],
                           directedGraphEdges=network['stats']['edges'],ambientRoads=len(ambient['roads']),
                           verifiedRoutes=len(network.get('verifiedRoutes',[]))),
        'airfieldNetwork':dict(path='airfield/network.json',sha256=file_sha(region/'airfield/network.json'),
                               operationalRunways=sum(r['status']=='operational' for r in aviation['runways']),
                               taxiways=len(aviation['taxiways']),aprons=len(aviation['aprons']),
                               parkingPositionFeatures=len(aviation['parkingPositions'])),
        'groundGrade':dict(path='airfield/grade.json',sha256=file_sha(region/'airfield/grade.json'),
                           source='Copernicus GLO-30 derived terrain, robust local plane; EGM2008 approximation')}
    save(region/'manifest.json',manifest,pretty=True)
    print('Installed Hongqiao road network, airfield and exact asset statistics.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--region-dir',type=Path,default=REGION)
    parser.add_argument('--stage-dir',type=Path,default=RAW/'transport-output')
    a=parser.parse_args()
    install(a.region_dir,a.stage_dir)


if __name__=='__main__':
    main()
