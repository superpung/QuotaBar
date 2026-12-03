<!-- Language switcher -->
English · [简体中文](README.zh-CN.md)

# QuotaBar

A macOS menu bar plugin to watch your balance, usage, logs and API tokens across
[new-api](https://github.com/QuantumNous/new-api) and custom platforms.

new-api is a self-hostable LLM API gateway ("中转站"). QuotaBar keeps multiple
gateway accounts in one menu, similar to how [CodexBar](https://github.com/steipete/CodexBar)
tracks Codex and Claude usage.

It is a single dependency-free Python file built on
[SwiftBar](https://github.com/swiftbar/SwiftBar) — read it before trusting it
with your tokens.

> v0.5.0 · read-only: it never changes anything on your relays.

## Features

- The menu bar shows the most recently used platform's abbreviation and balance.
  The dropdown lists platforms from most to least recently used.
- Per platform: remaining and used quota, request count, group.
- For new-api platforms, today's spend with RPM/TPM, a 7-day sparkline,
  month-to-date usage, and recent activity.
- API tokens with expiry on supported platforms.
- Currency, quota unit and platform name auto-detected from new-api servers.
- Errors are isolated per platform, so one relay being down never blanks the menu.

## Screenshot

<p align="center">
  <img src="assets/preview.jpg" alt="QuotaBar in the macOS menu bar, with the dropdown open showing two gateways, balances, today's usage, a 7-day sparkline, recent activity and API tokens." width="760">
</p>

## Install

### Quick install (recommended)

```bash
curl -fsSL https://github.com/superpung/QuotaBar/releases/latest/download/install.sh | bash
```

This installs SwiftBar (via Homebrew, if it isn't already there), drops the
plugin into your SwiftBar folder, creates a starter config and opens it for you
to fill in. Re-run it any time to upgrade — it never overwrites your config.

For a new-api platform, fill in these fields in the config:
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

Each entry in `platforms` selects an adapter through `type`. Entries with no
`type` use `new-api`. For those entries, `quota_per_unit` and `currency_symbol`
are optional and auto-detected from `/api/status`. See [the example config](config.example.json).

To add AIHubMix, enable its entry in the sample config or append this object to
`platforms`. QuotaBar reads the Manage Key from `AIHUBMIX_TOKEN` or your existing
`~/.aihubmix/config.json`. See [the configuration reference](docs/DEVELOPMENT.md#aihubmix).

```json
{"type": "aihubmix", "name": "AIHubMix"}
```

To add DeepSeek, use `type: "deepseek"` and supply an API key through
`DEEPSEEK_API_KEY` or `api_key` in your local config. The dropdown shows the
available, granted, and topped-up balances. [DeepSeek configuration](docs/DEVELOPMENT.md#deepseek)

The default `menu_bar` mode is `recent`. Set it to `total` for the combined balance,
or set it to `platform` and fill in `menu_bar_platform` to pin a platform by name.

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

## Related Links

- [LINUX DO](https://linux.do) - A new ideal community

## License

[MIT](LICENSE) © 2026 Super Lee. Not affiliated with new-api, SwiftBar or CodexBar.
