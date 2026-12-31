#!/usr/bin/env python3
"""Xuhui West Bund, three photo-audited cultural landmarks in ENU Y-up metres.

Plan axes and relative positions are derived from the 2026-12-30 OSM extract.
No photo pixels are used. See the corresponding building/ dossiers for the
documented dimensions, appearance evidence and approximations.
"""
from math import cos, sin, pi, sqrt
from pathlib import Path
import numpy as np
from gltf_util import MeshBuilder, write_glb

OUT = Path(__file__).resolve().parent.parent / 'asia/china/shanghai/shanghai/xuhui/landmarks'


def material(name, color=None, **kw):
    return MeshBuilder(name, **({'base_color': (*color, 1)} if color else {}), **kw)


class Scene:
    def __init__(self):
        self.conc = material('mat_concrete_architectural', (.89, .88, .84))
        self.stone = material('mat_stone_granite_plaza', (.83, .85, .86))
        self.silver = material('mat_metal_anodized_silver', (.72, .76, .77))
        self.dark = material('west_bund_anodized_dark', (.19, .23, .24), metallic=.6, roughness=.44)
        self.glass = material('mat_glass_clear_structural', (.61, .70, .75))
        self.opal = material('west_bund_opaline_glass', (.78, .83, .78), metallic=.16, roughness=.30, emissive=(.044,.032,.022))
        self.white = material('west_bund_painted_steel', (.91, .92, .87), metallic=.28, roughness=.5)
        self.foliage = material('mat_foliage_canopy_lush', (.76, .87, .66))
        self.lawn = material('west_bund_lawn', (.19, .31, .12), roughness=.92, metallic=0)
        self.led = material('mat_led_accent_secondary', (.88, .79, .53), emissive=(.81, .65, .32))
        self.led2 = material('mat_led_accent_primary', (.76, .86, .88), emissive=(.56, .68, .7))
        self.builders = list(vars(self).values())

    def write(self, name, yaw=0):
        a = yaw*pi/180
        mat = np.array([[cos(a), 0, -sin(a)], [0, 1, 0], [sin(a), 0, cos(a)]], dtype=np.float32)
        for b in self.builders:
            if yaw:
                b.positions = [p @ mat.T for p in b.positions]
                b.normals = [n @ mat.T for n in b.normals]
        return write_glb(OUT / (name + '.glb'), self.builders, scene_name=name)


def box(b, x1,x2,y1,y2,z1,z2):
    b.add_box((x1+x2)/2, (y1+y2)/2, (z1+z2)/2, x2-x1, y2-y1, z2-z1, cap_bottom=True)


def rail(b, x1,z1,x2,z2,y, height=1.1, interval=2.1):
    length=sqrt((x2-x1)**2+(z2-z1)**2)
    n=max(1,round(length/interval))
    b.add_tube((x1,y+height,z1),(x2,y+height,z2),.035,8)
    b.add_tube((x1,y+.14,z1),(x2,y+.14,z2),.024,8)
    for t in np.linspace(0,1,n+1):
        x=x1+(x2-x1)*t; z=z1+(z2-z1)*t
        b.add_cylinder(x,y,z,.032,.032,height,segments=8)


def rail_ring(b,x,z,r,y,n=64):
    pts=[(x+r*cos(a),z+r*sin(a)) for a in np.arange(n)*2*pi/n]
    for i,(px,pz) in enumerate(pts):
        qx,qz=pts[(i+1)%n]
        b.add_tube((px,y+1.14,pz),(qx,y+1.14,qz),.035,8)
        b.add_cylinder(px,y,pz,.032,.032,1.14,segments=8)


def facade(s, x1,x2,z1,z2, bottom,top, panel, north=True, south=True, east=True, west=True, bay=2.8,rise=2.0, depth=.2):
    """Inset facade infill and genuine perimeter frame for each facade panel."""
    for side, enabled in [('north',north),('south',south),('east',east),('west',west)]:
        if not enabled:continue
        along_x=side in ('north','south')
        start,end=(x1,x2) if along_x else (z1,z2)
        fixed={'north':z1,'south':z2,'east':x2,'west':x1}[side]
        sign=-1 if side in ('north','west') else 1
        def placed(b,a,bx,y1,y2,front,back):
            d1,d2=sorted([fixed+front*sign,fixed+back*sign])
            if along_x:box(b,a,bx,y1,y2,d1,d2)
            else:box(b,d1,d2,y1,y2,a,bx)
        xs=np.linspace(start,end,max(2,round((end-start)/bay)+1))
        ys=np.linspace(bottom,top,max(2,round((top-bottom)/rise)+1))
        for a,c in zip(xs,xs[1:]):
            for lo,hi in zip(ys,ys[1:]):
                placed(panel,a+.05,c-.05,lo+.05,hi-.05,-depth-.065,-depth)
        for a in xs:
            placed(s.silver,a-.044,a+.044,bottom,top,-depth-.035,.025)
        for y in ys:
            placed(s.silver,start,end,y-.035,y+.035,-depth-.025,.026)


def tree(s,x,z,y=0,scale=1):
    s.dark.add_cylinder(x,y,z,.17*scale,.10*scale,3.4*scale,segments=9)
    s.foliage.add_lathe(x,z,[(.12*scale,y+2.0*scale),(1.7*scale,y+3.3*scale),
                             (1.9*scale,y+4.6*scale),(1.15*scale,y+5.7*scale),(.12*scale,y+6.1*scale)],segments=18,flip_winding=False)
    box(s.stone,x-1.1*scale,x+1.1*scale,y-.12,y+.16,z-1.1*scale,z+1.1*scale)


def stripe(s,b, x1,z1,x2,z2,y,width=.09):
    b.add_tube((x1,y,z1),(x2,y,z2),width,segments=8)


def long_museum():
    s=Scene()
    # Photo-verified coal-hopper bridge sits between the wings, aligned with the
    # OSM cross-site longitudinal axis. Keep the underpass genuinely open.
    box(s.stone,-43,41,-2.6,0,-43,43)
    box(s.stone,-55,-43,-2.6,0,10.5,22)
    box(s.stone,41,55,-2.6,0,10.5,22)
    # Broad stepped volumes and repeated cantilevered half-vaults.
    # The umbrella profile is a quarter-elliptic curved soffit rising from a
    # vertical wall to a cantilevered level edge. The beam has real thickness.
    def umbrella(xlo,xhi,zbase,side,span,H):
        t=np.linspace(0,pi/2,42)
        profile=[(zbase,0),(zbase,H-4.5)]
        profile += [(zbase+side*span*(1-cos(a)),H-4.5+3.9*sin(a)) for a in t[1:]]
        profile += [(zbase+side*span,H),(zbase-.62*side,H),(zbase-.62*side,0)]
        # Profile is an outline of the concrete wall and curved roof. Select
        # outward winding by section sign, with triangulated end-caps via bands.
        if side<0:profile=profile[::-1]
        for (z0,y0),(z1,y1) in zip(profile,profile[1:]+profile[:1]):
            s.conc.add_quad((xlo,y0,z0),(xhi,y0,z0),(xhi,y1,z1),(xlo,y1,z1))
        # End surface is the bounded curved strip. Soffit and top are closed
        # by quads, rather than a fan extending across the re-entrant corner.
        steps=np.linspace(0,1,42)
        for u,v in zip(steps,steps[1:]):
            def at(k):
                return zbase+side*span*(1-cos(k*pi/2)), H-4.5+3.9*sin(k*pi/2)
            za,ya=at(u);zb,yb=at(v)
            s.conc.add_quad((xhi,ya,za),(xhi,yb,zb),(xhi,H,zb),(xhi,H,za)) if side<0 else s.conc.add_quad((xhi,ya,za),(xhi,H,za),(xhi,H,zb),(xhi,yb,zb))
            s.conc.add_quad((xlo,ya,za),(xlo,H,za),(xlo,H,zb),(xlo,yb,zb)) if side<0 else s.conc.add_quad((xlo,ya,za),(xlo,yb,zb),(xlo,H,zb),(xlo,H,za))
    # Cut-outs visible from western forecourt match two wings framing the old
    # coal bridge. Far half-vaults are staggered, creating varied silhouettes.
    for h,(a,b) in zip([12.8,12.8,10.2,12.8],[(-36,-18),(-18,-1),(-1,17),(17,36)]):
        box(s.conc,a+.015,b-.015,0,h,-42,-11)
        umbrella(a+.015,b-.015,-11,+1,20,h)
        box(s.conc,a+.015,b-.015,0,h,34,43)
        umbrella(a+.015,b-.015,34,-1,13,h)
    # Deep architectural screen over exterior gallery bays. The screen has
    # narrow perforated-looking vertical panels, individual folded battens,
    # and clear recessed window segments near entrances, with no checkerboard.
    for x,sign in [(-36,-1),(36,1)]:
        for zlo,zhi in [(-41,-12),(31,42)]:
            count=round((zhi-zlo)/.52)
            for j in range(count):
                z=zlo+(j+.5)*(zhi-zlo)/count
                box(s.dark,x-.13 if sign<0 else x+.01,x-.01 if sign<0 else x+.13,.35,12.14,z-.225,z+.225)
                for k in range(8):
                    y=.5+k*1.47
                    box(s.silver,x-.18 if sign<0 else x+.135,x-.13 if sign<0 else x+.185,y,y+.035,z-.225,z+.225)
                box(s.silver,x-.18 if sign<0 else x+.135,x-.13 if sign<0 else x+.185,.35,12.14,z-.24,z-.20)
    # Stone bridge supports, weathered hopper troughs, upper walkway.
    for x in np.linspace(-52,52,17):
        for z in [12,20]:
            box(s.conc,x-.68,x+.68,0,5.8,z-.65,z+.65)
            box(s.stone,x-.91,x+.91,0,.18,z-.83,z+.83)
            s.conc.add_tube((x,4.0,z),(x+2.2,6.5,16),.22,segments=8)
    box(s.conc,-55,55,6.5,8,11,21)
    # Repeated tapering former coal chute geometry below the upper deck.
    for x in np.linspace(-49,49,14):
        for z in [12,20]:
            a=[(x-2,6.52,z-2),(x+2,6.52,z-2),(x+2,6.52,z+2),(x-2,6.52,z+2)]
            b=[(x-.55,5,z-.55),(x+.55,5,z-.55),(x+.55,5,z+.55),(x-.55,5,z+.55)]
            for i in range(4):s.conc.add_quad(a[i],a[(i+1)%4],b[(i+1)%4],b[i])
        box(s.stone,x-.2,x+.2,8,8.65,11,21)
    rail(s.dark,-54,11,54,11,8)
    rail(s.dark,-54,21,54,21,8)
    # Visible gallery entrances and the footbridge under the vault gap.
    box(s.conc,-.8,.8,0,4.5,-10,12)
    box(s.conc,-14,-8,5.0,5.5,-11,34)
    rail(s.dark,-14,-11,-14,34,5.5)
    rail(s.dark,-8,-11,-8,34,5.5)
    for z in [-38,-25,35,40]:
        facade(s,-36,-30,z-2,z+2,.25,5,s.glass,north=False,south=False,east=False,depth=.15,bay=1.2)
        box(s.led,-36.2,-35.9,4.7,4.78,z-2,z+2)
    for x in range(-38,38,2):
        stripe(s,s.led,x,8.9,x+.8,8.9,9.6,.035)
        stripe(s,s.led2,x,29,x+.7,29,10,.025)
    # Rail traces in paving at entrance, and seating / planted trees.
    for z in [10.5,11.9,21.2,22.6]:
        box(s.dark,-55,-37,.014,.067,z-.045,z+.045)
    for z in [-36,-23,-6,36]:
        tree(s,-41,z)
    for x in np.arange(-50,51,3):
        s.dark.add_cylinder(x,0,24,.11,.09,.75,segments=12)
        s.led.add_cylinder(x,.64,24,.095,.095,.07,segments=12)
    return s.write('long-museum-west-bund',33)


def west_museum():
    s=Scene()
    # The three arms follow the OSM pinwheel perimeter and have 17 m height.
    box(s.stone,-48,42,-2.6,0,-66,49)
    for x1,x2,z1,z2,end in [(-9,21,-64,-6,'north'),(-46,-11,-17,28,'west'),(-10,35,15,46,'south')]:
        # Thin frosted glass panels separated by silver frames. Real large clear
        # window at each outward tip, in photo's darker blue/grey panel field.
        box(s.conc,x1+.25,x2-.25,.1,16.8,z1+.25,z2-.25)
        # Panel shell thin enough to preserve the 17 m high silhouette.
        facade(s,x1,x2,z1,z2,.12,16.92,s.opal,north=end!='north',south=end!='south',east=True,west=end!='west',bay=3.0,rise=1.72,depth=.16)
        # Each outward end has an inset blue window array, centered in the facade.
        facade(s,x1,x2,z1,z2,2.1,15.1,s.glass,north=end=='north',south=end=='south',east=False,west=end=='west',bay=2.65,rise=2.04,depth=.19)
        if end in ('north','south'):
            fixed=z1 if end=='north' else z2
            for y in [0,16.5]:box(s.conc,x1,x2,y,y+.5,fixed-.12,fixed+.12)
            for x in [x1,x2]:box(s.conc,x-.15,x+.15,0,17,fixed-.12,fixed+.12)
        else:
            for y in [0,16.5]:box(s.conc,x1-.12,x1+.12,y,y+.5,z1,z2)
            for z in [z1,z2]:box(s.conc,x1-.12,x1+.12,0,17,z-.15,z+.15)
        box(s.white,x1-.12,x2+.12,16.83,17,z1-.12,z2+.12)
        # Subtle linear roof drainage joints in the flat roof.
        for x in np.arange(x1+3,x2-1,5.5):
            box(s.silver,x-.027,x+.027,17.0,17.035,z1+.4,z2-.4)
    box(s.conc,-11,37,.04,11.2,-11,19)
    facade(s,-11,37,-11,19,.15,11.4,s.glass,north=False,south=False,bay=2,rise=2,depth=.22)
    box(s.white,-48,47,11.55,12.25,-10,17)
    for x in [-43,42]:
        s.conc.add_cylinder(x,0,3,1.55,.78,11.55,segments=36)
    # Wide exterior stairs and upper public esplanade.
    xlo,xhi,zlo,zhi=28,47,19,37
    for i in range(24):
        box(s.stone,xlo,xhi,i*.187,(i+1)*.187,zhi-(i+1)*.7,zhi-i*.7)
    box(s.conc,xlo,xhi,0,4.49,zlo-.8,zhi-24*.7)
    for x in [xlo+.2,(xlo+xhi)/2,xhi-.2]:
        s.silver.add_tube((x,.18,zhi),(x,5.54,zhi-24*.7),.05,segments=10)
        for i in range(0,24,4):s.silver.add_cylinder(x,(i+1)*.187,zhi-(i+.5)*.7,.035,.035,1.05,segments=10)
    # Gallery volumes glow indirectly via clerestory strip and atrium lighting,
    # derived from architect's opaline material description; decorative LEDs are
    # discreet generalized luminaires, not a measured night-light map.
    for x in range(-44,46,2):
        box(s.led2,x,x+1.15,11.46,11.54,1.0,1.12)
    for z in range(-59,-9,3):
        box(s.led,-8.6,-8.49,.52,.60,z,z+1.6)
    for z in range(17,45,3):
        box(s.led2,-9.7,-9.59,.52,.60,z,z+1.6)
    for x,z in [(-39,-23),(-31,-32),(-24,-38),(24,-54),(32,-43),(39,-38),(-34,40),(-23,44)]:
        tree(s,x,z,scale=.92)
    for z in [-20,-12,-4,4,12,20]:
        box(s.stone,43,45,.13,.58,z-1.1,z+1.1)
    return s.write('west-bund-museum',-7)


def tank_center():
    s=Scene()
    # Relative centers and radii: OSM five circular outlines, including an unnamed second tank;
    # placement checked against the photographed site plan.
    tanks=[(-61.5,-63,11.48,12.8),(-54.5,-19.5,11.47,13.0),(-11.4,-25.7,11.47,15.8),
           (49.5,-28,14.1,15.9),(57.7,21.1,14.1,16.0)]
    # Each cylinder has real welded panel courses, roof dome / surface and
    # recessed window or hatch treatment. No photo textures.
    def tank(x,z,r,H,k):
        bottom=0
        # Main outer white skin. Six slight horizontal seams at separate welded
        # courses. A full angular shell has the outlines of genuine openings.
        ycuts=np.linspace(bottom,H,9)
        N=128
        for i,(lo,hi) in enumerate(zip(ycuts,ycuts[1:])):
            for j in range(N):
                a,b=2*pi*j/N,2*pi*(j+1)/N
                # Tank 2 has visible characteristic small portholes/oblong
                # openings. Recess selected patches to a dark glass bay.
                recess=(k==1 and ((i in (3,5) and j in range(39,45)) or (i==5 and j in range(88,102))))
                rad=r-.23 if recess else r
                mesh=s.glass if recess else s.white
                mesh.add_quad((x+rad*cos(a),lo+.017,z+rad*sin(a)),(x+rad*cos(a),hi-.017,z+rad*sin(a)),(x+rad*cos(b),hi-.017,z+rad*sin(b)),(x+rad*cos(b),lo+.017,z+rad*sin(b)))
                if recess:
                    # Jambs connect the outer skin to the recessed glazing.
                    for theta in [a,b]:
                        if theta==a and (j-1 not in range(39,45) and j-1 not in range(88,102)) or theta==b and (j+1 not in range(39,45) and j+1 not in range(88,102)):
                            mesh=s.dark
                            mesh.add_quad((x+r*cos(theta),lo,z+r*sin(theta)),(x+r*cos(theta),hi,z+r*sin(theta)),(x+rad*cos(theta),hi,z+rad*sin(theta)),(x+rad*cos(theta),lo,z+rad*sin(theta)))
            # Actual seam over each ring using a small inset metallic strip.
            if i:
                s.dark.add_cylinder(x,lo-.016,z,r-.034,r-.034,.032,segments=N,cap_top=False)
        s.conc.add_cylinder(x,-2.6,z,r+.09,r+.09,2.6,segments=96)
        # 3rd oil tank has low convex preserved roof with skylight. Tank 2
        # substitutes a genuine annular courtyard and walkable perimeter.
        if k==1:
            pts=[(r,H),(r-.25,H+.04),(r-2.2,H+.04),(r-4.5,H-.1),(r-4.5,H-2.2)]
            s.white.add_lathe(x,z,pts,segments=N,flip_winding=False)
            rail_ring(s.dark,x,z,r-.12,H)
            rail_ring(s.dark,x,z,r-4.5,H)
        else:
            roof=[(r,H),(r-.1,H+.05),(r*.9,H+.32),(r*.72,H+.74),(r*.48,H+1.22),(r*.15,H+1.5),(.12,H+1.54)]
            s.white.add_lathe(x,z,roof,segments=N,flip_winding=False)
            s.white.add_cylinder(x,H+1.52,z,.12,.12,.02,segments=24)
            if k==2:
                s.glass.add_cylinder(x,H+1.46,z,2.15,1.8,.24,segments=80)
            if k in (0,3):rail_ring(s.dark,x,z,r-.12,H)
        s.white.add_cylinder(x,H-.10,z,r+.045,r+.045,.12,segments=N,cap_top=False)
        # Entry portal and threshold into the industrial shell.
        box(s.conc,x-2.2,x+2.2,0,3.5,z+r-1.0,z+r+1.95)
        facade(s,x-1.85,x+1.85,z+r+.4,z+r+1.98,.14,3.1,s.glass,north=False,east=False,west=False,depth=.35,bay=.95,rise=2.6)
        box(s.led,x-1.85,x+1.85,3.10,3.18,z+r+1.88,z+r+1.96)
    for k,v in enumerate(tanks):tank(*v,k)
    # The landscaped Z-shaped supersurface connects central tanks. Low broad
    # roofs are green; south forecourt reveals a recessed glass lobby.
    box(s.conc,-85,87,-2.6,3.2,-9,8)
    facade(s,-85,87,-9,8,.0,3.18,s.glass,north=False,east=False,west=False,bay=2.15,rise=1.55,depth=.25)
    box(s.white,-86,88,3.2,3.62,-9,9)
    box(s.lawn,-85.5,87.5,3.62,3.72,-8.6,8.5)
    box(s.conc,-23,29,-2.6,3.2,8,52)
    facade(s,-23,29,8,52,.12,3.1,s.glass,west=False,east=False,north=False,bay=2.4,rise=2,depth=.3)
    box(s.lawn,-22.9,28.9,3.2,3.34,8,52)
    # Sculpt a stepped segment connecting the underground halls to the
    # bases of tanks 3, 4. The roof is green; retaining edges follow the
    # irregular plan. This joins the broad central lawn to the west path.
    # Four rectangular and tapered grade-transition zones keep geometry
    # below the original shell rather than bridging over the tanks.
    box(s.conc,-39,28,-2.6,3.2,-42,-9)
    box(s.lawn,-38.8,27.8,3.20,3.35,-41.8,-9.02)
    box(s.conc,28,82,-2.6,3.2,-32,-9)
    box(s.lawn,28.02,81.8,3.20,3.35,-31.8,-9.02)
    # Ramps from street level to the covered entrance roof.
    s.lawn.add_quad((-43.4,0,-8),(-39,3.35,-8),(-39,3.35,-42),(-43.4,0,-42))
    s.lawn.add_quad((82,3.35,-9),(96,0,-9),(96,0,-32),(82,3.35,-32))
    for y,z in [(3.36,-16),(3.36,-35)]:
        box(s.stone,-38,81,y,y+.06,z,z+1.2)

    # Tank 5: straight glazed white box pierces circular shell, projects both
    # sides as the two stages (the lower public space beneath still visible).
    x,z,r,H=tanks[4]
    x1,x2,z1,z2=x-25,x+22,z-6,z+6
    box(s.white,x1,x2,6.8,14,z1,z2)
    for a in [x1,x2]:
        facade(s,a-.12,a+.12,z1+.55,z2-.55,7.15,13.58,s.glass,north=False,south=False,east=a==x2,west=a==x1,bay=1.65,rise=2.03,depth=.22)
    box(s.led2,x1,x2,6.79,6.87,z1,z1+.06)
    # Paved plazas and steps; individual low garden stair treads, steel
    # guardrails, roof paving, shrubs and an exterior porthole-inspired entry.
    box(s.stone,-87,91,-.28,0,9,33)
    for i in range(21):
        box(s.stone,-37,-18,i*.17,(i+1)*.17,32-i*.45,32-(i-.98)*.45)
    for x in [-36.7,-27.5,-18.3]: rail(s.dark,x,32,x,32-21*.45,3.56,1.0,2)
    for x in range(-84,88,3):
        box(s.led,x,x+.72,3.04,3.10,8.03,8.09)
    for x,z in [(-80,22),(-68,27),(-55,30),(-42,35),(-28,37),(18,58),(35,47),(49,44),(68,48),(86,-24),(-80,-47)]:
        tree(s,x,z,scale=.82)
    for x in np.arange(-80,88,2.6):
        box(s.stone,x,x+1.1,.07,.19,33,34.2)
    return s.write('tank-shanghai')


if __name__ == '__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    for builder in (long_museum,west_museum,tank_center):
        print(builder.__name__,builder())
