"""Rebuild just the affected Chinese building layers using the local frozen sources.

The default is a dry run. --apply archives redundant registered models outside
published assets. A migration never edits terrain, hydrography or street geometry.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path

import build_region as br
from audit_building_registrations import classify
from audit_china_footprints import BASE, LOG, archive, load, read, save
from building_footprints import REVIEWED, BuildingIndex
from export_engine_package import export_region
from sync_building_provenance import sync_region_building_dir


def merge(region, registry, idx):
    """Fold only pre-reviewed coincident generic towers into their named shaft."""
    city = region.parent.name
    entries = registry["landmarks"]
    ids = {lm["id"]: lm for lm in entries}
    retired = []
    for keep, drop in REVIEWED.get((city, region.name), ()):
        first = f"{region.name}-lm-{keep}"
        second = f"{region.name}-lm-{drop}"
        if second not in ids:
            continue
        if first not in ids or not any(
            str(drop) == old and str(keep) == new for (old, _), new in idx.aliases.items()
        ):
            raise ValueError(f"Unverified source geometry {first} / {second}")
        retained, duplicate = ids[first], ids[second]
        if not classify(retained, duplicate, reviewed=True)["confirmed"]:
            raise ValueError(f"Changed pose or vertical span requires a new review: {second}")
        if [str(v) for v in duplicate["replacesOsmIds"]] != [str(drop)]:
            raise ValueError(f"Unexpected multi-part ownership {second}")
        if retained.get("towerPartId") or duplicate.get("towerPartId"):
            raise ValueError("Distinct tower components require manual review")
        retained["replacesOsmIds"] = list(dict.fromkeys([*retained["replacesOsmIds"], drop]))
        retained.setdefault("sourceAliases", []).append(
            {
                "id": str(drop),
                "supersededLandmark": second,
                "reason": "The same tower shaft was represented by two overlapping source traces. The low and detailed layers each draw it once.",
            }
        )
        entries.remove(duplicate)
        retired.append(duplicate)
    return retired


def stats(registry):
    entries = registry["landmarks"]
    count = sum(
        lm.get("countsTowardBuildingCoverage") is not False
        and lm.get("category", "").lower() not in ("bridge", "ship", "vessel", "sculpture")
        for lm in entries
    )
    return len(entries), count


def rebuild(region, apply, layers_only=False):
    city = region.parent.name
    district = region.name
    if city in ("chongqing", "shanghai"):
        raise ValueError("Use the dedicated metro pipeline for these cities")
    raw = archive(region).parent
    rows, m, cfg, _, enu = load(region)
    path = region / "landmarks/registry.json"
    original = path.read_bytes()
    registry = read(path)
    retired = [] if layers_only else merge(region, registry, BuildingIndex(path, rows))
    lm_count, building_count = stats(registry)
    dem = br.RasterGrid(read(raw / "dem.json"))
    lc = br.RasterGrid(read(raw / "landcover.json"))
    ground = br.compute_bare_ground(dem, lc, br.compute_water_elevation_field(dem, lc))
    # All aliases retain both old IDs. Reading the original registry is safe
    # for this dry-run compile and keeps sibling district replacements intact.
    LOG.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=LOG) as tmp:
        folder = Path(tmp) / "buildings"
        folder.mkdir()
        low, mid, summary = br.build_buildings_lods(
            folder / "low.glb",
            folder / "mid.glb",
            rows,
            dem,
            ground,
            lc,
            enu,
            m["bounds"],
            path,
            region / "building/references/style-overrides.json",
            cfg,
        )
        if summary["buildingsMid"] + summary["landmarkCutouts"] != summary["buildingsLow"]:
            raise ValueError(f"Inconsistent source ownership {region}")
        if summary["unmodeledOver100mCount"] > m["stats"]["unmodeledOver100mCount"]:
            raise ValueError(f"Additional unmodelled towers {region} {summary['unmodeledOver100mCount']}")
        changes = {
            "region": str(region),
            "retired": [r["id"] for r in retired],
            "removed": summary["duplicateFootprints"],
            "oldCount": m["stats"]["buildingsCount"],
            "newCount": summary["buildingsLow"],
            "midBefore": m["stats"]["buildingsMidCount"],
            "midAfter": summary["buildingsMid"],
            "landmarks": lm_count,
        }
        print(changes, flush=True)
        if not apply:
            return
        if path.read_bytes() != original:
            after = read(path)

            def ownership(reg):
                return sorted(
                    (r["id"], r["lon"], r["lat"], r.get("cutoutRadiusM"), r.get("replacesOsmIds"))
                    for r in reg["landmarks"]
                )

            if not layers_only or ownership(after) != ownership(registry):
                raise RuntimeError(f"Registry changed during compilation: {path}")
        # Keep displaced files and registration data in an ignored local cache.
        backup = LOG / "superseded" / city / district
        if retired:
            backup.mkdir(exist_ok=True, parents=True)
            if not (backup / "registry.json").exists():
                shutil.copy2(path, backup / "registry.json")
            for item in retired:
                for src in (region / item["file"], region / "building" / f"{item['id']}.json"):
                    if src.is_file():
                        dest = backup / src.name
                        if dest.exists() and src.read_bytes() != dest.read_bytes():
                            raise ValueError(f"Backup conflict {dest}")
                        shutil.move(str(src), str(dest))
            save(path, registry)
        for name in ("low.glb", "mid.glb"):
            updated = folder / name
            current = region / "buildings" / name
            if updated.read_bytes() != current.read_bytes():
                updated.replace(current)
        # Load the current manifest after mesh construction, preserving all
        # intervening updates to other layers and their own byte/triangle data.
        digest = hashlib.sha256()
        for file in sorted(region.glob("*/*.glb")):
            digest.update(file.read_bytes())
        digest.update(path.read_bytes())
        current = read(region / "manifest.json")
        s = current["stats"]
        s.update(
            buildingsCount=summary["buildingsLow"],
            buildingsMidCount=summary["buildingsMid"],
            landmarkCutouts=summary["landmarkCutouts"],
            landmarksCount=lm_count,
            landmarkBuildingsCount=building_count,
            unmodeledOver100mCount=summary["unmodeledOver100mCount"],
            heightSources=summary["heightSources"],
            buildingArchetypes=summary["archetypes"],
            maxBuildingHeightM=summary["maxHeightM"],
        )
        if summary["duplicateFootprints"]:
            s["footprintDuplicatesResolved"] = len(summary["duplicateFootprints"])
            save(
                region / "building/references/footprint-ownership.json",
                {
                    "source": archive(region).as_posix(),
                    "sourceSHA256": hashlib.sha256(archive(region).read_bytes()).hexdigest(),
                    "removed": [
                        {"source": uid, "reason": reason, "retainedBy": owner}
                        for uid, reason, owner in summary["duplicateFootprints"]
                    ],
                    "command": "python pipeline/repair_china_footprints.py --district "
                    + district
                    + " --layers-only --apply",
                },
            )
        for metric in ("bytes", "triangles"):
            s[metric].update(buildingsLow=low[metric], buildingsMid=mid[metric])
        current["buildId"] = current["buildId"].split("-")[0] + "-" + digest.hexdigest()[:12]
        save(region / "manifest.json", current)
        if not layers_only:
            with redirect_stdout(io.StringIO()):
                sync_region_building_dir(region.resolve(), datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
                export_region(region.resolve())
        save(LOG / "applied" / city / (district + ".json"), changes)


def run(args):
    return rebuild(*args)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--district", nargs="+", help="district slugs, defaults to reviewed shaft duplicates"
    )
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument(
        "--apply", action="store_true", help="Update affected registries and building layers."
    )
    parser.add_argument(
        "--layers-only",
        action="store_true",
        help="Leave registration and provenance to the owner of the hero assets.",
    )
    opts = parser.parse_args()
    regions = [p.parents[1] for p in sorted(BASE.glob("*/*/*/landmarks/registry.json"))]
    selected = [
        p
        for p in regions
        if (p.name in opts.district if opts.district else (p.parent.name, p.name) in REVIEWED)
    ]
    if opts.district and set(opts.district) != {p.name for p in selected}:
        parser.error("Unknown district")
    with ProcessPoolExecutor(max_workers=opts.workers) as pool:
        list(pool.map(run, [(region, opts.apply, opts.layers_only) for region in selected]))
