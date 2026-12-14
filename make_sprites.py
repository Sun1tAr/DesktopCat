"""Build runtime sprites from the Mars artwork. Offline only: Pillow, numpy, scipy.
Walk frames are individual chroma-keyed drawings; other poses are isolated from
concept artwork. Repeated poses use small pixel translations, not new drawings.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops
import numpy as np
from scipy import ndimage as ndi
import math
ROOT=Path(__file__).parent
OUT=ROOT/'assets'/'sprites'; OUT.mkdir(parents=True,exist_ok=True)
DIRS=['S','SE','E','NE','N','NW','W','SW']
STATES=['idle','walk','run','sleep','purr','blink','meow','think','skeptic','happy','surprise','sad','smug','angry','rage','groom','stretch','jump','stalk','play','laptop','book','coffee','notes','box','scratch','roll','judge','yawn','proud','confused','shy','bored','laugh','wait','peek','grab','held','land']
SIZE=(176,144); FLOOR=132

def trimmed(im):
    box=im.getbbox(); return im.crop(box) if box else im

def key(im):
    a=np.asarray(im.convert('RGB')).astype(np.int16); r,g,b=a.transpose(2,0,1)
    bg=(r>105)&(b>105)&(r-g>60)&(b-g>60)&(r+b>310)
    alpha=(~bg).astype(np.uint8)*255
    # Remove stray chroma fringe on edge, but leave pink ear interiors.
    near=ndi.binary_dilation(bg)&~bg
    fringe=near&(r>80)&(b>80)&(r-g>36)&(b-g>36)&(b>r*.72)
    alpha[fringe]=0
    return trimmed(Image.fromarray(np.dstack((a.astype(np.uint8),alpha)), 'RGBA'))

def dark_crop(src,box,manual=None):
    im=src.crop(box).convert('RGB'); a=np.asarray(im).astype(np.int16); r,g,b=a.transpose(2,0,1)
    if manual:
        m=Image.new('L',im.size); d=ImageDraw.Draw(m); d.polygon(manual,fill=255)
        # whiskers and tips which extend beyond the main silhouette
        alpha=np.array(m)>0
        bright=(np.max(a,axis=2)>78)
        alpha |= bright & ndi.binary_dilation(alpha,iterations=25)
    else:
        # Dark poster background has low, smooth intensity. Keep the drawn
        # outline by closing gaps, then fill interior dark fur areas.
        intensity=np.max(a,axis=2)
        mask=(intensity>39)|(intensity<18)|((b-r<7)&(intensity>10))|((g>28)&(g>r*1.25))
        mask=ndi.binary_closing(mask,iterations=2)
        mask=ndi.binary_fill_holes(mask)
        labels,n=ndi.label(mask); counts=np.bincount(labels.ravel()); counts[0]=0
        if n:
            biggest=counts.max(); keep=np.flatnonzero(counts>=max(12,biggest*.025)); keep=keep[keep!=0]
            mask=np.isin(labels,keep)
        alpha=ndi.binary_dilation(mask,iterations=1)
        # Keep fine isolated bright whisker pixels near the silhouette.
        alpha |= (intensity>68)&ndi.binary_dilation(alpha,iterations=5)
    return trimmed(Image.fromarray(np.dstack((a.astype(np.uint8),alpha.astype(np.uint8)*255)), 'RGBA'))

def scale(im,w,h):
    factor=min(w/im.width,h/im.height)
    return im.resize((max(1,round(im.width*factor)),max(1,round(im.height*factor))),Image.Resampling.NEAREST)

def place(im,dx=0,dy=0):
    canvas=Image.new('RGBA',SIZE); x=max(3,min(SIZE[0]-im.width-3,(SIZE[0]-im.width)//2+dx)); y=max(3,min(SIZE[1]-im.height-3,FLOOR-im.height+dy))
    canvas.alpha_composite(im,(x,y)); return canvas

def save(st,dr,frame,im):im.save(OUT/f'{st}_{dr}_{frame}.png',compress_level=1)

walk=Image.open(ROOT/'art_source'/'walk_atlas.png').convert('RGB')
actions=Image.open(ROOT/'art_source'/'action_atlas.png').convert('RGB')
extra=Image.open(ROOT/'art_source'/'extra_atlas.png').convert('RGB')
approved=Image.open(ROOT/'art_source'/'approved_atlas.png').convert('RGB')
# Hero traced around the original outline, no procedural face construction.
hero=dark_crop(actions,(0,0,239,288),[(11,248),(9,218),(15,196),(28,179),(45,169),(62,169),(78,175),(80,192),(70,202),(56,202),(45,219),(45,238),(58,254),(64,242),(64,223),(79,200),(98,183),(113,164),(114,153),(89,150),(70,141),(53,129),(45,116),(55,101),(54,74),(53,38),(61,10),(77,24),(99,41),(123,44),(148,40),(186,10),(194,34),(200,61),(203,79),(213,89),(211,109),(204,126),(185,139),(184,149),(192,161),(197,177),(196,207),(195,241),(201,260),(209,269),(209,279),(196,282),(169,282),(155,282),(140,283),(114,283),(86,280),(68,282),(45,279),(24,269)])
hero=scale(hero,154,124)
# Action crops are manually located to exclude titles, dividers and arrows.
# Full-body poses from the matching character design.
boxes={
 'blink':(1169,73,1255,188),'purr':(115,721,211,821),'meow':(1073,480,1180,593),
 'groom':(1073,480,1180,593),'laptop':(13,491,154,594),'book':(160,490,282,594),
 'coffee':(288,488,392,594),'notes':(400,490,509,594),'box':(631,489,773,594),
 'play':(778,480,910,594),'stalk':(915,505,1038,587),'scratch':(1184,480,1320,594),
 'peek':(1351,490,1519,558),'wait':(1441,76,1519,188),
 'grab':(568,729,656,799),'held':(674,724,760,821),'land':(897,720,995,821),
}
ex_boxes={'sleep':(724,690,835,758),'stretch':(1434,178,1520,249),'jump':(1160,186,1247,249),'roll':(1338,200,1430,248)}
# The face portraits are used as heads over the SAME hero body, preserving the
# silhouette and scale. The crops have no labels; background is made transparent.
face_boxes={
 'skeptic':(257,332,349,414),'think':(468,325,554,414),'happy':(1314,330,1400,414),
 'surprise':(569,331,657,414),'sad':(1214,330,1304,414),'smug':(1421,324,1519,414),
 'angry':(782,331,870,414),'rage':(889,322,980,415),'judge':(1214,330,1304,414),
 'yawn':(995,332,1085,414),'proud':(1421,324,1519,414),'confused':(149,330,237,414),
 'shy':(363,330,453,414),'bored':(257,332,349,414),'laugh':(1314,330,1400,414),
}
# Use a complete seated pose rather than grafting a mismatched head: facial
# expressions are transferred as full portrait overlays on the original chest.
# More accurate than prior procedural polygons, but still prototype artwork.
poses={'idle':hero}
for st,box in boxes.items():
    im=dark_crop(actions,box)
    dims=(154,110) if st in ('laptop','book','coffee','notes','box','play','scratch','peek') else (140,116)
    poses[st]=scale(im,*dims)
for st,box in ex_boxes.items():poses[st]=scale(dark_crop(extra,box),151,95 if st in ('sleep','stretch','roll') else 110)
poses['roll']=scale(dark_crop(approved,(170,610,263,672)),145,90)
poses['meow']=scale(dark_crop(extra,(1265,37,1348,106)),140,116)
held_alt=scale(dark_crop(actions,(782,721,862,818)),140,116)

# Hand-isolated expression heads. The seated body is kept identical; face art
# is aligned at the neck instead of redrawing the eyes as polygons.
heads={}
for st,box in face_boxes.items():
    if st in ('rage','angry'):continue
    raw=dark_crop(actions,box)
    heads[st]=raw.resize((90,73),Image.Resampling.NEAREST)

def expression(state,frame):
    im=hero.copy()
    if state in heads:
        body=im.copy(); body.paste((0,0,0,0),(0,0,body.width,65))
        body.alpha_composite(heads[state],(body.width-90,0)); im=body
    a=np.asarray(im).copy(); r,g,b,al=a.transpose(2,0,1)
    green=(g.astype(int)>r.astype(int)*1.45)&(g.astype(int)>b.astype(int)*1.25)&(g>55)&(al>0)
    if state in ('blink','purr','sleep','laugh','yawn') or (state=='idle' and frame==5):
        # Replace green irises with fur and preserve a subtle eyelid line.
        for yy,xx in zip(*np.where(green)):
            a[yy,xx,:3]=(35,27,45)
        im=Image.fromarray(a); d=ImageDraw.Draw(im)
        lab,n=ndi.label(green); counts=np.bincount(lab.ravel()); counts[0]=0
        for k in np.flatnonzero(counts>=5):
            yy,xx=np.where(lab==k); y=round(np.mean(yy));d.line((int(xx.min()),y,int(xx.max()),y-1),fill=(83,65,99,255),width=1)
    elif state in ('rage','angry'):
        glow=ndi.gaussian_filter(green.astype(float),2.4 if state=='rage' else 1.0); intensity=(.7+.3*math.sin(frame*math.tau/6)) if state=='rage' else .45
        if state=='rage':
            layer=np.zeros_like(a);layer[:,:,:3]=(35,255,41); layer[:,:,3]=np.clip(glow*440*intensity,0,175).astype(np.uint8)
            im=Image.alpha_composite(im,Image.fromarray(layer)); a=np.asarray(im).copy()
        a[green,:3]=(190,255,117) if state=='rage' else (72,245,30); im=Image.fromarray(a)
    elif state in ('surprise','happy','confused','shy','think','skeptic','sad','smug','judge','proud','bored'):
        # Actual face portrait isolated and placed on the hero body only when
        # usable; otherwise preserve the original face instead of distorting it.
        # Use small expressive movement below, plus optional indicators.
        pass
    return im

# Source tiles have nearly equal spacing, with slight generator drift.
walk_frames={}
for j,dr in enumerate(DIRS):
    for i in range(4):
        box=(round(j*walk.width/8),round(i*walk.height/4),round((j+1)*walk.width/8),round((i+1)*walk.height/4))
        im=key(walk.crop(box)); walk_frames[dr,i]=im
# Keep a single scale for all directions and frames, avoiding breathing size.
maxh=max(x.height for x in walk_frames.values()); maxw=max(x.width for x in walk_frames.values()); factor=min(124/maxh,158/maxw)
for k,im in list(walk_frames.items()):walk_frames[k]=im.resize((round(im.width*factor),round(im.height*factor)),Image.Resampling.NEAREST)

for st in STATES:
    for dr in DIRS:
        for f in range(6):
            if st in ('walk','run'):
                im=walk_frames[dr,[0,1,1,2,3,3][f]]; canvas=place(im,dy=-1 if st=='run' and f%2 else 0)
            elif st=='stalk':
                im=walk_frames[dr,[0,1,1,2,3,3][f]]; im=im.resize((im.width,max(1,round(im.height*.80))),Image.Resampling.NEAREST); canvas=place(im)
            elif st in ('idle','blink') and dr in ('N','NE','NW','E','W'):
                canvas=place(walk_frames[dr,0])
            elif st in ('idle','blink','purr','angry','rage') or st in face_boxes:
                im=expression(st,f)
                if dr=='SW':im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                canvas=place(im,dy=(-1 if f in (2,3) else 0) if st in ('purr','happy','laugh','rage') else 0)
                if st=='rage':
                    # A ragged, non-flashing green aura; layered behind the body.
                    flames=Image.new('RGBA',SIZE); d=ImageDraw.Draw(flames)
                    for i,x in enumerate(range(29,155,11)):
                        h=17+round(17*(1+math.sin(f*math.tau/6+i*1.6))); y=FLOOR
                        pts=[(x-8,y),(x-10,y-h//3),(x-6,y-h//2),(x-7,y-h*3//4),(x-2,y-h),(x-1,y-h*2//3),(x+3,y-h*4//5),(x+5,y-h//3),(x+9,y-h//5),(x+8,y)]
                        d.polygon(pts,fill=(16,116,33,160));d.polygon([(x-4,y),(x-5,y-h//3),(x,y-h*2//3),(x+2,y-h//3),(x+5,y)],fill=(62,207,36,195))
                    canvas=Image.alpha_composite(flames,canvas)
            else:
                im=held_alt if st=='held' and f in (2,3,4) else poses.get(st,hero)
                if dr in ('SW','W','NW'):im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                dy=0; dx=0
                if st in ('grab','held'):dy=-14+round(math.sin(f*math.tau/6)*3);dx=round(math.sin(f*math.tau/6)*3)
                elif st=='land':dy=[-12,-6,0,0,0,0][f]
                elif st=='jump':dy=-round(12*math.sin(math.pi*f/5))
                elif st in ('groom','play','scratch','laptop','coffee','notes','meow'):dy=-1 if f%2 else 0
                canvas=place(im,dx,dy)
            if st not in ('rage','angry'):
                a=np.array(canvas); r,g,b,al=a.transpose(2,0,1); m=(g.astype(int)>r.astype(int)*1.5)&(g.astype(int)>b.astype(int)*1.4)&(g>65)&(al>0)
                if np.any(m):
                    a[:,:,0][m]=np.round(r[m]*.72).astype(np.uint8)
                    a[:,:,2][m]=np.maximum(b[m],np.round(g[m]*.25).astype(np.uint8))
                    canvas=Image.fromarray(a)
            save(st,dr,f,canvas)
# preview of actual shipped images, not the concept board
rows=['idle','walk','run','held','land','rage','sleep','laptop','book','coffee','notes','box','play','scratch','groom','stretch','skeptic','surprise','think','happy','sad','smug','yawn','confused']
preview=Image.new('RGB',(176*4,166*len(rows)//4+166),'#a6a4ae'); d=ImageDraw.Draw(preview)
for i,st in enumerate(rows):
    x=i%4*176;y=i//4*166;im=Image.open(OUT/f'{st}_SE_2.png');preview.paste(im,(x,y),im);d.text((x+8,y+145),st,fill='#23202a')
y=166*((len(rows)+3)//4)
for i,dr in enumerate(DIRS):
    im=Image.open(OUT/f'walk_{dr}_2.png');im=im.resize((88,72),Image.Resampling.NEAREST);preview.paste(im,(i*88,y),im);d.text((i*88+4,y+73),dr,fill='#23202a')
preview.crop((0,0,704,y+95)).save(ROOT/'sprite_preview.png')
