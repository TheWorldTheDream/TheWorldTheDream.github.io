#!/usr/bin/env python3
"""Hangzhou entry point for the joint district water and terrain compiler."""
import argparse
from district_hydrology import build_district, channel_width, osm_water_geometry, water_features
from gltf_util import REPO_ROOT
from rebuild_district_water import repair_region as repair_district

SOURCE = REPO_ROOT / "raw-sources/hangzhou"


def build_water(out_path, local_features, dem, ground, lc, enu, water_stage, wide_source=SOURCE / "wide-water.geojson"):
    """Compatibility entry point for callers requesting only the water layer."""
    return build_district(out_path.parent.parent, local_features, dem, ground, lc, enu,
                          water_stage, wide_source.parent, water_only=out_path)[2]


def repair_region(slug):
    repair_district("hangzhou", slug)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("districts", nargs="*", default=["binjiang", "shangcheng", "xiaoshan", "xihu"])
    args = parser.parse_args()
    for district in args.districts:
        repair_region(district)
