---
name: rs-work-log
description: Build an interactive, self-contained work-log report from local AI-tool timestamps and GitHub metadata. Use when the user asks for a work log, activity report, contribution heatmap, AI usage/uptime report, "what did I do" summary, or wants to refresh a cached `/rs-work-log`.
---

# RS Work Log

Build one shareable HTML file from a complete local cache. The report is private
by construction: it reads timestamps, counters, models, repository names, and
GitHub PR/commit metadata only.

## Inputs

Accept any of:

- no arguments: incremental refresh and build `./report.html`;
- `--full`: ignore the cache and rescan all history;
- `--cache PATH`: cache override (default `~/.rs/work-log.json`);
- `--out PATH`: report override (default `./report.html`);
- `--open`: open the report in the browser after building;
- `--since YYYY-MM-DD`: force an incremental window start;
- `--overlap-days N`: rescan overlap before the last collection (default 14);
- `--no-build`: update the cache only;
- `--build-only`: rebuild HTML from the cache without scanning;
- `--no-github`: local sources only;
- `--json`: machine-readable summary;
- `--quiet`: suppress progress output.

Resolve the helper directory in this order: `$RS_SCRIPTS` when set, otherwise
`$HOME/.rs-skills/scripts`. Then run:

```bash
python3 "$RS/WORK_LOG"
```

where `RS` is the helper directory, run:

```bash
python3 "$RS/work_log/cli.py"
```

The package also supports `PYTHONPATH="$RS" python3 -m work_log`.

## Modes

### Incremental (default)

1. Load `~/.rs/work-log.json`.
2. Set the window to `lastCollectedAt - overlap-days`.
3. Rescan every source inside the window, including a safe overlap so late
   writes and updated PRs are not missed.
4. Recompute only days inside the window. Replace those day rows in the cache;
   keep older days immutable.
5. Upsert PRs by `repo + number`, commits by `repo + sha`, reviews by
   `repo + number`, and repo/model day rows by day.
6. Rebuild the report from the full cache.

Running the same command twice without new activity is idempotent: no duplicate
PRs, commits, reviews, days, or repo/model rows.

### Full (`--full`)

Ignore and replace the cache, scan all history, write a new cache, then build.
Use it for the first run, after a cache schema change, or when the user asks for
a clean rebuild.

### Build only (`--build-only`)

Read the existing cache and rewrite the HTML. No source is touched. This is the
right choice after editing the template or when the report was deleted.

## Cache

Default: `~/.rs/work-log.json`, mode `0600`, written atomically with a `.bak`
copy. The cache is the source of truth and keeps the complete normalized
history, not deltas.

Top-level schema (`schemaVersion: 1`):

| Key | Meaning |
|---|---|
| `generatedAt`, `lastCollectedAt` | run timestamps |
| `user` | GitHub login, display name, account creation date |
| `sourceState`, `coverage` | cursors and first/last date per source |
| `ghTotals` | GitHub contribution counters |
| `days` | per-day metrics, 144 ten-minute agent bins (`ag`), 24-hour histogram (`hh`) |
| `prs` | `[{repo, number, created, merged, state}]` |
| `commits` | `[[repo, sha, date]]` |
| `reviews` | `[[repo, number, date]]` |
| `repoDay` | `{day: {repo: [minutes, tokens, sessions]}}` |
| `modelDay` | `{day: {"source|model": tokens}}` |
| `repoNames`, `settings` | index and calibration ratio |

Per-day metrics: `gh, pc, pm, gc, h, est, cm, om, cp, ctf, ctc, otf, otc, cost,
cmsg, csess, ctools, chsess, ctsess, osess, cmin, peak, avg, cov, asess, cdmsg,
cpmsg`, plus `ag` (144 bins) and `hh` (24 counts).

A corrupt or unsupported cache is moved to `work-log.json.corrupt-<timestamp>`
and the run falls back to a full scan with a clear warning. Never delete a
displaced cache automatically.

See `references/cache-schema.md` for the merge contract.

## Sources

| Source | Read | Notes |
|---|---|---|
| GitHub | contribution calendar (GraphQL), authored PRs, commits, reviews (Search API) | `gh` must be authenticated; capped at 1,000 search results per kind |
| Claude Code | `~/.claude/stats-cache.json`, `history.jsonl`, `projects/**/*.jsonl` | timestamps + usage only |
| OpenCode | `~/.local/share/opencode/opencode.db` (`session_v2`, `session_message`) | read-only SQLite; timestamps, tokens, cost, model |
| Conductor | `~/Library/Application Support/com.conductor.app/conductor.db` | timestamps and workspace/repo metadata |
| Copilot Agent | `~/.copilot/session-state/*/events.jsonl` | timestamps; empty shells ignored |
| Copilot Chat | VS Code `workspaceStorage/*/chatSessions/*` | actual requests only |

Every source is optional. A missing database, missing directory, or
unauthenticated `gh` produces a warning and an empty contribution; it never
aborts the run.

## Hours methodology

Keep these rules unless the user explicitly asks for a different model:

- 20-minute inactivity gap ends an AI-active block; 2-minute tail per block.
- Prompt-only Claude history allows a 45-minute gap.
- Conductor and Copilot use 10-minute bins.
- Per-day cap: 16 h. Estimated days (message-volume only) cap at 12 h.
- Tool split is scaled to the credited day total.
- Concurrency and the uptime ribbon use 144 ten-minute bins/day; 1,008
  segments/week.
- Calibration ratio is frozen in `settings.ratio` after the first full run so
  incremental estimates stay stable.

See `references/methodology.md` for the formulas.

## Report

The build reads the cache and injects minified JSON into
`scripts/work_log/assets/report_template.html` with `assets/app.js`. The
result:

- is one HTML file with no external fonts, CDNs, images, or data files;
- works offline from `file://`;
- defaults to English with an EN/PT toggle;
- contains the contribution heatmap, 10-minute uptime ribbon, charts, filters,
  monthly table, repo/initiative panels, records, models, and coverage footer.

Before reporting success, verify:

```bash
python3 - <<'PY'
from pathlib import Path
import re
h = Path("report.html").read_text()
assert not re.search(r"<script[^>]+src=", h, re.I)
assert not re.search(r"<link[^>]+href=[\"']https?://", h, re.I)
assert "fetch(" not in h
assert "__DATA_JSON__" not in h
assert 'data-lang="pt"' in h and 'data-lang="en"' in h
assert "/Users/" not in h and "/home/" not in h and "file://" not in h
print("report ok")
PY
```

## Privacy and safety

- Never read or store message text, prompt text, code, diffs, PR titles, PR
  descriptions, or git history.
- Never commit `~/.rs/work-log.json`, `report.html`, or any generated data.
- Do not print the cache path's contents or tokens in chat.
- The cache contains timestamps and repository names; treat it as personal
  data. Keep mode `0600` and do not upload it.
- Missing or broken sources degrade coverage, not the run. Report the warnings
  instead of guessing.

## Failure handling

| Situation | Action |
|---|---|
| cache absent | run a full scan and say so |
| cache corrupt/unsupported | quarantine, warn, run full |
| `gh` missing or unauthenticated | keep local sources, warn, build |
| GitHub rate limit | retry with backoff, then warn and keep partial results |
| source DB locked | warn, skip that source, build with the rest |
| report validation fails | stop, show the leaked token/path, fix before writing |
