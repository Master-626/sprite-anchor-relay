"""Assemble the cover from the original fixture and real browser capture, not a mockup."""
import base64
import io
import json
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright
from ui_acceptance import browser_path
ROOT=Path(__file__).resolve().parents[1]
def uri(im):
    b=io.BytesIO();im.save(b,format="PNG")
    return "data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
def make():
    media=ROOT/"docs/media";ex=ROOT/"examples/lantern-courier"
    sheet=json.loads((ex/"courier.json").read_bytes())
    atlas=Image.open(ex/"courier.png").convert("RGBA")
    images=[]
    for i in (3,4,5):
        r=sheet["frames"][i]["frame"]
        x,y,w,h=[r[k] for k in ("x","y","w","h")]
        images.append(uri(atlas.crop((x,y,x+w,y+h))))
    with Image.open(media/"review.png") as shot:
        plate=uri(shot.crop((252,278,819,664)))
    html="""<!doctype html><meta charset=utf-8><style>*{box-sizing:border-box}body{margin:0;background:#193c2e;color:#f7f0d8;font-family:Arial,sans-serif;width:1280px;height:640px;overflow:hidden;position:relative}
    header{position:absolute;top:28px;left:43px;right:43px;display:flex;justify-content:space-between;align-items:center;padding-bottom:15px;border-bottom:1px solid #8e9f83;font:600 16px Consolas,monospace;letter-spacing:.12em}header span{color:#d5ed8c}.title{position:absolute;top:98px;left:42px}h1{font:700 105px/.83 Georgia,serif;margin:0 0 27px;letter-spacing:-.07em}h1 span{color:#d5ee8a;font-size:80px;letter-spacing:-.07em}p{font-size:25px;line-height:1.18;margin:0;max-width:515px;letter-spacing:-.02em}.sample{position:absolute;left:47px;top:458px;width:534px;height:125px;border:1px solid #849880;display:flex;align-items:center;background:#234633;gap:16px}.sample img{height:100%;width:182px;object-fit:cover;object-position:50% 50%;}.sample b{font:600 13px Consolas,monospace;letter-spacing:.08em;display:block;color:#cbe77e}.sample em{font:22px Georgia,serif;display:block;margin:7px 0}.sample small{color:#d7deca}
    .card{position:absolute;left:633px;top:93px;width:606px;height:490px;background:#e9e9c6;color:#283c2a;overflow:hidden}.card:before{content:'';position:absolute;inset:43px 24px 54px;background:linear-gradient(90deg,transparent 96%,#d9dec1 96%),linear-gradient(0deg,transparent 96%,#d9dec1 96%);background-size:22px 22px}.meta{position:absolute;top:15px;left:19px;right:19px;display:flex;justify-content:space-between;font:600 13px Consolas,monospace;letter-spacing:.12em}.art{image-rendering:pixelated;position:absolute;bottom:61px;max-height:356px;width:auto;height:356px}.g1{left:54px;opacity:.14}.g2{left:118px;opacity:.24}.main{left:195px}.baseline{position:absolute;bottom:58px;left:22px;right:22px;border-top:2px dashed #9c653e}.stamp{position:absolute;bottom:12px;left:20px;right:20px;display:flex;justify-content:space-between;align-items:center;font:600 17px Georgia,serif}.stamp span{font:13px Consolas,monospace}.foot{position:absolute;bottom:19px;left:44px;right:44px;display:flex;justify-content:space-between;color:#c1d0b7;font:12px Consolas,monospace;letter-spacing:.12em}</style>
    <header><span>✣  SPRITE WORKSHOP</span><div>LOCAL TOOL &nbsp;/&nbsp; 01</div></header><div class=title><h1>Sprite<br><span>Anchor Relay</span></h1><p>Keep one point still through<br>an animation state change.</p></div>
    <div class=sample><img src="PLATE"><div><b>FROM THE LIVE STUDIO</b><em>Coordinate review</em><small>Aseprite JSON + PNG → Godot</small></div></div>
    <div class=card><div class=meta><span>MOTION STUDY</span><span>03 POSES</span></div><img class="art g1" src="ART1"><img class="art g2" src="ART2"><img class="art main" src="ART3"><div class=baseline></div><div class=stamp>Lantern Courier <span>ORIGINAL DEMO / DEPART</span></div></div>
    <div class=foot><span>REGISTRATION FIELD NOTES</span><span>FRAME-BY-FRAME HANDOFF</span></div>""".replace("PLATE",plate)
    for k,v in enumerate(images,1):html=html.replace("ART"+str(k),v)
    with sync_playwright() as pw:
        b=pw.chromium.launch(**browser_path());page=b.new_page(viewport={"width":1280,"height":640},device_scale_factor=1);page.set_content(html);page.locator("img").evaluate_all("a=>Promise.all(a.map(i=>i.decode()))");page.screenshot(path=str(media/"cover.png"));b.close()
if __name__=="__main__":make()
