#!/usr/bin/env python3
"""Read GLBs from disk and emit a machine-readable offline water/ground audit.

    python3 pipeline/audit_water_surfaces.py --output raw-sources/water/junctions.json

Requires Shapely >= 2.1. Does not modify city assets. The district TIN and
shared clipped-bank pipelines use different tests, both covering both LODs.
This measures the exported geometry, not viewer behaviour, hydraulic accuracy,
surveyed depth or agreement between overlapping districts rendered together.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh

from gltf_util import REPO_ROOT
from validate_district_water import inspect_region, mesh, _cross


def signature(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shared_surface(base, layers, result):
    """Verify exact underbed correspondence and area shared with the dry mesh."""
    terrain = {lod: mesh(base / name) for lod, name in layers["terrain"].items() if lod in ("low","mid")}
    assert set(terrain) == {"low", "mid"}
    if not layers.get("water"):
        result.update(status="dry", triangles=0)
        return
    water, wi = mesh(base / layers["water"])
    tri = water[:,[0,2]].astype(float)[wi]
    areas = -_cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])*.5
    assert np.all(areas > 0), "folded water triangle"
    wet = sh.polygons(tri)
    result.update(triangles=len(wi), areaM2=round(areas.sum(), 4), minM=float(water[:,1].min()),
                  maxM=float(water[:,1].max()), lods={})
    # Triangle boundaries can lie on a clipped grid line. Ignore pure point
    # and edge contacts, which have no projected area or depth conflict.
    if sh.coverage_is_valid(wet):
        water_overlap = 0.
    else:
        a,b=sh.STRtree(wet).query(wet,predicate="intersects")
        sel=a<b
        water_overlap = float(sh.area(sh.intersection(wet[a[sel]],wet[b[sel]])).sum())
    result["overlapM2"] = water_overlap
    assert water_overlap < max(.01, areas.sum()*1e-8), "duplicate water"
    # Bound the total allowable area by a 0.5 mm strip at the shore.
    tolerance = max(.001, sh.length(sh.union_all(wet)) * .0005)
    result["dryIntersectionToleranceM2"] = round(tolerance,6)
    for lod, (pos, idx) in terrain.items():
        offset = len(pos) - len(water)
        assert np.array_equal(idx[-len(wi):], wi + offset), f"unmatched {lod} bed indices"
        diff = water - pos[offset:]
        assert not np.any(diff[:,[0,2]]), f"unmatched {lod} bed positions"
        depth = diff[:,1]
        assert np.max(abs(depth-2)) < .0002, f"{lod} unsupported bed"
        # Exclude the coextensive bed and vertical skirts from the dry mesh.
        dry_tri = pos[:,[0,2]].astype(float)[idx[:-len(wi)]]
        keep = np.abs(_cross(dry_tri[:,1]-dry_tri[:,0],dry_tri[:,2]-dry_tri[:,0])) > 1e-8
        dry = sh.polygons(dry_tri[keep])
        a,b=sh.STRtree(dry).query(wet,predicate="intersects")
        overlap = float(sh.area(sh.intersection(wet[a],dry[b])).sum())
        result["lods"][lod] = dict(minBedClearanceM=float(depth.min()),maxBedClearanceM=float(depth.max()),
                                    dryIntersectionM2=round(overlap,6))
        assert overlap < tolerance, f"{lod} water covered by land"
    # Clipping vertices are stored in float32 metres, so a dry grid line
    # crossing a water triangle edge can differ by a fraction of a millimetre.
    result["status"] = "passed"


def check(item):
    key, root, layers, shared = item
    result = dict(id=key, method="clippedBank" if shared else "districtTIN")
    try:
        result["sha256"] = {lod:signature(root/layers["terrain"][lod]) for lod in ("low","mid")}
        if layers.get("water"):
            result["sha256"]["water"] = signature(root/layers["water"])
        if shared or not layers.get("water"):
            shared_surface(root,layers,result)
        else:
            result.update(inspect_region(root))
            result.update(status="passed", minimumClearanceTestM={"low":.07,"mid":.07})
    except Exception as exc:
        result.update(status="failed", reason=f"{type(exc).__name__}: {exc}")
    return result


def entries(shared_only):
    for directory in sorted(d for c in ("asia","north-america","oceania")
                            for d in (REPO_ROOT/c).glob("*/*/*") if d.is_dir()):
        metro = directory / "metro.json"
        if metro.is_file():
            for tile in json.loads(metro.read_bytes())["contextTiles"]:
                key = str((directory / tile["layers"]["terrain"]["low"]).parent.parent.relative_to(REPO_ROOT))
                yield key,directory,tile["layers"],True
        for f in sorted(directory.glob("*/manifest.json")):
            manifest=json.loads(f.read_bytes())
            if metro.is_file() or ("waterModel" in manifest and not shared_only):
                yield manifest["id"],f.parent,manifest["layers"],metro.is_file()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=3)
    parser.add_argument("--shared-only",action="store_true")
    args=parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(check,entries(args.shared_only)))
    assert rows and len(set(r["id"] for r in rows))==len(rows)
    totals = {m:{s:sum(r["method"]==m and r["status"]==s for r in rows) for s in ("passed","dry","failed")}
              for m in ("districtTIN","clippedBank")}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(dict(schema="theworld.water-junction-audit/v1",
        scope="Offline, each exported mesh in isolation. No browser checks or survey accuracy inferred.",
        totals=totals,regions=rows),ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(totals)
    if any(r["status"]=="failed" for r in rows):
        raise SystemExit("One or more water checks failed")


if __name__ == "__main__":
    main()
