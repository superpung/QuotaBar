# Architecture

The whole plugin is one file, `plugin/quotabar.5m.py`. This document explains how
it is organized and why.

## Execution model

SwiftBar runs the executable on a fixed schedule (encoded in the filename, e.g.
`5m`) and on demand (click → `refresh=true`). The script:

1. Parses `argv` — `--init` writes the example config and exits.
2. Loads the JSON config (or renders a setup screen if it's missing/invalid).
3. For each enabled platform, calls the new-api management API and collects a
   result dict.
4. Prints a SwiftBar menu to stdout and exits 0.

There is no daemon and no persistent state. Each refresh is a clean run. This
keeps the plugin simple and crash-proof: the worst case is a stale menu until
the next refresh.

## Module map (sections within the single file)

| Section            | Responsibility                                             |
| ------------------ | ---------------------------------------------------------- |
| Constants/config   | Paths, colors, `EXAMPLE_CONFIG`, `load_config`, `--init`.  |
| HTTP client        | `api_get()` — one GET against a platform, returns `data`.  |
| Data collection    | `fetch_platform()` — orchestrates the per-platform calls.  |
| Formatting helpers | `fmt_money`, `fmt_int`, `fmt_age`, `sanitize`.             |
| Rendering          | `line`, `sep`, `render_*` — emit SwiftBar lines.           |
| Entry point        | `main()` — wiring + a top-level catch-all.                 |

The split between **data collection** (returns dicts, never prints) and
**rendering** (prints, never fetches) is deliberate: it makes the rendering
testable by mocking `api_get`, and keeps network concerns out of the menu logic.

## Error isolation

Three layers, outermost wins:

1. `api_get()` converts every transport/HTTP/business failure into an
   `ApiError` with a short message.
2. `fetch_platform()` catches `ApiError`. The *primary* call
   (`/api/user/self`) failing marks the whole platform as errored (`ok=False`);
   *secondary* calls (today's stats, logs, tokens) failing just degrade that
   section to "unavailable" while the rest of the platform still renders.
3. `main()` wraps `render()` in a catch-all so any unexpected exception still
   produces a valid menu (`new-api ⚠️`) instead of a blank menu bar.

Net effect: one dead platform shows `⚠️` next to its name; the others render
normally; a programming bug shows an error item rather than nothing.

## new-api specifics baked in

- **Auth**: two headers (`Authorization` = System Access Token, `New-Api-User`
  = user id). See `docs/NEWAPI_API.md`.
- **Quota→money**: integer quota ÷ `quota_per_unit` (default 500000) = currency.
  Configurable per platform because operators can change `QuotaPerUnit`.
- **Pagination**: `p` + `page_size`; data is `{page,page_size,total,items}`.
- **Log types**: `2 == consume`; the plugin filters logs/stats to consume so the
  "Recent activity" and "Today" sections reflect spend, not top-ups.

## Menu structure produced

```
<menu bar: total / single-platform / lowest balance, count, or icon>
---
QuotaBar
<Platform>  <balance>            (name aligned; colored by threshold)
  Remaining / Used / Requests / Group / User
  --- Today: Spent, RPM, TPM
  --- Usage: last-N-day sparkline + total, month-to-date total
  --- Recent activity (model · cost ; tokens · age)
  --- API Tokens (name · remaining · status · expiry)
  --- Open console · new-api <version>
… repeated per platform …
---
Total balance
Today usage
Refresh · Edit config · Documentation · version
```

`line()` emits SwiftBar's exact `title | params` format — one `|` between the
title and the parameters, single spaces between parameters. (Getting this wrong
silently breaks the *second* parameter on a line, which is why earlier colored
rows appeared to lose their `font`.) With that fixed, a row can be **both**
colored and monospaced, so the balance rows are aligned and threshold-colored at
the same time. Submenu columns (model/cost, token/balance) are space-padded to a
shared width; over-long names are truncated with `…`. SF Symbols are used only
for the menu-bar icon, not in the dropdown.

## Per-platform fetch order

`fetch_platform()` calls, in order (only the first is fatal):

1. `GET /api/status` — public; supplies `quota_per_unit`, currency symbol,
   `system_name` (display-name fallback) and `version`. Auto-detection so the
   config can be minimal; explicit config overrides it.
2. `GET /api/user/self` — **fatal** if it fails (the platform row shows `⚠️`).
3. `GET /api/log/self/stat` (today) · `GET /api/data/self` (sparkline +
   month-to-date, one request) · `GET /api/log/self` (recent logs) ·
   `GET /api/token/` (API tokens) — all non-fatal.

Every request is a `GET`: the plugin is a read-only monitor and never mutates
new-api state.

## Why Python (vs shell/Swift)

- The work is HTTP + JSON across N platforms; Python's stdlib does this with no
  dependencies, unlike shell (`jq` required) and with far less ceremony than a
  compiled Swift binary that users would have to trust/build.
- Single-file Python is the most common SwiftBar idiom and the easiest for
  contributors to read and for users to audit before pasting in their tokens.

## Extending

- **New per-platform metric**: add a call in `fetch_platform()` (wrapped in
  `try/except ApiError`, non-fatal) and a block in `render_platform()`.
- **Admin-only views** (e.g. channel health via `GET /api/channel/`): gate on
  the role returned by `/api/user/self` and add a submenu.
- **New menu-bar mode**: extend the `display.menu_bar` branch in `render()`.
