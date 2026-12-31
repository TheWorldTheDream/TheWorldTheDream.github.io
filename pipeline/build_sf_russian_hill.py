#!/usr/bin/env python3
"""Royal Towers and The Cloisters on the steep Green Street block.

Run after prepare_san_francisco_extensions.py --slug russian-hill and
prepare_san_francisco_raster.py --district russian-hill --lidar-support.
The common builder reads the actual block and preserves whole OSM footprints.
"""
import math
import numpy as np
from build_sf_golden_gate_south import arch_opening, edge, facade_quad, face_box, pt
from build_sf_market_van_ness import anchor, compile_district, faces, rectangle, view, RAW, load

CREST = 'https://commons.wikimedia.org/wiki/File:View_of_the_San_Francisco_Bay_from_the_Russian_Hill-Vallejo_Street_Crest_District.jpg'
REVIEW = 'https://www.sanfranciscocondomarket.com/building/royal-towers'
PLAN = 'https://commissions.sfplanning.org/cpcpackets/2015-007396CUA.pdf'
HISTORY = 'https://www.usmodernist.org/AF/AF-1964-04.pdf#page=166'
FACADE = 'https://www.ballast.com/media-articles/RD_Russian_Hill.pdf#page=1'
GROUND = 'https://www.compass.com/homedetails/899-Green-St-San-Francisco-CA-94133/1PZLIQ_pid/'
STREET = 'https://commons.wikimedia.org/wiki/File:Russian_Hill_from_Nob_Hill,_San_Francisco,_California,_US.jpg'
SLOPE = 'https://commons.wikimedia.org/wiki/File:San_Francisco_street.jpg'
PHOTOS = {
    'hill-residential':dict(title='File:Russian Hill from Nob Hill, San Francisco, California, US.jpg',
        artistHtml='Clyde Charles Brown',author='Clyde Charles Brown',date='2024-12-06',
        license='CC BY-SA 4.0',licenseUrl='https://creativecommons.org/licenses/by-sa/4.0/',
        source=STREET,descriptionUrl=STREET,viewpoint='From the street looking north, toward Royal Towers',
        cameraHeightAGLM=None,heightEvidence='No measured camera height above the street.',
        observation='Neighbourhood reference. Narrow pale painted houses step down the steep slope. Trim surrounds individual lights and projects beyond the low-slope roofs. Their tones include muted tan, slate, pale ochre and cream.'),
    'hill-bays':dict(title='File:San Francisco street.jpg',artistHtml='Alex Sirac',author='Alex Sirac',
        license='CC BY 4.0',licenseUrl='https://creativecommons.org/licenses/by/4.0/',
        source=SLOPE,descriptionUrl=SLOPE,viewpoint='Looking downhill toward the waterfront',
        cameraHeightAGLM=None,heightEvidence='No measured camera height above the street.',
        observation='A nearby streetscape shows painted wood surrounds and a mix of flat and projecting upper-storey windows above an exposed lower level. Individual house identification is unconfirmed.'),
    'royal':dict(title='File:View of the San Francisco Bay from the Russian Hill-Vallejo Street Crest District.jpg',
        artistHtml='Ronnie Macdonald',author='Ronnie Macdonald',date='2009-09-18',
        license='CC BY 2.0',licenseUrl='https://creativecommons.org/licenses/by/2.0/',
        source=CREST,descriptionUrl=CREST,viewpoint='Oblique from higher terrain west of the tower',
        cameraHeightAGLM=None,heightEvidence='The image description identifies the subject. The listed geotag is far from the named viewpoint. Flight and camera height are unconfirmed.',
        observation='Alternating pale structural columns and dark mullioned window walls define two offset wings. Narrow projecting window ledges, blue-grey infill strips and tall white service walls interrupt the glazing.')
}
VIEWS = {
    'royal':[view(REVIEW,'Condo Market SF building gallery','Elevated oblique from the southwest',
        'The roof is set back behind the glazed elevations, with the white vertical fins continuing to parapet height. The main lobby has a flat entrance canopy and an adjacent long vaulted translucent roof.')],
    'green':[view(FACADE,'Compass, Getty / The Real Deal, reproduced by Ballast Investments',
        'Elevated oblique toward the corner of Green and Taylor',
        'The cream façade steps down the hill. The photograph shows small divided lights grouped in threes, a deeply bracketed cornice, an arched stone door with pinnacles and two adjacent arch openings. Steel fire escapes are attached to both visible façades.'),
        view(REVIEW,'Condo Market SF building gallery','High view toward Royal Towers',
        'Immediately west of the shared tower podium, the pale block presents a flat roof with individual vents, a raised service enclosure and divided window groups on its uphill wall.')]
}
VIEWS['green'][0].update(date='2022-10-25 (article publication, exposure date unknown)')
BUILDINGS={
 '257026417':('royal-towers','皇家公寓大厦','Royal Towers Apartments','royal',
    'Barbachano, Ivanitsky & Associates',24,100.6,
    'Twin offset glazed wings of one residential high-rise joined at a narrow vertical core above a hillside parking podium.',
    'The Planning Commission file includes a floor-by-floor description with a 24th-floor penthouse. Another passage counts 27 stories, while the OSM outline counts 30 including lower levels. A 100.6 m architectural height is retained. The 162 m NAVD88 roof cluster and lower east corner control vertical placement. Isolated higher lidar returns are not taken as a measured roof.',
    'Sparse warm window groups and entrance fixtures. The roof has no verified colour-changing light strip.',
    (239,138,20)),
 '257026413':('the-cloisters','格林街899号公寓','The Cloisters, 899 Green Street','green',
    'Original architect unverified',5,16.,
    'Low-rise apartment house with tall street-level arches, framed bay, projecting cornice and external steel escape stairs. Concealed structural framing is unverified.',
    'The published five stories and OSM height of 16 m are consistent with the dominant 88–89 m NAVD88 roof cluster above the median perimeter. Lower exposed courses on the east reflect the street grade.',
    'Warm small groups of window lights and light at the arched door. Exact historic fixture positions are inferred.',
    (88,196,13)),
}


def base(g,center,perimeter):
    # Use the mapped southeast corner on the lower side of the garage.
    # The western entrance sits some 14 m higher than the visible eastern foot.
    return round(float(perimeter[12]),3),(
        'Southeast corner of the downhill parking podium on USGS terrain. The uphill entry is carried above it. '
        'The interpolated centre of the broad lot is not the architectural base.')


def royal(t):
    # The 7-storey hillside substructure is exposed to the east and north.
    wing=t.parts[940057617]
    terrace=rectangle(41.95,42.2,-9,(1.77,-5.10))
    for i,F in enumerate(faces(terrace)):
        a,u,n,L=F
        if i in (2,3):
            t.bays(F,-6.75,16.7,7,5.8,'office',7,i)
            for k in range(7):
                y=-6.7+3.35*k
                face_box(t.stone,a,u,n,L/2,y+.47,L,.84,.81,-.08)
        else:
            t.bays(F,.32,16.7,5,6.,'stone',7,i)
        face_box(t.stone,a,u,n,L/2,16.65,L,.68,.76,0)
        face_box(t.dark,a,u,n,L/2,17.58,L,.067,.074,-.04)
        for pos in np.linspace(.1,L-.1,29):
            face_box(t.sill,a,u,n,pos,17.19,.061,1.12,.082,-.04)
    t.cap(terrace,16.7,t.plaza)
    t.plinth(t.parts[940057620],.29,15.82,t.plaza)
    # The long glazed canopy follows the real 2-storey southern return.
    annex=t.parts[940057619]
    t.glass_loop(annex,.35,16.6,4,2.6,'glass')
    a,u,n,L=max(faces(annex),key=lambda F:F[-1])
    centre=np.mean(annex,axis=0)
    for k in range(13):
        theta=math.pi*k/12
        p=centre+n*4.7*math.cos(theta)
        h=16.8+2.05*math.sin(theta)
        face_box(t.sill,p-u*L/2,u,n,L/2,h,L,.1,.15,0)
        if k==12:break
        theta2=math.pi*(k+1)/12
        q=centre+n*4.7*math.cos(theta2)
        h2=16.8+2.05*math.sin(theta2)
        for ds in np.linspace(-L/2,L/2,12):
            b=p+u*ds; c=q+u*ds
            t.sill.add_tube(pt(b[0],h,b[1]),pt(c[0],h2,c[1]),.069,6)
        pane=[pt(loc[0],v,loc[1]) for loc,v in
              [(p-u*L/2,h),(p+u*L/2,h),(q+u*L/2,h2),(q-u*L/2,h2)]]
        if np.cross(pane[1]-pane[0],pane[2]-pane[0])[1]<0:pane.reverse()
        t.glass.add_quad(*pane)
    for i,F in enumerate(faces(wing)):
        a,u,n,L=F
        if L<5:
            facade_quad(t.offwhite,a,u,n,0,L,16.62,100.6)
            face_box(t.sill,a,u,n,L/2,100.45,L,.3,.43)
            continue
        # Paired glazed bays separated by narrow balcony and white blades.
        t.bays(F,16.7,97.46,24,5.5,'glass',seed=i)
        joints=max(1,round(L/6.8))
        for j in range(joints+1):
            x=j*L/joints
            face_box(t.offwhite,a,u,n,x,57.27,.43,81.14,.66,.04)
            if j==0:
                face_box(t.stone,a,u,n,x,58.65,.98,83.9,.99,.17)
        for j in range(24):
            y=16.7+j*(80.76/24)
            face_box(t.concrete,a,u,n,L/2,y+.095,L,.19,.77,.04)
            if i%2==0:
                face_box(t.dark,a,u,n,L/2,y+1.13,L,.052,.065,.48)
                for x in np.linspace(.16,L-.16,round(L/1.39)+1):
                    face_box(t.sill,a,u,n,x,y+.61,.043,1.08,.074,.47)
        face_box(t.concrete,a,u,n,L/2,97.64,L,.36,.65,.05)
    t.cap(wing,97.46)
    for x,z in [(-8.3,-14.1),(3.7,2.7)]:
        t.plinth(rectangle(13.4,9.6,-9,(x,z)),97.46,98.62,t.sill)
        t.plant((x,z),98.62,2,3)
    t.plinth(rectangle(7.4,5.7,-9,(-1,-6.1)),97.46,100.5,t.concrete)
    F=max((f for f in faces(wing) if f[2][0]<-.8),key=lambda q:q[3])
    a,u,n,L=F
    face_box(t.stone,a,u,n,L*.5,20.46,9.7,.52,3.68,1.7)
    for dx in np.arange(-3.,3.1,1.2):
        face_box(t.lamp,a,u,n,L*.5+dx,20.18,.084,.05,2.73,1.7)


def facade_window(t,F,x,y,w,h):
    a,u,n,L=F
    face_box(t.stone,a,u,n,x,y,w+.29,h+.27,.33,.02)
    facade_quad(t.glass if int(6*x+y)%9 else t.lit,a,u,n,x-w*.5,x+w*.5,y-h*.5,y+h*.5,.20)
    for dx in np.linspace(-w/2,w/2,7):
        face_box(t.offwhite,a,u,n,x+dx,y,.054 if abs(dx)<w/2-.01 else .13,h+.04,.14,.267)
    for dy in np.linspace(-h/2,h/2,5):
        face_box(t.offwhite,a,u,n,x,y+dy,w+.07,.052,.14,.267)
    face_box(t.stone,a,u,n,x,y-h/2-.095,w+.34,.19,.54,.26)
    for dx in [-1,1]:
        face_box(t.stone,a,u,n,x+dx*(w/2+.175),y,.175,h+.38,.44,.185)


def escape(t,F,x,bottom,step,width,stories):
    a,u,n,L=F
    for j in range(stories):
        y=bottom+j*step
        for dx in np.linspace(-1.,1.,13):
            face_box(t.dark,a,u,n,x+dx*width/2,y+.55,.035,1.04,.044,1.24)
        for h in [0,.51,1.10]:
            face_box(t.dark,a,u,n,x,y+h,width,.065,.074,1.24)
        for dx in np.linspace(-.5,.5,17):
            face_box(t.dark,a,u,n,x+dx*width,y,.073,.081,1.05,.72)
        for side in [-1,1]:
            p=a+u*(x+side*(width*.5-.08))+n*.99
            q=a+u*(x+side*(width*.5-.08))+n*.34
            t.dark.add_tube(pt(p[0],y,p[1]),pt(q[0],y-.84,q[1]),.038,5)
        if j==stories-1:continue
        for side in [-1,1]:
            p=a+u*(x+.37*side)+n*.87
            t.dark.add_tube(pt(p[0],y,p[1]),pt(p[0],y+step,p[1]),.024,5)
        for k in range(10):
            face_box(t.dark,a,u,n,x,y+.32*k,.82,.045,.054,.87)


def cloisters(t):
    # Full four-sided shell, including the mapped setbacks along Taylor Street.
    r=t.ring
    t.plinth(r,.42,15.33,t.stone)
    for i,F in enumerate(faces(r)):
        a,u,n,L=F
        for h,d,thickness in [(14.42,.18,.19),(14.82,.29,.18),(15.04,.37,.16),(15.56,.54,.27),(15.88,.67,.24)]:
            face_box(t.stone,a,u,n,L/2,h,L+.05,thickness,d,d*.22)
        for d in np.arange(.17,L,.36):
            face_box(t.stone,a,u,n,d,14.76,.14,.29,.35,.27)
            face_box(t.stone,a,u,n,d,15.28,.14,.34,.39,.33)
        if L<2.2:continue
        if i==17:
            # North elevation: tripartite groups and recessed arched foyer.
            for j in range(4):
                for col in range(10):
                    x=L*(col+.5)/10
                    facade_window(t,F,x,2.91+3.23*j,2.5,2.02)
            for h in [1.47,7.93]:
                face_box(t.stone,a,u,n,L/2,h,L,.13,.27,.19)
            for col in range(10):
                x=L*(col+.5)/10
                ground=t.alt(a+u*x)
                if col in (5,6,8):
                    p=a+n*.95
                    arch_opening(t.stone,t.offwhite,t.tint,p,u,n,x-1.19,x+1.19,
                                 ground-.09,-.24,1.52,.48)
                    # Recessed door and glazed transom, inside the masonry reveal.
                    facade_quad(t.tint,a,u,n,x-1.16,x+1.16,ground,-.24,.49)
                    for h in [ground+.13,min(ground+2.53,-.36),-.29]:
                        face_box(t.bronze,a,u,n,x,h,2.31,.09,.13,.57)
                    for dx in [-1.12,0,1.12]:
                        face_box(t.bronze,a,u,n,x+dx,(ground-.24)/2,.074,-.24-ground,.13,.57)
                    for sign in [-1,1]:
                        face_box(t.sill,a,u,n,x+.14*sign,ground+1.16,.038,.54,.08,.675)
                    for sign in (-1,1):
                        face_box(t.stone,a,u,n,x+sign*1.29,(ground+1.)/2,.28,1.-ground,.55,.82)
                        if col==8:
                            xyz=a+u*(x+sign*1.29)+n*.8
                            t.stone.add_cylinder(xyz[0],1.,xyz[1],.16,.03,.62,10)
                            face_box(t.lamp,a,u,n,x+sign*.94,-.98,.085,.42,.12,1.10)
                    if col==8:
                        for j in range(5):
                            face_box(t.plaza,a,u,n,x,ground+.06*(5-j),2.56,.16,.31,1.12+.26*j)
                else:
                    facade_window(t,F,x,-.47,2.36,1.78)
                    if ground < -4.9:facade_window(t,F,x,-3.48,1.82,1.38)
            escape(t,F,L*.49,1.72,3.23,5.35,4)
            for x in [L*.28,L*.73]:
                t.tree(a+u*x+1.88*n)
        elif i in (9,13,14):
            cols=max(2,round(L/4.1))
            for j in range(3):
                for k in range(cols):
                    facade_window(t,F,(k+.5)*L/cols,6.14+j*3.23,2.38,2.08)
        elif i in (0,2,4,6,11,16,18):
            cols=2 if L>=5 else 1
            for j in range(4):
                for k in range(cols):
                    facade_window(t,F,(k+.5)*L/cols,2.91+j*3.23,min(2.35,L/cols-.6),2.05)
    # West escape spans the stepped edge of the corner bay.
    west=tuple(edge(r[18],r[7]))
    if west[2][0]>.1:west=edge(r[7],r[18])
    escape(t,west,west[-1]*.51,1.69,3.23,7.8,4)
    t.plinth(rectangle(5.2,4.7,-9,(.5,-.08)),15.33,17.35,t.concrete)
    for x in [-16,-7,8,15]:
        t.sill.add_cylinder(x,15.3,-x*.16,.35,.35,1.04,12)
        t.dark.add_cylinder(x,16.29,-x*.16,.45,.42,.18,12)


def hill_context(features):
    """Use local residential construction and documented heights for the background."""
    primary=load(RAW/'russian-hill/osm/height-overrides.json')['overrides']
    result={}
    for f in features.values():
        p=f['properties']
        uid=str(p['osm_id']).split('/')[-1]
        if uid in BUILDINGS:continue
        street=p.get('addr:street','')
        lat=p['centroidLat']
        if street=='Mason Street':
            direction=81
            colour=(.61,.66,.67)
        elif street=='Vallejo Street' or lat<37.7985:
            direction=171
            colour=(.72,.64,.51)
        elif lat>37.799:
            direction=171
            colour=(.79,.76,.68)
        else:
            direction=351
            colour=(.66,.72,.70)
        h=float(p.get('height') or primary.get(uid,{}).get('heightM') or 12)
        result[uid]=dict(reference='hill-residential',profile='sf-victorian',detail='mid',
            archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_warm',
            roofShape='flat',roofColor=[.42,.41,.39],facadeColor=colour,trimColor=[.86,.84,.78],
            frontHeadingDeg=direction,windowSpacingM=2.94,bayCount=0,frontDoor=h>3,
            confidence='Paint, exposed foundations and window framing follow the two neighbourhood views. Exact rear colours and openings are estimates. No unevidenced projecting bay was added.')
    return result


def cameras(g):
    return dict(overview=dict(name='沿格林街望向皇家公寓大厦',lon=-122.41145,lat=37.80012,
                              altM=201.,headingDeg=222,pitchDeg=-22,distanceM=232),
                drone=anchor(g,'沿俄国山北坡向西飞行',(-122.41248,37.79912),65,248,-6,(-122.41339,37.79905)),
                drive=anchor(g,'沿格林街向东下坡',(-122.41358,37.798944),.31,81,-8,(-122.41254,37.799073)),
                walk=anchor(g,'格林街南侧人行道',(-122.41361,37.798895),.27,81,-7,(-122.41323,37.798942)))


if __name__=='__main__':
    compile_district('russian-hill','旧金山市 · 俄国山格林街','San Francisco · Russian Hill at Green Street',
        '沿陡峭的格林街，皇家公寓大厦的双翼玻璃塔楼立在多层停车平台上。西侧是格林街899号的拱廊与浅色装饰檐口。',
        BUILDINGS,PHOTOS,VIEWS,dict(royal=royal,green=cloisters),cameras,
        extra_refs=dict(royal=[PLAN,HISTORY],green=[GROUND]),bases=dict(royal=base),cloud_name='russian-hill-L6',
        context=hill_context)
