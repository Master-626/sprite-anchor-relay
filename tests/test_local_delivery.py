"""The HTTP adapter preserves bytes and applies the same review as the CLI."""
import base64
import io
import zipfile
from pathlib import Path
import pytest
from serve import dispatch
EX=Path(__file__).resolve().parents[1]/"examples"/"lantern-courier"
def test_http_review_decision_and_originals():
    j=(EX/"courier.json").read_bytes()+b" \n";p=(EX/"courier.png").read_bytes()
    def enc(b):
        return base64.b64encode(b).decode("ascii")
    body={"sheet_b64":enc(j),"atlas":enc(p)}
    assert dispatch("plan",body)["ready"] is False
    foot=dispatch("plan",dict(body,slice="foot"));assert foot["ready"]
    obj=dispatch("export",dict(body,review=foot))
    back=dispatch("restore",{"project":obj["data"]})
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(back["data"]))) as z:
        assert (z.read("sheet.json"),z.read("sheet.png"))==(j,p)
    with pytest.raises(ValueError):
        dispatch("export",dict(body,sheet_b64=enc(j+b"\n"),review=foot))
def test_http_refuses_incomplete_and_unknown_operations():
    with pytest.raises(ValueError):dispatch("plan",{})
    with pytest.raises(ValueError):dispatch("restore",{"project":""})
    with pytest.raises(ValueError):dispatch("apply",{})
