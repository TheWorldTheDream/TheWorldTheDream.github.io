#!/usr/bin/env python3
"""Barangaroo South's eight independent photo-verified buildings.

Separate source OSM footprints and building-part geometry retain each tower's
position and proportions. Crown's unsurveyed twisting geometry is approximated
from the building-part plan and WilkinsonEyre photographs/architectural facts.
"""
import argparse
import json
import math
import zipfile
from pathlib import Path

import numpy as np
import osmium
import shapely as sh
from shapely.geometry import Polygon

from build_region import LocalENU
from gltf_util import MeshBuilder, REPO_ROOT, write_glb
from build_san_francisco_ferry_landmarks import local_geom, edges, polys, roof, solid, wall, band, xyz

ROOT = REPO_ROOT/'oceania/australia/new-south-wales/sydney/barangaroo-south'
RAW = REPO_ROOT/'raw-sources/sydney'
MODELS = {
    'crown-sydney': (581013658,271.3,75),
    'international-tower-one': (468557019,217.,49),
    'international-tower-two': (423824985,178.,43),
    'international-tower-three': (423824984,169.,39),
    'barangaroo-house': (554373531,15.5,3),
    'one-sydney-harbour-one': (1068760240,247.,72),
    'one-sydney-harbour-two': (1068760241,229.95,68),
    'watermans-residences': (1068760242,104.,29),
}
PARTS = {581013658:[786410713,786410714],468557019:[581013659],423824985:[581013663],423824984:[581013661],1068760240:[1414635219]}


def cladding_audit(slug, audit):
    """Record which dimensions came from the architects and which are visual estimates."""
    if slug.startswith('international-tower-'):
        observed = (
            'RSHP specifies a unitised curtain wall with 1.5 m panels, fin centres at '
            '3 m and blades up to 1.8 m deep and 3.7 m long. Photo 6120_N13394 '
            'shows graded fins around curved ends, horizontal louvres, exposed '
            'plant belts, guardrails and a light-coloured roof screen.'
        )
        assumed = (
            'An integer count of bays follows each mapped chord. Exposure sets blade '
            'depth and colour. Jamb widths, the two intermediate belt positions, '
            'roof core screen, terrace rails and retail canopies are visual estimates. '
            'Details of the pin fixings and internal plant are omitted.'
        )
        lighting = (
            'Muted occupied office glass and warm podium edge light. Strip locations '
            'and brightness are an interpretation. No programmed tower-wide lighting inferred.'
        )
    elif slug in ('one-sydney-harbour-two', 'watermans-residences'):
        observed = (
            'PTW documents wintergarden sash windows, corner notches and the sculpted '
            'two-storey GRC street edge. RPBW describes top and bottom cavity vents. '
            'The completed facade photographs show fine vertical glazing joints, '
            'horizontal sash rails, interrupted vent bands and a glazed crown.'
        )
        assumed = (
            'The model expresses the ventilated cavity externally with recessed glazing '
            'and projecting mullions. Wintergarden stacks, sash opening positions, '
            'balcony returns, street grilles, canopy and roof planting are photo-based '
            'approximations. Interior hardware and the air cavity are not simulated.'
        )
        lighting = (
            'The RPBW dusk view shows sparse warm occupied bays. Specific lit apartments, '
            'entry strips and brightness are illustrative.'
        )
    else:
        return
    for key, note in [('keyFeaturesVerified', observed), ('modelAssumptions', assumed)]:
        if note not in audit[key]:
            audit[key].append(note)
    audit['nightLighting']['signature'] = lighting


def load(zip_path, pbf_path):
    wanted = {v[0] for v in MODELS.values()}
    out = {}
    with zipfile.ZipFile(zip_path) as z:
        f = next(n for n in z.namelist() if n.endswith('/building.geojson'))
        for a in json.loads(z.read(f))['features']:
            props=a['properties'];oid=props.get('osm_id')
            if oid in wanted:
                e=LocalENU(props['centroidLon'],props['centroidLat'])
                out[oid]=(e,local_geom(sh.geometry.shape(a['geometry']),e,.13))
    if set(out)!=wanted:raise ValueError(f'Missing footprints {wanted-set(out)}')
    keys={oid for part_ids in PARTS.values() for oid in part_ids};parts={}
    geom=osmium.geom.WKBFactory()
    processor=osmium.FileProcessor(pbf_path).with_areas().with_filter(osmium.filter.EntityFilter(osmium.osm.AREA)).with_filter(osmium.filter.KeyFilter('building:part'))
    for obj in processor:
        if obj.orig_id() in keys:parts[obj.orig_id()]=sh.from_wkb(geom.create_multipolygon(obj))
    if set(parts)!=keys:raise ValueError(f'Missing building parts {keys-set(parts)}')
    return out,parts


def mb(name,color,**kw):return MeshBuilder(name,base_color=(*color,1.),**kw)


def frame_ring(g, count):
    p=max(polys(sh.orient_polygons(g,exterior_cw=True)),key=lambda p:p.area)
    line=p.exterior
    return np.array([line.interpolate(k*line.length/count).coords[0] for k in range(count)])


def ring_area(a):return .5*np.sum(a[:,0]*np.roll(a[:,1],-1)-a[:,1]*np.roll(a[:,0],-1))


def ring_surface(m,a,b,y0,y1):
    """Connect two consistently clockwise XZ rings, facing outward."""
    g=np.array([[xyz(p,y) for p in np.concatenate([r,r[:1]],axis=0)] for r,y in [(a,y0),(b,y1)]])
    m.add_grid_surface(g,flip_winding=True,u_scale=12.,v_scale=max(.1,(y1-y0)/3.))


def cap(m,ring,y):roof(m,sh.orient_polygons(Polygon(ring),exterior_cw=True),y)


def ring_at_height(a,center,f,twist,taper,shift):
    angle=twist*f;rot=np.array([[math.cos(angle),-math.sin(angle)],[math.sin(angle),math.cos(angle)]])
    return (a-center)@(rot.T)*taper+center+np.array(shift)*f


def rect(c,u,v,w,d):
    return sh.orient_polygons(Polygon([c-u*w/2-v*d/2,c-u*w/2+v*d/2,c+u*w/2+v*d/2,c+u*w/2-v*d/2]),exterior_cw=True)


def profile_edges(shape):
    """Mitres shared at corners keep the returns of a recessed facade closed."""
    for p in polys(sh.orient_polygons(shape, exterior_cw=True)):
        ring = np.asarray(p.exterior.coords)[:-1]
        spans = np.roll(ring, -1, axis=0) - ring
        normals = spans[:, [1, 0]] * [-1, 1] / np.linalg.norm(spans, axis=1)[:, None]
        other = np.roll(normals, 1, axis=0)
        mitres = (normals + other) / (1 + (normals * other).sum(axis=1)[:, None])
        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            yield ring[i], ring[j], mitres[i], mitres[j]


def ledge(mat, a, b, inner_a, inner_b, y, down=False):
    pts = [xyz(v, y) for v in (a, b, inner_b, inner_a)]
    mat.add_quad(*(pts[::-1] if down else pts))


def screen_fin(skin, rim, p, tangent, normal, depth, y0, y1):
    """One storey of an outboard sun blade, tucked into the supporting jamb."""
    half = tangent * .048
    tip = p + normal * depth
    a, b, c, d = p-half, tip-half, tip+half, p+half
    wall(skin, a, b, y0, y1)
    wall(skin, c, d, y0, y1)
    wall(rim, b, c, y0, y1)
    ledge(rim, b, c, a, d, y0, down=True)
    ledge(rim, b, c, a, d, y1)


def terrace_screen(metal, dark, a, b, lo, hi):
    """Fine cap, horizontal intermediate rail and anchored stanchions."""
    length = np.linalg.norm(b-a)
    if length < .38:
        return
    band(metal, a, b, hi-.04, .08, .09)
    wall(dark, a, b, lo+.36, lo+.42)
    spans = max(1, round(length / 2.1))
    for i in range(spans):
        p = a + (b-a) * i / spans
        metal.add_box(p[0], (lo+hi)/2, p[1], .07, hi-lo, .07)


def façades(m, outline, tower, height, count, index, ground_y):
    """Glass office tower using exact mapped wing and offset service-core plan."""
    palette=[(.74,.022,.062),(.40,.49,.52),(.78,.57,.22)][index]
    glass=mb('mat_glass_clear_structural',(.27,.46,.59),emissive=(.07,.11,.14))
    core=mb('mat_metal_anodized_silver',(.62,.66,.66))
    gray=mb('mat_metal_anodized_silver',(.75,.78,.76))
    sun=mb('mat_metal_anodized_silver',palette)
    dark=mb('mat_metal_anodized_silver',(.25,.31,.34))
    conc=mb('mat_concrete_architectural',(.72,.72,.69))
    plaza=mb('mat_stone_granite_plaza',(.70,.72,.70))
    roof_mb=mb('mat_concrete_architectural',(.45,.48,.48))
    led=mb('mat_led_accent_secondary',(1.,.82,.56),emissive=(1.,.78,.42))
    # Low podium in actual polygon, three public levels. Foundation reaches at
    # least 2.5m below minimum surveyed grade, including the sloping east edges.
    floor0=13.0 if index==0 else (12.6 if index==1 else 12.1)
    solid(conc,plaza,outline,ground_y,0.)
    for a,b,ma,mb_ in profile_edges(outline):
        v=b-a;length=np.linalg.norm(v);unit=v/length;n=np.array([-unit[1],unit[0]])
        inner_a,inner_b=a-ma*.46,b-mb_*.46
        nb=max(1,round(length/4.4))
        for k in range(3):
            bot=k*floor0/3;top=(k+1)*floor0/3
            wall(glass,inner_a,inner_b,bot+.38,top-.37)
            ledge(gray,a,b,inner_a,inner_b,bot+.38)
            ledge(dark,a,b,inner_a,inner_b,top-.37,down=True)
            wall(conc,a,b,bot,bot+.38);wall(conc,a,b,top-.37,top)
            for i in range(nb):
                c=inner_a+(inner_b-inner_a)*i/nb
                band(gray,c-unit*.10+n*.28,c+unit*.10+n*.28,(bot+top)/2,top-bot,.60)
                p=c+(inner_b-inner_a)*.5/nb
                band(dark,p-unit*.042+n*.04,p+unit*.042+n*.04,(bot+top)/2,top-bot-.75,.14)
            if k==0:wall(led,a,b,top-.22,top-.10,.045)
        band(plaza,a,b,floor0-.12,.42,.55)
        if length > 20 and abs(n[0]) > .65:
            # Projecting awning at the east/west retail entries.
            c=(a+b)*.5
            band(gray,c-unit*5+n*.87,c+unit*5+n*.87,3.78,.18,2.7)
            wall(led,c-unit*5,c+unit*5,3.69,3.75,2.24)
            for offset in [-3.6,-1.2,1.2,3.6]:
                q=c+unit*offset
                band(dark,q-n*.14,q+n*2.18,3.62,.14,.10)
    roof(roof_mb,outline,floor0)
    p=max(polys(tower),key=lambda p:p.area)
    rr=np.array(p.exterior.coords)[:-1]
    # Longest corner-to-corner straight segment runs parallel to the long
    # office frontage on each of these three *different* fan-shaped plans.
    u=max((b-a for a,b in edges(tower)),key=np.linalg.norm)
    u/=np.linalg.norm(u)
    if u[0]<0:u=-u
    v=np.array([u[1],-u[0]])
    uu=rr@u;vv=rr@v;v1=vv.max();u0,u1=uu.min(),uu.max()
    core_clip=rect(u*((u0+u1)/2)+v*(v1-4.5),u,v,u1-u0,9.)
    core_shape=sh.intersection(tower,core_clip)
    roof_start=height-(4.7 if index==0 else 3.1)
    transfer=[(.31,.67),(.40,.72),(.35,.65)][index]
    y_levels=np.linspace(floor0,roof_start,count-2)
    plant={round((count-3)*f) for f in transfer}
    # RSHP describes 1.5 m panels, a projecting fin every 3 m, 1.8 m
    # maximum projection and 3.7 m maximum blade length. Fit an integer
    # number to each surveyed chord. The exposed plant belts are interpreted
    # from the RSHP close-up 6120_N13394; their levels are approximate.
    planar=tower.simplify(.48,preserve_topology=True)
    for a,b,ma,mb_ in profile_edges(planar):
        tangent=b-a;length=np.linalg.norm(tangent);tangent/=length
        n=np.array([-tangent[1],tangent[0]])
        core_side=float(((a+b)*.5)@v)>v1-10.
        exposure=abs(float(n@u))
        fin_bays=max(1,round(length/3.))
        cols=fin_bays*2 if length>2.1 else 1
        # Each blade should turn around the rounded end, with the strongest
        # colour and deepest outer screen on the east/west exposures.
        fin_skin=sun if exposure>.56 else gray
        projected=.45+1.35*exposure**1.6
        lip=.54-.23*exposure
        # Continuous vertical jambs only between plant storeys. In between,
        # a narrow inset, louvred ring and horizontal soffit take over.
        breaks=sorted(plant)
        for first,last in zip([0]+[k+1 for k in breaks],breaks+[count-3]):
            y0,y1=y_levels[first],y_levels[last]
            for j in range(cols):
                p=a+(b-a)*j/cols
                size=.14 if j%2==0 else .072
                q=p+n*.087
                band(core if core_side else dark,q-tangent*size/2,q+tangent*size/2,
                     (y0+y1)/2,y1-y0,.22)
        for k,(y0,y1) in enumerate(zip(y_levels[:-1],y_levels[1:])):
            if k in plant:
                p,q=a-ma*.73,b-mb_*.73
                wall(dark,p,q,y0,y1)
                ledge(gray,a,b,p,q,y0)
                ledge(conc,a,b,p,q,y1,down=True)
                for level in np.linspace(y0+.29,y1-.26,7):
                    wall(core,p,q,level,level+.097,.075)
                # Viewed edge-on, the recessed dark belt is crossed by rail
                # posts and a silver cap, as in the architect's close-up.
                band(gray,a,b,y0+1.05,.08,.10)
                wall(gray,a,b,y0+.52,y0+.59)
                for j in range(fin_bays):
                    p=a+(b-a)*j/fin_bays
                    gray.add_box(p[0],y0+.53,p[1],.072,1.06,.072)
                continue
            wall(glass,a,b,y0+.34,y1-.29)
            wall(dark,a,b,y0,y0+.34)
            wall(dark,a,b,y1-.29,y1)
            # Deep horizontal louvre, with the return and underside visible
            # to both street and elevated cameras. A slimmer secondary rail
            # sits above the main louvre on the curved perimeter.
            aa,bb=a+ma*lip,b+mb_*lip
            ledge(gray,aa,bb,a,b,y0+.37)
            ledge(dark,aa,bb,a,b,y0+.25,down=True)
            wall(gray,aa,bb,y0+.25,y0+.37)
            if core_side:
                wall(core,a,b,y0+.46,y0+.75,.033)
            elif exposure>.20:
                wall(gray,aa,bb,y0+.68,y0+.758,-.038)
            if not core_side and exposure>.18 and length>1.35:
                width=min(3.7,y1-y0-.10)
                for j in range(fin_bays):
                    p=a+(b-a)*j/fin_bays
                    yc=(y0+y1)*.5
                    screen_fin(fin_skin,core,p+n*.12,tangent,n,projected-.12,
                               yc-width/2,yc+width/2)
        if core_side and length>6:band(dark,a,b,roof_start-.45,.72,.54)
    roof(roof_mb,planar,roof_start)
    for a,b in edges(planar):
        band(conc,a,b,roof_start+.16,.32,.26)
        terrace_screen(gray,dark,a,b,roof_start+.32,roof_start+1.32)
    # Raised lift overrun and louvred screen behind the open terrace.
    solid(core,roof_mb,core_shape,roof_start,height-.15)
    for a,b in edges(core_shape):
        span=b-a;length=np.linalg.norm(span);n=max(1,round(length/2.8))
        for k in range(n):
            p=a+span*(k+.07)/n;q=a+span*(k+.93)/n
            wall(dark,p,q,roof_start+.42,height-.5,.04)
            for y in np.linspace(roof_start+.63,height-.69,5):
                wall(gray,p,q,y,y+.066,.097)
        band(gray,a,b,height-.23,.46,.32)
    mats=[glass,core,gray,sun,dark,conc,plaza,roof_mb,led]
    print(m,write_glb(ROOT/'landmarks'/f'{m}.glb',mats,m))


def crown(outline, towers, height, ground_y):
    glass=mb('mat_glass_clear_structural',(.50,.69,.80),emissive=(.12,.18,.25))
    silver=mb('mat_metal_anodized_silver',(.77,.81,.83))
    shadow=mb('mat_metal_anodized_silver',(.28,.38,.44))
    concrete=mb('mat_concrete_architectural',(.88,.87,.84))
    plaza=mb('mat_stone_granite_plaza',(.79,.78,.71))
    deck=mb('mat_concrete_architectural',(.57,.59,.59))
    warm=mb('mat_led_accent_secondary',(1.,.86,.68),emissive=(1.,.84,.56))
    veil_light=mb('crown_veil_luminaire',(.96,.91,.78),emissive=(.95,.85,.67))
    veil=mb('mat_concrete_architectural',(.95,.95,.93))
    # Six organic podium layers, documented by the facade lighting consultant.
    # The fourth OSM public level and podium 40m are not a full tower height.
    solid(concrete,plaza,outline,ground_y,0.)
    ring=frame_ring(outline,88);center=np.array(outline.centroid.coords[0]);perim=[]
    podium_ys=[0.0,6.9,13.7,20.2,26.7,33.1,39.1]
    for i,y in enumerate(podium_ys):
        f=i/(len(podium_ys)-1);scale=.91+.085*math.sin(f*math.pi*.82)
        p=(ring-center)*scale+center+np.array([.8*math.sin(f*math.pi),.7*f]);perim.append(p)
    for k,(a,b) in enumerate(zip(perim[:-1],perim[1:])):
        bot,top=podium_ys[k:k+2];ring_surface(glass,a,b,bot,top)
        ring_surface(concrete,a,a,bot,bot+.34)
        ring_surface(veil,b,b,top-.44,top)
        if k in (0,3):ring_surface(warm,a,a,bot+.31,bot+.43)
        cap(deck,b,top)
    # White sculpted Veil mullions, sweeping outward and upward around the podium.
    # Documented facade wash lighting is located at the base and underside of
    # this veil, not as fictitious lighting projected over the entire tower.
    for j in range(88):
        rail=[]
        for i,y in enumerate(podium_ys):
            a=perim[i][j];c=perim[i][(j+1)%88];t=perim[i][(j+1)%88]-perim[i][(j-1)%88];t/=np.linalg.norm(t);n=np.array([-t[1],t[0]])
            q=a+n*(.48+.32*math.sin(i*.85+j*.61));w=.52+.28*(1+math.sin(j*.54))/2
            rail.append([xyz(q-t*w/2-n*.15,y),xyz(q-t*w/2+n*.42,y),xyz(q+t*w/2+n*.42,y),xyz(q+t*w/2-n*.15,y)])
        veil.add_grid_surface(np.array(rail),flip_winding=True,u_scale=1.,v_scale=12.)
        if j%2==0:veil_light.add_tube(tuple(rail[0][1]),tuple(rail[1][1]),.075,segments=5)
    # Two genuine adjoining tower part outlines represent the upper residence
    # petal and hotel petal. Main shaft twists and tapers, exact roof blade shape
    # is a photographic interpretation (OSM itself flags uncertain Crown geometry).
    for ordinal,(part,top,twist) in enumerate([(towers[786410713],height,.70),(towers[786410714],110.,-.30)]):
        points=frame_ring(part,64 if ordinal==0 else 42);c=np.array(part.centroid.coords[0]);base=36.6
        # Curved silhouette: high shaft narrows to asymmetric crest; lower wing
        # gently sweeps toward adjoining high shaft rather than an unrelated tower.
        count=65 if ordinal==0 else 22
        frac=np.linspace(0.,1.,count+1)
        sections=[];heights=[]
        for f in frac:
            scale=1.0-(.42 if ordinal==0 else .14)*f**1.36
            shift=(4.6,-4.4) if ordinal==0 else (-3.5,-7.0)
            r=ring_at_height(points,c,f,twist,scale,shift)
            if ordinal==0:
                y0=base+(top-base)*f
                cut=np.clip((f-.88)/.12,0,1)
                phase=np.arctan2(r[:,1]-c[1],r[:,0]-c[0]);ys=y0-cut*(7.5*(.5+.5*np.cos(phase-.30)))
            else:
                y0=base+(top-base)*f;phase=np.arctan2(r[:,1]-c[1],r[:,0]-c[0]);ys=y0-np.clip((f-.83)/.17,0,1)*3.0*(.5+.5*np.sin(phase))
            sections.append(r);heights.append(ys)
        grid=np.array([[xyz(p,y) for p,y in zip(np.vstack([a,a[:1]]),np.r_[ys,ys[:1]])] for a,ys in zip(sections,heights)])
        # Each facade panel has its own normal across concave corners;
        # averaging normals across the twisted wing can invert some triangles.
        for k in range(len(grid)-1):
            for j in range(len(points)):
                p0,p1=grid[k,j],grid[k,j+1]
                q0,q1=grid[k+1,j],grid[k+1,j+1]
                glass.add_mesh(np.asarray([p0,p1,q1]),np.array([0,1,2]),uv=np.asarray([[0,0],[1,0],[1,1.]]))
                glass.add_mesh(np.asarray([p0,q1,q0]),np.array([0,1,2]),uv=np.asarray([[0,0],[1,1],[0,1.]]))
        # Individual true silver standing ribs and continuous horizontal seams.
        # The glass is behind these, with no baked repeating window imagery.
        for j in range(len(points)):
            fin=[]
            for k in range(0,len(sections),2):
                a=sections[k];y=heights[k][j];p=a[j];t=a[(j+1)%len(a)]-a[(j-1)%len(a)];t/=np.linalg.norm(t);n=np.array([-t[1],t[0]])
                q=p+n*.13;w=.14 if j%4 else .26
                fin.append([xyz(q-t*w/2-n*.14,y),xyz(q-t*w/2+n*.18,y),xyz(q+t*w/2+n*.18,y),xyz(q+t*w/2-n*.14,y)])
            # Include final complete ring so the fins meet the actual crest.
            if (len(sections)-1)%2:
                a=sections[-1];y=heights[-1][j];p=a[j];t=a[(j+1)%len(a)]-a[(j-1)%len(a)];t/=np.linalg.norm(t);n=np.array([-t[1],t[0]]);q=p+n*.13;w=.14 if j%4 else .26
                fin.append([xyz(q-t*w/2-n*.14,y),xyz(q-t*w/2+n*.18,y),xyz(q+t*w/2+n*.18,y),xyz(q+t*w/2-n*.14,y)])
            silver.add_grid_surface(np.array(fin),flip_winding=True,u_scale=1.,v_scale=count/2.)
        for k,(a,ys) in enumerate(zip(sections[1:-1],heights[1:-1]),start=1):
            a2=a+(a-a.mean(axis=0))*.006
            seam=np.array([[xyz(p,y-.06) for p,y in zip(np.vstack([a2,a2[:1]]),np.r_[ys,ys[:1]])],[xyz(p,y+.06) for p,y in zip(np.vstack([a2,a2[:1]]),np.r_[ys,ys[:1]])]])
            shadow.add_grid_surface(seam,flip_winding=True,u_scale=16.,v_scale=.3)
        # Diagrid on the documented southwest facade, distinct from plain
        # curtain walls elsewhere. Slim exposed steel diagonals trace selected bays.
        if ordinal==0:
            phase=np.arctan2(points[:,1]-c[1],points[:,0]-c[0]);southwest=[j for j,a in enumerate(phase) if .75*math.pi<a<math.pi]
            for k in range(1,count-4,4):
                for j in southwest[::3]:
                    j2=(j+3)%len(points);p=grid[k,j];q=grid[k+4,j2];r=grid[k,j2];t=grid[k+4,j]
                    silver.add_tube(p,q,.085,segments=4);silver.add_tube(r,t,.085,segments=4)
        final=sections[-1];fy=heights[-1]
        # Nonconvex crowns require real constrained triangulation rather than
        # a central fan: the leaf-shaped wing otherwise has folded caps.
        for triangle in sh.constrained_delaunay_triangles(Polygon(final)).geoms:
            r=np.asarray(triangle.exterior.coords)[:3]
            if triangle.area<1e-8:continue
            u=r[1]-r[0];v=r[2]-r[0]
            if u[0]*v[1]-u[1]*v[0]>0:r=r[::-1]
            heights_at=[fy[np.argmin(np.linalg.norm(final-p,axis=1))] for p in r]
            deck.add_mesh(np.array([xyz(p,y) for p,y in zip(r,heights_at)]),np.array([0,1,2]),uv=r/4.)
    print('crown-sydney',write_glb(ROOT/'landmarks/crown-sydney.glb',[glass,silver,shadow,concrete,plaza,deck,warm,veil_light,veil],'Crown Sydney'))


def house(outline,height,ground_y):
    ring=frame_ring(outline,72);cen=np.array(outline.centroid.coords[0]);
    timber=mb('charred_timber_dowel',(.023,.017,.013),metallic=0.,roughness=.85)
    wood=mb('charred_timber_screen',(.041,.028,.020),metallic=0.,roughness=.80)
    glass=mb('mat_glass_clear_structural',(.43,.56,.55),emissive=(.20,.15,.10))
    plaza=mb('mat_stone_granite_plaza',(.79,.79,.72));roofmat=mb('mat_concrete_architectural',(.40,.40,.37))
    green=mb('mat_foliage_canopy_lush',(.34,.58,.21),metallic=0.)
    led=mb('mat_led_accent_secondary',(1.,.74,.41),emissive=(1.,.74,.34))
    metal=mb('mat_metal_anodized_silver',(.27,.27,.25))
    solid(plaza,plaza,outline,ground_y,.42)
    # Three gently shifted, organically curved dining levels with the real
    # charcoal dowel screen, overhanging bowls and planted open terraces.
    for level,(lo,hi,shift,outer) in enumerate([(0.42,5.15,(0.2,0.),.98),(5.15,10.05,(-.45,.35),.94),(10.05,15.5,(.30,-.45),.93)]):
        c=cen+np.asarray(shift)
        def section(scale):return (ring-cen)*scale+c
        inner=section(.72 if level==0 else .69);outer_ring=section(outer)
        upper=hi-.35
        ring_surface(glass,inner,inner,lo+.23,upper-.87)
        # Continuous actual dowel screen on recessed room walls.
        for a,b in zip(inner,np.roll(inner,-1,axis=0)):
            d=b-a;length=np.linalg.norm(d);n=max(1,round(length/.50))
            for k in range(n):
                q=a+d*(k+.5)/n
                timber.add_cylinder(q[0],lo+.24,q[1],.11,.11,upper-lo-.45,segments=5,cap_top=False)
        # Rounded exterior bowl profile, layered concentric charred-wood strips.
        y0=hi-2.45
        profile=[(.70,y0),(.77,y0+.17),(.84,y0+.38),(.91,y0+.70),(.97,y0+1.10),(1.,y0+1.70),(1.,hi-.22),(.98,hi-.10)]
        scale=outer
        for (a,y),(b,yy) in zip(profile,profile[1:]):ring_surface(timber,section(a*scale),section(b*scale),y,yy)
        # Actual steam-bent black dowels represented as raised horizontal ribs.
        for ia in range(18):
            f=ia/17; y=y0+2.27*f; s=np.interp(y,[j[1] for j in profile],[j[0] for j in profile])*scale
            r=section(s+.0048)
            ring_surface(wood,r,r,y-.022,y+.022)
        cap(roofmat,outer_ring,hi-.12)
        # A glass setback/planter/handrail round each outward terrace.
        plant_ring=section(outer-.09)
        for i in range(0,len(plant_ring)):
            p=plant_ring[i];
            if (i+level)%7==0:continue
            green.add_lathe(p[0],p[1],[(.05,hi-.10),(.39,hi+.09),(.60,hi+.30),(.42,hi+.54),(.03,hi+.85)],segments=7)
        rail=np.vstack([plant_ring,plant_ring[:1]])
        for p,q in zip(rail[:-1],rail[1:]):
            metal.add_tube(xyz(p,hi+.21),xyz(q,hi+.21),.045,segments=5)
            if level<2:led.add_tube(xyz(p,hi-.19),xyz(q,hi-.19),.055,segments=4)
        if level==2:
            # Open roof dining terrace and concentric lightweight canopy.
            p=section(.73);cap(roofmat,p,hi-.12)
            for j in range(0,len(p),4):
                a=p[j];b=p[(j+36)%len(p)];metal.add_tube(xyz(a,hi-.03),xyz(b,hi-.03),.055,segments=5)
    print('barangaroo-house',write_glb(ROOT/'landmarks/barangaroo-house.glb',[timber,wood,glass,plaza,roofmat,green,led,metal],'Barangaroo House'))


def wintergarden_envelope(shape, index, levels, mats):
    """RPBW/PTW: ventilated cavity windows, sash bays and GRC podium.

    The stacked sash groups and intermittent dark vents follow the reviewed
    dusk and street photos. Their widths and opening positions are estimates.
    """
    glass, shade, clear, metal, graphite, grc, led = mats
    podium, top = levels[0], levels[-1]
    edges_with_returns = list(profile_edges(shape))
    entry = min(range(len(edges_with_returns)), key=lambda i:
                np.linalg.norm(edges_with_returns[i][1]-edges_with_returns[i][0]))
    for side, (a,b,ma,mb_) in enumerate(edges_with_returns):
        d=b-a
        length=np.linalg.norm(d)
        t=d/length
        n=np.array([-t[1],t[0]])
        # Two-storey podium, deep street entrance and canopy on the short
        # chamfer, with ribbed opaque GRC above ground-floor glazing.
        ia,ib=a-ma*.54,b-mb_*.54
        wall(glass,ia,ib,0,podium)
        ledge(grc,a,b,ia,ib,podium,down=True)
        wall(led,ia,ib,3.70,3.79,.035)
        count=max(2,round(length/1.52))
        for j in range(count):
            p=ia+(ib-ia)*j/count
            band(graphite,p-t*.043,p+t*.043,podium*.5,podium,.17)
        if side==entry:
            for corner,sign in [(a,1),(b,-1)]:
                c=corner+t*(sign*.62)
                band(grc,c-t*.62,c+t*.62,podium*.5,podium,1.05)
            center=(a+b)*.5
            band(clear,center-t*3.3+n*.98,center+t*3.3+n*.98,4.28,.11,3.12)
            for offset in [-3.2,-1.6,0,1.6,3.2]:
                p=center+t*offset
                band(metal,p-n*.54,p+n*2.55,4.36,.18,.092)
            band(graphite,ia,ib,3.16,.12,.25)
        else:
            wall(grc,a,b,4.,4.46)
            ledge(metal,a,b,ia,ib,4.,down=True)
            wall(grc,a,b,podium-.72,podium)
            for j in range(count):
                p=a+d*(j+.5)/count
                band(grc,p-t*.084,p+t*.084,(4.+podium)*.5,podium-4.,1.01)
                if j and abs(n[0])>.45:
                    # Inset ventilation panels between the white projecting
                    # ribs, visible in the RPBW ground-level facade detail.
                    prev=p-d/count
                    left,right=prev+t*.082,p-t*.082
                    wall(graphite,left,right,4.46,podium-.72,-.28)
                    for h in np.linspace(4.62,podium-.92,8):
                        ledge(metal,left-n*.12,right-n*.12,left-n*.28,right-n*.28,h)
                        wall(metal,left,right,h-.042,h,-.12)
        # Folded metal jambs sit outboard of the glass. At every slab, both
        # external cap and recessed vent have depth and a visible underside.
        back=.39
        pa,pb=a-ma*back,b-mb_*back
        cols=max(3,round(np.linalg.norm(pb-pa)/(1.72 if index==1 else 1.52)))
        pitch=(pb-pa)/cols
        corner_depth=.86 if index==1 else 1.12
        for j in range(cols):
            p=pa+pitch*j
            band(metal if j%3==0 else graphite,p-t*.034+n*.20,p+t*.034+n*.20,
                 (podium+top)*.5,top-podium,.48)
        # Continuous GRC reveals frame the narrow return on the chamfer.
        if side==entry:
            for p in [pa+t*.20,pb-t*.20]:
                band(grc,p-t*.16+n*.15,p+t*.16+n*.15,(podium+top)*.5,top-podium,.58)
        for k,(lo,hi) in enumerate(zip(levels[:-1],levels[1:])):
            vent_level=(index==1 and k in (round(.34*len(levels)),round(.66*len(levels))))
            fa,fb=a+ma*.085,b+mb_*.085
            wall(metal,fa,fb,lo,lo+.14)
            wall(graphite,fa,fb,hi-.095,hi)
            ledge(metal,fa,fb,pa,pb,lo+.14)
            ledge(graphite,fa,fb,pa,pb,hi-.095,down=True)
            for j in range(cols):
                p=pa+pitch*j
                q=p+pitch
                # One or two edge bays form a recessed wintergarden stack on
                # the long faces. Keep the floorplate behind the guard glass.
                balcony=length>22 and j==(1 if side%2 else cols-2)
                sash=length>18 and (j+side)%7 in (2,3)
                louvre=vent_level and (j+side)%7 in (2,3,4)
                pulled_blind=((j*11+k*5+side*29)%103<9)
                offset=corner_depth if balcony else 0.
                pane=shade if balcony or pulled_blind or louvre else glass
                wall(pane,p,q,lo+.14,hi-.095,-offset)
                if balcony:
                    pp,qq=p-n*offset,q-n*offset
                    ledge(grc,p,q,pp,qq,lo+.14)
                    ledge(graphite,p,q,pp,qq,hi-.095,down=True)
                    wall(metal,p,pp,lo+.14,hi-.095)
                    wall(metal,qq,q,lo+.14,hi-.095)
                    wall(clear,p,q,lo+.15,lo+1.13,.11)
                    band(metal,p+n*.11,q+n*.11,lo+1.15,.066,.11)
                elif louvre:
                    for h in np.linspace(lo+.40,hi-.32,9):
                        wall(graphite,p,q,h,h+.067,.11)
                elif sash:
                    # Two horizontal sections, a raised sash track, and a
                    # top slot. Open positions vary without texturing.
                    rail=lo+(1.27 if (j+k)%13 else 1.69)
                    wall(clear,p,q,lo+.15,rail,.092)
                    band(graphite,p+n*.126,q+n*.126,rail,.063,.12)
                    wall(graphite,p,q,hi-.41,hi-.35,.11)
                if not balcony and not louvre and (j*19+k*11+index*7)%43==7:
                    wall(led,p+pitch*.17,q-pitch*.12,lo+.35,lo+.5,.065)


def harbour_residence(name,outline,height,count,index,ground_y,bridge=None):
    """Renzo Piano Building Workshop crystalline apartments, exact OSM plan."""
    palette=[(.45,.65,.77),(.40,.59,.72),(.50,.67,.74)]
    glass=mb('mat_glass_clear_structural',palette[index],emissive=(.028,.038,.049))
    glass_shaded=mb('mat_glass_clear_structural',(.24,.36,.44),emissive=(.018,.021,.028))
    glass_clear=mb('mat_glass_clear_structural',(.66,.80,.86),emissive=(.018,.023,.029))
    if index:
        # See through the roof safety screen and wintergarden guard glass.
        glass_clear.alpha_mode='BLEND'
        glass_clear.base_color[3]=.57
        glass_clear.double_sided=True
    metal=mb('mat_metal_anodized_silver',(.82,.86,.87))
    metal_dark=mb('mat_metal_anodized_silver',(.43,.49,.53))
    grc=mb('mat_concrete_architectural',(.83,.83,.79))
    roof_mb=mb('mat_concrete_architectural',(.47,.51,.51))
    led=mb('mat_led_accent_secondary',(1.,.88,.64),emissive=(1.,.78,.48))
    green=mb('mat_foliage_canopy_lush',(.38,.61,.26))
    shape=sh.orient_polygons(outline.simplify(.17),exterior_cw=True)
    solid(grc,roof_mb,outline,ground_y,0.)
    podium=8.5 if index==0 else 8.25 if index==1 else 7.65
    body_top=height-(3.8 if index<2 else 2.6)
    levels=np.linspace(podium,body_top,count-1)
    if index in (1,2):
        wintergarden_envelope(shape,index,levels,
                              [glass,glass_shaded,glass_clear,metal,metal_dark,grc,led])
        roof(roof_mb,shape,podium)
    else:
        # Sculpted GRC multi-storey street-level podium and open glazed shops.
        for a,b in edges(shape):
            d=b-a;l=np.linalg.norm(d);t=d/l;n=np.array([-t[1],t[0]])
            wall(glass,a,b,0,podium,-.40)
            wall(grc,a,b,4.0,4.52,.04)
            wall(grc,a,b,podium-.75,podium,.08)
            ncol=max(1,round(l/1.6))
            for j in range(ncol+1):
                c=a+d*j/ncol
                grc.add_box(c[0]+n[0]*.16,podium*.5,c[1]+n[1]*.16,.24,podium,.59,yaw=math.atan2(t[1],t[0]),cap_bottom=True)
            if l>5:
                wall(led,a,b,3.65,3.75,-.33)
        roof(roof_mb,shape,podium)
        # Two skins of glass form climate-adaptive wintergarden modules. The
        # distinct triangular plans direct each of the nine facades differently.
        # Top two levels use a narrower core and outward transparent crown.
        for edge,(a,b) in enumerate(edges(shape)):
            d=b-a;length=np.linalg.norm(d)
            if length<.45:continue
            tangent=d/length;normal=np.array([-tangent[1],tangent[0]])
            cols=max(1,round(length/2.15))
            for k,(y0,y1) in enumerate(zip(levels[:-1],levels[1:])):
                # White horizontal slab lines and slim protruding cap shades run
                # continuously across facade modules, including the angular ends.
                wall(metal,a,b,y0,y0+.21,.075)
                wall(metal,a,b,y1-.075,y1,.08)
                metal.add_quad(xyz(a,y0+.21),xyz(b,y0+.21),xyz(b-normal*.39,y0+.21),xyz(a-normal*.39,y0+.21))
                for j in range(cols):
                    p=a+d*j/cols;q=a+d*(j+1)/cols
                    # Operable wintergarden glazing and selected open shade
                    # bays add real tonal relief rather than a window texture.
                    shaded=((j*13+k*7+edge*17+index*11)%97<8)
                    inset=.37 if not shaded else .75
                    wall(glass_shaded if shaded else glass,p,q,y0+.22,y1-.08,-inset)
                    half=tangent*.045
                    wall(metal,p-half,p+half,y0+.20,y1-.02,.04)
                    if shaded and np.linalg.norm(q-p)>1.:
                        wall(glass_clear,p+(q-p)*.06,q-(q-p)*.06,y0+.25,y0+1.08,-.12)
                        wall(metal_dark,p,q,y0+1.08,y0+1.13,-.1)
                    if (j*19+k*11+index*7)%43==7:
                        wall(led,p+(q-p)*.17,q-(q-p)*.12,y0+.37,y0+.52,-inset+.06)
                if k in [round(len(levels)*.32),round(len(levels)*.64)]:
                    # Visually observed occasional expressed mechanical bands.
                    wall(metal_dark,a,b,y0+.25,y0+.68,.02)
            # Full-height vertical corner rails are thin and distinct at the
            # acute vertex of each triangular tower.
            tip=a+normal*.075
            metal.add_box(tip[0],(podium+body_top)/2,tip[1],.16,body_top-podium,.18,cap_bottom=True)
    # Actual flat transparent rooftop screen and inset penthouse plant
    # deck. The photographs show open terraces behind the topmost glazing.
    roof(roof_mb,shape if index else shape.buffer(-.24),body_top)
    for a,b in edges(shape):
        d=b-a;length=np.linalg.norm(d);cols=max(1,round(length/2.1))
        wall(glass_clear,a,b,body_top,height,0. if index else -.12)
        band(metal,a,b,height-.06,.12,.22)
        for j in range(cols+1):
            p=a+d*j/cols;n=d/length
            if index:
                band(metal,p-n*.045,p+n*.045,(body_top+height)/2,height-body_top,.24)
            else:
                wall(metal,p-n*.05,p+n*.05,body_top,height,.02)
    inner=shape.buffer(-2.4 if index<2 else -1.6)
    c=np.array(inner.representative_point().coords[0])
    side=min(8.8,math.sqrt(inner.area)*.36)
    roof_mb.add_box(c[0],body_top+(height-body_top)*.38,c[1],side,(height-body_top)*.76,side*.76,yaw=.25)
    if index:
        # Inset roof terrace and a few planted troughs, behind the glass
        # screen. The position of individual planters is interpretive.
        for a,b in edges(inner):
            length=np.linalg.norm(b-a)
            if length<4:continue
            terrace_screen(metal,metal_dark,a,b,body_top,body_top+1.10)
            if index==2 and length>12:
                p=.25*a+.75*b
                t=(b-a)/length
                band(grc,p-t*2.85,p+t*2.85,body_top+.32,.64,1.17)
                for u in [-2.2,-1.1,0.,1.1,2.2]:
                    q=p+t*u
                    green.add_sphere(q[0],body_top+.77,q[1],.63,ry=.57,sectors=7,rings=5)
    if index<2:
        for a,b in edges(inner):
            length=np.linalg.norm(b-a)
            if length<3:continue
            for j in range(max(1,round(length/4.4))):
                p=a+(b-a)*(j+.5)/max(1,round(length/4.4))
                green.add_sphere(p[0],body_top+.75,p[1],.67,ry=.87,sectors=7,rings=5)
    if bridge is not None:
        # Existing OSM way/1414635219 tags the third-level corridor between
        # towers 1 and 2; bridge is visible in the architect's built photo.
        solid(metal_dark,roof_mb,bridge,7.35,7.75)
        solid(glass_clear,roof_mb,bridge,7.75,11.60)
        for a,b in edges(bridge):
            d=b-a;l=np.linalg.norm(d)
            if l<.25:continue
            n=max(1,round(l/1.3));unit=d/l
            for j in range(n+1):
                p=a+d*j/n
                wall(metal,p-unit*.065,p+unit*.065,7.75,11.60,.11)
        roof(roof_mb,bridge,11.65)
    print(name,write_glb(ROOT/'landmarks'/f'{name}.glb',[glass,glass_shaded,glass_clear,metal,metal_dark,grc,roof_mb,led,green],name),flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--only', nargs='+', choices=MODELS, help='Rebuild selected landmarks only')
    parser.add_argument('--osm-zip',type=Path,default=RAW/'barangaroo-south/osm/barangaroo-south.zip')
    parser.add_argument('--osm-pbf',type=Path,default=RAW/'planning/Sydney.osm.pbf')
    parser.add_argument('--ground-json',type=Path,default=RAW/'barangaroo-south/raster/ground.json')
    args=parser.parse_args()
    from build_region import RasterGrid
    ground=RasterGrid(json.loads(args.ground_json.read_text()))
    main,parts=load(args.osm_zip,args.osm_pbf)
    for name,(oid,top,n) in MODELS.items():
        if args.only and name not in args.only:
            continue
        enu,g=main[oid];p={k:local_geom(parts[k],enu,.13) for k in PARTS.get(oid,[])}
        points=np.concatenate([np.array(a.exterior.coords) for a in polys(g)])
        local_ground=ground.sample(enu.lon0,enu.lat0)
        lowest=min(ground.sample(enu.lon0+x/enu.m_per_lon,enu.lat0-z/enu.m_per_lat) for x,z in points)
        ground_y=min(-2.8,lowest-local_ground-2.8)
        if oid==581013658:crown(g,p,top,ground_y)
        elif oid==554373531:house(g,top,ground_y)
        elif oid in [1068760240,1068760241,1068760242]:
            harbour_residence(name,g,top,n,[1068760240,1068760241,1068760242].index(oid),ground_y,p.get(1414635219))
        else:façades(name,g,next(iter(p.values())),top,n,[468557019,423824985,423824984].index(oid),ground_y)


if __name__=='__main__':main()
