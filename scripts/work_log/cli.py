"""Command-line entry point for ``rs-work-log``."""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from work_log import __version__  # type: ignore
    from work_log.cache import DEFAULT_CACHE, load_cache, merge_fragment, save_cache  # type: ignore
    from work_log.collect import DEFAULT_OVERLAP_DAYS, collect_fragment  # type: ignore
    from work_log.report import build_report  # type: ignore
else:
    from . import __version__
    from .cache import DEFAULT_CACHE, load_cache, merge_fragment, save_cache
    from .collect import DEFAULT_OVERLAP_DAYS, collect_fragment
    from .report import build_report


def _day_from_ms(value: int) -> str:
    return _dt.datetime.fromtimestamp(int(value) / 1000.0).strftime("%Y-%m-%d")


def _dir_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rs-work-log",
        description="Build a self-contained, private work-log report from local AI tools and GitHub metadata.",
    )
    parser.add_argument("--full", action="store_true", help="ignore the cache and rescan all history")
    parser.add_argument("--cache", default=str(DEFAULT_CACHE), help="cache path (default: ~/.rs/work-log.json)")
    parser.add_argument("--out", default="./report.html", help="output HTML path (default: ./report.html)")
    parser.add_argument("--open", action="store_true", dest="open_report", help="open the report after building")
    parser.add_argument("--no-build", action="store_true", help="collect and update the cache without building HTML")
    parser.add_argument("--build-only", action="store_true", help="build HTML from the existing cache")
    parser.add_argument("--since", help="incremental scan start date (YYYY-MM-DD)")
    parser.add_argument(
        "--overlap-days",
        type=int,
        default=DEFAULT_OVERLAP_DAYS,
        help="days before the last collection to rescan (default: %d)" % DEFAULT_OVERLAP_DAYS,
    )
    parser.add_argument("--no-github", action="store_true", help="skip GitHub collection")
    parser.add_argument("--json", action="store_true", help="print a machine-readable summary and nothing else")
    parser.add_argument("--quiet", action="store_true", help="only print warnings and errors")
    parser.add_argument("--version", action="version", version="rs-work-log " + __version__)
    return parser


def _summary(cache: Dict[str, Any], cache_path: Path, out_path: Optional[Path], warnings: List[str]) -> Dict[str, Any]:
    days = cache.get("days") or {}
    active = [row for row in days.values() if (row.get("h") or 0) >= 0.25]
    return {
        "ok": True,
        "cache": str(cache_path),
        "cacheBytes": _dir_size(cache_path),
        "report": str(out_path) if out_path else None,
        "days": len(days),
        "activeDays": len(active),
        "hours": round(sum((row.get("h") or 0) for row in days.values()), 1),
        "tokens": int(sum((row.get("ctf") or 0) + (row.get("otf") or 0) for row in days.values())),
        "prs": len(cache.get("prs") or []),
        "commits": len(cache.get("commits") or []),
        "reviews": len(cache.get("reviews") or []),
        "warnings": warnings,
        "schemaVersion": cache.get("schemaVersion"),
    }


def run(args: argparse.Namespace) -> Dict[str, Any]:
    cache_path = Path(args.cache).expanduser()
    out_path = Path(args.out).expanduser()
    messages: List[str] = []
    warnings: List[str] = []

    if args.build_only:
        cache = load_cache(cache_path, log=messages.append)
        if cache is None:
            raise SystemExit("No usable cache at %s. Run without --build-only first." % cache_path)
        out = build_report(cache, out_path)
        summary = _summary(cache, cache_path, out, warnings)
        summary["mode"] = "build-only"
        if args.open_report:
            webbrowser.open(out.resolve().as_uri())
        return summary

    full = bool(args.full)
    cache = None if full else load_cache(cache_path, log=messages.append)
    if not full and cache is None:
        full = True
        warnings.append("cache missing or unusable; falling back to a full scan")

    if args.since:
        try:
            window_start = _dt.date.fromisoformat(args.since).isoformat()
        except ValueError:
            raise SystemExit("--since must be YYYY-MM-DD")
    elif full or not cache:
        window_start = "1970-01-01"
    else:
        last = int(cache.get("lastCollectedAt") or 0)
        if last <= 0:
            full = True
            window_start = "1970-01-01"
        else:
            overlap = max(0, int(args.overlap_days))
            window_start = _day_from_ms(last - overlap * 86400000)

    fragment, collect_warnings = collect_fragment(
        home=Path.home(),
        window_start=window_start,
        full=full,
        use_github=not args.no_github,
        cached=cache,
    )
    warnings.extend(collect_warnings)

    merged = merge_fragment(cache, fragment, window_start)
    save_cache(merged, cache_path)

    out: Optional[Path] = None
    if not args.no_build:
        out = build_report(merged, out_path)
        if args.open_report:
            webbrowser.open(out.resolve().as_uri())

    summary = _summary(merged, cache_path, out, warnings)
    summary["mode"] = "full" if full else "incremental"
    summary["windowStart"] = window_start
    summary["messages"] = messages
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = run(args)
    except SystemExit:
        raise
    except Exception as exc:  # surface a clean error instead of a traceback
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}))
        else:
            print("rs-work-log: %s" % exc, file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
        return 0

    if not args.quiet:
        for message in summary.get("messages") or []:
            print(message)
        print(
            "%s: %d days (%d active), %.1f active hours, %s tokens, %d PRs, %d commits"
            % (
                summary["mode"],
                summary["days"],
                summary["activeDays"],
                summary["hours"],
                "{:,}".format(summary["tokens"]),
                summary["prs"],
                summary["commits"],
            )
        )
        print("cache: %s (%d KB)" % (summary["cache"], summary["cacheBytes"] // 1024))
        if summary.get("report"):
            print("report: %s" % summary["report"])
    for warning in summary.get("warnings") or []:
        print("warning: %s" % warning, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
