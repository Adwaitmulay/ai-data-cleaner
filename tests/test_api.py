import io
from fastapi.testclient import TestClient
from app.main import app
import openpyxl
c = TestClient(app)
raw = open("data/sample_messy.csv", "rb").read()
r = c.post("/api/upload", files={"file": ("sample_messy.csv", raw, "text/csv")}); assert r.status_code == 200, r.text
sid = r.json()["session_id"]; print("upload rows/cols:", r.json()["rows"], r.json()["columns"])
a = c.post(f"/api/analyze/{sid}").json(); print("issues:", len(a["issues"]), "score:", a["score"])
ids = [i["id"] for i in a["issues"]]
assert c.get(f"/api/export/{sid}/csv").status_code == 400   # blocked before apply
rej = [i for i in ids if i.startswith("duplicate")]          # user rejects duplicate removal
rep = c.post(f"/api/apply/{sid}", json={"approved": [i for i in ids if i not in rej]}).json()
print("score:", rep["quality_score_before"], "->", rep["quality_score_after"], "| rejected:", rep["rejected"])
assert rep["records_after"] == rep["records_analyzed"]       # rejected dup removal => rows kept
cmp = c.get(f"/api/compare/{sid}?limit=5").json(); print("compare statuses:", [x["status"] for x in cmp["rows"]])
x = c.get(f"/api/export/{sid}/xlsx"); wb = openpyxl.load_workbook(io.BytesIO(x.content)); print("xlsx sheets:", wb.sheetnames)
assert c.get(f"/api/export/{sid}/csv").text.startswith("id,name")
assert "Quality score" in c.get(f"/api/export/{sid}/report").text
assert c.get(f"/api/export/{sid}/log").text.startswith("issue_id")
assert c.post("/api/analyze/nope").status_code == 404
assert c.post("/api/upload", files={"file": ("x.txt", b"a", "text/plain")}).status_code == 400
print("API OK")
