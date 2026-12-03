# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/) and this project adheres to
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.6.0] - 2026-12-03

### Added
- Platform adapters selected by `platforms[].type`, with AIHubMix account
  balances, API tokens, and available model counts in the shared menu.
- DeepSeek account balance support for USD and CNY.
- One-click `install.sh`, attached to every release. It installs SwiftBar (if
  needed), drops the plugin into your SwiftBar folder, scaffolds a config and
  refreshes — `curl -fsSL .../releases/latest/download/install.sh | bash`. A
  GitHub Actions workflow attaches the installer and plugin to each release.

### Changed
- Show the most recently used platform's abbreviation and balance in the menu
  bar by default, and sort the dropdown by most recent usage.
- Group the total balance by displayed currency.

## [0.5.0] - 2026-06-01

### Changed
- Renamed the repository to **QuotaBar**; the config directory is now
  `~/.config/quotabar/` and the env vars are `QUOTABAR_CONFIG` /
  `QUOTABAR_TIMEOUT` (previously `newapi-monitor` / `NEWAPI_MONITOR_*`).
- `line()` now emits SwiftBar's exact `title | params` format (a single `|`
  separator, space-separated params). This fixes colored lines silently losing
  their font, so balance rows are now **both** colored and monospaced — the
  0.4.0 "color or font, never both" workaround is no longer needed.
- The menu-bar title now uses the default system font (no longer monospaced).
- Dropdown data rows share one font size so the number columns line up evenly.
- Inactive platforms, recent-activity lines and token expiry countdowns are now
  muted.
- Footer "Today spent" renamed to "Today usage".

### Fixed
- **Edit config** did nothing (it called `/usr/bin/open` with no file). It now
  opens the config in the default text editor (`open -t`).

## [0.4.0] - 2026-06-01

### Added
- Month-to-date spend per platform (computed from `/api/data/self`).

### Changed
- Renamed the footer "Today" line to "Today spent".
- A line now uses either a status/label color or the monospaced font, never
  both — SwiftBar ignores a custom font on colored ("enabled") menu items, so
  data rows are monospaced and color is reserved for the tab-aligned top-level
  balance and muted section labels.

## [0.3.0] - 2026-06-01

### Added
- `menu_bar` mode `platform` with `menu_bar_platform` to show a single chosen
  platform's balance in the menu bar (instead of the aggregate total).

### Changed
- Renamed the plugin file to `plugin/quotabar.5m.py`.
- Column alignment: recent-activity model + cost and token name + balance align
  via monospaced, CJK-aware space padding; the top-level platform name + balance
  aligns via a tab stop (parent menu items don't reliably honor a custom font).
  Long names are truncated to an ellipsis.
- Footer shows **Total balance** and **Today** on separate lines.
- Narrow menu-bar icon (`bolt.fill`).
- Every line that shows numbers now uses a monospaced font.
- Internal: f-strings throughout, `fetch_platform` split into small helpers,
  clean pylint 10/10 (config in `pyproject.toml`).
- `menu_bar` values shortened to `total | platform | lowest | count | icon`
  (old `*_balance` / `*_count` / `*_only` names still accepted).

### Removed
- SF Symbol icons inside the dropdown (kept only on the menu-bar icon) — they
  did not render reliably on all setups and broke column alignment.

## [0.2.0] - 2026-06-01

### Added
- 7-day spend sparkline per platform (from `GET /api/data/self`).
- Auto-detection of quota unit, currency symbol and platform name from each
  server's public `GET /api/status` — `quota_per_unit` / `currency_symbol` are
  now optional in the config.
- API token expiry countdowns.
- new-api server version shown per platform.
- `lowest_balance` menu-bar mode (early low-balance warning).
- Today's total spend shown in the footer.
- SF Symbol icons and monospaced alignment throughout the menu.

### Changed
- Renamed the product to **QuotaBar**.
- Money formatting trims trailing zeros for sub-unit costs (e.g. `$0.003`).
- README is now bilingual (English default + 简体中文).

## [0.1.0] - 2026-06-01

### Added
- Initial release: single-file SwiftBar plugin (`plugin/new-api.5m.py`).
- Multi-platform monitoring of new-api deployments.
- Per-platform: remaining balance, used quota, request count, group, today's
  spend/RPM/TPM, recent consume logs, and API tokens.
- Aggregate balance in the menu bar (`total_balance` / `platform_count` /
  `icon_only`).
- `--init` to scaffold `~/.config/quotabar/config.json` (mode 0600).
- Graceful per-platform error isolation; the menu never goes blank.

[Unreleased]: https://github.com/superpung/QuotaBar/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/superpung/QuotaBar/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/superpung/QuotaBar/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/superpung/QuotaBar/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/superpung/QuotaBar/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/superpung/QuotaBar/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/superpung/QuotaBar/releases/tag/v0.1.0
