#!/usr/bin/env python3
"""Broadway campus and One Central Park in right-handed Y-up metres.

After preparing Sydney OSM (including --extensions), prepare_sydney_tall.py,
prepare_sydney_raster.py and prepare_sydney_raster_extensions.py, run this
module from repo root. Requires NumPy and Shapely >=2.1. No photo pixels are
used in geometry or material generation. The source meshes follow full OSM
building and building:part rings. Secondary profiles are visual estimates.
"""
from __future__ import annotations
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import zipfile

import numpy as np
import shapely as sh
from shapely.geometry import shape

from build_region import RasterGrid
from build_sf_golden_gate_south import face_box, facade_quad, material, plain, pt, quad, ring_band, roof_cap
from build_sf_market_van_ness import Tower, anchor, faces, load, rectangle, ring, run, save

ROOT = Path(__file__).resolve().parents[1]
SLUG = "central-park-uts"
RAW = ROOT/"raw-sources/sydney"/SLUG
REGION = Path("oceania/australia/new-south-wales/sydney")/SLUG
OUT = ROOT/REGION
SRC = RAW/"osm"
REF = OUT/"building/references"
AUTHOR = "TheWorld contributors"
UTS = "https://www.uts.edu.au/news/2019/11/forty-fabulous-facts-about-uts-tower"
CAMPUS = "https://www.uts.edu.au/news/2019/12/architecturally-speaking-uts-central-and-tower"
FACTS = "https://www.uts.edu.au/globalassets/sites/default/files/2019-08/uts-central-factsheet.pdf#page=2"
NSW = ("https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?"
       "AttachRef=SSD-7382%2120190227T103824.399+GMT#page=23")
HEIGHT = "https://www.skyscrapercenter.com/building/id/25278"
HELIO = "https://good-design.org/projects/one-central-park-heliostat-and-reflector-system/"
TRUSS = "https://www.apartments.com.au/expert-insights/buying/work-begins-on-australias-largest-cantilever-on-one-central-park-tower"
NOUVEL = "https://www.architecturalrecord.com/articles/7705-one-central-park"


def photo(title, author, date, view, observed, cc0=False):
    url="https://commons.wikimedia.org/wiki/File:"+title.replace(" ","_")
    return dict(title="File:"+title, author=author, artistHtml=author, date=date,
                descriptionUrl=url, source=url, license="CC0" if cc0 else "CC BY-SA 4.0",
                licenseUrl="https://creativecommons.org/"+("publicdomain/zero/1.0/" if cc0 else "licenses/by-sa/4.0/"),
                viewpoint=view, observation=observed, cameraHeightAGLM=None,
                heightEvidence="No verified camera elevation or flight height. Visual angle only.",
                usage="Reference observation only. No photograph or image crop is included in the assets.")


PHOTOS={
    "alumni": photo("Science and Graduate School of Health Building.jpg","Con.archi","2015-09-16",
        "Standing on Alumni Green beside the science building",
        "Uneven narrow openings interrupt pale panels above a recessed base. Slender trees and low planted benches line the pale raised forecourt opposite the library."),
    "tower": photo("The UTS Tower on Broadway.jpg","Andrew Worssam","2019-02-25",
        "Oblique upward view from Broadway",
        "Ribbed brown concrete panels return at each corner. Slim continuous black ribbon windows reveal two light piers on each face. A much deeper plant crown, white UTS letters and narrow radio masts break the skyline."),
    "podium": photo("University of Technology Sydney, Central Building (Building 2) - 2022.jpg","Robertsky","2022-11-19",
        "Broadway entrance",
        "A broad, five-level glazed podium has a projecting transparent upper wall, pale floor bands, thin vertical joints and a recessed ground entrance. The older concrete tower is immediately east."),
    "campus": photo("112 N7A8606 UTS Central Andy Roberts hr.jpg","Merrillie Redden (Commons credit, file names Andy Roberts)","2019-08-15",
        "Elevated oblique from the Alumni Green side",
        "A long curved reading room wraps a recessed corner above splayed concrete supports. White folding sunshades have diagonal facets. Above a planted terrace, the glazed upper floors twist between two curved ends."),
    "corner": photo("UTS Central 002.jpg","Sardaka","2020-07-21",
        "Looking up beside the glass corner",
        "Rounded clerestory glass, recessed glazing, dark horizontal lips and an outer transparent skin wrap a cylindrical corner of the library."),
    "east": photo("One Central Park, Chippendale, Sydney 01.jpg","Kgbo","2017-06-28",
        "Elevated view over the roofs east of the apartment tower",
        "Two dark vertical recesses divide the eastern face. Planter trays carry uneven hanging gardens between projecting white balcony slabs. The concrete UTS Tower and adjacent lower building appear at right."),
    "balconies": photo("One Central Park Sydney 001.jpg","Sardaka","2024-11-26",
        "Looking up between the towers",
        "Alternating deep, light balcony undersides frame a cantilever with open rectangular voids, diagonal steel braces, horizontal service platforms and a projecting matrix of reflectors.",True),
    "mirror": photo("Heliostat at One Central Park, Sydney.jpg","Whiteghost.ink","2015-10-16",
        "Looking north through the gap between the towers",
        "The reflective grid hangs on an open support truss above the low tower. Irregular horizontal balcony groups accent the glass walls. UTS lettering on the concrete crown is visible beyond."),
    "entry": photo("One Central Park on Broadway, Sydney.jpg","MDRX","2020-07-27",
        "Elevated view across Broadway",
        "Two clear shopfront levels behind slender posts carry a long entrance canopy. Dense vertical planting and thin, continuous planter shelves converge near the corner."),
    "garden": photo("One Central Park Sydney.jpg","MDRX","2018-09-23",
        "Low oblique of the hanging garden",
        "Vertical bands of trailing planting rise up the corners. The cantilever projects west from the taller east tower and stops above the separate lower tower."),
}


def xyz(p, h):
    return pt(p[0],h,p[1])


def box(mesh,F,x,y,w,h,d,offset):
    a,u,n,_=F
    face_box(mesh,a,u,n,x,y,w,h,d,offset)


def screen(mesh,F,x0,x1,y0,y1,d):
    a,u,n,_=F
    facade_quad(mesh,a,u,n,x0,x1,y0,y1,d)


def sign(t,F,x,y,w):
    """Simple free-standing sans-serif capitals on the mechanical parapet."""
    a,u,n,L=F
    letters=[
        [[(0,1),(0,.24),(.08,.07),(.19,0),(.52,0),(.64,.1),(.7,.25),(.7,1)]],
        [[(0,1),(.72,1)],[(.36,1),(.36,0)]],
        [[(.7,.90),(.56,1),(.16,1),(.04,.9),(.04,.67),(.16,.56),(.54,.46),(.67,.36),(.67,.13),(.53,0),(.13,0),(.01,.09)]]]
    for k,letter in enumerate(letters):
        for path in letter:
            for (x0,y0),(x1,y1) in zip(path,path[1:]):
                def p(dx,dy):
                    return xyz(a+(x+w*(dx+.97*k))*u+n*.29,y+dy*w)
                t.offwhite.add_tube(p(x0,y0),p(x1,y1),.083*w,7)


def terrace(t, outline, y, sides=None):
    for i,F in enumerate(faces(outline)):
        if sides is not None and i not in sides:continue
        L=F[-1]
        box(t.dark,F,L*.5,y+.96,L,.082,.07,-.055)
        box(t.stone,F,L*.5,y+.11,L,.19,.43,-.07)
        for x in np.linspace(.07,L-.07,math.ceil(L/1.85)+1):
            box(t.sill,F,x,y+.5,.061,1,.074,-.055)


def entrance(t,F,x,width,ceiling):
    """A raised glazed portal, four treads and a side ramp tied to actual grade."""
    a,u,n,L=F
    def terrain(q,d):
        return t.alt(a+u*(x+q)+n*d)
    base=terrain(0.,1.7)
    top=max(.52,base+.52)
    for d in range(5):
        y=top-d*.12
        lower=min(y-.23,terrain(0,.55+.36*d)-.43)
        box(t.plaza,F,x,(y+lower)/2,width+.66+.14*d,y-lower,.65,.51+.38*d)
    screen(t.glass,F,x-width/2,x+width/2,top,ceiling,.16)
    for dx in np.linspace(-width/2,width/2,9):
        box(t.sill,F,x+dx,(top+ceiling)/2,.075,ceiling-top,.16,.21)
    box(t.sill,F,x,ceiling-.75,width,.069,.19,.2)
    box(t.bronze,F,x,ceiling,width+1.07,.28,3.21,1.23)
    for dx in np.arange(-width/2,width/2,.81):
        box(t.lamp,F,x+dx,ceiling-.158,.11,.051,.16,2.38)
    for side in [-1,1]:
        box(t.stone,F,x+side*width/2,(ceiling+base)/2,.21,ceiling-base+.52,.72,.36)
        t.tree(a+u*(x+side*(width/2+2.08))+n*3.39)
    start=width*.5
    end=min(start+8.33,L-x-.08)
    if end-start<2: return
    y2=terrain(end,1.03)+.065
    def point(d,offset,dy):
        y=top+(y2-top)*(d-start)/(end-start)
        return xyz(a+u*(x+d)+n*offset,y+dy)
    quad(t.plaza,point(start,.29,0),point(start,1.82,0),point(end,1.82,0),point(end,.29,0))
    quad(t.plaza,point(start,1.82,-.64),point(end,1.82,-.64),point(end,1.82,0),point(start,1.82,0))
    for dh in [.48,1.03]:
        t.sill.add_tube(point(start,1.81,dh),point(end,1.81,dh),.037,6)
    for pos in np.linspace(start,end,9):
        t.sill.add_tube(point(pos,1.81,0),point(pos,1.81,1.03),.034,6)


def tower(t):
    # Terraced entrance, lower floor plates and stepped teaching podium.
    rib=material("mat_concrete_architectural",(.53,.411,.323),roughness=.86)
    black=plain("dark_bronze_fascia",(.082,.069,.058),metallic=.22)
    shadow=material("mat_glass_clear_structural",(.115,.143,.16),roughness=.49)
    t.meshes.extend([rib,black,shadow])
    levels=[(548918553,.42,8.1,2),(548918552,8.1,11.58,1),
            (182489335,11.58,15.16,1),(548918554,15.16,18.86,1)]
    for k,(uid,bottom,top,count) in enumerate(levels):
        outline=t.parts[uid]
        for i,F in enumerate(faces(outline)):
            a,u,n,L=F
            if L<2.5:
                screen(rib,F,0,L,bottom,top,0)
                continue
            cols=max(1,round(L/3.33))
            for col in range(cols):
                x0=L*col/cols
                x1=L*(col+1)/cols
                screen(t.glass,F,x0,x1,bottom,top,-.54)
                box(t.dark,F,x0,(top+bottom)/2,.093,top-bottom,.19,-.39)
                if col%3==0:
                    box(rib,F,x0+.41,(top+bottom)/2,.82,top-bottom,.9,-.23)
            for h in np.linspace(bottom,top,count+1)[1:]:
                box(rib,F,L*.5,h-.56,L,1.12,1.13,-.24)
            if k==0 and i==7:
                entrance(t,F,L*.41,8.7,6.4)
            elif k==0 and n[1]>.65 and L>20:
                for x in np.arange(4,L-2.,7.35):t.tree(a+u*x+n*1.89)
        t.cap(outline,top,t.plaza)
    terrace(t,t.parts[548918554],18.86)
    r=t.parts[548918555]
    # Each occupied level has a deep, ribbed spandrel and a continuous
    # recessed band of glass. Divide the band at the two visible light piers.
    for i,F in enumerate(faces(r)):
        a,u,n,L=F
        for j in range(22):
            h=18.86+4.03*j
            box(rib,F,L/2,h+1.33,L+.15,2.66,.89,-.36)
            for k in range(15):
                x0=k*L/15
                x1=(k+1)*L/15
                pane=t.lit if (k*11+j*7+5*i)%47<3 else shadow
                screen(pane,F,x0,x1,h+2.66,h+4.03,-.63)
                box(black,F,x0+.046,h+3.345,.088,1.37,.16,-.61)
                box(black,F,x0+.011,h+1.33,.031,2.66,.065,.096)
            for k in [4,11]:
                box(t.concrete,F,L*k/15,h+3.345,1.99,1.37,.77,-.34)
            box(black,F,L/2,h+2.64,L,.072,.9,-.35)
        screen(black,F,0,L,107.52,109.82,-.93)
        for k in [4,11]:
            box(t.concrete,F,L*k/15,108.67,2.01,2.3,1.44,-.36)
        box(rib,F,L/2,115.38,L+.31,11.24,1.65,-.69)
        for x in np.linspace(.13,L-.13,28):
            box(t.bronze,F,x,115.39,.057,11.12,.08,.174)
        sign(t,F,L-11.88,114.39,3.69)
    t.cap(r,120.8,t.plaza)
    t.plant((-7.9,4.6),120.8,3,4,-.446)
    for x,z,h in [(-1,9,4.7),(-17,4,6.5),(-12,18,5.1),(2,8,3.4)]:
        t.sill.add_cylinder(x,120.8,z,.115,.058,h,10)
        for dx,dz in ((1.65,0),(-1.37,1.65),(-1.12,-1.88)):
            t.dark.add_tube(pt(x+dx,120.8,z+dz),pt(x,123.02,z),.028,5)


def rounded(corners,radius):
    """Round the four edges of a varying, surveyed-scale upper floor plate."""
    line=[]
    for j,b in enumerate(corners):
        b=np.asarray(b)
        p=corners[j-1]-b
        q=corners[(j+1)%len(corners)]-b
        p=b+radius*p/np.linalg.norm(p)
        q=b+radius*q/np.linalg.norm(q)
        for u in np.linspace(0,1,7):
            line.append(p*(1-u)**2+2*u*(1-u)*b+u*u*q)
    return ring(line)


def glass_course(t,outline,h0,h1,seed,spacing=1.72,tint=None,lip=.26):
    """Untextured vertical glazing behind aluminium posts and slab noses."""
    for k,F in enumerate(faces(outline)):
        L=F[-1]
        n=max(1,round(L/spacing))
        box(t.sill,F,L/2,h0+lip/2,L+.033,lip,.58,-.13)
        for i in range(n):
            pane=t.lit if (i*7+k*11+seed*13)%47==2 else (tint or t.glass)
            screen(pane,F,L*i/n,L*(i+1)/n,h0+lip,h1,-.40)
            box(t.dark,F,L*i/n,(h0+h1)/2,.069,h1-h0,.234,-.305)
    t.cap(outline,h1,t.concrete)


def garden_tree(t,p,y,index):
    x,z=p
    t.plaza.add_box(x,y+.21,z,1.64,.42,1.61,cap_bottom=True)
    t.bronze.add_cylinder(x,y+.39,z,.09,.047,1.83,8)
    for j in range(3):
        angle=2.094*j+index*1.94
        xx=x+.47*math.cos(angle)
        zz=z+.47*math.sin(angle)
        t.bronze.add_tube(pt(x,y+1.7,z),pt(xx,y+2.45,zz),.044,5)
        t.leaf.add_sphere(xx,y+2.51+.21*j,zz,.92,1.05,.8,4,6)


def library(t):
    # The building has a slightly undulating glazed skirt around a stepped
    # five-storey podium. North is the forecourt facing Alumni Green.
    r=t.ring
    simplified=ring(np.asarray(sh.Polygon(r).simplify(.25).exterior.coords[:-1]))
    rear=next(f for f in faces(simplified) if f[2][1]<-.76 and f[3]>27)
    front=next(f for f in faces(r) if f[2][1]>.87 and f[3]>25)
    blue=material("mat_glass_clear_structural",(.35,.57,.62),roughness=.36)
    t.meshes.append(blue)
    for j in range(5):
        low=.42+4.548*j
        glass_course(t,r,low,low+4.548,j,1.68,blue,.44)
        if j:
            # The sun-screen is a white pleated strip. Each diamond is a
            # pair of metal folds in front of clear glass, without a decal.
            a,u,n,L=rear
            for k in range(16):
                x0=L*k/16
                x1=L*(k+1)/16
                p=a+u*x0+.29*n
                q=a+u*x1+.29*n
                m=(p+q)*.5+.53*n
                for x in [p,q]:
                    t.offwhite.add_tube(xyz(x,low+.26),xyz(m,low+1.27),.084,5)
                    t.offwhite.add_tube(xyz(x,low+1.74),xyz(m,low+1.27),.058,5)
                for x,dx in [(p,.33),(q,-.33)]:
                    w=xyz(m,low+1.28)
                    v=np.array([xyz(x,low+.28),w,xyz(x+u*dx,low+1.46)])
                    if np.dot(np.cross(v[1]-v[0],v[2]-v[0]),xyz(n,0))<0:v=v[::-1]
                    t.offwhite.add_mesh(v,np.array([0,1,2]))
            for y in [low+1.83,low+1.96]:box(t.sill,rear,L*.5,y,L,.06,.31,.43)
            box(t.offwhite,front,front[-1]*.5,low+.44,front[-1],.81,.24,.13)
    for k in (.28,.71):
        a,u,n,L=rear
        p=a+u*L*k+n*.29
        q=p+u*(-1 if k<.5 else 1)*1.94
        t.stone.add_tube(xyz(p,t.alt(p)-.43),xyz(q,8.88),1.18,6)
    entrance(t,front,front[-1]*.47,12.6,5.82)
    sign(t,front,6.3,11.1,1.65)
    terrace(t,r,23.16)
    for k in range(9):
        garden_tree(t,np.array([-19.1+5.1*k,34.5-.19*k]),23.16,k)
    # Upper plan narrows and turns about Broadway. Dimensions read against
    # the planning report floor diagrams 16–17, scaled to the OSM towers.
    wide=np.array([[-36.1,-13.],[-19.65,23.0],[31.85,20.6],[3.66,-42.6]])
    narrow=np.array([[-33.6,-27.6],[-29.,8.25],[18.74,6.85],[16.,-30.44]])
    for j in range(10):
        u=j/9
        line=rounded(wide*(1-u)+narrow*u,8.9+u*2.6)
        bottom=23.16+4.004*j
        roof_cap(t.sill,[line],bottom,bottom=True)
        glass_course(t,line,bottom,bottom+4.004,j,1.48,t.glass,.333)
        for F in faces(line):
            L=F[-1]
            box(t.sill,F,L/2,bottom+3.95,L+.04,.09,.37,-.06)
    ring_band(blue,[line],63.2,65.37)
    for F in faces(line):
        L=F[-1]
        box(t.sill,F,L/2,65.431,L,.138,.18,-.024)
        for x in np.linspace(0,L,max(2,round(L/1.64)+1))[:-1]:
            box(t.sill,F,x,64.327,.062,2.14,.16,-.01)
    t.plinth(rounded(narrow*np.array([.49,.72])+[-9,0],6.),63.2,65.4,t.sill)
    for k in range(4):
        t.leaf.add_sphere(10.-k*.28,63.92,-18.3+k*4.21,2.04,.82,2.65,4,7)
    # Raised cylinder and a freestanding helical stair next to the west bay.
    c=np.array([-29.68,4.65])
    sleeve=material("mat_glass_clear_structural",(.62,.78,.87),alpha_mode="BLEND",double_sided=True)
    sleeve.base_color[-1]=.32
    t.meshes.append(sleeve)
    cylinder=ring([c+np.array([math.cos(phi),math.sin(phi)])*4.04
                   for phi in np.linspace(0,2*math.pi,24,endpoint=False)])
    ring_band(sleeve,[cylinder],4.24,23.15)
    t.cap(cylinder,23.15,t.sill)
    for F in faces(cylinder):
        box(t.sill,F,0,13.69,.068,18.91,.07,.022)
        for y in (4.24,8.9,13.51,18.12,23.04):box(t.sill,F,F[-1]*.5,y,F[-1],.17,.15,.02)
    for j in range(4):
        for i in range(20):
            phi=2*math.pi*i/20
            x,z=c+np.array([math.cos(phi),math.sin(phi)])*2.38
            y=4.66+j*4.49+4.49*i/20
            t.bronze.add_box(x,y,z,2.72,.167,.83,yaw=phi)
            p=c+np.array([math.cos(phi),math.sin(phi)])*3.69
            q=c+np.array([math.cos(phi+.31416),math.sin(phi+.31416)])*3.69
            t.sill.add_tube(xyz(p,y+1.),xyz(q,y+1.225),.056,5)
            t.sill.add_tube(xyz(p,y),xyz(p,y+1.),.036,5)
    t.sill.add_cylinder(c[0],4.35,c[1],.98,.96,18.68,20)


def plants(t,mesh,F,x,level,w,depth,length,seed):
    """Hanging planter with three lobed trailing forms, silhouette varied by bay."""
    a,u,n,L=F
    bottom=level+.16
    p=a+u*x+n*depth
    # Cross-section through a leafy curtain: folding on the outside with
    # nonuniform tendrils below, sloping back to a slender planting tray.
    widths=[.03,.26,.54,.78,.99]
    upper=[.16,.57,.44,.51,.14]
    pts=[]
    for i,(along,h) in enumerate(zip(widths,upper)):
        centre=p+u*w*(along-.5)
        off=.18+.14*math.sin(seed+1.4*i)
        y=length*(.35+.52*(.5+.5*math.sin(seed*.77+i*4.46)))
        pts.append((xyz(centre+n*off,bottom+h*(1+.36*math.sin(i+seed))),
                    xyz(centre+n*(off+.14),bottom-.035),
                    xyz(centre+jitter(u,seed+i),bottom-y)))
    for left,right in zip(pts,pts[1:]):
        for j in range(2):
            quad(mesh,left[j+1],right[j+1],right[j],left[j],1.5)


def jitter(u,angle):
    return u*.13*math.sin(1.23*angle)


def living_wall(t,r,levels,top,west,pale,leaf):
    """Real staggered balconies on two elevations and a planted outer wall."""
    dh=(top-19.4)/levels
    for face,F in enumerate(faces(r)):
        a,u,n,L=F
        planted=(n[1]<-.68 or (not west and n[0]>.67) or (west and n[0]<-.67))
        cols=max(3,round(L/3.6))
        width=L/cols
        box(t.dark,F,.11,(19.4+top)/2,.26,top-19.4,.48,-.14)
        for j in range(levels):
            h=19.4+j*dh
            box(t.dark,F,L/2,h+.102,L,.204,.49,-.135)
            for k in range(cols):
                salt=41*j+71*k+19*face+int(west)
                x=k*width
                centre=x+width*.5
                screen(t.lit if salt%37<2 else t.glass,F,x,x+width,h+.2,h+dh,-.36)
                box(t.dark,F,x+.04,h+dh/2,.078,dh,.27,-.23)
                if planted:
                    # Slender continuous trays with irregular deeper groups.
                    depth=.72 if salt%5 else 1.16
                    box(t.dark,F,centre,h+.14,width,.26,depth,depth/2-.068)
                    growth=.38+.62*abs(math.cos(.127*salt+face*.71))
                    length=(5.15 if k in (0,cols-1,cols//3) else 2.41 if salt%5 else .86)*growth
                    plants(t,t.leaf if salt%4 else leaf,F,centre,h,width*(.34+.89*growth),depth,length,salt)
                elif salt%7 not in (1,4):
                    depth=.97+.44*(salt%3)
                    box(pale,F,centre,h+.1,width-.06,.21,depth+.37,depth/2-.19)
                    screen(t.tint,F,x+.055,x+width-.055,h+.2,h+.96,depth-.06)
                    box(t.sill,F,centre,h+.99,width,.06,.085,depth-.06)
                    if salt%5==0:
                        plants(t,leaf,F,centre,h+.75,width*.71,depth-.02,1.83,salt)
        if planted:
            for k in [cols//3,cols*2//3]:
                box(t.dark,F,k*width,(19.4+top)*.5,.78,top-19.4,1.67,.65)
        box(t.sill,F,L/2,top-.15,L+.27,.31,1.04,.17)
    t.cap(r,top)
    terrace(t,r,top)


def solar(t):
    # The four main trusses carry an 18 m terrace beyond the east tower.
    # A lighter grid continues west to the mirrors, about 42 m in all.
    mirror=plain("angled_heliostat_mirror",(.69,.82,.86),metallic=.87,roughness=.13,double_sided=True)
    led=plain("led_heliostat",(.79,.86,.94),(.19,.32,.64),double_sided=True)
    t.meshes.extend([mirror,led])
    for z in (-14,-5,5,14):
        for y in (90.8,96.8):
            t.dark.add_box(20,y,z,36,.48,.37,cap_bottom=True)
        for i in range(6):
            x=2+i*5.
            t.sill.add_tube(pt(x,90.8,z),pt(x,96.8,z),.13,6)
            t.dark.add_tube(pt(x,90.8+6.*(i%2),z),pt(x+5,96.8-6.*(i%2),z),.202,6)
        for x in (-21.5,1.8):
            t.dark.add_box(x,91,z,.21,1.32,.22,cap_bottom=True)
    for z in (-10.,10.):
        t.concrete.add_box(12.27,90.61,z,21.47,.62,9.34,cap_bottom=True)
        t.glass.add_box(11.,94.13,z,14.54,5.68,7.62,cap_bottom=True)
    t.concrete.add_box(12.26,97.03,0,21.4,.66,29.27,cap_bottom=True)
    terrace(t,rectangle(21.4,29.27,0,(12.26,0)),97.36)
    for i in range(4):
        garden_tree(t,np.array([4.62,6.02*i-9.2]),97.37,i)
    t.glass.add_box(11.3,97.53,3.72,5.15,.36,12.29,cap_bottom=True)
    # 16 x 20 fixed mirror facets. Angled undersides can be seen from
    # the planted courtyard between the towers. Light is grouped by facet.
    for i in range(17):
        x=2.1-1.45*i
        t.dark.add_box(x,91.16,0,.118,.52,28.77,cap_bottom=True)
    for j in range(21):
        z=-14.29+1.429*j
        t.sill.add_box(-9.5,91.14,z,23.26,.24,.119,cap_bottom=True)
    for i in range(16):
        for j in range(20):
            x=2.10-1.45*(i+.50)
            z=-14.29+1.429*(j+.50)
            def corner(dx,dz,dy):
                return pt(x+dx,90.81+dx*.233+dz*(j-9.5)*.009+dy,z+dz)
            quad(mirror,corner(-.64,-.61,0),corner(.64,-.61,0),corner(.64,.61,0),corner(-.64,.61,0))
            quad(led,corner(-.085,-.085,-.03),corner(.085,-.085,-.03),
                 corner(.085,.085,-.03),corner(-.085,.085,-.03))
    # Forty independently mounted collector panels on the western roof.
    for i in range(8):
        for j in range(5):
            x,z=-42.5+i*5.25,-21.+j*5.94
            t.sill.add_cylinder(x,58.11,z,.093,.084,1.43,6)
            def panel(dx,dz):
                return pt(x+dx,59.54-dx*(.37+.017*i)+dz*(2-j)*.031,z+dz)
            quad(mirror,panel(-1.77,-1.7),panel(-1.77,1.7),panel(1.77,1.7),panel(1.77,-1.7))
            t.dark.add_tube(panel(-1.77,-1.72),panel(-1.77,1.72),.06,5)
            t.dark.add_tube(panel(1.77,-1.72),panel(1.77,1.72),.06,5)


def central_park(t):
    east,west=t.parts[541962534],t.parts[541962536]
    pale=material('mat_concrete_architectural',(.86,.83,.76))
    olive=plain("trailing_olive",(.071,.131,.036),double_sided=True,roughness=.98)
    t.leaf.base_color=[.35,.49,.21,1.]
    t.meshes.extend([pale,olive])
    for j in range(5):
        bottom=.42+j*3.796
        glass_course(t,t.ring,bottom,bottom+3.796,j,2.67,lip=.23)
    for F in faces(t.ring):
        a,u,n,L=F
        if L<5:continue
        box(t.dark,F,L/2,4.97,L,.26,2.13,.95)
        for x in np.arange(.67,L-1.3,4.03):
            box(t.dark,F,x,2.7,.11,4.82,.15,1.76)
        if n[1]<-.85 and L>35:
            entrance(t,F,L*.45,6.87,4.96)
            for x in np.arange(3.5,L-1.,8.81):
                t.tree(a+u*x+n*3.5)
        for j in range(3):
            h=8.21+j*3.75
            box(t.dark,F,L*.5,h,L,.22,1.19,.43)
            cols=math.ceil(L/3)
            for k in range(cols):
                mesh=t.leaf if (k+j)%4 else olive
                plants(t,mesh,F,(k+.5)*L/cols,h,L/cols,1.05,3.45 if k%4==0 else .93,k+j*7)
    living_wall(t,east,29,115.92,False,pale,olive)
    living_wall(t,west,12,58.11,True,pale,olive)
    t.plinth(rectangle(11.46,19.4,-4,(31.7,-.9)),115.92,117,t.dark)
    t.plant((32.3,-.77),117,4,3,-.07)
    for i in range(6):garden_tree(t,np.array([7.24+i,18.-i*7.]),19.4,i)
    for i in range(8):
        x=-42.7+5.94*i
        t.plaza.add_box(x,19.58,19.65,5.71,.37,1.68)
        t.leaf.add_sphere(x,20.05,19.65,2.95,.51,.82,3,7)
        if i%2==0:garden_tree(t,np.array([x,16.4]),19.4,i)
    solar(t)


def inputs():
    archive=SRC/(SLUG+'.zip')
    spec=load(SRC/'inventory.json')
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==spec['sha256']
    with zipfile.ZipFile(archive) as z:
        rows=json.loads(z.read(SLUG+'/building.geojson'))['features']
    fs={f['properties']['uid']:f for f in rows}
    assert len(fs)==len(rows)==spec['counts']['building']
    parts=load(SRC/'building-parts.geojson')
    return fs,parts,archive,spec


def model(f,g,parts,key):
    p=f['properties']
    centre=(p['centroidLon'],p['centroidLat'])
    # Approved RL79.50 over a 65.50 m tower fixes Building 2 at RL14.00.
    base=14. if key=='library' else round(g.sample(*centre),3)
    t=Tower(g,shape(f['geometry']),centre,base,'market')
    t.parts={}
    for part in parts['features']:
        d=part['properties']
        if d['parentUid']!=p['uid']:continue
        geom=max(sh.get_parts(shape(part['geometry'])),key=lambda x:x.area)
        t.parts[int(d['uid'][4:])]=ring([t.enu.to_xz(*q) for q in geom.exterior.coords[:-1]])
    return t


ITEMS = [
 dict(uid="way/976544928",slug="uts-tower",name="悉尼科技大学主塔",nameEn="UTS Tower, Building 1",
      key="tower",towerPartId="way/548918555",focus=(271,129,21),height=121.,architect="Michael Dysart, NSW Government Architect’s Office",year=1979,
      form="Brutalist university tower over five terraced podium levels. A square concrete shaft is rotated approximately 25 degrees to meet the original campus alignment.",
      floors=32,heightNote="UTS describes about 120 m, 32 levels and occupation on levels 2–27. The tower register lists 121 m with 33 levels. The model uses 121 m to the deep parapet and treats thin radio masts separately.",
      observed=["tower","campus","mirror"],sources=[UTS,CAMPUS],
      night="Recessed office lights and a warm entrance canopy. The roof letters are pale solid volumes without an assumed animated display.",
      notes="The dark ribbon windows and upper piers are read from the Broadway façade. Other sides have similar inferred bay rhythms. The small roof antennas are visual approximations."),
 dict(uid="way/245274989",slug="one-central-park",name="中央公园一号",nameEn="One Central Park",
      key="central_park",towerPartId="way/541962534",focus=(265,302,19),height=117.,architect="Ateliers Jean Nouvel with PTW Architects",year=2014,
      form="East and west residential towers above a continuous shopping podium. The east tower carries a trussed sky garden with a projecting mirror array above the western roof.",
      floors=34,heightNote="The city register gives 117 m and 34 floors for the taller east tower. OSM gives 34 and 17 floors for the two parts. The west roof is estimated at 58.1 m from the storey proportions.",
      observed=["east","garden","entry","mirror","balconies"],sources=[NOUVEL,HELIO,TRUSS],
      night="Individual emissive facets below the reflector gantry, warm retail and apartment light groups. The original lighting artwork and its video sequence are not reproduced.",
      notes="The 40 western roof trackers and 320 eastern mirror panels follow documented counts. Four trusses, an 18 m garden projection and about 42 m total reach follow the published design. Panel angles, tray planting and the cantilever elevation are estimates. Each mirror uses one light proxy. The trackers are static."),
 dict(uid="way/182489351",slug="uts-central",name="悉尼科技大学中央楼",nameEn="UTS Central, Building 2",
      key="library",focus=(178,247,18),height=65.5,architect="fjmt, design director Richard Francis-Jones",year=2019,
      form="Concrete and steel learning hub with a curved glazed podium, folding sunscreens, roof gardens and progressively narrowing upper floors facing Broadway.",
      floors=17,heightNote="UTS records two underground floors, five podium floors and ten upper floors. The older OSM count of eight has been superseded. NSW SSD 7382 gives 23.16 m to the podium and 65.5 m overall at RL 79.50. CVU also gives 65.5 m.",
      observed=["campus","podium","corner"],sources=[FACTS,NSW,CAMPUS,HEIGHT],
      night="Soft reading-room window groups, outdoor entrance lights and dark upper glazing. No evidence used for a programmable crown.",
      notes="The tower plate transition uses the proportions of figures 16 and 17 in the NSW assessment. The glazed corner, patterned screen, curved stair and external garden placement are simplified. The underground storeys are not modelled."),
]


def cameras(g):
    return dict(overview=dict(name='百老汇街两侧的校园与花园塔楼',lon=151.19786,lat=-33.88554,altM=217.,
                              headingDeg=62,pitchDeg=-25,distanceM=360),
                drone=anchor(g,'沿百老汇街向东飞行',(151.19984,-33.88425),73,87,-12,(151.20193,-33.88406)),
                drive=anchor(g,'沿百老汇街向西行驶',(151.20132,-33.88425),.39,267,-2,(151.19991,-33.88430)),
                walk=anchor(g,'沿中央公园一号街廊步行',(151.20107,-33.88434),.31,267,-1,(151.20026,-33.88437)))


def main():
    features,parts,archive,inventory=inputs()
    grid=RasterGrid(load(RAW/'raster/ground.json'))
    raster=load(RAW.parent/'planning/raster-summary-extensions.json')
    source=raster['regions'][SLUG]
    for layer,digest in source['sha256'].items():
        assert hashlib.sha256((RAW/'raster'/(layer+'.json')).read_bytes()).hexdigest()==digest
    w,s,e,n=grid.bounds
    credits=inventory['sources']+raster['sourceCredits'][:2]+[
        dict(name=AUTHOR,license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/',
             notes='Original geometric reconstructions. External photographs were inspected, never embedded.'),
    ]
    cfg=dict(schemaVersion='theworld.region/v1',id=REGION.as_posix(),name='悉尼 · 中央公园与悉尼科技大学',
             nameEn='Sydney · Central Park and UTS',adcode='17200',
             description='百老汇街以南是中央公园一号的垂直花园，北侧可见悉尼科技大学的混凝土主塔、曲面玻璃图书馆和校友绿地。',
             bounds=grid.bounds,origin=dict(lon=round((w+e)*.5,7),lat=round((s+n)*.5,7),altM=0),
             waterLevelM=raster['waterLevelM'],minimumBuildingAreaM2=.1,coordinateSystem=raster['coordinateSystem'],
             lighting=dict(glassGain=.19,facadeGain=.66,roadGain=.36),spawnPoints=cameras(grid),attribution=credits)
    save(RAW/'region-config.json',cfg)
    save(OUT/'manifest.json',cfg)
    targets=load(SRC/'tall.json')
    tall={r['uid']:r for r in targets['buildings']}
    assert set(tall)=={r['uid'] for r in ITEMS if r['height']>=100}
    registry=[]
    overrides={}
    views={}
    for spec in ITEMS:
        uid=spec['uid']
        key=spec['key']
        lid=spec['slug']
        height=spec['height']
        shape_source=features[uid]
        props=shape_source['properties']
        t=model(shape_source,grid,parts,key)
        {'tower':tower,'library':library,'central_park':central_park}[key](t)
        path=f"landmarks/{lid}.glb"
        stats=t.export(OUT/path,spec['nameEn'])
        record=dict(id=lid,name=spec['name'],nameEn=spec['nameEn'],category='tower' if uid in tall else 'university',
                    file=path,lon=props['centroidLon'],lat=props['centroidLat'],heightM=height,
                    baseAltM=t.base,yawDeg=0,scale=1,cutoutRadiusM=0,replacesOsmIds=[props['osm_id']],
                    focusDistanceM=spec['focus'][0],focusYawDeg=spec['focus'][1],focusPitchDeg=spec['focus'][2],
                    description=spec['form'],descriptionEn=spec['form'],author=AUTHOR,license='CC-BY-4.0',stats=stats,
                    generator="pipeline/build_sydney_central_park_uts.py")
        refs=spec['sources']+['https://www.openstreetmap.org/'+uid]
        if uid in tall:
            rank=tall[uid]
            assert rank['heightM']==height and spec['towerPartId'] in rank['parts']
            record.update(tallBuildingRank=rank['rank'],towerPartId=spec['towerPartId'],
                          focusLon=rank['ref'][0],focusLat=rank['ref'][1])
            refs+=rank['references']+['https://www.openstreetmap.org/'+part for part in rank['parts']]
        registry.append(record)
        photos=[PHOTOS[k] for k in spec['observed']]
        views[lid]=spec['observed']
        perimeter=np.array([t.alt(p)+t.base for p in t.ring])
        audit=dict(officialName=record['name'],officialNameEn=record['nameEn'],architect=spec['architect'],
            year=spec['year'],floors=spec['floors'],architecturalHeightM=height,heightNote=spec['heightNote'],
            structuralSystem=spec['form'],materialIds=stats['materialSlots'],photoReferences=photos,
            referenceSources=refs+[p['descriptionUrl'] for p in photos],
            keyFeaturesVerified=[p['observation'] for p in photos],
            coordinateAudit=dict(osmUid=uid,parts=[f'way/{k}' for k in t.parts],
                pivotWGS84=[record['lon'],record['lat']],baseAltM=t.base,
                perimeterMinMedianMaxM=np.round(np.percentile(perimeter,[0,50,100]),3).tolist(),
                datum=cfg['coordinateSystem']['verticalDatum'],
                method=('Approved RL79.50 minus architectural height of 65.50 m.' if key=='library' else
                        'Shared Geoscience Australia bare-earth terrain at the parent footprint centroid.'),
                foundation='Footprint skirt samples each mapped corner and extends at least 2.6 m below local terrain.'),
            modelAssumptions=[spec['notes'],'Unseen details and night lighting are visual approximations. Photo viewpoint heights are unconfirmed.'],
            nightLighting=dict(signature=spec['night'],supportedModes=['daily','asian_games','golden_gala','cyber_pulse']))
        save(OUT/'building'/(lid+'.json'),dict(architecturalAudit=audit))
        overrides[str(props['osm_id'])]=dict(reference=spec['observed'][0],heightM=height,heightSource=spec['heightNote'],
            archetype='modern_curtain_tower',facadeMaterial='mat_facade_office_stone' if key=='tower' else 'mat_glass_curtain_teal',
            roofMaterial='mat_concrete_architectural',roofShape='flat')
    save(OUT/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=cfg['id'],
                                            landmarks=registry,attribution=credits))
    save(REF/'reviewed.json',dict(photos=PHOTOS,landmarkViews=views,overrides=overrides,
        usage='Architectural observations only. No photographs, projected pixels or original night artwork included.'))
    save(REF/'footprint-inventory.json',inventory)
    save(REF/'building-parts.geojson',parts)
    save(REF/'source-lineage.json',dict(vectorArchiveSha256=inventory['sha256'],terrain=source,attribution=credits,
        sourceHashes=raster['sourceHashes'],sourceValueHashes=raster['sourceValueHashes'],valueHashes=raster['valueHashes'],
        siteGrade=raster['siteGradeAdjustments'][1],method=raster['method'],water='No tidal shoreline in this block.',
        rebuild=['prepare_sydney_osm.py --extensions','prepare_sydney_tall.py','prepare_sydney_raster.py',
                 'prepare_sydney_raster_extensions.py','build_sydney_central_park_uts.py']))
    run('scout_building_references','--region-dir',OUT,'--osm-zip',archive,'--online')
    styles=load(REF/'style-overrides.json')
    # Preserve the original building tags and local housing use on the short
    # Chippendale terrace frontage. Paint and brick are neighbourhood estimates.
    for uid,f in features.items():
        p=f['properties'];num=str(p['osm_id'])
        if num in overrides:continue
        if num=='337698575':
            styles['overrides'][num]=dict(osmId=num,reference='alumni',archetype='academic_campus',
                facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',
                roofShape='flat',rationale=PHOTOS['alumni']['observation'])
        elif p['building'] in ('gate','kiosk'):
            styles['overrides'][num]=dict(osmId=num,archetype='academic_campus',
                facadeMaterial='mat_facade_brick_academic',roofMaterial='mat_concrete_architectural',
                roofShape='flat',heightM=3.4,heightSource='Estimated single level from the tagged kiosk or gate function.')
        elif p['building'] in ('house','terrace') or (p['building']=='yes' and not p.get('building:levels')):
            style=dict(osmId=num,archetype='academic_campus',facadeMaterial='mat_facade_brick_academic',
                roofMaterial='mat_metal_anodized_silver',roofShape='flat',
                rationale='Low-rise Chippendale side street. Brick finish is typological, individual paint is unverified.')
            if not p.get('building:levels'):
                style.update(heightM=6.7 if p['building']=='house' else 5.4,
                             heightSource='Low-rise typology estimate from nearby OSM two-storey terrace tags. No measured roof.')
            styles['overrides'][num]=style
        elif num not in styles['overrides']:
            campus=p['building']=='university'
            commercial=p.get('addr:street') in ('Broadway','Kensington Street')
            styles['overrides'][num]=dict(osmId=num,
                archetype='academic_campus' if campus else 'commercial_mall' if commercial else 'residential_balcony_tower',
                facadeMaterial=('mat_facade_office_stone' if campus else
                                'mat_facade_brick_academic' if commercial else 'mat_facade_residential_modern'),
                roofShape='flat',roofMaterial='mat_concrete_architectural',
                rationale='Context estimate from mapped university use and the surrounding Broadway street frontage. Original storey count retained.')
    styles['summary']=dict(totalOverrides=len(styles['overrides']),byArchetype=dict(Counter(
        row['archetype'] for row in styles['overrides'].values())))
    save(REF/'style-overrides.json',styles)
    run('build_region','--region-dir',OUT,'--config-json',RAW/'region-config.json','--osm-zip',archive,
        '--ground-json',RAW/'raster/ground.json','--dem-json',RAW/'raster/dem.json','--landcover-json',RAW/'raster/landcover.json')
    run('sync_building_provenance','--region-dir',OUT)
    run('export_engine_package','--region-dir',OUT)
    print(load(OUT/'manifest.json')['stats'])


if __name__=='__main__':
    main()
