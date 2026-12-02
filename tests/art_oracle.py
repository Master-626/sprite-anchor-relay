"""Independent fixed-art expectations, without calling the product's parser or layout."""
from io import BytesIO
import hashlib,json
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/"examples/lantern-courier"
def fixture():
    return (FOLDER/"courier.json").read_bytes(),(FOLDER/"courier.png").read_bytes(),json.loads((FOLDER/"oracle.json").read_text(encoding="utf8"))
def handlayout(marker_shifts=None):
    sheet=Image.open(FOLDER/"courier.png").convert("RGBA")
    # Design constants from the generator's drawing grid (x,y are untrimmed).
    feet=[(31,51),(31,51),(33,51),(24,49),(24,49),(26,48)]
    marker_shifts=marker_shifts or {}
    anchor=[(x+marker_shifts.get(i,(0,0))[0],y+marker_shifts.get(i,(0,0))[1]) for i,(x,y) in enumerate(feet)]
    data=json.loads((FOLDER/"oracle.json").read_text(encoding="utf8"))["frames"]
    left=min([0]+[row["trim"][0]-anchor[i][0] for i,row in enumerate(data)])
    top=min([0]+[row["trim"][1]-anchor[i][1] for i,row in enumerate(data)])
    right=max([1]+[row["trim"][0]+row["trim"][2]-anchor[i][0] for i,row in enumerate(data)])
    bottom=max([1]+[row["trim"][1]+row["trim"][3]-anchor[i][1] for i,row in enumerate(data)])
    canvas=(right-left,bottom-top); origin=(-left,-top); expected=[]
    for i,row in enumerate(data):
        # Sheet cells come from a rigid 3x2 fixture design, so the oracle does
        # not resolve Aseprite frame rectangles, slice keys or anchor names.
        ax,ay=(i%3)*48+2,(i//3)*52+2
        x,y,w,h=row["trim"];crop=sheet.crop((ax,ay,ax+w,ay+h))
        assert hashlib.sha256(crop.tobytes()).hexdigest()==row["trim_rgba_sha256"]
        at=(x-anchor[i][0]-left,y-anchor[i][1]-top)
        dest=Image.new("RGBA",canvas);dest.paste(crop,at)
        mark=(origin[0]-marker_shifts.get(i,(0,0))[0],origin[1]-marker_shifts.get(i,(0,0))[1])
        assert dest.getpixel(mark)==(73,255,212,255)
        expected.append({"index":i,"paste":list(at),"rgba_sha256":hashlib.sha256(dest.tobytes()).hexdigest(),"marker":list(mark)})
    return {"origin":list(origin),"canvas":list(canvas),"frames":expected,"marker_rgba":[73,255,212,255],
            "tags":{"idle":[0,1,2],"depart":[5,4,3]},"durations":{"idle":[180,260,120],"depart":[210,145,95]}}
