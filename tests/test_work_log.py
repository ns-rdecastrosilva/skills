"""Schema, merge, aggregation, and report tests for rs-work-log."""

from __future__ import annotations

import datetime as _dt
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from work_log.aggregate import build_fragment  # noqa: E402
from work_log.cache import (  # noqa: E402
    CacheError,
    load_cache,
    merge_fragment,
    save_cache,
    validate_cache,
)
from work_log.collect import collect_fragment  # noqa: E402
from work_log.report import build_dataset, build_report, render_html, validate_html  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "work_log_min.json"


def fixture() -> dict:
    return json.loads(FIXTURE.read_text())


def synthetic_raw() -> dict:
    base = _dt.datetime(2026, 1, 5, 9, 0).timestamp()
    return {
        "calendar": {"2026-01-05": 3},
        "prs": [
            {
                "repo": "acme/app",
                "number": 1,
                "created": "2026-01-05",
                "merged": "2026-01-06",
                "state": "closed",
            }
        ],
        "commits": [["acme/app", "abc123", "2026-01-05"]],
        "reviews": [["acme/app", 2, "2026-01-05"]],
        "stats": {
            "days": {
                "2026-01-05": {
                    "messageCount": 100,
                    "sessionCount": 2,
                    "toolCallCount": 5,
                }
            },
            "tokens": {"2026-01-05": 1000},
        },
        "hist": [
            {"ts": base + i * 300, "session": "s1", "project": "/work/acme/app"}
            for i in range(4)
        ],
        "tr": [
            {"ts": base + i * 300, "session": "t1", "cwd": "/work/acme/app"}
            for i in range(4)
        ],
        "tr_usage": [
            {"ts": base, "session": "t1", "model": "model-a", "fresh": 500, "cache": 200}
        ],
        "oc": [
            {
                "ts": base + 3600,
                "session": "o1",
                "type": "assistant",
                "tokens": {"input": 10, "output": 5, "cache_read": 2},
                "cost": 0.1,
                "model": "model-b",
                "directory": "/work/acme/app",
            }
        ],
        "oc_sessions": {"o1": {"start": base}},
        "cond": {"sessions": {}, "messages": []},
        "cop_chat": {},
        "cop_agent": {},
    }


class CacheTests(unittest.TestCase):
    def test_fixture_is_valid(self):
        self.assertEqual(validate_cache(fixture()), [])

    def test_rejects_bad_bins(self):
        cache = fixture()
        cache["days"]["2026-01-05"]["ag"] = [0] * 10
        errors = validate_cache(cache)
        self.assertTrue(any("144" in error for error in errors))

    def test_corrupt_cache_is_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "work-log.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertIsNone(load_cache(path))
            self.assertTrue(list(Path(tmp).glob("work-log.json.corrupt-*")))

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "work-log.json"
            save_cache(fixture(), path)
            loaded = load_cache(path)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["days"], fixture()["days"])
            self.assertTrue(path.with_suffix(".json.bak").exists() is False)

    def test_merge_is_idempotent(self):
        base = fixture()
        fragment = {
            "days": {"2026-01-08": fixture()["days"]["2026-01-05"]},
            "prs": [
                {
                    "repo": "acme/app",
                    "number": 2,
                    "created": "2026-01-08",
                    "merged": "",
                    "state": "open",
                }
            ],
            "commits": [["acme/app", "def456", "2026-01-08"]],
            "reviews": [],
            "repoDay": {"2026-01-08": {"acme/app": [1.0, 0, 1]}},
            "modelDay": {"2026-01-08": {"claude|model-a": 10}},
            "repoNames": ["acme/app"],
            "user": {},
            "sourceState": {},
            "coverage": {"github": ["2026-01-08", "2026-01-08"]},
            "ghTotals": {},
            "settings": {"ratio": 15.0},
        }
        once = merge_fragment(base, fragment, "2026-01-08")
        twice = merge_fragment(once, fragment, "2026-01-08")
        for key in ("days", "prs", "commits", "reviews", "repoDay", "modelDay", "repoNames"):
            self.assertEqual(once[key], twice[key], key)
        self.assertEqual(len(once["prs"]), 2)
        self.assertEqual(len([c for c in once["commits"] if c[0] == "acme/app"]), 2)

    def test_merge_keeps_older_days(self):
        base = fixture()
        fragment = {"days": {"2026-01-08": fixture()["days"]["2026-01-05"]}}
        merged = merge_fragment(base, fragment, "2026-01-08")
        self.assertIn("2026-01-05", merged["days"])
        self.assertIn("2026-01-08", merged["days"])


class AggregateTests(unittest.TestCase):
    def test_builds_day_metrics_and_bins(self):
        fragment = build_fragment(
            synthetic_raw(),
            window_start=None,
            collected_to="2026-01-07",
            known_repos=["acme/app"],
        )
        day = fragment["days"]["2026-01-05"]
        self.assertGreater(day["h"], 0)
        self.assertEqual(len(day["ag"]), 144)
        self.assertEqual(len(day["hh"]), 24)
        self.assertEqual(day["ctf"], 1500)
        self.assertEqual(day["otf"], 15)
        self.assertEqual(day["pc"], 1)
        self.assertEqual(fragment["days"]["2026-01-06"]["pm"], 1)
        self.assertEqual(day["gc"], 1)
        self.assertIn("acme/app", fragment["repoDay"]["2026-01-05"])
        self.assertEqual(
            sum(fragment["modelDay"]["2026-01-05"].values()), 515
        )

    def test_incremental_fragment_only_contains_window(self):
        fragment = build_fragment(
            synthetic_raw(),
            window_start="2026-01-06",
            collected_to="2026-01-07",
            known_repos=["acme/app"],
        )
        self.assertEqual(sorted(fragment["days"]), ["2026-01-06", "2026-01-07"])
        self.assertNotIn("2026-01-05", fragment["repoDay"])


class ReportTests(unittest.TestCase):
    def test_dataset_weeks(self):
        dataset = build_dataset(fixture())
        self.assertEqual(len(dataset["weeks"][0]["ag"]), 1008)
        self.assertEqual(dataset["meta"]["name"], "Octo Cat")
        self.assertEqual(dataset["meta"]["totalContributions"], 3)
        self.assertGreaterEqual(len(dataset["repos"]), 1)
        self.assertGreaterEqual(len(dataset["models"]), 1)

    def test_html_is_self_contained(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.html"
            build_report(fixture(), out)
            html = out.read_text(encoding="utf-8")
        self.assertEqual(validate_html(html), [])
        self.assertNotIn("<script src=", html)
        self.assertNotIn("fetch(", html)
        self.assertIn('data-lang="pt"', html)
        self.assertIn('data-lang="en"', html)
        self.assertIn('id="data"', html)
        self.assertNotIn("__DATA_JSON__", html)
        self.assertNotIn("/Users/", html)
        self.assertNotIn("/home/", html)
        self.assertNotIn("file://", html)

    def test_html_validation_catches_external_assets(self):
        html = render_html(build_dataset(fixture()))
        broken = html.replace("</head>", '<script src="https://example.com/x.js"></script></head>')
        self.assertTrue(validate_html(broken))


class MissingSourceTests(unittest.TestCase):
    def test_missing_sources_do_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            fragment, warnings = collect_fragment(
                home=fake_home,
                window_start="2026-01-01",
                full=True,
                use_github=False,
            )
        self.assertIn("days", fragment)
        self.assertTrue(warnings)
        self.assertEqual(fragment["prs"], [])

    def test_no_github_still_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            fragment, _ = collect_fragment(
                home=fake_home,
                window_start="2026-01-01",
                full=True,
                use_github=False,
            )
            cache = merge_fragment(None, fragment, "1970-01-01")
            out = Path(tmp) / "report.html"
            build_report(cache, out)
            self.assertTrue(out.exists())


if __name__ == "__main__":
    unittest.main()
