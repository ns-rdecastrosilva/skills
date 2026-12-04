# Cache schema and merge contract

The cache is a complete normalized dataset, not a delta log. It is written with
`schemaVersion: 1` and must be able to render the report without rescanning a
single source.

## Layout

```json
{
  "schemaVersion": 1,
  "generatedAt": "2026-01-08T10:00:00",
  "lastCollectedAt": 1767866400000,
  "user": {"login": "octocat", "name": "Octo Cat", "created": "2020-01-01"},
  "sourceState": {"github": {"login": "octocat", "collectedThrough": "2026-01-08"}},
  "coverage": {"github": ["2026-01-01", "2026-01-08"]},
  "ghTotals": {"totalCommitContributions": 10},
  "days": {"2026-01-05": {"gh": 3, "h": 1.2, "ag": [0, 0, 1], "hh": [0, 1]}},
  "prs": [{"repo": "acme/app", "number": 1, "created": "2026-01-05", "merged": "", "state": "open"}],
  "commits": [["acme/app", "abc123", "2026-01-05"]],
  "reviews": [["acme/app", 2, "2026-01-05"]],
  "repoDay": {"2026-01-05": {"acme/app": [19.0, 15, 3]}},
  "modelDay": {"2026-01-05": {"claude|model-a": 500}},
  "repoNames": ["acme/app"],
  "settings": {"ratio": 15.92, "estimateOverrideMonths": ["2026-07"]}
}
```

`ag` is always 144 integers and `hh` is always 24 integers when present. The
validator rejects other lengths so a corrupt row cannot silently skew uptime.

## Incremental merge

Let `W` be the window start (`lastCollectedAt - overlap-days`, or `--since`).

- `days`: keep every key `< W`; replace every key `>= W` with the new fragment.
  The fragment contains a zero-filled row for every date from `W` to today, so
  a day whose only activity disappeared is cleared rather than stale.
- `repoDay` and `modelDay`: same replacement rule.
- `prs`: upsert by `(repo, number)`. A PR updated in the window can change
  state or gain a merge date.
- `commits`: upsert by `(repo, sha)`.
- `reviews`: upsert by `(repo, number)`.
- `repoNames`: union of the old index, new PR/commit/review repos, and current
  repo-day keys.
- `coverage`: per-source min/max date union.
- `settings.ratio`: computed on the first full run and then reused, so an
  incremental run cannot change estimates for old days.

## Idempotency

Running the same fragment twice must produce the same `days`, `prs`,
`commits`, `reviews`, `repoDay`, `modelDay`, and `repoNames`. Only
`lastCollectedAt`/`generatedAt` change. The merge layer implements this with
dictionaries keyed by stable identifiers and full-day replacement.

## What the cache must not contain

- message text, prompts, tool output, code, diffs;
- PR titles or descriptions;
- git history;
- absolute local paths, home directories, credentials, or tokens.

Repository names are kept because the report groups work by repository. They
are metadata, not content.
