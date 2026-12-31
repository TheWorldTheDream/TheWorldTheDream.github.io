#!/usr/bin/env python3
"""Prepare Sydney's pilot and connector grids without generating any meshes.

Run from the repo root with numpy, pyproj and rasterio installed:
    python3 pipeline/prepare_sydney_raster.py

Supply --water with the common metro OSM zip or the original GeoJSON features.
The GA WCS is bare earth, so both --dem-json and --ground-json use the same
normalised DTM. Supply --landcover-json and use the *vector* water layer from
the OSM zip with waterLevelM=0.03. Never estimate rooftops from this DEM alone.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
import pyproj
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from rasterio.windows import Window

ROOT = Path("raw-sources/sydney")
PILOTS = {
    "metro": [151.185, -33.886, 151.233, -33.834],
    "circular-quay-east": [151.21065, -33.8641, 151.2194, -33.8527],
    "the-rocks-waterfront": [151.2075, -33.8616, 151.21065, -33.8519],
    "martin-place": [151.2062, -33.8686, 151.213, -33.8664],
    "town-hall": [151.2049, -33.8742, 151.208, -33.8704],
    "barangaroo-south": [151.199, -33.8679, 151.20335, -33.8603],
    "darling-harbour": [151.1975, -33.8763, 151.2036, -33.8679],
    "milsons-point": [151.206, -33.8519, 151.213, -33.84595],
    "kirribilli-point": [151.2166, -33.8527, 151.2204, -33.8502],
}
WCS = ("https://services.ga.gov.au/gis/services/DEM_LiDAR_5m_2025/MapServer/WCSServer?"
       "service=WCS&version=1.0.0&request=GetCoverage&coverage=1&crs=EPSG:4283"
       "&bbox=151.1845205798668,-33.8864579057098,151.2334720119742,-33.8335666423688"
       "&width=889&height=1025&format=GeoTIFF")
COVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
         "ESA_WorldCover_10m_2021_v200_S36E150_Map.tif")
COVER_WIN = Window(14200, 9980, 625, 675)
DTM_SHA = "687564503213cd28f306eccb422e7a69d18778aadc786909479ca9f397eaa7d1"
COVER_SHA = "dae63457424688489324047bbaca14ed7582883f44dcef05ad191c0ebc5939b5"
HARBOUR_IDS = {1252425, 15522136, 1249186}
SEA = .03
VERTICAL = "Approximate AHD71 metres. Vertical CRS unconfirmed in the GA WCS GeoTIFF."
FRAME = {"frame": "ENU-Y-UP", "units": "meters", "crs": "EPSG:4326", "verticalDatum": VERTICAL}
CC = {"license": "CC-BY-4.0", "licenseUrl": "https://creativecommons.org/licenses/by/4.0/"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_dem(path):
    """Check decoded pixels and georeferencing, independently of TIFF packaging."""
    with rasterio.open(path) as src:
        if (src.shape != (1025, 889) or src.crs.to_epsg() != 4283 or
                not np.allclose(src.bounds, [151.1845205798668, -33.8864579057098,
                                             151.2334720119742, -33.8335666423688], rtol=0, atol=1e-11)):
            raise ValueError("Unexpected WCS grid or GDA94 datum")
        values = src.read(1).astype("<f4")
        if sha(values.tobytes()) != DTM_SHA:
            raise ValueError("GA WCS pixels differ from the reference. Check dates and quality before repinning.")
        return values, src.transform


def sources(cache):
    cache.mkdir(exist_ok=True, parents=True)
    dem, cover = cache / "sydney5m.tif", cache / "worldcover.npy"
    with TemporaryDirectory(dir=cache) as tmp:
        if not dem.exists():
            stage = Path(tmp) / dem.name
            with urlopen(WCS, timeout=240) as response, stage.open("wb") as file:
                shutil.copyfileobj(response, file)
            read_dem(stage)
            stage.replace(dem)
        if not cover.exists():
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3",
                              GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_TIMEOUT="180"):
                with rasterio.open(COVER) as src:
                    if (src.crs.to_epsg() != 4326 or src.shape != (36000, 36000) or
                            tuple(src.bounds) != (150, -36, 153, -33)):
                        raise ValueError("Unexpected WorldCover grid")
                    a = src.read(1, window=COVER_WIN)
            stage = Path(tmp) / cover.name
            np.save(stage, a, allow_pickle=False)
            if sha(a.tobytes()) != COVER_SHA:
                raise ValueError("Unexpected ESA WorldCover pixels")
            stage.replace(cover)
    a = np.load(cover, allow_pickle=False)
    if a.shape != (675, 625) or a.dtype != np.uint8 or sha(a.tobytes()) != COVER_SHA:
        raise ValueError("ESA WorldCover window failed verification")
    elevation, affine = read_dem(dem)
    return elevation, affine, a, sha(dem.read_bytes())


def harbour(path):
    if path.suffix == ".zip":
        with ZipFile(path) as archive:
            raw = archive.read(next(n for n in archive.namelist() if n.endswith("/water.geojson")))
        # prepare_sydney_osm.py dissolves only the three tidal relations.
        # Inland ponds and pools are kept separately for future level studies.
        features = json.loads(raw)["features"]
        expected = {f"relation/{key}" for key in HARBOUR_IDS}
        if not features or any(set(f["properties"].get("sourceRelations", [])) != expected for f in features):
            raise ValueError("Use the Sydney metro archive produced by prepare_sydney_osm.py")
        return [f["geometry"] for f in features], sha(raw)
    raw = path.read_bytes()
    data = json.loads(raw)
    features = data if isinstance(data, list) else data["features"]
    polygons, ids = [], set()
    for feature in features:
        p = feature["properties"]
        key = int(p.get("osm_id", -1))
        if key in HARBOUR_IDS and p.get("osm_type") == "relation":
            polygons.append(feature["geometry"])
            ids.add(key)
    if ids != HARBOUR_IDS:
        raise ValueError("Expected Sydney Harbour, Port Jackson and Parramatta River in common water layer")
    return polygons, sha(raw)


def common_grid():
    """All nine files share the same pixel edges, dimensions and centre samples."""
    w, s, e, n = PILOTS["metro"]
    nx, ny, halo = 18000, 20000, 6
    left, right = round(w*nx)-halo, round(e*nx)+halo
    bottom, top = round(s*ny)-halo, round(n*ny)+halo
    bounds = [left/nx, bottom/ny, right/nx, top/ny]
    lon = (np.arange(left, right)+.5) / nx
    lat = (top-np.arange(top-bottom)-.5) / ny
    return bounds, lon, lat


def interpolate(a, affine, lon, lat):
    # EPSG:8048 follows EPSG latitude/longitude axis order. Treat the WGS84
    # map as GDA2020 for sampling. No site distortion or epoch correction.
    transform = pyproj.Transformer.from_pipeline("urn:ogc:def:coordinateOperation:EPSG::8048")
    x, y = np.meshgrid(lon, lat)
    y94, x94 = transform.transform(y, x, direction=pyproj.enums.TransformDirection.INVERSE, errcheck=True)
    c, r = (~affine)*(x94, y94)
    c, r = c-.5, r-.5
    if min(c.min(), r.min()) < 0 or c.max() >= a.shape[1]-1 or r.max() >= a.shape[0]-1:
        raise ValueError("The source does not cover the requested grid plus halo")
    i, j = c.astype(int), r.astype(int)
    dx, dy = c-i, r-j
    return ((1-dy)*((1-dx)*a[j, i] + dx*a[j, i+1]) +
            dy*((1-dx)*a[j+1, i] + dx*a[j+1, i+1]))


def barangaroo_grade(dtm, wet, lon, lat, out):
    """Estimate the completed surface over the two Stage 1A excavation cuts.

    Only negative dry cells and their low perimeter within the audit box may
    be replaced. The Garden Island dry dock is unrelated and stays untouched.
    """
    x, y = np.meshgrid(lon, lat)
    site = ((x >= 151.20130) & (x <= 151.20320) & (y >= -33.86595) &
            (y <= -33.86330) & ~wet)
    pits = site & (dtm < 0)
    if not pits.any():
        raise ValueError("Historical Barangaroo excavation was not found. Check survey vintage.")
    # Limit the low rim to at most two grid steps from a recorded negative.
    rim = np.lib.stride_tricks.sliding_window_view(np.pad(pits, 2), (5, 5)).any(axis=(2, 3))
    mask = site & rim & (dtm < 2.0)
    support = ((x >= 151.2011) & (x <= 151.20335) & (y >= -33.86615) &
               (y <= -33.86310) & ~wet & (dtm >= 2.0) & (dtm <= 3.5))
    x0, y0, z0 = x[support], y[support], dtm[support]
    grades = np.empty(mask.sum())
    for k, (cx, cy) in enumerate(zip(x[mask], y[mask])):
        d2 = ((cx-x0)*92540)**2 + ((cy-y0)*110920)**2
        weights = 1 / (d2+15**2)**1.5
        grades[k] = np.clip(np.average(z0, weights=weights), 2.5, 3.4)
    result = dtm.copy()
    result[mask] = grades
    # Binary row-major mask, on the very same pixel lattice as the JSONs.
    mask_path = out / "barangaroo-grade-mask.npy"
    np.save(mask_path, mask.astype(np.uint8), allow_pickle=False)
    audit = {
        "site": "Barangaroo South, former basement excavation",
        "method": "Estimated finished grade only. Interpolate adjacent dry 2.0–3.5 m DTM samples "
                  "with inverse cubed distance and a 15 m softening radius. Constrain to 2.5–3.4 m "
                  "using Stage 1A design guidance, not surveyed as-built heights.",
        "evidence": ["https://www.barangaroo.com/past-present-future/barangaroo-south",
                     "https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?"
                     "AttachRef=SSI-6727%2120190227T081037.688+GMT#page=20"],
        "mask": mask_path.name, "maskFileSha256": sha(mask_path.read_bytes()),
        "maskUint8Sha256": sha(mask.astype(np.uint8).tobytes()),
        "originalBelowZeroCells": int(pits.sum()), "adjustedCells": int(mask.sum()),
        "supportCells": int(support.sum()),
        "originalMinMedianMaxM": np.percentile(dtm[mask], [0, 50, 100]).round(4).tolist(),
        "estimatedMinMedianMaxM": np.percentile(grades, [0, 50, 100]).round(4).tolist(),
    }
    return result, audit


def adjust_banks(dtm, polygons, bounds, lon, lat, out):
    """Extend bank support by one wet cell for the vector clipper's bilinear samples.

    Never render the raster mask as a coastline. vector_shoreline.build_banks
    removes wet triangles and builds its own water and hidden support bed.
    """
    transform = from_bounds(*bounds, dtm.shape[1], dtm.shape[0])
    wet = rasterize(polygons, out_shape=dtm.shape, transform=transform, dtype="uint8").astype(bool)
    if not .2 < wet.mean() < .5:
        raise ValueError("Unexpected harbour coverage")
    dtm, site_grade = barangaroo_grade(dtm, wet, lon, lat, out)
    # Land at the very edge of a sea wall must remain above the water plane.
    dry = np.pad(~wet, 1, mode="edge")
    zw = np.pad(dtm, 1, mode="edge")
    count, height = np.zeros_like(dtm), np.zeros_like(dtm)
    for r in range(3):
        for c in range(3):
            window = np.s_[r:r+dtm.shape[0], c:c+dtm.shape[1]]
            count += dry[window]
            height += zw[window] * dry[window]
    ring = wet & (count > 0)
    bank = ~wet & (count < 9)
    ground = dtm.copy()
    ground[wet] = SEA
    ground[ring] = np.maximum(SEA+.05, height[ring]/count[ring])
    ground[bank] = np.maximum(SEA+.05, ground[bank])
    report = {
        "wetSamples": int(wet.sum()), "edgeSupportSamples": int(ring.sum()),
        "dryBankSamplesRaised": int(np.sum(bank & (dtm < SEA+.05))),
        "originalWetP10P50P90M": np.percentile(dtm[wet], [10, 50, 90]).round(4).tolist(),
        "originalWetFractionAboveDisplay": round(float(np.mean(dtm[wet] > SEA)), 6),
    }
    return ground, report, site_grade


def prepare(root, water_path):
    plan = root / "planning"
    frozen = plan / "bounds.json"
    if frozen.exists() and json.loads(frozen.read_text()) != PILOTS:
        raise ValueError("Pilot extents have changed. Recheck the common project grid first.")
    sources_dir = plan / "terrain"
    dtm, affine, cover, tiff_sha = sources(sources_dir)
    polygons, water_sha = harbour(water_path)
    bounds, lon, lat = common_grid()
    original = interpolate(dtm, affine, lon, lat)
    ground, observations, site_grade = adjust_banks(original, polygons, bounds, lon, lat, sources_dir)
    # WorldCover pixels are categories. Sample nearest native centres in EPSG:4326.
    cols = np.floor((lon-150)*12000).astype(int) - COVER_WIN.col_off
    rows = np.floor((-33-lat)*12000).astype(int) - COVER_WIN.row_off
    if min(rows.min(), cols.min()) < 0 or rows.max() >= cover.shape[0] or cols.max() >= cover.shape[1]:
        raise ValueError("Cover window does not include halo")
    classes = cover[np.ix_(rows, cols)]
    metadata = {
        "sampleBounds": bounds, "width": len(lon), "height": len(lat),
        "pixelRegistration": "center", "crs": "EPSG:4326",
    }
    credits = [
        dict(CC, name="Commonwealth of Australia (Geoscience Australia), LiDAR 5 Metre Grid",
             url="https://doi.org/10.26186/89644", source=WCS, sha256=tiff_sha,
             notes="GA bare-earth DEM accessed 2026-12-31. Cropped, aligned and adapted at vector banks. "
                   "The service version is not the local survey year. " + VERTICAL),
        dict(CC, name="ESA WorldCover 2021 v200 (Zanaga et al., 2022)",
             url="https://doi.org/10.5281/zenodo.7254221", source=COVER,
             notes="© ESA WorldCover project 2021. Cropped in WGS84, sampled by nearest pixel."),
        dict(name="© OpenStreetMap contributors", license="ODbL-1.0",
             url="https://www.openstreetmap.org/copyright",
             source="https://download.bbbike.org/osm/bbbike/Sydney/Sydney.osm.pbf",
             notes="Port Jackson, Sydney Harbour and Parramatta River polygons for shoreline support."),
    ]
    method = ("GA bare-earth WCS transformed by inverse EPSG:8048 for bilinear sampling, approximating WGS84 "
              "as GDA2020. No epoch or local grid distortion correction. Both DEM and ground are the same "
              "normalised DTM to prevent false DSM-derived heights. Harbour interior values are display "
              "placeholders, not depth or measured tides. Former Barangaroo excavation replaced by "
              "estimated grade. Wet edge samples inherit adjacent dry mean. "
              "Dry bank and supporting edge floor is 0.08 m. Exact shoreline belongs to OSM vector clipping.")
    summary = dict(metadata, coordinateSystem=FRAME, waterLevelM=SEA, method=method, observations=observations,
                   harbourRelations=sorted(HARBOUR_IDS), sourceCredits=credits, regions={}, siteGrade=site_grade,
                   waterReference="Historical Fort Denison MSL 0.95 m chart datum, minus 0.925 m, rounded.",
                   waterSource="https://www.transport.nsw.gov.au/sites/default/files/media/documents/rww/"
                               "projects/01documents/darling-point-wharf-upgrade/darling-point-ref-main-report.pdf#page=71",
                   sourceHashes={"gaTiff": tiff_sha, "gaFloat32LE": DTM_SHA, "coverWindowUint8": COVER_SHA,
                                 "resampledBeforeAdjustmentFloat32LE": sha(original.astype("<f4").tobytes()),
                                 "waterFeatureFile": water_sha},
                   coverWindowXYWH=[COVER_WIN.col_off, COVER_WIN.row_off, COVER_WIN.width, COVER_WIN.height],
                   software={"pyproj": pyproj.__version__, "rasterio": rasterio.__version__, "numpy": np.__version__})
    # Serialise the shared arrays just once. Identical sampleBounds and values
    # also make interpolation identical on both sides of arbitrary pilot cuts.
    elev = json.dumps(ground.round(4).ravel().tolist(), separators=(",", ":"), allow_nan=False).encode()
    lc = json.dumps(classes.ravel().tolist(), separators=(",", ":")).encode()
    summary["valueHashes"] = {"demAndGround": sha(elev), "landcover": sha(lc)}
    for slug, extent in PILOTS.items():
        out = root / slug / "raster"
        out.mkdir(exist_ok=True, parents=True)
        w, s, e, n = extent
        region = ground[np.ix_((lat >= s) & (lat <= n), (lon >= w) & (lon <= e))]
        stats = {"minM": round(float(region.min()), 4), "maxM": round(float(region.max()), 4)}
        item = {"bounds": extent, "elevation": stats, "sha256": {}}
        for layer in ["dem", "ground", "landcover"]:
            cover_layer = layer == "landcover"
            data = dict(metadata, bounds=extent, attribution=credits[1 if cover_layer else 0])
            if not cover_layer:
                data.update(verticalDatum=VERTICAL, stats=stats, method=method, waterLevelM=SEA,
                            shorelineAttribution=credits[2], siteGrade=site_grade)
            values = lc if cover_layer else elev
            header = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
            payload = header[:-1] + b',"values":' + values + b'}\n'
            path = out / f"{layer}.json"
            stage = path.with_suffix(".tmp")
            stage.write_bytes(payload)
            stage.replace(path)
            item["sha256"][layer] = sha(payload)
        summary["regions"][slug] = item
        print(slug, stats)
    (plan / "raster-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False)+"\n",
                                               encoding="utf-8")
    print("Common lattice", metadata, observations)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--water", type=Path, help="Full Sydney metro zip, GeoJSON or array of water features.")
    args = parser.parse_args()
    water = args.water or args.root / "metro/osm.zip"
    if not args.water and not water.exists():
        water = args.root / "planning/water.json"
    prepare(args.root, water)
