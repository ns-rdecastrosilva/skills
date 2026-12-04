"""Versioned, atomic work-log cache.

The cache is a complete normalized dataset. It is the source of truth for the
report and for every later incremental run. It deliberately contains only
timestamps, counters, model names, repository names, and GitHub metadata -- no
message text, code, prompts, file paths, PR titles, or PR descriptions.
"""

from __future__ import annotations

import copy
import datetime as _dt
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import SCHEMA_VERSION

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEFAULT_CACHE = Path("~/.rs/work-log.json").expanduser()

DAY_DEFAULTS: Dict[str, Any] = {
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
}

REPO_DAY_KEYS = ("minutes", "tokens", "sessions")


class CacheError(RuntimeError):
    """Raised when a cache file exists but cannot be used."""


def _now_ms() -> int:
    return int(_dt.datetime.now().timestamp() * 1000)


def _today() -> str:
    return _dt.date.today().isoformat()


def empty_cache() -> Dict[str, Any]:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": _dt.datetime.now().isoformat(timespec="seconds"),
        "lastCollectedAt": 0,
        "user": {},
        "sourceState": {},
        "coverage": {},
        "ghTotals": {},
        "days": {},
        "prs": [],
        "commits": [],
        "reviews": [],
        "repoDay": {},
        "modelDay": {},
        "repoNames": [],
        "settings": {},
    }


def _iso_day(value: Any) -> Optional[str]:
    if isinstance(value, str) and DATE_RE.match(value[:10]):
        return value[:10]
    return None


def validate_cache(data: Any) -> List[str]:
    """Return a list of schema problems. An empty list means valid."""
    errors: List[str] = []
    if not isinstance(data, dict):
        return ["cache root must be an object"]
    version = data.get("schemaVersion")
    if version != SCHEMA_VERSION:
        errors.append("schemaVersion must be %d (found %r)" % (SCHEMA_VERSION, version))
    for key in ("days", "prs", "commits", "reviews", "repoDay", "modelDay"):
        if key not in data:
            errors.append("missing key: %s" % key)
    days = data.get("days")
    if isinstance(days, dict):
        for day, row in days.items():
            if not DATE_RE.match(str(day)):
                errors.append("invalid day key: %r" % day)
                if len(errors) > 20:
                    break
                continue
            if not isinstance(row, dict):
                errors.append("day %s is not an object" % day)
                continue
            ag = row.get("ag")
            if ag is not None and (not isinstance(ag, list) or len(ag) != 144):
                errors.append("day %s ag must have 144 bins" % day)
            hh = row.get("hh")
            if hh is not None and (not isinstance(hh, list) or len(hh) != 24):
                errors.append("day %s hh must have 24 hours" % day)
            if len(errors) > 40:
                break
    elif days is not None:
        errors.append("days must be an object")

    for key in ("prs", "commits", "reviews", "repoNames"):
        if key in data and not isinstance(data[key], list):
            errors.append("%s must be a list" % key)

    repo_day = data.get("repoDay")
    if isinstance(repo_day, dict):
        for day, repos in repo_day.items():
            if not DATE_RE.match(str(day)):
                errors.append("invalid repoDay key: %r" % day)
                break
            if not isinstance(repos, dict):
                errors.append("repoDay %s must be an object" % day)
                break
            for name, values in repos.items():
                if not isinstance(values, list) or len(values) != len(REPO_DAY_KEYS):
                    errors.append("repoDay %s/%s must be [minutes,tokens,sessions]" % (day, name))
                    break
    elif repo_day is not None:
        errors.append("repoDay must be an object")

    return errors


def migrate_cache(data: Dict[str, Any]) -> Dict[str, Any]:
    """Upgrade an older cache in place when possible.

    Only schema 1 exists today. A cache with no version is rejected with a
    clear message instead of guessing, because silently mixing layouts would
    corrupt the history.
    """
    version = data.get("schemaVersion")
    if version == SCHEMA_VERSION:
        return data
    if version is None:
        raise CacheError(
            "cache has no schemaVersion; rerun with --full to rebuild it"
        )
    raise CacheError(
        "cache schemaVersion %r is newer than supported %d; upgrade rs-work-log"
        % (version, SCHEMA_VERSION)
    )


def load_cache(path: os.PathLike | str, log=None) -> Optional[Dict[str, Any]]:
    """Load and validate a cache. Missing file returns None.

    A corrupt or unsupported cache is moved aside and treated as missing so a
    normal run can fall back to a full rebuild. The caller decides whether to
    continue; the displaced file is never deleted.
    """
    p = Path(path).expanduser()
    if not p.exists():
        return None
    try:
        with p.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return _quarantine(p, "corrupt: %s" % exc, log)
    try:
        data = migrate_cache(data)
    except CacheError as exc:
        return _quarantine(p, str(exc), log)
    errors = validate_cache(data)
    if errors:
        return _quarantine(p, "; ".join(errors[:5]), log)
    return data


def _quarantine(path: Path, reason: str, log) -> None:
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.with_suffix(path.suffix + ".corrupt-%s" % stamp)
    try:
        shutil.copy2(path, backup)
    except OSError:
        backup = path
    if log:
        log("cache ignored (%s). Backup: %s" % (reason, backup))
    else:
        print("cache ignored (%s). Backup: %s" % (reason, backup), file=os.sys.stderr)
    return None


def save_cache(data: Dict[str, Any], path: os.PathLike | str) -> Path:
    """Atomically write the cache and keep one .bak copy of the prior file."""
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    errors = validate_cache(data)
    if errors:
        raise CacheError("refusing to write invalid cache: %s" % "; ".join(errors[:5]))
    if p.exists():
        try:
            shutil.copy2(p, p.with_suffix(p.suffix + ".bak"))
        except OSError:
            pass
    fd, tmp_name = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=False)
            fh.write("\n")
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, p)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return p


def _day_ms(day: str) -> int:
    return int(_dt.datetime.combine(_dt.date.fromisoformat(day), _dt.time.min).timestamp() * 1000)


def merge_fragment(
    base: Optional[Dict[str, Any]],
    fragment: Dict[str, Any],
    window_start: str,
    collected_at: Optional[int] = None,
) -> Dict[str, Any]:
    """Merge a collected fragment into the full cache.

    Days inside the incremental window are replaced wholesale. Older days are
    immutable. PRs, commits, reviews, repo-day rows, and model-day rows are
    upserted by stable key, which makes repeated runs idempotent.
    """
    now_ms = collected_at or _now_ms()
    if base is None:
        out = empty_cache()
        out["days"] = copy.deepcopy(fragment.get("days", {}))
        out["prs"] = _dedupe_prs(fragment.get("prs", []))
        out["commits"] = _dedupe_commits(fragment.get("commits", []))
        out["reviews"] = _dedupe_reviews(fragment.get("reviews", []))
        out["repoDay"] = copy.deepcopy(fragment.get("repoDay", {}))
        out["modelDay"] = copy.deepcopy(fragment.get("modelDay", {}))
        out["repoNames"] = sorted(set(fragment.get("repoNames", [])))
        out["user"] = copy.deepcopy(fragment.get("user", {}))
        out["sourceState"] = copy.deepcopy(fragment.get("sourceState", {}))
        out["coverage"] = copy.deepcopy(fragment.get("coverage", {}))
        out["ghTotals"] = copy.deepcopy(fragment.get("ghTotals", {}))
        out["settings"] = copy.deepcopy(fragment.get("settings", {}))
    else:
        out = copy.deepcopy(base)

        days = {k: v for k, v in out.get("days", {}).items() if k < window_start}
        for day, row in fragment.get("days", {}).items():
            if day >= window_start:
                days[day] = copy.deepcopy(row)
        out["days"] = dict(sorted(days.items()))

        repo_day = {k: v for k, v in out.get("repoDay", {}).items() if k < window_start}
        for day, repos in fragment.get("repoDay", {}).items():
            if day >= window_start:
                repo_day[day] = copy.deepcopy(repos)
        out["repoDay"] = dict(sorted(repo_day.items()))

        model_day = {k: v for k, v in out.get("modelDay", {}).items() if k < window_start}
        for day, models in fragment.get("modelDay", {}).items():
            if day >= window_start:
                model_day[day] = copy.deepcopy(models)
        out["modelDay"] = dict(sorted(model_day.items()))

        prs = {_pr_key(p): p for p in out.get("prs", [])}
        for p in fragment.get("prs", []):
            prs[_pr_key(p)] = p
        out["prs"] = sorted(prs.values(), key=lambda p: (p.get("created", ""), p.get("repo", ""), p.get("number", 0)))

        commits = {_commit_key(c): c for c in out.get("commits", [])}
        for c in fragment.get("commits", []):
            commits[_commit_key(c)] = c
        out["commits"] = sorted(commits.values(), key=lambda c: (c[2], c[0], c[1]))

        reviews = {_review_key(r): r for r in out.get("reviews", [])}
        for r in fragment.get("reviews", []):
            reviews[_review_key(r)] = r
        out["reviews"] = sorted(reviews.values(), key=lambda r: (r[2], r[0], r[1]))

        out["repoNames"] = sorted(
            set(out.get("repoNames", []))
            | set(fragment.get("repoNames", []))
            | set(prs_keys_repos(out["prs"]))
            | {c[0] for c in out["commits"]}
            | {r[0] for r in out["reviews"]}
            | {name for repos in out["repoDay"].values() for name in repos}
        )
        out["user"] = {**out.get("user", {}), **fragment.get("user", {})}
        out["sourceState"] = _deep_merge(out.get("sourceState", {}), fragment.get("sourceState", {}))
        out["coverage"] = _merge_coverage(out.get("coverage", {}), fragment.get("coverage", {}))
        out["ghTotals"] = _deep_merge(out.get("ghTotals", {}), fragment.get("ghTotals", {}))
        out["settings"] = {**out.get("settings", {}), **fragment.get("settings", {})}

    out["schemaVersion"] = SCHEMA_VERSION
    out["lastCollectedAt"] = now_ms
    out["generatedAt"] = _dt.datetime.now().isoformat(timespec="seconds")
    return out


def prs_keys_repos(prs: Iterable[Dict[str, Any]]) -> set:
    return {p.get("repo", "") for p in prs if p.get("repo")}


def _pr_key(p: Dict[str, Any]) -> Tuple[str, Any]:
    return (str(p.get("repo", "")), int(p.get("number", 0) or 0))


def _commit_key(c: Iterable[Any]) -> Tuple[str, str]:
    values = list(c)
    if len(values) >= 3:
        return (str(values[0]), str(values[1]))
    return (str(values[0]), str(values[-1]))


def _review_key(r: Iterable[Any]) -> Tuple[str, Any]:
    values = list(r)
    return (str(values[0]), int(values[1] or 0))


def _dedupe_prs(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = {_pr_key(p): p for p in rows}
    return sorted(seen.values(), key=lambda p: (p.get("created", ""), p.get("repo", ""), p.get("number", 0)))


def _dedupe_commits(rows: Iterable[Iterable[Any]]) -> List[List[Any]]:
    seen = {_commit_key(c): list(c) for c in rows}
    return sorted(seen.values(), key=lambda c: (c[2], c[0], c[1]))


def _dedupe_reviews(rows: Iterable[Iterable[Any]]) -> List[List[Any]]:
    seen = {_review_key(r): list(r) for r in rows}
    return sorted(seen.values(), key=lambda r: (r[2], r[0], r[1]))


def _deep_merge(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(a)
    for key, value in (b or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _merge_coverage(a: Dict[str, List[str]], b: Dict[str, List[str]]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = dict(a or {})
    for source, span in (b or {}).items():
        if not span:
            continue
        low, high = span[0], span[1]
        if source in out and out[source]:
            low = min(out[source][0], low)
            high = max(out[source][1], high)
        out[source] = [low, high]
    return out


def cache_age_days(data: Dict[str, Any]) -> Optional[float]:
    last = data.get("lastCollectedAt") or 0
    if not last:
        return None
    return max(0.0, (_now_ms() - int(last)) / 86400000.0)
