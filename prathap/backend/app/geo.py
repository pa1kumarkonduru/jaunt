from math import asin, cos, radians, sin, sqrt
R = 6371008.8
def metres(a, b):
    p1,p2=radians(a[0]),radians(b[0]); dp=radians(b[0]-a[0]); dl=radians(b[1]-a[1])
    h=sin(dp/2)**2+cos(p1)*cos(p2)*sin(dl/2)**2
    return 2*R*asin(sqrt(h))
def xy(p, origin):
    return ((p[1]-origin[1])*111320*cos(radians(origin[0])), (p[0]-origin[0])*110540)
def ll(xy_, origin): return (origin[0]+xy_[1]/110540, origin[1]+xy_[0]/(111320*cos(radians(origin[0]))))
def project(point, a, b):
    origin=a; px,py=xy(point,origin); bx,by=xy(b,origin); d=bx*bx+by*by
    t=max(0,min(1,(px*bx+py*by)/d)) if d else 0
    q=ll((t*bx,t*by),origin)
    return q,t,metres(point,q)
