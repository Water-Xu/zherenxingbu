# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import uuid
from copy import deepcopy

from app.criteria import DEFAULT_RULES

SEED_JOB_NAME = "AI 测试 / Agent 测试"
MAX_JOBS = 20
NAME_MAX = 40
JD_MAX = 8000
PREFS_MAX = 4000
RULES_MAX = 8000


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def empty_job(name: str = "新岗位") -> dict:
    return {
        "id": new_id(),
        "name": name,
        "jd": "",
        "prefs": "",
        "rules": "",
        "updated_at": "",
    }


def seed_job(rules: str = "") -> dict:
    job = empty_job(SEED_JOB_NAME)
    job["rules"] = (rules or DEFAULT_RULES).strip() or DEFAULT_RULES
    return job


def normalize_job(raw: dict) -> dict:
    job = empty_job()
    job_id = str(raw.get("id") or "").strip()
    if job_id:
        job["id"] = job_id[:32]
    name = str(raw.get("name") or "").strip() or "未命名岗位"
    job["name"] = name[:NAME_MAX]
    job["jd"] = str(raw.get("jd") or "")[:JD_MAX]
    job["prefs"] = str(raw.get("prefs") or "")[:PREFS_MAX]
    job["rules"] = str(raw.get("rules") or "")[:RULES_MAX]
    job["updated_at"] = str(raw.get("updated_at") or "")
    return job


def migrate_jobs(raw: dict) -> tuple:
    jobs_raw = raw.get("jobs") if isinstance(raw, dict) else None
    jobs = []
    if isinstance(jobs_raw, list):
        for item in jobs_raw:
            if isinstance(item, dict):
                jobs.append(normalize_job(item))
            if len(jobs) >= MAX_JOBS:
                break
    if jobs:
        last = str(raw.get("last_job_id") or "")
        if not any(item["id"] == last for item in jobs):
            last = jobs[0]["id"]
        return jobs, last
    old_rules = str(raw.get("rules") or "").strip()
    job = seed_job(old_rules)
    return [job], job["id"]


def job_by_id(jobs: list, job_id: str):
    for item in jobs:
        if item.get("id") == job_id:
            return item
    return jobs[0] if jobs else None


def has_rules(job: dict) -> bool:
    return bool(str((job or {}).get("rules") or "").strip())


def clone_jobs(jobs: list) -> list:
    return [deepcopy(item) for item in jobs]


def compose_score_prompt(rules: str, prefs: str) -> str:
    standard = (rules or "").strip()
    prefer = (prefs or "").strip()
    if not standard:
        return ""
    parts = ["【评分标准】", standard]
    if prefer:
        parts.extend(["", "【我们的偏好】", prefer])
    return "\n".join(parts)


def _upsert_pref_line(prefs: str, head: str, item: str) -> str:
    line = "%s%s" % (head, item)
    text = (prefs or "").strip()
    existing = [row.strip() for row in text.splitlines() if row.strip()]
    if any(row == line for row in existing):
        return text
    if any(row.startswith(head) and item == row.replace(head, "", 1).strip() for row in existing):
        return text
    if text:
        return (text + "\n" + line)[:PREFS_MAX]
    return line[:PREFS_MAX]


def _drop_pref_item(prefs: str, item: str) -> str:
    kept = []
    for row in (prefs or "").splitlines():
        if item and (item in row or tags_match_pref(item, row)):
            continue
        kept.append(row)
    return "\n".join(kept).strip()[:PREFS_MAX]


def positive_pref_item(item: str, kind: str = "miss") -> str:
    text = (item or "").strip()
    text = re.sub(r"^(必备|加分|不要|偏好)[:：\s]+", "", text).strip()
    for prefix in ("未提及及", "未提及", "未提到", "缺少", "没有", "未见", "未写", "未体现"):
        if text.startswith(prefix):
            rest = text[len(prefix) :].lstrip("了的 ")
            if rest:
                return ("不要%s" % rest) if kind == "bad" else ("需要有%s" % rest)
    if "本科" in text and any(token in text for token in ("不满足", "不符", "不够", "未达", "大专")):
        return "不要低于本科学历" if kind == "bad" else "需要本科学历"
    return text


_MUST_HEAD = re.compile(r"^(必备|必须|硬性)[:：\s]+")
_CORE_STRIP = re.compile(r"^(需要有|需要|应有|须有|具备|必须有|必须|有)")
_WEAK_TOKENS = {
    "经验",
    "使用",
    "能力",
    "需要",
    "具备",
    "实际",
    "相关",
    "以上",
    "要求",
    "工具",
    "编码",
    "开发",
    "项目",
    "流程",
}


def list_must_pref_items(prefs: str) -> list:
    items = []
    for row in (prefs or "").splitlines():
        line = row.strip()
        if not line:
            continue
        if _MUST_HEAD.match(line) or line.startswith("必备"):
            body = positive_pref_item(_MUST_HEAD.sub("", line).strip(), "miss")
            if body:
                items.append(body)
    return items


def pref_core(text: str) -> str:
    value = (text or "").strip()
    value = _MUST_HEAD.sub("", value)
    value = _CORE_STRIP.sub("", value)
    return value.strip()


def pref_tokens(text: str) -> set:
    found = set(re.findall(r"[A-Za-z][A-Za-z0-9+.#/-]{1,}|[\u4e00-\u9fff]{2,}", pref_core(text)))
    return {item for item in found if item not in _WEAK_TOKENS}


def tags_match_pref(tag: str, must: str) -> bool:
    left = pref_core(tag)
    right = pref_core(must)
    if not left or not right:
        return False
    if left in right or right in left:
        return True
    left_tokens = pref_tokens(tag)
    right_tokens = pref_tokens(must)
    if not left_tokens or not right_tokens:
        return False
    return bool(left_tokens & right_tokens)


def apply_must_fail_tags(result: dict, prefs: str) -> dict:
    current = result if isinstance(result, dict) else {}
    hits = [item for item in (current.get("hits") or []) if str(item).strip()]
    misses = [item for item in (current.get("misses") or []) if str(item).strip()]
    bad = [item for item in (current.get("blacklist") or []) if str(item).strip()]
    musts = list_must_pref_items(prefs)
    if not musts:
        current["hits"] = hits
        current["misses"] = misses
        current["blacklist"] = bad
        return current

    unmet = []
    for must in musts:
        if any(tags_match_pref(hit, must) for hit in hits):
            continue
        unmet.append(must)

    red = []
    seen = set()

    def add_red(text: str) -> None:
        key = pref_core(text) or text
        if not text or key in seen:
            return
        seen.add(key)
        red.append(text)

    for must in unmet:
        add_red(must)
    for item in bad:
        if any(tags_match_pref(item, must) for must in musts if must not in unmet):
            continue
        if any(tags_match_pref(item, must) for must in unmet):
            continue
        add_red(item)

    yellow = []
    for item in misses:
        if any(tags_match_pref(item, must) for must in musts):
            continue
        yellow.append(item)

    current["hits"] = hits
    current["misses"] = yellow
    current["blacklist"] = red
    return current


def apply_tag_feedback(job: dict, kind: str, item: str) -> tuple:
    current = dict(job or {})
    token = (item or "").strip()
    if not token:
        return current, False
    prefs = str(current.get("prefs") or "")
    if kind in ("hit", "miss"):
        token = positive_pref_item(token, kind)
        prefs = _upsert_pref_line(prefs, "必备：", token)
    elif kind == "bad":
        prefs = _drop_pref_item(prefs, token)
    else:
        return current, False
    changed = prefs != str(current.get("prefs") or "")
    current["prefs"] = prefs
    return current, changed
