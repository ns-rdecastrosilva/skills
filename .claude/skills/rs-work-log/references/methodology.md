# Hours, concurrency, and estimation

These formulas are intentionally copied from the reference report so the
numbers keep their meaning. Do not "improve" them silently.

## Constants

| Name | Value |
|---|---|
| `GAP` | 20 minutes |
| `TAIL` | 2 minutes per active block |
| `DAY_CAP` | 16 hours |
| `EST_CAP` | 12 hours |
| `BIN` | 10 minutes |
| `DAY_BINS` | 144 |
| `WEEK_BINS` | 1,008 |

## Active minutes per day

For a sorted, de-duplicated list of timestamps, sum every consecutive gap that
is `<= GAP`, then add `TAIL` for each block. A gap above `GAP` starts a new
block. Cap at `DAY_CAP`.

Prompt-only Claude history uses a 45-minute gap instead of 20 minutes because a
single prompt can drive a long agent turn.

Dense Claude transcripts and OpenCode messages are combined before applying the
20-minute rule. Conductor and Copilot use distinct 10-minute bins: each bin
contributes 10 minutes, capped at `DAY_CAP`.

The credited day total is:

```text
real = max(prompt_minutes, dense_minutes, conductor_coverage, copilot_coverage)
```

## Estimates

If a day has no timestamped source but Claude aggregate stats report messages:

```text
estimate = min(message_count / ratio, EST_CAP * 60)
```

`ratio` is messages per active minute. It is calibrated on days that have both
message counts and real minutes (the reference uses March/April), stored in
`settings.ratio`, and reused by later incremental runs. If no calibration is
possible, use 15.

The legacy `2026-07` override is stored in `settings.estimateOverrideMonths`
for byte-for-byte parity with the original dataset. It only applies when
`estimate > real` in that month.

## Tool split

Scale Claude+Conductor, OpenCode, and Copilot minutes so their sum equals the
credited day total. If only an estimate exists, credit all of it to Claude.

## Concurrency and uptime

Build a set of active session keys per 10-minute bin:

- one key per Claude session (`cl:`), OpenCode session (`oc:`), Conductor
  session (`cd:`), Copilot Chat session (`cp:`), Copilot Agent session (`ca:`);
- a session is active in every bin from its first message to the next message
  when the gap is `<= GAP`.

For each day, emit 144 counts. `peak` is the maximum non-zero count, `avg` the
mean of non-zero bins, `cov` the number of non-zero bins times 10 minutes.
The weekly ribbon concatenates 7 × 144 counts and renders 1,008 segments.

`asess` is the number of distinct session keys that emitted an event that day.

## Repository attribution

- Claude history/transcripts and OpenCode: attribute the whole session duration
  and tokens to the session's start day, then scale that day's repository
  minutes so they sum to the credited day total.
- Conductor and Copilot: attribute active 10-minute bins to each day they occur.

Repository paths are mapped to known owner/repo names by matching a known
repository basename in the path. Unknown paths are dropped instead of being
shown as local directories.

## Models

Fresh tokens are input + output. Cache tokens are separate. Claude models come
from transcript usage; OpenCode models come from assistant message metadata.
Conductor and Copilot do not expose per-session tokens.
