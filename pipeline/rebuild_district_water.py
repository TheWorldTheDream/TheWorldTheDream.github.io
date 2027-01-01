#!/usr/bin/env python3
"""Rebuild only source-backed legacy water, its terrain support and matching stats.

Example: python3 pipeline/rebuild_district_water.py hangzhou xiaoshan
A city argument without district arguments processes its available districts.
Dry-run outputs go to --out when requested. Update both terrain meshes, water,
related manifest fields and only riverPath/maxShipOffsetM in roads/ambient-paths.json.
Road geometry, other ambient paths, buildings, landmarks and catalogs are untouched.
The shared-ground city tile compilers have their own
datum, site grades and shoreline topology and must not use this command.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from build_region import LocalENU, RasterGrid, compute_bare_ground, compute_water_elevation_field
from district_hydrology import build_district
from district_terrain_sources import update_sources, verify_terrarium
from gltf_util import REPO_ROOT

LAYERS = (("terrainLow","terrain/terrain-low.glb",1.5),("terrainMid","terrain/terrain-mid.glb",6),
          ("water","water/water.glb",3))


def write_metadata(path, current, m, dem, enu, sources):
    # Earlier runs of the same pipeline did not record the default tolerances.
    model=m["waterModel"]
    w,s,e,n=dem.bounds
    area=(e-w)*(n-s)*enu.m_per_lon*enu.m_per_lat
    if "shorelineSimplificationM" not in model and model.get("surfaceAreaM2",0)>0:
        model.update(shorelineSimplificationM={"detailed":3. if area>300_000_000 else .75,
                                              "context":6.,"additional":0.},
                     contextMinimumAreaM2=150)
    update_sources(m,dem,sources)
    temp=path.with_suffix(".water-new")
    temp.write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n")
    if path.read_bytes()!=current:
        raise RuntimeError(f"Concurrent manifest change, retry {path}")
    temp.replace(path)


def repair_region(city, slug, out=None, sources_only=False):
    raw = REPO_ROOT / "raw-sources" / city / slug
    if not (raw.parent / "wide-context.npz").exists():
        raise ValueError(f"Not a legacy district with a registered city context: {raw}")
    region, = (REPO_ROOT/"asia/china").glob(f"*/{city}/{slug}")
    path = region/"manifest.json"
    manifest = json.loads(path.read_bytes())
    origin = manifest["origin"]
    enu = LocalENU(origin["lon"], origin["lat"], origin.get("altM",0.))
    dem = RasterGrid(json.loads((raw/"dem.json").read_bytes()))
    lc = RasterGrid(json.loads((raw/"landcover.json").read_bytes()))
    if dem.bounds != manifest["bounds"] or lc.bounds != dem.bounds:
        raise ValueError(f"Mismatched source extent for {city}/{slug}")
    if sources_only:
        verified=verify_terrarium(dem,lc,city)
        current=path.read_bytes()
        m=json.loads(current)
        assert m["bounds"]==dem.bounds and m["origin"]==origin
        write_metadata(path,current,m,dem,enu,raw.parent)
        print(json.dumps(dict(id=m["id"],**verified)),flush=True)
        return
    with zipfile.ZipFile(raw/"osm.zip") as archive:
        local = [feature for name in archive.namelist()
                 if name.endswith(("/water.geojson","/channel.geojson"))
                 for feature in json.loads(archive.read(name))["features"]]
    cfg = json.loads((raw/"region-config.json").read_bytes())
    stage = compute_water_elevation_field(dem,lc)
    ground = compute_bare_ground(dem,lc,stage)
    print(f"Building {city}/{slug}",flush=True)
    with tempfile.TemporaryDirectory(dir=raw) as tmp:
        target = Path(tmp) if out is None else Path(out)/city/slug
        stats = build_district(target,local,dem,ground,lc,enu,stage,raw.parent,
                               configured=cfg.get("riverCruise",[]))
        active = [(key,name,mb) for key,name,mb in LAYERS if (target/name).is_file()]
        for (key,name,mb), info in zip(LAYERS,stats):
            if key=="water" and not info["bytes"]:
                continue
            size = (target/name).stat().st_size
            if not 0 < size == info["bytes"] <= mb*1024**2:
                raise ValueError(f"{key} over budget at {size} bytes")
        if out is not None:
            (target/"stats.json").write_text(json.dumps(stats,ensure_ascii=False,indent=2)+"\n")
            return
        # Re-read at publication time so independent architectural changes stay intact.
        digest = hashlib.sha256()
        for _, name, _ in active:
            digest.update((target/name).read_bytes())
        ambient=region/manifest["layers"]["ambientPaths"]
        route=stats[2]["riverPath"]
        digest.update(json.dumps(route).encode())
        last=ambient.read_bytes()
        data=json.loads(last)
        data["riverPath"]=route
        data["maxShipOffsetM"]=5
        temp=ambient.with_suffix(".water-new")
        temp.write_text(json.dumps(data,separators=(",",":"),ensure_ascii=False))
        if last!=ambient.read_bytes():
            raise RuntimeError(f"Concurrent road update, retry {ambient}")
        temp.replace(ambient)
        for _, name, _ in active:
            destination = region/name
            destination.parent.mkdir(exist_ok=True)
            stage_path = destination.with_suffix(".water-new")
            shutil.copyfile(target/name,stage_path)
            stage_path.replace(destination)
        current = path.read_bytes()
        m = json.loads(current)
        if m["bounds"] != dem.bounds or m["origin"] != origin:
            raise RuntimeError(f"Region coordinates changed during build: {path}")
        for (key, _, _), info in zip(LAYERS,stats):
            for field in ("bytes","triangles"):
                m["stats"][field][key] = info[field]
        m["waterModel"] = stats[2]["waterModel"]
        if stats[2]["bytes"]:
            m["layers"]["water"]="water/water.glb"
        else:
            m["layers"].pop("water",None)
        m["buildId"] = "hydro-" + digest.hexdigest()[:12]
        write_metadata(path,current,m,dem,enu,raw.parent)
        print(f"  {m['buildId']}, {stats[0]['triangles']:,}/{stats[1]['triangles']:,} terrain triangles")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("city")
    parser.add_argument("districts",nargs="*")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--out",type=Path,help="Stage files here instead of updating the region")
    mode.add_argument("--sources-only",action="store_true",
                      help="Verify DEM tiles, update terrain source metadata only and print JSON lines")
    args=parser.parse_args()
    city=args.city
    for district in args.districts or [f.parent.name for f in sorted((REPO_ROOT/"raw-sources"/city).glob("*/osm.zip"))]:
        repair_region(city,district,args.out,args.sources_only)
