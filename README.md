# HC Tool Bot (KOOK)

[中文](#中文) | [English](#english)

---

<a id="中文"></a>

## 概述

基于 [khl.py](https://github.com/TWT233/khl.py) SDK 构建的 KOOK 机器人，提供每日签到、积分系统、原神风格抽卡、Minecraft 服务器查询、日志上传等功能。

## 功能

- **每日签到** — 签到获取积分，连续签到有额外奖励，每日前三名额外加分
- **积分系统** — 积分查询、历史记录、排行榜
- **原神风格抽卡** — 单抽/十连，90 抽保底 5 星，支持多卡池切换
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
│   └── mc_chat_handler.py  # MC 聊天同步
├── utils/
│   ├── config_loader.py    # 配置加载
│   ├── logger.py           # 日志配置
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
git clone https://github.com/nicholasgao/hc-tool-bot-kook.git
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

本项目仅供学习和交流使用。

---

<a id="english"></a>

## Overview

A KOOK bot built with [khl.py](https://github.com/TWT233/khl.py) SDK, featuring daily check-in, points system, Genshin Impact-style gacha, Minecraft server queries, log uploads, and more.

## Features

- **Daily Check-in** — Earn points daily with consecutive-day bonuses; top 3 each day get extra points
- **Points System** — Query points, view history, leaderboard
- **Genshin-style Gacha** — Single/10-pull, 90-pull 5-star pity, multi-pool support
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
│   └── mc_chat_handler.py  # MC chat sync
├── utils/
│   ├── config_loader.py    # Config loader
│   ├── logger.py           # Logging setup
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
git clone https://github.com/nicholasgao/hc-tool-bot-kook.git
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

This project is for learning and communication purposes only.