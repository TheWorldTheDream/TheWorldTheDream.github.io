#!/usr/bin/env python3
"""Reuse Sydney's surveyed metropolitan terrain in the 19 skyline windows.

Run after prepare_sydney_osm.py --extensions and prepare_sydney_raster.py.
The latter has already applied the common GDA94 → GDA2020 transformation,
harbour bank support and Barangaroo site correction. Copying the exact centre
samples and halo avoids both a second interpolation and per-region clipping.
Reconstruct the finished Alumni Green surface over a former basement cut,
then publish the new 19 regions and metro together. The eight initial pilots
are outside the site and retain their original raster files and hashes.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

ROOT = Path("raw-sources/sydney")
LAYERS = ("dem", "ground", "landcover")


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, payload, check):
    if check:
        if not path.is_file() or sha(path.read_bytes()) != sha(payload):
            raise ValueError(f"Missing or changed output {path}")
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=path.parent) as work:
        temp = Path(work)/path.name
        temp.write_bytes(payload)
        temp.replace(path)


def source_layers(root, summary):
    # A frozen pilot carries the full original city grid and never gets
    # overwritten. This makes repeated invocations and --check idempotent.
    pilot = "martin-place"
    source = summary["regions"][pilot]
    if source["sha256"]["dem"] != source["sha256"]["ground"]:
        raise ValueError("Sydney ground and DEM should share the GA bare-earth raster")
    result = {}
    for layer in LAYERS:
        path = root/pilot/"raster"/f"{layer}.json"
        raw = path.read_bytes()
        if sha(raw) != source["sha256"][layer]:
            raise ValueError(f"Rebuild and verify the metro grid before use: {path}")
        header, sep, tail = raw.partition(b',"values":')
        if not sep or not tail.endswith(b'}\n'):
            raise ValueError(f"Unexpected serialization in {path}")
        fields = json.loads(header+b"}")
        expected = summary["valueHashes"]["landcover" if layer == "landcover" else "demAndGround"]
        if sha(tail[:-2]) != expected:
            raise ValueError(f"Values changed in {path}")
        for key in ("sampleBounds", "width", "height", "pixelRegistration", "crs"):
            if fields[key] != summary[key]:
                raise ValueError(f"Different {key} in {path}")
        result[layer] = (fields, sep+tail)
        if layer == "ground":
            heights = np.array(json.loads(tail[:-2])).reshape(fields["height"], fields["width"])
            if not np.isfinite(heights).all():
                raise ValueError("Non-finite elevations in source")
    return result, heights


def alumni_green(dtm, x, y, plan, check):
    """Fill only connected subgrade cells in the documented 2012–14 works."""
    site = [151.19949, -33.88382, 151.20059, -33.88286]
    w,s,e,n = site
    zone = ((w <= x) & (x <= e))[None,:] & ((s <= y) & (y <= n))[:,None]
    mask = np.zeros(dtm.shape, dtype=bool)
    # The immediate intact perimeter is about 12–15 m. Limit the region to
    # depressed cells connected to the actual excavated floor below zero.
    stack = list(zip(*np.where(zone & (dtm < 0))))
    initial = len(stack)
    if not initial:
        raise ValueError("Original Alumni Green excavation missing, inspect the current survey")
    while stack:
        j,i = stack.pop()
        if not zone[j,i] or mask[j,i] or dtm[j,i] >= 12.1:
            continue
        mask[j,i] = True
        stack.extend(((j+1,i),(j-1,i),(j,i+1),(j,i-1)))
    j,i = np.where(mask)
    edge = np.zeros_like(mask)
    edge[j+1,i] = edge[j-1,i] = edge[j,i+1] = edge[j,i-1] = True
    edge &= ~mask
    # Discrete harmonic interpolation fixed to the observed cut rim.
    # The anisotropic weights follow the actual local grid spacing in metres.
    wx = (92500/18000)**-2
    wy = (110920/20000)**-2
    out = dtm.copy()
    out[mask] = np.median(dtm[edge])
    for _ in range(4000):
        new = ((out[j,i+1] + out[j,i-1])*wx + (out[j+1,i]+out[j-1,i])*wy)/(2*(wx+wy))
        change = np.max(np.abs(out[mask]-new))
        out[mask] = new
        if change < 1e-9:
            break
    else:
        raise ValueError("Alumni Green rim interpolation failed to converge")
    out[mask] = np.round(out[mask], 4)
    encoded = io.BytesIO()
    np.save(encoded, mask.astype("uint8"), allow_pickle=False)
    file = "uts-alumni-green-grade-mask.npy"
    write(plan/"terrain"/file, encoded.getvalue(), check)

    def stats(samples):
        return np.round(np.percentile(samples,[0,50,100]),4).tolist()

    audit = {
        "site":"UTS Alumni Green, former underground library and science building works, Ultimo",
        "evidence":[
            "https://www.uts.edu.au/news/2019/06/decade-transformation-uts-campus",
            "https://www.uts.edu.au/globalassets/sites/default/files/"
            "media-release---six-star-building-for-five-star-health-and-science-learning-and-research-opens.pdf#page=2",
        ],
        "interpretation":"UTS documents excavation starting in 2012 and completion in 2014. "
            "The local WCS acquisition date cannot be confirmed from the TIFF. The depressed "
            "survey patch coincides with these works. It does not depict the restored green.",
        "method":"Estimated finished terrain only. Select 4-connected samples below 12.1 m "
            "seeded by negatives inside the audit rectangle. Interpolate a discrete harmonic "
            "surface fixed to the intact rim, with weights inverse to squared cell distances. "
            "No surveyed finished levels, stairs or underground spaces are implied.",
        "bounds":site, "mask":file, "maskFileSha256":sha(encoded.getvalue()),
        "maskUint8Sha256":sha(mask.astype("uint8").tobytes()),
        "originalBelowZeroCells":initial, "adjustedCells":int(mask.sum()), "supportCells":int(edge.sum()),
        "originalMinMedianMaxM":stats(dtm[mask]), "estimatedMinMedianMaxM":stats(out[mask]),
        "rimMinMedianMaxM":stats(dtm[edge]),
    }
    return out, audit


def prepare(root, check):
    plan = root/"planning"
    summary = read(plan/"raster-summary.json")
    project = read(plan/"bounds-extensions.json")
    layers, ground = source_layers(root, summary)
    original = summary["regions"]
    metadata = original["metro"]
    if set(project).intersection(original):
        raise ValueError("Extension must not overwrite pilot rasters")
    west, south, east, north = summary["sampleBounds"]
    x = west + (np.arange(summary["width"])+.5)*(east-west)/summary["width"]
    y = north - (np.arange(summary["height"])+.5)*(north-south)/summary["height"]
    summary["regions"] = {}
    summary["sourceMetro"] = metadata
    summary["command"] = "python pipeline/prepare_sydney_raster_extensions.py"
    with ZipFile(root/"metro/osm.zip") as arc:
        water = arc.read("metro/water.geojson")
        if sha(water) != summary["sourceHashes"]["waterFeatureFile"]:
            raise ValueError("The metro shoreline no longer matches the common terrain")
    ground, grade = alumni_green(ground, x, y, plan, check)
    for slug, info in original.items():
        if slug == "metro":
            continue
        w,s,e,n = info["bounds"]
        a,b,c,d = grade["bounds"]
        if not (e < a-.0005 or w > c+.0005 or n < b-.0005 or s > d+.0005):
            raise ValueError(f"Correction too close to frozen pilot {slug}")
    summary["sourceValueHashes"] = dict(summary["valueHashes"])
    summary["siteGradeAdjustments"] = [summary["siteGrade"], grade]
    summary["method"] += " The former UTS Alumni Green excavation uses an estimated finished grade. " + grade["method"]
    values = json.dumps(ground.ravel().tolist(), separators=(",",":"), allow_nan=False).encode()
    summary["valueHashes"]["demAndGround"] = sha(values)
    for layer in ("dem","ground"):
        header, _ = layers[layer]
        header.update(method=summary["method"], siteGradeAdjustments=summary["siteGradeAdjustments"])
        layers[layer] = (header, b',"values":' + values + b'}\n')
    for slug, extent in dict(project, metro=metadata["bounds"]).items():
        w, s, e, n = extent
        a, b, c, d = metadata["bounds"]
        if not (a <= w < e <= c and b <= s < n <= d):
            raise ValueError(f"Extension outside the common survey: {slug}")
        local = read(root/slug/("attribution.json" if slug == "metro" else "osm/attribution.json"))
        if local["bounds"] != extent or local["slug"] != slug:
            raise ValueError(f"Vector and raster coverage differ for {slug}")
        region = ground[np.ix_((s <= y) & (y <= n), (w <= x) & (x <= e))]
        stats = dict(minM=float(region.min()), maxM=float(region.max()))
        item = dict(bounds=extent, elevation=stats, sha256={})
        for layer, (source, data) in layers.items():
            header = dict(source, bounds=extent)
            if layer != "landcover":
                header.update(stats=stats)
            payload = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode()[:-1]+data
            write(root/slug/"raster"/f"{layer}.json", payload, check)
            item["sha256"][layer] = sha(payload)
        summary["regions"][slug] = item
        print(slug, stats)
    write(plan/"raster-summary-extensions.json",
          (json.dumps(summary, ensure_ascii=False, indent=2)+"\n").encode(), check)
    print(f'{"Verified" if check else "Prepared"} {len(project)} regions on the unchanged '
          f'{summary["width"]} × {summary["height"]} city grid.')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true", help="Validate existing files without writing.")
    args = parser.parse_args()
    prepare(args.root, args.check)
