<!-- Language switcher -->
[English](README.md) · 简体中文

# QuotaBar

一个 macOS 菜单栏插件，让你一眼查看多个
[new-api](https://github.com/QuantumNous/new-api) 平台的额度、用量、日志和 API 令牌。

new-api 是可自部署的 LLM API 网关（中转站）。如果你同时使用多个 new-api 部署，
QuotaBar 会把它们都放进菜单栏——就像
[CodexBar](https://github.com/steipete/CodexBar) 之于 Codex/Claude，只不过 QuotaBar
面向 new-api 中转站。

它是基于 [SwiftBar](https://github.com/swiftbar/SwiftBar) 的单个零依赖 Python 文件——
在把令牌交给它之前，你可以先把它读一遍。

> v0.5.0 · 只读：不会修改你中转站上的任何数据。

## 功能

- 菜单栏显示所有平台的总额度，或某个指定平台的额度。
- 每个平台的剩余 / 已用额度、请求数、分组。
- 今日消费及 RPM/TPM、近 7 天迷你折线图、本月累计消费。
- 最近活动（模型、花费、token、时间）和带过期时间的 API 令牌。
- 货币符号、额度单位、平台名称从各服务器自动识别。
- 按平台隔离错误，某个中转站挂掉不会让整个菜单变空。

## 截图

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

## 安装

### 一键安装（推荐）

```bash
curl -fsSL https://github.com/superpung/QuotaBar/releases/latest/download/install.sh | bash
```

脚本会自动安装 SwiftBar（若未安装，用 Homebrew）、把插件放进 SwiftBar 插件文件夹、
生成一份初始配置并打开供你填写。之后随时重新运行即可升级——不会覆盖你的配置。

随后在配置里至少填入一个平台：
- `base_url`：例如 `https://relay.example.com`
- `user_id`：你的数字用户 ID（在控制台个人设置页可见）
- `access_token`：在*个人设置 → 生成系统访问令牌*获取的系统访问令牌
  （不是你的 `sk-...` 中转密钥）

### 手动安装

```bash
brew install --cask swiftbar
git clone https://github.com/superpung/QuotaBar.git
cd QuotaBar
chmod +x plugin/quotabar.5m.py
python3 plugin/quotabar.5m.py --init   # 生成 ~/.config/quotabar/config.json
# 然后软链接到 SwiftBar 插件文件夹，并在 SwiftBar 中点 Refresh All：
ln -s "$(pwd)/plugin/quotabar.5m.py" "$HOME/<你的-SwiftBar-插件文件夹>/quotabar.5m.py"
```

文件名里的 `5m` 是刷新间隔；改名为 `quotabar.1m.py`、`quotabar.10m.py` 等即可调整
（建议不低于约 1 分钟，中转站有限流）。用一键安装时，运行前设置
`QUOTABAR_REFRESH=1m` 可达到同样效果。

## 配置

`quota_per_unit` 和 `currency_symbol` 是可选的——会从各服务器的 `/api/status`
自动识别。最简配置只需 `base_url`、`user_id`、`access_token`，完整选项见
[`config.example.json`](config.example.json)。

菜单栏默认显示总额度。若只想显示某一个平台，把 `menu_bar` 设为 `platform`，
并把 `menu_bar_platform` 设为该平台名称。

## 环境要求

- macOS 11（Big Sur）或更高版本
- [SwiftBar](https://github.com/swiftbar/SwiftBar)
- `python3`（仅用标准库，无需安装任何依赖）

## 安全

配置文件里保存着系统访问令牌，因此 `--init` 会把它写到 `~/.config/quotabar/`，
权限为 `0600`。QuotaBar 只访问你配置的平台，且无任何遥测。

## 文档

- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) —— 安装、配置、测试、发布
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) —— 插件工作原理
- [docs/NEWAPI_API.md](docs/NEWAPI_API.md) —— 使用到的 new-api 接口
- [AGENTS.md](AGENTS.md) —— 面向贡献者和 AI 智能体的指引

## 许可证

[MIT](LICENSE) © 2026 Super Lee。与 new-api、SwiftBar、CodexBar 均无隶属关系。
