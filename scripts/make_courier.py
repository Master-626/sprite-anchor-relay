"""Generate the authored Lantern Courier sprite sheet (Pillow; no downloads).

Six hand-pixelled poses built from integer polygons. The test oracle is the
design specification, not the output of the alignment engine.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image,ImageDraw

# The untrimmed drawing grid and the foot's intended source coordinate.
SIZE=(64,58)
FOOT=[(31,51),(31,51),(33,51),(24,49),(24,49),(26,48)]
DUR=[180,260,120,95,145,210]
MARK=(73,255,212,255)
P={"ink":"#222039","deep":"#292c43","navy":"#36445b","slate":"#4c6073","steel":"#788c91",
   "hood":"#b8634d","mid":"#d7845c","glow":"#f5ae76","shade":"#81485a","red":"#9c4650",
   "face":"#d8996e","skin":"#f7b97b","cream":"#f5d9a0","gold":"#f5bf57","fire":"#ffdf75",
   "warm":"#ffeaa8","bag":"#654450","leather":"#895b50","line":"#b17a59","boot":"#413448",
   "teal":"#589398","mint":"#a6c5ad","blue":"#405467","star":"#f7cd76"}
def pose(i):
    c=Image.new("RGBA",SIZE);d=ImageDraw.Draw(c)
    fx,fy=FOOT[i]
    def pt(x,y):return (fx+x,fy+y)
    def col(k):return P.get(k,k)
    def poly(points,k,edge=None):d.polygon([pt(*p) for p in points],fill=col(k),outline=col(edge) if edge else None)
    def line(points,k,n=1):d.line([pt(*p) for p in points],fill=col(k),width=n)
    def dot(x,y,k):d.point(pt(x,y),fill=col(k))
    bob=[0,0,-1,-2,-1,-3][i]
    lean=[0,0,0,1,2,1][i]
    leg=[8,8,9,12,15,4][i]
    lift=[0,0,0,-3,-6,-4][i]
    arm=[0,1,-1,0,2,-2][i]
    def bp(seq):return [(x+lean,y+bob) for x,y in seq]
    def body(seq,fill,edge=None):poly(bp(seq),fill,edge)
    def seam(seq,fill,n=1):line(bp(seq),fill,n)
    # Rear leg, then the stationary boot that carries the ground-truth marker.
    poly([(2,-12),(7,-13),(leg+1,lift-4),(leg+4,lift-3),(leg+5,lift-1),
          (leg+4,lift),(leg,lift),(leg-2,lift-2),(2,-6)],"navy","ink")
    line([(leg-2,lift-3),(leg+1,lift-3),(leg+3,lift-2)],"steel")
    poly([(-4,-14),(2,-12),(3,-8),(0,-4),(1,-3),(5,-2),(5,0),(-2,0),
          (-4,-2),(-4,-5),(-6,-10)],"boot","ink")
    line([(-3,-7),(-2,-4),(1,-4)],"slate");line([(-2,-2),(1,-2),(3,-1)],"leather")
    # Behind the walker: a compact satchel, and a wind-torn scarf.
    tail=[-12,-13,-13,-15,-17,-15][i]
    body([(-4,-29),(-9,-29),(tail,-27),(tail-2,-28),(tail,-24),(-9,-24),(-7,-25),(-4,-24)],"shade","ink")
    seam([(-6,-28),(-10,-28),(tail,-26)],"mid")
    body([(-6,-26),(-11,-24),(-12,-20),(-12,-12),(-10,-10),(-6,-10),(-3,-16)],"bag","ink")
    seam([(-11,-21),(-8,-22),(-6,-21)],"line");seam([(-11,-15),(-8,-16)],"leather")
    # Cloak = asymmetric faceted silhouette, with visible dither and stitching.
    body([(-2,-31),(4,-30),(8,-23),(7,-16),(11,-12),(6,-10),(2,-11),(-2,-9),
          (-6,-11),(-10,-10),(-8,-16),(-9,-19),(-6,-26)],"navy","ink")
    body([(-3,-29),(0,-30),(-1,-24),(-3,-19),(-7,-14),(-5,-21)],"slate")
    body([(2,-28),(5,-27),(8,-22),(6,-19),(9,-14),(5,-15),(2,-21)],"blue")
    seam([(-7,-12),(-4,-13),(-2,-12),(1,-13),(4,-13)],"steel")
    seam([(-5,-16),(-4,-17)],"teal")
    seam([(-4,-17),(-1,-20),(4,-23)],"leather",2);seam([(-2,-19),(2,-22)],"line")
    body([(0,-19),(4,-21),(5,-17),(1,-15),(0,-15)],"bag","ink")
    seam([(1,-18),(3,-19)],"cream")
    # Hood with a dark face opening; a reflected highlight and a two-colour clasp.
    body([(-8,-28),(-9,-34),(-7,-37),(-6,-41),(-2,-44),(2,-45),(5,-43),(6,-40),
          (9,-37),(10,-34),(8,-31),(5,-28),(2,-26),(-1,-27),(-4,-26)],"hood","ink")
    body([(-7,-34),(-5,-39),(-2,-42),(2,-43),(5,-39),(1,-40),(-3,-36),(-4,-31)],"mid")
    seam([(-4,-40),(-1,-42),(1,-42)],"glow");seam([(-7,-30),(-4,-29),(-2,-29)],"shade")
    body([(0,-36),(5,-38),(8,-36),(9,-34),(7,-31),(5,-30),(2,-30),(0,-32)],"deep","ink")
    body([(4,-35),(7,-35),(8,-34),(7,-32),(5,-31),(3,-32)],"face")
    seam([(5,-35),(7,-35)],"skin");seam([(6,-34),(7,-34)],"ink");seam([(7,-33),(8,-33)],"cream")
    body([(-3,-28),(0,-29),(3,-28),(6,-29),(5,-26),(1,-24),(-3,-25)],"red","ink")
    seam([(-2,-27),(1,-27),(4,-28)],"mid");seam([(3,-26),(4,-26)],"gold")
    # Forearm extends to a hanging geometric travel-lantern.
    h=13+arm; ltop=-21+arm%2
    body([(3,-24),(6,-24),(9,-21),(h-1,-22),(h+1,-21),(h+1,-19),(8,-18),(6,-19),(3,-20)],"slate","ink")
    seam([(8,-20),(h-1,-21)],"steel");seam([(h,-21),(h+1,-21)],"skin")
    seam([(h+1,-21),(h+3,-22),(h+5,-21),(h+5,-19),(h+3,-18)],"ink");seam([(h+2,-21),(h+3,-21)],"gold")
    x=h+3;y=ltop+2
    def lp(seq,fill,edge=None):body([(x+xx,y+yy) for xx,yy in seq],fill,edge)
    def ll(seq,fill):seam([(x+xx,y+yy) for xx,yy in seq],fill)
    lp([(-3,2),(-2,0),(0,-1),(2,0),(3,2),(3,7),(1,9),(-1,9),(-3,7)],"leather","ink")
    lp([(-2,3),(1,2),(2,3),(2,6),(0,8),(-2,6)],"gold")
    ll([(-1,4),(-1,6),(0,6)],"warm");ll([(2,3),(2,5)],"mid")
    ll([(-2,1),(0,1),(2,2)],"cream");ll([(-2,7),(0,8),(2,7)],"shade")
    # Unique one-pixel enamel marker at the grounded sole. Never reused elsewhere.
    d.point((fx,fy),fill=MARK)
    return c,pt(x+lean,y+bob+5)
def dump(p,obj):p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
def main(dest):
    if dest.exists() and any(dest.iterdir()):raise ValueError("Choose a new or empty output directory.")
    dest.mkdir(parents=True,exist_ok=True)
    imgs=[]; lamps=[];trims=[]
    for i in range(6):
        im,lamp=pose(i);imgs.append(im);lamps.append(lamp);trims.append(im.getbbox())
    sheet=Image.new("RGBA",(144,104));frames=[];rows=[]
    for i,(im,t) in enumerate(zip(imgs,trims)):
        left,top,right,bottom=t;cut=im.crop(t);w,h=cut.size
        x=(i%3)*48+2;y=(i//3)*52+2
        sheet.paste(cut,(x,y))
        name=f"courier-{i+1:02d}"
        frames.append({"filename":name,"frame":{"x":x,"y":y,"w":w,"h":h},"rotated":False,"trimmed":True,
            "spriteSourceSize":{"x":left,"y":top,"w":w,"h":h},"sourceSize":{"w":SIZE[0],"h":SIZE[1]},"duration":DUR[i]})
        rows.append({"index":i,"name":name,"foot":list(FOOT[i]),"lantern":list(lamps[i]),"trim":[left,top,w,h],"duration_ms":DUR[i],
            "marker_in_atlas":[x+FOOT[i][0]-left,y+FOOT[i][1]-top],"trim_rgba_sha256":hashlib.sha256(cut.tobytes()).hexdigest()})
    def keys(seq,w,h,dx,dy):
        out=[]
        for i,(x,y) in enumerate(seq):
            if i and seq[i]==seq[i-1]:continue
            out.append({"frame":i,"bounds":{"x":x-dx,"y":y-dy,"w":w,"h":h},"pivot":{"x":dx,"y":dy}})
        return out
    meta={"app":"Sprite Anchor Relay / original Aseprite-format fixture","version":"1.0","image":"courier.png","format":"RGBA8888",
          "size":{"w":sheet.width,"h":sheet.height},"scale":"1","frameTags":[
             {"name":"idle","from":0,"to":2,"direction":"forward","color":"#888888ff"},
             {"name":"depart","from":3,"to":5,"direction":"reverse","color":"#888888ff"}],
          "slices":[{"name":"foot","color":"#49ffd4ff","keys":keys(FOOT,8,7,3,3)},
                    {"name":"lamp","color":"#ffdf75ff","keys":keys(lamps,6,8,2,3)}]}
    sheet.save(dest/"courier.png",compress_level=9)
    dump(dest/"courier.json",{"frames":frames,"meta":meta})
    dump(dest/"oracle.json",{"title":"Lantern Courier","sheet_size":list(sheet.size),"source_size":list(SIZE),"marker_rgba":list(MARK),
         "frames":rows,"intended_state_sequences":{"idle":[0,1,2],"depart":[5,4,3]},"intended_tag_durations_ms":{"idle":[180,260,120],"depart":[210,145,95]}})
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);main(p.parse_args().out)