"""Pack the published PNGs without changing any texel or the original UVs."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    # These four families are used together for the first facade pass.
    "base": ["concrete_architectural", "facade_residential_modern", "glass_curtain_sky", "facade_office_stone"],
    "street": ["asphalt_road_lanes"],
    "detail": ["glass_clear_structural", "metal_anodized_silver", "metal_champagne_bronze", "foliage_canopy_lush"],
    "glass": ["glass_curtain_teal", "glass_curtain_gold", "glass_curtain_charcoal", "facade_retail_podium"],
    "housing": ["facade_residential_warm", "facade_residential_balcony", "facade_brick_academic", "facade_industrial_metal"],
    "roof": ["facade_jiangnan_whitewall", "roof_clay_tile_jiangnan", "shell_ptfe_perforated"],
    "plaza": ["stone_granite_plaza", "stone_travertine_warm"],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "assets" / "atlases")
    args = parser.parse_args()
    out = args.output
    catalog = json.loads((ROOT / "materials/catalog.json").read_text())
    sources = {item["id"]: list(item["files"].values()) for item in catalog["materials"]}
    sheets = []
    total = 0
    for name, names in GROUPS.items():
        files = [file for key in names for file in sources.pop("mat_" + key)]
        images = [Image.open(ROOT / file).convert("RGBA") for file in files]
        cell = images[0].width
        cols = math.ceil(math.sqrt(len(files)))
        rows = math.ceil(len(files) / cols)
        assert max(cols, rows) * cell <= 2048
        sheet = Image.new("RGBA", (cols * cell, rows * cell))
        for i, image in enumerate(images):
            assert image.size == (cell, cell)
            sheet.paste(image, (i % cols * cell, i // cols * cell))
        encoded = io.BytesIO()
        sheet.save(encoded, format="WEBP", lossless=True, quality=100, method=5, exact=True)
        data = encoded.getvalue()
        decoded = Image.open(io.BytesIO(data)).convert("RGBA")
        assert decoded.tobytes() == sheet.tobytes(), name
        digest = hashlib.sha256(data).hexdigest()
        filename = f"{name}-{digest[:16]}.webp"
        out.mkdir(parents=True, exist_ok=True)
        (out / filename).write_bytes(data)
        sources_digest = hashlib.sha256()
        for file in files:
            sources_digest.update((ROOT / file).read_bytes())
        sheets.append(dict(file=filename, cell=cell, columns=cols, sourcesSha256=sources_digest.hexdigest(),
                           tiles=[f.removeprefix("materials/") for f in files]))
        total += len(data)
        print(f"{name:8} {len(files):2} maps {len(data):7} bytes", flush=True)
    assert not sources, f"Unpacked materials: {list(sources)}"
    (out / "index.json").write_text(json.dumps({"version": 1, "sheets": sheets}, indent=2) + "\n")
    print(f"Verified {sum(len(group['tiles']) for group in sheets)} texture maps, {total} bytes in {len(sheets)} sheets")


if __name__ == "__main__":
    main()
