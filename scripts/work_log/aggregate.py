"""Turn raw local/GitHub activity into normalized per-day metrics.

Methodology (kept compatible with the reference report):

* 20-minute inactivity gap ends an AI-active block; 2-minute tail per block.
* Prompt-only Claude history allows a 45-minute gap.
* Conductor and Copilot use 10-minute bins.
* Credits are capped at 16 h/day; message-volume estimates at 12 h/day.
* Agent concurrency and the uptime ribbon use 10-minute bins (144/day).
* Only timestamps, counters, models, and repository names are used.
"""

from __future__ import annotations

import datetime as _dt
import math
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

GAP = 20 * 60
TAIL = 2 * 60
DAY_CAP = 16.0
EST_CAP = 12.0
BIN = 600
DAY_BINS = 144

SOURCE_COLORS = {
    "github": "#39d353",
    "claude": "#f0883e",
    "opencode": "#a371f7",
    "conductor": "#2dd4bf",
    "copilot": "#58a6ff",
    "estimate": "#e3b341",
}


def _ts(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        return v / 1000.0 if v > 1e11 else v
    text = str(value).strip()
    if not text:
        return None
    try:
        return _dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def day_of(value: Any) -> Optional[str]:
    ts = _ts(value)
    if ts is None:
        return None
    return _dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def date_range(start: str, end: str) -> List[str]:
    if start > end:
        return []
    first = _dt.date.fromisoformat(start)
    last = _dt.date.fromisoformat(end)
    return [(first + _dt.timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def _day_minutes(ts_list: Iterable[float], gap: int = GAP, tail: int = TAIL) -> float:
    ts = sorted(set(ts_list))
    if not ts:
        return 0.0
    total = 0.0
    blocks = 1
    prev = ts[0]
    for cur in ts[1:]:
        delta = cur - prev
        if delta <= gap:
            total += delta
        else:
            blocks += 1
        prev = cur
    return total / 60.0 + tail / 60.0 * blocks


def _blocks_minutes(ts_list: Iterable[float], gap: int = GAP, tail: int = TAIL) -> float:
    return _day_minutes(ts_list, gap, tail)


def _repo_base(path: str) -> str:
    if not path:
        return ""
    return path.rstrip("/").split("/")[-1]


def _looks_like_path(value: str) -> bool:
    text = str(value or "")
    return (
        text.startswith("/")
        or text.startswith("~")
        or text.startswith(".")
        or "\\" in text
        or (len(text) > 1 and text[1] == ":")
    )


def _normalize_repo_name(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = text.replace("git@github.com:", "github.com/")
    if "github.com/" in text:
        text = text.split("github.com/", 1)[1]
    if text.startswith("https://") or text.startswith("http://"):
        text = text.split("/", 3)[-1]
    text = text.strip("/")
    if text.endswith(".git"):
        text = text[:-4]
    return text


class RepoMapper:
    """Map local workspace paths to owner/repo without reading git metadata."""

    def __init__(self, full_names: Iterable[str]):
        self.full_names = sorted(
            {
                _normalize_repo_name(n)
                for n in full_names
                if n and "/" in n and not _looks_like_path(n)
            }
        )
        self.by_base: Dict[str, List[str]] = defaultdict(list)
        for name in self.full_names:
            base = name.split("/")[-1] if "/" in name else name
            self.by_base[base.lower()].append(name)
        self.ordered = sorted({_repo_base(n) for n in self.full_names}, key=len, reverse=True)

    def canonical(self, name: str) -> str:
        if not name:
            return ""
        if _looks_like_path(name):
            return self.map_path(name)
        name = _normalize_repo_name(name)
        if "/" in name:
            return name
        matches = self.by_base.get(name.lower(), [])
        if not matches:
            return name
        return matches[0]

    def map_path(self, path: str) -> str:
        if not path:
            return ""
        low = path.lower()
        base = _repo_base(path)
        for candidate in self.ordered:
            if not candidate:
                continue
            if "/" + candidate.lower() + "/" in low + "/":
                base = candidate
                break
        matches = self.by_base.get(base.lower(), [])
        if matches:
            return matches[0]
        return ""


def _empty_day() -> Dict[str, Any]:
    return {
        "gh": 0.0,
        "pc": 0.0,
        "pm": 0.0,
        "gc": 0.0,
        "h": 0.0,
        "est": 0,
        "cm": 0.0,
        "om": 0.0,
        "cp": 0.0,
        "ctf": 0,
        "ctc": 0,
        "otf": 0,
        "otc": 0,
        "cost": 0.0,
        "cmsg": 0,
        "csess": 0,
        "ctools": 0,
        "chsess": 0,
        "ctsess": 0,
        "osess": 0,
        "cmin": 0.0,
        "peak": 0,
        "avg": 0.0,
        "cov": 0.0,
        "asess": 0,
        "cdmsg": 0,
        "cpmsg": 0,
        "ag": [0] * DAY_BINS,
        "hh": [0] * 24,
    }


def _copy_day(row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    out["ag"] = list(row.get("ag") or [0] * DAY_BINS)
    out["hh"] = list(row.get("hh") or [0] * 24)
    return out


def _round(value: float, digits: int = 2) -> float:
    return round(float(value) + 1e-9, digits)


def _start_of_session(events: Iterable[float]) -> Optional[float]:
    values = [t for t in events if t is not None]
    return min(values) if values else None


def build_fragment(
    raw: Dict[str, Any],
    *,
    window_start: Optional[str],
    collected_to: str,
    known_repos: Iterable[str] = (),
    fixed_ratio: Optional[float] = None,
    estimate_override_months: Iterable[str] = ("2026-07",),
) -> Dict[str, Any]:
    """Build a cache fragment for ``window_start`` (None means full history)."""
    calendar: Dict[str, int] = raw.get("calendar") or {}
    prs: List[Dict[str, Any]] = raw.get("prs") or []
    commits: List[List[Any]] = raw.get("commits") or []
    reviews: List[List[Any]] = raw.get("reviews") or []

    stats = raw.get("stats") or {}
    stats_days: Dict[str, Dict[str, Any]] = stats.get("days") or {}
    stats_tokens: Dict[str, int] = stats.get("tokens") or {}
    stats_model_day: Dict[str, Dict[str, int]] = stats.get("models_day") or {}

    hist_rows = raw.get("hist") or []
    tr_rows = raw.get("tr") or []
    tr_usage_rows = raw.get("tr_usage") or []
    oc_rows = raw.get("oc") or []
    oc_sessions_meta = raw.get("oc_sessions") or {}
    cond = raw.get("cond") or {}
    cop_chat = raw.get("cop_chat") or {}
    cop_agent = raw.get("cop_agent") or {}

    repos = set(known_repos)
    repos |= {p.get("repo", "") for p in prs if p.get("repo")}
    repos |= {c[0] for c in commits if c and c[0]}
    repos |= {r[0] for r in reviews if r and r[0]}
    mapper = RepoMapper(repos)

    # ----- session start maps (global, used to avoid re-attributing old work)
    hist_start: Dict[str, float] = {}
    hist_events: Dict[str, List[float]] = defaultdict(list)
    hist_sessions: Dict[str, List[float]] = defaultdict(list)
    hist_project: Dict[str, str] = {}
    for row in hist_rows:
        ts = _ts(row.get("ts"))
        if ts is None:
            continue
        sid = str(row.get("session") or "unknown")
        hist_start[sid] = min(hist_start.get(sid, ts), ts)
        if row.get("project"):
            hist_project[sid] = row["project"]

    tr_start: Dict[str, float] = {}
    tr_events: Dict[str, List[float]] = defaultdict(list)
    tr_sessions: Dict[str, List[float]] = defaultdict(list)
    tr_project: Dict[str, str] = {}
    for row in tr_rows:
        ts = _ts(row.get("ts"))
        if ts is None:
            continue
        sid = str(row.get("session") or "unknown")
        tr_start[sid] = min(tr_start.get(sid, ts), ts)
        if row.get("cwd"):
            tr_project[sid] = row["cwd"]

    oc_start: Dict[str, float] = {}
    for sid, meta in oc_sessions_meta.items():
        start = _ts(meta.get("start")) if isinstance(meta, dict) else None
        if start is not None:
            oc_start[str(sid)] = start

    # ----- chose the day range
    if window_start:
        start_day = window_start
    else:
        candidates: List[str] = []
        candidates += list(calendar)
        candidates += list(stats_days)
        candidates += list(stats_tokens)
        candidates += [p["created"] for p in prs if p.get("created")]
        candidates += [p["merged"] for p in prs if p.get("merged")]
        candidates += [c[2] for c in commits if len(c) >= 3]
        candidates += [d for d in (day_of(r.get("ts")) for r in hist_rows) if d]
        candidates += [d for d in (day_of(r.get("ts")) for r in tr_rows) if d]
        candidates += [d for d in (day_of(r.get("ts")) for r in oc_rows) if d]
        start_day = min(candidates) if candidates else collected_to
    end_day = max(collected_to, start_day)
    dates = date_range(start_day, end_day)
    days: Dict[str, Dict[str, Any]] = {d: _empty_day() for d in dates}

    def D(day: str) -> Dict[str, Any]:
        if day not in days:
            days[day] = _empty_day()
        return days[day]

    in_window = lambda day: bool(day) and day >= start_day  # noqa: E731

    # ----- GitHub
    for day, count in calendar.items():
        if in_window(day):
            D(day)["gh"] += count
    for p in prs:
        created = p.get("created")
        if created and in_window(created):
            D(created)["pc"] += 1
        merged = p.get("merged")
        if merged and in_window(merged):
            D(merged)["pm"] += 1
    for c in commits:
        if len(c) >= 3 and in_window(c[2]):
            D(c[2])["gc"] += 1

    # ----- Claude aggregate stats
    for day, row in stats_days.items():
        if not in_window(day):
            continue
        D(day)["cmsg"] += int(row.get("messageCount") or 0)
        D(day)["csess"] += int(row.get("sessionCount") or 0)
        D(day)["ctools"] += int(row.get("toolCallCount") or 0)
    for day, tokens in stats_tokens.items():
        if in_window(day):
            D(day)["ctf"] += int(tokens or 0)

    # ----- Claude prompt history
    for row in hist_rows:
        ts = _ts(row.get("ts"))
        if ts is None:
            continue
        day = day_of(ts)
        if in_window(day):
            hist_events[day].append(ts)
            hist_sessions[str(row.get("session") or "unknown")].append(ts)

    # ----- Claude transcripts + usage
    for row in tr_rows:
        ts = _ts(row.get("ts"))
        if ts is None:
            continue
        day = day_of(ts)
        if in_window(day):
            tr_events[day].append(ts)
            tr_sessions[str(row.get("session") or "unknown")].append(ts)

    tr_usage_day: Dict[str, Dict[str, int]] = defaultdict(lambda: {"f": 0, "c": 0})
    tr_model_day: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in tr_usage_rows:
        ts = _ts(row.get("ts"))
        if ts is None:
            continue
        day = day_of(ts)
        if not in_window(day):
            continue
        fresh = int(row.get("fresh") or 0)
        cache = int(row.get("cache") or 0)
        tr_usage_day[day]["f"] += fresh
        tr_usage_day[day]["c"] += cache
        model = row.get("model") or "claude"
        tr_model_day[day][model] += fresh
    for day, models in stats_model_day.items():
        if not in_window(day):
            continue
        for model, tokens in models.items():
            tr_model_day[day][model] += int(tokens or 0)
    for day, usage in tr_usage_day.items():
        D(day)["ctf"] += usage["f"]
        D(day)["ctc"] += usage["c"]

    # ----- OpenCode
    oc_events: Dict[str, List[float]] = defaultdict(list)
    oc_sessions_day: Dict[str, Set[str]] = defaultdict(set)
    oc_session_events: Dict[str, List[float]] = defaultdict(list)
    oc_tokens: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    oc_cost: Dict[str, float] = defaultdict(float)
    oc_model_day: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    oc_session_tokens: Dict[str, int] = defaultdict(int)
    oc_session_repo: Dict[str, str] = {}
    for row in oc_rows:
        ts = _ts(row.get("ts"))
        if ts is None:
            continue
        day = day_of(ts)
        if not in_window(day):
            continue
        sid = str(row.get("session") or "unknown")
        oc_events[day].append(ts)
        oc_sessions_day[day].add(sid)
        oc_session_events[sid].append(ts)
        oc_session_repo.setdefault(sid, mapper.map_path(str(row.get("directory") or "")))
        if row.get("type") != "assistant":
            continue
        tokens = row.get("tokens") or {}
        inp = int(tokens.get("input") or 0)
        out = int(tokens.get("output") or 0)
        reasoning = int(tokens.get("reasoning") or 0)
        cache_read = int(tokens.get("cache_read") or 0)
        cache_write = int(tokens.get("cache_write") or 0)
        oc_tokens[day]["f"] += inp + out
        oc_tokens[day]["c"] += cache_read + cache_write
        oc_cost[day] += float(row.get("cost") or 0)
        model = str(row.get("model") or "unknown").split("/")[-1]
        oc_model_day[day][model] += inp + out
        oc_session_tokens[sid] += inp + out
    for day, tokens in oc_tokens.items():
        D(day)["otf"] += tokens["f"]
        D(day)["otc"] += tokens["c"]
    for day, cost in oc_cost.items():
        D(day)["cost"] += cost
    for day, sessions in oc_sessions_day.items():
        D(day)["osess"] += len(sessions)

    # ----- Conductor
    cond_sessions: Dict[str, Dict[str, Any]] = cond.get("sessions") or {}
    cond_messages = cond.get("messages") or []
    cond_session_events: Dict[str, List[float]] = defaultdict(list)
    cond_events: Dict[str, List[float]] = defaultdict(list)
    cond_msg_count: Dict[str, int] = defaultdict(int)
    cond_cov: Dict[str, float] = {}
    cond_session_repo: Dict[str, str] = {}
    for sid, meta in cond_sessions.items():
        if isinstance(meta, dict):
            cond_session_repo[str(sid)] = mapper.canonical(str(meta.get("repo") or ""))
    for sid, ts_raw in cond_messages:
        ts = _ts(ts_raw)
        if ts is None:
            continue
        day = day_of(ts)
        if not in_window(day):
            continue
        sid = str(sid)
        cond_session_events[sid].append(ts)
        cond_events[day].append(ts)
        cond_msg_count[day] += 1
    for day, events in cond_events.items():
        cond_cov[day] = min(len({int(t // BIN) for t in events}) * 10, DAY_CAP * 60)

    # ----- Copilot chat (VS Code) + agent
    cop_chat_session_events: Dict[str, List[float]] = defaultdict(list)
    cop_chat_repo: Dict[str, str] = {}
    cop_chat_events: Dict[str, List[float]] = defaultdict(list)
    cop_chat_msg_count: Dict[str, int] = defaultdict(int)
    for sid, meta in cop_chat.items():
        events = [t for t in (_ts(x) for x in meta.get("events", [])) if t is not None]
        events = [t for t in events if in_window(day_of(t))]
        if not events:
            continue
        events = sorted(set(events))
        cop_chat_session_events[sid] = events
        cop_chat_repo[sid] = mapper.canonical(str(meta.get("repo") or ""))
        for t in events:
            cop_chat_events[day_of(t)].append(t)
        cop_chat_msg_count[day_of(min(events))] += len(events)

    cop_agent_session_events: Dict[str, List[float]] = defaultdict(list)
    cop_agent_repo: Dict[str, str] = {}
    cop_agent_events: Dict[str, List[float]] = defaultdict(list)
    cop_agent_msg_count: Dict[str, int] = defaultdict(int)
    for sid, meta in cop_agent.items():
        events = [t for t in (_ts(x) for x in meta.get("events", [])) if t is not None]
        events = [t for t in events if in_window(day_of(t))]
        if not events:
            continue
        events = sorted(set(events))
        cop_agent_session_events[sid] = events
        cop_agent_repo[sid] = mapper.canonical(str(meta.get("repo") or ""))
        for t in events:
            cop_agent_events[day_of(t)].append(t)
        cop_agent_msg_count[day_of(min(events))] += int(meta.get("msg_count") or 0)

    cop_all_events: Dict[str, List[float]] = defaultdict(list)
    for day, events in cop_chat_events.items():
        cop_all_events[day].extend(events)
    for day, events in cop_agent_events.items():
        cop_all_events[day].extend(events)
    cop_all_cov = {
        day: min(len({int(t // BIN) for t in events}) * 10, DAY_CAP * 60)
        for day, events in cop_all_events.items()
    }

    # ----- session counts per day
    for sid, events in hist_sessions.items():
        start = hist_start.get(sid)
        start_day_sid = day_of(start) if start is not None else (day_of(min(events)) if events else None)
        if start_day_sid and in_window(start_day_sid):
            D(start_day_sid)["chsess"] += 1
    for sid, events in tr_sessions.items():
        start = tr_start.get(sid)
        start_day_sid = day_of(start) if start is not None else (day_of(min(events)) if events else None)
        if start_day_sid and in_window(start_day_sid):
            D(start_day_sid)["ctsess"] += 1

    # ----- active minutes
    hist_min_gap: Dict[str, float] = {}
    for day, events in hist_events.items():
        total = 0.0
        blocks = 1
        ts = sorted(set(events))
        for a, b in zip(ts, ts[1:]):
            if b - a <= 45 * 60:
                total += b - a
            else:
                blocks += 1
        hist_min_gap[day] = min((total + TAIL * blocks) / 60.0, DAY_CAP * 60)

    dense: Dict[str, List[float]] = defaultdict(list)
    for source in (tr_events, oc_events):
        for day, events in source.items():
            dense[day].extend(events)
    dense_min = {day: min(_day_minutes(events), DAY_CAP * 60) for day, events in dense.items()}

    real_min: Dict[str, float] = {}
    candidate_days = set(hist_min_gap) | set(dense_min) | set(cond_cov) | set(cop_all_cov)
    for day in candidate_days:
        if not in_window(day):
            continue
        real_min[day] = max(
            hist_min_gap.get(day, 0.0),
            dense_min.get(day, 0.0),
            cond_cov.get(day, 0.0),
            cop_all_cov.get(day, 0.0),
        )

    tr_min = {day: min(_day_minutes(events), DAY_CAP * 60) for day, events in tr_events.items()}
    oc_min = {day: min(_day_minutes(events), DAY_CAP * 60) for day, events in oc_events.items()}
    claude_min: Dict[str, float] = {}
    for day in set(hist_min_gap) | set(tr_min) | set(cond_cov):
        if in_window(day):
            claude_min[day] = max(hist_min_gap.get(day, 0.0), tr_min.get(day, 0.0), cond_cov.get(day, 0.0))

    # ----- repository attribution
    repo_day: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0, 0]))

    def add_session(start_ts: Optional[float], events: List[float], repo: str, minutes: float, tokens: int = 0) -> None:
        if not events or not repo or start_ts is None:
            return
        start_day = day_of(start_ts)
        if not start_day or not in_window(start_day):
            return
        bucket = repo_day[start_day][repo]
        bucket[0] += minutes
        bucket[1] += tokens
        bucket[2] += 1

    def add_session_bins(events: List[float], repo: str) -> None:
        if not events or not repo:
            return
        per_day: Dict[str, Set[int]] = defaultdict(set)
        for t in events:
            per_day[day_of(t)].add(int(t // BIN))
        for day, bins in per_day.items():
            if not in_window(day):
                continue
            bucket = repo_day[day][repo]
            bucket[0] += len(bins) * 10
            bucket[2] += 1

    for sid, events in hist_sessions.items():
        repo = mapper.map_path(hist_project.get(sid, ""))
        add_session(hist_start.get(sid), events, repo, _blocks_minutes(events, 45 * 60, TAIL))
    for sid, events in tr_sessions.items():
        repo = mapper.map_path(tr_project.get(sid, ""))
        add_session(tr_start.get(sid), events, repo, _blocks_minutes(events))
    for sid, events in oc_session_events.items():
        repo = oc_session_repo.get(sid, "")
        add_session(oc_start.get(sid), events, repo, _blocks_minutes(events), oc_session_tokens.get(sid, 0))
    for sid, events in cond_session_events.items():
        add_session_bins(events, cond_session_repo.get(sid, ""))
    for sid, events in cop_chat_session_events.items():
        add_session_bins(events, cop_chat_repo.get(sid, ""))
    for sid, events in cop_agent_session_events.items():
        add_session_bins(events, cop_agent_repo.get(sid, ""))

    # scale per-day repo minutes so repository hours add up to the daily total
    for day, per_repo in list(repo_day.items()):
        total = real_min.get(day, 0.0)
        raw_total = sum(values[0] for values in per_repo.values())
        if raw_total <= 0:
            continue
        factor = (total / raw_total) if total > 0 else 1.0
        for values in per_repo.values():
            values[0] = values[0] * factor

    # ----- concurrency, session counts, and the 10-minute grid
    session_events: Dict[str, List[float]] = {}
    for sid, events in hist_sessions.items():
        session_events.setdefault("cl:" + sid, []).extend(events)
    for sid, events in tr_sessions.items():
        session_events.setdefault("cl:" + sid, []).extend(events)
    for sid, events in oc_session_events.items():
        session_events["oc:" + sid] = list(events)
    for sid, events in cond_session_events.items():
        if events:
            session_events["cd:" + sid] = list(events)
    for sid, events in cop_chat_session_events.items():
        if events:
            session_events["cp:" + sid] = list(events)
    for sid, events in cop_agent_session_events.items():
        if events:
            session_events["ca:" + sid] = list(events)

    bin_sessions: Dict[int, Set[str]] = defaultdict(set)
    for key, events in session_events.items():
        ordered = sorted(set(events))
        if not ordered:
            continue
        for t in ordered:
            bin_sessions[int(t // BIN)].add(key)
        for a, b in zip(ordered, ordered[1:]):
            if b - a <= GAP:
                for bn in range(int(a // BIN), int(b // BIN) + 1):
                    bin_sessions[bn].add(key)

    day_sessions: Dict[str, Set[str]] = defaultdict(set)
    for key, events in session_events.items():
        for t in events:
            day = day_of(t)
            if in_window(day):
                day_sessions[day].add(key)

    day_bins: Dict[str, List[int]] = {}
    for day in dates:
        base = _dt.datetime.combine(_dt.date.fromisoformat(day), _dt.time.min).timestamp()
        counts = []
        for i in range(DAY_BINS):
            bn = int((base + i * BIN) // BIN)
            counts.append(len(bin_sessions.get(bn, ())))
        day_bins[day] = counts

    for day, sids in day_sessions.items():
        if day in days:
            days[day]["asess"] = len(sids)
    for day, counts in day_bins.items():
        present = [c for c in counts if c > 0]
        if present:
            days[day]["peak"] = max(present)
            days[day]["avg"] = round(sum(present) / len(present), 1)
            days[day]["cov"] = round(len(present) * 10 / 60, 1)

    # ----- model-day rows
    model_day: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for day, models in tr_model_day.items():
        for model, tokens in models.items():
            if tokens:
                model_day[day]["claude|" + str(model)] += int(tokens)
    for day, models in oc_model_day.items():
        for model, tokens in models.items():
            if tokens:
                model_day[day]["opencode|" + str(model)] += int(tokens)

    # ----- hour-of-day histograms (Claude history + transcripts + OpenCode)
    all_events: Dict[str, Set[float]] = defaultdict(set)
    for source in (hist_events, tr_events, oc_events):
        for day, events in source.items():
            all_events[day].update(events)
    for day, events in all_events.items():
        if day not in days:
            continue
        hist = [0] * 24
        for t in events:
            hist[_dt.datetime.fromtimestamp(t).hour] += 1
        days[day]["hh"] = hist

    # ----- calibration ratio (messages per active minute)
    if fixed_ratio and fixed_ratio > 0:
        ratio = float(fixed_ratio)
    else:
        cal_msgs = 0
        cal_min = 0.0
        for day, row in stats_days.items():
            if day[5:7] in ("03", "04") and day in real_min:
                cal_msgs += int(row.get("messageCount") or 0)
                cal_min += real_min[day]
        ratio = (cal_msgs / cal_min) if cal_min else 15.0

    # ----- final per-day metrics
    override_months = set(estimate_override_months or ())
    for day in dates:
        row = D(day)
        rm = real_min.get(day, 0.0)
        stat = stats_days.get(day)
        est = 0.0
        if stat and int(stat.get("messageCount") or 0) > 0:
            est = min(int(stat.get("messageCount") or 0) / ratio, EST_CAP * 60)
        month = day[:7]
        if rm > 0:
            if month in override_months and est > rm:
                value = est
                estimated = 1
            else:
                value = rm
                estimated = 0
        elif est > 0:
            value = est
            estimated = 1
        else:
            value = 0.0
            estimated = 0
        value = min(value, DAY_CAP * 60)
        if value <= 0.2:
            value = 0.0
        cm = claude_min.get(day, 0.0)
        om = oc_min.get(day, 0.0)
        cp = cop_all_cov.get(day, 0.0)
        if value > 0:
            tool_total = cm + om + cp
            if tool_total > 0:
                scale = value / tool_total
                cm, om, cp = cm * scale, om * scale, cp * scale
            elif estimated:
                cm, om, cp = value, 0.0, 0.0
        row["cm"] = _round(cm / 60)
        row["om"] = _round(om / 60)
        row["cp"] = _round(cp / 60)
        row["cdmsg"] = int(cond_msg_count.get(day, 0))
        row["cpmsg"] = int(cop_chat_msg_count.get(day, 0) + cop_agent_msg_count.get(day, 0))
        row["h"] = _round(value / 60)
        row["est"] = estimated
        row["cmin"] = round(rm, 1)
        row["ctf"] = int(row.get("ctf", 0))
        row["otf"] = int(row.get("otf", 0))
        row["ag"] = day_bins.get(day, [0] * DAY_BINS)
        row["hh"] = row.get("hh") or [0] * 24

    # ----- coverage
    coverage: Dict[str, List[str]] = {}

    def cover(source: str, day: Optional[str]) -> None:
        if not day:
            return
        if source in coverage:
            coverage[source][0] = min(coverage[source][0], day)
            coverage[source][1] = max(coverage[source][1], day)
        else:
            coverage[source] = [day, day]

    for day, count in calendar.items():
        if count:
            cover("github", day)
    for day, row in stats_days.items():
        if int(row.get("messageCount") or 0):
            cover("claude", day)
    for day, row in tr_usage_day.items():
        cover("claude", day)
    for day in hist_events:
        cover("claude", day)
    for day in oc_events:
        cover("opencode", day)
    for day in cond_events:
        cover("conductor", day)
    for day in cop_all_events:
        cover("copilot", day)

    # ----- normalize output
    date_set = set(dates)
    out_days: Dict[str, Dict[str, Any]] = {}
    for day in sorted(date_set):
        row = days.get(day) or _empty_day()
        out_days[day] = _copy_day(row)

    out_repo_day: Dict[str, Dict[str, List[float]]] = {}
    for day, per_repo in repo_day.items():
        if day not in date_set:
            continue
        out_repo_day[day] = {
            repo: [_round(values[0], 2), int(values[1]), int(values[2])]
            for repo, values in per_repo.items()
            if repo and not _looks_like_path(repo) and (values[0] > 0 or values[1] > 0 or values[2] > 0)
        }

    out_model_day: Dict[str, Dict[str, int]] = {}
    for day, models in model_day.items():
        if day not in date_set:
            continue
        row = {key: int(value) for key, value in models.items() if value}
        if row:
            out_model_day[day] = row

    repo_names = sorted(
        {name for per_repo in out_repo_day.values() for name in per_repo}
        | {p.get("repo", "") for p in prs if p.get("repo")}
        | {c[0] for c in commits if c and c[0]}
        | {r[0] for r in reviews if r and r[0]}
    )
    repo_names = [name for name in repo_names if name and not _looks_like_path(name)]

    return {
        "days": out_days,
        "prs": prs,
        "commits": commits,
        "reviews": reviews,
        "repoDay": out_repo_day,
        "modelDay": out_model_day,
        "repoNames": repo_names,
        "coverage": coverage,
        "settings": {"ratio": round(ratio, 4)},
        "stats": {
            "prTotal": len(prs),
            "commitTotal": len(commits),
            "reviewTotal": len(reviews),
        },
    }
