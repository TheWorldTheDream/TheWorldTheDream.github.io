"""Footprint-aligned high-rise facades using the shared four-channel PBR library.

The profile is an architectural observation or an explicitly identified typology
estimate. No photographic pixels are mapped onto the building. Glass is recessed
behind modeled frames, and floor/bay spacing follows the available height data.
"""
from __future__ import annotations

import math
import numpy as np
from gltf_util import MeshBuilder

GLASS_TINTS = {
    "sky": (.75, .89, 1.0), "teal": (.66, .85, .91),
    "charcoal": (.47, .61, .73), "gold": (.94, .82, .61),
    "neutral": (.83, .87, .90),
}


def make_builders():
    return {key: MeshBuilder(material, material_id=material, use_vertex_color=True)
            for key, material in {
                "glass": "mat_glass_clear_structural",
                "stone": "mat_stone_travertine_warm",
                "concrete": "mat_concrete_architectural",
                "silver": "mat_metal_anodized_silver",
                "bronze": "mat_metal_champagne_bronze",
            }.items()}


def scale_ring(ring, factor, center):
    return center + (ring - center) * factor


def cap(builder, ring, triangles, elevation, color):
    positions = np.column_stack((ring[:, 0], np.full(len(ring), elevation), ring[:, 1]))
    builder.add_mesh(positions, np.asarray(triangles, dtype=np.uint32).reshape(-1),
                     nor=np.tile([0, 1, 0], (len(ring), 1)), uv=ring / 6, col=color)


def quad(builder, a, b, c, d, color, tile=4):
    # Physical-size UVs, including the recessed sides and horizontal bands.
    u = max(.01, math.dist(a, b)) / tile
    v = max(.01, math.dist(a, d)) / tile
    builder.add_quad(a, b, c, d, (0, v), (u, v), (u, 0), (0, 0), color=color)


def prism(builder, roof, ring, triangles, bottom, top, color, roof_color):
    if top <= bottom:
        return
    for i, a in enumerate(ring):
        b = ring[(i + 1) % len(ring)]
        if math.dist(a, b) < .15:
            continue
        quad(builder, (a[0], bottom, a[1]), (b[0], bottom, b[1]),
             (b[0], top, b[1]), (a[0], top, a[1]), color, 6)
    cap(roof, ring, triangles, top, roof_color)


def facade_segment(builders, ring_bottom, ring_top, low, high, floors, profile, phase):
    """Model true facade relief along each polygon edge, including tapering edges."""
    if high - low < .3:
        return
    kind = profile["kind"]
    residential = kind in {"residential", "residential-glass"}
    masonry = kind in {"residential", "stone-office"}
    frame = builders["stone" if masonry else profile.get("frameMaterial", "silver")]
    glass, metal, concrete = builders["glass"], builders["silver"], builders["concrete"]
    glass_tint = np.asarray(GLASS_TINTS[profile.get("glassTint", "sky")])
    wall_tint = tuple(profile.get("wallTint", (.88, .84, .79))) if masonry else (.88, .91, .94)
    if profile.get("frameMaterial") == "bronze" and not masonry:
        wall_tint = (.91, .84, .74)
    recess = .52 if kind == "residential" else .36 if masonry else .16
    floor_height = (high - low) / max(1, floors)
    spandrel_fraction = .25 if masonry else .12 if residential else .105
    floor_pier = .21 if masonry else .065
    context_detail = profile.get("contextDetail", False)
    bay_width = 3.4 if residential else 2.8
    bands = profile.get("mechanicalBands", [])
    total_height = profile.get("modelHeightM", high - low)
    base = profile.get("groundM", low)
    # A physical frame is built once per bay as a longitudinal pier. Window
    # panes and horizontal spandrels are separated at every actual floor.
    for edge, a in enumerate(ring_bottom):
        j = (edge + 1) % len(ring_bottom)
        b, a_top, b_top = ring_bottom[j], ring_top[edge], ring_top[j]
        dx, dz = b - a
        length = math.hypot(dx, dz)
        if length < .18:
            continue
        normal = np.array([-dz, dx]) / length
        bays = max(1, round(length / bay_width))
        bay = 1 / bays
        pier = min(bay * .42, bay * floor_pier)
        def point(u, y, d=0):
            f = (y - low) / (high - low)
            p = (a * (1-u) + b * u) * (1-f) + (a_top * (1-u) + b_top * u) * f + normal * d
            return (float(p[0]), y, float(p[1]))

        def surface(builder, u0, u1, y0, y1, depth, color):
            if u1 - u0 < 1e-5 or y1-y0 < .015:
                return
            quad(builder, point(u0,y0,depth), point(u1,y0,depth), point(u1,y1,depth), point(u0,y1,depth), color)

        def strip(builder, u0, u1, y0, y1, outer, inner, color, vertical=False):
            if u1-u0 < 1e-5 or y1-y0 < .015:
                return
            surface(builder,u0,u1,y0,y1,outer,color)
            # The edge of a recessed pane has real reveal depth.
            if vertical:
                quad(builder,point(u0,y0,inner),point(u0,y0,outer),point(u0,y1,outer),point(u0,y1,inner),color)
                quad(builder,point(u1,y0,outer),point(u1,y0,inner),point(u1,y1,inner),point(u1,y1,outer),color)
            else:
                quad(builder,point(u0,y1,outer),point(u1,y1,outer),point(u1,y1,inner),point(u0,y1,inner),color)
                quad(builder,point(u0,y0,inner),point(u1,y0,inner),point(u1,y0,outer),point(u0,y0,outer),color)

        for k in range(bays + 1):
            u0, u1 = max(0, k*bay - pier/2), min(1,k*bay + pier/2)
            strip(frame,u0,u1,low,high,.025,-recess,wall_tint,True)
        if context_detail:
            # A single recessed pane for each vertical bay is sufficient in the
            # streamed metropolitan layer; real floor courses still separate it.
            for k in range(bays):
                u0,u1=k*bay+pier/2,(k+1)*bay-pier/2
                shade=.94+.06*math.sin(phase+edge*.61+k*.54)
                surface(glass,u0,u1,low,high,-recess,tuple(np.clip(glass_tint*shade,.1,1)))
        for n in range(floors):
            y0 = low+n*floor_height
            y1 = low+(n+1)*floor_height
            sill = y0+floor_height*spandrel_fraction
            band = any(abs(((y0+y1)/2-base)/total_height-v) <= floor_height/total_height*.56 for v in bands)
            if band:
                # Documented refuge/mechanical courses use darkened metallic
                # slats, rather than an invented emissive ring.
                surface(metal,0,1,y0,y1,.025,(.36,.40,.44))
                for fraction in (.26,.52,.78):
                    sy=y0+(y1-y0)*fraction
                    strip(metal,0,1,sy,sy+.10,.09,.025,(.55,.60,.64))
                continue
            strip(frame,0,1,y0,sill,0,-recess,wall_tint)
            for k in range(bays):
                u0,u1=k*bay+pier/2,(k+1)*bay-pier/2
                # Coherent multi-floor glazing variation, no colored checkerboard.
                shade = .92 + .08*math.sin(phase+edge*.61+k*.54+n//5*.47)
                tint = tuple(np.clip(glass_tint*shade, .1, 1))
                if not context_detail:
                    surface(glass,u0,u1,sill,y1,-recess,tint)
                if residential and (kind == "residential-glass" or (k+edge)%3 != 2):
                    depth = -.035
                    if context_detail:
                        surface(concrete,u0,u1,sill-.08,sill+.08,depth,wall_tint)
                        quad(concrete,point(u0,sill+.08,depth),point(u1,sill+.08,depth),point(u1,sill+.08,-recess),point(u0,sill+.08,-recess),wall_tint)
                    else:
                        strip(concrete,u0,u1,sill-.08,sill+.08,depth,-recess,wall_tint)
                    rail_top = min(y1-.12,sill+.98)
                    surface(glass,u0,u1,sill+.08,rail_top,depth,(.62,.78,.84))
                    if context_detail:
                        surface(metal,u0,u1,rail_top-.045,rail_top+.045,0,(.89,.91,.92))
                    else:
                        strip(metal,u0,u1,rail_top-.045,rail_top+.045,0,depth,(.89,.91,.92))


def add_tower(builders, points, triangles, ground, foundation, height, profile):
    """Add precisely one refined footprint at the compiler's above-ground height."""
    ring = np.asarray(points, dtype=float)
    center = ring.mean(axis=0)
    p = dict(profile, modelHeightM=height, groundM=ground)
    kind = p["kind"]
    residential = kind in {"residential", "residential-glass"}
    concrete, glass, metal = builders["concrete"], builders["glass"], builders["silver"]
    stone = builders["stone"]
    wall = tuple(p.get("wallTint", (.88,.84,.79)))
    roof_color = (.72,.73,.73)
    podium = p.get("podiumM", 4.5 if residential else 7.5)
    podium = min(height*.20, podium)
    top = ground + height
    spire = p.get("spireM", 0)
    faceted_crown = p.get("crown") == "faceted"
    headroom = min(32.0, height*.10) if faceted_crown else (min(5.2, height*.028) if not spire else spire+1.0)
    body_top = top-headroom
    podium_top = ground+podium
    # A foundation follows the lowest measured ground around the source ring.
    prism(concrete,concrete,ring,triangles,foundation,ground,wall,roof_color)
    # Separate lobby/podium and tower shaft. All geometry remains within the
    # source footprint, except the foundation's measured vertical skirt.
    lobby_profile = dict(p, kind="stone-office" if residential else "curtain", mechanicalBands=[])
    facade_segment(builders,ring,ring,ground,podium_top,max(1,round(podium/4.5)),lobby_profile,p.get("phase",0))
    cap(concrete,ring,triangles,podium_top,roof_color)
    shaft_scale = p.get("shaftScale",1.0)
    # Each section has a fraction of the upper tower and start/end scale.
    # Scale discontinuities represent sourced setbacks; sloping sections
    # represent observed tapered forms. Unverified towers remain straight.
    sections = p.get("sections", [[1.0,1.0,1.0]])
    previous = 0.0
    previous_ring = None
    last_ring = ring
    floor_count = p.get("floors") or round((height-podium)/(3.25 if residential else 4.05))
    floor_count = max(12,min(125,int(floor_count)-max(1,round(podium/4.5))))
    for end, scale_start, scale_end in sections:
        low = podium_top+(body_top-podium_top)*previous
        high = podium_top+(body_top-podium_top)*end
        bottom_ring = scale_ring(ring,shaft_scale*scale_start,center)
        upper_ring = scale_ring(ring,shaft_scale*scale_end,center)
        if previous_ring is not None and not np.allclose(bottom_ring,previous_ring,atol=.001):
            cap(concrete,previous_ring,triangles,low,roof_color)
        floors = max(1,round(floor_count*end)-round(floor_count*previous))
        facade_segment(builders,bottom_ring,upper_ring,low,high,floors,p,p.get("phase",0))
        previous=end
        previous_ring=upper_ring
        last_ring=upper_ring
    if faceted_crown:
        # WFC's upper glass crown is visibly cut into unequal angular planes.
        # The exact surveyed panel layout is unavailable, so the individual
        # slopes are an approximation of the photographed silhouette.
        crown = scale_ring(last_ring,.82,center)
        axis = crown[:,0] - center[0]
        elevations = top - (axis-axis.min()) / max(.01,np.ptp(axis)) * headroom*.43
        tint = GLASS_TINTS[p.get("glassTint","sky")]
        for i,a in enumerate(last_ring):
            j=(i+1)%len(last_ring);b=last_ring[j];c=crown[j];d=crown[i]
            quad(glass,(a[0],body_top,a[1]),(b[0],body_top,b[1]),
                 (c[0],elevations[j],c[1]),(d[0],elevations[i],d[1]),tint)
        roof_vertices = np.column_stack((crown[:,0],elevations,crown[:,1]))
        for tri in triangles:
            v=roof_vertices[list(tri)]
            glass.add_mesh(v,np.array([0,1,2],dtype=np.uint32),uv=v[:,[0,2]]/4,col=tint)
        return
    # Recessed roof deck, perimeter coping and equipment, keeping the
    # architectural top at the height from the inventory.
    inner = scale_ring(last_ring,.94,center)
    parapet_top = body_top + min(1.1,headroom*.45)
    cap(concrete,inner,triangles,body_top,roof_color)
    for i,a in enumerate(last_ring):
        j=(i+1)%len(last_ring);b=last_ring[j];c=inner[j];d=inner[i]
        if math.dist(a,b)<.15: continue
        quad(metal,(a[0],body_top,a[1]),(b[0],body_top,b[1]),(b[0],parapet_top,b[1]),(a[0],parapet_top,a[1]),(.8,.83,.85))
        quad(metal,(a[0],parapet_top,a[1]),(b[0],parapet_top,b[1]),(c[0],parapet_top,c[1]),(d[0],parapet_top,d[1]),(.8,.83,.85))
        quad(metal,(c[0],body_top,c[1]),(d[0],body_top,d[1]),(d[0],parapet_top,d[1]),(c[0],parapet_top,c[1]),(.8,.83,.85))
    if spire:
        roof_level = top-spire
        prism(concrete,concrete,scale_ring(last_ring,.45,center),triangles,body_top,roof_level,(.72,.75,.77),roof_color)
        metal.add_cylinder(float(center[0]),roof_level,float(center[1]),1.05,.14,spire,segments=12,color=(.90,.92,.94))
    else:
        machine = scale_ring(last_ring,.35 if residential else .40,center)
        prism(concrete,concrete,machine,triangles,body_top,top,(.65,.67,.68),roof_color)
