"""Real local browser acceptance. Optional --media DIR records a silent walkthrough.
Requires Pillow, Playwright and Chromium. Recording additionally needs Playwright
FFmpeg plus ffmpeg (or imageio-ffmpeg); binary observations are not mocked.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from contextlib import contextmanager
from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/"examples/lantern-courier"
def sha(b): return hashlib.sha256(b).hexdigest()

@contextmanager
def server():
    proc=subprocess.Popen([sys.executable,"-u","serve.py","--port","0"],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    try:
        line=proc.stdout.readline().strip()
        m=re.search(r"http://127\.0\.0\.1:\d+/studio/$",line)
        if not m: raise RuntimeError("Server did not start: "+line)
        yield m[0]
    finally:
        proc.terminate()
        try: proc.wait(timeout=8)
        except subprocess.TimeoutExpired: proc.kill();proc.wait()

def browser_path():
    exe=os.environ.get("SPRITE_BROWSER_EXECUTABLE") or os.environ.get("CALBENCH_BROWSER_EXECUTABLE")
    if not exe and os.name=="nt":
        for f in ["C:/Program Files/Google/Chrome/Application/chrome.exe","C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"]:
            if Path(f).is_file():exe=f;break
    return {"executable_path":exe} if exe else {}

def download(page,button,dest):
    with page.expect_download() as d:page.locator(button).click()
    d.value.save_as(dest)
    assert dest.is_file() and dest.stat().st_size

def check(media,evidence):
    if evidence:evidence.mkdir(parents=True,exist_ok=True)
    j=(EX/"courier.json").read_bytes();p=(EX/"courier.png").read_bytes()
    oracle=json.loads((EX/"oracle.json").read_bytes())
    with tempfile.TemporaryDirectory() as tmp,server() as base,sync_playwright() as pw:
        temp=Path(tmp)
        browser=pw.chromium.launch(**browser_path())
        opts=dict(viewport={"width":1440,"height":960},device_scale_factor=1,accept_downloads=True)
        if media:
            media.mkdir(exist_ok=True,parents=True)
            opts.update(record_video_dir=str(temp/"capture"),record_video_size=opts["viewport"])
        ctx=browser.new_context(**opts);page=ctx.new_page();page.set_default_timeout(14000)
        def hold(ms):
            if media:page.wait_for_timeout(ms)
        def click(id):page.locator("#"+id).click()
        def use(id,v):
            with page.expect_response(lambda r:r.url.endswith("/api/plan") and r.status==200) as r:
                page.locator("#"+id).select_option(v)
            return r.value.json()
        def expect_frame(i):expect(page.locator("#ordinal")).to_contain_text("Frame #"+str(i).zfill(2)+" ·")
        def fetch_review(action):
            with page.expect_response(lambda r:r.url.endswith("/api/plan") and r.status==200) as r:action()
            return r.value.json()
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(base);expect_frame(0);expect(page.locator("#export")).to_be_disabled()
        expect(page.locator("#slice")).to_have_value("foot")
        expect(page.locator("#rows tr")).to_have_count(6)
        expect(page.locator("#sheetSize")).to_contain_text("144 × 104")
        hold(1400);click("next");expect_frame(1);hold(600)
        page.locator("#ghost").check();page.select_option("#tag","1");expect_frame(5)
        expect(page.locator("#timelineLabel")).to_contain_text("depart · reverse")
        assert page.locator("#strip button").evaluate_all("bs=>bs.map(b=>+b.dataset.index)")==oracle["intended_state_sequences"]["depart"]
        assert json.loads(page.locator("#rawTrack").get_attribute("data-points"))==[oracle["frames"][i]["foot"] for i in [5,4,3]]
        assert len(set(tuple(x) for x in json.loads(page.locator("#fixedTrack").get_attribute("data-points"))))==1
        assert page.locator("#rawTrack").evaluate("c=>c.toDataURL()")!=page.locator("#fixedTrack").evaluate("c=>c.toDataURL()")
        expect(page.locator("#rawDelta")).to_have_text("Δ from #01: -5, -3 px")
        expect(page.locator("#fixedDelta")).to_have_text("Δ from #01: 0, 0 px")
        if evidence:page.screenshot(path=str(evidence/"state-transition.png"))
        if media:page.screenshot(path=str(media/"transition.png"))
        hold(1300);click("next");expect_frame(4);hold(850);click("prev");expect_frame(5)
        page.locator("#ghost").uncheck()
        if media:page.evaluate("window.scrollTo(0,0)");page.screenshot(path=str(media/"review.png"),animations="disabled")
        page.select_option("#direction","-1");hold(800)
        page.locator("#ordinal").evaluate("""el=>{window.actualTicks=[];new MutationObserver(()=>window.actualTicks.push(el.textContent)).observe(el,{subtree:true,childList:true})}""")
        click("play")
        # Observe a real animation tick changing the selected source index.
        expect(page.locator("#ordinal")).not_to_contain_text("Frame #05");hold(1100);click("play");expect(page.locator("#play")).to_have_text("Play state")
        assert any("Frame #03" in q for q in page.evaluate("window.actualTicks")[:1]),page.evaluate("window.actualTicks")
        page.select_option("#direction","1")
        page.locator("#scrub").focus();page.keyboard.press("Home");expect_frame(5)
        page.evaluate("window.actualTicks=[]");click("play")
        expect(page.locator("#ordinal")).not_to_contain_text("Frame #05");click("play")
        assert "Frame #04" in page.evaluate("window.actualTicks")[0]
        page.locator("#scrub").focus();page.keyboard.press("End");expect_frame(3)
        page.locator("#approve").check();expect(page.locator("#export")).to_be_enabled()
        lamp=use("slice","lamp");expect(page.locator("#export")).to_be_disabled()
        assert lamp["source"]["json_sha256"]==sha(j) and lamp["frames"][3]["anchor"]==oracle["frames"][3]["lantern"]
        hold(850)
        foot=use("slice","foot");expect(page.locator("#dwell")).to_have_text(str(oracle["frames"][3]["duration_ms"])+" ms hold")
        assert foot["source"]["png_sha256"]==sha(p)
        # Sample the unique shoe color on both real canvases, not a status string:
        # source grid uses the oracle foot; baked grid uses the reviewed common origin.
        page.locator("#guides").uncheck();page.locator("#paths").uncheck()
        sample="""(c, a)=>{const W=Math.floor(c.getBoundingClientRect().width),H=Math.floor(c.getBoundingClientRect().height);
        const z0=Math.min((W-18)/a.max[0],(H-22)/a.max[1]),z=z0>=1?Math.floor(z0):z0;
        const x=Math.round((W-a.size[0]*z)/2)+(a.pt[0]+.5)*z,y=Math.round((H-a.size[1]*z)/2)+(a.pt[1]+.5)*z;return Array.from(c.getContext('2d').getImageData(Math.floor(x),Math.floor(y),1,1).data)}"""
        dims=oracle["source_size"];mx=[max(dims[i],foot["canvas"][i]) for i in range(2)]
        for plate,size,pt in [("raw",dims,oracle["frames"][3]["foot"]),("fixed",foot["canvas"],foot["origin"])]:
            assert page.locator("#"+plate).evaluate(sample,{"size":size,"pt":pt,"max":mx})==oracle["marker_rgba"],plate
        page.locator("#guides").check();page.locator("#paths").check();click("mappingGo");expect(page.locator("#mapping")).to_have_attribute("open","")
        hold(900);page.locator("#mapping summary").click();page.locator("#approve").check();hold(800)
        project=temp/"project.zip";download(page,"#export",project)
        expect(page.locator("#msg")).to_contain_text("project downloaded")
        with zipfile.ZipFile(project) as z:
            assert {"project.godot","Animations.tres","Main.tscn","handoff.json"}<=set(z.namelist())
            assert z.read("original/sheet.json")==j and z.read("original/sheet.png")==p
            assert any(x.startswith("frames/") and x.endswith(".png") for x in z.namelist()),z.namelist()
        hold(1000)
        # Finish the film with the actual source recovery, then exercise negatives unrecorded.
        page.locator("#recover summary").click();page.set_input_files("#recoverFile",project)
        back=temp/"recovered.zip";download(page,"#restore",back)
        expect(page.locator("#restoreStatus")).to_contain_text("Verified")
        hold(1200);ctx.close()
        if media:
            v=page.video.path();ff=shutil.which("ffmpeg")
            if not ff:
                import imageio_ffmpeg
                ff=imageio_ffmpeg.get_ffmpeg_exe()
            movie=media/"walkthrough.mp4"
            subprocess.run([ff,"-hide_banner","-loglevel","error","-y","-i",str(v),"-an","-c:v","libx264","-crf","19","-preset","fast","-threads","3","-pix_fmt","yuv420p","-movflags","+faststart",str(movie)],check=True)
            subprocess.run([ff,"-hide_banner","-loglevel","error","-i",str(movie),"-f","null","-"],check=True)
        # Independent fresh session: exact reverse, then missing early slice key.
        ctx=browser.new_context(viewport={"width":375,"height":820},accept_downloads=True,reduced_motion="reduce")
        page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(base);expect_frame(0)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        expect(page.locator("#still")).to_be_checked();expect(page.locator("#play")).to_be_disabled()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.matches(':focus-visible') && parseFloat(getComputedStyle(document.activeElement).outlineWidth)>=2")
        page.keyboard.press("Tab");expect(page.locator("#sourceToggle")).to_be_focused()
        page.keyboard.press("Enter");expect(page.locator("#import")).to_be_visible()
        page.keyboard.press("Enter");expect(page.locator("#import")).not_to_be_visible()
        page.locator("#prev").focus();page.keyboard.press("Tab");expect(page.locator("#next")).to_be_focused()
        page.keyboard.press("Enter");expect_frame(1)
        if evidence:page.screenshot(path=str(evidence/"mobile-keyboard-static.png"))
        page.locator("#still").uncheck();expect(page.locator("#play")).to_be_enabled()
        page.locator("#still").check();page.set_viewport_size({"width":320,"height":780})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        page.set_viewport_size({"width":375,"height":820})
        page.locator("#recover summary").click()
        page.set_input_files("#recoverFile",{"name":"incomplete.zip","mimeType":"application/zip","buffer":b"not a project"})
        click("restore");expect(page.locator("#restoreStatus")).to_contain_text("Recovery refused")
        page.set_input_files("#recoverFile",project);download(page,"#restore",back)
        with zipfile.ZipFile(back) as z:assert set(z.namelist())=={"sheet.png","sheet.json"} and z.read("sheet.json")==j and z.read("sheet.png")==p
        bad=json.loads(j);bad["meta"]["slices"][0]["keys"][0]["frame"]=1
        # Extra leading/trailing whitespace makes a reserialized original detectable.
        changed=b" \n"+json.dumps(bad,ensure_ascii=True,indent=1).encode()+b"\n\n"
        click("sourceToggle");page.set_input_files("#jsonFile",{"name":"late-pivot.json","mimeType":"application/json","buffer":changed});page.set_input_files("#pngFile",EX/"courier.png")
        click("load");expect(page.locator("#reviewState")).to_have_text("ACTION REQUIRED")
        missing=use("slice","foot")
        expect(page.locator("#msg")).to_contain_text("Frame 0")
        assert missing["frames"][0]["anchor"] is None and missing["canvas"] is None
        if evidence:page.screenshot(path=str(evidence/"missing-pivot.png"))
        expect(page.locator("#approve")).to_be_disabled();click("mappingGo")
        xp,yp=oracle["frames"][0]["foot"];page.fill("#ox",str(xp));page.fill("#oy",str(yp))
        fixed=fetch_review(lambda:click("setOverride"));expect(page.locator("#reviewState")).to_have_text("REVIEW OPEN")
        assert fixed["ready"] and fixed["frames"][0]["anchor_kind"]=="override" and fixed["overrides"]=={"0":[xp,yp]}
        page.locator("#approve").check();download(page,"#export",project)
        with zipfile.ZipFile(project) as z:assert z.read("original/sheet.json")==changed
        fetch_review(lambda:click("clearOverride"));expect(page.locator("#approve")).to_be_disabled();expect(page.locator("#export")).to_be_disabled()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        click("sourceToggle");page.set_input_files("#jsonFile",{"name":"broken.json","mimeType":"application/json","buffer":b"not-json"});click("load")
        expect(page.locator("#msg")).to_contain_text("Cannot open pair");expect(page.locator("#workspace")).not_to_be_visible()
        click("demo");expect(page.locator("#reviewState")).to_have_text("REVIEW OPEN")
        assert not errors,errors
        ctx.close();browser.close()
        return {"demo":foot["review_id"],"marker_rgba_on_both_plates":oracle["marker_rgba"],"reverse":oracle["intended_state_sequences"]["depart"],"uploaded_json_recovered_sha256":sha(j),"uploaded_png_recovered_sha256":sha(p),"late_pivot_override":fixed["overrides"],"mobile_widths":[375,320],"reduced_motion_default":True,"keyboard_visible_and_operable":True,"backwards_first_tick":3,"transition_delta_raw":[-5,-3],"transition_delta_baked":[0,0],"page_errors":errors}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--media",type=Path);ap.add_argument("--evidence",type=Path);args=ap.parse_args()
    print(json.dumps(check(args.media,args.evidence),indent=2))
