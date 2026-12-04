"""Render the normalized cache into one self-contained HTML report."""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .cache import validate_cache

ASSETS = Path(__file__).resolve().parent / "assets"
TEMPLATE = ASSETS / "report_template.html"
APP = ASSETS / "app.js"

SOURCE_LABELS = {
    "github": ("GitHub", "#39d353"),
    "claude": ("Claude Code", "#f0883e"),
    "opencode": ("OpenCode", "#a371f7"),
    "conductor": ("Conductor", "#2dd4bf"),
    "copilot": ("Copilot", "#58a6ff"),
    "estimate": ("Estimate", "#e3b341"),
}


def _week_of_sunday(day: str) -> str:
    d = _dt.date.fromisoformat(day)
    return (d - _dt.timedelta(days=(d.weekday() + 1) % 7)).isoformat()


def _saturday_after(day: str) -> str:
    d = _dt.date.fromisoformat(day)
    return (d + _dt.timedelta(days=(5 - d.weekday()) % 7)).isoformat()


def _add(day: str, days: int) -> str:
    return (_dt.date.fromisoformat(day) + _dt.timedelta(days=days)).isoformat()


def build_weeks(days: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    active = sorted(day for day, row in days.items() if any(row.get("ag") or []))
    if active:
        first, last = active[0], active[-1]
    elif days:
        first, last = min(days), max(days)
    else:
        today = _dt.date.today().isoformat()
        first = last = today
    start = _week_of_sunday(first)
    end = _saturday_after(last)
    weeks: List[Dict[str, Any]] = []
    cur = start
    while cur <= end:
        bins: List[int] = []
        for i in range(7 * 144):
            day = _add(cur, i // 144)
            row = days.get(day) or {}
            ag = row.get("ag") or []
            bins.append(int(ag[i % 144]) if i % 144 < len(ag) else 0)
        weeks.append({"d": cur, "ag": bins})
        cur = _add(cur, 7)
    return weeks


def _looks_like_path(value: str) -> bool:
    text = str(value or "")
    return (
        text.startswith("/")
        or text.startswith("~")
        or text.startswith(".")
        or "\\" in text
        or (len(text) > 1 and text[1] == ":")
    )


def build_dataset(cache: Dict[str, Any]) -> Dict[str, Any]:
    days: Dict[str, Dict[str, Any]] = cache.get("days") or {}
    prs_raw: List[Dict[str, Any]] = cache.get("prs") or []
    commits_raw: List[List[Any]] = cache.get("commits") or []
    reviews_raw: List[List[Any]] = cache.get("reviews") or []
    repo_day: Dict[str, Dict[str, List[float]]] = cache.get("repoDay") or {}
    model_day: Dict[str, Dict[str, int]] = cache.get("modelDay") or {}

    day_keys = sorted(days)
    min_date = day_keys[0] if day_keys else _dt.date.today().isoformat()
    max_date = day_keys[-1] if day_keys else _dt.date.today().isoformat()

    repo_names = set(cache.get("repoNames") or [])
    repo_names |= {p.get("repo", "") for p in prs_raw if p.get("repo")}
    repo_names |= {c[0] for c in commits_raw if c and c[0]}
    repo_names |= {r[0] for r in reviews_raw if r and r[0]}
    repo_names |= {name for per_repo in repo_day.values() for name in per_repo}
    repo_names = {name for name in repo_names if name and not _looks_like_path(name)}
    repo_names_sorted = sorted(repo_names)
    repo_index = {name: i for i, name in enumerate(repo_names_sorted)}

    # ----- monthly and weekday histograms derive from per-day hour counts
    hours = [0] * 24
    weekday = [0] * 7
    hours_month: Dict[str, List[int]] = defaultdict(lambda: [0] * 24)
    weekday_month: Dict[str, List[int]] = defaultdict(lambda: [0] * 7)
    hour_weekday = [[0] * 24 for _ in range(7)]
    for day, row in days.items():
        hh = row.get("hh") or []
        if not hh:
            continue
        month = day[:7]
        wd = _dt.date.fromisoformat(day).weekday()
        for hour, count in enumerate(hh[:24]):
            count = int(count or 0)
            if not count:
                continue
            hours[hour] += count
            weekday[wd] += count
            hours_month[month][hour] += count
            weekday_month[month][wd] += count
            hour_weekday[wd][hour] += count

    # ----- repository aggregate
    repo_rows = []
    for name in repo_names_sorted:
        minutes = tokens = sessions = 0.0
        for per_repo in repo_day.values():
            values = per_repo.get(name)
            if values:
                minutes += float(values[0] or 0)
                tokens += float(values[1] or 0)
                sessions += float(values[2] or 0)
        pr_count = sum(1 for p in prs_raw if p.get("repo") == name)
        merged = sum(1 for p in prs_raw if p.get("repo") == name and p.get("merged"))
        commit_count = sum(1 for c in commits_raw if c and c[0] == name)
        review_count = sum(1 for r in reviews_raw if r and r[0] == name)
        if pr_count + commit_count + review_count + minutes <= 0:
            continue
        repo_rows.append(
            {
                "n": name,
                "pr": pr_count,
                "mg": merged,
                "cm": commit_count,
                "rv": review_count,
                "h": round(minutes / 60.0, 1),
                "tk": int(tokens),
                "ss": int(sessions),
            }
        )
    repo_rows.sort(key=lambda r: (r["pr"] * 3 + r["cm"] + r["h"] * 5), reverse=True)

    # ----- models
    model_totals: Dict[str, Dict[str, Any]] = {}
    for per_day in model_day.values():
        for key, tokens in per_day.items():
            source, _, model = key.partition("|")
            entry = model_totals.setdefault(key, {"model": model or source, "tokens": 0, "source": source})
            entry["tokens"] += int(tokens or 0)
    models = [
        [entry["model"], entry["tokens"], entry["source"]]
        for entry in model_totals.values()
        if entry["tokens"] > 0
    ]
    models.sort(key=lambda item: -item[1])

    # ----- PR and commit rows
    pr_rows = []
    for p in sorted(prs_raw, key=lambda p: (p.get("created", ""), p.get("repo", ""), p.get("number", 0))):
        repo = p.get("repo", "")
        if repo not in repo_index:
            continue
        merged = p.get("merged") or ""
        pr_rows.append(
            [
                repo_index[repo],
                int(p.get("number") or 0),
                p.get("created") or "",
                merged,
                1 if merged else 0,
                1 if p.get("state") == "open" else 0,
            ]
        )
    commit_rows = []
    for c in commits_raw:
        if len(c) < 3 or c[0] not in repo_index:
            continue
        commit_rows.append([repo_index[c[0]], c[2]])

    # ----- meta
    user = cache.get("user") or {}
    login = user.get("login") or ""
    name = user.get("name") or login or "Your activity"
    org = ""
    owners = Counter(n.split("/")[0] for n in repo_names_sorted if "/" in n)
    if owners:
        org = owners.most_common(1)[0][0]

    total_contributions = int(sum((row.get("gh") or 0) for row in days.values()))
    merged_total = sum(1 for p in prs_raw if p.get("merged"))
    estimated_days = sum(1 for row in days.values() if row.get("est"))
    estimated_hours = round(sum((row.get("h") or 0) for row in days.values() if row.get("est")), 1)
    year = int(max_date[:4]) if max_date[:4].isdigit() else _dt.date.today().year

    coverage = []
    for source, span in (cache.get("coverage") or {}).items():
        if not span or len(span) < 2:
            continue
        label, color = SOURCE_LABELS.get(source, (source.title(), "#8b98a5"))
        coverage.append({"key": source, "label": label, "color": color, "from": span[0], "to": span[1]})
    coverage.sort(key=lambda item: (item["from"], item["label"]))
    if estimated_days:
        coverage.append(
            {
                "key": "estimate",
                "label": "Estimate",
                "color": SOURCE_LABELS["estimate"][1],
                "from": "",
                "to": "",
                "note": "%d day%s · %.1f h" % (estimated_days, "" if estimated_days == 1 else "s", estimated_hours),
            }
        )

    meta = {
        "login": login,
        "name": name,
        "org": org,
        "created": user.get("created") or "",
        "generated": _dt.date.today().isoformat(),
        "minDate": min_date,
        "maxDate": max_date,
        "year": year,
        "totalContributions": total_contributions,
        "commits": len(commits_raw),
        "prs": len(prs_raw),
        "prsMerged": merged_total,
        "reviews": len(reviews_raw),
        "issues": 0,
        "restricted": 0,
        "prTotal": len(prs_raw),
        "commitTotal": len(commits_raw),
        "reviewTotal": len(reviews_raw),
        "ratio": (cache.get("settings") or {}).get("ratio") or 15.0,
        "estimatedDays": estimated_days,
        "estimatedHours": estimated_hours,
        "coverage": coverage,
    }

    return {
        "meta": meta,
        "days": days,
        "prs": pr_rows,
        "commits": commit_rows,
        "repos": repo_rows,
        "models": models,
        "hours": hours,
        "weekday": weekday,
        "hoursMonth": dict(hours_month),
        "weekdayMonth": dict(weekday_month),
        "hourWeekday": hour_weekday,
        "weeks": build_weeks(days),
        "binMinutes": 10,
        "repoNames": repo_names_sorted,
    }


def render_html(dataset: Dict[str, Any]) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    app = APP.read_text(encoding="utf-8")
    data = json.dumps(dataset, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = template.replace("__DATA_JSON__", data).replace("//__APP__", app)
    return html


def validate_html(html: str) -> List[str]:
    problems: List[str] = []
    if "__DATA_JSON__" in html or "//__APP__" in html:
        problems.append("unreplaced template placeholder")
    external_script = re.search(r"<script[^>]+src\s*=", html, re.I)
    if external_script:
        problems.append("external script reference")
    external_link = re.search(r"<link[^>]+href\s*=\s*[\"']https?://", html, re.I)
    if external_link:
        problems.append("external stylesheet/font reference")
    for token in ("fetch(", "XMLHttpRequest", "import("):
        if token in html:
            problems.append("runtime network/import token: %s" % token)
    for marker in ("/Users/", "/home/", "/private/var/", "file://", "C:\\\\"):
        if marker in html:
            problems.append("absolute local path leaked: %s" % marker)
    if 'id="data"' not in html:
        problems.append("embedded data block missing")
    return problems


def write_html(html: str, out_path: os.PathLike | str) -> Path:
    out = Path(out_path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=out.name + ".", suffix=".tmp", dir=str(out.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(html)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return out


def build_report(cache: Dict[str, Any], out_path: os.PathLike | str) -> Path:
    problems = validate_cache(cache)
    if problems:
        raise ValueError("invalid cache: " + "; ".join(problems[:5]))
    dataset = build_dataset(cache)
    html = render_html(dataset)
    problems = validate_html(html)
    if problems:
        raise ValueError("report validation failed: " + "; ".join(problems))
    return write_html(html, out_path)
