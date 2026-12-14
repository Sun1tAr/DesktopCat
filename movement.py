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

# Work with the entire widget footprint, not its center. Adjacent screens may
# jointly contain it during a crossing. Coordinates use Qt logical pixels.
def fits_desktop(rects, pos, size):
    x,y=map(round,pos); w,h=size
    if w<=0 or h<=0:return False
    right=x+w; bottom=y+h
    relevant=[(a,b,a+c,b+d) for a,b,c,d in rects if a<right and a+c>x and b<bottom and b+d>y]
    cuts=sorted({x,right,*[max(x,min(right,v)) for a,b,c,d in relevant for v in (a,c)]})
    for left,end in zip(cuts,cuts[1:]):
        if left==end:continue
        intervals=sorted((max(y,b),min(bottom,d)) for a,b,c,d in relevant if a<=left and c>=end)
        reached=y
        for low,high in intervals:
            if low>reached:break
            reached=max(reached,high)
            if reached>=bottom:break
        if reached<bottom:return False
    return True

def screen_positions(rects,size):
    w,h=size
    return [(x,y,rw-w+1,rh-h+1) for x,y,rw,rh in rects if rw>=w and rh>=h]

def safe_position(rects,pos,size):
    if fits_desktop(rects,pos,size):return tuple(pos)
    allowed=screen_positions(rects,size)
    if not allowed:return None
    return nearest_visible(allowed,pos)

def safe_target(rects,pos,size):
    """Targets must fit on one screen; transit can span a shared boundary."""
    allowed=screen_positions(rects,size)
    return nearest_visible(allowed,pos) if allowed else None

def step_on_desktop(rects,pos,target,distance,size):
    target=safe_target(rects,target,size)
    pos=safe_position(rects,pos,size)
    if pos is None or target is None:return pos,True
    nxt,done=approach(pos,target,distance)
    if fits_desktop(rects,nxt,size):return nxt,done
    safe=safe_position(rects,nxt,size)
    if safe is None:return pos,True
    if math.dist(pos,safe)>.001 and math.dist(safe,target)<math.dist(pos,target)-.001:
        return safe,False
    # A virtual gap or a narrow seam cannot fit the widget. Transfer without
    # ever exposing a clipped frame, then continue on the destination screen.
    dest=next((r for r in screen_positions(rects,size) if contains(r,target)),None)
    if dest is not None:
        entry=clamp(dest,pos)
        if math.dist(entry,pos)>.001:return entry,math.dist(entry,target)<.001
    return pos,True
