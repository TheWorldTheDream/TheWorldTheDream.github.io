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


def capture_range(photo):
    """Accept a bounded ISO interval only with independent evidence for both ends.

    A less precise year/month still expands to its full calendar range. A
    supplemental captureInterval must never narrow an uncertain year or
    modify the single-day photo review date.
    """
    if not isinstance(photo, dict):
        return None
    value = photo.get("captureDate")
    if not isinstance(value, str) or "/" not in value:
        return date_range(value)
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}/[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return None
    endpoints = value.split("/")
    sources = photo.get("captureBoundSources")
    if (photo.get("captureInterval") != endpoints or not isinstance(sources, list)
            or len(sources) != 2 or not all(isinstance(x, str) and x.startswith("https://") for x in sources)
            or sources[0] == sources[1]):
        return None
    start, end = map(date_range, endpoints)
    if start and end and start[0].year >= 100 and start[0] < end[0]:
        return start[0], end[0]
    return None


def recent_reference(reference, as_of):
    period = capture_range(reference)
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
