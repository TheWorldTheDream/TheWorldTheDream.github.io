#!/usr/bin/env python3
"""Individually model the five Hyde Park South and three Darling Square towers."""
import json
import zipfile

import numpy as np
import shapely as sh
from shapely.geometry import box

from build_region import LocalENU, RasterGrid
from build_san_francisco_ferry_landmarks import local_geom, edges, polys, roof, solid, wall, band, xyz, facade
from build_san_francisco_salesforce_core import beam
from build_sydney_circular_quay_west import materials, podium, body, top, scaled
from gltf_util import REPO_ROOT, MeshBuilder, write_glb

SYDNEY = REPO_ROOT / 'oceania/australia/new-south-wales/sydney'
RAW = REPO_ROOT / 'raw-sources/sydney'
SLUGS = {86:'one30-hyde-park', 94:'the-hyde', 97:'175-liverpool-street', 122:'connaught-centre',
         130:'one-oxford-street', 29:'the-peak', 62:'darling-square-north', 67:'darling-one'}
REGIONS = ['hyde-park-south', 'darling-square-haymarket']


def sources(district):
    p = RAW / district / 'osm'
    rows = json.loads((p/'tall.json').read_text())['buildings']
    with zipfile.ZipFile(p/f'{district}.zip') as z:
        fs = json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))['features']
    fmap = {f['properties']['uid']: f for f in fs}
    partf = json.loads((p/'building-parts.geojson').read_text())['features']
    return rows, fmap, partf


def cut(g, x0, z0, x1, z1):
    return sh.orient_polygons(g.intersection(box(x0, z0, x1, z1)), exterior_cw=True)


def levels(m, g, lo, hi, floors, mode='balcony', bay=2.65, slab=.28, depth=.67, vertical=.13):
    """A continuous glazed inner skin and actual slab/rail projections."""
    if g.is_empty:
        return
    if 'windows' not in m:
        m['windows']=MeshBuilder('occupied_room_luminaire',base_color=(.055,.085,.11,1),emissive=(.90,.76,.45))
    ys = np.linspace(lo, hi, floors+1)
    for k, (y0, y1) in enumerate(zip(ys[:-1], ys[1:])):
        if mode == 'stone':
            facade(m, g, y0, y1, bay_width=bay, pier=vertical, spandrel=slab, light=k%6==0)
            continue
        for a, b in edges(g):
            d = b-a
            length = np.linalg.norm(d)
            if length <= .14:
                continue
            tangent = d/length
            normal = np.array([-tangent[1], tangent[0]])
            count = max(1, round(length/bay))
            wall(m['glass'], a, b, y0, y1, -depth)
            band(m['white'] if mode != 'dark' else m['steel'], a-normal*depth/2, b-normal*depth/2,
                 y0+slab/2, slab, depth+.09)
            wall(m['glassAccent'], a, b, y0+slab+.02, y0+slab+.88)
            band(m['steel'], a, b, y0+slab+.9, .07, .07)
            m['steel'].add_quad(xyz(a,y0+slab),xyz(b,y0+slab),xyz(b-normal*depth,y0+slab),xyz(a-normal*depth,y0+slab))
            for j in range(count):
                p = a+d*j/count
                q = a+d*(j+1)/count
                thickness = min(vertical, length/count*.3)
                wall(m['dark'] if mode=='dark' else m['steel'], p-tangent*thickness/2, p+tangent*thickness/2, y0+slab, y1, -depth+.04)
                # Individual warm room panels remain behind the glass balcony rail.
                if (k*11+j*7+int(abs(a[0])*3+abs(a[1])*2))%13 in (1,4,8):
                    wall(m['windows'],p+(q-p)*.15,q-(q-p)*.14,y0+slab+.95,y1-.16,-depth+.02)
    roof(m['roof'],g,hi)


def piers(m,g,lo,hi,spacing,width,material='stone',offset=0.0):
    for a,b in edges(g):
        delta=b-a;length=np.linalg.norm(delta)
        if length<.3:continue
        t=delta/length;o=np.array([-t[1],t[0]])
        count=max(1,round(length/spacing))
        for i in range(count+1):
            p=a+delta*i/count+o*offset
            beam(m[material],xyz(p,lo),xyz(p,hi),min(width,length/count*.5),width*.62)


def runs(g, spacing, minimum=1.05):
    """Use the same subdivision as the recessed wall panels."""
    for a,b in edges(g):
        length = np.linalg.norm(b-a)
        if length < minimum:
            continue
        u = (b-a)/length
        count = max(1,round(length/spacing))
        yield a,b,u,np.array([-u[1],u[0]]),count,length/count


def jamb(mat,c,u,v,lo,hi,width,d):
    # Exposed faces of a folded channel. The back meets the glass and
    # both ends meet the head and sill. Avoid hidden faces in the rebate.
    a,b = c-u*(width/2),c+u*(width/2)
    wall(mat,a-v*d,a,lo,hi)
    wall(mat,a,b,lo,hi)
    wall(mat,b,b-v*d,lo,hi)


def storefront(m,g,h,stone=True):
    """Recessed storefront tracks, transoms and a suspended entrance awning."""
    depth,bay = (.42,3.1) if stone else (.45,3.3)
    spans = list(runs(g,bay,1.5))
    for a,b,u,v,count,step in spans:
        for j in range(count):
            centre = a+u*step*(j+.5)
            jamb(m['dark'],centre-v*(depth-.10),u,v,.45,h-.32,.09,.12)
            half = step*.5-(.35 if stone else .125)
            c = centre-v*(depth-.115)
            band(m['steel'],c-u*half,c+u*half,h*.76,.11,.13)
            if j%3 == 1 and step>2.4:
                for side in (-1,1):
                    q = c+u*side*.16+v*.11
                    beam(m['copper'],xyz(q,.92),xyz(q,1.56),.043,.048)
    # Choose an outward-facing straight run. The suspended glass and
    # supporting outriggers reach only 1.5 m past the street wall.
    a,b,u,v,count,step = max(spans,key=lambda q:q[4]*q[5])
    c = (a+b)*.5
    r = min(5.7,step*count*.26)
    band(m['glassAccent'],c-u*r+v*.74,c+u*r+v*.74,3.01,.11,1.56)
    band(m['steel'],c-u*r+v*1.51,c+u*r+v*1.51,3.01,.16,.10)
    for i in range(6):
        p = c+u*r*(i*.4-1)
        band(m['dark'],p-v*.08,p+v*1.54,2.91,.12,.089)
        if i in (0,2,3,5):
            beam(m['steel'],xyz(p,4.11),xyz(p+v*1.43,3.06),.042,.045)


def plant(m,g,y,h):
    """Screen the existing rooftop service enclosure. Two small extraction
    units sit on the free part of the roof, below the published roof height.
    The position and grille spacing are indicative.
    """
    p = max(polys(g),key=lambda q:q.area).representative_point()
    c = np.array(p.coords[0])
    w = min(9,np.sqrt(g.area)*.26)
    f = np.array([np.cos(.65),np.sin(.65)])
    n = np.array([-f[1],f[0]])
    for s in (-1,1):
        q = c+n*s*(w*.37+.035)
        for z in np.arange(y+.21,h-.11,.21):
            band(m['dark'],q-f*w*.44,q+f*w*.44,z,.094,.131)
    free = g.buffer(-1.37)
    for side in (-1,1):
        for delta in (f,n,-f,-n):
            q = c+f*side*1.42+delta*(w*.66+1.68)
            if not free.covers(sh.geometry.Point(q)):
                continue
            x,z = q
            m['steel'].add_box(x,y+.31,z,1.75,.62,1.75,yaw=.65)
            m['dark'].add_cylinder(x,y+.61,z,.71,.71,.12,16)
            for j in range(-4,5):
                r = np.sqrt(.49-(j*.14)**2)
                s = q+f*j*.14
                band(m['steel'],s-n*r,s+n*r,y+.753,.046,.042)
            break


def terrace_frames(m,g,y,top_y,floors,pitch,slab,depth,pale=False):
    """Separate laminated balustrade posts from room-height slider channels.
    Closing the last bay against the return avoids open balcony corners.
    """
    heights = np.linspace(y,top_y,floors+1)
    for a,b,u,v,count,step in runs(g,pitch):
        for k,(low,high) in enumerate(zip(heights[:-1],heights[1:])):
            sill = low+slab
            band(m['dark'],a-v*(depth-.085),b-v*(depth-.085),high-.32,.093,.139)
            band(m['steel'],a+v*.032,b+v*.032,sill+.064,.083,.083)
            for j in range(count):
                c = a+u*step*(j+.5)
                jamb(m['dark'],c-v*(depth-.092),u,v,sill,high,.068,.107)
                # A narrow standing seam on the exterior glass guard.
                p = a+u*step*j+v*.049
                jamb(m['steel'],p,u,v,sill,sill+.91,.054,.094)
                if pale and j%3==0:
                    # Full-height end wall between adjoining loggias.
                    band(m['white'],p-v*(depth+.095),p+v*.032,
                         (sill+high)*.5,high-sill,.132)
            band(m['dark'],a-v*depth,a,sill+.91,.071,.077)
            wall(m['glassAccent'],a-v*depth,a,sill+.04,sill+.88)


def fret(m,g,lo,hi,floors,pitch,depth):
    """One30. Fine dark glazing bars behind a pale fret whose staggered
    horizontal ties bridge one and two modules at different storeys.
    """
    ys = np.linspace(lo,hi,floors+1)
    for a,b,u,v,count,step in runs(g,pitch):
        for j in range(count):
            c = a+u*step*(j+.40)
            jamb(m['dark'],c-v*(depth-.097),u,v,lo,hi,.076,.11)
            p = a+u*step*j
            jamb(m['stone'],p+v*.128,u,v,lo,hi,.147,.32)
            if j%4 in (0,2):
                end = a+u*step*min(count,j+2)
                for k in range(1,floors):
                    if (j//2+k)%3 != 1:
                        band(m['stone'],p+v*.141,end+v*.141,ys[k]+.123,.27,.319)
        for low,high in zip(ys[:-1],ys[1:]):
            band(m['dark'],a-v*(depth-.113),b-v*(depth-.113),high-.58,.072,.105)
            band(m['dark'],a-v*(depth-.112),b-v*(depth-.112),low+.39,.067,.108)
            for j in range(count):
                c = a+u*step*(j+.71)
                jamb(m['dark'],c-v*(depth-.074),u,v,low+.36,high-.57,.063,.071)


def one30(g, parts, h, n, base):
    m=materials((.24,.38,.53),(.80,.77,.73),(.82,.80,.76))
    tower=parts[581469048]
    secondary=parts[581469050]
    podium(m,g,base,10.2,3,'stone')
    storefront(m,g,3.4)
    # OSM 15-floor parent envelope, discrete 22-floor return, 38-floor shaft.
    # Architect's modular fret expresses multiple height/width groups.
    body(m,g,10.2,45,12,'glass',2.4,.28,.30,.30,True)
    fret(m,g,10.2,45,12,2.4,.30)
    roof(m['roof'],g.difference(sh.union_all([tower,secondary])),45)
    levels(m,secondary,45,72,8,'dark',2.0,.24,.42)
    terrace_frames(m,secondary,45,72,8,2.,.24,.42)
    roof(m['roof'],secondary,72)
    # Actual high part with progressively stepped upper volumes matching
    # the solar envelope. Fine window grid plus selected projecting major fret.
    bands=[(tower,45,78,10),(tower,78,96,5),(scaled(tower,.90),96,110,4),(scaled(tower,.78),110,h-1.4,4)]
    prev=None
    for k,(p,a,b,c) in enumerate(bands):
        if prev is not None:roof(m['roof'],prev.difference(p),a)
        body(m,p,a,b,c,'glass',2.15,.21,.24,.24,True)
        fret(m,p,a,b,c,2.15,.24)
        piers(m,p,a,b,4.6,.70,'stone',.17)
        for e0,e1 in edges(p):
            band(m['stone'],e0,e1,b-.25,.50,.65)
            for y in np.linspace(a,b,max(2,c//3+1))[1:-1]:
                band(m['stone'],e0,e1,y,.43,.57)
        prev=p
    # Large rectangular three-storey fret at the park elevation.
    for y0,y1 in [(10.2,24),(24,45)]:
        piers(m,g,y0,y1,5.5,.55,'stone',.14)
        for a,b in edges(g):band(m['stone'],a,b,y1-.26,.52,.62)
    top(m,prev,h-1.4,h,rail=True)
    plant(m,prev,h-1.4,h)
    return m


def hyde(g, parts, h, n, base):
    m=materials((.22,.34,.46),(.44,.47,.49),(.55,.56,.58))
    podium(m,g,base,8.4,2,'glass')
    storefront(m,g,4.2,False)
    shaft=scaled(g,.97)
    # Narrow dark laminated blade to the park, with alternating shade fins.
    roof(m['roof'],g.difference(shaft),8.4)
    levels(m,shaft,8.4,h-2.1,n-2,'dark',2.75,.23,.70,.18)
    terrace_frames(m,shaft,8.4,h-2.1,n-2,2.75,.23,.70)
    # Patrick Bingham-Hall's close street photograph shows a lower frame
    # with light fins and contrasting intermittent short porcelain panels.
    # The long horizontal shade grid continues higher up the tower.
    ledges = np.linspace(8.4,h-2.1,n-1)
    for a,b,u,v,count,step in runs(shaft,5.2,24):
        for k,y in enumerate(ledges[:-1]):
            if k>=6:
                band(m['dark'],a+v*.177,b+v*.177,y+.14,.26,.41)
                continue
            for j in range(count+1):
                c = a+u*step*j+v*.38
                high = ledges[k+1]
                jamb(m['concrete'],c,u,v,y,high,.287,.54)
                p = c+u*.38-v*.27
                jamb(m['dark'],p,u,v,y,high,.44,.319)
                for r in range(3):
                    if (2*j+k+r)%4:
                        z = y+(high-y)*(r+.48)/3
                        q = p+v*.044+u*.075*(-1)**(j+k+r)
                        band(m['white'],q-u*.138,q+u*.138,z,.67,.10)
        band(m['concrete'],a+v*.16,b+v*.16,ledges[6],.49,.67)
    for a,b in edges(shaft):
        delta=b-a;length=np.linalg.norm(delta)
        if length<2:continue
        t=delta/length;o=np.array([-t[1],t[0]])
        for j in range(max(1,round(length/5.2))+1):
            p=a+delta*j/max(1,round(length/5.2))+o*.05
            beam(m['dark'],xyz(p,8.4),xyz(p,h),.26,.70)
    # The north/south return walls have two strong full height planted
    # bris-soleil strips; only the outside skin is represented.
    for y in np.linspace(16,h-5,9):
        for a,b in edges(shaft):
            if np.linalg.norm(b-a)>25:
                c=a+(b-a)*.12;d=a+(b-a)*.27
                band(m['dark'],c,d,y,.36,1.10)
                band(m['grass'],c,d,y+.26,.18,.66)
    top(m,shaft,h-2.1,h,rail=True)
    plant(m,shaft,h-2.1,h)
    return m


def liverpool(g,parts,h,n,base):
    m=materials((.25,.36,.48),(.83,.81,.75),(.79,.77,.72))
    podium(m,g,base,9.3,3,'stone')
    storefront(m,g,3.1)
    # The parent plan records the two offset rectangular masses separated by
    # a narrow return. Crown height difference is evident in park photographs.
    x0,z0,x1,z1=g.bounds
    left=cut(g,x0-1,z0-1,-4.10,z1+1)
    right=cut(g,-4.10,z0-1,x1+1,z1+1)
    for i,(p,hi) in enumerate([(left,h),(right,h-3.2)]):
        body(m,p,9.3,hi-9.9,n-4,'glass',3.05,.20,.31,.62)
        piers(m,p,9.3,hi-9.9,6.3,.54,'stone',.12)
        # Paired cream sill projections and narrow charcoal infill panels
        # give this block its horizontal relief in the view from the park.
        for a,b,u,v,count,step in runs(p,3.05):
            for k,y in enumerate(np.linspace(9.3,hi-9.9,n-3)[:-1]):
                band(m['stone'],a+v*.17,b+v*.17,y+.05,.224,.61)
                band(m['white'],a+v*.27,b+v*.27,y+.84,.125,.46)
                for j in range(count):
                    q = a+u*step*j
                    r = q+u*step
                    rail = v*.089
                    if j%2:
                        jamb(m['dark'],q-v*.111,u,v,y+.33,y+3.41,.435,.54)
                    wall(m['roof'],q+rail,r+rail,y+.16,y+.79)
                    jamb(m['dark'],(q+r)/2-v*.49,u,v,y+.62,y+3.46,.087,.166)
        # Tall solid cream roof frame and vertical black equipment openings.
        facade(m,p,hi-9.9,hi,bay_width=4.0,pier=.90,spandrel=1.25,light=False)
        for a,b,u,v,count,step in runs(p,4.0):
            for j in range(count):
                c = a+u*step*(j+.5)
                span = (step-min(.90,step*.6))*.5
                l,r = c-u*span,c+u*span
                wall(m['dark'],l,r,hi-9.12,hi-.55,-.262)
                for z in np.arange(hi-8.81,hi-.63,.425):
                    band(m['roof'],l-v*.202,r-v*.202,z,.106,.17)
                for s in (-1,1):
                    jamb(m['stone'],c+u*span*s+v*.07,u,v,hi-9.19,hi-.49,.31,.45)
        roof(m['roof'],p,hi)
        for a,b in edges(p):band(m['stone'],a,b,hi-.28,.56,.30)
    return m


def connaught(g,parts,h,n,base):
    m=materials((.32,.47,.56),(.83,.83,.77),(.88,.85,.76))
    podium(m,g,base,8.4,2,'stone')
    # Rounded mapped balcony bays and jagged projecting central balconies
    # make the continuous ivory ribs. Glass is recessed into terrace wall.
    levels(m,g,8.4,h-2.8,n-2,'balcony',2.65,.62,1.04,.14)
    top(m,g,h-2.8,h,rail=True)
    return m


def oxford(g,parts,h,n,base):
    m=materials((.16,.26,.37),(.67,.57,.48),(.69,.57,.47))
    podium(m,g,base,10.8,3,'stone')
    storefront(m,g,3.6)
    # Preserve the irregular actual corner plate. Main structural frame
    # features wide reddish horizontal spandrels and pale continuous piers.
    shaft=scaled(g,.96)
    roof(m['roof'],g.difference(shaft),10.8)
    body(m,shaft,10.8,h-1.8,n-3,'stone',5.8,.72,1.04,.72)
    piers(m,shaft,10.8,h-1.8,5.8,.54,'stone',.14)
    # The photographed oxide-coloured spandrels slope outwards under
    # each pane. A wider mechanical band interrupts the office floors.
    m['sienna']=MeshBuilder('mat_concrete_architectural',base_color=(.72,.49,.36,1))
    levels_y = np.linspace(10.8,h-1.8,n-2)
    for a,b,u,v,count,step in runs(shaft,5.8,1.14):
        for j in range(count):
            q,r = a+u*(step*j+.36),a+u*(step*(j+1)-.36)
            if np.linalg.norm(r-q)<.25:
                continue
            jamb(m['concrete'],q-u*.36+v*.511,u,v,10.8,h-1.8,.689,.61)
            for k,(low,high) in enumerate(zip(levels_y[:-1],levels_y[1:])):
                for t in (.25,.5,.75):
                    jamb(m['dark'],q+(r-q)*t-v*.316,u,v,low+.58,high-.42,.086,.119)
                if k==11:
                    wall(m['sienna'],q,r,low+.56,high-.36,.05)
                    band(m['dark'],q+v*.091,r+v*.091,high-1.03,.17,.12)
                s,t = q+v*.418,r+v*.418
                m['sienna'].add_quad(xyz(s,low-.411),xyz(t,low-.411),
                                     xyz(r+v*.03,low+.65),xyz(q+v*.03,low+.65))
                band(m['sienna'],s,t,low-.45,.134,.104)
                band(m['dark'],q-v*.256,r-v*.256,low+.69,.09,.25)
    top(m,shaft,h-1.8,h,rail=True)
    plant(m,shaft,h-1.8,h)
    return m


def rooftop_garden(m,g,towers,y,style='square'):
    terrace=g.difference(sh.union_all(towers)).buffer(-.45)
    if terrace.is_empty:return
    roof(m['roof'],terrace,y+.06)
    # Rectangular planters on unoccupied mapped podium area. Placement is
    # indicative, informed by actual photographed communal podium gardens.
    x0,z0,x1,z1=terrace.bounds
    for i,x in enumerate(np.arange(x0+3,x1,7.5)):
        for j,z in enumerate(np.arange(z0+3,z1,7.5)):
            if (i+j)%3!=0:continue
            b=box(x-1.4,z-1.4,x+1.4,z+1.4)
            if terrace.covers(b):
                m['concrete'].add_box(x,y+.21,z,3.0,.42,3.0)
                m['grass'].add_box(x,y+.53,z,2.72,.25,2.72)
    for a,b in edges(g):band(m['steel'],a,b,y+.45,.9,.20)


def peak(g,parts,h,n,base):
    m=materials((.26,.48,.55),(.72,.72,.63),(.85,.69,.51))
    m['brick']=MeshBuilder('mat_facade_brick_academic',base_color=(.55,.31,.21,1))
    # Market City retail podium spans the actual much larger mapped parent.
    # Deep shaded repeated arch-like masonry opening bays and cornice.
    podium(m,g,base,16.5,4,'stone')
    for a,b in edges(g):
        d=b-a;length=np.linalg.norm(d)
        if length<4:continue
        o=np.array([-d[1],d[0]])/length
        band(m['stone'],a,b,5.5,.65,.8)
        band(m['stone'],a,b,16.15,.66,.9)
        count=max(1,round(length/7))
        for j in range(count):
            p=a+d*j/count;q=a+d*(j+1)/count
            wall(m['brick'],p+(q-p)*.08,p+(q-p)*.20,0,5.1,.04)
    lower=parts[173170864]
    rooftop_garden(m,g,[lower],16.5)
    # Five surveyed building parts are vertical nested tiers; every high
    # silhouette uses the actual outlined roof/shoulder part, not the podium.
    tiers=[(lower,16.5,117.5,28),(parts[569608614],117.5,134.5,5),
          (parts[569608616],134.5,145,3),(parts[569608615],145,158.5,4)]
    prev=None
    for i,(p,a,b,c) in enumerate(tiers):
        if prev is not None:roof(m['roof'],prev.difference(p),a)
        body(m,p,a,b,c,'stone',2.6,.83,.66,.48)
        # Cream continuous vertical masonry on the octagonal shoulder and
        # actual dark recessed balconies between the pale frame.
        piers(m,p,a,b,5.2,.54,'stone',.10)
        for y in np.linspace(a,b,c+1)[:-1]:
            for e0,e1 in edges(p):
                d=e1-e0;length=np.linalg.norm(d)
                if length<6:continue
                q=e0+d*.32;r=e0+d*.68
                band(m['stone'],q,r,y+.16,.32,1.10)
                wall(m['glassAccent'],q,r,y+.30,y+1.16,.46)
                band(m['steel'],q,r,y+1.16,.08,.18)
        prev=p
    lantern=parts[569608617]
    roof(m['roof'],prev.difference(lantern),158.5)
    body(m,lantern,158.5,163.0,1,'glass',1.5,.20,.25,.15)
    roof(m['roof'],lantern,163.)
    c=lantern.centroid
    beam(m['steel'],(c.x,163.,c.y),(c.x,h,c.y),.28,.28)
    m['red'].add_box(c.x,h-.12,c.y,.28,.24,.28)
    return m


def darling_north(g,parts,h,n,base):
    m=materials((.24,.35,.45),(.82,.82,.79),(.78,.75,.71))
    m['brick']=MeshBuilder('mat_facade_brick_academic',base_color=(.43,.36,.32,1))
    podium(m,g,base,18,5,'stone')
    storefront(m,g,3.6)
    for a,b in edges(g):
        band(m['brick'],a,b,14.9,1.10,.55)
    ids=[614603734,614603733,614603735,614603736]
    rooftop_garden(m,g,[parts[i] for i in ids],18)
    # Individually mapped podium-connected residential forms. Only Darling
    # North counts as the tall inventory entry; attached 60m/30m wings remain.
    for i,pid in enumerate(ids):
        p=parts[pid];hi=[h,60,30,30][i];c=[36,13,4,4][i]
        levels(m,p,18,hi-1.2,c,'balcony',2.45,.39,.78,.12)
        terrace_frames(m,p,18,hi-1.2,c,2.45,.39,.78,pale=(i==0))
        piers(m,p,18,hi-1.2,5.2,.40,'white',.10)
        top(m,p,hi-1.2,hi,rail=True,plant=i<2)
        if i<2:
            plant(m,p,hi-1.2,hi)
        else:
            # Recessed low wing terraces below the white framed pergolas.
            inset = scaled(p,.86)
            for a,b,u,v,count,step in runs(inset,4.1,8):
                band(m['white'],a,b,hi-.13,.25,.29)
                for j in range(count):
                    q = a+u*step*j
                    jamb(m['white'],q,u,v,hi-1.2,hi-.13,.17,.16)
    return m


def darling_one(g,parts,h,n,base):
    m=materials((.25,.37,.45),(.76,.77,.76),(.77,.75,.70))
    m['yellow']=MeshBuilder('mat_metal_anodized_silver',base_color=(.70,.69,.20,1))
    m['brick']=MeshBuilder('mat_facade_brick_academic',base_color=(.57,.39,.28,1))
    podium(m,g,base,16.4,5,'glass')
    storefront(m,g,3.28,False)
    for a,b in edges(g):
        d=b-a;length=np.linalg.norm(d)
        if length<2:continue
        for y in (3.2,6.4,9.6,12.8,16.2):band(m['steel'],a,b,y,.26,.4)
        for k in range(max(1,round(length/4.8))):
            p=a+d*k/max(1,round(length/4.8));q=p+d/max(1,round(length/4.8))*.8
            if k%3==0:wall(m['brick'],p,q,3.45,12.8,.04)
    all_tower=[parts[i] for i in (545749184,545749185,545749187)]
    rooftop_garden(m,g,all_tower,16.4)
    # The DCM scheme incorporates a 40-storey tower, 25-storey St Leon and
    # low Wirth House. They share a mapped 5-storey podium.
    for i,(p,hi,c) in enumerate(zip(all_tower,[h,25.6,85],[35,3,20])):
        levels(m,p,16.4,hi-1.8,c,'dark',2.4,.34,.81,.14)
        terrace_frames(m,p,16.4,hi-1.8,c,2.4,.34,.81)
        piers(m,p,16.4,hi-1.8,5.2,.34,'white',.08)
        a,b=max(edges(p),key=lambda v:np.linalg.norm(v[1]-v[0]))
        d=b-a;length=np.linalg.norm(d);o=np.array([-d[1],d[0]])/length
        if i==0:
            # Distinct pale yellow and white vertical strip in the actual
            # built southwest project photographs.
            c0=a+d*.36
            wall(m['white'],a+d*.10,c0,16.4,hi-.2,.22)
            wall(m['yellow'],c0,c0+d*.075,16.4,hi-.2,.23)
            wall(m['white'],c0+d*.075,a+d*.50,16.4,hi-.2,.22)
            # The built scheme has bright returns to the glass balconies.
            # Keep the vertical yellow spine free of crossing floor bands.
            for left,right,t,v,count,step in runs(p,4.8):
                portions = [(left,right)]
                if np.linalg.norm(left-a)<.01:
                    portions = [(a,a+d*.1),(a+d*.5,b)]
                for q,r in portions:
                    for y in np.linspace(16.4,hi-1.8,c+1)[:-1]:
                        band(m['white'],q+v*.066,r+v*.066,y+.17,.34,.198)
            for s in (.345,.45):
                q = a+d*s+o*.268
                jamb(m['dark'],q,d/length,o,16.4,hi-.21,1.05,.18)
                for y in np.linspace(16.4,hi-1.8,c+1)[:-1]:
                    band(m['steel'],q-d*.012,q+d*.012,y+.16,.13,.11)
        top(m,p,hi-1.8,hi,rail=True)
        if i!=1:
            plant(m,p,hi-1.8,hi)
    return m


MODELS={86:one30,94:hyde,97:liverpool,122:connaught,130:oxford,29:peak,62:darling_north,67:darling_one}


def main():
    for district in REGIONS:
        region=SYDNEY/district
        (region/'landmarks').mkdir(parents=True,exist_ok=True)
        rows,fmap,partf=sources(district)
        dtm=RasterGrid(json.loads((RAW/district/'raster/ground.json').read_text()))
        for r in rows:
            rank=r['rank'];uid=r['sourceIds'][0];f=fmap[uid];a=f['properties']
            enu=LocalENU(a['centroidLon'],a['centroidLat'])
            geo=sh.geometry.shape(f['geometry'])
            g=local_geom(geo,enu,.10)
            parts={p['properties']['osm_id']:local_geom(sh.geometry.shape(p['geometry']),enu,.13) for p in partf if p['properties']['parentUid']==uid}
            altitude=dtm.sample(enu.lon0,enu.lat0)
            lowest=min(dtm.sample(lon,lat) for p in polys(geo) for lon,lat in p.exterior.coords)
            base=min(-2.8,lowest-altitude-2.8)
            m=MODELS[rank](g,parts,r['heightM'],int(r['referenceFloors']),base)
            model=SLUGS[rank]
            print(model,write_glb(region/'landmarks'/f'{model}.glb',list(m.values()),model),flush=True)

if __name__=='__main__':
    main()
