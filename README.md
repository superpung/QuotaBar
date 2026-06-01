<!-- Language switcher -->
English · [简体中文](README.zh-CN.md)

# QuotaBar

A macOS menu bar plugin to watch your balance, usage, logs and API tokens across
multiple [new-api](https://github.com/QuantumNous/new-api) platforms at a glance.

new-api is a self-hostable LLM API gateway ("中转站"). If you run accounts on
several new-api deployments, QuotaBar keeps them all in your menu bar — much like
[CodexBar](https://github.com/steipete/CodexBar) does for Codex/Claude, but for
new-api relays.

It is a single dependency-free Python file built on
[SwiftBar](https://github.com/swiftbar/SwiftBar) — read it before trusting it
with your tokens.

> v0.5.0 · read-only: it never changes anything on your relays.

## Features

- Menu bar shows the total balance across platforms, or one chosen platform.
- Per platform: remaining and used quota, request count, group.
- Today's spend with RPM/TPM, a 7-day sparkline, and the month-to-date total.
- Recent activity (model, cost, tokens, age) and API tokens with expiry.
- Currency, quota unit and platform name auto-detected from each server.
- Errors are isolated per platform, so one relay being down never blanks the menu.

## Screenshot

```
 $12.47
 ─────────────────────────────
 QuotaBar
 Relay A          $12.47
   Remaining: $12.47
   Used: $2.40
   Requests: 4,821
   Group: vip
   ── Today
        Spent: $0.17
        RPM 12   TPM 3,400
   ── Usage
        Last 7d  ▂▁▁▄▂▂█  $0.75
        Month    $2.34
   ── Recent activity
        gpt-4o  $0.003
            1,200↑ 300↓ · 1m ago
   ── API Tokens (2)
        prod  $1.00
            expires in 2d
   ── Open console · new-api v0.8.x
 ─────────────────────────────
 Total balance: $12.47
 Today usage: $0.17
 Refresh · Edit config
```

## Install

### Quick install (recommended)

```bash
curl -fsSL https://github.com/superpung/QuotaBar/releases/latest/download/install.sh | bash
```

This installs SwiftBar (via Homebrew, if it isn't already there), drops the
plugin into your SwiftBar folder, creates a starter config and opens it for you
to fill in. Re-run it any time to upgrade — it never overwrites your config.

Then add at least one platform to the config:
- `base_url` — e.g. `https://relay.example.com`
- `user_id` — your numeric user id (on the console settings page)
- `access_token` — a System Access Token from *personal settings → Generate
  System Access Token* (not your `sk-...` relay key)

### Manual install

```bash
brew install --cask swiftbar
git clone https://github.com/superpung/QuotaBar.git
cd QuotaBar
chmod +x plugin/quotabar.5m.py
python3 plugin/quotabar.5m.py --init   # writes ~/.config/quotabar/config.json
# then symlink it into your SwiftBar plugin folder and SwiftBar → Refresh All:
ln -s "$(pwd)/plugin/quotabar.5m.py" "$HOME/<your-SwiftBar-plugin-folder>/quotabar.5m.py"
```

The `5m` in the filename is the refresh interval; rename to `quotabar.1m.py`,
`quotabar.10m.py`, etc. to change it (keep it ≥ ~1m, relays rate-limit). With the
quick installer, set `QUOTABAR_REFRESH=1m` before running to do the same.

## Configuration

`quota_per_unit` and `currency_symbol` are optional — they are auto-detected from
each server's `/api/status`. A minimal platform entry is just `base_url`,
`user_id` and `access_token`. See [`config.example.json`](config.example.json).

The menu bar shows the total balance by default. To show one platform instead,
set `menu_bar` to `platform` and `menu_bar_platform` to its name.

## Requirements

- macOS 11 (Big Sur) or later
- [SwiftBar](https://github.com/swiftbar/SwiftBar)
- `python3` (standard library only — nothing to install)

## Security

Your config holds System Access Tokens, so `--init` writes it to
`~/.config/quotabar/` with permissions `0600`. QuotaBar only talks to the
platforms you configure, and sends no telemetry.

## Documentation

- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — setup, config, testing, releasing
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — how the plugin works
- [docs/NEWAPI_API.md](docs/NEWAPI_API.md) — the new-api endpoints used
- [AGENTS.md](AGENTS.md) — guidance for contributors and AI agents

## License

[MIT](LICENSE) © 2026 Super Lee. Not affiliated with new-api, SwiftBar or CodexBar.
