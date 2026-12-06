"""Exercise shipped CLI outside the checkout, including inverse and stale decisions."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path,PurePosixPath
def main():
    p=argparse.ArgumentParser();p.add_argument("--dist",type=Path,required=True);dist=p.parse_args().dist.resolve()
    sums={n:k for k,n in (line.split() for line in (dist/"SHA256SUMS.txt").read_text().splitlines())};assert len(sums)==3
    for n,h in sums.items():assert hashlib.sha256((dist/n).read_bytes()).hexdigest()==h
    with zipfile.ZipFile(dist/"lantern-courier-0.1.0.zip") as z:
        assert set(z.namelist()) == {"LICENSE","examples/README.md","examples/lantern-courier/courier.json","examples/lantern-courier/courier.png","examples/lantern-courier/oracle.json"}
        oracle=json.loads(z.read("examples/lantern-courier/oracle.json"))
        assert oracle["intended_tag_durations_ms"]["depart"] == [210,145,95]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        with zipfile.ZipFile(dist/"sprite-anchor-relay-0.1.0-workstation.zip") as z:
            assert z.testzip() is None
            for n in z.namelist():assert not PurePosixPath(n).is_absolute() and ".." not in PurePosixPath(n).parts and ":" not in n and "\\" not in n
            z.extractall(root)
        fx=root/"examples/lantern-courier";jf=fx/"courier.json";pf=fx/"courier.png"
        orig=(jf.read_bytes(),pf.read_bytes())
        def call(*args,ok=True):
            r=subprocess.run([sys.executable,str(root/"relay.py"),*map(str,args)],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            if (r.returncode==0)!=ok:raise RuntimeError(r.stdout.decode("utf8","replace")[-600:])
        call("review","--json",jf,"--png",pf,"--slice","foot","--out","plan.json")
        plan=json.loads((root/"plan.json").read_text(encoding="utf8"));assert plan["ready"] and len(plan["frames"])==6 and plan["canvas"]==[41,49] and plan["origin"]==[17,48]
        call("build","--json",jf,"--png",pf,"--review","plan.json","--out","godot.zip")
        with zipfile.ZipFile(root/"godot.zip") as z:assert {"Main.tscn","Animations.tres","project.godot","handoff.json"}<=set(z.namelist())
        call("build","--json",jf,"--png",pf,"--review","plan.json","--out","godot.zip",ok=False)
        jf.write_bytes(jf.read_bytes()+b"\n")
        call("build","--json",jf,"--png",pf,"--review","plan.json","--out","stale.zip",ok=False);assert not (root/"stale.zip").exists()
        jf.unlink();pf.unlink()
        call("restore","--project","godot.zip","--out","originals.zip")
        with zipfile.ZipFile(root/"originals.zip") as z:assert tuple(z.read(n) for n in ("sheet.json","sheet.png"))==orig
    print("SHIPPED WORKSTATION PASS: review, script-free project, stale refusal, no overwrite and exact source recovery")
if __name__=="__main__":main()
