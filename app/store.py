# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from typing import Any

from app.config import appdata_dir
from app.jobs import PREFS_MAX

STATUS_CONSIDERING = "considering"
STATUS_INTERVIEW = "interview"
STATUS_PASSED = "passed"
STATUS_REJECTED = "rejected"

STATUS_LABELS = (
    (STATUS_CONSIDERING, "考虑中"),
    (STATUS_INTERVIEW, "已约面试"),
    (STATUS_PASSED, "面试通过"),
    (STATUS_REJECTED, "不合适"),
)
STATUS_ORDER = {
    STATUS_CONSIDERING: 0,
    STATUS_INTERVIEW: 1,
    STATUS_PASSED: 2,
    STATUS_REJECTED: 3,
}

_PHONE_RE = re.compile(r"(?:\+?86[-\s]?)?(1[3-9]\d{9})")
_EMPTY_NAMES = ("", "姓名看不清", "未知", "unknown", "未识别")
_SORTS = {
    "time_desc": "updated_at DESC, id DESC",
    "time_asc": "updated_at ASC, id ASC",
    "score_desc": "score DESC, updated_at DESC",
    "score_asc": "score ASC, updated_at DESC",
    "status": "CASE status WHEN 'considering' THEN 0 WHEN 'interview' THEN 1 WHEN 'passed' THEN 2 WHEN 'rejected' THEN 3 ELSE 9 END, updated_at DESC",
}


def db_path() -> str:
    return os.path.join(appdata_dir(), "progress.db")


def resumes_dir() -> str:
    path = os.path.join(appdata_dir(), "resumes")
    os.makedirs(path, exist_ok=True)
    return path


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    _ensure(conn)
    return conn


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            job_name TEXT,
            name TEXT,
            name_key TEXT NOT NULL,
            phone TEXT,
            school TEXT,
            years TEXT,
            score INTEGER,
            result_json TEXT,
            resume_path TEXT,
            status TEXT NOT NULL DEFAULT 'considering',
            reject_reason TEXT,
            scored_at TEXT,
            updated_at TEXT
        )
        """
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_candidates_job_name ON candidates(job_id, name_key)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_phone ON candidates(phone)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates(status)")
    conn.commit()


def now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def extract_phone(*texts: Any) -> str:
    for item in texts:
        match = _PHONE_RE.search(str(item or ""))
        if match:
            return match.group(1)
    return ""


def name_key(name: str, phone: str = "") -> str:
    cleaned = re.sub(r"\s+", "", (name or "").strip()).lower()
    if cleaned and cleaned not in _EMPTY_NAMES:
        return cleaned[:80]
    digits = re.sub(r"\D", "", phone or "")
    if digits:
        return "tel:" + digits[-11:]
    return ""


def status_label(code: str) -> str:
    for key, label in STATUS_LABELS:
        if key == code:
            return label
    return "考虑中"


def _row_to_dict(row) -> dict:
    data = dict(row)
    try:
        data["result"] = json.loads(data.get("result_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        data["result"] = {}
    return data


def upsert_score(payload: dict) -> dict:
    job_id = str(payload.get("job_id") or "").strip()
    name = str(payload.get("name") or "").strip()
    phone = extract_phone(payload.get("phone"), payload.get("summary"), name)
    key = name_key(name, phone)
    if not key:
        key = "anon-%s" % int(time.time() * 1000)
    stamp = now_text()
    conn = connect()
    existing = conn.execute(
        "SELECT id, status, reject_reason, resume_path FROM candidates WHERE job_id=? AND name_key=?",
        (job_id, key),
    ).fetchone()
    keep_status = existing["status"] if existing else STATUS_CONSIDERING
    keep_reason = existing["reject_reason"] if existing else ""
    fields = {
        "job_id": job_id,
        "job_name": str(payload.get("job_name") or ""),
        "name": name or "姓名看不清",
        "name_key": key,
        "phone": phone or str(payload.get("phone") or "").strip(),
        "school": str(payload.get("school") or ""),
        "years": "" if payload.get("years") in (None, "") else str(payload.get("years")),
        "score": int(payload.get("score") or 0),
        "result_json": json.dumps(payload.get("result") or {}, ensure_ascii=False),
        "resume_path": str(payload.get("resume_path") or ""),
        "status": keep_status,
        "reject_reason": keep_reason or "",
        "scored_at": stamp,
        "updated_at": stamp,
    }
    if existing and not fields["resume_path"]:
        fields["resume_path"] = existing["resume_path"] or ""
    if existing:
        conn.execute(
            """
            UPDATE candidates SET
                job_name=:job_name, name=:name, phone=:phone, school=:school, years=:years,
                score=:score, result_json=:result_json, resume_path=:resume_path,
                scored_at=:scored_at, updated_at=:updated_at
            WHERE id=:id
            """,
            dict(fields, id=existing["id"]),
        )
        row_id = existing["id"]
    else:
        conn.execute(
            """
            INSERT INTO candidates (
                job_id, job_name, name, name_key, phone, school, years, score,
                result_json, resume_path, status, reject_reason, scored_at, updated_at
            ) VALUES (
                :job_id, :job_name, :name, :name_key, :phone, :school, :years, :score,
                :result_json, :resume_path, :status, :reject_reason, :scored_at, :updated_at
            )
            """,
            fields,
        )
        row_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.commit()
    row = conn.execute("SELECT * FROM candidates WHERE id=?", (row_id,)).fetchone()
    conn.close()
    return _row_to_dict(row)


def list_candidates(job_id: str = "", keyword: str = "", sort: str = "time_desc") -> list:
    order = _SORTS.get(sort) or _SORTS["time_desc"]
    sql = "SELECT * FROM candidates WHERE 1=1"
    args = []
    if job_id:
        sql += " AND job_id=?"
        args.append(job_id)
    needle = (keyword or "").strip()
    if needle:
        sql += " AND (name LIKE ? OR phone LIKE ? OR name_key LIKE ?)"
        like = "%%%s%%" % needle
        args.extend([like, like, like])
    sql += " ORDER BY %s" % order
    conn = connect()
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    return [_row_to_dict(row) for row in rows]


def get_candidate(row_id: int):
    conn = connect()
    row = conn.execute("SELECT * FROM candidates WHERE id=?", (int(row_id),)).fetchone()
    conn.close()
    return _row_to_dict(row) if row else None


def delete_candidates(row_ids) -> int:
    ids = []
    seen = set()
    for raw in row_ids or []:
        try:
            rid = int(raw)
        except (TypeError, ValueError):
            continue
        if rid <= 0 or rid in seen:
            continue
        seen.add(rid)
        ids.append(rid)
    if not ids:
        return 0
    root = os.path.abspath(resumes_dir())
    conn = connect()
    paths = []
    for rid in ids:
        row = conn.execute("SELECT resume_path FROM candidates WHERE id=?", (rid,)).fetchone()
        if row and row["resume_path"]:
            paths.append(str(row["resume_path"] or ""))
        conn.execute("DELETE FROM candidates WHERE id=?", (rid,))
    conn.commit()
    conn.close()
    for path in paths:
        _purge_resume(path, root)
    return len(ids)


def _purge_resume(path: str, root: str) -> None:
    target = os.path.abspath((path or "").strip())
    if not target.startswith(root + os.sep) and target != root:
        return
    folder = os.path.dirname(target)
    try:
        if os.path.isdir(folder) and (folder.startswith(root + os.sep) or folder == root):
            import shutil

            shutil.rmtree(folder, ignore_errors=True)
            parent = os.path.dirname(folder)
            if parent.startswith(root + os.sep) and not os.listdir(parent):
                os.rmdir(parent)
            return
        if os.path.isfile(target):
            os.remove(target)
    except OSError:
        return


def update_status(row_id: int, status: str, reason: str = "") -> dict:
    code = status if status in STATUS_ORDER else STATUS_CONSIDERING
    conn = connect()
    conn.execute(
        "UPDATE candidates SET status=?, reject_reason=?, updated_at=? WHERE id=?",
        (code, (reason or "").strip(), now_text(), int(row_id)),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM candidates WHERE id=?", (int(row_id),)).fetchone()
    conn.close()
    return _row_to_dict(row) if row else {}


def save_resume_bundle(pages: list, pdf_path: str, job_id: str, key: str) -> str:
    folder = os.path.join(resumes_dir(), (job_id or "job")[:32], (key or "unknown")[:80])
    os.makedirs(folder, exist_ok=True)
    if pdf_path and os.path.isfile(pdf_path):
        dest = os.path.join(folder, os.path.basename(pdf_path))
        try:
            import shutil

            shutil.copy2(pdf_path, dest)
            return dest
        except OSError:
            return pdf_path
    saved = ""
    for index, pixmap in enumerate(pages or [], start=1):
        if pixmap is None or pixmap.isNull():
            continue
        dest = os.path.join(folder, "page_%s.jpg" % index)
        pixmap.save(dest, "JPG", 85)
        if not saved:
            saved = dest
    return saved or folder


def open_path(path: str) -> bool:
    target = (path or "").strip()
    if not target:
        return False
    if not os.path.exists(target):
        return False
    try:
        os.startfile(target)  # type: ignore[attr-defined]
        return True
    except OSError:
        return False


def clip_prefs(text: str) -> str:
    return (text or "").strip()[:PREFS_MAX]


def _clip_line(text: str, limit: int) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip("，,。；; ") + "…"


def format_brief(result: dict, include_summary: bool = True) -> str:
    data = result or {}
    blocks = []
    summary = _clip_line(str(data.get("summary") or ""), 40)
    if include_summary and summary:
        blocks.append("简介\n%s" % summary)
    for title, key, fallback in (("优点", "pros", "hits"), ("缺点", "cons", "misses")):
        items = []
        source = data.get(key) or data.get(fallback) or []
        for item in source:
            line = _clip_line(str(item), 18)
            if line:
                items.append(line)
            if len(items) >= 3:
                break
        if items:
            blocks.append("%s\n%s" % (title, "\n".join("· %s" % item for item in items)))
    return "\n\n".join(blocks)
