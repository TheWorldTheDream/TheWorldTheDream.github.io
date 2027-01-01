# China building ownership audit

Run the two standard-library checks from the repository root. The second checks published registries, hashes colocated model files, and writes the result under `raw-sources/china-audit/registrations.json`.

```sh
python3 pipeline/test_building_footprints.py
python3 pipeline/audit_building_registrations.py --strict
```

With the original district archives, NumPy, Shapely 2 and the region compiler dependencies installed, run the following checks. The first compares SHA-256, source geometry, the recorded pre-merge vertical intervals in `china_footprint_review.json`, and the district component ledgers. The second reproduces compiler eligibility, checks ownership in the Shanghai and Chongqing metro variants and writes `raw-sources/china-audit/footprint-audit.json`. A city filter such as `--city hangzhou` limits the second check and replaces that local report.

```sh
python pipeline/audit_china_footprints.py --verify-review
python pipeline/audit_china_footprints.py --strict
```

## Interpreting the result

The 2027-01-01 snapshot covers 10 cities and 88 districts. These counts describe district packages as published individually. The source census includes repeated district coverage managed by the metro viewers.

| Check | Count |
| --- | ---: |
| Eligible source polygons across all district packages | 248,455 |
| Polygons represented by landmarks at close range | 19,856 |
| Registered landmark models, including non-building landmarks | 19,543 |
| Confirmed duplicate registrations remaining | 0 |
| District manifest count mismatches | 0 |
| Unresolved high-overlap pairs between districts of the same city | 0 |
| Verified omissions in the Shanghai / Chongqing city views | 48 / 11 |
| Same-district candidates with exterior intersection over union ≥ 0.80 | 319 |
| Pairs in separate city packages with exterior intersection over union ≥ 0.80 | 3,352 |

A physical tower may have more than one source record. The review ledger records 24 retired copies of the same shaft. The city-wide compiler skips a previously reviewed copy only if its original remains and the two traces still match. Hangzhou and Yuexiu also have `building/references/landmark-components.json` recording 17 source components represented by larger landmarks. The paired Guangzhou PICC ways keep their original vertical relationship, a five-storey base and a tower with minimum level five and 26 levels overall. Their heights use a 3.8 m office storey estimate.

The strict registration gate requires at least 90% overlap of the shorter above-ground interval and either a reviewed shaft pair or identical model bytes at the same pose. Different tower-part IDs avoid automatic consolidation. The source check also stops on an invalid metro owner. Shared boundaries, close anchors, a shared podium, missing height, or an intersection alone do not trigger deletion.

Unresolved candidates remain visible in the source report. Nine of the 319 same-district pairs have two different landmark owners. Several are tagged at different levels, including the multi-storey retail complex in Sha Tin. North District ways 208971150 and 1329675140 share an exterior but differ in function and vertical tags. Their respective heights are unconfirmed, so both remain. The separate-city pairs consist of 2,814 Zhuhai/Macau, 398 Guangzhou/Shenzhen, and 140 Shenzhen/Hong Kong overlaps. City views have independent loading and ownership. If combined in one viewer they need a cross-city ownership pass.

The registration report also lists four nearby or shared-source cases for review. One is the industrial museum and the steel migration workshop in Dadukou, which share a parcel ID and have anchors about 50 m apart. Three pairs have nearly coincident anchors in Tianhe, Yuexiu and Kowloon City. Their source labels or vertical spans differ. The polygon scan uses source exteriors and declared vertical metadata, so it cannot rule out every possible mesh intersection. Unmatched replacement IDs can include prior aliases, filtered underground elements or sources outside the current package.

## Scoped rebuilds

The migration command defaults to a dry run over the reviewed shaft pairs. On the original, verified pre-merge snapshot, adding `--apply` archives superseded files under `raw-sources/china-audit/superseded`, retains both source identifiers on the surviving landmark, and updates the affected assets. No raw archive is committed. For an already corrected registry, use a layer-only rebuild. It retains registration, terrain, roads and water and recomputes the building statistics and build ID.

```sh
python pipeline/repair_china_footprints.py
python pipeline/repair_china_footprints.py --layers-only --district xiaoshan binjiang xihu shangcheng --workers 3 --apply
```

The district ledgers under `building/references/footprint-ownership.json` identify eliminated background traces and the retained owner. Complete standard provenance, catalog, engine and validation steps after a rebuild. The Shanghai and Chongqing metro packages use their own variant builders.
