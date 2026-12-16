# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import re
import ssl
import time
import urllib.error
import urllib.request
from typing import Any

from app.applog import write as log_write
from app.jobs import apply_must_fail_tags, compose_score_prompt, positive_pref_item
from app.netssl import open_https
from app.runtime import credentials


class AnalyzeError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _error_text(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read().decode("utf-8", "replace")
    except Exception:
        return ""
    message = ""
    try:
        data = json.loads(raw) if raw else {}
    except (json.JSONDecodeError, ValueError):
        data = {}
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            message = str(err.get("message") or "")
        elif isinstance(err, str):
            message = err
        if not message:
            message = str(data.get("message") or "")
    if not message:
        message = raw
    message = re.sub(r"\s+", " ", message).strip()
    return message[:180]


def _friendly_http_error(exc: urllib.error.HTTPError, detail: str = "") -> str:
    low = (detail or "").lower()
    if exc.code in (401, 403):
        return "密钥不对，或这个接口拒绝了。"
    if exc.code == 429:
        return "打分有点挤，等半分钟再试。"
    if exc.code >= 500:
        return "打分服务在抽风，稍后再试。"
    if exc.code == 404:
        return "接口地址不对。API 填到 /v1 为止，不要自己加 chat/completions。"
    if any(word in low for word in ("image", "vision", "multimodal", "image_url")):
        return "这个模型不能看图。换成能看简历图的模型再试。"
    if detail:
        return "接口没接受：%s" % detail[:80]
    return "这次没有跑完，再试一次。"


def _plain_payload(data: dict) -> dict:
    kept = {}
    for key in ("model", "temperature", "max_tokens", "messages"):
        if key in data:
            kept[key] = data[key]
    return kept


def _strip_fences(text: str) -> str:
    raw = (text or "").strip()
    raw = (
        raw.replace("｛", "{")
        .replace("｝", "}")
        .replace("［", "[")
        .replace("］", "]")
        .replace("“", '"')
        .replace("”", '"')
    )
    blocks = re.findall(r"```(?:json)?\s*([\s\S]*?)```", raw)
    if blocks:
        return blocks[-1].strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    return raw.strip()


def _slice_braces(raw: str) -> str:
    start = raw.find("{")
    if start < 0:
        return ""
    depth = 0
    in_str = False
    esc = False
    for index, char in enumerate(raw[start:], start=start):
        if in_str:
            if esc:
                esc = False
            elif char == "\\":
                esc = True
            elif char == '"':
                in_str = False
            continue
        if char == '"':
            in_str = True
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return raw[start : index + 1]
    extra = raw.count("{") - raw.count("}")
    if extra > 0:
        return raw[start:] + ("}" * extra)
    return raw[start:]


def _loads_relaxed(blob: str) -> Any:
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        fixed = re.sub(r",\s*([}\]])", r"\1", blob)
        return json.loads(fixed)


def _parse_json(text: str) -> dict[str, Any]:
    raw = _strip_fences(text)
    candidates = [_slice_braces(raw), raw]
    for blob in candidates:
        if not blob or "{" not in blob:
            continue
        try:
            data = _loads_relaxed(blob)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise AnalyzeError("没打出分，再试一次")


def _loose_score_result(text: str) -> dict[str, Any]:
    raw = text or ""
    score = None
    for pattern in (
        r'"score"\s*:\s*(\d{1,3})',
        r"score\s*[:=]\s*(\d{1,3})",
        r"分数\s*[：:]\s*(\d{1,3})",
        r"(\d{1,3})\s*分",
    ):
        match = re.search(pattern, raw, re.IGNORECASE)
        if match:
            score = _clamp_score(match.group(1))
            break
    if score is None:
        raise AnalyzeError("没打出分，再试一次")

    def _field(*names: str) -> str:
        for name in names:
            match = re.search(r"(?:\"%s\"|%s)\s*[:=：]\s*[\"']?([^\n\"']+)" % (name, name), raw)
            if match:
                return match.group(1).strip()
        return ""

    return {
        "score": score,
        "name": _field("name", "姓名"),
        "phone": _field("phone", "手机", "电话"),
        "school": _field("school", "学校"),
        "years": _field("years", "年限"),
        "summary": _field("summary", "总结", "结论"),
        "hits": _loose_list(raw, "hits", "命中"),
        "misses": _loose_list(raw, "misses", "缺少"),
        "blacklist": _loose_list(raw, "blacklist", "黑名单"),
        "pros": _loose_list(raw, "pros", "优点"),
        "cons": _loose_list(raw, "cons", "缺点"),
        "reasons": [],
        "subscores": {
            "keyword": _loose_sub(raw, "keyword"),
            "depth": _loose_sub(raw, "depth"),
            "robustness": _loose_sub(raw, "robustness"),
            "background": _loose_sub(raw, "background"),
        },
    }


def _loose_list(raw: str, *names: str) -> list[str]:
    for name in names:
        match = re.search(r'(?:"%s"|%s)\s*[:=：]\s*\[(.*?)\]' % (re.escape(name), re.escape(name)), raw, re.S)
        if not match:
            continue
        items = re.findall(r'"([^"]+)"', match.group(1))
        if items:
            return [item.strip() for item in items if item.strip()]
    return []


def _loose_sub(raw: str, name: str) -> int:
    match = re.search(r'"%s"\s*:\s*(\d{1,3})' % re.escape(name), raw)
    return _clamp_score(match.group(1)) if match else 0


def _clamp_score(value: Any) -> int:
    try:
        score = int(round(float(value)))
    except (TypeError, ValueError):
        score = 0
    return max(0, min(100, score))


def _as_str_list(value: Any) -> list[str]:
    if isinstance(value, str):
        parts = re.split(r"[；;、\n|/]+", value)
        return [item.strip() for item in parts if item.strip()]
    if isinstance(value, dict):
        value = list(value.values())
    if not isinstance(value, list):
        return []
    items: list[str] = []
    for item in value:
        text = str(item).strip()
        if text:
            items.append(text)
    return items


def normalize_result(data: dict[str, Any], prefs: str = "") -> dict[str, Any]:
    subs = data.get("subscores") if isinstance(data.get("subscores"), dict) else {}
    years = data.get("years")
    try:
        years_n = int(years) if years not in (None, "") else None
    except (TypeError, ValueError):
        years_n = None
    result = {
        "score": _clamp_score(data.get("score")),
        "name": str(data.get("name") or "").strip(),
        "phone": str(data.get("phone") or "").strip(),
        "school": str(data.get("school") or "").strip(),
        "years": years_n,
        "summary": str(data.get("summary") or "").strip(),
        "hits": [positive_pref_item(item, "hit") for item in _as_str_list(data.get("hits"))],
        "misses": [positive_pref_item(item, "miss") for item in _as_str_list(data.get("misses"))],
        "blacklist": [positive_pref_item(item, "miss") for item in _as_str_list(data.get("blacklist"))],
        "pros": _as_str_list(data.get("pros") or data.get("优点")),
        "cons": _as_str_list(data.get("cons") or data.get("缺点")),
        "reasons": _as_str_list(data.get("reasons")),
        "subscores": {
            "keyword": _clamp_score(subs.get("keyword")),
            "depth": _clamp_score(subs.get("depth")),
            "robustness": _clamp_score(subs.get("robustness")),
            "background": _clamp_score(subs.get("background")),
        },
    }
    apply_must_fail_tags(result, prefs)
    if not result["pros"] and result["hits"]:
        result["pros"] = result["hits"][:3]
    if not result["cons"]:
        result["cons"] = (result["blacklist"] or result["misses"])[:3]
    return result


def _thin_brief(result: dict[str, Any]) -> bool:
    return not result.get("pros") and not result.get("cons")


_THINK_BLOCK = re.compile(
    r"<think\b[^>]*>[\s\S]*?</think>|<thinking\b[^>]*>[\s\S]*?</thinking>",
    re.IGNORECASE,
)


def _strip_think(text: str) -> str:
    cleaned = _THINK_BLOCK.sub("", text or "")
    cleaned = re.sub(r"(?is)^\s*(?:thinking|reasoning|思考过程)[:：]\s*", "", cleaned)
    return cleaned.strip()


def _content_from_envelope(envelope: dict[str, Any]) -> str:
    error = envelope.get("error")
    if isinstance(error, dict):
        raise AnalyzeError("没有结果，再试一次")
    choices = envelope.get("choices") or []
    if not choices:
        raise AnalyzeError("没有结果，再试一次")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, list):
        parts = []
        for item in content:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("type") or "text").lower()
            if kind in ("reasoning", "thinking", "thought"):
                continue
            if kind in ("text", "output_text") or item.get("text"):
                parts.append(str(item.get("text") or ""))
        content = "".join(parts)
    if isinstance(content, str):
        content = _strip_think(content)
        if content:
            return content
    raise AnalyzeError("没有结果，再试一次")


def _post_chat(
    messages: list,
    timeout: int = 90,
    max_tokens: int = 4096,
    temperature: float = 0.2,
) -> str:
    creds = credentials()
    api_key = creds.get("api_key")
    base_url = creds.get("base_url")
    model = creds.get("model")
    if not api_key or not base_url or not model:
        raise AnalyzeError("打分服务连不上，找技术看一下")
    started = time.time()
    log_write("ai", "post model=%s" % model)
    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": messages,
        "enable_thinking": False,
        "thinking": {"type": "disabled"},
        "chat_template_kwargs": {"enable_thinking": False},
    }

    def _send(data: dict) -> tuple:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            "%s/chat/completions" % base_url,
            data=body,
            method="POST",
            headers={
                "Authorization": "Bearer %s" % api_key,
                "Content-Type": "application/json",
            },
        )
        with open_https(request, timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            code = int(getattr(response, "status", 200) or 200)
        return raw, code

    try:
        raw, code = _send(payload)
    except urllib.error.HTTPError as exc:
        detail = _error_text(exc)
        if exc.code != 400:
            log_write("ai", "http %s %sms" % (exc.code, int((time.time() - started) * 1000)))
            raise AnalyzeError(_friendly_http_error(exc, detail)) from exc
        try:
            raw, code = _send(_plain_payload(payload))
        except urllib.error.HTTPError as again:
            detail = _error_text(again) or detail
            low = detail.lower()
            if "max_tokens" in low or "max_completion_tokens" in low:
                alt = _plain_payload(payload)
                if "max_tokens" in alt:
                    alt["max_completion_tokens"] = alt.pop("max_tokens")
                try:
                    raw, code = _send(alt)
                except urllib.error.HTTPError as third:
                    detail = _error_text(third) or detail
                    log_write("ai", "http %s %sms" % (third.code, int((time.time() - started) * 1000)))
                    raise AnalyzeError(_friendly_http_error(third, detail)) from third
            else:
                log_write("ai", "http %s %sms" % (again.code, int((time.time() - started) * 1000)))
                raise AnalyzeError(_friendly_http_error(again, detail)) from again
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        log_write("ai", "net fail %s %sms" % (type(reason).__name__, int((time.time() - started) * 1000)))
        if isinstance(reason, ssl.SSLError):
            raise AnalyzeError("证书校验失败。对一下电脑时间，或换一个能上网的网络再试。") from None
        raise AnalyzeError("网络连不上，检查一下网络") from None
    except TimeoutError:
        log_write("ai", "timeout")
        raise AnalyzeError("这次太慢了，再试一次") from None

    try:
        envelope = json.loads(raw)
    except json.JSONDecodeError as exc:
        log_write("ai", "bad json")
        raise AnalyzeError("返回内容不对，再试一次") from exc
    if not isinstance(envelope, dict):
        raise AnalyzeError("返回内容不对，再试一次")
    log_write("ai", "ok http=%s %sms" % (code, int((time.time() - started) * 1000)))
    return _content_from_envelope(envelope)


def generate_rules(name: str, jd: str, prefs: str) -> str:
    title = (name or "").strip() or "未命名岗位"
    body = (jd or "").strip() or "（没有贴 JD）"
    prefer = (prefs or "").strip() or "（目前没有额外偏好）"
    system = (
        "你是招聘现场的标准撰写助理。只根据岗位名称和 JD，写成一份稳定、可复用的 0 到 100 评分标准。"
        "打分时系统会把「评分标准」和当时的「我们的偏好」两段原文拼在一起交给打分模型。"
        "你写的标准必须能单独成立，不要抄写、复述或固化「我们的偏好」里的条目。"
        "偏好会随时增删，标准应保持不变，所以硬性需要、黑名单、加分只写 JD 里长期稳定的岗位要求。"
        "只输出标准正文，不要 Markdown 围栏，不要解释，不要提模型或接口。"
        "必须包含：岗位、硬性需要、黑名单、加分、打分纪律（0-20 / 21-45 / 46-55 / 56-79 / 80-100）。"
        "分数要拉开，不要都往 60 靠。看不清的姓名、学校、年限不要编造。"
    )
    user = (
        "岗位名称：%s\n\nJD：\n%s\n\n"
        "下面是当前「我们的偏好」，仅供了解团队口味，禁止写进评分标准正文。"
        "这些内容打分时会另附在标准后面：\n%s\n\n"
        "按这个结构输出：\n岗位：...\n【硬性需要】\n【黑名单】\n【加分】\n【打分纪律】"
        % (title, body, prefer)
    )
    text = _post_chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        timeout=90,
        max_tokens=2500,
        temperature=0.3,
    ).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:\w+)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    if len(text) < 40:
        raise AnalyzeError("生成的内容太短，再试一次")
    return text[:8000]


def analyze_resume(images_b64: list[str], rules: str, job_name: str = "", prefs: str = "") -> dict[str, Any]:
    pages = [item for item in images_b64 if item]
    brief = compose_score_prompt(rules, prefs)
    if not pages:
        raise AnalyzeError("还没有简历")
    if not brief:
        raise AnalyzeError("这个岗位还没有评分标准")

    title = (job_name or "").strip() or "未命名岗位"
    system = (
        "你是招聘现场助理。这份简历已经匹配到指定岗位，只按该岗位的录用依据打 0 到 100 的整数分。"
        "录用依据是两段原文拼接：【评分标准】长期稳定，【我们的偏好】可能更新。"
        "两段都要遵守；偏好里的必备、不要、扣分优先于标准里的加分。"
        "偏好里每一行都要执行。必备没在简历里写清楚的，总分不得超过 54，并放进 blacklist。"
        "偏好写了要扣分的情形一旦沾上，总分不得超过 64，不能因为项目写得完整就给 80 分以上。"
        "偏好写了直接 pass 或黑名单并且简历沾上的，总分不得超过 20。"
        "分数必须和标签一致：必备没过，就不能是 80 分以上。"
        "不要换岗位，不要用别的岗位标准。"
        "多张图是同一份简历从上到下的连续几页或一张长图切开的几段，必须合在一起看，不要当成多个人。"
        "必须只输出一个短 JSON 对象，不要 Markdown，不要解释，不要长文。"
        "字段顺序必须是："
        "score, name, phone, school, years, "
        "subscores(对象，键 keyword/depth/robustness/background，各0-100，不要全写0), "
        "pros(优点2到3条，每条不超过16字), cons(缺点2到3条，每条不超过16字), "
        "summary(不超过36字), "
        "hits(最多4条), misses(最多4条), blacklist(没有就空数组)。"
        "hits/misses/blacklist 每条都写成可直接放进招聘偏好的正向短句，每条不超过16字。"
        "hits：简历已具备的能力，含已满足的必备，如「有Flutter独立交付」。"
        "blacklist：偏好里「必备」未满足的，用偏好原文的正向说法，如「需要有AI工具使用经验」。"
        "misses：不是必备、只是还不够好的，如「需要有渲染原理深度」。"
        "禁止写未提及/缺少/没有/未见。"
        "keyword=硬性关键词；depth=是不是自己搭过；robustness=评测含量；background=年限背景。"
        "严格遵守用户给出的评分标准和偏好。"
    )
    user_parts: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": "当前岗位：%s\n下面 %s 张图是同一份简历的连续页，按顺序阅读后打分。\n\n%s"
            % (title, len(pages), brief),
        }
    ]
    for index, image_b64 in enumerate(pages, start=1):
        user_parts.append({"type": "text", "text": "第 %s 页 / 共 %s 页" % (index, len(pages))})
        user_parts.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/jpeg;base64,%s" % image_b64,
                    "detail": "high",
                },
            }
        )
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_parts},
    ]
    content = _post_chat(messages, timeout=90, max_tokens=1800, temperature=0.2)
    parsed = None
    try:
        parsed = normalize_result(_parse_json(content), prefs)
    except AnalyzeError:
        parsed = None
    if parsed is not None and not _thin_brief(parsed):
        return parsed
    messages.append({"role": "assistant", "content": (content or "")[:1800]})
    messages.append(
        {
            "role": "user",
            "content": (
                "只输出一个短 JSON。必须带非空数组 pros、cons，以及 subscores 四个数字。"
                "字段：score,name,phone,school,years,subscores,pros,cons,summary,hits,misses,blacklist。"
                "pros/cons 各 2 到 3 条，每条不超过 16 字。summary 不超过 36 字。"
                "hits/misses/blacklist 用正向短句，禁止未提及/缺少/没有。"
                "偏好里的必备未满足必须放进 blacklist，不要放进 misses。"
            ),
        }
    )
    retry = _post_chat(messages, timeout=90, max_tokens=1800, temperature=0.0)
    try:
        filled = normalize_result(_parse_json(retry), prefs)
        if parsed is None or not _thin_brief(filled):
            return filled
        if _thin_brief(parsed):
            return filled
        return parsed
    except AnalyzeError:
        if parsed is not None:
            return parsed
        return normalize_result(_loose_score_result(retry or content), prefs)


def update_prefs(job_name: str, prefs: str, reason: str, snapshot: str = "") -> str:
    title = (job_name or "").strip() or "未命名岗位"
    current = (prefs or "").strip() or "（还没有偏好）"
    why = (reason or "").strip()
    extra = (snapshot or "").strip()
    if not why:
        raise AnalyzeError("没有填写原因")
    system = (
        "你是招聘偏好助理。招聘官刚把一个人标成不合适，要把这条经验写进「我们的偏好」。"
        "打分时系统会把稳定的「评分标准」和这段「我们的偏好」拼在一起，所以只改偏好，不要改标准。"
        "只输出更新后的偏好正文，不要 Markdown，不要解释，不要写候选人姓名。"
        "保留原来仍然有效的偏好，把这次原因收成可复用的卡人条件，一两段即可。"
    )
    user = "岗位：%s\n\n当前偏好：\n%s\n\n不合适原因：\n%s" % (title, current, why)
    if extra:
        user += "\n\n当时打分摘要：\n%s" % extra[:400]
    text = _post_chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        timeout=60,
        max_tokens=1200,
        temperature=0.2,
    ).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:\w+)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    if len(text) < 8:
        raise AnalyzeError("偏好没更新成功")
    return text[:4000]


def phrase_pref_item(item: str, kind: str = "miss") -> str:
    raw = (item or "").strip()
    if not raw:
        raise AnalyzeError("没有标签")
    if kind == "bad":
        system = (
            "把打分标签改写成招聘偏好里的排除短句。只输出一句，不要解释，不要加标题。"
        )
        user = (
            "标签：%s\n改写成可执行的排除要求，例如「不要只有传统业务测试背景」。"
            "不要写未提及、缺少、没有。" % raw
        )
    else:
        system = (
            "把打分标签改写成招聘偏好里的必备短句。只输出一句正向要求，不要解释，不要加「必备：」。"
        )
        user = (
            "标签：%s\n改写成可直接放进偏好的正向必备要求。"
            "禁止出现：未提及、缺少、没有、未见、未写。"
            "例如「未提及AI工具使用」写成「需要有AI工具实际使用经验」。" % raw
        )
    text = _post_chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        timeout=40,
        max_tokens=80,
        temperature=0.1,
    ).strip()
    text = re.sub(r"^```(?:\w+)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    text = re.sub(r"^(必备|加分|不要|偏好)[:：\s]+", "", text).strip(" 。；;\"'")
    if len(text) < 2:
        raise AnalyzeError("偏好短句没写出来")
    return text[:40]
