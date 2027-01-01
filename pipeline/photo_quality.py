"""Shared policy for recent photographed architectural references."""

import calendar
import re
from datetime import date


def date_range(value):
    """Interpret a recorded capture date conservatively, including partial dates."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value):
        return None
    try:
        parts = [int(part) for part in value.split("-")]
        if len(parts) == 1:
            return date(parts[0], 1, 1), date(parts[0], 12, 31)
        if len(parts) == 2:
            return date(*parts, 1), date(*parts, calendar.monthrange(*parts)[1])
        day = date(*parts)
        return day, day
    except ValueError:
        return None


def two_year_cutoff(as_of):
    year = as_of.year - 2
    return as_of.replace(year=year, day=min(as_of.day, calendar.monthrange(year, as_of.month)[1]))


def recent_reference(reference, as_of):
    if not isinstance(reference, dict):
        return False
    period = date_range(reference.get("captureDate"))
    return bool(period and two_year_cutoff(as_of) <= period[0] <= period[1] <= as_of
                and str(reference.get("dateEvidence") or "").strip()
                and str(reference.get("descriptionUrl") or reference.get("url") or reference.get("source") or "").startswith("https://"))


CAMERA_VIEWS = {"ground", "elevated", "drone", "aircraft", "oblique-aerial", "external-camera", "interior"}


def camera_photo(reference):
    """A visually reviewed photograph, distinct from satellite/ortho imagery and renders."""
    return (isinstance(reference, dict) and reference.get("sourceType") == "camera-photo"
            and reference.get("viewType") in CAMERA_VIEWS)


def reviewed_photo_set(audit, as_of):
    review = date_range(audit.get("photoReviewDate"))
    photos = audit.get("photoReferences") or []
    return bool(audit.get("recentPhotoVerified") is True and review and review[0] == review[1] <= as_of
                and photos and any(camera_photo(photo) and photo["viewType"] != "interior" for photo in photos)
                and all(camera_photo(photo) and recent_reference(photo, as_of) and recent_reference(photo, review[0])
                                   and str(photo.get("observation") or "").strip()
                                   and str(photo.get("viewHeightEvidence") or "").strip() for photo in photos))


def quality_status(landmark, audit, triangles, as_of):
    if triangles < 5000 or landmark.get("qualityTier") == "procedural-footprint":
        return "procedural"
    height = audit.get("architecturalHeightM")
    if height is None:
        height = landmark.get("heightM", 0)
    is_building = landmark.get("countsTowardBuildingCoverage") is not False and str(landmark.get("category", "")).lower() not in {"bridge", "ship", "vessel", "sculpture"}
    if is_building and isinstance(height, (int, float)) and height >= 100 and triangles < 25000:
        return "legacy-unverified"
    if reviewed_photo_set(audit, as_of):
        return "verified-recent"
    return "legacy-unverified"
