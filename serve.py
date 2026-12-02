"""Local interactive review. Source JSON and PNG travel only to a loopback process."""
from pathlib import Path
import json
from local_http import b64,read_b64,serve
from anchor_relay.core import analyze,build,restore
def dispatch(action,body):
    if action=="restore":
        return {"filename":"recovered-sources.zip","data":b64(restore(read_b64(body.get("project"),16*1024*1024)))}
    if action not in ("plan","export"):raise ValueError("Unknown operation")
    if "sheet_b64" in body:
        source=read_b64(body["sheet_b64"],1024*1024)
    elif isinstance(body.get("sheet"),str):
        source=read_b64(body["sheet"],1024*1024)
    else:
        raise ValueError("Provide the original JSON file bytes (sheet_b64); do not reserialize the input.")
    png=read_b64(body.get("atlas"),8*1024*1024)
    if action=="plan":
        return analyze(source,png,body.get("slice") or None,body.get("overrides") or {})
    report=body.get("review")
    if not isinstance(report,dict):raise ValueError("Export needs the complete reviewed snapshot")
    return {"filename":"sprite-anchor-project.zip","data":b64(build(source,png,report))}
if __name__=="__main__":serve(Path(__file__).resolve().parent,dispatch,"Sprite Anchor Relay",8767)
