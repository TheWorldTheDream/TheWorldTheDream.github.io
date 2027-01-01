"""Feili Center and the neighbouring Xiaoshan Rural Commercial Bank.

Do not confuse these with the newer Guili towers. The taller SE wing has
three bowed elevations. The lower NW wing meets a nearly semicircular
frontage and a dark inset at either side of its eastern glass bay.
"""
import numpy as np
from shapely.geometry import Polygon

from .curtain import aperture, apron, arcs, panes, terrace
from .profiles import blades, finish, lift, mapped, miters, model, right, strip, unit
from .signs import letters


def profile(q, bank):
    if bank:
        # Two straight chords and a bowed front from 1 to 7.
        return arcs(q, [0, 1, 7], 1.48)
    return arcs(q,[0, 3, 7],1.49)


def build(q, bank=False):
    a = model()
    height, levels = (92., 21) if bank else (156., 39)
    p = profile(q, bank)
    normals = miters(p)
    # The position and registration of the curved faces are constrained by
    # every measured OSM chord, not a generic triangular floor plate.
    if not Polygon(p).is_valid or abs(Polygon(p).area/Polygon(q).area-1)>.085:
        raise ValueError('Feili frontage outside the expected area')
    shell = p-.28*normals
    roof = height-1.37
    cuts = np.r_[0.,np.linspace(7.8, roof, levels)]
    a['cast'].slab(Polygon(p).buffer(-.124),-2.6,.217)
    finish(a,'glass',(.207,.811,.808) if not bank else (.361,.576,.721))
    finish(a,'office',(.27,.791,.842) if not bank else (.351,.52,.64))
    finish(a,'smoke',(.173,.737,.749) if not bank else (.322,.542,.712))
    finish(a,'dusk',(.181,.635,.665) if not bank else (.22,.36,.446))
    finish(a,'rib',(.358,.55,.63) if bank else (.327,.599,.67))
    finish(a,'post',(.146,.28,.31))
    row, col = np.indices((levels,len(p)))
    facets = (p+np.roll(p,-1,0))*.5
    east = facets[:,0]
    south = facets[:,1]
    code = (col*7 + 13*row + row*col + (5 if bank else 0)) % 97
    glass = np.where(code < 6,'office',np.where(code < 38,'smoke','glass'))
    if bank:
        # Slightly darker shoulders framing a broad, convex front.
        shoulder = ((east < 10) & (east > 2)) | (south < -23)
        glass[:,shoulder] = 'dusk'
        glass[levels-2:,shoulder] = 'rail'
        glass[0,:] = 'foyer'
    else:
        # The two central vent slots stop well before the sharp corners.
        slots = ((east > 10) & (np.abs(south)<17)) | ((east < -11) & (south<3))
        glass[np.isin(row,[11,23]) & slots[None,:]] = 'cell'
        glass[0,:] = 'foyer'
        glass[-1,:] = 'smoke'
    panes(a,shell,cuts,glass,spandrel=.667 if not bank else .811,
          projection=.071,trim=.067)
    directions = unit(normals)
    regular = np.linalg.norm(normals,axis=1)<1.1
    # Thin vertical silver lines, dark at the turn of the bank's shoulders.
    for selection,key,width,depth in [(regular, 'post' if bank else 'rib', .121 if bank else .087, .33),
                                      (~regular,'rail',.195,.36)]:
        if not np.any(selection):
            continue
        blades(a[key],p[selection]-.15*normals[selection],directions[selection],
               width,depth,.09,roof+.33)
    # Slab reveals at each floor and glazing returns behind the sign.
    for h in cuts[1:-1]:
        strip(a['post'],p,[h-.086,h-.037,h+.047],[-.3,-.17,-.17])
    terrace(a,shell,height,.32)
    if bank:
        # The logo glyph is omitted. Two thin warm strips under the
        # sign location are visible at dusk above the end of the bank.
        i = np.argmax(p[:,0]-.35*p[:,1])
        mid,n = p[i], directions[i]
        for h,w in ((height-5.73,10.),(height-6.08,8.9)):
            blades(a['light'],mid+n*.16,n,w,.16,h,h+.108)
        for k in range(-3,4):
            pt = mid+right(n)*k*1.405
            blades(a['amber'], pt+n*.134, n, .96, .267, height-5.34, height-3.18)
        # Second skin at the flat returns. Leave the middle front clear.
        for i in (0,1,len(p)-1):
            blades(a['skin'],p[i],directions[i],.338,.51,.29,roof+.6)
        j = np.argmin(p[:,0]+.83*p[:,1])
        indices = (j+np.arange(-3,4))%len(p)
        aperture(a,p[indices].mean(0),unit(directions[indices].mean(0)),8.8,7.45,3.26)
    else:
        # The east glass blade carries a small FLC sign offset to the
        # right of the centre as seen from the farm. Follow its tangent.
        i = np.argmin(np.linalg.norm(p-[17.2,-5.7],axis=1))
        n = directions[i]
        mid = p[i]+n*.329
        letters(a, 'FLC',mid,n,height-7.91,5.19,pitch=.855,finish='skin',weight=.029)
        blades(a['rib'],mid+n*.05+right(n)*4.25,n,22.1,.115,height-10.94,height-10.68)
        for k in range(-4, 10):
            x = k*1.5
            idx = (i-round(x/1.49))%len(p)
            end = p[idx]-.172*normals[idx]
            pt = mid+n*.058+right(n)*x
            a['post'].beams(lift(end,height-10.81),lift(pt,height-10.81),.074)
        for i in (11,23):
            for dz in [.42,.94,1.53,2.17]:
                chosen = np.where(slots)[0]
                start, end = shell[chosen],shell[(chosen+1)%len(shell)]
                facing = right(unit(end-start))
                blades(a['rail'],(start+end)*.5+.073*facing,facing,
                       np.linalg.norm(end-start,axis=1)[:,None]-.092,.12,
                       cuts[i]+dz,cuts[i]+dz+.091,cap=False)
        j = np.argmin(np.linalg.norm(p-[-5.6,-25.5],axis=1))
        aperture(a,p[j],directions[j],8.3,7.55,3.51)
    return a


def podium(q):
    loc = (120.252192, 30.239104)
    inner = [profile(mapped(oid,*loc),bank)
             for oid,bank in ((604681804,False),(605314795,True))]
    return apron(q,inner,15.7,3)
