"""Photo-backed brick surface for the genuine Lombard Street centerline.

The caller supplies a validated full-way elevation profile and the actual
source road segment (possibly clipped by a region or city tile). No other road
is affected. The red brick pattern is generated procedurally, using observed
material colors without copying any reference-image pixels.
"""
from math import ceil
import random
import struct
import zlib

import numpy as np
import shapely as sh
from shapely.geometry import LineString, Point

from gltf_util import MeshBuilder


def brick_texture():
    width,height=384,256
    brick_w,brick_h=64,32
    rng=random.Random(402111597)
    palette=[[rng.randint(-14,14) for _ in range(7)] for _ in range(8)]
    pixels=bytearray()
    for y in range(height):
        pixels.append(0)  # PNG scanline filter type 0.
        row=y//brick_h
        for x in range(width):
            sx=(x+(32 if row%2 else 0))%width
            # Actual red/brown pavers separated by narrow light mortar joints.
            mortar=(sx%brick_w<3 or y%brick_h<3)
            if mortar:base=(97,77,62)
            else:
                variation=palette[row][sx//brick_w]+rng.randint(-3,3)
                base=(max(0,126+variation),max(0,47+variation//2),max(0,37+variation//3))
            pixels.extend((*base,255))
    def chunk(kind,content):
        return struct.pack('>I',len(content))+kind+content+struct.pack('>I',zlib.crc32(kind+content)&0xffffffff)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))+
            chunk(b'IDAT',zlib.compress(bytes(pixels),9))+chunk(b'IEND',b''))


def make_brick_builder():
    return MeshBuilder('sf_lombard_red_brick',base_color=(1,1,1,1),metallic=.02,
                       roughness=.82,base_color_png=brick_texture())


def surface_profiles(line, enu, profile):
    """Sample the genuine road strip in the local frame for road and terrain."""
    records=profile.get('samples',[])
    width=float(profile.get('widthM',3.9))
    if len(records)<2 or not 2.0<=width<=6.0 or not profile.get('source'):
        return None
    full=np.asarray([enu.to_xz(s['lon'],s['lat']) for s in records],dtype=float)
    chain=LineString(full)
    lengths=np.r_[0,np.cumsum(np.linalg.norm(np.diff(full,axis=0),axis=1))]
    elev=np.asarray([[s['left'],s['center'],s['right']] for s in records],dtype=float)
    if not np.isfinite(elev).all() or chain.length<.1 or np.any(np.diff(lengths)<=.00001):return None
    local=np.asarray([enu.to_xz(float(c[0]),float(c[1])) for c in line],dtype=float)
    local_chain=LineString(local)
    if local_chain.length<.1:return None
    # The full OSM profile is the common reference, including tile-clipped
    # segments. Project their endpoints to it and keep longitudinal UVs aligned.
    stations=np.asarray([chain.project(Point(q)) for q in local],dtype=float)
    s0,s1=float(stations[0]),float(stations[-1]);a,b=min(s0,s1),max(s0,s1)
    if b-a<.1:return None
    interior=lengths[(lengths>a+1e-5)&(lengths<b-1e-5)]
    anchors=np.r_[a,interior,b]
    dist=[]
    for first,second in zip(anchors[:-1],anchors[1:]):
        dist.extend(np.linspace(first,second,max(2,ceil((second-first)/.65)+1))[:-1])
    dist.append(b);dist=np.asarray(dist)
    profiles=[]
    for s in dist:
        i=max(0,min(len(full)-2,int(np.searchsorted(lengths,s,side='right')-1)))
        center=np.array(chain.interpolate(float(s)).coords[0],float)
        q0=np.array(chain.interpolate(max(0,float(s)-.6)).coords[0],float)
        q1=np.array(chain.interpolate(min(chain.length,float(s)+.6)).coords[0],float)
        delta=q1-q0;norm=np.linalg.norm(delta)
        if norm<1e-5:delta=full[i+1]-full[i];norm=np.linalg.norm(delta)
        tangent=delta/norm;left=np.array([tangent[1],-tangent[0]])
        ys=[float(np.interp(s,lengths,elev[:,j]))+.12 for j in range(3)]
        pts=[]
        for d,y in zip((width/2,0.,-width/2),ys):
            q=center+d*left;pts.append((float(q[0]),y,float(q[1])))
        profiles.append(pts)
    return dist, np.asarray(profiles), width


def add_surface(builder, line, enu, profile):
    """Tessellate a genuine source segment with measured transverse slope."""
    sampled = surface_profiles(line, enu, profile)
    if sampled is None:
        return False
    dist, profiles, width = sampled
    # UV tile dimensions 1.2m x .8m. Each paver repeats approximately .2 x .1m.
    for i,(p,q) in enumerate(zip(profiles[:-1],profiles[1:])):
        for j in (0,1):
            vertices=[p[j],p[j+1],q[j+1],q[j]]
            uv=[(j*width/2/1.2,dist[i]/.8),((j+1)*width/2/1.2,dist[i]/.8),
                ((j+1)*width/2/1.2,dist[i+1]/.8),(j*width/2/1.2,dist[i+1]/.8)]
            if np.cross(np.array(vertices[1])-vertices[0],np.array(vertices[2])-vertices[0])[1]<0:
                vertices=vertices[::-1];uv=uv[::-1]
            builder.add_quad(*vertices,*uv)
    return True


class RoadSubgrade:
    """Exact facet-interpolated subgrade from the same rendered road strip."""

    def __init__(self, triangles):
        self.triangles = np.asarray(triangles, dtype=float)
        self.xz = self.triangles[:, :, [0, 2]]
        self.polygons = sh.polygons(self.xz)
        self.tree = sh.STRtree(self.polygons)

    def __call__(self, xz):
        points = sh.points(xz)
        i, j = self.tree.query(points, predicate="dwithin", distance=.004)
        corners = self.xz[j]
        u, v = corners[:, 1]-corners[:, 0], corners[:, 2]-corners[:, 0]
        d = xz[i]-corners[:, 0]
        det = u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]
        a = (d[:, 0]*v[:, 1] - d[:, 1]*v[:, 0])/det
        b = (u[:, 0]*d[:, 1] - u[:, 1]*d[:, 0])/det
        y = self.triangles[j, :, 1]
        height = y[:, 0] + a*(y[:, 1]-y[:, 0]) + b*(y[:, 2]-y[:, 0]) - .15
        result = np.full(len(xz), np.inf)
        np.minimum.at(result, i, height)
        if not np.isfinite(result).all():
            raise ValueError("Lombard terrain vertex lies outside measured road strip")
        return result


def terrain_grade_profiles(line, enu, profile):
    sampled = surface_profiles(line, enu, profile)
    if sampled is None:
        raise ValueError("Invalid measured Lombard road profile")
    _, profiles, _ = sampled
    halves = [[], []]
    for p, q in zip(profiles[:-1], profiles[1:]):
        for j in (0, 1):
            quad = np.array([p[j], p[j+1], q[j+1], q[j]])
            if np.cross(quad[1]-quad[0], quad[2]-quad[0])[1] < 0:
                quad = quad[::-1]
            for ids in ([0, 1, 2], [0, 2, 3]):
                tri = quad[ids]
                if abs(np.cross(tri[1]-tri[0], tri[2]-tri[0])[1]) > 1e-9:
                    halves[j].append(tri)
    grade = RoadSubgrade(halves[0]+halves[1])
    # Keep independent constrained half-strips so the cross-slope center
    # line becomes a triangulation edge, as do the measured outer edges.
    return [(sh.union_all(sh.polygons(np.asarray(side)[:, :, [0,2]])),grade) for side in halves]
