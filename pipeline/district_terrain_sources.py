"""Source metadata for the district-scale Mapzen Terrain Tiles pipeline.

Keep source tile spacing distinct from the district raster cell size, the
much sparser rendering mesh, and actual positional or vertical accuracy.
"""
import hashlib
import math

import numpy as np


def verify_terrarium(dem, landcover, city):
    """Decode the original cached PNGs and reproduce the source grid independently of GLBs."""
    if city == "hangzhou":
        from prepare_hangzhou_4districts import sample_terrarium_grid
        tolerance = .05001  # saved to one decimal place
    else:
        from city_builder_common import sample_terrarium_grid
        tolerance = .00501
    sampled = sample_terrarium_grid(dem.bounds, dem.w, dem.h, zoom=13).astype(float)
    if city != "hangzhou":
        sampled[(landcover.arr == 80) & (sampled < 4.5)] = .45
    # RasterGrid has converted the stored decimal values to float32.
    err = abs(sampled - dem.arr)
    if np.any(err > tolerance + np.abs(np.spacing(dem.arr))) or not np.isfinite(err).all():
        raise ValueError(f"Terrain source mismatch: {float(err.max()):.5f} m maximum")
    return dict(samples=int(err.size), maxErrorM=round(float(err.max()),6))


def terrarium_entry(city, bounds, width, height):
    hangzhou = city == "hangzhou"
    w,s,e,n = bounds
    phi = math.radians((s+n)*.5)
    native = 2*math.pi*6378137*math.cos(phi)/(256 * 2**13)
    dx = (e-w)*(111412.84*math.cos(phi)-93.5*math.cos(3*phi))/width
    dy = (n-s)*(111132.92-559.82*math.cos(2*phi)+1.175*math.cos(4*phi))/height
    prep = ("Input clipped to 0.4–950 m and rounded to 0.1 m." if hangzhou else
            "Input clipped to 0.35–2850 m, low water-mask cells below 4.5 m set to 0.45 m, then rounded to 0.01 m.")
    return {
        "name":"Mapzen Terrain Tiles on AWS Open Data (Terrarium z13)",
        "url":"https://registry.opendata.aws/terrain-tiles/",
        "source":"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/13/{x}/{y}.png",
        "license":"Public domain (USGS SRTM and GMTED2010, NOAA ETOPO1)",
        "licenseUrl":"https://github.com/tilezen/joerd/blob/master/docs/attribution.md",
        "zoom":13,
        "tilePixelSpacingApproxM":round(native,2),
        "gridSize":[width,height],
        "gridSpacingApproxM":[round(dx,2),round(dy,2)],
        "verticalDatum":"Unverified for local tiles. No geoid or tide-datum transformation applied.",
        "notes":("Global SRTM and GMTED2010 courtesy of USGS, ETOPO1 courtesy of NOAA. "
                 "Source contributions vary by tile. Pixel spacing does not establish survey accuracy. "
                 "Bilinear resampling at district cell centres and 3×3 outlier rejection. "+prep+
                 " Ground estimated by smoothing, local low-percentile filtering, mapped water and bank constraints. "
                 "Rendered terrain is an adaptive mesh. No surveyed building, bathymetry or tide heights inferred."),
    }


def update_sources(manifest, dem, sources):
    """Replace only the source entries belonging to these legacy grids."""
    city=sources.name
    if city not in {"hangzhou","guangzhou","shenzhen","zhuhai","suzhou","xian","hong-kong","macau"}:
        return
    attr=manifest["attribution"]
    entry=terrarium_entry(city,dem.bounds,dem.w,dem.h)
    for i,a in enumerate(attr):
        if a["name"].startswith(("Mapzen", "Copernicus DEM GLO-30")):
            attr[i]=entry
            break
    else:
        attr.append(entry)
    if city=="hangzhou":
        # The neighbourhood overlay is optional. Old caches have no flag.
        # Check the known overlay itself before retaining the attribution.
        with np.load(sources/"wide-context.npz") as ctx:
            use_overlay = bool(ctx["worldCoverOverlay"]) if "worldCoverOverlay" in ctx else (
                hashlib.sha256(ctx["lc"].tobytes()).hexdigest() == "8a3abdb94d99f2be28592132dd0a5139581a4d9d68163f3561bbc76a0a7c8830")
        attr[:]=[a for a in attr if not a["name"].startswith("ESA WorldCover")]
        if use_overlay:
            attr.insert(attr.index(entry)+1,dict(
                name="ESA WorldCover 2021 v200 (Xiaoshan core only)",license="CC-BY-4.0",
                url="https://doi.org/10.5281/zenodo.7254221",
                bounds=[120.20,30.13,120.32,30.24],
                source="https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N30E120_Map.tif",
                notes=("© ESA WorldCover project 2021. Contains modified Copernicus Sentinel data (2021) "
                       "processed by ESA WorldCover consortium. The 10 m product was sampled to 1 arcsecond "
                       "within the indicated patch of the shared city grid, then resampled per district.")))
    entry["landCoverMethod"]=("Classification derived from OpenStreetMap water, roads and buildings, "
                               "elevation and local vegetation rules." +
                               (" WorldCover is a limited overlay on the shared source grid."
                                if city=="hangzhou" and use_overlay else ""))
