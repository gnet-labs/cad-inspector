"""CAD Inspector — upload a DXF/DWG, get open entities circled."""
from __future__ import annotations

import json
import math
import os
import shutil
import traceback

import ezdxf
from fastapi import FastAPI, UploadFile, File, Form, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from . import storage, converter, geometry, detector, renderer, closer

app = FastAPI(title="CAD Inspector")
TEMPLATES = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))

ALLOWED_EXT = {".dxf", ".dwg"}
DEFAULT_TOLERANCE = 0.01


@app.on_event("startup")
def _startup() -> None:
    storage.init()


def _process(uid: str, original_path: str, ext: str, tolerance: float) -> dict:
    d = storage.upload_dir(uid)
    conv_dir = os.path.join(d, "_conv")
    dxf_src = converter.convert_to_dxf(original_path, conv_dir)

    drawing_dxf = os.path.join(d, "drawing.dxf")
    if os.path.abspath(dxf_src) != os.path.abspath(drawing_dxf):
        shutil.copy(dxf_src, drawing_dxf)
    shutil.rmtree(conv_dir, ignore_errors=True)

    doc = ezdxf.readfile(drawing_dxf)
    drawing = geometry.extract(doc)
    report = detector.detect(drawing, tolerance)

    renderer.render(drawing, report, os.path.join(d, "annotated.png"))

    diag = drawing.diagonal or 1.0
    close_tol = max(diag * 0.05, tolerance * 50)
    clean_summary = {}
    try:
        clean_summary = closer.close_gaps(drawing_dxf, os.path.join(d, "cleaned.dxf"), tolerance, close_tol)
    except Exception as e:  # cleaned DXF is best-effort
        clean_summary = {"error": str(e)}

    payload = report.as_dict()
    payload["source_filename"] = os.path.basename(original_path)
    payload["cleaned"] = clean_summary
    with open(os.path.join(d, "report.json"), "w") as fh:
        json.dump(payload, fh, indent=2)

    storage.record(uid, os.path.basename(original_path), ext, tolerance, "ok",
                   report.is_open, len(report.findings), report.counts, None)
    return payload


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return TEMPLATES.TemplateResponse(
        "index.html",
        {"request": request, "history": storage.history(), "default_tol": DEFAULT_TOLERANCE},
    )


@app.post("/analyze")
async def analyze(file: UploadFile = File(...), tolerance: float = Form(DEFAULT_TOLERANCE)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Upload a .dxf or .dwg.")
    if tolerance <= 0:
        tolerance = DEFAULT_TOLERANCE

    uid = storage.new_id()
    d = storage.upload_dir(uid)
    original = os.path.join(d, "original" + ext)
    with open(original, "wb") as fh:
        shutil.copyfileobj(file.file, fh)

    try:
        _process(uid, original, ext, tolerance)
    except Exception as e:
        traceback.print_exc()
        storage.record(uid, file.filename or "?", ext, tolerance, "error",
                       None, None, None, str(e))
    return RedirectResponse(f"/result/{uid}", status_code=303)


@app.post("/reanalyze/{uid}")
def reanalyze(uid: str, tolerance: float = Form(DEFAULT_TOLERANCE)):
    rec = storage.get(uid)
    if not rec:
        raise HTTPException(404, "Not found")
    d = storage.upload_dir(uid)
    original = os.path.join(d, "original" + rec["ext"])
    if not os.path.exists(original):
        raise HTTPException(404, "Original file missing")
    if tolerance <= 0:
        tolerance = DEFAULT_TOLERANCE
    try:
        _process(uid, original, rec["ext"], tolerance)
    except Exception as e:
        traceback.print_exc()
        storage.record(uid, rec["filename"], rec["ext"], tolerance, "error",
                       None, None, None, str(e))
    return RedirectResponse(f"/result/{uid}", status_code=303)


@app.get("/result/{uid}", response_class=HTMLResponse)
def result(request: Request, uid: str):
    rec = storage.get(uid)
    if not rec:
        raise HTTPException(404, "Not found")
    report = None
    rpath = os.path.join(storage.upload_dir(uid), "report.json")
    if os.path.exists(rpath):
        with open(rpath) as fh:
            report = json.load(fh)
    return TEMPLATES.TemplateResponse(
        "result.html",
        {"request": request, "rec": rec, "report": report, "default_tol": rec["tolerance"]},
    )


@app.get("/file/{uid}/{kind}")
def serve_file(uid: str, kind: str):
    d = storage.upload_dir(uid)
    mapping = {
        "annotated": ("annotated.png", "image/png"),
        "cleaned": ("cleaned.dxf", "application/dxf"),
        "report": ("report.json", "application/json"),
        "drawing": ("drawing.dxf", "application/dxf"),
    }
    if kind not in mapping:
        raise HTTPException(404, "Unknown file")
    name, media = mapping[kind]
    path = os.path.join(d, name)
    if not os.path.exists(path):
        raise HTTPException(404, "File not available")
    download = kind in ("cleaned", "report", "drawing")
    return FileResponse(path, media_type=media,
                        filename=f"{uid}-{name}" if download else None)


@app.post("/delete/{uid}")
def delete(uid: str):
    storage.delete(uid)
    return RedirectResponse("/", status_code=303)


@app.get("/api/report/{uid}")
def api_report(uid: str):
    rpath = os.path.join(storage.upload_dir(uid), "report.json")
    if not os.path.exists(rpath):
        raise HTTPException(404, "No report")
    with open(rpath) as fh:
        return JSONResponse(json.load(fh))


@app.get("/healthz")
def healthz():
    return {"ok": True, "oda": bool(shutil.which("ODAFileConverter"))}
