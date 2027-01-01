#!/usr/bin/env python3
"""Bake source-backed terrain details into a city overlay's ENU frame.

Site surfaces are terrain, present at every LOD. They are separate from hero
building queues and their exact mapped footprints cut the common base terrain.
No archaeological building reconstruction or refinement quota is implied.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import mapping, shape

from build_region import LocalENU
from compact_context_colors import unpack_glb
from gltf_util import MeshBuilder, write_glb, compute_vertex_normals
from sync_building_provenance import inspect_glb_provenance
from sync_city_landmark_overlays import overlay_manifests, read, save
from district_hydrology import _bary


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_arrays(path):
    doc, payloads = unpack_glb(path.read_bytes())
    if any(any(key in node for key in ('matrix', 'translation', 'rotation', 'scale')) for node in doc.get('nodes', [])):
        raise ValueError(f'{path}: site source transforms must be baked before city integration')
    def array(index):
        accessor = doc['accessors'][index]
        view = doc['bufferViews'][accessor['bufferView']]
        if view.get('byteStride') or accessor.get('sparse'):
            raise ValueError('Site surface source must use simple packed accessors')
        dtype = {5126: '<f4', 5125: '<u4', 5123: '<u2', 5121: 'u1'}[accessor['componentType']]
        width = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[accessor['type']]
        data = np.frombuffer(payloads[accessor['bufferView']], dtype=dtype,
                             count=accessor['count'] * width, offset=accessor.get('byteOffset', 0))
        data = data.reshape(accessor['count'], width)
        if accessor.get('normalized'):
            data = data.astype(float) / np.iinfo(np.dtype(dtype)).max
        return data
    return doc, array


def material_builder(material):
    name = material['name']
    if not name.startswith('mat_'):
        raise ValueError('Site surfaces must use canonical shared PBR materials')
    pbr = material.get('pbrMetallicRoughness', {})
    return MeshBuilder(name, material_id=name,
        base_color=tuple(pbr.get('baseColorFactor', [1, 1, 1, 1])),
        metallic=pbr.get('metallicFactor', 1), roughness=pbr.get('roughnessFactor', 1),
        normal_scale=material.get('normalTexture', {}).get('scale', 1),
        occlusion_strength=material.get('occlusionTexture', {}).get('strength', 1),
        emissive=tuple(material.get('emissiveFactor', [0, 0, 0])),
        double_sided=material.get('doubleSided', False), alpha_mode=material.get('alphaMode', 'OPAQUE'))


def bake_surface(folder, overlay, entry, ground, water_features=(), water_sampler=None, landcover=None):
    from vector_shoreline import _mesh
    path = folder / entry['sourceModelFile']
    doc, array = source_arrays(path)
    source_enu = LocalENU(entry['lon'], entry['lat'])
    target = overlay['origin']
    enu = LocalENU(target['lon'], target['lat'])
    a = math.radians(entry.get('yawDeg', 0))
    rotation = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    scale = np.array([enu.m_per_lon / source_enu.m_per_lon, 1,
                      enu.m_per_lat / source_enu.m_per_lat]) * entry.get('scale', 1)
    x, z = enu.to_xz(entry['lon'], entry['lat'])
    translation = np.array([x, entry['baseAltM'] - target.get('altM', 0), z])
    vertical_offset = float(entry.get('removeVerticalOffsetM', 0))
    primitives = [p for m in doc['meshes'] for p in m['primitives']]
    if len(primitives) != 2 or entry.get('topPrimitive', 0) != 0:
        raise ValueError('Terrain detail expects a top primitive and its ground skirt')
    top = primitives[0]
    attributes = top['attributes']
    positions = ((array(attributes['POSITION']).astype(float) @ rotation.T) * scale + translation).astype(np.float32)
    positions[:, 1] -= vertical_offset
    indices = array(top['indices']).reshape(-1, 3).astype(np.uint32)
    project = lambda ll: (ll - [enu.lon0, enu.lat0]) * [enu.m_per_lon, -enu.m_per_lat]
    inverse = lambda xy: xy / [enu.m_per_lon, -enu.m_per_lat] + [enu.lon0, enu.lat0]
    original_polygon = shape(entry['terrainFootprint'])
    source_polygon = sh.transform(original_polygon, project)
    wet = sh.union_all([sh.transform(shape(feature['geometry']), project)
                        for feature in water_features if shape(feature['geometry']).intersects(original_polygon)])
    wet = wet.intersection(source_polygon)
    def boundary_edges(ids):
        edges = np.vstack((ids[:, [0, 1]], ids[:, [1, 2]], ids[:, [2, 0]]))
        _, first, counts = np.unique(np.sort(edges, axis=1), axis=0, return_index=True, return_counts=True)
        return edges[first[counts == 1]]
    edge = boundary_edges(indices)
    boundary = np.unique(edge)
    positions[boundary, 1] = [ground.sample(*point) - target.get('altM', 0)
                              for point in inverse(positions[boundary][:, [0, 2]].astype(float))]
    deviation = float(np.max(sh.distance(sh.points(positions[boundary][:, [0, 2]].astype(float)), source_polygon.boundary)))
    if deviation > .002:
        raise ValueError('Derived site boundary moved more than 2mm from its source')
    if not wet.is_empty:
        original_triangles = positions[:, [0, 2]][indices].astype(float)
        tree = sh.STRtree(sh.polygons(original_triangles))
        dry = sh.difference(sh.polygons(original_triangles), wet)
        xz, ids = _mesh(dry)
        pair, distance = tree.query_nearest(sh.points(xz), return_distance=True, all_matches=False)
        rows, faces = pair
        if len(rows) != len(xz) or np.any(distance > .003):
            raise ValueError('Clipped site vertices escaped the source terrain TIN')
        elevations = np.empty(len(xz))
        weights = _bary(xz[rows], original_triangles[faces])
        elevations[rows] = np.sum(weights * positions[:, 1][indices][faces], axis=1)
        ll = inverse(xz.astype(float))
        base = np.array([ground.sample(*point) - target.get('altM', 0) for point in ll])
        water_distance = sh.distance(sh.points(xz), wet)
        blend = np.clip(water_distance / 28, 0, 1)
        elevations = base + (elevations - base) * blend
        if water_sampler is None:
            raise ValueError('Mapped water clipping requires the shared hydraulic stage')
        shore = water_distance < .003
        if np.any(shore):
            levels = water_sampler(ll[shore, 0], ll[shore, 1]) - target.get('altM', 0)
            elevations[shore] = np.maximum(base[shore], levels + .05)
        positions = np.insert(xz, 1, elevations, axis=1).astype(np.float32)
        indices = ids
    edge = boundary_edges(indices)
    outline = sh.build_area(sh.multilinestrings(positions[:, [0, 2]][edge].astype(float)))
    land_seam = source_polygon.boundary.difference(wet.buffer(.003)) if not wet.is_empty else outline.boundary
    if landcover is None:
        raise ValueError('Site terrain styling requires the same city landcover grid as base terrain')
    # Ground is not a tree canopy. Match the base terrain's biome semantics
    # and use core vertex-colour PBR outside the browser as well.
    grass = MeshBuilder('terrain_surface', use_vertex_color=True, metallic=.02, roughness=.92)
    ll = inverse(positions[:, [0, 2]].astype(float))
    cover = np.array([landcover.sample_nearest(*point) for point in ll])
    colors = np.tile([.25, .28, .30], (len(positions), 1))
    colors[cover == 10] = (.10, .30, .14)
    colors[np.isin(cover, [20, 30, 40])] = (.22, .36, .17)
    distance = sh.distance(sh.points(positions[:, [0, 2]]), source_polygon.boundary)
    blend = np.clip(distance / 55, 0, 1)
    blend = blend * blend * (3 - 2 * blend)
    colors = colors * (1 - blend[:, None]) + np.array([.22, .36, .17]) * blend[:, None]
    normals = compute_vertex_normals(positions, indices.ravel())
    # Keep the upward hemisphere on extremely thin but valid shoreline faces.
    aa, bb, cc = positions[indices].transpose(1, 0, 2)
    faces = np.cross(bb-aa, cc-aa)
    bad = (np.einsum('ij,ikj->ik', faces, normals[indices]) < 0).any(axis=1)
    normals[indices[bad]] = (0, 1, 0)
    grass.add_mesh(positions, indices.ravel(), nor=normals, uv=positions[:, [0, 2]] / 28, col=colors)
    soil = material_builder(doc['materials'][primitives[1]['material']])
    for i, j in edge:
        pa, pb = positions[i], positions[j]
        middle = (pa[[0, 2]] + pb[[0, 2]]) * .5
        is_water = not wet.is_empty and wet.boundary.distance(sh.Point(middle)) < .003
        if is_water:
            ll = inverse(np.array([pa[[0, 2]], pb[[0, 2]]], dtype=float))
            underside = water_sampler(ll[:, 0], ll[:, 1]) - 2 - target.get('altM', 0)
        else:
            underside = np.array([pa[1], pb[1]]) - 2.5
        soil.add_quad((pa[0],underside[0],pa[2]),(pb[0],underside[1],pb[2]),pb,pa)
    evidence = {'sourceFile':entry['sourceModelFile'],'sourceSha256':sha(path),
        'sourceOrigin':{'lon':entry['lon'],'lat':entry['lat'],'baseAltM':entry['baseAltM']},
        'targetOrigin':target,'maximumPlanBoundaryDeviationM':deviation,
        'removedVerticalOffsetM':vertical_offset,'mappedWaterAreaExcludedM2':float(wet.area),
        'surfaceStyle':{'material':'terrain_surface','biomeSource':'same city landcover grid as base terrain',
                        'boundaryBlendM':55,'browserShader':'shared city world-space terrain material',
                        'nativeMaterial':'Untextured vertex-colour PBR; no canopy leaf texture'},
        'landSeamGeometry':mapping(sh.transform(land_seam,inverse)),
        'boundaryMethod':'Preserve source posts; clip mapped water and retain its hydraulic bed, with source-ground shoreline blending and explicit site skirts. Match the actual detailed TIN on land-to-land seams.'}
    return [grass,soil],mapping(sh.transform(outline,inverse)),evidence


def compile_site_surfaces(city, ground, water_features=(), water_sampler=None, landcover=None):
    city = Path(city)
    for overlay in overlay_manifests(city):
        entries = overlay.get('siteSurfaces', [])
        if not entries:
            continue
        folder = city / overlay['id'].split('/')[-1]
        builders, records = [], []
        for entry in entries:
            if entry.get('countsTowardBuildingCoverage') is not False or not entry.get('requiresTerrainCutout'):
                raise ValueError('Site terrain must declare exact cutouts and zero building refinement credit')
            meshes, cutout, evidence = bake_surface(folder, overlay, entry, ground, water_features, water_sampler, landcover)
            entry['derivedTopPrimitive'] = len(builders) + entry.get('topPrimitive', 0)
            builders.extend(meshes)
            entry['terrainCutoutGeometry'] = cutout
            entry['terrainLandSeamGeometry'] = evidence.pop('landSeamGeometry')
            entry['derivedGeometry'] = evidence
            entry['sourceArtifact'] = inspect_glb_provenance(folder / entry['sourceModelFile'])
            records.append(entry)
        out = folder / 'site-surfaces/site-surface.glb'
        stats = write_glb(out, builders, scene_name='source-backed-site-terrain')
        artifact = {'file': 'site-surfaces/site-surface.glb', **inspect_glb_provenance(out)}
        for entry in records:
            entry['derivedArtifact'] = artifact
        overlay['layers']['siteSurface'] = artifact['file']
        overlay['layers']['siteSurfaceProvenance'] = 'building/site-surfaces.json'
        overlay['stats']['siteSurfacesCount'] = len(records)
        save(folder / 'building/site-surfaces.json', {
            'schemaVersion': 'theworld.site-surfaces-provenance/v1', 'regionId': overlay['id'],
            'countsTowardBuildingCoverage': False, 'artifact': artifact, 'surfaces': records,
            'method': 'Actual source-backed terrain; all LODs use one surface and exact base-terrain cutouts. Archaeological buildings are not reconstructed.'})
        save(folder / 'overlay.json', overlay)
        print('Site terrain surface', overlay['id'], stats, flush=True)
    return terrain_exclusions(city)


class SiteSurfaceSampler:
    """Sample the exact stored terrain-detail TIN, including boundary points."""
    def __init__(self, city):
        self.surfaces = []
        for overlay in overlay_manifests(Path(city)):
            if not overlay.get('siteSurfaces'):
                continue
            folder = Path(city) / overlay['id'].split('/')[-1]
            doc, array = source_arrays(folder / overlay['layers']['siteSurface'])
            primitives = [p for mesh in doc['meshes'] for p in mesh['primitives']]
            origin = overlay['origin']
            enu = LocalENU(origin['lon'], origin['lat'])
            for entry in overlay['siteSurfaces']:
                primitive = primitives[entry['derivedTopPrimitive']]
                vertices = array(primitive['attributes']['POSITION']).astype(float)
                indices = array(primitive['indices']).reshape(-1, 3)
                triangles = vertices[:, [0, 2]][indices]
                tree = sh.STRtree(sh.polygons(triangles))
                self.surfaces.append((shape(entry['terrainCutoutGeometry']), origin, enu,
                                      vertices[:, 1][indices], triangles, tree))

    def __call__(self, lon, lat):
        lon, lat = np.broadcast_arrays(lon, lat)
        ll = np.column_stack((lon.ravel(), lat.ravel()))
        result = np.full(len(ll), np.nan)
        for polygon, origin, enu, heights, triangles, tree in self.surfaces:
            # The caller's float32 projection can sit fractions of a millimetre
            # across the shared outline; extrapolate only that rounding margin.
            w, s, e, n = polygon.bounds
            mask = ((w - 3e-8 <= ll[:, 0]) & (ll[:, 0] <= e + 3e-8) &
                    (s - 3e-8 <= ll[:, 1]) & (ll[:, 1] <= n + 3e-8))
            rows = np.flatnonzero(mask)
            if not len(rows):
                continue
            points = (ll[rows] - [enu.lon0, enu.lat0]) * [enu.m_per_lon, -enu.m_per_lat]
            pair, distance = tree.query_nearest(sh.points(points), return_distance=True, all_matches=False)
            valid = distance <= .003
            if not np.any(valid):
                continue
            selected, faces = pair[:, valid]
            weights = _bary(points[selected], triangles[faces])
            result[rows[selected]] = np.sum(weights * heights[faces], axis=1) + origin.get('altM', 0)
        if not np.isfinite(result).all():
            raise ValueError('A base-terrain site seam lies outside its detailed replacement TIN')
        return result.reshape(lon.shape)


def terrain_exclusions(city):
    result = []
    for overlay in overlay_manifests(Path(city)):
        for entry in overlay.get('siteSurfaces', []):
            geometry = entry.get('terrainCutoutGeometry')
            if not geometry:
                raise ValueError('Compile site surfaces before cutting base terrain')
            result.append({'id': entry['id'], 'geometry': geometry, 'sourceFootprint': entry['terrainFootprint']})
    return result


def audit_site_surface_seams(city, manifest, maximum_gap_m=.001):
    """Read actual GLBs: no base top inside a cutout, <=1mm TIN seam."""
    city = Path(city)
    checks = []
    for overlay in manifest.get('landmarkOverlays', []):
        if not overlay.get('siteSurfaces'):
            continue
        folder = city / overlay['id'].split('/')[-1]
        site_doc, site_array = source_arrays(folder / overlay['layers']['siteSurface'])
        site_primitives = [p for mesh in site_doc['meshes'] for p in mesh['primitives']]
        target = overlay['origin']
        enu = LocalENU(target['lon'], target['lat'])
        project = lambda ll: (ll - [enu.lon0, enu.lat0]) * [enu.m_per_lon, -enu.m_per_lat]
        for entry in overlay['siteSurfaces']:
            polygon_wgs = shape(entry['terrainCutoutGeometry'])
            polygon = sh.transform(polygon_wgs, project)
            interior = polygon.buffer(-.003)
            top = site_primitives[entry['derivedTopPrimitive']]
            site_vertices = site_array(top['attributes']['POSITION']).astype(float)
            site_indices = site_array(top['indices']).reshape(-1, 3)
            triangles = site_vertices[:, [0, 2]][site_indices]
            heights = site_vertices[:, 1][site_indices]
            tree = sh.STRtree(sh.polygons(triangles))
            for tile in manifest['contextTiles']:
                if not polygon_wgs.intersects(sh.box(*tile['bounds'])):
                    continue
                source_origin = tile['origin']
                source_enu = LocalENU(source_origin['lon'], source_origin['lat'])
                for lod, uri in tile['layers']['terrain'].items():
                    doc, array = source_arrays(city / uri)
                    maximum, overlap, samples = 0., 0., 0
                    for mesh in doc['meshes']:
                        for primitive in mesh['primitives']:
                            vertices = array(primitive['attributes']['POSITION']).astype(float)
                            ll = vertices[:, [0, 2]] / [source_enu.m_per_lon, -source_enu.m_per_lat] + [source_enu.lon0, source_enu.lat0]
                            xz = project(ll)
                            ids = array(primitive['indices']).reshape(-1, 3)
                            faces = sh.polygons(xz[ids])
                            candidates = sh.intersects(faces, interior) & (sh.area(faces) > 1e-8)
                            if np.any(candidates):
                                overlap += float(np.sum(sh.area(sh.intersection(faces[candidates], interior))))
                            land_seam = sh.transform(shape(entry.get('terrainLandSeamGeometry', entry['terrainCutoutGeometry'])), project)
                            mask = sh.dwithin(land_seam, sh.points(xz), .003)
                            points = xz[mask]
                            if not len(points):
                                continue
                            pair, distance = tree.query_nearest(sh.points(points), return_distance=True, all_matches=False)
                            rows, selected = pair
                            if np.any(distance > .003):
                                raise ValueError('A site seam is absent from the actual detailed TIN')
                            weights = _bary(points[rows], triangles[selected])
                            expected_y = np.sum(weights * heights[selected], axis=1)
                            actual_y = vertices[mask, 1][rows] + source_origin.get('altM', 0) - target.get('altM', 0)
                            gap = np.hypot(distance, actual_y - expected_y)
                            maximum = max(maximum, float(np.max(gap)))
                            samples += len(rows)
                    if overlap > 1e-4:
                        raise ValueError(f'{entry["id"]} {uri}: {overlap:.6f}m² of duplicate base terrain inside its exact cutout')
                    if not samples or maximum > maximum_gap_m:
                        raise ValueError(f'{entry["id"]} {uri}: missing/excessive actual TIN seam {maximum:.6f}m')
                    checks.append({'site': entry['id'], 'baseTerrain': uri, 'lod': lod,
                                   'boundarySamples': samples, 'maximumGapM': maximum,
                                   'interiorDuplicateAreaM2': overlap})
    result = {'schemaVersion': 'theworld.site-surface-seams/v1',
              'method': 'Read both actual serialized base-terrain LODs and the persistent site-surface TIN. Every base seam point is compared with the detailed triangle plane. Reject duplicate base terrain more than 3mm inside the cutout; preserve the 1mm 3D seam gate.',
              'maximumAllowedGapM': maximum_gap_m,
              'maximumGapM': max((c['maximumGapM'] for c in checks), default=0), 'checks': checks}
    save(city / 'metro/site-surface-seam-audit.json', result)
    print('Site-surface terrain seams:', len(checks), 'checks; maximum', result['maximumGapM'] * 1000, 'mm', flush=True)
    return result
