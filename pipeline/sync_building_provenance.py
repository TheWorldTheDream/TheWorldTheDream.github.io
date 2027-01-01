#!/usr/bin/env python3
"""Synchronize & Audit Per-Region `<region-dir>/building/` 3D Building Provenance Ledgers.

Each administrative division directory (`<continent>/<country>/<province>/<city>/<district>/`)
is self-contained (ready for standalone Git Submodule or federated hosting) and carries its own
`building/` directory recording every 3D-ized building in that administrative division:
  - `<region-dir>/building/index.json`
  - `<region-dir>/building/README.md`
  - `<region-dir>/building/<landmark-id>.json`
  - `<region-dir>/building/batch-lod2-buildings.json`
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List
from photo_quality import date_range, quality_status, recent_reference, two_year_cutoff

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTINENTS = {
    "asia",
    "europe",
    "north-america",
    "south-america",
    "africa",
    "oceania",
    "antarctica",
}

def inspect_glb_provenance(glb_path: Path) -> dict:
    raw = glb_path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    accessors = gltf.get("accessors", [])
    materials = [m.get("name", "unnamed") for m in gltf.get("materials", [])]

    verts = 0
    tris = 0
    prims = 0
    for mesh in gltf.get("meshes", []):
        for p in mesh.get("primitives", []):
            prims += 1
            pa = accessors[p["attributes"]["POSITION"]]
            verts += int(pa["count"])
            if "indices" in p:
                tris += int(accessors[p["indices"]]["count"]) // 3
            else:
                tris += int(pa["count"]) // 3

    return {
        "sha256": sha256,
        "bytes": len(raw),
        "vertices": verts,
        "triangles": tris,
        "primitives": prims,
        "materialSlots": materials,
        "generator": gltf.get("asset", {}).get("generator", "unknown"),
    }


def find_region_dirs(root: Path) -> List[Path]:
    found: List[Path] = []

    def walk(d: Path, depth: int) -> None:
        if depth > 6:
            return
        if (d / "manifest.json").exists():
            found.append(d)
            return
        for child in sorted(d.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if depth == 0 and child.name not in CONTINENTS:
                continue
            walk(child, depth + 1)

    walk(root, 0)
    return found


def write_json(path: Path, record: dict, timestamp_field: str | None = None) -> None:
    if path.exists():
        previous_text = path.read_text(encoding="utf-8")
        if timestamp_field:
            try:
                previous = json.loads(previous_text)
            except json.JSONDecodeError:
                previous = {}
            if (previous.get(timestamp_field) and
                    {k: v for k, v in previous.items() if k != timestamp_field} ==
                    {k: v for k, v in record.items() if k != timestamp_field}):
                record[timestamp_field] = previous[timestamp_field]
        text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
        if previous_text == text:
            return
    else:
        text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")


def sync_region_building_dir(region_dir: Path, now_iso: str, manifest_record: dict | None = None) -> dict:
    manifest_path = region_dir / "manifest.json"
    virtual_overlay = manifest_record is not None
    manifest = manifest_record if virtual_overlay else json.loads(manifest_path.read_text(encoding="utf-8"))
    region_id = manifest["id"]
    adcode = str(manifest.get("adcode") or region_dir.name)
    prefix = f"cn-{adcode}" if region_id.startswith("asia/china/") else adcode
    as_of = date.fromisoformat(now_iso[:10])

    b_dir = region_dir / "building"
    b_dir.mkdir(parents=True, exist_ok=True)

    # Ensure manifest.layers.buildingProvenance points to `building/index.json`
    layers = manifest.setdefault("layers", {})
    if layers.get("buildingProvenance") != "building/index.json":
        layers["buildingProvenance"] = "building/index.json"
        if not virtual_overlay:
            write_json(manifest_path, manifest)

    landmark_entries: List[dict] = []
    quality_counts = {"verified-recent": 0, "legacy-unverified": 0, "procedural": 0}
    verified_buildings = 0
    reg_rel = layers.get("landmarks")
    if reg_rel and (region_dir / reg_rel).exists():
        reg = json.loads((region_dir / reg_rel).read_text(encoding="utf-8"))
        for lm in reg.get("landmarks", []):
            bid = lm["id"]
            glb_file = region_dir / lm["file"]
            g_info = inspect_glb_provenance(glb_file)

            existing_rec_path = b_dir / f"{bid}.json"
            existing_record = {}
            existing_audit = {}
            if existing_rec_path.exists():
                try:
                    existing_record = json.loads(existing_rec_path.read_text(encoding="utf-8"))
                    existing_audit = existing_record.get("architecturalAudit") or {}
                except Exception:
                    existing_audit = {}

            # An explicitly dated, human/agent-reviewed dossier supersedes a
            # stale registry template or the historic curated defaults.
            audit = (existing_audit if existing_audit.get("photoReviewDate") else None) or lm.get("audit") or existing_audit or {
                "officialName": lm["name"],
                "officialNameEn": lm.get("nameEn", lm["name"]),
                "architect": lm.get("architect"),
                "structuralHeightM": lm.get("structuralHeightM", lm.get("heightM", 0)),
                "architecturalHeightM": lm.get("heightM", 0),
                "floors": lm.get("floors"),
                "structuralSystem": lm.get("structuralSystem"),
                "keyFeaturesVerified": lm.get("keyFeaturesVerified") or [],
                "modelAssumptions": ["模型与登记轮廓来自已有地理数据；建筑原型、细部与当前外观待实景核验。"],
                "nightLighting": lm.get("nightLighting") or {
                    "signature": "程序化夜间材质配色，真实灯光布置待核验",
                    "supportedModes": ["daily", "asian_games", "golden_gala", "cyber_pulse"],
                },
                "referenceSources": lm.get("referenceSources") or [
                    f"登记位置 ({lm['lon']:.5f}E, {lm['lat']:.5f}N)，建筑资料待补充。",
                ],
            }

            audit = dict(audit)
            if (audit.get("recentPhotoVerified") is True and not audit.get("photoReviewedSha256")
                    and existing_record.get("modelArtifact", {}).get("sha256") == g_info["sha256"]):
                audit["photoReviewedSha256"] = g_info["sha256"]
            if audit.get("recentPhotoVerified") is not True:
                # Preserve historic evidence without treating undated or old
                # images as current appearance evidence. An explicit current
                # verification claim is never silently repaired here: QA fails it.
                active = []
                historical = list(audit.get("historicalPhotoReferences") or [])
                unresolved = list(audit.get("unresolvedPhotoReferences") or [])
                for photo in audit.get("photoReferences") or []:
                    if recent_reference(photo, as_of):
                        active.append(photo)
                    else:
                        period = date_range(photo.get("captureDate")) if isinstance(photo, dict) else None
                        destination = historical if period and period[1] < two_year_cutoff(as_of) else unresolved
                        if photo not in destination:
                            destination.append(photo)
                audit["photoReferences"] = active
                audit["recentPhotoVerified"] = False
                if historical:
                    audit["historicalPhotoReferences"] = historical
                if unresolved:
                    audit["unresolvedPhotoReferences"] = unresolved
            status = quality_status(lm, audit, g_info["triangles"], as_of)
            tier = {"verified-recent": "LoD3-Hero", "legacy-unverified": "LoD3-Unverified", "procedural": "LoD2-Enhanced"}[status]
            quality_counts[status] += 1
            is_building = lm.get("countsTowardBuildingCoverage") is not False and str(lm.get("category", "")).lower() not in {"bridge", "ship", "vessel", "sculpture"}
            verified_buildings += int(status == "verified-recent" and is_building)
            same_geometry = existing_record.get("modelArtifact", {}).get("sha256") == g_info["sha256"]

            record = {
                "schemaVersion": "theworld.building-provenance/v1",
                "buildingId": f"{prefix}-{bid}",
                "slug": bid,
                "tier": tier,
                "qualityStatus": status,
                "regionId": region_id,
                "adcode": adcode,
                "name": lm["name"],
                "nameEn": lm.get("nameEn", lm["name"]),
                "category": lm.get("category", "landmark"),
                "location": {
                    "crs": "EPSG:4326",
                    "lon": lm["lon"],
                    "lat": lm["lat"],
                    "baseAltM": lm.get("baseAltM", 0.0),
                    "yawDeg": lm.get("yawDeg", 0.0),
                    "cutoutRadiusM": lm.get("cutoutRadiusM", 0.0),
                    "replacesOsmIds": lm.get("replacesOsmIds", []),
                },
                "architecturalAudit": audit,
                "modelArtifact": {
                    "file": lm["file"],
                    "regionPath": f"{region_id}/{lm['file']}",
                    **g_info,
                },
                "provenance": {
                    "author": lm.get("author", "TheWorld Contributors"),
                    "generator": lm.get("generator", "pipeline"),
                    "skill": ".agent/skills/craft-landmark-lod3/SKILL.md",
                    "license": lm.get("license", "TheWorld-Reciprocal-1.0 (Non-Commercial Default / >=50%-City Commercial Grant)"),
                    "commercialUsePolicy": "Unlocked upon completing >=50% of 1 Qualifying City (see LICENSE-COMMERCIAL-RECIPROCITY.md)",
                    "verifiedAt": (existing_record.get("provenance", {}).get("verifiedAt") or now_iso) if same_geometry else now_iso,
                },
            }
            write_json(existing_rec_path, record)

            landmark_entries.append(
                {
                    "buildingId": record["buildingId"],
                    "slug": bid,
                    "tier": tier,
                    "qualityStatus": status,
                    "name": record["name"],
                    "nameEn": record["nameEn"],
                    "lon": lm["lon"],
                    "lat": lm["lat"],
                    "heightM": audit.get("architecturalHeightM", lm.get("heightM", 0)),
                    "triangles": g_info["triangles"],
                    "bytes": g_info["bytes"],
                    "sha256": g_info["sha256"],
                    "nightModes": audit.get("nightLighting", {}).get("supportedModes", ["daily"]),
                    "recordFile": f"building/{bid}.json",
                    "glbFile": lm["file"],
                    "license": record["provenance"]["license"],
                }
            )
            print(f"  ✓ {region_id}/building/{bid}.json ({g_info['triangles']:,} tris)")

    batches_out: List[dict] = []
    low_rel = layers.get("buildings", {}).get("low")
    mid_rel = layers.get("buildings", {}).get("mid")
    if low_rel and mid_rel and (region_dir / low_rel).exists() and (region_dir / mid_rel).exists():
        low_info = inspect_glb_provenance(region_dir / low_rel)
        mid_info = inspect_glb_provenance(region_dir / mid_rel)
        stats = manifest.get("stats", {})
        b_count = stats.get("buildingsCount", 0)
        batch_rec = {
            "schemaVersion": "theworld.building-batch-provenance/v1",
            "batchId": f"{prefix}-osm-dsm-urban-buildings",
            "tier": "LoD1+LoD2-Batch",
            "regionId": region_id,
            "adcode": adcode,
            "name": f"{manifest['name']} {b_count:,} 栋开源矢量三维化建筑群",
            "nameEn": f"{manifest.get('nameEn', region_id)} {b_count:,} Open-Data 3D Buildings (LoD1 & LoD2)",
            "bounds": manifest["bounds"],
            "buildingCounts": {
                "lod1Total": b_count,
                "lod2WithLandmarkCutouts": stats.get("buildingsMidCount", b_count),
                "landmarkCutoutsExcluded": stats.get("landmarkCutouts", 0),
                "heightInferenceBreakdown": stats.get("heightSources", {}),
                "maxInferredHeightM": stats.get("maxBuildingHeightM", 0),
            },
            "sourceLineage": manifest.get("attribution", []),
            "artifacts": {
                "lod1": {"file": low_rel, **low_info},
                "lod2": {"file": mid_rel, **mid_info},
            },
            "verifiedAt": now_iso,
        }
        batch_path = b_dir / "batch-lod2-buildings.json"
        write_json(batch_path, batch_rec, "verifiedAt")
        batches_out.append(
            {
                "batchId": batch_rec["batchId"],
                "buildingsCount": b_count,
                "recordFile": "building/batch-lod2-buildings.json",
            }
        )

    stats = manifest.setdefault("stats", {})
    stats.update({
        "recentPhotoVerifiedLandmarksCount": quality_counts["verified-recent"],
        "recentPhotoVerifiedBuildingCount": verified_buildings,
        "legacyPhotoAuditPendingCount": quality_counts["legacy-unverified"],
        "proceduralLandmarksCount": quality_counts["procedural"],
    })
    if not virtual_overlay:
        write_json(manifest_path, manifest)
    ledger = {
        "schemaVersion": "theworld.building-index/v1",
        "regionId": region_id,
        "adcode": adcode,
        "name": manifest["name"],
        "nameEn": manifest.get("nameEn", region_id),
        "updatedAt": now_iso,
        "summary": {
            "heroLandmarksCount": quality_counts["verified-recent"],
            "registeredLandmarksCount": len(landmark_entries),
            "recentPhotoVerifiedBuildingCount": verified_buildings,
            "qualityCounts": quality_counts,
            "photoCaptureCutoff": two_year_cutoff(as_of).isoformat(),
            "batchBuildingsCount": manifest.get("stats", {}).get("buildingsCount", 0),
        },
        "landmarks": landmark_entries,
        "batches": batches_out,
    }
    write_json(b_dir / "index.json", ledger, "updatedAt")

    ledger_kind = "城市精修工作层建筑物" if virtual_overlay else "本行政区已 3D 化建筑物"
    publication_note = ("本目录是统一城市场景内的精修工作层，尚未作为独立 ready 行政区发布。"
                        if virtual_overlay else f"本目录随行政区块 `{region_id}`（行政区划代码 `{adcode}`）自包含分发。")
    readme_lines = [
        f"# `{region_id}/building/` — {ledger_kind}溯源与质量考证台账",
        "",
        publication_note + f"已登记资产 {len(landmark_entries)} 个，其中近期照片核验 {quality_counts['verified-recent']} 个、历史待核验 {quality_counts['legacy-unverified']} 个、程序化增强模型 {quality_counts['procedural']} 个。记录建筑原型资料、PBR 材质绑定、夜景灯效与 GLB SHA-256 校验摘要。",
        "",
        "## 文件清单",
        "",
        "- [`index.json`](./index.json) — 本行政区已 3D 化建筑总索引",
    ]
    for e in landmark_entries:
        height_label = f"{e['heightM']}m" if e.get("heightM") is not None else "高度待核实"
        readme_lines.append(
            f"- [`{e['slug']}.json`](./{e['slug']}.json) — **{e['name']}**（{height_label} · {e['triangles']:,} tris · `{e['qualityStatus']}` · `{e['license']}`）"
        )
    if batches_out:
        readme_lines.append(
            f"- [`batch-lod2-buildings.json`](./batch-lod2-buildings.json) — 本区块 {batches_out[0]['buildingsCount']:,} 栋 OSM+DSM 批量三维化建筑溯源档案"
        )
    readme_lines.extend(
        [
            "",
            "全局规范详见仓库 [`docs/BUILDING_PROVENANCE.md`](../../../../../../docs/BUILDING_PROVENANCE.md)。",
            "",
        ]
    )
    (b_dir / "README.md").write_text("\n".join(readme_lines), encoding="utf-8")
    print(f"✓ Synced region building provenance ledger: {region_id}/building/index.json ({len(landmark_entries)} LoD3 + {len(batches_out)} batch)")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync per-region building/ provenance dossiers.")
    parser.add_argument("--region-dir", default="", help="Optional specific region directory")
    args = parser.parse_args()

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dirs = [Path(args.region_dir).resolve()] if args.region_dir else find_region_dirs(REPO_ROOT)
    for rdir in dirs:
        sync_region_building_dir(rdir, now_iso)
    # Draft city overlays carry real asset dossiers without being published as
    # standalone ready administrative regions. Their release quotas are kept
    # explicit in overlay.json and the city refinement plan.
    from sync_city_landmark_overlays import sync_city_overlays
    for city_dir in sorted({r.parent for r in dirs}):
        sync_city_overlays(city_dir, now_iso, sync_region_building_dir)


if __name__ == "__main__":
    main()
