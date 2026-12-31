"""Build the Ren Ren Exhibition Hall exterior in OSM-aligned ENU metres.

TJAD Original Design Studio / ZY Architectural Photography project page
provides exterior photographs and elevation/section drawings. Reference-only;
the generated pavilion uses original geometric beams, slat screens and glass.
"""
import math
import numpy as np

from gltf_util import MeshBuilder, REPO_ROOT, write_glb

OUT = REPO_ROOT / "asia/china/shanghai/shanghai/yangpu/landmarks/ren-ren-exhibition-hall.glb"
LENGTH = 63.25
WIDTH = 12.10
ROOF = 8.35
ROTATION = math.atan2(-34.,53.3)  # OSM outline long axis in XZ, baked into mesh
C,S = math.cos(ROTATION),math.sin(ROTATION)

# Canonical plain masonry and iron material slots with original color factors.
# The timber is rendered in wood hues with the shared unpatterned surface
# instead of photographic textures, and its relief is explicit geometry.
concrete = MeshBuilder("mat_concrete_architectural", base_color=(.55,.59,.60,1), metallic=.0)
timber = MeshBuilder("mat_concrete_architectural", base_color=(.61,.29,.105,1), metallic=.0)
timber_light = MeshBuilder("mat_concrete_architectural", base_color=(.83,.47,.20,1), metallic=.0)
steel = MeshBuilder("mat_metal_anodized_silver", base_color=(.14,.18,.20,1))
glass = MeshBuilder("mat_glass_clear_structural", base_color=(.73,.82,.85,1))
paving = MeshBuilder("mat_stone_granite_plaza", base_color=(.77,.76,.70,1))
roof = MeshBuilder("mat_concrete_architectural", base_color=(.23,.27,.28,1), metallic=.0)
green = MeshBuilder("mat_foliage_canopy_lush")
led = MeshBuilder("mat_led_accent_secondary", base_color=(1,.78,.51,1), emissive=(.96,.64,.31))
SLOTS=[concrete,timber,timber_light,steel,glass,paving,roof,green,led]


def pos(x,y,z):
    return (x*C-z*S,y,x*S+z*C)


def box(mat,x,y,z,sx,sy,sz,angle=0):
    mat.add_box(*pos(x,y,z),sx,sy,sz,yaw=ROTATION+angle,cap_bottom=True,uv_meter_tile=2.5)


def tube(mat,a,b,r,segments=8):
    mat.add_tube(pos(*a),pos(*b),r,segments=segments)


def deck(x,width,z,depth,y):
    """Wood decking made from individual narrow planks over continuous floor."""
    box(timber,x,y-.07,z,width,.14,depth)
    count=max(1,round(width/.27))
    for i in range(count):
        u=x-width/2+(i+.5)*width/count
        box(timber_light if i%5==0 else timber,u,y+.015,z,width/count-.009,.032,depth)


def main():
    # Drawing shows a shallow concrete street plinth and basement.
    box(concrete,0,-1.43,0,LENGTH-1.0,2.84,WIDTH-1.0)
    box(paving,0,.07,0,LENGTH+.18,.16,WIDTH+.15)
    # A regular grid of 13 timber-frame bays, steel columns paired with
    # staggered horizontal and transverse wooden members.
    bay_count=13
    inner_length=LENGTH-1.1
    span=inner_length/bay_count
    inner_width=WIDTH-1.1
    xs=[-inner_length/2+i*span for i in range(bay_count+1)]
    cols_z=[-inner_width/2,0,inner_width/2]
    # Glass envelope/metal frames at ground level, with some concrete blind walls.
    blind={0,1,3,4,7,8,10}
    open_bays={2,6,11}
    for sign in [-1,1]:
        z=sign*(inner_width/2-.16)
        for i in range(bay_count):
            x=(xs[i]+xs[i+1])/2
            if i in blind and sign>0 or i in {0,3,5,8,11} and sign<0:
                box(concrete,x,1.45,z,span-.16,2.9,.32)
                # Small recessed lower daylight glazing; shallow wall niche.
                box(glass,x,.56,z+sign*.17,1.27,.62,.045)
                box(steel,x,.22,z+sign*.17,1.44,.12,.08)
            else:
                box(glass,x,1.62,z-sign*.29,span-.20,3.05,.07)
                for u in np.linspace(xs[i]+.28,xs[i+1]-.28,5):
                    box(steel,float(u),1.62,z-sign*.23,.055,3.05,.09)
                for y in [.22,2.22,3.15]:
                    box(steel,x,y,z-sign*.23,span-.20,.07,.1)
            box(concrete,x,.20,z,span-.10,.20,.38)
    # Both ends hold solid base walls and glazed entry doors.
    for sgn in [-1,1]:
        x=sgn*(inner_length/2-.22)
        for j in range(4):
            z=-inner_width/2+(j+.5)*inner_width/4
            box(glass if j==1 or j==2 else concrete,x,1.55,z,.12,3.1,inner_width/4-.05)
            box(steel,x,1.55,z-inner_width/8,.15,3.1,.075)
    # Real steel supports (150 × 200 mm) and 180 × 400 mm staggered twins.
    for x in xs:
        for z in cols_z:
            box(steel,x,3.95,z,.15,7.72,.20)
        # Transverse timber members cross the steel post at alternating heights.
        for sign in [-1,1]:
            box(timber_light,x+sign*.22,3.53,0,.18,.40,inner_width+.88)
            box(timber_light,x+sign*.22,7.53,0,.18,.40,inner_width+1.02)
        for z in cols_z:
            box(timber_light,x,3.83,z-.23,.55,.40,.18)
            box(timber_light,x,3.83,z+.23,.55,.40,.18)
    for j in range(bay_count):
        x=(xs[j]+xs[j+1])/2
        for z in cols_z:
            for e in [-1,1]:
                box(timber,x,3.91,z+e*.17,span+.5,.40,.18)
                box(timber,x,7.87,z+e*.17,span+.42,.40,.18)
        # Galleries. Screens are actual separate narrow horizontal slats;
        # glazing recessed from the slats makes the shading visible at eye level.
        for side in [-1,1]:
            z=side*inner_width/2
            if j not in open_bays and not (side<0 and j==9):
                box(glass,x,5.86,z-side*.62,span-.46,3.38,.07)
                for k in range(42):
                    y=4.31+k*.073
                    box(timber_light if (k+j)%6==0 else timber,x,y,z+side*.09,span-.35,.043,.085)
                for u in np.linspace(xs[j]+.17,xs[j+1]-.17,5):
                    box(steel,float(u),5.85,z+side*.12,.045,3.14,.085)
            else:
                # Open through-view and suspended circulation corridor.
                box(steel,x,5.20,z,span-.23,.055,.09)
                box(steel,x,4.43,z,span-.23,.055,.09)
                for u in np.linspace(xs[j]+.2,xs[j+1]-.2,22):
                    box(steel,float(u),4.81,z,.028,.73,.035)
        # Upper interior timber decking: an exposed gallery, interrupted by
        # the architect's multi-bay voids.
        if j not in {2,6,11}:
            deck(x,span-.04,0,inner_width-.4,4.12)
        else:
            for z in [-inner_width*.36,inner_width*.36]:
                deck(x,span-.04,z,inner_width*.24,4.12)
        # Interior acoustic/structural ceiling slats, visible through open bays.
        for u in np.linspace(xs[j]+.16,xs[j+1]-.16,15):
            box(timber_light,float(u),7.84,0,.10,.13,inner_width)
        box(led,x,3.95,-inner_width/2+.36,span-.26,.038,.05)
        box(led,x,7.72,inner_width/2-.34,span-.26,.038,.05)
        box(led,x,7.72,-inner_width/2+.34,span-.26,.038,.05)

    # Single restrained flat eave over the entire steel-and-wood skeleton.
    # Skylight strips align with the publicly photographed open gallery bays.
    for i in range(bay_count):
        x=(xs[i]+xs[i+1])/2
        if i in open_bays:
            box(roof,x,8.28,-inner_width*.33,span,.14,inner_width*.35)
            box(roof,x,8.28,inner_width*.33,span,.14,inner_width*.35)
            for u in np.linspace(xs[i]+.16,xs[i+1]-.16,11):
                box(timber,float(u),8.09,0,.12,.19,inner_width*.40)
        else:
            box(roof,x,8.28,0,span,.14,WIDTH)
    for z in [-WIDTH/2,WIDTH/2]:
        box(timber_light,0,8.08,z,LENGTH,.36,.18)
    for x in [-LENGTH/2,LENGTH/2]:
        box(timber_light,x,8.08,0,.18,.36,WIDTH)
    # Timber entrance canopy, steps and two planters on the river side.
    for x in [-13.,12.]:
        for i in range(3):
            box(paving,x,.045+i*.10,WIDTH/2+.52-i*.28,3.6,.12,.80)
    for x in [-LENGTH/2+2.1,LENGTH/2-2.1]:
        z=WIDTH/2+.50
        box(concrete,x,.47,z,2.0,.50,.82)
        box(green,x,.71,z,1.8,.23,.65)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    print(write_glb(OUT,SLOTS,scene_name="Ren Ren Exhibition Hall - staggered steel / timber frame"))


if __name__=="__main__":
    main()
