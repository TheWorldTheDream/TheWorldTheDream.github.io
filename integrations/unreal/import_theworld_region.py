"""Unreal Engine 5 Editor Automated Region Importer (`integrations/unreal/import_theworld_region.py`)

Imports a TheWorld administrative region (Terrain, Water, Roads, Low/Mid Buildings & LoD3 Landmarks)
directly into Unreal Engine 5 (UE 5.2 – 5.5+) using UE5's native Interchange glTF pipeline,
enables Nanite on architectural meshes, and places all actors at exact centimeter-accurate
world transforms (`1 m = 100 cm`, Left-Handed Z-Up: `+X` North, `+Y` East, `+Z` Up).

Alternative Zero-Import Runtime Streaming in UE5:
  Install "Cesium for Unreal", add a Blank 3D Tiles Tileset actor, and set its URL directly to:
  `https://<your-org>.github.io/theworld/asia/china/zhejiang/hangzhou/xiaoshan/tileset.json`

Usage inside Unreal Editor Python Console / Execute Python Script:
  import import_theworld_region
  import_theworld_region.import_region(
      region_dir="/path/to/theworld/asia/china/zhejiang/hangzhou/xiaoshan",
      content_dest="/Game/TheWorld/Hangzhou/Xiaoshan",
      lod="high",
      enable_nanite=True,
  )
"""

import json
from pathlib import Path

try:
    import unreal
except ImportError:
    unreal = None


def import_glb_to_content(glb_path: Path, dest_folder: str, asset_name: str, enable_nanite: bool = True):
    """Import a single .glb file via UE5 Interchange / AssetTools into Content Browser."""
    if unreal is None:
        raise RuntimeError("This script must be executed inside Unreal Editor's Python environment.")

    eae = unreal.EditorAssetLibrary
    full_asset_path = f"{dest_folder}/{asset_name}"
    if not eae.does_directory_exist(dest_folder):
        eae.make_directory(dest_folder)

    task = unreal.AssetImportTask()
    task.filename = str(glb_path.resolve())
    task.destination_path = dest_folder
    task.destination_name = asset_name
    task.replace_existing = True
    task.automated = True
    task.save = True

    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

    # Find imported StaticMesh assets and optionally enable Nanite for massive urban scenes
    imported = task.imported_object_paths or []
    static_meshes = []
    for obj_path in imported:
        asset = eae.load_asset(obj_path)
        if isinstance(asset, unreal.StaticMesh):
            if enable_nanite:
                nanite_settings = asset.get_editor_property("nanite_settings")
                nanite_settings.enabled = True
                asset.set_editor_property("nanite_settings", nanite_settings)
                eae.save_loaded_asset(asset)
            static_meshes.append(asset)

    if not static_meshes and eae.does_asset_exist(full_asset_path):
        asset = eae.load_asset(full_asset_path)
        if isinstance(asset, unreal.StaticMesh):
            static_meshes.append(asset)
    return static_meshes


def spawn_mesh_group(meshes, label: str, folder_path: str, loc_cm=(0.0, 0.0, 0.0), rot_pyr=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    subsys = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    location = unreal.Vector(float(loc_cm[0]), float(loc_cm[1]), float(loc_cm[2]))
    rotation = unreal.Rotator(float(rot_pyr[0]), float(rot_pyr[2]), float(rot_pyr[1]))  # Roll, Pitch, Yaw
    spawned = []
    for idx, sm in enumerate(meshes):
        actor = subsys.spawn_actor_from_class(unreal.StaticMeshActor, location, rotation)
        actor.set_actor_label(label if len(meshes) == 1 else f"{label}_{idx}")
        actor.set_folder_path(folder_path)
        actor.set_actor_scale3d(unreal.Vector(float(scale[0]), float(scale[1]), float(scale[2])))
        comp = actor.static_mesh_component
        comp.set_static_mesh(sm)
        comp.set_mobility(unreal.ComponentMobility.STATIC)
        spawned.append(actor)
    return spawned


def import_region(
    region_dir: str,
    content_dest: str = "/Game/TheWorld/Xiaoshan",
    lod: str = "high",
    enable_nanite: bool = True,
):
    rdir = Path(region_dir)
    eng_path = rdir / "engine-manifest.json"
    if not eng_path.exists():
        raise FileNotFoundError(
            f"Missing {eng_path}. Run `python3 pipeline/export_engine_package.py --region-dir {rdir}` first."
        )

    meta = json.loads(eng_path.read_text(encoding="utf-8"))
    layers = meta["baseLayers"]
    world_folder = f"TheWorld/{meta['regionId']}"

    is_low = lod.lower() == "low"
    is_high = lod.lower() == "high"

    layer_jobs = [
        ("Terrain", layers["terrain"]["low"] if is_low else layers["terrain"]["mid"], enable_nanite),
        ("Water", layers.get("water"), False),
        ("Roads", None if is_low else layers.get("roads"), False),
        ("Airfield", layers.get("airfield"), enable_nanite),
        ("Buildings", layers["buildings"]["low"] if is_low else layers["buildings"]["mid"], enable_nanite),
    ]

    with unreal.ScopedSlowTask(len(layer_jobs) + (len(meta["landmarks"]) if is_high else 0), "Importing TheWorld Region into UE5") as slow:
        slow.make_dialog(True)
        for name, rel, use_nanite in layer_jobs:
            if not rel:
                continue
            slow.enter_progress_frame(1, f"Importing {name} ({rel})")
            sms = import_glb_to_content(rdir / rel, f"{content_dest}/BaseLayers", name, enable_nanite=use_nanite)
            spawn_mesh_group(sms, f"TW_{name}", world_folder)

        if is_high:
            for lm in meta.get("landmarks", []):
                slow.enter_progress_frame(1, f"Importing LoD3 Landmark: {lm['nameEn']}")
                sms = import_glb_to_content(
                    rdir / lm["file"],
                    f"{content_dest}/Landmarks",
                    lm["id"].replace("-", "_"),
                    enable_nanite=enable_nanite,
                )
                ue_tf = lm["unreal"]
                spawn_mesh_group(
                    sms,
                    f"Landmark_{lm['id']}",
                    f"{world_folder}/Landmarks",
                    loc_cm=ue_tf["locationCm"],
                    rot_pyr=ue_tf["rotationPYRDeg"],
                    scale=ue_tf["scale"],
                )

    unreal.log(
        f"[TheWorld] Imported {meta['regionId']} into {content_dest}. "
        f"Set UE5 GeoReferencing Origin to Lon={meta['wgs84Origin']['lon']}, Lat={meta['wgs84Origin']['lat']}."
    )
