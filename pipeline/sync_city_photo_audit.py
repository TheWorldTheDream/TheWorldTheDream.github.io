#!/usr/bin/env python3
"""Summarize the photo references and landmark coverage of a completed city."""

import argparse
import json
import math
from pathlib import Path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def photo_url(photo):
    if isinstance(photo, str):
        return photo if photo.startswith(("http://", "https://")) else None
    if isinstance(photo, dict):
        for key in ("descriptionUrl", "sourceUrl", "source", "page", "url", "photoUrl", "originalUrl", "imageUrl", "image", "thumbUrl"):
            value = photo.get(key)
            if isinstance(value, str) and value.startswith(("https://", "http://")):
                return value
    return None


def documented_agl(photo):
    """Retain explicitly stated heights above ground; never convert ASL here."""
    if not isinstance(photo, dict) or not photo_url(photo):
        return None
    for key in ("estimatedAGLM", "cameraHeightAGLM", "heightAboveGroundM", "heightAGLM", "cameraAglM", "cameraAGLM", "aglM"):
        value = photo.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 100:
            return {
                "url": photo_url(photo), "statedAGLM": value, "sourceField": key,
                "viewpoint": photo.get("viewpoint", photo.get("cameraView")),
                "heightEvidence": photo.get("altitudeEvidence", photo.get("heightEvidence", photo.get("viewHeightEvidence"))),
            }
    return None


def sync_city(city_dir):
    metro = read_json(city_dir / "metro.json")
    destination = city_dir / "photo-audit.json"
    previous = read_json(destination) if destination.exists() else {}
    districts = []
    photo_urls = set()
    references = 0
    with_photos = 0
    current_references = 0
    current_verified = 0
    low_height_evidence = {}
    tall_model_triangles = {}
    for region_id in metro["districts"]:
        slug = region_id.rsplit("/", 1)[-1]
        region_dir = city_dir / slug
        manifest = read_json(region_dir / "manifest.json")
        registry = read_json(region_dir / manifest["layers"]["landmarks"])
        landmarks = []
        for landmark in registry["landmarks"]:
            dossier_path = region_dir / "building" / (landmark["id"] + ".json")
            dossier = read_json(dossier_path)
            audit = dossier["architecturalAudit"]
            if landmark.get("tallBuildingRank") is not None:
                tall_model_triangles[landmark["tallBuildingRank"]] = dossier.get("modelArtifact", {}).get("triangles")
            photos = audit.get("photoReferences") or []
            historical = audit.get("historicalPhotoReferences") or []
            unresolved = audit.get("unresolvedPhotoReferences") or []
            all_photos = photos + historical + unresolved
            refs = audit.get("referenceSources") or []
            urls = {url for photo in all_photos if (url := photo_url(photo))}
            photo_urls.update(urls)
            for photo in all_photos:
                if evidence := documented_agl(photo):
                    low_height_evidence[evidence["url"]] = evidence
            references += len(all_photos)
            with_photos += bool(all_photos)
            current_references += len(photos)
            current_verified += dossier.get("qualityStatus") == "verified-recent"
            landmarks.append({
                "id": landmark["id"],
                "name": landmark.get("name"),
                "nameEn": landmark.get("nameEn"),
                "heightM": landmark.get("heightM"),
                "category": landmark.get("category"),
                "tallBuildingRank": landmark.get("tallBuildingRank"),
                "sourceFootprintIds": landmark.get("replacesOsmIds", []),
                "dossierFile": dossier_path.relative_to(city_dir).as_posix(),
                "modelFile": (region_dir / landmark["file"]).relative_to(city_dir).as_posix(),
                "photoReferences": photos,
                "historicalPhotoReferences": historical,
                "unresolvedPhotoReferences": unresolved,
                "qualityStatus": dossier.get("qualityStatus", "legacy-unverified"),
                "referenceSources": refs,
                "keyFeaturesVerified": audit.get("keyFeaturesVerified", []),
                "modelAssumptions": audit.get("modelAssumptions", audit.get("modelingNotes", [])),
            })
        stats = manifest["stats"]
        building_landmarks = stats.get("landmarkBuildingsCount", len(landmarks))
        districts.append({
            "id": region_id,
            "name": manifest["name"],
            "buildingFootprints": stats["buildingsCount"],
            "buildingLandmarks": building_landmarks,
            "otherLandmarks": len(landmarks) - building_landmarks,
            "coveragePercent": 100 * building_landmarks / max(1, stats["buildingsCount"]),
            "landmarks": landmarks,
        })
    stats = metro["stats"]
    result = {
        "schemaVersion": "theworld.city-photo-audit/v1",
        "cityId": metro["id"],
        "scope": "Source references recorded by each building modeling team across the detailed blocks in metro.json.",
        "method": "Collect the actual architectural dossier references and observations without copying source photographs or inferring flight heights.",
        "summary": {
            "districts": len(districts),
            "registeredLandmarks": stats["landmarksCount"],
            "recentPhotoVerifiedLandmarks": current_verified,
            "currentDatedPhotoReferenceRecords": current_references,
            "buildingLandmarks": stats.get("landmarkBuildingsCount", stats["landmarksCount"]),
            "registeredModelsWithPhotoReferences": with_photos,
            "photoReferenceRecords": references,
            "distinctPhotoReferenceUrls": len(photo_urls),
        },
        "cameraAltitudeEvidence": {
            "method": "Unique source photographs with an explicitly recorded numeric above-ground height at or below 100m. Includes approximate or bounded observations where the source dossier says so; these are not necessarily drone photographs or calibrated measurements.",
            "atOrBelow100m": list(low_height_evidence.values()),
        },
        "metropolitanContext": {
            "candidateFootprints": stats.get("inputFootprints", stats["buildingsCount"]),
            "validCompiledBuildingFootprints": stats["buildingsCount"],
            "detailedBuildingFootprints": stats["districtFootprints"],
            "buildingLandmarkCoveragePercent": 100 * stats.get("landmarkBuildingsCount", stats["landmarksCount"]) / max(1, stats["buildingsCount"]),
            "basis": "All compiled buildings in the continuous city extent, distinct from the coverage requirement for each detailed block.",
        },
        "altitudePolicy": previous.get("altitudePolicy", "Prefer elevated real cameras and documented drone height at or below 100 m AGL. GPS altitude above sea level is not flight height. Unverified heights remain unknown."),
        "districts": districts,
    }
    for key in ("terrainEvidence", "outsidePilotDroneReferences", "localRenderChecks"):
        if key in previous:
            result[key] = previous[key]
    inventory = city_dir / "tall-building-inventory.json"
    if inventory.exists():
        tall = read_json(inventory)
        ranks = {lm["tallBuildingRank"] for d in districts for lm in d["landmarks"] if lm["tallBuildingRank"] is not None}
        result["tallBuildingCoverage"] = {"inventory": inventory.name, "thresholdM": tall["thresholdM"], "confirmedBuildings": tall["count"], "registeredRanks": len(ranks)}
        measured_triangles = [count for count in tall_model_triangles.values() if isinstance(count, int) and count > 0]
        if measured_triangles:
            result["tallBuildingCoverage"]["modelTriangleRange"] = [min(measured_triangles), max(measured_triangles)]
            result["tallBuildingCoverage"]["modelsAtLeast25000Triangles"] = sum(count >= 25000 for count in measured_triangles)
        if "completedCount" in tall:
            result["tallBuildingCoverage"]["completedBuildings"] = tall["completedCount"]
            result["tallBuildingCoverage"]["toppedOutUnderConstruction"] = tall["toppedOutCount"]
        level_review = city_dir / "tall-building-level-review.json"
        if level_review.is_file():
            reviewed = read_json(level_review)
            result["tallBuildingCoverage"]["levelOnlyReview"] = {"file": level_review.name,
                **{key: reviewed[key] for key in ("sourceCount", "independentSites", "belowThreshold",
                   "unconfirmedConstruction", "unconfirmedHeight", "additionalConfirmedTowers")}}
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{destination}: {len(districts)} districts, {stats['landmarksCount']} landmarks, {references} photo references")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city-dir", type=Path, required=True)
    args = parser.parse_args()
    sync_city(args.city_dir)


if __name__ == "__main__":
    main()
