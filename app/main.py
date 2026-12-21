import io, os, uuid, json, csv
from typing import List
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import Response, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import PatternFill
from . import engine, ai

app = FastAPI(title="AI Data Cleaning Assistant")
SESS = {}  # sid -> state (in-memory)
DATA_DIR = os.environ.get("DATA_DIR", "/tmp/cleaner_sessions")
MAX_BYTES = 10 * 1024 * 1024


class ApplyBody(BaseModel):
    approved: List[str]  # issue ids the user approved; everything else is rejected


def get(sid):
    if sid not in SESS:
        raise HTTPException(404, "Session not found. Upload the file again.")
    return SESS[sid]


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    if not file.filename.lower().endswith((".csv", ".xlsx", ".xlsm")):
        raise HTTPException(400, "Only CSV or XLSX files are supported.")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File too large (max 10 MB).")
    try:
        df = engine.load_file(data, file.filename)
    except Exception as e:
        raise HTTPException(400, f"Could not read file: {e}")
    sid = uuid.uuid4().hex[:12]
    os.makedirs(f"{DATA_DIR}/{sid}", exist_ok=True)
    with open(f"{DATA_DIR}/{sid}/original_{os.path.basename(file.filename)}", "wb") as f:  # original kept untouched
        f.write(data)
    SESS[sid] = {"df": df, "filename": file.filename, "analysis": None, "clean": None, "result": None, "report": None}
    return {"session_id": sid, "filename": file.filename, **engine.summary(df)}


@app.post("/api/analyze/{sid}")
def analyze(sid: str):
    s = get(sid)
    s["analysis"] = engine.analyze(s["df"])
    out = engine.public(s["analysis"])
    out["issues"], out["ai_source"] = ai.explain(out["issues"])
    return out


@app.post("/api/apply/{sid}")
def apply(sid: str, body: ApplyBody):
    s = get(sid)
    if not s["analysis"]:
        raise HTTPException(400, "Run analyze first.")
    known = {i["id"] for i in s["analysis"]["issues"]}
    bad = [a for a in body.approved if a not in known]
    if bad:
        raise HTTPException(400, f"Unknown issue ids: {bad}")
    s["clean"], s["result"] = engine.apply_cleaning(s["df"], s["analysis"], body.approved)
    s["report"] = engine.build_report(s["df"], s["analysis"], s["clean"], s["result"])
    s["report"]["approved"] = body.approved
    s["report"]["rejected"] = sorted(known - set(body.approved))
    with open(f"{DATA_DIR}/{sid}/change_log.json", "w") as f:
        json.dump(s["result"]["log"], f, indent=1)
    return s["report"]


@app.get("/api/compare/{sid}")
def compare(sid: str, offset: int = 0, limit: int = 200):
    s = get(sid)
    if s["clean"] is None:
        raise HTTPException(400, "Apply cleaning first.")
    df, clean, res = s["df"], s["clean"], s["result"]
    changed = {}
    for l in res["log"]:
        changed.setdefault(l["row"], []).append(l["column"])
    manual = {}
    for m in res["manual_review"]:
        manual.setdefault(m["row"], []).append(m["column"])
    flags = {}
    for m in res["outlier_flags"]:
        flags.setdefault(m["row"], []).append(m["column"])
    rows = []
    for i in df.index[offset:offset + limit]:
        r = i + 1
        rows.append({"row": r, "original": df.loc[i].to_dict(),
                     "cleaned": clean.loc[i].to_dict() if i in clean.index else None,
                     "status": "removed_duplicate" if i not in clean.index else "modified" if r in changed else "unchanged",
                     "changed_columns": changed.get(r, []), "manual_review_columns": manual.get(r, []),
                     "outlier_columns": flags.get(r, [])})
    return {"total_rows": len(df), "offset": offset, "columns": list(df.columns), "rows": rows,
            "removed_duplicates": res["removed_duplicates"], "manual_review": res["manual_review"],
            "unresolved": s["report"]["unresolved_issues"]}


def _done(sid):
    s = get(sid)
    if s["clean"] is None:
        raise HTTPException(400, "Apply cleaning first.")
    return s


@app.get("/api/export/{sid}/csv")
def export_csv(sid: str):
    s = _done(sid)
    return Response(s["clean"].to_csv(index=False), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="cleaned_dataset.csv"'})


@app.get("/api/export/{sid}/xlsx")
def export_xlsx(sid: str):
    s = _done(sid)
    clean, res = s["clean"], s["result"]
    wb = Workbook(); ws = wb.active; ws.title = "Cleaned"
    ws.append(list(clean.columns))
    for row in clean.itertuples(index=False):
        ws.append(list(row))
    yellow, red, blue = (PatternFill("solid", fgColor=c) for c in ("FFF59D", "FFCDD2", "BBDEFB"))
    cols = {c: j + 1 for j, c in enumerate(clean.columns)}
    pos = {idx + 1: k + 2 for k, idx in enumerate(clean.index)}  # original row no -> excel row
    for l in res["log"]:
        if l["row"] in pos: ws.cell(pos[l["row"]], cols[l["column"]]).fill = yellow
    for m in res["manual_review"]:
        if m["row"] in pos: ws.cell(pos[m["row"]], cols[m["column"]]).fill = red
    for m in res["outlier_flags"]:
        if m["row"] in pos: ws.cell(pos[m["row"]], cols[m["column"]]).fill = blue
    for name, items, keys in (("Change Log", res["log"], ["issue_id", "row", "column", "old", "new", "action"]),
                              ("Manual Review", res["manual_review"], ["row", "column", "value", "issue", "reason"]),
                              ("Outlier Flags", res["outlier_flags"], ["row", "column", "value", "reason"])):
        w = wb.create_sheet(name); w.append(keys)
        for it in items: w.append([it[k] for k in keys])
    w = wb.create_sheet("Legend")
    for line in (["Yellow", "value changed by approved cleaning"], ["Red", "needs manual review"], ["Blue", "outlier (flagged, not removed)"]):
        w.append(line)
    buf = io.BytesIO(); wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="cleaned_dataset.xlsx"'})


@app.get("/api/export/{sid}/report")
def export_report(sid: str):
    s = _done(sid); r = s["report"]
    L = ["DATA CLEANING REPORT", "=" * 40, f"File: {s['filename']}",
         f"Records analyzed: {r['records_analyzed']}  |  Records after cleaning: {r['records_after']}",
         f"Total issues detected: {r['total_issues_detected']}",
         f"Missing: {r['missing_values']}  Duplicates: {r['duplicate_records']}  Invalid: {r['invalid_values']}",
         f"Records corrected: {r['records_corrected']}  |  Needing manual review: {r['records_manual_review']}  |  Outliers flagged: {r['outliers_flagged']}",
         f"Quality score: {r['quality_score_before']} -> {r['quality_score_after']}", f"Formula: {r['score_formula']}", "",
         "Issues by type:"] + [f"  {k}: {v}" for k, v in r["issues_by_type"].items()] + \
        ["", "Approved: " + ", ".join(r["approved"] or ["-"]), "Rejected: " + ", ".join(r["rejected"] or ["-"]),
         "", "Unresolved after cleaning:"] + [f"  {u['id']}: {u['count']}" for u in r["unresolved_issues"]] + \
        ["", "Original file was never modified; all changes applied to a copy (see change log)."]
    return Response("\n".join(L), media_type="text/plain",
                    headers={"Content-Disposition": 'attachment; filename="cleaning_report.txt"'})


@app.get("/api/export/{sid}/log")
def export_log(sid: str):
    s = _done(sid)
    out = io.StringIO(); w = csv.DictWriter(out, ["issue_id", "row", "column", "old", "new", "action"])
    w.writeheader(); w.writerows(s["result"]["log"])
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="change_log.csv"'})


@app.get("/health")
def health():
    return {"ok": True}


if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")

    @app.get("/")
    def home():
        p = "static/index.html"
        return FileResponse(p) if os.path.exists(p) else {"message": "API running. Frontend comes in step 3."}
