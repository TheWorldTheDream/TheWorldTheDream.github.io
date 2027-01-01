"""Joint, vector-bounded water and terrain for district-scale legacy grids.

Only OSM contributes wet geometry. Stage estimates never use the rendered
terrain as a lower bound. The dry mesh is a terrain TIN with extra shoreline
controls. Constraining both surfaces at all vertices of their planar overlay
keeps even narrow channels visible at both LODs. Requires Shapely >= 2.1.
"""
import re
import json
import heapq
import numpy as np
import shapely as sh
from shapely.geometry import shape

from gltf_util import MeshBuilder, compute_vertex_normals, write_glb
from vector_shoreline import _mesh


# Mean high/low pairs at Wenyan, Zhakou and Qibao. HZ airport express
# environmental assessment pp. 69–71 (1985 datum); West Lake p. 71.
HZ_EIA = ("https://epb.hangzhou.gov.cn/module/download/downfile.jsp?"
          "classid=0&filename=ae20caad4d9c4378959f9030d7e4e10f.pdf#page=71")
XIANGHU = "https://hznews.hangzhou.com.cn/chengshi/content/2011-08/01/content_3826033.htm"
GAUGES = [
    ("闻堰", 120.16, 30.12, 4.48, 4.06),
    ("闸口", 120.15, 30.206, 4.45, 3.96),
    ("七堡", 120.25, 30.278, 4.44, 3.75),
]


def water_features(wide_source, local_features):
    if wide_source.is_file():
        doc=json.loads(wide_source.read_text())
        if doc.get("sourceArchive"):
            # Fresh PBF water vector extraction already includes the core.
            # Adding simplified clipped copies would flood pier exclusions.
            return doc["features"]
        return doc["features"] + list(local_features)
    return list(local_features)


def channel_width(properties):
    kind = properties.get("waterway")
    # Only open mapped waterways are eligible. Explicit widths take precedence;
    # narrow defaults retain mapped channels whose banks have not been surveyed.
    defaults = {"river": 8.0, "canal": 4.0, "stream": 2.0}
    if kind not in defaults or properties.get("tunnel") not in (None, "no") or properties.get("covered") == "yes":
        return None
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:m)?\s*", str(properties.get("width", "")))
    if kind == "stream" and not match:
        return None
    return min(40.0, float(match[1])) if match else defaults[kind]


def osm_water_geometry(features, enu, bounds, core_bounds):
    """Union clipped polygons (including interior rings) and open channel lines."""
    def project(coords):
        return (coords - [enu.lon0, enu.lat0]) * [enu.m_per_lon, -enu.m_per_lat]

    west, south, east, north = bounds
    geographic_box = sh.box(west, south, east, north)
    clip = sh.transform(geographic_box, project)
    core = sh.transform(sh.box(*core_bounds), project)
    broad_district = sh.area(core) > 300_000_000
    detail_tolerance = 3.0 if broad_district else 0.75
    polygons, channels, widths = [], [], []
    for feature in features:
        props = feature.get("properties") or {}
        if props.get("intermittent") == "yes" or not feature.get("geometry"):
            continue
        geom = shape(feature["geometry"])
        if geom.is_empty or not geom.intersects(geographic_box):
            continue
        local = sh.transform(sh.make_valid(geom), project)
        if geom.geom_type in ("Polygon", "MultiPolygon"):
            polygons.append(sh.intersection(local, clip))
        elif geom.geom_type in ("LineString", "MultiLineString"):
            width = channel_width(props)
            if width and width > 0:
                # Unsurveyed narrow channels are useful at street scale. The
                # distant terrain retains actual mapped water polygons instead.
                channel_extent = clip if props.get("width") and width >= 8 else core
                centerline = sh.simplify(local, detail_tolerance, preserve_topology=True)
                channels.append(sh.intersection(centerline, channel_extent))
                widths.append(width)
    polygon_water = sh.union_all(polygons)
    # Preserve mapped shorelines throughout the district. Beyond the detailed
    # extent, keep larger water bodies and simplify sub-pixel shoreline details.
    context_parts = sh.get_parts(sh.difference(polygon_water, core))
    context_parts = context_parts[sh.area(context_parts) >= 150.0]
    simplified_context = sh.simplify(context_parts, 6.0, preserve_topology=True)
    core_water = sh.intersection(polygon_water, core)
    core_water = sh.intersection(sh.simplify(core_water, detail_tolerance, preserve_topology=True), core)
    polygon_water = sh.union(core_water,
                             sh.difference(sh.union_all(simplified_context), core))
    # Avoid putting an inferred ribbon over a river that already has true banks.
    # Only buffer the unmapped portions of OSM channel centre lines.
    if channels:
        local_lines = np.asarray(channels, dtype=object)
        local_lines = sh.difference(local_lines, polygon_water)
        buffered = sh.buffer(local_lines, np.asarray(widths) * .5, quad_segs=1, cap_style="flat", join_style="mitre", mitre_limit=2)
        channel_water = sh.intersection(sh.union_all(buffered), clip)
        water = sh.union(polygon_water, channel_water)
    else:
        water = polygon_water
    # Remove collection artefacts consisting solely of boundary points or lines.
    water = sh.union_all([part for part in sh.get_parts(water) if part.geom_type in ("Polygon", "MultiPolygon")])
    return water, polygon_water


def interp(xs, ys, arr, p):
    """Bilinear sample on ascending X and south-positive Z axes."""
    i = (np.searchsorted(xs, p[:, 0], side="right")-1).clip(0, len(xs)-2)
    j = (np.searchsorted(ys, p[:, 1], side="right")-1).clip(0, len(ys)-2)
    u = ((p[:, 0]-xs[i])/(xs[i+1]-xs[i])).clip(0, 1)
    v = ((p[:, 1]-ys[j])/(ys[j+1]-ys[j])).clip(0, 1)
    return ((1-v)*((1-u)*arr[j,i]+u*arr[j,i+1]) +
            v*((1-u)*arr[j+1,i]+u*arr[j+1,i+1]))


def estimate_basin(g, xs, zs, dem, fallback):
    """Use permanent-water interior samples, not shoreline peak heights."""
    left, top, right, bottom = g.bounds
    i, k = np.searchsorted(xs, [left, right])
    j, l = np.searchsorted(zs, [top, bottom])
    step = max(1, int(np.sqrt((k-i)*(l-j)/3200)))
    if i < k and j < l:
        gx, gz = xs[None,i:k:step], zs[j:l:step,None]
        if (gx.size * gz.size) > 100:
            eroded = sh.buffer(g, -max(xs[1]-xs[0], zs[1]-zs[0]))
            if not eroded.is_empty:
                g = eroded
        inside = sh.contains_xy(g, gx, gz)
        vals = dem[j:l:step, i:k:step][inside]
        vals = vals[np.isfinite(vals) & (vals > -1000)]
        if vals.size > 2:
            return float(np.percentile(vals, 35))
    return float(fallback)


def _limit_slope(points, idx, y, fixed, basin_id):
    """Propagate lower-boundary control along the actual connected mesh.

    Islands and separate ponds never exchange levels. Unsurveyed channel
    slopes are limited along edges, conservatively allowing steeper gradients
    inland. Calibrated stages cannot be moved by this approximation.
    """
    edges = np.vstack([idx[:, [0,1]], idx[:, [1,2]], idx[:, [2,0]]])
    e = np.unique(np.sort(edges, axis=1), axis=0)
    dist = np.linalg.norm(points[e[:,0]]-points[e[:,1]], axis=1)
    # A very thin triangle can be steep across its short axis even though
    # all three edges seem nearly level. Also bound by the minimum altitude.
    tri = points[idx].astype(float)
    dirs = tri - np.roll(tri,1,axis=1)
    height = np.abs(_cross(dirs[:,0], dirs[:,1]))/np.max(np.linalg.norm(dirs,axis=2),axis=1)
    _, rev = np.unique(np.sort(edges,axis=1),axis=0,return_inverse=True)
    np.minimum.at(dist,rev.ravel(),np.tile(height,3))
    bound = dist * np.where(np.min(y[e], axis=1)>35, .018, .002)
    graph = [[] for _ in points]
    for (i,j), w in zip(e.tolist(), bound.tolist()):
        graph[i].append((j,w))
        graph[j].append((i,w))
    # A level impoundment acts as one hydraulic node, including if the
    # gradual continuation of a waterway reaches its shore.
    representatives = {}
    for i in np.flatnonzero(basin_id>=0):
        j=representatives.setdefault(basin_id[i],i)
        if i!=j:
            graph[i].append((j,0.))
            graph[j].append((i,0.))
    # Uncertain DEM values must not draw down an authoritative reference.
    # Propagate the calibrated boundary first, in the opposite direction.
    if fixed.any():
        queue=[(-float(y[i]),int(i)) for i in np.flatnonzero(fixed)]
        heapq.heapify(queue)
        floor=np.full(len(y),-np.inf)
        floor[fixed]=y[fixed]
        while queue:
            val,i=heapq.heappop(queue)
            if -val<floor[i]:
                continue
            for j,dy in graph[i]:
                if not fixed[j] and -val-dy>floor[j]:
                    floor[j]=-val-dy
                    heapq.heappush(queue,(val+dy,j))
        y=np.maximum(y,floor)
    queue = [(float(z),i) for i,z in enumerate(y)]
    heapq.heapify(queue)
    while queue:
        level, i = heapq.heappop(queue)
        if level > y[i]:
            continue
        for j, dy in graph[i]:
            if not fixed[j] and level+dy < y[j]:
                y[j] = level+dy
                heapq.heappush(queue,(level+dy,j))
    return y


def water_stages(features, enu, points, idx, axis, grid, city, stage_grid):
    """Assign horizontal lakes, static sea datum, or a connected river profile."""
    p0 = [enu.lon0,enu.lat0]
    scale = [enu.m_per_lon,-enu.m_per_lat]
    def project(xy):
        return (xy-p0)*scale
    xs,zs = axis
    y = interp(*stage_grid,points)
    fixed = np.zeros(len(y),bool)
    basin_id = np.full(len(y),-1,dtype=np.int32)
    wet_pts = sh.points(points)
    tree = sh.STRtree(wet_pts)
    area_bounds = sh.box(*np.r_[points.min(axis=0),points.max(axis=0)])
    sea, basins, qriver, channels = [], [], [], []
    labels = {}
    for f in features:
        props=f.get("properties") or {}
        geom=f.get("geometry") or {}
        name=props.get("name") or props.get("name:zh")
        if geom.get("type") not in ("Polygon","MultiPolygon"):
            if city=="hangzhou" and name=="钱塘江" and geom.get("type")=="LineString":
                channels.append(sh.transform(sh.geometry.shape(geom), project))
            continue
        water=props.get("water",props.get("landuse"))
        fid=str(f.get("id") or props.get("osm_id"))
        obj=sh.transform(sh.geometry.shape(geom),project)
        if not area_bounds.intersects(obj):
            continue
        if not obj.is_valid:
            obj=sh.make_valid(obj)
        if water=="sea":
            sea.append(obj)
        elif city=="hangzhou" and fid in ("water:r8227206","8227206"):
            qriver.append(obj)
        elif water in ("lake","reservoir","pond","basin","wastewater","fishpond","swimming_pool") or (
                not water and props.get("waterway") not in ("riverbank","river","canal")
                and obj.area>100 and obj.area/max(obj.length,1)>3):
            basins.append((obj,name))
    # The tolerance accommodates the source ring simplification only.
    for ordinal,(obj,name) in enumerate(sorted(basins,key=lambda p:p[0].area)):
        ids=tree.query(obj,predicate="dwithin",distance=6.01)
        if not len(ids):
            continue
        if city=="hangzhou" and name in ("湘湖","西湖"):
            val={"湘湖":4.65,"西湖":7.15}[name]
            labels[name]=val
            fixed[ids]=True
        else:
            val=estimate_basin(obj,xs,zs,grid,np.median(y[ids]))
        y[ids]=val
        basin_id[ids]=ordinal
    for obj in sea:
        ids=tree.query(obj,predicate="dwithin",distance=3.)
        y[ids]=0.
        basin_id[ids]=-1
        fixed[ids]=True
    if channels and qriver:
        centerline=max(sh.get_parts(sh.line_merge(sh.union_all(channels))),key=lambda g:g.length)
        if centerline.coords[0][0] > centerline.coords[-1][0]:
            centerline=sh.reverse(centerline)
        stations=[sh.Point(enu.to_xz(lon,lat)) for _,lon,lat,_,_ in GAUGES]
        along=sh.line_locate_point(centerline,stations)
        levels=[round((hi+lo)/2,3) for *_,hi,lo in GAUGES]
        if not np.all(np.diff(along)>0):
            raise ValueError("Check Qiantang gauge order")
        for obj in qriver:
            ids=tree.query(obj,predicate="dwithin",distance=6.01)
            d=sh.line_locate_point(centerline,wet_pts[ids])
            # The downstream reach tapers by the last observed gradient,
            # without projecting the river slope across other water bodies.
            rate=(levels[-1]-levels[-2])/(along[-1]-along[-2])
            y[ids]=np.interp(d,along,levels)+np.maximum(0,d-along[-1])*rate
            basin_id[ids]=-1
            fixed[ids]=True
        labels["钱塘江"]={
            "midTideM":dict(zip((s[0] for s in GAUGES),levels)),
            "stationPlacement":"Approximate centreline projections. Last measured reach slope extrapolated downstream.",
            "source":HZ_EIA,
        }
    if "湘湖" in labels:
        labels["xianghuSource"]=XIANGHU
    if "西湖" in labels:
        labels["westLakeSource"]=HZ_EIA
    if sea:
        labels["seaDatumM"]=0.
    y=_limit_slope(points,idx,y,fixed,basin_id)
    return y,labels


def _bary(points, tri):
    u, v = tri[:,1]-tri[:,0], tri[:,2]-tri[:,0]
    d = points-tri[:,0]
    det = _cross(u,v)
    b, c = _cross(d,v)/det, _cross(u,d)/det
    return np.column_stack((1.-b-c,b,c))


def _cross(a,b):
    return a[:,0]*b[:,1]-a[:,1]*b[:,0]


def perimeter(idx):
    edges=np.vstack([idx[:,[0,1]],idx[:,[1,2]],idx[:,[2,0]]])
    unique,count=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
    return unique[count==1]


def cover_depth(land, li, wet, wi, clearance=.08):
    """Exact horizontal overlay test, independent of the two triangulations.

    Height difference is affine on a triangle intersection. Its maximum lies
    either at an original vertex inside the other triangle, or where two edges
    intersect. Project any deficit onto its three terrain supports using the
    available excess above the minimum stage. Taking the per-vertex max
    satisfies every constraint, including intersections inside long triangles.
    """
    lp = land[:,[0,2]].astype(float)[li]
    wp = wet[:,[0,2]].astype(float)[wi]
    ly, wy = land[:,1].astype(float)[li], wet[:,1].astype(float)[wi]
    tree = sh.STRtree(sh.polygons(lp))
    dz = np.zeros(len(land))
    for start in range(0,len(wi),3000):
        w,l=tree.query(sh.polygons(wp[start:start+3000]),predicate="intersects")
        w+=start
        mask=(ly[l].max(axis=1)+clearance>wy[w].min(axis=1))
        if not np.any(mask):
            continue
        l,w=l[mask],w[mask]
        a,b=lp[l],wp[w]
        ay,by=ly[l],wy[w]
        # Constrain the correction by the lowest stage in this very
        # triangle. Never make a deep artificial hole at a support vertex.
        excess=np.maximum(0.,ay-by.min(axis=1)[:,None]+clearance)
        def adjust(sel,weights,delta):
            if not np.any(sel):
                return
            ww=weights[sel].clip(0,1)
            diff=excess[sel]
            need=delta[sel]/np.maximum(1.e-12,np.sum(ww*diff,axis=1))
            np.maximum.at(dz,li[l[sel]].ravel(),(diff*need[:,None]).ravel())
        for k in range(3):
            c=_bary(b[:,k],a)
            gap=np.sum(c*ay,axis=1)+clearance-by[:,k]
            adjust((np.min(c,axis=1)>=-1e-9)&(gap>0),c,gap)
            c=_bary(a[:,k],b)
            gap=ay[:,k]+clearance-np.sum(c*by,axis=1)
            good=(np.min(c,axis=1)>=-1e-9)&(gap>0)
            np.maximum.at(dz,li[l[good],k],gap[good])
            kk=(k+1)%3
            r=a[:,kk]-a[:,k]
            for j in range(3):
                jj=(j+1)%3
                s=b[:,jj]-b[:,j]
                denom=_cross(r,s)
                base=b[:,j]-a[:,k]
                with np.errstate(divide="ignore",invalid="ignore"):
                    t,u=_cross(base,s)/denom,_cross(base,r)/denom
                ok=(t>=0)&(t<=1)&(u>=0)&(u<=1)
                if not np.any(ok):
                    continue
                t,u=t[ok],u[ok]
                deficit=ay[ok,k]*(1-t)+ay[ok,kk]*t+clearance-by[ok,j]*(1-u)-by[ok,jj]*u
                di,dj=excess[ok,k],excess[ok,kk]
                frac=np.maximum(0.,deficit)/np.maximum(1.e-12,di*(1-t)+dj*t)
                np.maximum.at(dz,li[l[ok],k],frac*di)
                np.maximum.at(dz,li[l[ok],kk],frac*dj)
    return dz


def terrain_tin(grid, enu, water_pos, wi, low):
    """Extra shoreline vertices preserve bank relief in a finite-size TIN."""
    lons,lats,heights,_,trees,_,urban,crops=grid
    xs=(lons-enu.lon0)*enu.m_per_lon
    zs=-(lats-enu.lat0)*enu.m_per_lat
    p=np.stack(np.meshgrid(xs,zs),axis=-1).reshape(-1,2)
    total=21300 if low else 89500
    wet=water_pos[:,[0,2]]
    delta=interp(xs,zs,heights,wet)-water_pos[:,1]
    # Keep separated controls per neighbourhood, favouring the worst
    # terrain/stage mismatches (reservoirs in high relief, steep estuaries).
    candidates=np.arange(len(wet))
    count=total-len(p)
    if count<=0:
        raise ValueError("Terrain control grid exceeds the LOD budget")
    if len(candidates)>count:
        priority=np.argsort(-np.abs(delta),kind="stable")
        step=np.sqrt(np.prod(np.ptp(wet,axis=0))/count)*.09
        while len(candidates)>count:
            keys=np.floor(wet[priority]/step).astype(np.int64)
            _,select=np.unique(keys,axis=0,return_index=True)
            candidates=priority[select]
            step*=1.18
        missing=np.ones(len(wet),bool)
        missing[candidates]=False
        candidates=np.r_[candidates,priority[missing[priority]][:count-len(candidates)]]
    # Preserve measured grade everywhere except directly on the water mesh.
    ground_pts=np.vstack((p,wet[candidates])).astype(np.float32)
    tin=sh.delaunay_triangles(sh.multipoints(ground_pts))
    tri=sh.get_coordinates(tin).reshape(-1,4,2)[:,:3,:]
    cross=_cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    tri[cross>0]=tri[cross>0,::-1]
    pts,li=np.unique(tri[np.abs(cross)>1.e-8].reshape(-1,2),axis=0,return_inverse=True)
    li=li.reshape(-1,3).astype(np.uint32)
    h=interp(xs,zs,heights,pts)
    wet_tri=water_pos[:,[0,2]][wi].astype(float)
    on_water, inside=sh.STRtree(sh.polygons(wet_tri)).query(sh.points(pts),predicate="intersects")
    bary=_bary(pts[on_water],wet_tri[inside])
    # Give the renderer actual water depth, not a coincident support
    # surface. The dark channel bed is visual support, not bathymetry.
    rim=perimeter(wi)
    margin=sh.STRtree(sh.linestrings(wet[rim]))
    def depth(points):
        k,d=margin.query_nearest(sh.points(points),return_distance=True,all_matches=False)
        result=np.zeros(len(points))
        result[k[0]]=.19+2.16*np.minimum(1.,d/28.)
        return result
    h[on_water]=(bary*water_pos[:,1][wi[inside]]).sum(axis=1)-depth(pts[on_water])
    a,b=sh.STRtree(sh.points(pts)).query(sh.points(wet[candidates]),predicate="intersects")
    h[b]=water_pos[candidates[a],1]-depth(pts[b])
    positions=np.insert(pts,1,h,axis=1).astype(np.float32)
    positions[:,1]-=cover_depth(positions,li,water_pos,wi)
    tree=interp(xs,zs,trees,pts)
    urban=interp(xs,zs,urban,pts)
    crop=interp(xs,zs,crops,pts)
    w=tree+urban+crop+.25
    colors=(np.array([.24,.28,.30])*.25+np.outer(tree,[.16,.33,.23])+
            np.outer(urban,[.23,.26,.31])+np.outer(crop,[.28,.36,.24]))/w[:,None]
    colors[on_water]=(.055,.095,.12)
    n=compute_vertex_normals(positions,li.ravel())
    a,b,c=positions[li].transpose(1,0,2)
    flip=np.einsum("ij,ikj->ik",np.cross(b-a,c-a),n[li])<=0
    n[li[flip]]=(0.,1.,0.)
    mb=MeshBuilder("terrain_surface",metallic=.02,roughness=.92,use_vertex_color=True)
    mb.add_mesh(positions,li.ravel(),nor=n,uv=pts/30.,col=colors)
    return mb

def river_path(features, enu, bounds, water, vertices, indices, configured=()):
    """Clip a surveyed axis or an explicit local route to navigable display water.

    Keep one continuous segment, never connect across intervening land. The
    margin covers the renderer's 36 m boat, 45 m trailing wake and 5 m offset.
    This is visual clearance, not a marine navigation or tidal-depth product.
    """
    def project(coords):
        return (coords-[enu.lon0,enu.lat0])*[enu.m_per_lon,-enu.m_per_lat]

    core=sh.transform(sh.box(*bounds),project)
    large=[p for p in sh.get_parts(water) if p.area>30000 and p.intersects(core)]
    if not large:
        return []
    safe=sh.intersection(sh.union_all(sh.buffer(large,-52.,quad_segs=4)),core)
    if safe.is_empty:
        return []

    def longest(lines):
        stretches=[]
        for line in lines:
            if not line.intersects(safe):
                continue
            for piece in sh.get_parts(line.intersection(safe)):
                if piece.geom_type=="LineString" and piece.length>=350.:
                    stretches.append(piece)
        return max(stretches,key=lambda p:p.length,default=None)

    chosen=None
    if configured and len(configured)>1:
        ll=np.asarray(configured,dtype=float)
        # Old city defaults were a fixed eleven-point diagonal at the
        # district origin. This is not evidence of a real river or ferry.
        placeholder=len(ll)==11 and np.allclose(np.diff(ll,axis=0),[.0024,.0016],atol=.000011)
        if not placeholder:
            chosen=longest([sh.LineString(project(ll))])
    if chosen is None:
        lines=[]
        for f in features:
            props=f.get("properties") or {}
            geo=f.get("geometry") or {}
            if geo.get("type") not in ("LineString","MultiLineString"):
                continue
            if props.get("route")!="ferry" and props.get("waterway") not in ("river","canal"):
                continue
            if props.get("tunnel") not in (None,"no") or props.get("intermittent")=="yes":
                continue
            line=sh.transform(shape(geo),project)
            if line.intersects(core):
                lines.append(line)
        if lines:
            chosen=longest(sh.get_parts(sh.line_merge(sh.union_all(lines))))
    if chosen is None:
        return []
    coords=np.round(sh.get_coordinates(sh.segmentize(chosen,50.)),2)
    wet=vertices[:,[0,2]].astype(float)[indices]
    i,j=sh.STRtree(sh.polygons(wet)).query(sh.points(coords),predicate="intersects")
    rows,first=np.unique(i,return_index=True)
    if len(rows)!=len(coords):
        return []
    faces=j[first]
    weights=_bary(coords,wet[faces])
    levels=np.sum(weights*vertices[:,1][indices[faces]],axis=1)
    return np.insert(coords,1,levels.round(4),axis=1).tolist()



def build_district(region, features, dem, ground, lc, enu, stage, sources, water_only=None,
                   configured=()):
    from build_region import _eval_extended_terrain_grid
    ctx=sources/"wide-context.npz"
    wide=sources/"wide-water.geojson"
    city=sources.name
    grids=[_eval_extended_terrain_grid(dem,ground,lc,c,r,skirt_rings=16,
                                      wide_ctx_path=ctx, water_elev_arr=stage)
           for c,r in [(69,61),(164,154)]]
    lons,lats,_,heights,*_=grids[1]
    bounds=dem.bounds
    if wide.exists() and ctx.exists():
        with np.load(ctx) as cache:
            w,s,e,n=cache["bounds"]
        bounds=[max(w,lons[0]),max(s,lats[-1]),min(e,lons[-1]),min(n,lats[0])]
    feats=water_features(wide,features)
    has_coast=any((f.get("properties") or {}).get("water")=="sea" for f in feats)
    if has_coast:
        feats=[f for f in feats if (f.get("properties") or {}).get("natural") not in ("bay","strait")]
    water,polygon_water=osm_water_geometry(feats,enu,bounds,dem.bounds)
    if water.is_empty:
        # A dry district is valid. Keep the ground mesh without fabricating
        # a nearby stream, an ocean plane or a navigable path.
        from build_region import build_terrain_glb
        terrain=[None if water_only else build_terrain_glb(
            region/f"terrain/terrain-{lod}.glb",dem,ground,lc,enu,cols,rows,stage)
            for lod,cols,rows in (("low",69,61),("mid",164,154))]
        return *terrain, {"triangles":0,"bytes":0,"riverPath":[],
                          "waterModel":{"source":"OpenStreetMap contributors (ODbL-1.0)",
                                        "method":"No mapped surface water inside the source extent.",
                                        "mappedAreaM2":0,"surfaceAreaM2":0}}
    mapped=water
    core=sh.transform(sh.box(*dem.bounds),
                      lambda xy:(xy-[enu.lon0,enu.lat0])*[enu.m_per_lon,-enu.m_per_lat])
    for tolerance, context_min, step in [(0.,150,700.),(4.,500,900.),(6.,1500,1150.),
                                         (9.,3500,1400.),(14.,8000,1700.)]:
        if tolerance:
            # Keep every core water body, including small ponds. Thin only
            # the distant context and retain holes when simplifying large
            # rural districts with tens of thousands of aquaculture ponds.
            pieces=sh.get_parts(mapped)
            keep=sh.intersects(core,pieces)|(sh.area(pieces)>=context_min)
            water=sh.simplify(sh.union_all(pieces[keep]),tolerance,preserve_topology=True)
        left,top,right,bottom=water.bounds
        xs=np.arange(np.floor(left/step)*step,right+step,step)
        zs=np.arange(np.floor(top/step)*step,bottom+step,step)
        cells=sh.box(xs[:-1],zs[:-1,None],xs[1:],zs[1:,None]).ravel()
        sh.prepare(water)
        parts=sh.intersection(cells[sh.intersects(water,cells)],water)
        wet,wi=_mesh(parts[sh.area(parts)>.001])
        if len(wet)*32+len(wi)*12<=3*1024**2-4096:
            break
    else:
        raise ValueError(f"Water too detailed {len(wet)}, {len(wi)}")
    triangles=wet[wi].astype(float)
    area=np.abs(_cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])).sum()*.5
    if abs(area-water.area)>max(1,water.area*.0001):
        raise ValueError("Water triangles do not follow the mapped shore")
    # Use water samples from the original city DEM for basin estimates.
    if ctx.exists():
        with np.load(ctx) as context:
            w,s,e,n=context["bounds"]
            raw=context["dem"]
    else:
        w,s,e,n=dem.bounds
        raw=dem.arr
    axis=((np.linspace(w,e,raw.shape[1])-enu.lon0)*enu.m_per_lon,
          -(np.linspace(n,s,raw.shape[0])-enu.lat0)*enu.m_per_lat)
    stage_grid=((lons-enu.lon0)*enu.m_per_lon,-(lats-enu.lat0)*enu.m_per_lat,heights)
    levels,labels=water_stages(feats,enu,wet,wi,axis,raw,city,stage_grid)
    wp=np.insert(wet,1,levels,axis=1).astype(np.float32)
    water_mb=MeshBuilder("water_surface",base_color=(.07,.34,.52,.94),metallic=.35,
                         roughness=.14,double_sided=True,alpha_mode="BLEND")
    water_mb.add_mesh(wp,wi.ravel(),uv=wet*.012)
    water_stats=write_glb(water_only or region/"water/water.glb",[water_mb],"OSMVectorWater")
    print(f"  {water.area/1e6:.3f} km², {len(wi)} water triangles, stages {labels}",flush=True)
    stats=[]
    for grid,lod in zip(grids,("low","mid")):
        if water_only:
            stats.append(None)
            continue
        terrain=terrain_tin(grid,enu,wp,wi,lod=="low")
        stats.append(write_glb(region/f"terrain/terrain-{lod}.glb",[terrain],f"terrain-{lod}"))
    water_stats["waterModel"]={
        "source":"OpenStreetMap water polygons and open waterways (ODbL-1.0)",
        "method":"Union of mapped banks preserving holes. Missing open canal or river widths estimated along mapped lines. Raster classes never extend the water boundary.",
        "mappedAreaM2":round(polygon_water.area,2),"surfaceAreaM2":round(water.area,2),
        "shorelineSimplificationM":{"detailed":3. if core.area>300_000_000 else .75,
                                     "context":6.,"additional":tolerance},
        "contextMinimumAreaM2":context_min,
        "elevationMethod":"Local DEM estimates with gradient-limited connecting reaches. Level lake and reservoir stages use interior samples or a local fallback. TIN shoreline controls and triangle intersection constraints maintain 0.08 m minimum terrain clearance at both LODs. Not bathymetry or live tide.",
        "stageReferences":labels,
        "rangeM":[round(float(levels.min()),4),round(float(levels.max()),4)]
    }
    if city=="hangzhou":
        water_stats["waterModel"]["datumNote"]=(
            "Qiantang station mid-tides use the 1985 national datum. Yellow Sea lake levels use the published normal West Lake control and midpoint of the 4.5–4.8 m Xianghu Phase II range, extended across its mapped lake. Approximate alignment to terrain, no geoid conversion.")
    if not water_only:
        water_stats["riverPath"]=river_path(feats,enu,dem.bounds,water,wp,wi,configured)
        water_stats["waterModel"]["navigation"]={
            "points":len(water_stats["riverPath"]),
            "method":"One continuous mapped river, ferry or configured route clipped using a nominal 52 m inward bank buffer. Heights sampled on the rendered triangles. Empty if no qualifying route.",
        }
    return stats[0],stats[1],water_stats
