<!-- Language switcher -->
[English](README.md) · 简体中文

# QuotaBar

一个 macOS 菜单栏插件，用于查看 [new-api](https://github.com/QuantumNous/new-api)
和自定义平台的额度、用量、日志和 API 令牌。

new-api 是可自部署的 LLM API 网关（中转站）。QuotaBar 可以在一个菜单里显示多个
网关账户，类似 [CodexBar](https://github.com/steipete/CodexBar) 查看 Codex 和 Claude 的用量。

它是基于 [SwiftBar](https://github.com/swiftbar/SwiftBar) 的单个零依赖 Python 文件——
在把令牌交给它之前，你可以先把它读一遍。

> v0.6.0 · 只读：不会修改你中转站上的任何数据。

## 功能

- 菜单栏显示最近使用的平台缩写和余额，下拉列表按最近使用时间排序。
- 每个平台的剩余 / 已用额度、请求数、分组。
- new-api 平台的今日消费及 RPM/TPM、近 7 天迷你折线图、本月累计消费和最近活动。
- 在提供令牌信息的平台上查看 API 令牌及过期时间。
- 从 new-api 服务器自动识别货币符号、额度单位和平台名称。
- 按平台隔离错误，某个中转站挂掉不会让整个菜单变空。

## 截图

<p align="center">
  <img src="assets/preview.jpg" alt="QuotaBar 显示在 macOS 菜单栏，展开的下拉菜单中可见两个中转站、余额、今日用量、近 7 天迷你折线图、最近活动和 API 令牌。" width="760">
</p>

## 安装

### 一键安装（推荐）

```bash
curl -fsSL https://github.com/superpung/QuotaBar/releases/latest/download/install.sh | bash
```

脚本会自动安装 SwiftBar（若未安装，用 Homebrew）、把插件放进 SwiftBar 插件文件夹、
生成一份初始配置并打开供你填写。之后随时重新运行即可升级——不会覆盖你的配置。

配置 new-api 平台时，填写以下字段：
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

`platforms` 中的每一项通过 `type` 选择适配器，省略时默认为 `new-api`。new-api
平台的 `quota_per_unit` 和 `currency_symbol` 可从 `/api/status` 自动识别。
完整示例见 [配置模板](config.example.json)。

要接入 AIHubMix，启用示例配置中的对应项，或把下面这项加入 `platforms` 数组。
QuotaBar 从 `AIHUBMIX_TOKEN` 环境变量或已有的 `~/.aihubmix/config.json` 读取 Manage Key。
代理和多账户的配置见 [开发文档](docs/DEVELOPMENT.md#aihubmix)。

```json
{"type": "aihubmix", "name": "AIHubMix"}
```

接入 DeepSeek 时，将 `type` 设为 `deepseek`，通过 `DEEPSEEK_API_KEY` 环境变量或本机
配置的 `api_key` 提供 API Key。下拉菜单会显示可用余额、赠金和充值余额。
[DeepSeek 配置说明](docs/DEVELOPMENT.md#deepseek)

`menu_bar` 默认为 `recent`。设为 `total` 可显示总额度，设为 `platform` 并填写
`menu_bar_platform` 可固定显示指定平台。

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

## 相关链接

- [LINUX DO](https://linux.do) - 新的理想型社区

## 许可证

[MIT](LICENSE) © 2026 Super Lee。与 new-api、SwiftBar、CodexBar 均无隶属关系。
