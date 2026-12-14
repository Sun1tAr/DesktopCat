"""Pure geometry and color helpers for speech bubbles (logical pixels)."""
PANEL = '#171923'
TEXT = '#FFFFFF'
OUTER = '#F3F4F6'
INNER = '#101118'
ACCENT = '#69C79B'


def place_bubble(screen, cat, size, gap=8, margin=8):
    """Place above/below/alongside the cat, avoiding screen edges where possible."""
    sx, sy, sw, sh = screen
    cx, cy, cw, ch = cat
    w, h = size
    mx = min(margin, max(0, (sw-w)//2))
    my = min(margin, max(0, (sh-h)//2))
    left, top = sx+mx, sy+my
    right, bottom = sx+sw-mx, sy+sh-my
    def clamp(v, lo, hi):
        return max(lo, min(v, hi))
    x = clamp(cx+(cw-w)//2, left, right-w)
    y = clamp(cy+(ch-h)//2, top, bottom-h)
    for px, py in ((x, cy-h-gap), (x, cy+ch+gap),
                   (cx+cw+gap, y), (cx-w-gap, y)):
        if left <= px and px+w <= right and top <= py and py+h <= bottom:
            return px, py
    above = cy-top
    below = bottom-(cy+ch)
    return x, clamp(cy-h-gap if above >= below else cy+ch+gap, top, bottom-h)


def contrast_ratio(a, b):
    def lum(s):
        values = [int(s[i:i+2],16)/255 for i in (1,3,5)]
        linear = [v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in values]
        return sum(v*k for v,k in zip(linear,(.2126,.7152,.0722)))
    x,y = sorted((lum(a),lum(b)))
    return (y+.05)/(x+.05)
