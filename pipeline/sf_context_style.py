"""Deterministic, open-source San Francisco low-detail architectural palette.

The SF General Plan, Parkside historic context, and Sunset survey document
light-toned, tightly spaced 1–3 storey houses with flat and occasional pitched
roofs, stucco and painted wood. They describe streetscape tendencies, not the
colour or roof of each individual building. Explicit OSM colour/roof tags take
precedence, and all source height/level and reference heights remain intact.

https://generalplan.sfplanning.org/I5_Urban_Design.htm
https://archives.sfplanning.org/documents/4976-parkside-statement%20march%202008.pdf
https://sfplanning.s3.amazonaws.com/default/files/Preservation/sunset_survey/PicturesquePeriodRevivalHD.pdf
"""
from __future__ import annotations

import re

import numpy as np


NAMED_COLOURS = {
    "white": "#ffffff", "black": "#000000", "gray": "#808080", "grey": "#808080",
    "aqua": "#00ffff", "red": "#ff0000", "yellow": "#ffff00", "orange": "#ffa500",
    "salmon": "#fa8072", "purple": "#800080", "blue": "#0000ff", "brown": "#a52a2a",
    "green": "#008000", "beige": "#f5f5dc", "cream": "#fffdd0",
}


def linear_colour(code):
    """Parse an sRGB OSM colour into linear glTF vertex colour values."""
    value = str(code).strip().lower()
    value = NAMED_COLOURS.get(value, value)
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if not re.fullmatch(r"[0-9a-f]{6}", value):
        return None
    srgb = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in srgb)


def _palette(codes):
    return tuple(linear_colour(c) for c in codes.split())


# Weighted light cream, plaster, painted wood, muted pastel and warm-neutral
# combinations. A stable ID hash chooses a visual approximation by building.
HOUSE = _palette("#F1EEE6 #E7DED0 #E5E4E0 #EBCF9F #D0DDBF #E0C0BA #BDD3E6 #D8CEBC #F0E8D4 #B7CEBD #D5D9D6 #E9E4DD #D6C4E1 #BFD1C9 #E3E1D7 #F0EDE6")
STONE = _palette("#DBD8D0 #DAD5CA #BDBDBB #E2DFD7 #C8C1B4 #AEB9BE #CDC5B9 #E4DCD1")
BRICK = _palette("#B38D79 #A57462 #BA9888 #9D7766 #BF9F8D")
GLASS = _palette("#A7C1CE #8EA7B2 #C2D0D1 #8E9EA4 #A0B6BB #92A6AE")
INDUSTRY = _palette("#BBBDBE #D2CCC1 #A6B1B5 #CCC9C0 #A8AAAC")
FLAT_ROOF = _palette("#93918D #878989 #A2A29E #B5B1A7 #8E8B84 #ABA9A3 #777D80 #A9A8A4 #C0B9AC")
PITCHED_ROOF = _palette("#797771 #8F8A81 #6E747B #9A8372 #6F6F6C #917E72 #7F827F #A18C79 #AF8F78")

# City of Sydney locality statements and Heritage NSW describe sandstone,
# painted/rendered brick, slate and corrugated iron roofs in the inner city.
# These provide a streetscape prior for untagged buildings, not measured colours.
SYDNEY_HOUSE = _palette("#E4D9C3 #D3C2A8 #EEE7D6 #CDB89F #F0E2C5 #C4CFCE #D8C9B2 #DBC6AF #CEC4B4 #DDD4C2 #E2BDA6 #C4CBC4")
SYDNEY_STONE = _palette("#D4C5A9 #E2D4B7 #D8CBB4 #BDB7AA #C3C1BB #D5CDC1 #AEB8BA #B5A997")
SYDNEY_BRICK = _palette("#AA7564 #A06350 #B78D75 #B59D87 #C59377 #875F53")
SYDNEY_PITCHED_ROOF = _palette("#888D8C #747D80 #8D9696 #6B777B #9A584A #A56D54 #808282 #B47C60 #646E70")
SYDNEY_FLAT_ROOF = _palette("#858989 #A4A5A1 #7D8483 #ACAAA2 #B2AAA0 #94958D #B9B8AB")

HOUSES = {"yes", "house", "detached", "residential", "terrace", "apartments", "semidetached_house", "villa", "bungalow", "static_caravan", "houseboat"}
SHEDS = {"garage", "garages", "shed", "carport", "hut", "greenhouse", "service", "toilets", "kiosk", "cabin"}
WORKSHOPS = {"industrial", "warehouse", "manufacture", "transportation", "train_station", "parking", "hangar", "commercial", "retail"}


def calibrated_height(props, area, estimated, random, profile="san-francisco"):
    """Replace only otherwise undocumented typology height estimates.

    The conservative storey prior preserves the local roofline distribution;
    institutional, large multi-unit, and named non-residential properties keep
    the existing area/use estimate. No explicit or reference height is altered.
    """
    building = str(props.get("building") or "yes").lower()
    if building in SHEDS:
        return round(2.8 + 1.1 * random, 2) if area <= 150 else min(estimated, 5.0 + 1.0 * random)
    if profile == "sydney" and building == "terrace" and 35 <= area < 380:
        return round(6.4 + 3.6 * random, 2)
    if building in HOUSES and not (building == "yes" and props.get("name")):
        if area < 45:
            return round(2.8 + 1.2 * random, 2)
        if area < 100:
            return round(3.8 + 2.4 * random, 2)
        if area < 260:
            return round(6.2 + 3.4 * random, 2)
        if area < 480:
            return round(6.5 + 6.1 * random, 2)
    if building in WORKSHOPS and area < 140:
        return min(estimated, round(4.5 + 2.0 * random, 2))
    return estimated


def _choose(palette, random):
    return palette[min(len(palette)-1, int(random * len(palette)))]


def context_colours(props, area, height, random, override=None, profile="san-francisco"):
    building = str(props.get("building") or "yes").lower()
    material = str(props.get("building:material") or "").lower()
    house, stone, brick = (SYDNEY_HOUSE, SYDNEY_STONE, SYDNEY_BRICK) if profile == "sydney" else (HOUSE, STONE, BRICK)
    source_material = str((override or {}).get("facadeMaterial") or "") if (override or {}).get("reference") else ""
    tagged = next((rgb for c in str(props.get("building:colour") or "").split(";")
                   if (rgb := linear_colour(c)) is not None), None)
    if tagged is not None:
        facade, category = tagged, "taggedFacadeColour"
    elif "glass" in material or "glass_curtain" in source_material:
        facade, category = _choose(GLASS, random), "glassPalette"
    elif ("brick" in material and "wood" not in material and "stucco" not in material) or "brick" in source_material:
        facade, category = _choose(brick, random), "brickPalette"
    elif (profile == "sydney" and "stone" in material) or "office_stone" in source_material or building in {"civic", "government", "office", "school", "university", "church", "hospital", "museum", "hotel"} or height >= 22:
        facade, category = _choose(stone, random), "commercialStonePalette"
    elif building in WORKSHOPS or building in SHEDS or "metal" in material or "steel" in material:
        facade, category = _choose(INDUSTRY, random), "industrialPalette"
    elif (building in HOUSES and height <= 18 and area <= 620) or "wood" in material or "stucco" in material:
        facade, category = _choose(house, random), "residentialPalette"
    else:
        facade, category = _choose(stone, random), "commercialStonePalette"
    pitched = props.get("roof:shape") in {"gabled", "hipped", "pyramidal"}
    pitched_roofs, flat_roofs = (SYDNEY_PITCHED_ROOF, SYDNEY_FLAT_ROOF) if profile == "sydney" else (PITCHED_ROOF, FLAT_ROOF)
    tagged_roof = linear_colour(props.get("roof:colour", "")) if profile == "sydney" else None
    roof = tagged_roof or _choose(pitched_roofs if pitched else flat_roofs, (random * 1.61803398875) % 1)
    return facade, roof, category


def tagged_roof_plan(props, ring, height):
    """Generate only robust four-corner roofs explicitly tagged by OSM.

    Keep the source building top fixed; estimate eave/roof difference using
    the short width. No invented profile is applied to untagged buildings,
    intricate polygons, towers, or eaves too low for a defensible roof shape.
    """
    kind = props.get("roof:shape")
    if kind not in {"gabled", "hipped", "pyramidal"} or len(ring) != 4 or not 4 <= height <= 30:
        return None
    points = np.array(ring, dtype=float)
    edges = np.roll(points, -1, axis=0) - points
    lengths = np.linalg.norm(edges, axis=1)
    if min(lengths) < 2.2:
        return None
    ratios = lengths[:2] / lengths[2:]
    cosines = np.sum(edges * np.roll(edges, -1, axis=0), axis=1) / (lengths * np.roll(lengths, -1))
    cross = edges[:, 0] * np.roll(edges, -1, axis=0)[:, 1] - edges[:, 1] * np.roll(edges, -1, axis=0)[:, 0]
    if np.any(np.abs(cosines) > .30) or np.any((ratios < .72) | (ratios > 1.39)) or np.any(cross >= 0):
        return None
    long_side = int(np.argmax(lengths))
    points = np.roll(points, -long_side, axis=0)
    r0, r1 = (points[0]+points[3])/2, (points[1]+points[2])/2
    width = float((np.linalg.norm(points[1]-points[2]) + np.linalg.norm(points[3]-points[0]))/2)
    rise = min(height*.27, max(.6, min(2.7, width*.28)), height-2.4)
    if rise < .4:
        return None
    if kind == "hipped":
        axis = r1-r0
        length = float(np.linalg.norm(axis))
        ridge = length-width
        if ridge < .4:
            kind = "pyramidal"
        else:
            inset = width / (2*length)
            r0, r1 = r0+axis*inset, r1-axis*inset
    return {"kind": kind, "sourceKind": props["roof:shape"], "ring": points,
            "ridge": (r0, r1), "riseM": float(rise)}


def add_tagged_roof(mesh, plan, eave, top, facade_colour, roof_colour):
    """Create actual slope and gable facets while retaining one low primitive."""
    ring = [(x, eave, z) for x,z in plan["ring"]]
    ridge = [(x, top, z) for x,z in plan["ridge"]]

    def face(vertices, colour):
        positions = np.asarray(vertices, dtype=np.float32)
        indices = [0, 1, 2] if len(vertices) == 3 else [0, 1, 2, 0, 2, 3]
        mesh.add_mesh(positions, np.asarray(indices, dtype=np.uint32), uv=positions[:, [0,2]]/6, col=colour)

    if plan["kind"] == "pyramidal":
        x,z = plan["ring"].mean(axis=0)
        apex = (x, top, z)
        for i in range(4):
            face([ring[i], ring[(i+1)%4], apex], roof_colour)
    else:
        face([ring[0], ring[1], ridge[1], ridge[0]], roof_colour)
        face([ring[2], ring[3], ridge[0], ridge[1]], roof_colour)
        end_colour = facade_colour if plan["kind"] == "gabled" else roof_colour
        face([ring[1], ring[2], ridge[1]], end_colour)
        face([ring[3], ring[0], ridge[0]], end_colour)
