#!/usr/bin/env python3
"""Bind six provisional Xiaoshan civic assets to the shared PBR library.

This is a material repair, not a photographic certification or a geometry
refinement. It reuses the existing surveyed footprints and builder geometry;
the binary geometry payload must remain byte-for-byte identical. The civic
builder now binds these materials directly; this helper migrates older assets.
"""
from __future__ import annotations

import hashlib
import json
import struct

from shapely.geometry import shape

import refine_xiaoshan_civic_landmarks as civic
from gltf_util import MATERIALS_DIR, write_glb


SLUGS = (
    "xiaoshan-civic-center",
    "kuahuqiao-canoe-museum",
    "wenyuan-academy-hall",
    "guali-cultural-sports-center",
    "xiaoshan-grand-theatre",
    "xianghu-yuewang-pavilions",
)
MATERIAL_REPLACEMENTS = {
    "charcoal-metal": "mat_metal_anodized_silver",
    "patinated-copper-joint": "mat_metal_champagne_bronze",
}


def binary_payload(data: bytes) -> bytes:
    json_length, chunk_type = struct.unpack_from("<II", data, 12)
    assert chunk_type == 0x4E4F534A
    offset = 20 + json_length
    binary_length, chunk_type = struct.unpack_from("<II", data, offset)
    assert chunk_type == 0x004E4942
    return data[offset + 8:offset + 8 + binary_length]


def main() -> None:
    source = json.loads(civic.GEOMETRY.read_text())["landmarks"]
    registry_path = civic.REGION / "landmarks/registry.json"
    registry = json.loads(registry_path.read_text())
    by_slug = {entry["id"]: entry for entry in registry["landmarks"]}
    for slug in SLUGS:
        path = civic.REGION / "landmarks" / f"{slug}.glb"
        original = path.read_bytes()
        footprints = {
            uid: shape(geometry)
            for uid, geometry in source[slug]["footprints"].items()
        }
        meshes = civic.BUILDERS[slug](footprints)
        changes = []
        for mesh in meshes:
            target = MATERIAL_REPLACEMENTS.get(mesh.name)
            if target is None:
                continue
            for channel in ("albedo", "normal", "orm"):
                assert (MATERIALS_DIR / target / f"{channel}.png").is_file()
            changes.append({"from": mesh.name, "to": target})
            mesh.name = mesh.material_id = target
            # The shared ORM already contains calibrated metallic/roughness
            # values. Preserve the dark copper/metal tint from the source.
            mesh.metallic = mesh.roughness = 1.0
        try:
            stats = write_glb(path, meshes, scene_name=slug)
            if binary_payload(original) != binary_payload(path.read_bytes()):
                raise ValueError(f"{slug}: material repair changed geometry")
        except BaseException:
            path.write_bytes(original)
            raise
        entry = by_slug[slug]
        entry["stats"] = stats
        entry["generator"] = "pipeline/repair_xiaoshan_civic_materials.py"
        dossier_path = civic.REGION / "building" / f"{slug}.json"
        dossier = json.loads(dossier_path.read_text())
        dossier["modelArtifact"].update(stats)
        dossier["provenance"]["generator"] = "pipeline/repair_xiaoshan_civic_materials.py"
        dossier["architecturalAudit"]["materialRepair"] = {
            "reviewDate": "2027-01-01",
            "generator": "pipeline/repair_xiaoshan_civic_materials.py",
            "replacements": changes,
            "geometryPayloadSha256": hashlib.sha256(binary_payload(original)).hexdigest(),
            "geometryUnchanged": True,
            "note": "临时材质改为全局共享PBR槽；建筑几何、照片核验状态和精修计数保持原分级。",
        }
        dossier_path.write_text(json.dumps(dossier, ensure_ascii=False, indent=2) + "\n")
        print(slug, json.dumps({"materials": changes, "triangles": stats["triangles"]}, ensure_ascii=False))
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
