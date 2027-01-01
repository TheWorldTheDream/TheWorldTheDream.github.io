#!/usr/bin/env python3
"""Rebuild the S4 Xiaoshan airport toll canopy without occupying mapped lanes.

The OSM footprint and directed carriageway centerlines fix the site geometry.
The current roof/support dimensions and cabin positions are provisional design
estimates pending qualifying exterior photography or an engineering survey.
"""
from __future__ import annotations

import json
import math
import zipfile
from datetime import datetime, timezone

import numpy as np
import shapely as sh
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from build_region import LocalENU
from gltf_util import REPO_ROOT, MeshBuilder, write_glb
from sync_building_provenance import inspect_glb_provenance

REGION = REPO_ROOT / 'asia/china/zhejiang/hangzhou/xiaoshan'
RAW = REPO_ROOT / 'raw-sources/hangzhou/xiaoshan'
SLUG = 'hz-xs-refined-096-1067775585'
WAY_ID = 1067775585
ROAD_WAYS = [('154103686', '154103654'), ('606764853', '154103693')]
GENERATOR = 'pipeline/build_xiaoshan_toll_canopy.py'
LANE_CLEARANCE_MARGIN_M = 1.0
MIN_CLEARANCE_M = 6.0


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def point3(point, y):
    return (float(point[0]), float(y), float(point[1]))


def planar_box(center, across, along, width, depth):
    return Polygon([center + across * width/2 * a + along * depth/2 * b
                    for a, b in [(-1,-1), (1,-1), (1,1), (-1,1)]])


def roof_surface(mesh, polygon, y, upward):
    for triangle in sh.constrained_delaunay_triangles(polygon).geoms:
        xy = np.asarray(triangle.exterior.coords)[:3]
        edge1, edge2 = xy[1] - xy[0], xy[2] - xy[0]
        cross = edge1[0] * edge2[1] - edge1[1] * edge2[0]
        if (cross < 0) != upward:
            xy = xy[::-1]
        mesh.add_mesh(np.array([point3(p,y) for p in xy]), np.array([0,1,2]),
                      nor=np.tile([0,1 if upward else -1,0],(3,1)), uv=xy/4)


def canopy():
    registry = load(REGION/'landmarks/registry.json')
    entry = next(x for x in registry['landmarks'] if x['id'] == SLUG)
    local = LocalENU(entry['lon'], entry['lat'])
    base_alt = entry['baseAltM']
    with zipfile.ZipFile(RAW/'osm.zip') as source:
        doc = json.loads(source.read('xiaoshan/building.geojson'))
    feature = next(f for f in doc['features'] if f['properties']['osm_id'] == WAY_ID)
    polygon = Polygon([local.to_xz(*p) for p in feature['geometry']['coordinates'][0]])
    polygon = sh.orient_polygons(polygon, exterior_cw=True)
    source_roads = load(RAW/'airport-roads/source.json')['ways']
    network = load(RAW/'airport-roads/stage/roads/network.json')['ways']

    routes, protected = [], []
    for pair in ROAD_WAYS:
        coords = source_roads[pair[0]]['coords'] + source_roads[pair[1]]['coords'][1:]
        road = LineString([local.to_xz(*p) for p in coords])
        assert road.crosses(polygon)
        width = max(network[key]['widthM'] for key in pair)
        routes.append(road)
        protected.append(road.buffer(width/2 + LANE_CLEARANCE_MARGIN_M))
    road_envelope = unary_union(protected)
    max_road_alt = max(p[1] for pair in ROAD_WAYS for key in pair for p in network[key]['points'])
    # Preserve a conservatively estimated clear height relative to even the
    # highest point of either mapped approach, including outside the canopy.
    underside = math.ceil((max_road_alt - base_alt + MIN_CLEARANCE_M) * 10) / 10
    top = underside + 0.75

    metal = MeshBuilder('mat_metal_anodized_silver', base_color=(.83,.85,.85,1), metallic=.65)
    columns = MeshBuilder('mat_concrete_architectural', base_color=(.72,.72,.67,1), metallic=.05)
    cabin = MeshBuilder('mat_metal_anodized_silver', base_color=(.63,.66,.67,1), metallic=.4)
    glass = MeshBuilder('mat_glass_clear_structural', base_color=(.38,.47,.50,1))
    light = MeshBuilder('mat_led_accent_secondary', base_color=(.9,.89,.72,1), emissive=(.45,.42,.31))

    roof_surface(metal, polygon, top, True)
    roof_surface(metal, polygon, underside, False)
    boundary = np.asarray(polygon.exterior.coords)
    for a, b in zip(boundary[:-1], boundary[1:]):
        length = np.linalg.norm(b-a)
        metal.add_quad(point3(a,underside),point3(b,underside),point3(b,top),point3(a,top),
                       (0,0),(length/4,0),(length/4,.1875),(0,.1875))

    # The roof's long dimension spans the toll lanes; its short axis follows
    # the road direction. Two simple support rows preserve the open underside.
    rectangle = np.asarray(polygon.minimum_rotated_rectangle.exterior.coords)[:4]
    vectors = np.roll(rectangle,-1,axis=0)-rectangle
    lengths = np.linalg.norm(vectors,axis=1)
    across = vectors[np.argmax(lengths)] / max(lengths)
    along = np.array([-across[1],across[0]])
    center = np.array([polygon.centroid.x,polygon.centroid.y])
    span, depth = max(lengths), min(lengths)
    yaw = math.atan2(across[1],across[0])
    support_areas = []
    support_width = .82
    for offset in (-depth*.28,depth*.28):
        for cross in np.arange(-span/2+6,span/2-4,12):
            p = center + across*cross + along*offset
            support = planar_box(p,across,along,support_width,support_width)
            if not polygon.covers(support) or road_envelope.intersects(support):
                continue
            columns.add_box(p[0],(underside-2.5)/2,p[1],support_width,underside+2.5,support_width,
                            yaw=yaw,cap_bottom=True)
            support_areas.append(support)
    # Generic compact booths occupy only the shoulders of the two known
    # carriageways, outside the entire protected roadway envelopes.
    booth_areas = []
    for route in routes:
        midpoint = route.intersection(polygon).interpolate(.5,normalized=True)
        station = route.project(midpoint)
        p = np.array(midpoint.coords[0])
        a = np.array(route.interpolate(station-2).coords[0])
        b = np.array(route.interpolate(station+2).coords[0])
        heading = b-a
        heading /= np.linalg.norm(heading)
        normal = np.array([-heading[1],heading[0]])
        booth_yaw = math.atan2(normal[1],normal[0])
        for sign in (-1,1):
            for offset in (10.,12.,14.):
                q = p + normal * offset * sign
                outline = planar_box(q,normal,heading,1.6,3.2)
                if (not polygon.covers(outline) or road_envelope.intersects(outline)
                        or any(outline.distance(other)<.4 for other in support_areas+booth_areas)):
                    continue
                # Cabins sit at the approach road elevation. Thin pole
                # foundations extend below local ground; no full plaza plinth.
                floor = max_road_alt - base_alt
                cabin.add_box(q[0],(floor-2.5)/2,q[1],1.6,floor+2.5,3.2,yaw=booth_yaw,cap_bottom=True)
                cabin.add_box(q[0],floor+.60,q[1],1.6,1.20,3.2,yaw=booth_yaw,cap_bottom=True)
                glass.add_box(q[0],floor+1.70,q[1],1.54,1.0,3.14,yaw=booth_yaw,cap_bottom=True)
                cabin.add_box(q[0],floor+2.33,q[1],1.6,.26,3.2,yaw=booth_yaw,cap_bottom=True)
                booth_areas.append(outline)
                break

    # Minimal neutral under-canopy lighting sits flush above the clear envelope.
    for route in routes:
        p = np.array(route.intersection(polygon).interpolate(.5,normalized=True).coords[0])
        light.add_box(p[0],underside+.05,p[1],1.50,.10,.20,yaw=yaw,cap_bottom=True)

    assert support_areas
    assert not any(road_envelope.intersects(p) for p in support_areas + booth_areas)
    assert base_alt + underside - max_road_alt >= MIN_CLEARANCE_M
    stats = write_glb(REGION/entry['file'],[metal,columns,cabin,glass,light],SLUG)
    info = inspect_glb_provenance(REGION/entry['file'])
    sources = [f'https://www.openstreetmap.org/way/{WAY_ID}'] + [
        f'https://www.openstreetmap.org/way/{key}' for pair in ROAD_WAYS for key in pair]
    height_source = ('Procedural canopy clearance envelope; architectural height is unmeasured. '
                     'Underside is set 6 m above the highest provisional mapped approach-road elevation.')
    audit = {
        'officialName': entry['name'], 'officialNameEn': 'Hangzhou Xiaoshan Airport Toll Station',
        'architect':'未核实', 'architecturalHeightM': round(top,2), 'modelLocalTopM': round(top,2),
        'sourceFootprints':[{'sourceId':str(WAY_ID),'sourceUrl':sources[0],'heightM':round(top,2),
                            'heightSource':height_source,'baseAltM':base_alt,'additionalSources':sources[1:],
                            'originalHeightTag':None,'sourceLevels':None,
                            'sourceTags':feature['properties']}],
        'structuralSystem':'Mapped layer=1 toll-station outline represented as an open procedural shelter with discontinuous supports. Actual roof structure is unverified.',
        'keyFeaturesVerified':[
            f'OSM way/{WAY_ID}: named airport toll station, mapped building outline, layer=1, no height or floor-count tag.',
            'Mapped S4 inbound and outbound motorway centerlines physically cross the footprint. Their source way IDs and original cutout are preserved.',
            'Procedural full-roof model has no occupied wall or solid slab at roadway level. All support/cabin footprints avoid the complete road-width envelope and 1 m clearance margin.'
        ],
        'photoReferences':[], 'recentPhotoVerified':False, 'photoReviewDate':'2027-01-01',
        'referenceSources':sources,
        'modelingNotes':('No qualifying current exterior photograph or survey is available. Flat canopy, columns, cabin locations, material colors and lighting are provisional functional context. '
                         'The outward roof plan follows the complete OSM outline; the roof height is estimated for road passage. No detailed engineering identity is claimed.'),
        'nightLighting':{'signature':'Provisional low-emission underside fixtures, not surveyed.',
                         'supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
        'roadClearanceAudit':{'roads':[list(pair) for pair in ROAD_WAYS],
                              'preservedRoadSurfaceWidthsM':[max(network[k]['widthM'] for k in pair) for pair in ROAD_WAYS],
                              'lateralMarginM':LANE_CLEARANCE_MARGIN_M,
                              'maxApproachRoadAltitudeM':max_road_alt,
                              'roofUndersideAltitudeM':round(base_alt+underside,3),
                              'minimumModeledClearanceM':round(base_alt+underside-max_road_alt,3),
                              'supports':len(support_areas),'booths':len(booth_areas),
                              'roadEnvelopeIntersections':0}
    }
    entry.update(nameEn=audit['officialNameEn'], heightM=round(top,2), heightSource=height_source,
                 description='按OSM收费站屋面轮廓与实际进出机场高速中心线生成开放式程序化罩棚，保留全幅车辆通道；未核实实际罩棚高度、结构与外观。',
                 descriptionEn='Open procedural toll canopy following the mapped footprint and preserving the entire actual inbound and outbound motorway corridors. Roof height, supports and appearance remain provisional.',
                 generator=GENERATOR, audit=audit, stats=stats, triangles=stats['triangles'],
                 bytes=stats['bytes'], qualityTier='procedural-footprint', photoVerified=False)
    dossier_path=REGION/'building'/f'{SLUG}.json'
    dossier=load(dossier_path)
    dossier.update(nameEn=entry['nameEn'], architecturalAudit=audit)
    dossier['modelArtifact'].update(info)
    dossier['provenance'].update(generator=GENERATOR, verifiedAt=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
    save(dossier_path,dossier)
    save(RAW/'airport-roads/toll-canopy-registry-patch.json',entry)
    print(json.dumps({'stats':stats,'sha256':info['sha256'],'audit':audit['roadClearanceAudit']},indent=2))

if __name__=='__main__':
    canopy()
