"""Desktop movement math, independent of Qt; coordinates are logical pixels."""
import math

def approach(pos, target, distance):
    dx,dy = target[0]-pos[0],target[1]-pos[1]
    length = math.hypot(dx,dy)
    if length <= distance or length == 0: return target, True
    return (pos[0]+dx/length*distance, pos[1]+dy/length*distance), False

def contains(rect, point):
    x,y,w,h = rect; px,py = point
    return x <= px < x+w and y <= py < y+h

def clamp(rect, point):
    x,y,w,h=rect; px,py=point
    return (max(x,min(x+w-1,px)),max(y,min(y+h-1,py)))

def nearest_visible(rects, point):
    return min((clamp(r,point) for r in rects),key=lambda p:math.dist(p,point))
