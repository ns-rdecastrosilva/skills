"""Read local AI-tool sources and GitHub metadata.

Only timestamps, counters, models, and repository names are read. Message
content, prompts, code, and git history are never opened. Every source is
optional: a missing file, missing database, or unauthenticated ``gh`` produces
a warning and an empty contribution for that source instead of aborting.
"""

from __future__ import annotations

import datetime as _dt
import glob
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .aggregate import build_fragment, day_of

DEFAULT_OVERLAP_DAYS = 14
SEARCH_PAGE_LIMIT = 10  # GitHub search exposes at most 1,000 results


class GhError(RuntimeError):
    pass


def _warn(warnings: List[str], message: str) -> None:
    warnings.append(message)


def _exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _read_json(path: Path) -> Optional[Any]:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _iter_jsonl(path: Path):
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


# --------------------------------------------------------------------------- GitHub
def _run_gh(args: List[str], timeout: int = 120) -> Any:
    exe = shutil.which("gh")
    if not exe:
        raise GhError("gh CLI not found")
    proc = subprocess.run(
        [exe] + args,
        capture_output=True,
        text=True,
        timeout=timeout,
        env={**os.environ, "GH_PROMPT_DISABLED": "1"},
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise GhError(detail[-1] if detail else "gh command failed")
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise GhError("gh returned invalid JSON: %s" % exc)


def fetch_user() -> Dict[str, Any]:
    data = _run_gh(["api", "user"])
    return {
        "login": data.get("login") or "",
        "name": data.get("name") or "",
        "created": (data.get("created_at") or "")[:10],
    }


def _is_rate_limit(message: str) -> bool:
    text = (message or "").lower()
    return "rate limit" in text or "http 403" in text or "abuse detection" in text


def _run_gh_retry(args: List[str], warnings: List[str], timeout: int = 120, attempts: int = 4) -> Any:
    last: Optional[Exception] = None
    for attempt in range(attempts):
        try:
            return _run_gh(args, timeout=timeout)
        except (GhError, subprocess.TimeoutExpired) as exc:
            last = exc
            if not _is_rate_limit(str(exc)) or attempt == attempts - 1:
                raise
            wait = 30 * (attempt + 1)
            _warn(warnings, "GitHub rate limit; retrying in %ds" % wait)
            time.sleep(wait)
    raise last if last else GhError("gh command failed")


CALENDAR_QUERY = """
query($from: DateTime!, $to: DateTime!) {
  viewer {
    login
    name
    createdAt
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            weekday
          }
        }
      }
    }
  }
}
"""


def _chunks(start: str, end: str) -> Iterable[Tuple[str, str]]:
    cur = _dt.date.fromisoformat(start)
    last = _dt.date.fromisoformat(end)
    while cur <= last:
        nxt = min(cur + _dt.timedelta(days=365), last + _dt.timedelta(days=1))
        yield cur.isoformat() + "T00:00:00Z", nxt.isoformat() + "T00:00:00Z"
        cur = nxt


def fetch_calendar(start: str, end: str, warnings: List[str]) -> Tuple[Dict[str, int], Dict[str, Any]]:
    """Fetch contribution counts for a range, chunked to the API's one-year cap."""
    calendar: Dict[str, int] = {}
    totals: Dict[str, Any] = {}
    for frm, to in _chunks(start, end):
        data = _run_gh_retry(
            [
                "api",
                "graphql",
                "-f",
                "query=" + CALENDAR_QUERY,
                "-f",
                "from=" + frm,
                "-f",
                "to=" + to,
            ],
            warnings,
        )
        user = ((data or {}).get("data") or {}).get("viewer") or {}
        collection = user.get("contributionsCollection") or {}
        cal = collection.get("contributionCalendar") or {}
        for week in cal.get("weeks") or []:
            for day in week.get("contributionDays") or []:
                date = day.get("date")
                if date:
                    calendar[date] = calendar.get(date, 0) + int(day.get("contributionCount") or 0)
        for key in (
            "totalCommitContributions",
            "totalIssueContributions",
            "totalPullRequestContributions",
            "totalPullRequestReviewContributions",
            "restrictedContributionsCount",
        ):
            totals[key] = totals.get(key, 0) + int(collection.get(key) or 0)
        time.sleep(0.2)
    return calendar, totals


def _search(kind: str, query: str, sort: str, order: str, warnings: List[str], accept: Optional[str] = None) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for page in range(1, SEARCH_PAGE_LIMIT + 1):
        args = [
            "api",
            "--method",
            "GET",
            "search/%s" % kind,
            "-f",
            "q=" + query,
            "-f",
            "per_page=100",
            "-f",
            "page=%d" % page,
            "-f",
            "sort=" + sort,
            "-f",
            "order=" + order,
        ]
        if accept:
            args[1:1] = ["-H", "Accept: " + accept]
        try:
            data = _run_gh_retry(args, warnings)
        except (GhError, subprocess.TimeoutExpired) as exc:
            _warn(warnings, "GitHub search/%s failed: %s" % (kind, exc))
            break
        items = data.get("items") or []
        out.extend(items)
        if data.get("incomplete_results"):
            _warn(warnings, "GitHub search/%s returned incomplete results" % kind)
        if len(items) < 100:
            break
        time.sleep(4.0)
    else:
        _warn(warnings, "GitHub search/%s reached the 1,000-result cap" % kind)
    return out


def _repo_from_url(url: str) -> str:
    return (url or "").split("/repos/")[-1]


def fetch_github(window_start: str, full: bool, warnings: List[str], login: Optional[str] = None) -> Dict[str, Any]:
    user = fetch_user()
    login = login or user.get("login") or ""
    if not login:
        raise GhError("could not resolve GitHub login")
    user["login"] = login

    created = user.get("created") or "2008-01-01"
    cal_start = created if full else max(created, window_start)
    today = _dt.date.today().isoformat()
    calendar, totals = fetch_calendar(cal_start, today, warnings)

    if full:
        pr_query = "author:%s type:pr" % login
        commit_query = "author:%s" % login
        review_query = "reviewed-by:%s" % login
    else:
        pr_query = "author:%s type:pr updated:>=%s" % (login, window_start)
        commit_query = "author:%s author-date:>=%s" % (login, window_start)
        review_query = "reviewed-by:%s updated:>=%s" % (login, window_start)

    pr_items = _search("issues", pr_query, "created", "asc", warnings)
    commit_items = _search(
        "commits",
        commit_query,
        "author-date",
        "asc",
        warnings,
        accept="application/vnd.github.cloak-preview+json",
    )
    review_items = _search("issues", review_query, "created", "asc", warnings)

    prs = []
    for item in pr_items:
        pr = item.get("pull_request") or {}
        prs.append(
            {
                "repo": _repo_from_url(item.get("repository_url", "")),
                "number": int(item.get("number") or 0),
                "created": (item.get("created_at") or "")[:10],
                "merged": (pr.get("merged_at") or "")[:10],
                "state": item.get("state") or "",
            }
        )

    commits = []
    for item in commit_items:
        repo = ((item.get("repository") or {}).get("full_name")) or ""
        sha = item.get("sha") or ""
        date = (((item.get("commit") or {}).get("author") or {}).get("date") or "")[:10]
        if repo and sha and date:
            commits.append([repo, sha, date])

    reviews = []
    for item in review_items:
        repo = _repo_from_url(item.get("repository_url", ""))
        number = int(item.get("number") or 0)
        date = (item.get("created_at") or item.get("updated_at") or "")[:10]
        if repo and number and date:
            reviews.append([repo, number, date])

    return {
        "user": user,
        "calendar": calendar,
        "ghTotals": totals,
        "prs": prs,
        "commits": commits,
        "reviews": reviews,
        "sourceState": {
            "github": {
                "login": login,
                "collectedThrough": today,
                "prUpdatedTo": today,
                "commitThrough": today,
                "reviewUpdatedTo": today,
            }
        },
    }


# --------------------------------------------------------------------------- Claude
def read_claude(home: Path, warnings: List[str]) -> Dict[str, Any]:
    stats_path = home / ".claude" / "stats-cache.json"
    hist_path = home / ".claude" / "history.jsonl"
    projects_dir = home / ".claude" / "projects"

    stats_days: Dict[str, Dict[str, Any]] = {}
    stats_tokens: Dict[str, int] = {}
    stats_models: Dict[str, int] = {}
    stats_model_day: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    stats = _read_json(stats_path)
    if isinstance(stats, dict):
        for row in stats.get("dailyActivity") or []:
            day = (row.get("date") or "")[:10]
            if day:
                stats_days[day] = {
                    "messageCount": int(row.get("messageCount") or 0),
                    "sessionCount": int(row.get("sessionCount") or 0),
                    "toolCallCount": int(row.get("toolCallCount") or 0),
                }
        for row in stats.get("dailyModelTokens") or []:
            day = (row.get("date") or "")[:10]
            by_model = row.get("tokensByModel") or {}
            if day:
                stats_tokens[day] = stats_tokens.get(day, 0) + sum(int(v or 0) for v in by_model.values())
            for model, tokens in by_model.items():
                value = int(tokens or 0)
                stats_models[model] = stats_models.get(model, 0) + value
                if day and value:
                    stats_model_day[day][model] += value
    else:
        _warn(warnings, "Claude stats cache not found or unreadable")

    hist = []
    if _exists(hist_path):
        for row in _iter_jsonl(hist_path):
            ts = row.get("timestamp")
            if isinstance(ts, (int, float)):
                hist.append(
                    {
                        "ts": ts / 1000.0 if ts > 1e11 else ts,
                        "session": row.get("sessionId") or "unknown",
                        "project": row.get("project") or "",
                    }
                )
    else:
        _warn(warnings, "Claude prompt history not found")

    transcripts = []
    usage = []
    if _exists(projects_dir):
        for path in glob.glob(str(projects_dir / "**" / "*.jsonl"), recursive=True):
            seen_msgs = set()
            last_cwd = ""
            session_hint = os.path.splitext(os.path.basename(path))[0]
            try:
                fh = open(path, "r", encoding="utf-8", errors="replace")
            except OSError:
                continue
            with fh:
                for line in fh:
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if row.get("cwd"):
                        last_cwd = row["cwd"]
                    ts = row.get("timestamp")
                    sid = row.get("sessionId") or session_hint
                    parsed = None
                    if ts:
                        try:
                            parsed = _dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
                        except ValueError:
                            parsed = None
                    if parsed is not None:
                        transcripts.append({"ts": parsed, "session": sid, "cwd": last_cwd})
                    if row.get("type") == "assistant" and isinstance(row.get("message"), dict):
                        msg = row["message"]
                        usage_row = msg.get("usage") or {}
                        if not usage_row:
                            continue
                        mid = msg.get("id")
                        if mid and mid in seen_msgs:
                            continue
                        if mid:
                            seen_msgs.add(mid)
                        if parsed is None:
                            continue
                        fresh = int(usage_row.get("input_tokens") or 0) + int(usage_row.get("output_tokens") or 0)
                        cache = int(usage_row.get("cache_read_input_tokens") or 0) + int(
                            usage_row.get("cache_creation_input_tokens") or 0
                        )
                        usage.append(
                            {
                                "ts": parsed,
                                "session": sid,
                                "model": msg.get("model") or "claude",
                                "fresh": fresh,
                                "cache": cache,
                            }
                        )
    else:
        _warn(warnings, "Claude project transcripts not found")

    return {
        "stats": {
            "days": stats_days,
            "tokens": stats_tokens,
            "models": stats_models,
            "models_day": stats_model_day,
        },
        "hist": hist,
        "tr": transcripts,
        "tr_usage": usage,
    }


# --------------------------------------------------------------------------- OpenCode
def _sqlite_ro(path: Path) -> Optional[sqlite3.Connection]:
    if not _exists(path):
        return None
    try:
        uri = "file:%s?mode=ro" % urllib.parse.quote(str(path))
        con = sqlite3.connect(uri, uri=True, timeout=10)
        con.execute("PRAGMA query_only = ON")
        return con
    except sqlite3.Error:
        return None


def read_opencode(home: Path, start_ts: float, warnings: List[str]) -> Dict[str, Any]:
    path = home / ".local" / "share" / "opencode" / "opencode.db"
    con = _sqlite_ro(path)
    if con is None:
        _warn(warnings, "OpenCode database not found")
        return {"oc": [], "oc_sessions": {}}
    try:
        cur = con.cursor()
        proj_worktree = {}
        try:
            for pid, worktree in cur.execute("select id, worktree from project"):
                proj_worktree[pid] = worktree
        except sqlite3.Error:
            pass

        sessions: Dict[str, Dict[str, Any]] = {}
        for table in ("session_v2", "session"):
            try:
                rows = cur.execute("select id, project_id, directory, time_created from %s" % table)
            except sqlite3.Error:
                continue
            for sid, pid, directory, created in rows:
                if sid in sessions:
                    continue
                sessions[sid] = {
                    "directory": proj_worktree.get(pid) or directory or "",
                    "start": (created / 1000.0) if created else None,
                }

        rows = cur.execute(
            "select time_created, session_id, type, data from session_message "
            "where type in ('user','assistant') and time_created >= ? "
            "order by time_created",
            (int(start_ts * 1000),),
        )
        oc_rows = []
        for created, sid, typ, data in rows:
            if created is None:
                continue
            row = {
                "ts": created / 1000.0,
                "session": sid,
                "type": typ,
                "tokens": {},
                "cost": 0.0,
                "model": "",
                "directory": sessions.get(sid, {}).get("directory", ""),
            }
            if typ == "assistant":
                try:
                    payload = json.loads(data)
                except (TypeError, ValueError):
                    payload = {}
                tokens = payload.get("tokens")
                if not isinstance(tokens, dict):
                    tokens = {}
                cache = tokens.get("cache")
                if not isinstance(cache, dict):
                    cache = {}
                row["tokens"] = {
                    "input": int(tokens.get("input") or 0),
                    "output": int(tokens.get("output") or 0),
                    "reasoning": int(tokens.get("reasoning") or 0),
                    "cache_read": int(cache.get("read") or 0),
                    "cache_write": int(cache.get("write") or 0),
                }
                row["cost"] = float(payload.get("cost") or 0)
                model = payload.get("model")
                if isinstance(model, dict):
                    row["model"] = str(model.get("id") or model.get("modelID") or "unknown")
                elif isinstance(model, str) and model:
                    row["model"] = model
                else:
                    row["model"] = "unknown"
            oc_rows.append(row)
        return {"oc": oc_rows, "oc_sessions": sessions}
    except sqlite3.Error as exc:
        _warn(warnings, "OpenCode read failed: %s" % exc)
        return {"oc": [], "oc_sessions": {}}
    finally:
        con.close()


# --------------------------------------------------------------------------- Conductor
def read_conductor(home: Path, start_iso: str, warnings: List[str]) -> Dict[str, Any]:
    path = home / "Library" / "Application Support" / "com.conductor.app" / "conductor.db"
    con = _sqlite_ro(path)
    if con is None:
        _warn(warnings, "Conductor database not found")
        return {"sessions": {}, "messages": []}
    try:
        cur = con.cursor()
        repo_by_id = {}
        ws_repo_id = {}
        try:
            repo_by_id = {rid: name for rid, name in cur.execute("select id, name from repos")}
        except sqlite3.Error:
            pass
        try:
            ws_repo_id = {wid: rid for wid, rid in cur.execute("select id, repository_id from workspaces")}
        except sqlite3.Error:
            pass

        sessions = {}
        try:
            rows = cur.execute("select id, workspace_id, created_at from sessions")
        except sqlite3.Error:
            rows = []
        for sid, wid, created in rows:
            sessions[sid] = {
                "repo": repo_by_id.get(ws_repo_id.get(wid), ""),
                "start": created,
            }

        # ISO-8601 timestamps are lexicographically sortable.
        messages = []
        try:
            rows = cur.execute(
                "select session_id, coalesce(nullif(sent_at, ''), created_at) from session_messages "
                "where coalesce(nullif(sent_at, ''), created_at) >= ?",
                (start_iso,),
            )
            for sid, ts in rows:
                if sid in sessions and ts:
                    messages.append([sid, ts])
        except sqlite3.Error:
            pass
        return {"sessions": sessions, "messages": messages}
    except sqlite3.Error as exc:
        _warn(warnings, "Conductor read failed: %s" % exc)
        return {"sessions": {}, "messages": []}
    finally:
        con.close()


# --------------------------------------------------------------------------- Copilot
def _repo_from_workspace_yaml(text: str) -> str:
    match = re.search(r"^repository:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def read_copilot(home: Path, warnings: List[str]) -> Dict[str, Any]:
    agent: Dict[str, Dict[str, Any]] = {}
    agent_glob = str(home / ".copilot" / "session-state" / "*" / "events.jsonl")
    for path in glob.glob(agent_glob):
        sid = os.path.basename(os.path.dirname(path))
        events: List[float] = []
        messages = 0
        try:
            for row in _iter_jsonl(Path(path)):
                ts = row.get("timestamp")
                if not ts:
                    continue
                try:
                    parsed = _dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    continue
                events.append(parsed)
                if row.get("type") in ("user.message", "assistant.message"):
                    messages += 1
        except OSError:
            continue
        if not events:
            continue
        repo = ""
        yaml_path = os.path.join(os.path.dirname(path), "workspace.yaml")
        try:
            with open(yaml_path, "r", encoding="utf-8", errors="replace") as fh:
                repo = _repo_from_workspace_yaml(fh.read())
        except OSError:
            pass
        agent[sid] = {"events": sorted(set(events)), "msg_count": messages, "repo": repo}

    chat: Dict[str, Dict[str, Any]] = {}
    chat_base = home / "Library" / "Application Support" / "Code" / "User" / "workspaceStorage"
    for path in glob.glob(str(chat_base / "*" / "chatSessions" / "*")):
        try:
            if path.endswith(".jsonl"):
                rows = [json.loads(line) for line in open(path, "r", encoding="utf-8", errors="replace") if line.strip()]
            else:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    rows = [json.load(fh)]
        except (OSError, ValueError):
            continue
        payload = None
        for row in rows:
            candidate = row.get("v", row) if isinstance(row, dict) else None
            if isinstance(candidate, dict) and candidate.get("requests"):
                payload = candidate
        if not payload:
            continue
        sid = payload.get("sessionId") or os.path.splitext(os.path.basename(path))[0]
        events = []
        for request in payload.get("requests") or []:
            ts = request.get("timestamp")
            if isinstance(ts, (int, float)):
                events.append(ts / 1000.0 if ts > 1e11 else ts)
        if not events:
            continue
        repo = ""
        try:
            ws_dir = os.path.dirname(os.path.dirname(path))
            workspace = _read_json(Path(ws_dir) / "workspace.json") or {}
            folder = str(workspace.get("folder") or "").replace("file://", "")
            repo = urllib.parse.unquote(folder)
        except OSError:
            pass
        chat[sid] = {"events": sorted(set(events)), "repo": repo}

    if not agent and not chat:
        _warn(warnings, "Copilot session state not found")
    return {"cop_agent": agent, "cop_chat": chat}


# --------------------------------------------------------------------------- orchestration
def collect_fragment(
    *,
    home: Path,
    window_start: str,
    full: bool,
    use_github: bool = True,
    cached: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """Collect every available source and return a normalized fragment."""
    warnings: List[str] = []
    cached = cached or {}
    scan_start = "1970-01-01" if full else window_start
    start_ts = 0.0 if full else _dt.datetime.combine(
        _dt.date.fromisoformat(window_start), _dt.time.min
    ).timestamp()

    raw: Dict[str, Any] = {
        "calendar": {},
        "prs": [],
        "commits": [],
        "reviews": [],
        "stats": {"days": {}, "tokens": {}, "models": {}},
        "hist": [],
        "tr": [],
        "tr_usage": [],
        "oc": [],
        "oc_sessions": {},
        "cond": {"sessions": {}, "messages": []},
        "cop_chat": {},
        "cop_agent": {},
        "ghTotals": {},
        "sourceState": {},
        "user": {},
    }

    if use_github:
        try:
            gh = fetch_github(window_start, full, warnings)
            raw["calendar"] = gh["calendar"]
            raw["prs"] = gh["prs"]
            raw["commits"] = gh["commits"]
            raw["reviews"] = gh["reviews"]
            raw["ghTotals"] = gh["ghTotals"]
            raw["sourceState"] = gh["sourceState"]
            raw["user"] = gh["user"]
        except (GhError, subprocess.TimeoutExpired, OSError) as exc:
            _warn(warnings, "GitHub skipped: %s" % exc)
    else:
        _warn(warnings, "GitHub skipped by option")

    try:
        claude = read_claude(home, warnings)
        raw.update(claude)
    except Exception as exc:  # defensive: a broken source must not abort
        _warn(warnings, "Claude read failed: %s" % exc)

    try:
        opencode = read_opencode(home, start_ts, warnings)
        raw.update(opencode)
    except Exception as exc:
        _warn(warnings, "OpenCode read failed: %s" % exc)

    try:
        conductor = read_conductor(home, scan_start, warnings)
        raw["cond"] = conductor
    except Exception as exc:
        _warn(warnings, "Conductor read failed: %s" % exc)

    try:
        copilot = read_copilot(home, warnings)
        raw.update(copilot)
    except Exception as exc:
        _warn(warnings, "Copilot read failed: %s" % exc)

    settings = cached.get("settings") or {}
    fragment = build_fragment(
        raw,
        window_start=None if full else window_start,
        collected_to=_dt.date.today().isoformat(),
        known_repos=cached.get("repoNames") or [],
        fixed_ratio=settings.get("ratio"),
        estimate_override_months=settings.get("estimateOverrideMonths")
        or ("2026-07",),
    )
    fragment["user"] = raw.get("user") or cached.get("user") or {}
    fragment["sourceState"] = raw.get("sourceState") or {}
    fragment["ghTotals"] = raw.get("ghTotals") or {}
    fragment["settings"] = {
        "ratio": fragment.get("settings", {}).get("ratio") or settings.get("ratio") or 15.0,
        "estimateOverrideMonths": list(
            settings.get("estimateOverrideMonths") or ("2026-07",)
        ),
    }
    return fragment, warnings

