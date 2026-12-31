#!/usr/bin/env python3
"""Source-specific geometric reconstruction of 15 completed Sydney CBD towers.

Each building retains its mapped parent and mapped tower parts. Distinct crown,
facade and podium features were inspected on photographs; see per-building audits.
"""
from __future__ import annotations
import argparse,json,math,zipfile
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape,box,Polygon,Point,LineString
from shapely.affinity import translate,scale
from build_region import RasterGrid
from gltf_util import REPO_ROOT,write_glb
import build_sydney_town_hall_towers as base
from build_sydney_town_hall_towers import Tower,inset,local,polys,mesh
import build_sf_civic_plaza_landmarks as kit

ROOT=REPO_ROOT
DISTRICTS=('king-street-north','pitt-street-sydney-tower')
# rank: slug, material palette, bay spacing, window fraction, inset, podium/body
STYLE={
43:('85-castlereagh',(.24,.34,.40),(.15,.32,.46),(.74,.79,.82),3.4,.94,.10,29),
50:('swissotel-sydney',(.66,.49,.37),(.22,.45,.49),(.65,.61,.53),3.0,.71,.39,30),
55:('bankers-trust-tower',(.66,.63,.54),(.25,.44,.47),(.70,.72,.67),3.5,.80,.25,16),
58:('420-george-street',(.64,.66,.64),(.18,.39,.51),(.68,.77,.79),3.8,.92,.14,20),
61:('york-and-george',(.68,.66,.61),(.19,.36,.44),(.69,.75,.76),3.0,.94,.14,21),
98:('135-on-king',(.22,.39,.43),(.16,.42,.53),(.36,.58,.63),3.6,.95,.05,118),
106:('law-courts-building',(.69,.61,.47),(.18,.24,.25),(.43,.38,.30),3.7,.93,.62,114),
18:('anz-tower',(.26,.35,.43),(.12,.27,.45),(.65,.73,.81),3.5,.93,.10,17),
38:('parkline-place',(.31,.26,.21),(.22,.32,.37),(.39,.32,.27),3.2,.91,.14,154.55),
59:('park-regis-city-centre',(.66,.50,.37),(.23,.28,.30),(.50,.43,.34),3.0,.76,.40,16.5),
60:('victoria-towers',(.69,.47,.35),(.19,.34,.40),(.81,.79,.71),3.6,.80,.28,32),
88:('stockland-centre',(.70,.46,.35),(.18,.38,.51),(.69,.49,.37),3.3,.78,.35,123),
89:('111-castlereagh',(.74,.67,.53),(.26,.36,.40),(.57,.44,.30),3.3,.90,.12,34),
114:('defence-plaza',(.35,.38,.42),(.12,.24,.35),(.78,.80,.77),3.5,.90,.17,108),
141:('201-elizabeth-street',(.75,.70,.60),(.17,.24,.28),(.70,.65,.55),3.05,.63,.48,165),
}

def part(m,parts,key):
    return local(shape(parts['way/'+str(key)]['geometry']),m.lon,m.lat,m.angle).intersection(m.outer.buffer(.5)).buffer(0).simplify(.12,preserve_topology=True)

def rounded(g,r=.85):
    s=g.buffer(-r,join_style=1).buffer(r,quad_segs=4,join_style=1).intersection(g)
    return s if s.area>g.area*.72 else g

def band(m,g,y0,y1,depth=.15,mat=None):
    """Real projecting spandrel with top/bottom faces; supports curved outlines."""
    mat=mat or m.trim
    for f in m.edges(g):
        a,b=-f.w/2,f.w/2
        f.quad(mat,(a,y0,depth),(b,y0,depth),(b,y1,depth),(a,y1,depth))
        f.quad(mat,(a,y1,depth),(b,y1,depth),(b,y1,0),(a,y1,0))
        f.quad(mat,(a,y0,0),(b,y0,0),(b,y0,depth),(a,y0,depth))

def glasswall(m,g,lo,hi,N,*,band_height=.18,depth=.12,beam_every=1,mat=None,slope=None,upper=None,bronze=False,secondary=0):
    """Recessed curtain panels with actual spandrels and subtle emissive panes.

    Optional sloping crown clips horizontal storeys against the observed roof plane.
    Short polygon edges are real facets of the glazing, including mapped curves.
    """
    h=(hi-lo)/N;frame=mat or m.frame
    for f in m.edges(g):
        nc=max(1,round(f.w/m.cfg['spacing']));w=f.w/nc
        def top(u):
            x=f.x+f.tx*u;z=f.z+f.tz*u
            return min(hi,slope(x,z)) if slope else hi
        def patch(material,a,b,y0,y1,d=0):
            t0,t1=top(a),top(b)
            if y0>=max(t0,t1):return
            y0a,y0b=min(y0,t0),min(y0,t1);y1a,y1b=min(y1,t0),min(y1,t1)
            if max(y1a-y0a,y1b-y0b)<.005:return
            f.quad(material,(a,y0a,d),(b,y0b,d),(b,y1b,d),(a,y1a,d))
        for j in range(nc):
            a=-f.w/2+j*w;b=a+w;gap=min(.11,w*.12);a1=a+gap;b1=b-gap
            for i in range(N):
                y=lo+i*h;bottom=y+h*band_height;end=y+h-.04
                if y>=max(top(a),top(b)):break
                patch(frame,a,b,y,bottom,depth)
                patch(frame,a,a1,bottom,end,0)
                patch(frame,b1,b,bottom,end,0)
                patch(m.lit if (i*11+j*7+int(m.row['rank']))%31<5 else m.glass,a1,b1,bottom,end,-depth)
                # Real narrow perimeter mullions and sloped/flat horizontal grid.
                if bottom<min(top(a1),top(b1)) and end<=min(top(a1),top(b1)):
                    f.quad(frame,(a1,bottom,0),(a1,bottom,-depth),(a1,end,-depth),(a1,end,0))
                    f.quad(frame,(b1,bottom,-depth),(b1,bottom,0),(b1,end,0),(b1,end,-depth))
                    f.quad(frame,(a1,bottom,-depth),(a1,bottom,depth),(b1,bottom,depth),(b1,bottom,-depth))
                    # Subdivided glass units, where documented on the particular
                    # elevation, carry physically recessed slim metal jambs.
                    if secondary and w>=1.5:
                        for k in range(1,secondary+1):
                            u=a1+(b1-a1)*k/(secondary+1)
                            f.box(m.dark,u,(bottom+end)/2,-depth+.035,.048,end-bottom,.080)
                if not bronze and beam_every and i%beam_every==0:
                    patch(frame,a,b,end,y+h,depth*.75)
    if slope:
        for p in polys(g):
            for t in sh.get_parts(sh.constrained_delaunay_triangles(p)):
                cs=list(t.exterior.coords)[:3]
                if sum(cs[i][0]*cs[(i+1)%3][1]-cs[(i+1)%3][0]*cs[i][1] for i in range(3))>0:cs.reverse()
                pts=np.array([m.point(x,slope(x,z),z) for x,z in cs]);m.roof.add_mesh(pts,np.array([0,1,2]),uv=pts[:,[0,2]]/4)
        for f in m.edges(g):
            a=(f.x-f.tx*f.w/2,f.z-f.tz*f.w/2);b=(f.x+f.tx*f.w/2,f.z+f.tz*f.w/2)
            m.tube(frame,(a[0],slope(*a),a[1]),(b[0],slope(*b),b[1]),.19,6)
    else:m.cap(g if upper is None else g.difference(upper),hi)
    m.record(g,lo,hi,N)

def tiered(m,levels,lo,kind='glass',spacing=3.9,**opts):
    """Union all source parts active at each surveyed/estimated top elevation."""
    tiers=sorted({height for g,height in levels});previous=lo
    for i,h in enumerate(tiers):
        g=sh.union_all([p for p,t in levels if t>=h]);above=sh.union_all([p for p,t in levels if t>h])
        if g.is_empty or h<=previous:continue
        n=max(1,round((h-previous)/spacing))
        if kind=='glass':glasswall(m,g,previous,h,n,upper=above,**opts)
        else:m.wall(g,previous,h,n,kind,upper=above)
        previous=h

def plant(m,g,roof,height=2.2):
    # Generic service equipment scale rather than a claimed survey of individual units.
    p=g.buffer(-1.3)
    if p.is_empty:return
    x0,z0,x1,z1=p.bounds
    for x,z in [(x0+(x1-x0)*.31,z0+(z1-z0)*.45),(x0+(x1-x0)*.68,z0+(z1-z0)*.52)]:
        item=box(x-2.1,z-1.6,x+2.1,z+1.6)
        if p.contains(item):m.solid(item,roof,roof+height,m.dark)

def westfield(m,parts):
    t=part(m,parts,538119417);wing=part(m,parts,197801073);wing2=part(m,parts,335687875)
    m.wall(m.outer,.15,29,7,'podium',upper=sh.union_all([t,wing,wing2]))
    # All associated podium wings retain their actual plan, distinct from the elliptical tower.
    tiered(m,[(wing.difference(t),47),(wing2.difference(t),71)],29,kind='podium',spacing=3.85)
    x0,z0,x1,z1=t.bounds
    if x1-x0>=z1-z0:slope=lambda x,z:124+(x-x0)/(x1-x0)*27
    else:slope=lambda x,z:124+(z-z0)/(z1-z0)*27
    podium_roof=m.roof;m.roof=m.glass
    glasswall(m,t,29,151,32,band_height=.13,depth=.11,slope=slope)
    m.roof=podium_roof
    # Glazed sloped roof and metallic T/cross web visible in elevated photographs.
    for x in np.arange(x0+2,x1,3.6):
        for line in sh.get_parts(t.intersection(LineString([(x,z0-1),(x,z1+1)]))):
            if line.geom_type!="LineString" or line.length<.8:continue
            a,b=list(line.coords)[0],list(line.coords)[-1]
            m.tube(m.frame,(a[0],slope(*a)+.05,a[1]),(b[0],slope(*b)+.05,b[1]),.045,5)
    for z in np.arange(z0+2,z1,3.6):
        for line in sh.get_parts(t.intersection(LineString([(x0-1,z),(x1+1,z)]))):
            if line.geom_type!="LineString" or line.length<.8:continue
            a,b=list(line.coords)[0],list(line.coords)[-1]
            m.tube(m.frame,(a[0],slope(*a)+.05,a[1]),(b[0],slope(*b)+.05,b[1]),.045,5)
    for line in sh.get_parts(t.intersection(LineString([(x0+(x1-x0)*.61,z0-2),(x0+(x1-x0)*.61,z1+2)]))):
        if line.geom_type!="LineString" or line.length<1:continue
        a,b=list(line.coords)[0],list(line.coords)[-1];m.tube(m.trim,(a[0],slope(*a)+.10,a[1]),(b[0],slope(*b)+.10,b[1]),.30,7)
    # Light metallic sloping perimeter / central roof web, seen in close elevated photos.
    c=t.centroid;cs=list(t.exterior.coords);rim=sorted(cs,key=lambda p:slope(*p))
    a=rim[0];b=rim[-1];m.tube(m.trim,(a[0],slope(*a)+.09,a[1]),(b[0],slope(*b)+.09,b[1]),.30,10)
    m.tower=t

def swissotel(m,parts):
    t=m.tower;u=inset(t,.93,.95)
    m.wall(m.outer,.15,30,8,'podium',upper=t)
    m.wall(t,30,127.2,26,'hilton',upper=u)
    m.wall(u,127.2,137.5,3,'hilton')
    m.solid(u,137.5,141,m.trim)
    for f in m.edges(t):
        if f.w<2:continue
        for i in range(max(2,round(f.w/5))):
            x=-f.w/2+(i+.5)*f.w/max(2,round(f.w/5))
            f.box(m.trim,x,(30+137)/2,.20,.35,107,.38)
    band(m,u,139.7,140.2,.18,m.trim)

def bankers(m,parts):
    tiers=[(part(m,parts,key),h) for key,h in [(542833795,83),(542856594,99),(542856593,111),(542856592,126),(542856620,134)]]
    m.wall(m.outer,.15,16,4,'podium',upper=sh.union_all([g for g,_ in tiers]))
    tiered(m,tiers,16,kind='glass',spacing=3.5,band_height=.20,depth=.22)
    crown=tiers[-1][0];x0,z0,x1,z1=crown.bounds
    # The angled overhanging roof cap stands above the narrow top tier.
    roof=crown.buffer(.85,join_style=2);slope=lambda x,z:135+2.8*(x-x0)/(x1-x0)
    glasswall(m,roof,134,138,1,band_height=.65,depth=.05,slope=lambda x,z:min(138,slope(x,z)))
    m.tower=tiers[0][0]

def george420(m,parts):
    t=part(m,parts,386563477);w=part(m,parts,544415831);r=part(m,parts,544415833);s=part(m,parts,544415834)
    m.wall(m.outer,.15,20,5,'podium',upper=sh.union_all([t,w,r,s]))
    tiered(m,[(w.difference(t),39),(r.difference(t),50),(s.difference(t),108),(t,134.0)],20,kind='glass',spacing=3.7,band_height=.13,depth=.12)
    m.solid(t,134.0,136.37,m.frame)
    x0,z0,x1,z1=t.bounds
    # Observed pale narrow vertical side/rim framing.
    for f in m.edges(t):
        if f.w<6:continue
        f.box(m.trim,-f.w/2+.20,78,.17,.35,113,.30)
    m.tower=t

def york(m,parts):
    t=m.tower;m.wall(m.outer,.15,21,6,'podium',upper=t)
    glasswall(m,t,21,132.7,33,band_height=.11,depth=.13)
    # Ribbons trace a sequence of discontinuous triangular folds along every balcony.
    for i in range(33):
        y=21+i*(111.7/33)
        for f in m.edges(t):
            if f.w<2.5:continue
            n=max(1,round(f.w/6));step=f.w/n
            for j in range(n):
                a=-f.w/2+j*step;b=a+step;mid=(a+b)/2
                depth=.20+(1.35 if (i+j)%2==0 else .48)
                d0=.20;d1=depth;d2=.24;th=.44
                for aa,bb,da,db in [(a,mid,d0,d1),(mid,b,d1,d2)]:
                    f.quad(m.trim,(aa,y,da),(bb,y,db),(bb,y+th,db),(aa,y+th,da))
                    f.quad(m.trim,(aa,y+th,0),(aa,y+th,da),(bb,y+th,db),(bb,y+th,0))
                    f.quad(m.glass,(aa,y+th,da-.025),(bb,y+th,db-.025),(bb,y+1.13,db-.025),(aa,y+1.13,da-.025))
                    # Actual faceted balcony glazing has a slender metal handrail
                    # over the glass and upright mullion profiles at panel joints.
                    m.tube(m.frame,f.p(aa,y+1.15,da),f.p(bb,y+1.15,db),.048,6)
                    u=(aa+bb)/2;d=(da+db)/2
                    f.box(m.frame,u,y+(th+1.13)/2,d,.045,1.13-th,.064)
    m.solid(t,132.7,135,m.frame)

def king135(m,parts):
    g=m.outer;x0,z0,x1,z1=g.bounds
    # Twin offset blue volumes overlap via a dark inset link; plan remains exact below shoulders.
    split=(x0+x1)/2
    a=g.intersection(box(x0-1,z0-1,split+.55,z1+1));b=g.difference(a)
    m.wall(g,.15,10.8,3,'podium',upper=g)
    glasswall(m,g,10.8,107.4,26,band_height=.13,depth=.09,upper=sh.union_all([a,b]),secondary=1)
    glasswall(m,a,107.4,118,3,band_height=.13,depth=.09,secondary=1)
    glasswall(m,b,107.4,112.8,2,band_height=.13,depth=.09,secondary=1)
    for f in m.edges(a):
        if f.w>4:f.box(m.frame,0,117.8,.11,f.w,.30,.30)

def courts(m,parts):
    g=m.outer;upper=inset(g,.87,.86)
    # Court offices with deep horizontal projecting floor edges and continuous dark window ribbons.
    m.wall(g,.15,9.5,2,'podium',upper=g)
    glasswall(m,g,9.5,108,27,band_height=.34,depth=.58,mat=m.stone,secondary=2)
    for i in range(1,28):
        y=9.5+i*98.5/27;band(m,g,y-.40,y+.06,.55,m.trim)
    m.solid(g,108,111.5,m.stone)
    plant(m,upper,111.5,2.5)
    # Thin full height side concrete end piers and rooftop perimeter.
    for f in m.edges(g):
        if f.w>10:
            divisions=max(2,round(f.w/7.9))
            for j in range(divisions+1):
                u=-f.w/2+.35+(f.w-.7)*j/divisions
                f.box(m.trim,u,60.5,.25,.55,102,.47)
    m.cap(g,111.5)

def anz(m,parts):
    t=m.tower;m.wall(m.outer,.15,17,4,'podium',upper=t)
    x0,z0,x1,z1=t.bounds
    # Sloped upper edge and structural screen project above the glazed main wedge.
    axis_x=(x1-x0)>(z1-z0)
    slope=(lambda x,z:173+(x-x0)/(x1-x0)*10) if axis_x else (lambda x,z:173+(z-z0)/(z1-z0)*10)
    glasswall(m,t,17,183,43,band_height=.12,depth=.12,slope=slope)
    for f in m.edges(t):
        if f.w<5:continue
        h=166/43
        for i in range(1,42):
            y=17+i*h
            f.box(m.frame,0,y,.27,f.w,.15,.47)
    # One pale swept edge frame and open structural screen, observed at the roof.
    a=(x0+1,z0+1);b=(x1-1,z1-1)
    high=(b[0],191,b[1]);low=(a[0],183,a[1]);m.tube(m.trim,low,high,.47,8)
    c=(x0+1,183,z1-1);d=(x1-1,191,z0+1)
    m.tube(m.trim,c,d,.42,8)
    for i in range(7):
        f=i/6;xa=x0+(x1-x0)*f
        # Seven horizontal metal canopy blades between the tall border ribs.
        y=183+7.2*f;m.tube(m.frame,(xa,y,z0+.5),(xa,y,z1-.5),.17,6)
    for x,z,y in [(a[0],a[1],183),(b[0],b[1],190.8),(c[0],c[2],183),(d[0],d[2],190.8)]:
        m.tube(m.frame,(x,160,z),(x,y,z),.34,8)

def parkline(m,parts):
    g=m.outer;x0,z0,x1,z1=g.bounds
    # Exact source podium, above it the paired rounded volumes separated by a dark inset seam.
    split=x0+(x1-x0)*.47
    part_a=rounded(g.intersection(box(x0-1,z0-1,split-.3,z1+1)),2.6)
    part_b=rounded(g.intersection(box(split+.3,z0-1,x1+1,z1+1)),3.0)
    t=sh.union_all([part_a,part_b]);neck=g.intersection(box(split-.48,z0+(z1-z0)*.30,split+.48,z0+(z1-z0)*.73));t=sh.union_all([t,neck]);m.tower=t
    glasswall(m,g,.15,13.9,3,band_height=.09,depth=.17,mat=m.gold,upper=t,bronze=True)
    glasswall(m,t,13.9,149.5,35,band_height=.23,depth=.13,mat=m.gold,bronze=True)
    for i in range(36):
        y=13.9+i*(135.6/35);band(m,t,y-.20,y+.20,.13,m.gold)
    # Owner describes three bronze cap forms; separate raised slabs are approximate footprints.
    m.solid(part_a,149.5,153.2,m.gold);m.solid(part_b,149.5,154.55,m.gold)
    if not neck.is_empty:m.solid(neck,149.5,151.1,m.gold)

def parkregis(m,parts):
    t=m.tower;x0,z0,x1,z1=t.bounds
    m.wall(m.outer,.15,16.5,5,'podium',upper=t)
    # Photo shows tall narrow tower wing and a shorter upper wing. Split upper storeys only.
    if x1-x0>z1-z0:
        high=t.intersection(box(x0-1,z0-1,x0+(x1-x0)*.48,z1+1))
    else:high=t.intersection(box(x0-1,z0-1,x1+1,z0+(z1-z0)*.50))
    m.wall(t,16.5,120.2,34,'hilton',upper=high)
    for i in range(34):
        y=16.5+i*(103.7/34);band(m,t,y+.20,y+.44,.38,m.trim)
    m.wall(high,120.2,129.7,3,'hilton')
    m.solid(high,129.7,136,m.trim)
    # Three dark projecting metal fan fins mounted on the photographed pale crown.
    for f in m.edges(high):
        if f.w<4:continue
        for k in (-1,0,1):
            a=(-.5,131.0,.29);b=(k*1.42,135.4 if k==0 else 134.3,.38)
            f.quad(m.dark,(a[0]-.22,a[1],a[2]),(a[0]+.22,a[1],a[2]),(b[0]+.04,b[1],b[2]),(b[0]-.04,b[1],b[2]))
        break

def victoria(m,parts):
    t1=part(m,parts,581469064);t2=part(m,parts,581469057);t3=part(m,parts,581469060)
    tiers=[(t1,124),(t2,109),(t3,135)]
    m.wall(m.outer,.15,32,10,'podium',upper=sh.union_all([x for x,_ in tiers]))
    tiered(m,tiers,32,kind='glass',spacing=3.3,band_height=.26,depth=.27,mat=m.stone)
    previous=32
    for h in [109,124,135]:
        mask=sh.union_all([g for g,t in tiers if t>=h]);n=max(1,round((h-previous)/3.3))
        for i in range(n):
            y=previous+i*(h-previous)/n;band(m,mask,y+.10,y+.31,.44,m.trim)
        previous=h
    m.tower=sh.union_all([x for x,_ in tiers])

def stockland(m,parts):
    t=m.outer;x0,z0,x1,z1=t.bounds
    m.wall(t,.15,10,3,'podium',upper=t)
    glasswall(m,t,10,115,28,band_height=.24,depth=.24,mat=m.stone,secondary=1)
    for f in m.edges(t):
        n=max(1,round(f.w/3.5));w=f.w/n
        for j in range(1,n):
            f.box(m.stone,-f.w/2+j*w,62.5,.11,.40,105,.28)
    m.solid(t,115,118,m.stone)
    # Distinctive paired pediment gables on two broad, adjacent street faces.
    edges=sorted(list(m.edges(t)),key=lambda f:f.w,reverse=True)
    selected=[]
    for f in edges:
        if f.w<6 or any(abs(f.tx*q.tx+f.tz*q.tz)>.8 for q in selected):continue
        selected.append(f);a=-f.w/2;b=f.w/2
        pts=np.array([m.point(f.x+f.tx*u+f.nx*.04,y,f.z+f.tz*u+f.nz*.04) for u,y in [(a,117.9),(b,117.9),(0,123)]])
        m.stone.add_mesh(pts,np.array([0,1,2]),uv=np.array([[0,0],[1,0],[.5,1]]))
        m.tube(m.trim,(f.x+f.tx*a,118,f.z+f.tz*a),(f.x,123,f.z),.13,6)
        m.tube(m.trim,(f.x,123,f.z),(f.x+f.tx*b,118,f.z+f.tz*b),.13,6)
        if len(selected)==2:break
    plant(m,inset(t,.88,.88),118,2.8)

def castlereagh111(m,parts):
    g=m.outer;x0,z0,x1,z1=g.bounds
    # Residential tower sits on the larger east/central portion of the heritage L-plan.
    # Plan is an observed proportion reconstructed inside the mapped parent, not a surveyed part.
    t=rounded(g.intersection(box(x0+(x1-x0)*.24,z0+3.2,x1-4.2,z1-3.2)),6.6)
    if t.is_empty:t=rounded(inset(g,.72,.78),4.2)
    m.tower=t
    m.wall(g,.15,34,9,'podium',upper=t)
    # Raised tower transfer zone and deeply recessed lower stilt envelope at roof garden.
    core=inset(t,.78,.78);m.solid(core,34,38,m.dark)
    for f in m.edges(t):
        if f.w>5:f.box(m.stone,0,36.3,-1.1,.90,4.6,.90)
    court=g.difference(t.buffer(1.0));m.cap(court,34.05,m.roof)
    # Actual completed exterior shows a raised green garden with curving planters.
    # Planter placement approximate within the available heritage rooftop terrace.
    turf=mesh('mat_foliage_canopy_lush',(.24,.38,.16));m.slots.append(turf)
    for q in polys(court.buffer(-1.4)):
        if q.area<8:continue
        p=q.representative_point();r=min(2.0, q.boundary.distance(p)*.75)
        if r>.45:
            bed=Point(p.x,p.y).buffer(r,quad_segs=8);m.solid(bed,34.05,34.6,m.trim);m.cap(bed.buffer(-.10),34.63,turf)
            for x,z in [(p.x-r*.35,p.y),(p.x+r*.38,p.y-r*.24)]:
                m.cylinder(turf,x,34.65,z,.42,.18,.72,12)
    glasswall(m,t,38,118.2,22,band_height=.17,depth=.16,mat=m.gold,bronze=True)
    for i in range(23):
        y=38+i*(80.2/22);band(m,t,y-.09,y+.12,.30,m.gold)
    m.solid(inset(t,.91,.94),118.2,121,m.gold)

def defence(m,parts):
    g=m.outer;m.wall(g,.15,12,3,'podium',upper=g)
    glasswall(m,g,12,104.8,24,band_height=.16,depth=.21,mat=m.dark,secondary=2)
    # The photograph shows the deep blue broad central curtain wall bordered
    # by strong pale horizontal stripes on both narrow side zones. Each side
    # strip has a thick outer metal termination and true 3D projecting edge.
    for f in m.edges(g):
        if f.w<7:continue
        width=f.w*.20
        for i in range(1,25):
            y=12+i*(92.8/24)
            for side in (-1,1):
                u=side*(f.w-width)/2
                f.box(m.trim,u,y,.18,width,.32,.38)
        f.box(m.trim,-f.w/2+.40,58,.24,.67,92,.53)
        f.box(m.trim,f.w/2-.40,58,.24,.67,92,.53)
        for side in (-1,1):
            f.box(m.frame,side*(f.w*.30),58.4,.045,.19,92.8,.16)
    m.solid(g,104.8,105.5,m.trim)
    # Actual inset dark rooftop mechanical band under the projecting upper rim.
    mech=inset(g,.90,.87);m.solid(mech,105.5,107.3,m.dark)
    m.solid(mech.buffer(.35,join_style=2),107.3,108,m.trim)

def elizabeth201(m,parts):
    g=m.outer
    m.wall(g,.15,11.1,3,'podium',upper=g)
    m.wall(g,11.1,73.0,16,'brutalist',upper=g)
    recessed=inset(g,.95,.95);m.solid(recessed,73,75.4,m.dark)
    m.wall(g,75.4,122.4,12,'brutalist',upper=g)
    m.solid(recessed,122.4,124.4,m.dark)
    m.wall(g,124.4,157.0,8,'brutalist')
    m.solid(g,157,165,m.trim)
    for f in m.edges(g):
        if f.w<5:continue
        f.box(m.trim,0,164.5,.12,f.w,1.0,.35)

MODELS={43:westfield,50:swissotel,55:bankers,58:george420,61:york,98:king135,106:courts,
        18:anz,38:parkline,59:parkregis,60:victoria,88:stockland,89:castlereagh111,114:defence,141:elizabeth201}

def run(district,ranks=None):
    raw=ROOT/'raw-sources/sydney'/district;region=ROOT/'oceania/australia/new-south-wales/sydney'/district
    base.GROUND=RasterGrid(json.loads((raw/'raster/ground.json').read_text()));base.REGION=region;kit.REGION=region
    with zipfile.ZipFile(raw/'osm'/(district+'.zip')) as z:
        features={f['properties']['uid']:f for f in json.loads(z.read(district+'/building.geojson'))['features']}
    parts={f['properties']['uid']:f for f in json.loads((raw/'osm/building-parts.geojson').read_text())['features']}
    rows=json.loads((raw/'osm/tall.json').read_text())['buildings'];details_path=raw/'tower-model-details.json'
    details=json.loads(details_path.read_text()) if ranks else {}; (region/'landmarks').mkdir(parents=True,exist_ok=True)
    for row in rows:
        n=row['rank']
        if ranks and n not in ranks:continue
        uid=row['uid'];slug,stone,glass,frame,spacing,width,recess,podium=STYLE[n]
        base.STYLES[uid]={'slug':slug,'kind':'citigroup','stone':stone,'glass':glass,'frame':frame,'spacing':spacing,'width':width,'recess':recess}
        r=dict(row,part=row['parts'][0] if row['parts'] else None)
        m=Tower(features[uid],r,parts)
        if n in (38,89):
            i=m.slots.index(m.gold);m.gold=mesh('mat_metal_champagne_bronze',(.31,.25,.19) if n==38 else (.39,.29,.20),metal=.43);m.slots[i]=m.gold
        m.foundation();MODELS[n](m,parts);stats=m.write()
        details[uid]={'slug':slug,'baseAltM':m.baseAlt,'perimeterGroundM':m.perimeter,'yaw':m.angle,
            'parentFootprintM':[round(m.outer.bounds[2]-m.outer.bounds[0],2),round(m.outer.bounds[3]-m.outer.bounds[1],2)],
            'towerFootprintM':[round(m.tower.bounds[2]-m.tower.bounds[0],2),round(m.tower.bounds[3]-m.tower.bounds[1],2)],'modelTiers':m.tiers,'stats':stats}
        print(n,slug,stats,flush=True)
    details_path.write_text(json.dumps(details,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('district',choices=DISTRICTS);parser.add_argument('--ranks',nargs='+',type=int);args=parser.parse_args();run(args.district,args.ranks)
