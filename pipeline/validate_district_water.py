#!/usr/bin/env python3
"""Read back district GLBs. Check water clearance in both LODs, duplicate
triangle surfaces, stage ranges and the actual ship vertices in ENU metres."""
import argparse
import json
from pathlib import Path
import struct
import numpy as np
import shapely as sh

from district_hydrology import _bary, _cross, cover_depth, perimeter


def mesh(path):
    data=path.read_bytes()
    size=struct.unpack_from("<I",data,12)[0]
    doc=json.loads(data[20:20+size])
    buf=memoryview(data)[28+size:]
    def read(index):
        a=doc["accessors"][index]
        v=doc["bufferViews"][a["bufferView"]]
        cols={"SCALAR":1,"VEC3":3}[a["type"]]
        dtype={5126:np.float32,5125:np.uint32,5123:np.uint16}[a["componentType"]]
        return np.frombuffer(buf,dtype,a["count"]*cols,
                             v.get("byteOffset",0)+a.get("byteOffset",0)).reshape(-1,cols)
    pieces=doc["meshes"][0]["primitives"]
    assert len(pieces)==1,path
    prim=pieces[0]
    pos=read(prim["attributes"]["POSITION"])
    idx=read(prim["indices"]).reshape(-1,3)
    assert np.isfinite(pos).all() and np.isfinite(read(prim["attributes"]["NORMAL"])).all(),path
    return pos,idx


def inspect_region(region):
    cfg=json.loads((region/"manifest.json").read_bytes())
    w,wi=mesh(region/cfg["layers"]["water"])
    tri=w[:,[0,2]].astype(float)[wi]
    signed=-_cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])*.5
    assert np.all(signed>0),f"{region} folded water faces"
    area=signed.sum()
    if "waterModel" in cfg:
        assert abs(area-cfg["waterModel"]["surfaceAreaM2"])<max(1,area*.0001),f"{region} water area"
    waters=sh.polygons(tri)
    # A pair of distinct triangles may share a point or an edge, never a
    # positive area. Test the rare edges invalid under GEOS coverage rules.
    overlap=0.
    if not sh.coverage_is_valid(waters):
        invalid=~sh.is_empty(sh.coverage_invalid_edges(waters))
        check=waters[invalid]
        a,b=sh.STRtree(check).query(check,predicate="intersects")
        sel=a<b
        overlap=float(sh.area(sh.intersection(check[a[sel]],check[b[sel]])).sum())
        assert overlap<max(.1,area*1.e-8),f"{region} duplicate water {overlap} m2"
    for lod in ["low","mid"]:
        p,i=mesh(region/cfg["layers"]["terrain"][lod])
        assert np.all(p[:,0].min()<=w[:,0]) and np.all(p[:,0].max()>=w[:,0]),region
        assert np.all(p[:,2].min()<=w[:,2]) and np.all(p[:,2].max()>=w[:,2]),region
        assert not np.any(cover_depth(p,i,w,wi,.07)>1e-5),f"{region} {lod} terrain penetration"
    ambient=json.loads((region/cfg["layers"]["ambientPaths"]).read_bytes())
    path=np.asarray(ambient.get("riverPath") or [])
    error=0.
    clearance=None
    if len(path):
        xz=path[:,[0,2]]
        k,j=sh.STRtree(waters).query(sh.points(xz),predicate="intersects")
        assert len(np.unique(k))==len(path),f"{region} route on land"
        levels=np.sum(_bary(xz[k],tri[j])*w[:,1][wi[j]],axis=1)
        error=float(abs(levels-path[k,1]).max())
        assert error<.0002,f"{region} invalid ship elevations"
        # Test the whole polyline against open mesh edges, including the
        # spans between sampled points. Radius erosion is polygonal and the
        # nominal 52 m buffer can differ at corners and rounded positions.
        shore=sh.multilinestrings(w[:,[0,2]].astype(float)[perimeter(wi)])
        clearance=float(shore.distance(sh.LineString(xz)))
        assert clearance>float(ambient.get("maxShipOffsetM",0)),f"{region} route hits a bank"
    return dict(id=cfg["id"],triangles=len(wi),areaM2=round(area,2),overlapM2=overlap,
                          minM=float(w[:,1].min()),maxM=float(w[:,1].max()),
                          shipPoints=len(path),maxStageErrorM=error,shipRouteBankClearanceM=clearance)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("regions",nargs="+",type=Path)
    for region in parser.parse_args().regions:
        print(json.dumps(inspect_region(region)))
