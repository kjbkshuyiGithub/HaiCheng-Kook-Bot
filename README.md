# HC Tool Bot (KOOK)

[中文](#中文) | [English](#english)

---

<a id="中文"></a>

## 概述

基于 [khl.py](https://github.com/TWT233/khl.py) SDK 构建的 KOOK 机器人，提供每日签到、积分系统、原神风格抽卡、网易云音乐点歌、Minecraft 服务器查询、日志上传等功能。

## 功能

- **每日签到** — 签到获取积分，连续签到有额外奖励，每日前三名额外加分
- **积分系统** — 积分查询、历史记录、排行榜
- **原神风格抽卡** — 单抽/十连，90 抽保底 5 星，支持多卡池切换
- **网易云音乐点歌** — 搜索歌曲、多用户歌单队列、语音频道播放、VIP 歌曲解锁、频道别名指定
- **Minecraft 工具**
  - `/mcping` 查询服务器状态（在线人数、版本、延迟、MOTD）
  - 自动上传 `.log` 文件到 [McLogs](https://mclo.gs)
  - KOOK-MC 聊天双向同步
- **今日老婆** — 每日随机抽取二次元角色（维护中）

## 命令列表

| 命令 | 说明 |
|------|------|
| `/签到` | 每日签到获取积分 |
| `/积分查询` | 查询当前积分和历史记录 |
| `/今日签到记录` | 查看今日签到排行榜 |
| `/抽卡 1抽` | 单次抽卡（消耗 2 积分） |
| `/抽卡 10抽` | 十连抽卡（消耗 20 积分） |
| `/背包` | 查看已获得的角色和武器 |
| `/保底` | 查看保底进度和抽卡统计 |
| `/点歌 搜索 <歌曲名>` | 搜索网易云音乐歌曲 |
| `/点歌 确认 [频道]` | 确认播放选择的歌曲，可指定频道别名 |
| `/点歌 <歌曲ID> [频道]` | 通过网易云歌曲 ID 直接点歌 |
| `/点歌 下一首` | 跳过当前播放的歌曲 |
| `/点歌 歌单` | 查看当前歌单和播放状态 |
| `/点歌管理 强制结束` | 管理员强制结束当前歌曲 |
| `/点歌管理 删除歌单` | 管理员清空整个歌单 |
| `/mcping <地址>` | 查询 Minecraft 服务器状态 |
| `/错误日志 <内容>` | 上传日志到 McLogs |
| `/ping` | 测试机器人连接 |
| `/status` | 查看机器人运行状态 |
| `/help` | 显示帮助信息 |

## 项目结构

```
.
├── bot.py                  # 主入口
├── config/
│   ├── config.toml         # 配置文件（不纳入版本控制）
│   └── config.example.toml # 配置模板
├── database/
│   ├── connection.py       # 数据库连接池
│   ├── repositories/       # 数据仓库层
│   └── migrations/         # 数据迁移（JSON → MySQL）
├── handlers/
│   ├── gacha_handler.py    # 抽卡命令处理
│   ├── gacha/              # 抽卡概率引擎
│   ├── mc_chat_handler.py  # MC 聊天同步
│   └── music_handler.py    # 点歌功能处理
├── utils/
│   ├── config_loader.py    # 配置加载
│   ├── logger.py           # 日志配置
│   ├── netease_api.py      # 网易云音乐 API 客户端
│   └── time_utils.py       # 时间工具
├── scripts/
│   ├── import_gacha_data.py     # 抽卡数据导入脚本
│   └── gacha_data.json          # 抽卡数据
└── requirements.txt
```

## 快速开始

### 1. 环境要求

- Python 3.10+
- MySQL 5.7+
- KOOK 开发者账号

### 2. 安装

```bash
git clone https://github.com/kjbkshuyiGithub/HaiCheng-Kook-Bot.git
cd hc-tool-bot-kook
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置

```bash
cp config/config.example.toml config/config.toml
```

编辑 `config/config.toml`，填入：

- `bot.token` — KOOK Bot Token（[开发者控制台](https://developer.kookapp.cn/app/index)获取）
- `mysql` — MySQL 连接信息
- `channels.command_channels` — 允许使用命令的频道 ID

### 4. 运行

```bash
python bot.py
```

## 点歌系统

基于网易云音乐 API 的点歌功能，支持多用户排队、VIP 歌曲解锁、语音频道播放。

### 工作流程

1. 用户搜索歌曲 → 返回带按钮的卡片
2. 点击按钮选择歌曲 → `/点歌 确认` 加入歌单
3. Bot 自动加入语音频道，通过 FFmpeg + RTP 推流播放
4. 播放完毕自动播放下一首，歌单清空后自动退出频道

### VIP 歌曲

在 `config.toml` 中配置网易云音乐 Cookie 即可解锁 VIP 歌曲，自动尝试无损音质：

```toml
[music]
enabled = true
netease_cookie = "你的Cookie"
```

Cookie 获取方式：浏览器登录 music.163.com → F12 → Network → 任意请求 → 复制 Cookie 值。

### 频道别名

可在配置文件中为语音频道设置别名，点歌时通过别名指定播放频道：

```toml
[music]
voice_channel_aliases = { "华北加速" = "频道ID" }
```

用法：`/点歌 123456 华北加速` 或 `/点歌 确认 华北加速`。

### 依赖

- **FFmpeg** — 音频转码和 RTP 推流，需安装并加入 PATH
- **aiohttp** — 网络请求

## 抽卡系统

抽卡概率参考原神机制：

| 星级 | 基础概率 | 保底 |
|------|---------|------|
| 5 星 | 0.6% | 90 抽保底，180 抽大保底 |
| 4 星 | 5.1% | 10 抽保底 |
| 3 星 | 94.3% | — |

从第 74 抽起，5 星概率每抽提升 6%（软保底）。详见 [GACHA_README.md](GACHA_README.md)。

## 连接模式

| 模式 | 说明 |
|------|------|
| **WebSocket**（默认） | 无需公网 IP，仅需 Token |
| **Webhook** | 需要公网 IP，需配置 verify_token 和 encrypt_key |

通过 `config.toml` 中 `using_ws` 切换。

## 许可证

Apache License-2.0

---

<a id="english"></a>

## Overview

A KOOK bot built with [khl.py](https://github.com/TWT233/khl.py) SDK, featuring daily check-in, points system, Genshin Impact-style gacha, NetEase Cloud Music, Minecraft server queries, log uploads, and more.

## Features

- **Daily Check-in** — Earn points daily with consecutive-day bonuses; top 3 each day get extra points
- **Points System** — Query points, view history, leaderboard
- **Genshin-style Gacha** — Single/10-pull, 90-pull 5-star pity, multi-pool support
- **NetEase Cloud Music** — Search songs, multi-user queue, voice channel playback, VIP unlock, channel aliases
- **Minecraft Tools**
  - `/mcping` — Query server status (players, version, latency, MOTD)
  - Auto-upload `.log` files to [McLogs](https://mclo.gs)
  - KOOK-MC chat bidirectional sync
- **Today's Waifu** — Random anime character daily (under maintenance)

## Commands

| Command | Description |
|---------|-------------|
| `/签到` | Daily check-in for points |
| `/积分查询` | Query current points and history |
| `/今日签到记录` | Today's check-in leaderboard |
| `/抽卡 1抽` | Single pull (costs 2 points) |
| `/抽卡 10抽` | 10-pull (costs 20 points) |
| `/背包` | View owned characters and weapons |
| `/保底` | View pity counter and pull stats |
| `/点歌 搜索 <name>` | Search NetEase Cloud Music |
| `/点歌 确认 [channel]` | Confirm selection, optionally specify channel alias |
| `/点歌 <ID> [channel]` | Play by NetEase song ID directly |
| `/点歌 下一首` | Skip current song |
| `/点歌 歌单` | View current playlist and playing status |
| `/点歌管理 强制结束` | Admin: force stop current song |
| `/点歌管理 删除歌单` | Admin: clear entire playlist |
| `/mcping <address>` | Query Minecraft server status |
| `/错误日志 <content>` | Upload log to McLogs |
| `/ping` | Test bot connectivity |
| `/status` | View bot status |
| `/help` | Show help message |

## Project Structure

```
.
├── bot.py                  # Main entry point
├── config/
│   ├── config.toml         # Config (not versioned)
│   └── config.example.toml # Config template
├── database/
│   ├── connection.py       # Database connection pool
│   ├── repositories/       # Repository layer
│   └── migrations/         # Data migration (JSON → MySQL)
├── handlers/
│   ├── gacha_handler.py    # Gacha command handler
│   ├── gacha/              # Gacha probability engine
│   ├── mc_chat_handler.py  # MC chat sync
│   └── music_handler.py    # Music request handler
├── utils/
│   ├── config_loader.py    # Config loader
│   ├── logger.py           # Logging setup
│   ├── netease_api.py      # NetEase Cloud Music API client
│   └── time_utils.py       # Time utilities
├── scripts/
│   ├── import_gacha_data.py     # Gacha data import script
│   └── gacha_data.json          # Gacha data
└── requirements.txt
```

## Getting Started

### 1. Prerequisites

- Python 3.10+
- MySQL 5.7+
- KOOK developer account

### 2. Installation

```bash
git clone https://github.com/kjbkshuyiGithub/HaiCheng-Kook-Bot.git
cd hc-tool-bot-kook
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configuration

```bash
cp config/config.example.toml config/config.toml
```

Edit `config/config.toml` and fill in:

- `bot.token` — KOOK Bot Token (from [Developer Console](https://developer.kookapp.cn/app/index))
- `mysql` — MySQL connection info
- `channels.command_channels` — Channel IDs where commands are allowed

### 4. Run

```bash
python bot.py
```

## Music System

NetEase Cloud Music integration with multi-user queue, VIP unlock, and voice channel playback via FFmpeg + RTP streaming.

### How It Works

1. Search songs → card with selection buttons
2. Click button → `/点歌 确认` to add to queue
3. Bot joins voice channel, streams audio via FFmpeg + RTP (Opus codec)
4. Auto-plays next song; auto-leaves channel when queue is empty

### VIP Songs

Configure your NetEase Cloud Music Cookie in `config.toml` to unlock VIP songs with lossless quality:

```toml
[music]
enabled = true
netease_cookie = "your_cookie_here"
```

To get the Cookie: log in to music.163.com in browser → F12 → Network → copy Cookie from any request.

### Channel Aliases

Set voice channel aliases in config for easy channel selection:

```toml
[music]
voice_channel_aliases = { "华北加速" = "channel_id" }
```

Usage: `/点歌 123456 华北加速` or `/点歌 确认 华北加速`.

### Dependencies

- **FFmpeg** — Required for audio transcoding and RTP streaming (must be in PATH)
- **aiohttp** — HTTP client

## Gacha System

Probabilities follow Genshin Impact mechanics:

| Rarity | Base Rate | Pity |
|--------|-----------|------|
| 5-star | 0.6% | 90 pulls for guaranteed 5-star, 180 for featured |
| 4-star | 5.1% | 10 pulls guaranteed |
| 3-star | 94.3% | — |

Soft pity begins at pull 74, increasing 5-star rate by 6% per pull. See [GACHA_README.md](GACHA_README.md) for details.

## Connection Modes

| Mode | Description |
|------|-------------|
| **WebSocket** (default) | No public IP needed, token only |
| **Webhook** | Requires public IP, verify_token and encrypt_key |

Switch via `using_ws` in `config.toml`.

## License

Apache License-2.0
