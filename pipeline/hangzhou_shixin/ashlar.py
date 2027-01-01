"""Local building-frame helpers for rectilinear stone and glass facades."""
import numpy as np

from .profiles import lift, right, unit


class Face:
    """Coordinates are relative to the centre of the lot, right as viewed.

    Positive d points towards the observer. Unlike a plane with an assigned
    window grid the frame, jambs, glass and shadow gaps have separate depth.
    """
    def __init__(self, assembly, direction):
        self.a = assembly
        self.n = unit(np.array(direction,dtype=float))
        self.t = right(self.n)
        if abs(self.n[0]*self.n[1])>1.e-5:
            raise ValueError('Pass a cardinal direction in the building frame')

    def point(self, x, d):
        return np.asarray(x)[...,None]*self.t+np.asarray(d)[...,None]*self.n

    def box(self, key, x, y, d, w, h, depth):
        center = self.point(x,d)
        sx, sz = (depth,w) if self.n[0] else (w,depth)
        self.a[key].box(center[...,0],y,center[...,1],sx,h,sz)

    def sheet(self, key, x0, x1, y0, y1, d):
        left,right_edge = self.point(x0,d),self.point(x1,d)
        self.a[key].panels(lift(left,y0),lift(right_edge,y0),
                           lift(right_edge,y1),lift(left,y1))

    def door(self, x, d, floor, span, height, depth, frame='post'):
        box = self.box
        h = floor+height
        box(frame,x,floor+1.921,d+.343,span*.69,3.842,.26)
        box('foyer',x+span*np.array([-.159,.159]),floor+1.768,d+.475,
            .303*span,3.417,.114)
        box(frame,x+span*np.array([-.038,.038]),floor+1.648,d+.602,.058,1.28,.128)
        box('skin',x,floor+4.2,d+.213,span,.644,.478)
        box('glass',x,h+.149,d+depth*.5,span+.32,.167,depth)
        box(frame,x,h,d+depth,span+1.018,.523,.531)
        box(frame,x+np.array([-1,1])*(span+.52)*.5,h,d+.5*depth,
            .481,.522,depth+.042)
        box(frame,x,h,d+.14,span+.95,.437,.49)
        box(frame,x+span*np.linspace(-.375,.375,7),h-.03,d+.5*depth,.12,.211,depth)
        box(frame,x,h-.031,d+.51*depth,span+.35,.148,.117)
        box('light',x,h-.136,d+.64*depth,span*.71,.091,.146)
