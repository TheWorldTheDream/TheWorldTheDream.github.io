#!/usr/bin/env python3
"""Recover unclipped water, islands and open channels from each city PBF.

Used for districts first built before vector context was archived. The
per-district ZIP layers remain unmodified. These GeoJSONs stay in raw-sources.
"""
from pathlib import Path
import argparse
import hashlib
import json

import numpy as np
import osmium
import shapely as sh
from shapely.geometry import mapping

from city_builder_common import _build_sea_polygons, REPO_ROOT

PBF={"guangzhou":"guangdong","shenzhen":"guangdong","zhuhai":"guangdong",
     "xian":"shaanxi","suzhou":"jiangsu","hong-kong":"hong-kong","macau":"macau"}
KEEP={"osm_type","osm_id","name","name:zh","natural","water","waterway","landuse",
      "width","covered","tunnel","intermittent","seasonal","route"}


def extract(city, source=None):
    folder=REPO_ROOT/"raw-sources"/city
    source=Path(source) if source else folder.parent/"pbf-cache"/(PBF[city]+".osm.pbf")
    with np.load(folder/"wide-context.npz") as ctx:
        box=sh.box(*ctx["bounds"])
    sh.prepare(box)
    factory=osmium.geom.WKBFactory()
    proc=(osmium.FileProcessor(source).with_areas()
          .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY|osmium.osm.AREA))
          .with_filter(osmium.filter.KeyFilter("natural","waterway","landuse","man_made","route",
                                              "building","boundary")))
    coast,border,buildings,wet,quays=[],[],[],[],[]
    def feature(geom,tags):
        return {"type":"Feature","properties":tags,"geometry":mapping(geom)}
    def properties(o):
        tags={k:v for k,v in o.tags if k in KEEP}
        tags["osm_type"]="way" if o.is_way() or o.from_way() else "relation"
        tags["osm_id"]=o.id if o.is_way() else o.orig_id()
        return tags
    for obj in proc:
        t=obj.tags
        if obj.is_way():
            is_coast=t.get("natural")=="coastline"
            is_border=t.get("boundary")=="administrative" and t.get("admin_level") in ("2","3","4","5","6")
            channel=t.get("waterway") in ("river","canal","stream") or t.get("route")=="ferry"
            if not (is_coast or is_border or channel):
                continue
            try:
                geom=sh.from_wkb(factory.create_linestring(obj))
            except (RuntimeError,ValueError):
                continue
            if not box.intersects(geom):
                continue
            if is_coast: coast.append(geom)
            elif is_border: border.append(geom)
            elif not geom.is_closed:wet.append(feature(geom,properties(obj)))
            continue
        water=(t.get("natural")=="water" or t.get("waterway") in ("riverbank","dock")
               or t.get("landuse") in ("reservoir","basin"))
        quay=t.get("man_made") in ("breakwater","quay","pier")
        if not (water or quay or "building" in t):
            continue
        try:
            geom=sh.from_wkb(factory.create_multipolygon(obj))
        except (RuntimeError,ValueError):
            continue
        if not box.intersects(geom) or geom.is_empty:
            continue
        if not (water or quay):
            buildings.append(geom.centroid)
            continue
        if not geom.is_valid:
            geom=sh.make_valid(geom)
        for piece in sh.get_parts(sh.intersection(geom,box)):
            if piece.geom_type!="Polygon": continue
            if quay:quays.append(piece)
            elif piece.area>1.e-8:wet.append(feature(piece,properties(obj)))
    offshore=_build_sea_polygons(box,coast,border,buildings)
    if offshore:
        sea=sh.union_all(offshore)
        if quays:
            sea=sh.difference(sea,sh.union_all(quays))
        for g in sh.get_parts(sea):
            if g.geom_type=="Polygon":
                wet.append(feature(g,{"natural":"water","water":"sea"}))
    out=folder/"wide-water.geojson"
    with source.open("rb") as reader:
        checksum=hashlib.file_digest(reader,"sha256").hexdigest()
    doc={"type":"FeatureCollection","attribution":"© OpenStreetMap contributors",
         "license":"ODbL-1.0","sourceArchive":source.name,
         "sourceSHA256":checksum,
         "features":wet}
    tmp=out.with_suffix(".new")
    tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(",",":")))
    tmp.replace(out)
    print(city,len(wet),"water shapes and channels,",len(offshore),"sea polygons",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cities",choices=PBF,nargs="+")
    for city in parser.parse_args().cities:
        extract(city)
