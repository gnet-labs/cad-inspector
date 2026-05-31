"""Persistence: SQLite metadata + per-upload file directory.

Layout under CAD_DATA_DIR (default /data):
    cad.db                  sqlite metadata
    uploads/<id>/original.<ext>
    uploads/<id>/drawing.dxf      (converted, == original if already dxf)
    uploads/<id>/annotated.png
    uploads/<id>/cleaned.dxf
    uploads/<id>/report.json
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid

DATA_DIR = os.environ.get("CAD_DATA_DIR", "/data")
UPLOADS_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "cad.db")


def init() -> None:
    os.makedirs(UPLOADS_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS uploads (
            id TEXT PRIMARY KEY,
            created_at REAL NOT NULL,
            filename TEXT NOT NULL,
            ext TEXT NOT NULL,
            tolerance REAL NOT NULL,
            status TEXT NOT NULL,          -- ok | error
            is_open INTEGER,
            findings INTEGER,
            counts TEXT,                   -- json
            error TEXT
        )
        """
    )
    con.commit()
    con.close()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def upload_dir(uid: str) -> str:
    d = os.path.join(UPLOADS_DIR, uid)
    os.makedirs(d, exist_ok=True)
    return d


def record(uid: str, filename: str, ext: str, tolerance: float, status: str,
           is_open: bool | None, findings: int | None, counts: dict | None,
           error: str | None) -> None:
    con = sqlite3.connect(DB_PATH)
    con.execute(
        "INSERT OR REPLACE INTO uploads VALUES (?,?,?,?,?,?,?,?,?,?)",
        (uid, time.time(), filename, ext, tolerance, status,
         None if is_open is None else int(is_open),
         findings, json.dumps(counts) if counts else None, error),
    )
    con.commit()
    con.close()


def get(uid: str) -> dict | None:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM uploads WHERE id=?", (uid,)).fetchone()
    con.close()
    if not row:
        return None
    d = dict(row)
    d["counts"] = json.loads(d["counts"]) if d["counts"] else {}
    return d


def history(limit: int = 100) -> list[dict]:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT * FROM uploads ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    con.close()
    out = []
    for row in rows:
        d = dict(row)
        d["counts"] = json.loads(d["counts"]) if d["counts"] else {}
        out.append(d)
    return out


def delete(uid: str) -> None:
    import shutil
    con = sqlite3.connect(DB_PATH)
    con.execute("DELETE FROM uploads WHERE id=?", (uid,))
    con.commit()
    con.close()
    shutil.rmtree(os.path.join(UPLOADS_DIR, uid), ignore_errors=True)
