#!/usr/bin/env python3
"""Eight independently researched Transbay towers, with actual floorplates, profiles,
and reconstructed physical facade relief. Source citations in individual dossiers."""
import math,json
from pathlib import Path
import numpy as np
import shapely as sh
from shapely import affinity
from shapely.geometry import Polygon,box
from build_region import LocalENU,RasterGrid
from build_san_francisco_ferry_landmarks import local_geom,edges,polys,roof,solid,wall,band,xyz,facade
from build_san_francisco_salesforce_core import beam
from gltf_util import REPO_ROOT,MeshBuilder,write_glb

REGION=REPO_ROOT/'north-america/united-states/california/san-francisco/salesforce-transbay'
RAW=REPO_ROOT/'raw-sources/san-francisco'
BASE=RAW/'salesforce-transbay'
BUILDINGS={
    72963089:('millennium-tower',196.6,58),
    611390934:('park-tower-transbay',184.5,43),
    79377216:('jpmorgan-chase-building',128.,31),
    127460048:('535-mission-street',115.4,26),
    80296717:('222-second-street',112.8,26),
    192883913:('199-fremont-street',111.3,27),
    80296740:('101-second-street',108.,26),
    256065251:('50-beale-street',100.,23),
}
ATTACH=[80296709,80296716,80296724]
def main_shapes():
    result={}
    for line in (RAW/'planning/osm-footprints.jsonl').open():
        d=json.loads(line);i=int(d['id'].split('/')[-1])
        if i in BUILDINGS or i in ATTACH:
            result[i]=(d,sh.from_wkb(bytes.fromhex(d['wkb'])))
    return result

def materials(glass,frame,stone=(.91,.90,.84)):
    return dict(
        glass=MeshBuilder('mat_glass_clear_structural',base_color=(*glass,1),emissive=(.035,.045,.058)),
        glassAccent=MeshBuilder('mat_glass_clear_structural',base_color=(*(min(1,c*1.27) for c in glass),1),emissive=(.02,.025,.03)),
        steel=MeshBuilder('mat_metal_anodized_silver',base_color=(*frame,1)),
        dark=MeshBuilder('mat_metal_anodized_silver',base_color=(.19,.23,.25,1)),
        stone=MeshBuilder('mat_stone_travertine_warm',base_color=(*stone,1)),
        concrete=MeshBuilder('mat_concrete_architectural',base_color=(.62,.64,.63,1)),
        roof=MeshBuilder('mat_concrete_architectural',base_color=(.48,.50,.51,1)),
        led=MeshBuilder('mat_led_accent_secondary',base_color=(1.,.9,.68,1),emissive=(1.,.76,.48)),
        grass=MeshBuilder('roof_terrace_planting',base_color=(.26,.40,.15,1),roughness=.9),
        railing=MeshBuilder('mat_glass_clear_structural',base_color=(.66,.76,.81,1),emissive=(.02,.025,.03)),
    )

def clip_uv(g,umin=-1000,vmin=-1000,umax=1000,vmax=1000):
    # U NE direction, V SE direction, aligned to the actual city street grid.
    rotated=affinity.rotate(g,45,origin=(0,0))
    return sh.orient_polygons(affinity.rotate(rotated.intersection(box(umin,vmin,umax,vmax)),-45,origin=(0,0)),exterior_cw=True)

def floor_curtain(m,g,y0,y1,bay=2.3,pier=.13,spandrel=.20,depth=.16,wide=False,seed=0):
    """Curtain-wall glazing recessed behind physical horizontal and vertical aluminum profiles."""
    for a,b in edges(g):
        delta=b-a;length=np.linalg.norm(delta)
        if length<.12:continue
        tangent=delta/length;n=np.array([-tangent[1],tangent[0]])
        count=max(1,round(length/bay));span=length/count
        wall(m['glass'],a,b,y0,y1,-depth)
        wall(m['steel'],a,b,y0,y0+spandrel)
        # Upper and lower projections are actual geometric faces.
        m['steel'].add_quad(xyz(a,y0+spandrel),xyz(b,y0+spandrel),xyz(b-n*depth,y0+spandrel),xyz(a-n*depth,y0+spandrel))
        for k in range(count+1):
            p=a+delta*k/count
            p0=p-tangent*min(pier*.5,span*.22);p1=p+tangent*min(pier*.5,span*.22)
            wall(m['steel'],p0,p1,y0+spandrel,y1)
            if wide and k<count:
                q=p+delta/count
                wall(m['glassAccent'],p+delta/count*.4,q,y0+spandrel,y1,-depth+.035)
            if k<count and (k*7+seed*11+int(abs(a[0])*5))%39==6:
                p0=p+delta/count*.13;p1=p+delta/count*.85
                wall(m['led'],p0,p1,y0+spandrel+.07,y0+spandrel+.22,-depth+.06)

def roof_details(m,g,y,top,rail=True):
    if g.is_empty:return
    roof(m['roof'],g,y)
    if rail:
        for a,b in edges(g):band(m['steel'],a,b,y+.32,.64,.18)
    c=max(polys(g),key=lambda p:p.area).representative_point();width=min(10,math.sqrt(g.area)*.22)
    h=max(.35,top-y)
    m['roof'].add_box(c.x,y+h*.5,c.y,width,h,width*.75,yaw=.78)
    for z in (-1,1):
        m['steel'].add_box(c.x+width*.08,y+h-.1,c.y+z*width*.22,width*.55,.25,.52,yaw=.78)

def tiered(m,levels,top,style,foundation=None,roof_rail=True):
    if foundation is None:foundation=levels[0][0]
    solid(m['concrete'],m['concrete'],foundation,-3.0,0.)
    prev=None
    for i,(g,y0,y1) in enumerate(levels):
        if prev is not None and prev.area>g.area+.65:
            exposed=prev.difference(g)
            roof(m['roof'],exposed,y0)
            for a,b in edges(prev):
                if exposed.buffer(.08).covers(sh.geometry.Point((a+b)/2)):
                    band(m['steel'],a,b,y0+.46,.15,.18)
        if style.get('masonry'):
            facade(m,g,y0,y1,bay_width=style['bay'],pier=style['pier'],spandrel=style['spandrel'],lobby=i==0,light=i%6==0)
        else:
            floor_curtain(m,g,y0,y1,bay=style['bay'],pier=style['pier'],spandrel=style['spandrel'],depth=style.get('depth',.15),wide=style.get('wide',False),seed=i)
        prev=g
    roof_details(m,levels[-1][0],levels[-1][2],top,rail=roof_rail)

def levels_for(g,n,h,forms=None):
    hts=np.linspace(0,h,n+1);out=[]
    for k,(y0,y1) in enumerate(zip(hts[:-1],hts[1:])):
        shape=g if forms is None else forms(k,y0)
        if shape.is_empty:raise RuntimeError('empty floorplate')
        out.append((shape,y0,y1))
    return out

def tall_millennium(g,h,n):
    m=materials((.27,.46,.61),(.59,.70,.77))
    style=dict(bay=1.68,pier=.12,spandrel=.16,depth=.22,wide=True)
    floor=levels_for(g,n,h-8.4)
    tiered(m,floor,h-7.8,style,roof_rail=False)
    y=h-8.4; p=max(polys(g),key=lambda a:a.area)
    r=np.array(p.exterior.coords[:-1])
    # Gradually rising crystalline crown on the outer curtain wall, visible
    # against the Salesforce Tower from roof park and street photos.
    uv=np.c_[(r[:,0]-r[:,1])/2**.5,(r[:,0]+r[:,1])/2**.5]
    zmin,zmax=np.min(uv[:,1]),np.max(uv[:,1])
    tops=h-5.9+5.9*(uv[:,1]-zmin)/(zmax-zmin)
    for i,a in enumerate(r):
        j=(i+1)%len(r);b=r[j]
        if np.linalg.norm(b-a)<.10:continue
        m['glass'].add_quad(xyz(a,y),xyz(b,y),xyz(b,tops[j]),xyz(a,tops[i]))
        beam(m['steel'],xyz(a,tops[i]),xyz(b,tops[j]),.18,.18)
        beam(m['steel'],xyz(a,y),xyz(a,tops[i]),.18,.18)
    roof(m['roof'],g.buffer(-.3),y)
    return m

# The six detailed curtain walls below use local U (NE), V (SE) coordinates,
# fitted to the survey footprint. The remaining two assets use the original
# tiered() implementation, which preserves the byte stream of existing exports.
REFINED=(611390934,79377216,127460048,80296717,192883913,256065251)


def daylight(m,blue):
    # A weak cool tint for stand-alone glTF importers without an environment
    # map. Never let automatic emissive defaults turn spandrels into light bars.
    for key,value in (('glass',1.),('glassAccent',1.09),('apron',.78),('railing',.6)):
        if key in m:
            m[key].emissive=[v*value for v in blue]
            m[key].metallic=.76
    m['railing'].double_sided=True
    m['steel'].metallic=.74
    m['dark'].metallic=.68


def grid(u,v):
    return np.array((u+v,v-u))/math.sqrt(2.)


def finish(m,key,tint,material='mat_metal_anodized_silver'):
    m[key]=MeshBuilder(material,base_color=(*tint,1.))
    return m[key]


def down(mesh,g,y):
    """Expose underside of an overhang instead of sealing an open loggia."""
    for p in polys(g):
        for tri in sh.constrained_delaunay_triangles(p).geoms:
            if tri.area<1.e-5:continue
            v=np.asarray(sh.orient_polygons(tri).exterior.coords)[:3]
            mesh.add_mesh(np.array([xyz(x,y) for x in v]),np.array([0,1,2]),
                          nor=np.tile([0.,-1.,0.],(3,1)),uv=v/4)


def tray(mesh,a,b,bottom,top,inset,projection):
    """Extrude three exposed sides of a mullion from the plane of its IGU."""
    d=b-a
    t=d/np.linalg.norm(d)
    n=np.array([-t[1],t[0]])
    p=a+n*projection;q=b+n*projection
    wall(mesh,a+n*inset,p,bottom,top)
    wall(mesh,p,q,bottom,top)
    wall(mesh,q,b+n*inset,bottom,top)


def stringer(mesh,a,b,y,height,back,front):
    """The exposed web and both flanges of a projecting transom."""
    t=(b-a)/np.linalg.norm(b-a);n=np.array([-t[1],t[0]])
    p,q=a+n*front,b+n*front
    wall(mesh,p,q,y,y+height)
    mesh.add_quad(xyz(p,y),xyz(a+n*back,y),xyz(b+n*back,y),xyz(q,y))
    mesh.add_quad(xyz(p,y+height),xyz(q,y+height),xyz(b+n*back,y+height),xyz(a+n*back,y+height))


def occupied(m,p,q,y,seed):
    if seed%31 in (2,8):
        d=q-p
        wall(m['led'],p+d*.135,q-d*.135,y,y+.095,.018)


def glazed_edge(m,a,b,k,y,z,kind):
    """Park glass fins, the 560 Mission sunscreen and 50 Beale bronze frames."""
    length=np.linalg.norm(b-a)
    if length<.44:
        wall(m['steel'],a,b,y,z)
        return
    t=(b-a)/length;normal=np.array([-t[1],t[0]])
    park=kind=='park'; chase=kind=='chase'
    step=1.65 if park else 1.56 if chase else 1.53
    count=max(1,round(length/(step*3)))*3 if chase else max(1,round(length/step))
    pitch=length/count
    recess=.095 if park else .20 if chase else .22
    low=y+(.49 if park else .93 if chase else .88)
    for i in range(count):
        p=a+t*(pitch*i)
        q=p+t*pitch
        # The opaque backpan and clear vision lite are distinct glass zones.
        u=p-normal*recess; v=q-normal*recess
        wall(m['apron'],u,v,y,low)
        wall(m['glassAccent'] if k==0 else m['glass'],u,v,low,z)
        occupied(m,u,v,low+.23,i*13+k*17+int(a[0]*3.4))
        # The edge caps end at the glazing bead, with no hidden rear faces.
        w=.055 if park else .069 if chase else .092
        tray(m['steel'],p-t*w/2,p+t*w/2,y,z,-recess,.013 if park else -.075 if chase else .038)
        if park and (i+k//3)%3==0:
            # Slender, staggered vertical glass fins in a three-floor rhythm.
            tray(m['railing'],p-t*.022,p+t*.022,y+.055,z-.055,.0,.255)
        elif chase and i%3==0:
            # Projecting spine with a pair of edge beads beyond the glass.
            tray(m['dark'],p-t*.085,p+t*.085,y,z,-.09,.415)
            for offset in (-.075,.075):
                c=p+t*offset+normal*.435
                band(m['steel'],c-t*.028,c+t*.028,(y+z)/2,z-y,.075)
        elif not (chase or park):
            # The thin bronze cap projects past the face of the stepped jamb.
            tray(m['dark'],p-t*.029,p+t*.029,y+.03,z-.03,.028,.166)
    tray(m['steel'],b-t*.032,b+t*.032,y,z,-recess,.012)
    if chase:
        # Widely spaced uprights carry separate horizontal blades with open air
        # visible between them, as in the Nathaniel Lindsey exterior detail.
        for dy in (.04,.48,.93):
            stringer(m['dark'],a,b,y+dy,.094,.155,.5)
        stringer(m['steel'],a,b,z-.76,.068,-recess,-.101)
        stringer(m['steel'],a,b,low,.08,-recess,-.10)
    elif park:
        stringer(m['steel'],a,b,y,.064,-recess,.024)
        wall(m['dark'],a,b,low-.033,low+.006,-recess+.012)
    else:
        stringer(m['steel'],a,b,y,.102,-recess,.062)
        stringer(m['steel'],a,b,low,.072,-recess,-.042)
        stringer(m['steel'],a,b,z-.24,.067,-recess,-.127)


def portal(m,centre,direction,width,height,recess,canopy):
    """Steel storefront surround, paired doors, hardware and canopy hangers."""
    d=direction/np.linalg.norm(direction)
    n=np.array([-d[1],d[0]])
    def strip(mesh,start,end,base,h,off,depth):
        p=centre+n*off
        band(mesh,p+d*start,p+d*end,base+h*.5,h,depth)
    for i in range(4):
        left=width*(i/4-.5);right=left+width/4
        strip(m['glassAccent'],left,right,.08,height-.08,recess,.06)
        strip(m['steel'],left,left+.09,0,height,recess+.05,.13)
        strip(m['dark'],left,right,0,.135,recess+.064,.055)
        j=left+(width/4-.22 if not i%2 else .22)
        strip(m['steel'],j-.025,j+.025,.78,.98,recess+.155,.055)
        for y in (.83,1.69):strip(m['steel'],j-.025,j+.025,y,.055,recess+.106,.09)
    strip(m['steel'],width/2-.05,width/2+.05,0,height,recess+.05,.13)
    strip(m['steel'],-width/2,width/2,height-.16,.16,recess+.06,.16)
    strip(m['dark'],-width*.69,width*.69,height+.11,.16,recess+canopy/2,canopy)
    strip(m['led'],-width*.58,width*.58,height+.075,.038,recess+canopy-.19,.073)
    for f in (-.57,.57):
        c=centre+d*width*f
        beam(m['steel'],xyz(c+n*recess,height+1.24),xyz(c+n*(recess+canopy-.10),height+.25),.045,.045)


def plant(m,g,y,top,centre,size,rail=True,units=3):
    """Screened penthouse and a low service bank inside the roof parapet.
    Screen placement and equipment arrangement are massing estimates."""
    roof(m['roof'],g,y)
    if rail:
        for a,b in edges(g):
            band(m['steel'],a,b,y+.23,.46,.145)
            band(m['dark'],a,b,y+.49,.064,.21)
    u,v=centre; w,d=size
    def unit(mesh,x,z,base,h,width,depth):
        c=grid(u+x,v+z)
        mesh.add_box(c[0],base+h*.5,c[1],width,h,depth,yaw=-math.pi/4,cap_bottom=True)
    rise=top-y
    unit(m['concrete'],0,0,y,rise-.15,w,d)
    unit(m['steel'],0,0,top-.15,.15,w+.17,d+.17)
    # Corner posts, equipment access and true projecting ventilation blades.
    for sign in (-1,1):
        for i in range(7):
            unit(m['steel'],w*(i/6-.5),sign*d*.5,y,rise-.15,.094,.165)
        for i in range(max(3,int(rise/.19))):
            unit(m['dark'],0,sign*(d*.5+.055),y+.08+i*.171,.064,w-.16,.138)
        for i in range(max(2,int(rise/.25))):
            unit(m['dark'],sign*(w*.5+.046),0,y+.095+i*.192,.063,.123,d-.22)
    for i in range(units):
        x=(i-(units-1)*.5)*(w-.6)/units;z=-d*.5-1.32
        unit(m['dark'],x,z,y,.15,2.12,1.81)
        unit(m['steel'],x,z,y+.15,.55,1.88,1.66)
        c=grid(u+x,v+z)
        m['dark'].add_cylinder(c[0],y+.7,c[1],.60,.60,.085,segments=16,smooth=False)
        for off in range(-3,4):
            unit(m['steel'],x+off*.14,z,y+.79,.028,.032,2*math.sqrt(.34-(off*.14)**2))
        unit(m['dark'],x,z,y+.82,.046,.16,.16)


def park_tower(g,h,n,enu,parts):
    m=materials((.33,.54,.69),(.72,.79,.84))
    finish(m,'apron',(.27,.46,.62),'mat_glass_clear_structural')
    daylight(m,(.108,.217,.328))
    shapes={}
    for feat in parts:
        if feat['properties'].get('parentUid')=='way/611390934':
            p=local_geom(sh.geometry.shape(feat['geometry']),enu,.12)
            shapes[int(feat['properties']['building:levels'])]=p
    # Keep the enclosing survey wall at grade: adjoining entries in the part
    # map differ by centimetres, leaving a spurious narrow internal court.
    # The OSM 43-storey part is narrower than the built tower. Its NE
    # neighbour is tagged as podium only, but Class 1 returns there exceed
    # 170 m. Clip the two taller tiers to those measured plan extents.
    assert {11,27,43}==set(shapes)
    mid=clip_uv(g,-26.1,-17.45,17.4,26.)
    upper=clip_uv(mid,-15.05,-17.45,17.4,26.)
    lower_cut=affinity.rotate(box(-27.,-19.,-14.,-4.7),-45,origin=(0,0))
    upper_cut=affinity.rotate(box(4.15,12.45,19.,28.),-45,origin=(0,0))
    loggia=affinity.rotate(box(-30,9,-13.6,30),-45,origin=(0,0))
    # Two offset stacks of balconies, visible from opposite streets.
    # Slabs appear at three-storey intervals, with the last opening cropped
    # to the underside of the glazed roof screen.
    cuts={k:lower_cut for k in range(11,26,3)}
    cuts.update({k:upper_cut for k in range(26,42,3)})
    deck=h-10.55
    step=deck/n
    solid(m['concrete'],m['roof'],g,-3.,0.)
    def rim(shape,y,material):
        for a,b in edges(shape):
            band(m['steel'],a,b,y+.995,.075,.083)
            wall(material,a,b,y+.095,y+.95)
            count=max(1,round(np.linalg.norm(b-a)/1.75))
            for j in range(count):
                pos=a+(b-a)*j/count
                beam(m['steel'],xyz(pos,y+.03),xyz(pos,y+1.),.052,.065)
    for k in range(n):
        y=k*step;z=y+step
        p=g if k<11 else mid if k<27 else upper
        if k<3:p=p.difference(loggia)
        start=next((j for j in (k,k-1,k-2) if j in cuts),None)
        if start is not None:
            cut=cuts[start]
            garden=p.intersection(cut)
            p=p.difference(cut)
            if start==k:
                roof(m['roof'],garden,y)
                # Narrow planter along the protected wall of each balcony.
                channel=box(-15.32,-15.91,-14.38,-5.5) if k<26 else box(4.58,13.38,5.5,24.83)
                garden_bed=affinity.rotate(channel,-45,origin=(0,0))
                solid(m['concrete'],m['grass'],garden_bed,y+.015,y+.46)
                rim(garden,y,m['railing'])
                for a,b in edges(garden):
                    band(m['steel'],a,b,y+.035,.32,.24)
                    band(m['dark'],a,b,y+.194,.06,.27)
                # Solid slab underside is visible at pedestrian eye level.
                underside=min(deck,y+step*3)-.112
                down(m['dark'],garden,underside)
                for a,b in edges(garden):band(m['steel'],a,b,underside+.034,.15,.191)
        for a,b in edges(p):
            glazed_edge(m,a,b,k,y,z,'park')
    # Covered entrance at Howard and Beale. The three-storey void has an
    # exposed soffit and perimeter support columns, not a dark texture.
    down(m['dark'],g.intersection(loggia),3*step)
    for u,v in [(-24.,11.),(-24.,18.),(-24.,24.),(-16.,24.)]:
        c=grid(u,v)
        m['steel'].add_cylinder(c[0],0,c[1],.48,.48,3*step,segments=16,smooth=False)
    portal(m,grid(-19.,9.),grid(1,0),6.5,3.25,.09,3.)
    for y,p in ((step*11,g.difference(mid)),(step*27,mid.difference(upper))):
        # Remove zero-area remnants of clipping a shared edge before
        # sweeping handrails. These would otherwise run across the open decks.
        p=p.buffer(-.016,join_style='mitre').buffer(.016,join_style='mitre')
        roof(m['roof'],p,y)
        rim(p,y,m['railing'])
        for parcel in polys(p.buffer(-1.65)):
            planting=parcel.difference(parcel.buffer(-1.45))
            solid(m['concrete'],m['grass'],planting,y+.02,y+.52)
    plant(m,upper,deck,181.27,(-4.9,4.1),(15.9,33.4),False,units=4)
    # Inclined glazed parapet, stepped over the lower roof rather than a
    # flat box. Fins remain vertical until they meet the sloping coping.
    m['glass'].double_sided=True
    def line(q):
        u=(q[0]-q[1])/math.sqrt(2)
        return h-.071-6.52*np.clip((u+15.05)/32.45,0,1)
    for a,b in edges(upper):
        d=b-a;count=max(1,round(np.linalg.norm(d)/1.64))
        for i in range(count):
            p=a+d*i/count;q=a+d*(i+1)/count
            m['glass'].add_quad(xyz(p,deck),xyz(q,deck),xyz(q,line(q)),xyz(p,line(p)))
            beam(m['steel'],xyz(p,deck),xyz(p,line(p)),.077,.127)
        beam(m['steel'],xyz(a,line(a)),xyz(b,line(b)),.11,.142)
    return m


def jpmorgan(g,h,n):
    m=materials((.235,.33,.38),(.255,.31,.34))
    finish(m,'apron',(.109,.159,.189),'mat_glass_clear_structural')
    daylight(m,(.059,.095,.113))
    m['dark'].base_color=[.13,.16,.177,1.]
    solid(m['concrete'],m['roof'],g,-3,0)
    deck=h-3.95
    for k,(p,y,z) in enumerate(levels_for(g,n,deck)):
        for a,b in edges(p):glazed_edge(m,a,b,k,y,z,'chase')
    portal(m,grid(.6,27.62),grid(1,0),8.2,3.35,.19,2.4)
    plant(m,g,deck,h-1.36,(1.7,1.45),(14.4,35.1),units=5)
    # Slightly taller eastern equipment enclosure seen in 3DEP returns.
    c=grid(1.1,10.66)
    m['steel'].add_box(c[0],h-.696,c[1],11.,1.36,12.6,yaw=-math.pi/4)
    # Open crown grid: carry the vertical spines past the screen and expose
    # daylight through the crossed top rails. No glazed false storey.
    for a,b in edges(g):
        count=max(1,round(np.linalg.norm(b-a)/4.68))
        normal=np.array([a[1]-b[1],b[0]-a[0]])/np.linalg.norm(b-a)
        for j in range(count*3+1):
            p=a+(b-a)*j/(count*3)+normal*.25
            beam(m['dark'],xyz(p,deck),xyz(p,h if j%3==0 else h-.43),
                 .154 if j%3==0 else .067,.34 if j%3==0 else .084)
        for drop in (.5,1.4,2.05,2.81,3.68):
            band(m['steel'],a+normal*.29,b+normal*.29,h-drop,.122,.415)
    return m


def mission535(g,h,n):
    m=materials((.285,.50,.759),(.49,.62,.742))
    finish(m,'apron',(.255,.443,.686),'mat_glass_clear_structural')
    daylight(m,(.097,.202,.396))
    solid(m['concrete'],m['roof'],g,-3,0)
    deck=h-4.4
    # The HOK tower tapers only at the four corners. Fitted corner cuts widen
    # toward the top. Keep each of the eight bands ruled and continuous.
    def outline(f):
        cut=1.05+5.34*f
        return [grid(u,v) for u,v in [(-13.67,-22.62+cut),(-13.67,22.35-cut),
            (-13.67+cut,22.35),(13.53-cut,22.35),(13.53,22.35-cut),
            (13.53,-22.62+cut),(13.53-cut,-22.62),(-13.67+cut,-22.62)]]
    m['glass'].double_sided=True
    root=outline(0)
    ring=outline(1)
    # OSM service projection along the lower alley remains at street level.
    base=g.difference(Polygon(root))
    for small in polys(base):
        if small.area>1.:solid(m['dark'],m['roof'],small,0,4.25)
    for j in range(8):
        jj=(j+1)%8
        lo,hi=root[j],ring[j]
        edge=root[jj]-lo
        tangent=edge/np.linalg.norm(edge)
        normal=np.array([-tangent[1],tangent[0]])
        count=max(5,round(np.linalg.norm(edge+ring[jj]-hi)/3.01))
        def cutline(y,k):
            a=lo+(hi-lo)*(y/deck)
            b=root[jj]+(ring[jj]-root[jj])*(y/deck)
            return a+(b-a)*(k/count)
        for k in range(n):
            bottom=deck*k/n;top=deck*(k+1)/n;split=bottom+.63
            for i in range(count):
                # The casing follows the actual seam for the full height,
                # including at the taper where the pane is trapezoidal.
                def panel(mesh,y,z):
                    p,q=cutline(y,i),cutline(y,i+1)
                    r,s=cutline(z,i+1),cutline(z,i)
                    mesh.add_quad(xyz(p,y),xyz(q,y),xyz(r,z),xyz(s,z))
                panel(m['apron'],bottom,split)
                panel(m['glass'],split,top)
                p=cutline(bottom,i);q=cutline(top,i)
                back=[tangent*(-.019),tangent*(-.019)+normal*.061,
                      tangent*.019+normal*.061,tangent*.019]
                for a,b in zip(back,back[1:]):
                    m['steel'].add_quad(xyz(p+a,bottom),xyz(p+b,bottom),xyz(q+b,top),xyz(q+a,top))
                u,v=cutline(split,i),cutline(split,i+1)
                occupied(m,u,v,split+.12,i*11+j*5+k*3)
                stringer(m['dark'],u,v,split,.043,.0,.046)
            stringer(m['steel'],cutline(bottom,0),cutline(bottom,count),bottom,.047,0.,.067)
        # Raised side wings descend into a recessed glazed centre panel.
        def lip(index):
            if not j%2:return h-.065 if j in (0,4) else h-1.79
            f=index/count
            return h-.065-1.725*(1-f if j in (3,7) else f)
        for i in range(count):
            p=cutline(deck,i);q=cutline(deck,i+1)
            m['glass'].add_quad(xyz(p,deck),xyz(q,deck),xyz(q,lip(i+1)),xyz(p,lip(i)))
            beam(m['dark'],xyz(p,deck),xyz(p,lip(i)),.05,.07)
            beam(m['steel'],xyz(p,lip(i)),xyz(q,lip(i+1)),.10,.13)
    plant(m,Polygon(ring),deck,h-2.15,(-3.1,1.1),(7.8,22.8),False,units=3)
    portal(m,grid(.0,-22.62),grid(-1,0),6.8,3.25,.10,1.43)
    return m


def shingle(m,a,b,y,z,level,reverse):
    """Heintges' floor-height offset units, partial transom and edge cap."""
    d=b-a; length=np.linalg.norm(d)
    if length<.52:
        wall(m['steel'],a,b,y,z)
        return
    t=d/length
    normal=np.array([-t[1],t[0]])
    count=max(1,round(length/1.55))
    for i in range(count):
        p=a+d*i/count
        q=p+d/count
        # The outer blade overlaps the next glass unit. Changing the sign of
        # the offset flips the slope while keeping the outward face normal.
        u=p+normal*(.074 if reverse else -.078)
        v=q+normal*(-.078 if reverse else .074)
        if reverse:u-=t*.034
        else:v+=t*.034
        wall(m['glass'],u,v,y+.61,z)
        wall(m['apron'],u,v,y,y+.61)
        r=u if reverse else v
        # The returns are narrower on the exposed side of the cap.
        ab=[r-normal*.159-t*.038,r+t*-.023+normal*.018,
            r+t*.023+normal*.018,r-normal*.159+t*.038]
        for start,end in zip(ab,ab[1:]):wall(m['steel'],start,end,y,z)
        stringer(m['dark'],u+.045*(v-u),v-.045*(v-u),y+.565,.049,0.,.038)
        occupied(m,u,v,y+.82,level*9+i*7+int(a[0]))
    band(m['dark'],a,b,y+.035,.071,.201)
    tray(m['steel'],b-t*.045,b+t*.045,y,z,-.081,.098)


def second222(g,h,n):
    m=materials((.206,.339,.448),(.473,.535,.58))
    finish(m,'apron',(.19,.306,.413),'mat_glass_clear_structural')
    daylight(m,(.058,.115,.178))
    mid=clip_uv(g,-17.8,-24.2,23.,24.2)
    upper=clip_uv(g,-18.1,-24.2,17.,12.3)
    solid(m['concrete'],m['roof'],g,-3.,.0)
    deck=h-3.55
    step=deck/n
    for k in range(n):
        tier=0 if k<9 else 1 if k<16 else 2
        p=[g,mid,upper][tier]
        for a,b in edges(p):shingle(m,a,b,k*step,(k+1)*step,k,tier==1)
        if k in (9,16):
            prev=[g,mid][tier-1]
            y=k*step
            exposed=prev.difference(p)
            roof(m['concrete'],exposed,y)
            down(m['dark'],p.difference(prev),y)
            for a,b in edges(exposed):
                if np.linalg.norm(b-a)<.8:continue
                band(m['steel'],a,b,y+.168,.35,.137)
                if tier==2 and p.distance(sh.Point((a+b)/2))>.10:
                    wall(m['railing'],a,b,y+.24,y+1.04)
                    band(m['steel'],a,b,y+1.09,.076,.14)
    plant(m,upper,deck,h,(1.45,-8.12),(15.6,19.6))
    portal(m,grid(22.3,-11.5),grid(0,-1),6.4,3.16,.18,1.32)
    return m


def fremont199(g,h,n):
    m=materials((.19,.316,.44),(.79,.806,.816),(.96,.949,.895))
    finish(m,'louvers',(.44,.609,.584))
    daylight(m,(.072,.128,.178))
    def form(k,y):
        if y<33:return g
        if y<79:return clip_uv(g,-19,-18.5,19,31)
        if y<96:return clip_uv(g,-16.4,-5.3,19,31)
        return clip_uv(g,-16.4,2.2,19,25.)
    levels=levels_for(g,n,h-4.92,form)
    solid(m['concrete'],m['roof'],g,-3,0)
    prev=None
    for k,(p,y,z) in enumerate(levels):
        if prev is not None and prev.area>p.area+.5:
            roof(m['roof'],prev.difference(p),y)
            for a,b in edges(prev):
                if p.distance(sh.Point((a+b)/2))>.08:
                    band(m['stone'],a,b,y+.18,.382,.28)
        # Thicker stone headers at alternate levels pair the dark lites.
        trim=.68 if (k%2==0 or k<2) else .19
        facade(m,p,y,z,bay_width=2.82,pier=.706,spandrel=trim,lobby=k==0,light=k%4==0)
        for a,b in edges(p):
            d=b-a; length=np.linalg.norm(d)
            if length<1.1:continue
            count=max(1,round(length/2.82))
            t=d/length
            recess=.57 if k==0 else .42
            low=y+trim*.58;hi=z-trim*.42
            w=min(.706,length/count*.6)
            for i in range(count):
                c=a+d*i/count+t*w*.5
                e=a+d*(i+1)/count-t*w*.5
                if np.linalg.norm(e-c)<.3:continue
                # Recessed double transoms and shadow line within stone returns.
                stringer(m['steel'],c,e,low+.58,.061,-recess,-recess+.106)
                stringer(m['dark'],c,e,hi-.08,.068,-recess,-recess+.07)
                if k%2==0 and i%2==0:
                    stringer(m['stone'],c,e,low,.093,-recess,.075)
            if k%2==0:
                wall(m['steel'],a,b,y+.124,y+.163,.008)
        prev=p
    shape=levels[-1][0]
    deck=levels[-1][2]
    plant(m,shape,deck,h,(.1,13.6),(10.5,14.8),False,units=3)
    # Repeated green-grey, louvred stacks set behind stepped stone uprights.
    for j in range(5):
        cu=-12.45+j*6.23
        top=h-1.42 if j in (0,4) else h-.48
        a,b=grid(cu-1.88,24.43),grid(cu+1.88,24.43)
        band(m['dark'],a,b,(deck+top)/2,top-deck,.7)
        for y in np.arange(deck+.07,top-.06,.257):
            band(m['louvers'],a+grid(0,.44),b+grid(0,.44),y,.133,.339)
        for off in (-2.29,2.29):
            c=grid(cu+off,24.96)
            beam(m['stone'],xyz(c,deck-.24),xyz(c,top-.29),.782,.835)
    portal(m,grid(0,29.9),grid(1,0),6.2,3.12,.19,1.6)
    return m


def second101(g,h,n,enu,records):
    m=materials((.36,.60,.62),(.76,.80,.80),(.82,.79,.72))
    # The real tower complex is split into four OSM polygons. The 99m tag
    # on the street pavilion is incorrect: lidar shows its roof at ~20.3m.
    aux={j:local_geom(records[j][1],enu,.11) for j in ATTACH}
    forms=[(g,h,n),(aux[80296709],99.1,24),(aux[80296716],99.1,24),(aux[80296724],20.3,4)]
    for i,(part,top,count) in enumerate(forms):
        style=dict(bay=2.75,pier=.75,spandrel=.66,masonry=True) if i in (0,2) else dict(bay=2.10,pier=.16,spandrel=.20,depth=.13)
        tiered(m,levels_for(part,count,top-.95),top,style)
        if i==0:
            for a,b in edges(part):
                if np.linalg.norm(b-a)<2:continue
                count2=max(2,round(np.linalg.norm(b-a)/2))
                for k in range(count2):
                    p=a+(b-a)*k/count2
                    beam(m['steel'],xyz(p,h-4),xyz(p,h),.16,.16)
    return m

def beale50(g,h,n):
    m=materials((.354,.331,.309),(.655,.496,.326),(.68,.59,.46))
    finish(m,'apron',(.249,.197,.156),'mat_glass_clear_structural')
    finish(m,'steel',(.843,.823,.79),'mat_metal_champagne_bronze')
    finish(m,'dark',(.42,.362,.334),'mat_metal_champagne_bronze')
    daylight(m,(.122,.096,.069))
    # The 3DEP roof plateau is about 91 m, well below the architectural
    # height of the broad inset service enclosure.
    deck=91.12
    solid(m['concrete'],m['roof'],g,-3,0)
    for k,(p,y,z) in enumerate(levels_for(g,n,deck)):
        for a,b in edges(p):
            glazed_edge(m,a,b,k,y,z,'bronze')
    for a,b in edges(g):
        stringer(m['steel'],a,b,deck-.43,.4,-.22,.19)
    portal(m,grid(19.62,-1.9),grid(0,-1),9.2,3.29,.20,2.5)
    plant(m,g,deck,h,(-.7,.92),(21.3,54.45),units=6)
    for sign in (-1,1):
        a=grid(-.7+sign*10.85,-26.35); b=grid(-.7+sign*10.85,28.2)
        for i in range(18):
            c=a+(b-a)*i/17
            beam(m['steel'],xyz(c,deck),xyz(c,h-.125),.243,.251)
        for z in (deck+.47,deck+4.51,deck+8.48):
            band(m['steel'],a,b,z,.215,.256)
    return m


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refined-only',action='store_true',help='Only the six revised towers, leaving Millennium and 101 Second intact')
    args=parser.parse_args()
    records=main_shapes()
    parts=json.loads((BASE/'osm/building-parts.geojson').read_text())['features']
    for oid,(slug,h,n) in BUILDINGS.items():
        if args.refined_only and oid not in REFINED:continue
        rec,geo=records[oid];enu=LocalENU(rec['x'],rec['y']);g=local_geom(geo,enu,.10)
        if oid==72963089:m=tall_millennium(g,h,n)
        elif oid==611390934:m=park_tower(g,h,n,enu,parts)
        elif oid==79377216:m=jpmorgan(g,h,n)
        elif oid==127460048:m=mission535(g,h,n)
        elif oid==80296717:m=second222(g,h,n)
        elif oid==192883913:m=fremont199(g,h,n)
        elif oid==80296740:m=second101(g,h,n,enu,records)
        elif oid==256065251:m=beale50(g,h,n)
        stats=write_glb(REGION/'landmarks'/f'{slug}.glb',list(m.values()),slug)
        print(slug,stats,flush=True)
        if oid in REFINED:
            assert 25000<=stats['triangles']<=160000 and stats['primitives']<=16 and stats['bytes']<8*1024**2

if __name__=='__main__':main()
