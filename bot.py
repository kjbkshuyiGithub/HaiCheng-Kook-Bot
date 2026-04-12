"""
KOOK Bot - Main entry point.
"""
import asyncio
import json
import logging
import random
import re
import sys
from datetime import datetime

import aiohttp

from khl import Bot, Cert, Message, MessageTypes, EventTypes
from khl.card import CardMessage, Card, Module, Element, Types

from database.connection import DatabaseConfig, DatabasePool, db_pool
from database.repositories import (
    UserRepository,
    CheckinRepository,
    PointsRepository,
    WifeRepository,
    GachaRepository,
)
from handlers.gacha_handler import (
    gacha_pull_command,
    gacha_inventory_command,
    gacha_pity_command,
)
from handlers.mc_chat_handler import MCChatSync
from handlers.music_handler import MusicHandler

try:
    from mcstatus import JavaServer
except ImportError:
    JavaServer = None

from utils.config_loader import Config
from utils.logger import setup_logger
from utils.time_utils import (
    get_today, get_current_time, get_yesterday,
    get_current_month, calculate_consecutive_bonus
)


async def initialize_database(config: Config) -> bool:
    """初始化数据库连接池。"""
    mysql_config = config.mysql_config

    # 检查是否已配置 MySQL 密码
    if not mysql_config['password'] or mysql_config['password'] == 'your_mysql_password':
        logger.warning("MySQL 密码未配置，数据库功能将被禁用")
        return False

    try:
        db_config = DatabaseConfig(
            host=mysql_config['host'],
            port=mysql_config['port'],
            user=mysql_config['user'],
            password=mysql_config['password'],
            database=mysql_config['database'],
            minsize=mysql_config['minsize'],
            maxsize=mysql_config['maxsize'],
        )
        await db_pool.initialize(db_config)
        logger.info("数据库连接池初始化成功")

        # 如果启用了自动迁移则执行迁移
        if config.auto_migrate:
            await run_migration(config)
        return True
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}", exc_info=True)
        return False


async def run_migration(config: Config) -> None:
    """执行 JSON 到 MySQL 的数据迁移。"""
    from database.migrations.migrate_json_to_mysql import JsonToMysqlMigrator

    mysql_config = config.mysql_config
    db_config = DatabaseConfig(
        host=mysql_config['host'],
        port=mysql_config['port'],
        user=mysql_config['user'],
        password=mysql_config['password'],
        database=mysql_config['database'],
    )

    migrator = JsonToMysqlMigrator(db_config, auto_init=config.auto_init_database)
    try:
        logger.info("正在从 JSON 迁移数据到 MySQL...")
        results = await migrator.migrate_all()
        logger.info(f"数据迁移完成: {results}")
    except Exception as e:
        logger.error(f"数据迁移失败: {e}", exc_info=True)


async def get_user_points(user_repo: UserRepository, points_repo: PointsRepository, user_id: str) -> dict:
    """获取用户积分数据。"""
    await user_repo.ensure_user_exists(user_id)
    user_points = await points_repo.ensure_user_points(user_id)

    return {
        'points': user_points['total_points'],
        'consecutive_days': user_points['consecutive_days'],
        'last_sign_month': user_points['last_sign_month'],
    }


async def add_points_history(
    points_repo: PointsRepository,
    user_id: str,
    points: int,
    reason: str
) -> None:
    """添加积分变动记录。"""
    await points_repo.add_points_history(user_id, points, reason, get_current_time())


def main() -> None:
    """主入口函数。"""
    global logger

    # 加载配置
    try:
        config = Config()
    except FileNotFoundError as e:
        print(f"错误: {e}")
        sys.exit(1)

    # 设置日志
    log_level = getattr(logging, config.log_level.upper(), logging.INFO)
    logger = setup_logger(
        name='bot',
        level=log_level,
        log_file=config.log_file if config.log_file else None,
        max_bytes=config.log_max_size_mb * 1024 * 1024,
        backup_count=config.log_backup_count
    )
    logger.info("KOOK 机器人启动中...")

    # 初始化机器人
    if config.using_ws:
        # WebSocket 模式
        bot = Bot(token=config.bot_token)
        logger.info("使用 WebSocket 模式连接 KOOK 服务器...")
    else:
        # Webhook 模式
        webhook_cfg = config.webhook_config
        if not webhook_cfg['verify_token'] or webhook_cfg['verify_token'] == 'your_verify_token':
            logger.error("Webhook 模式需要配置 verify_token，请在 config.toml 中填写")
            sys.exit(1)
        cert = Cert(
            token=config.bot_token,
            verify_token=webhook_cfg['verify_token'],
            encrypt_key=webhook_cfg['encrypt_key'],
        )
        bot = Bot(
            cert=cert,
            port=webhook_cfg['port'],
            route='/khl-wh',
        )
        logger.info(f"使用 Webhook 模式，监听地址: {webhook_cfg['host']}:{webhook_cfg['port']}/khl-wh")
    logger.info("正在连接 KOOK 服务器...")

    # 初始化数据库（延迟到 bot.run() 中的事件循环）
    db_enabled = None
    config_obj = config  # 保存配置供启动处理器使用

    # 初始化仓库
    user_repo = UserRepository()
    checkin_repo = CheckinRepository()
    points_repo = PointsRepository()
    wife_repo = WifeRepository()
    gacha_repo = GachaRepository()

    # MC 聊天同步实例
    mc_sync = None
    mc_chat_cfg = config.mc_chat_config
    bot_self_id = None  # Bot 自身用户 ID，在 on_startup 中获取

    # 点歌功能实例
    music_handler = None
    music_cfg = config.music_config

    # 积分查询命令
    @bot.command(name='积分查询')
    async def query_points(msg: Message):
        """查询用户积分。"""
        user_id = msg.author_id
        logger.info(f"收到来自 {user_id} 的积分查询命令")

        if not db_enabled:
            await msg.reply("数据库未启用，请联系管理员配置数据库")
            return

        try:
            user_info = await get_user_points(user_repo, points_repo, user_id)
            points = user_info.get('points', 0)

            # 获取历史记录
            history = await points_repo.get_point_history(user_id, limit=10)

            # 构建历史记录文本
            history_text = ''
            if history:
                history_text = '\n'.join([
                    f'• {record["change_time"]} | {record["reason"]} | {"+" if record["points_change"] > 0 else ""}{record["points_change"]} 分'
                    for record in history
                ])
            else:
                history_text = '暂无积分记录'

            # 构建卡片
            card = CardMessage()
            card.append(
                Card(
                    Module.Header('积分查询'),
                    Module.Section(
                        Element.Text(f'**当前积分：{points} 分**', Types.Text.KMD)
                    ),
                    Module.Divider(),
                    Module.Header('积分历史（最近10条）'),
                    Module.Section(
                        Element.Text(history_text, Types.Text.KMD)
                    ),
                    color='#9B59B6'  # 紫色
                )
            )
            await msg.reply(card)
            logger.info(f"用户 {user_id} 查询积分，当前：{points} 分")
        except Exception as e:
            logger.error(f"积分查询失败: {e}", exc_info=True)
            await msg.reply("查询失败，请稍后重试")

    # 获取今日签到记录（带积分）
    @bot.command(name='今日签到记录')
    async def today_checkin_list(msg: Message):
        """显示今日签到记录（前三名排名）。"""
        today = get_today()
        logger.info(f"收到来自 {msg.author_id} 的今日签到记录命令")

        if not db_enabled:
            await msg.reply("数据库未启用，请联系管理员配置数据库")
            return

        try:
            # 获取今日签到记录
            today_checkins = await checkin_repo.get_today_checkins(today)

            if not today_checkins:
                # 今日暂无签到记录
                empty_card = CardMessage()
                empty_card.append(
                    Card(
                        Module.Header('今日签到记录'),
                        Module.Section(
                            Element.Text('今日暂无签到记录', Types.Text.KMD)
                        ),
                        color='#FFB74D'  # 黄色
                    )
                )
                await msg.reply(empty_card)
                logger.info("今日暂无签到记录")
                return

            # 获取前三名用户
            top_checkins = today_checkins[:3]

            # 获取积分信息并构建排名文本
            rank_emojis = ['🥇', '🥈', '🥉']
            rank_text = ''

            for i, checkin in enumerate(top_checkins):
                rank = i + 1
                user_id = checkin['user_id']
                full_time = checkin['checkin_time']

                # 处理 datetime 对象或字符串
                if isinstance(full_time, str):
                    time_part = full_time.split(' ')[1] if ' ' in full_time else '00:00'
                else:
                    # full_time 是 datetime 对象
                    if isinstance(full_time, datetime):
                        time_part = full_time.strftime('%H:%M')
                    else:
                        time_part = '00:00'

                try:
                    user = await bot.client.fetch_user(user_id)
                    username = user.username
                except Exception as e:
                    logger.warning(f"获取用户 {user_id} 信息失败: {e}")
                    username = f"未知用户({user_id})"

                # 获取积分信息
                user_points = await points_repo.get_user_points(user_id)
                points = user_points['total_points'] if user_points else 0

                # 计算奖励积分
                bonus_points = 0
                if rank == 1:
                    bonus_points = 3
                    bonus_text = '+3分（第一名奖励）'
                elif rank == 2:
                    bonus_points = 2
                    bonus_text = '+2分（第二名奖励）'
                elif rank == 3:
                    bonus_points = 1
                    bonus_text = '+1分（第三名奖励）'
                else:
                    bonus_text = ''

                rank_text += f'\n{rank_emojis[i]} 第 {rank} 名：{username} （{time_part}）\n   积分：{points} 分 {bonus_text}'

            total_count = len(today_checkins)

            record_card = CardMessage()
            record_card.append(
                Card(
                    Module.Header('今日签到排行榜'),
                    Module.Section(
                        Element.Text(
                            f'**今日签到人数：{total_count} 人**{rank_text}',
                            Types.Text.KMD
                        )
                    ),
                    Module.Divider(),
                    Module.Context(
                        f'记录日期：{today}',
                        Element.Text(f'只显示前三名，前三名有额外积分奖励', Types.Text.KMD)
                    ),
                    color='#FFD700'  # 金色
                )
            )
            await msg.reply(record_card)
            logger.info(f"显示今日签到记录，共 {total_count} 人")
        except Exception as e:
            logger.error(f"今日签到记录查询失败: {e}", exc_info=True)
            await msg.reply("查询失败，请稍后重试")

    # 签到命令
    @bot.command(name='签到')
    async def checkin(msg: Message):
        """处理用户签到。"""
        user_id = msg.author_id
        current_time = get_current_time()
        today = get_today()
        today_date_only = current_time.split(' ')[0]

        logger.info(f"收到来自 {user_id} 的签到命令")

        if not db_enabled:
            await msg.reply("数据库未启用，请联系管理员配置数据库")
            return

        try:
            # 确保用户记录存在
            await user_repo.ensure_user_exists(user_id)

            # 检查今天是否已经签到
            if await checkin_repo.has_checked_in_today(user_id, today_date_only):
                # 今日已签到，返回失败消息
                user_points = await points_repo.get_user_points(user_id)
                points = user_points['total_points'] if user_points else 0

                fail_card = CardMessage()
                fail_card.append(
                    Card(
                        Module.Header('签到失败'),
                        Module.Section(
                            Element.Text(
                                f'**签到失败**\n\n原因：今日已经签到',
                                Types.Text.KMD
                            )
                        ),
                        Module.Divider(),
                        Module.Context(
                            f'当前积分：{points} 分',
                            Element.Text('请明日再来签到', Types.Text.KMD)
                        ),
                        color='#FF4D4F'  # 红色
                    )
                )
                await msg.reply(fail_card)
                logger.info(f"用户 {user_id} 今日已签到，签到失败")
                return

            # 获取上次的签到时间（用于判断连续签到）
            last_checkin = await checkin_repo.get_user_last_checkin(user_id)
            last_checkin_date = last_checkin['checkin_date'] if last_checkin else ''

            # 获取当前月份
            current_month = get_current_month()

            # 签到成功，记录精确时间
            await checkin_repo.create_checkin(user_id, current_time, today_date_only)

            # 获取用户积分信息
            user_points = await points_repo.ensure_user_points(user_id)
            points = user_points['total_points']
            consecutive_days = user_points['consecutive_days']
            user_last_month = user_points['last_sign_month']

            # 判断是否连续签到
            is_consecutive = False
            if last_checkin_date == get_yesterday():
                # 昨天签到过，连续签到
                is_consecutive = True
                consecutive_days += 1
            elif last_checkin_date != today_date_only:
                # 不是连续签到（昨天没签到且今天没签到过），重置为1
                consecutive_days = 1

            # 检查是否新月份，新月份重置连续签到天数
            if user_last_month != current_month:
                consecutive_days = 1

            # 计算连续签到奖励
            consecutive_bonus = calculate_consecutive_bonus(consecutive_days)

            # 计算获得的积分（保底1分 + 连续签到奖励 + 排名奖励）
            earned_points = 1  # 保底1分

            # 检查今日签到排名，计算额外奖励
            today_checkins = await checkin_repo.get_today_checkins(today_date_only)
            current_rank = None
            for i, checkin in enumerate(today_checkins):
                if checkin['user_id'] == user_id:
                    current_rank = i + 1
                    break

            rank_bonus_points = 0
            rank_bonus_text = ''
            if current_rank == 1:
                rank_bonus_points = 3
                rank_bonus_text = ' +3分（第一名奖励）'
            elif current_rank == 2:
                rank_bonus_points = 2
                rank_bonus_text = ' +2分（第二名奖励）'
            elif current_rank == 3:
                rank_bonus_points = 1
                rank_bonus_text = ' +1分（第三名奖励）'

            consecutive_bonus_text = f' +{consecutive_bonus}分（连续{consecutive_days}天奖励）' if consecutive_bonus > 0 else ''

            total_earned = earned_points + consecutive_bonus + rank_bonus_points
            points += total_earned

            # 更新用户积分信息
            await points_repo.update_user_points(
                user_id, points, consecutive_days, current_month
            )

            # 添加积分记录
            reason_parts = ['每日签到']
            if consecutive_bonus > 0:
                reason_parts.append(f'连续{consecutive_days}天')
            if rank_bonus_points > 0:
                reason_parts.append(f'第{current_rank}名')
            await add_points_history(
                points_repo, user_id, total_earned, ' '.join(reason_parts)
            )

            success_card = CardMessage()
            time_part = current_time.split(' ')[1] if ' ' in current_time else '00:00'
            rank_text = f'第 {current_rank} 名' if current_rank is not None and current_rank <= 3 else '暂无排名'
            consecutive_text = f'\n**连续签到：{consecutive_days} 天**' if consecutive_days > 1 else ''
            success_card.append(
                Card(
                    Module.Header('签到成功'),
                    Module.Section(
                        Element.Text(
                            f'您已签到成功，**{current_time}**{consecutive_text}',
                            Types.Text.KMD
                        )
                    ),
                    Module.Divider(),
                    Module.Section(
                        Element.Text(
                            f'**获得积分：+{total_earned} 分**\n（保底1分{consecutive_bonus_text}{rank_bonus_text}）',
                            Types.Text.KMD
                        )
                    ),
                    Module.Divider(),
                    Module.Context(
                        f'当前排名：{rank_text} | 当前积分：{points} 分',
                        Element.Text('请继续努力签到！\n提示：多日连续签到可以获得额外积分！', Types.Text.KMD)
                    ),
                    color='#52C41A'  # 绿色
                )
            )
            await msg.reply(success_card)
            logger.info(f"用户 {user_id} 签到成功，时间: {current_time}，连续天数: {consecutive_days}，获得积分: {total_earned} 分，当前积分: {points} 分")
        except Exception as e:
            logger.error(f"签到失败: {e}", exc_info=True)
            await msg.reply("签到失败，请稍后重试")

    # 今日老婆命令（已暂时禁用）
    @bot.command(name='今日老婆')
    async def today_wife(msg: Message):
        """随机抽取一个二次元角色作为今日老婆（功能暂时禁用）。"""
        # 功能已暂时禁用
        disabled_card = CardMessage()
        disabled_card.append(
            Card(
                Module.Header('功能维护中'),
                Module.Section(
                    Element.Text(
                        '**今日老婆功能暂时关闭**\n\n'
                        '该功能正在维护中，敬请期待...',
                        Types.Text.KMD
                    )
                ),
                color='#FFB74D'  # 黄色
            )
        )
        await msg.reply(disabled_card)
        logger.info(f"用户 {msg.author_id} 使用今日老婆命令，但功能已禁用")
        return

        # --- 以下代码暂时禁用 ---
        if not db_enabled:
            await msg.reply("数据库未启用，请联系管理员配置数据库")
            return

        user_id = msg.author_id
        today = get_today()
        logger.info(f"收到来自 {user_id} 的今日老婆命令")

        try:
            # 检查用户今天是否已经抽取过
            wife = await wife_repo.get_today_wife(user_id, today)

            if wife:
                # 今天已经抽取过，返回上次的结果
                wife_url = wife['image_url']
                wife_tags = wife['tags']

                repeat_card = CardMessage()
                repeat_card.append(
                    Card(
                        Module.Header('今日已抽取'),
                        Module.Container(Element.Image(src=wife_url)),
                        Module.Divider(),
                        Module.Context(
                            f'你的今日老婆标签：{wife_tags}',
                            Element.Text('每日只能抽取一次哦~', Types.Text.KMD)
                        ),
                        color='#FF69B4'  # 粉色
                    )
                )
                await msg.reply(repeat_card)
                logger.info(f"用户 {user_id} 今日已抽取老婆，重复显示")
                return

            # 生成随机tags参数（1-100之间）
            tags = random.randint(1, 100)

            # 调用API获取图片
            api_url = f'https://api.manshuo.ink/today_wife?type=small&tags={tags}'

            async with aiohttp.ClientSession() as session:
                async with session.get(api_url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    if response.status != 200:
                        error_card = CardMessage()
                        error_card.append(
                            Card(
                                Module.Header('获取失败'),
                                Module.Section(
                                    Element.Text(
                                        f'**获取今日老婆失败**\n\n'
                                        f'状态码: {response.status}',
                                        Types.Text.KMD
                                    )
                                ),
                                color='#FF4D4F'
                            )
                        )
                        await msg.reply(error_card)
                        logger.warning(f"获取今日老婆失败，状态码: {response.status}")
                        return

                    # API 返回的是图片，直接获取 URL
                    wife_url = api_url

                    # 保存抽取记录
                    await wife_repo.create_wife_assignment(user_id, today, wife_url, tags)

                    # 返回卡片
                    success_card = CardMessage()
                    success_card.append(
                        Card(
                            Module.Header('今日老婆'),
                            Module.Container(Element.Image(src=wife_url)),
                            Module.Divider(),
                            Module.Context(
                                f'你的今日老婆标签：{tags}',
                                Element.Text(f'{today} | 每日只能抽取一次哦~', Types.Text.KMD)
                            ),
                            color='#FF69B4'  # 粉色
                        )
                    )
                    await msg.reply(success_card)
                    logger.info(f"用户 {user_id} 抽取今日老婆成功，标签: {tags}")

        except aiohttp.ClientError as e:
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('网络错误'),
                    Module.Section(
                        Element.Text(
                            f'**网络请求失败**\n\n'
                            f'错误信息: {str(e)}',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.error(f"获取今日老婆网络错误: {e}", exc_info=True)
        except Exception as e:
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('发生错误'),
                    Module.Section(
                        Element.Text(
                            f'**发生未知错误**\n\n'
                            f'错误信息: {str(e)}',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.error(f"获取今日老婆异常: {e}", exc_info=True)

    # Minecraft 服务器查询命令
    @bot.command(name='mcping')
    async def mcping(msg: Message, *args: str):
        """查询 Minecraft 服务器状态。"""
        if JavaServer is None:
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('错误'),
                    Module.Section(
                        Element.Text(
                            '**缺少依赖库**\n\n请安装 mcstatus 库：\n`pip install mcstatus`',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            return

        # 获取服务器地址（从 args 获取参数）
        server_address = ' '.join(args).strip()

        if not server_address:
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('参数错误'),
                    Module.Section(
                        Element.Text(
                            '**请提供服务器地址**\n\n正确格式：\n`/mcping 服务器IP`',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.info(f"用户 {msg.author_id} 使用 mcping 命令但未提供地址")
            return

        logger.info(f"收到来自 {msg.author_id} 的 mcping 命令，查询服务器: {server_address}")

        try:
            # 查询服务器
            server = JavaServer.lookup(server_address)
            status = server.status()

            # 获取 MOTD 文本（处理格式代码）
            raw_motd = status.description

            # mcstatus 返回的 description 可能是 Chat 对象、dict 或字符串
            if hasattr(raw_motd, 'to_minecraft'):
                # 是 Chat 对象，获取纯文本
                motd_text = raw_motd.to_minecraft()
            elif isinstance(raw_motd, dict):
                # 处理字典格式
                motd_text = ''
                text_content = raw_motd.get('text', '')
                motd_text += str(text_content)
                # 处理 extra 数组
                for extra in raw_motd.get('extra', []):
                    if isinstance(extra, str):
                        motd_text += extra
                    elif isinstance(extra, dict):
                        motd_text += extra.get('text', '')
            else:
                # 直接是字符串
                motd_text = str(raw_motd)

            # 清理颜色代码
            motd_clean = re.sub(r'§[0-9a-fk-or]', '', motd_text).strip()

            # 获取玩家信息
            current_players = status.players.online if status.players else 0
            max_players = status.players.max if status.players else 0

            # 获取版本信息
            version = status.version.name if status.version else '未知'

            # 计算延迟
            latency = int(status.latency) if status.latency else 0

            # 构建成功卡片
            success_card = CardMessage()
            success_card.append(
                Card(
                    Module.Header('服务器在线'),
                    Module.Section(
                        Element.Text(
                            f'**服务器地址：** {server_address}\n'
                            f'**当前在线：** {current_players} / {max_players} 人\n'
                            f'**游戏版本：** {version}\n'
                            f'**服务器延迟：** {latency} ms\n\n'
                            f'[服务器图标](https://api.mcsrvstat.us/icon/{server_address})',
                            Types.Text.KMD
                        )
                    ),
                    Module.Divider(),
                    Module.Header('服务器 MOTD'),
                    Module.Section(
                        Element.Text(
                            f'```\n{motd_clean}\n```',
                            Types.Text.KMD
                        )
                    ),
                    color='#52C41A'
                )
            )
            await msg.reply(success_card)
            logger.info(f"服务器 {server_address} 查询成功，在线人数: {current_players}/{max_players}")

        except Exception as e:
            # 服务器离线或连接失败
            offline_card = CardMessage()
            offline_card.append(
                Card(
                    Module.Header('服务器未在线'),
                    Module.Section(
                        Element.Text(
                            f'**服务器地址：** {server_address}\n\n'
                            '**服务器当前未在线，请稍后再试**',
                            Types.Text.KMD
                        )
                    ),
                    Module.Divider(),
                    Module.Context(
                        Element.Text('可能原因：服务器已关闭、地址错误或网络连接失败', Types.Text.KMD)
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(offline_card)
            logger.warning(f"服务器 {server_address} 查询失败: {e}")

    # 基础 ping 命令用于测试
    @bot.command(name='ping')
    async def ping(msg: Message):
        """回复 pong。"""
        logger.info(f"收到来自 {msg.author_id} 的 ping 命令")
        await msg.reply('Pong!')

    # 基础 status 命令
    @bot.command(name='status')
    async def status(msg: Message):
        """显示机器人状态。"""
        logger.info(f"收到来自 {msg.author_id} 的 status 命令")
        status_text = '机器人运行正常'
        if db_enabled:
            status_text += '\n数据库：已连接'
        else:
            status_text += '\n数据库：未配置/未连接'
        await msg.reply(status_text)

    # 抽卡命令
    @bot.command(name='抽卡')
    async def gacha_pull(msg: Message, pull_type: str = '1抽'):
        """抽卡命令 /抽卡 [1抽/10抽]"""
        logger.info(f"收到来自 {msg.author_id} 的抽卡命令: {pull_type}")
        if pull_type not in ['1抽', '10抽']:
            await msg.reply("请指定抽卡类型：1抽 或 10抽")
            return
        if db_enabled:
            await gacha_pull_command(msg, pull_type, gacha_repo, points_repo)
        else:
            await msg.reply("数据库未启用")

    # 背包命令
    @bot.command(name='背包')
    async def gacha_inventory(msg: Message):
        """查看背包"""
        logger.info(f"收到来自 {msg.author_id} 的背包命令")
        if db_enabled:
            await gacha_inventory_command(msg, gacha_repo, points_repo)
        else:
            await msg.reply("数据库未启用")

    # 保底命令
    @bot.command(name='保底')
    async def gacha_pity(msg: Message):
        """查看保底"""
        logger.info(f"收到来自 {msg.author_id} 的保底命令")
        if db_enabled:
            await gacha_pity_command(msg, gacha_repo, points_repo)
        else:
            await msg.reply("数据库未启用")

    # help 命令
    @bot.command(name='help')
    async def help_command(msg: Message):
        """显示所有可用命令。"""
        logger.info(f"收到来自 {msg.author_id} 的 help 命令")

        help_card = CardMessage()
        help_card.append(
            Card(
                Module.Header('命令列表'),
                Module.Section(
                    Element.Text(
                        '''**基础命令**
`/签到` - 每日签到获取积分
`/积分查询` - 查询当前积分和记录
`/今日签到记录` - 查看今日签到排行榜

**抽卡系统**
`/抽卡 1抽` - 进行1次抽卡（消耗2积分）
`/抽卡 10抽` - 进行10次抽卡（消耗20积分）
`/背包` - 查看我的角色和武器
`/保底` - 查看当前保底进度和抽卡统计

**点歌功能**
`/点歌 搜索 [歌曲名]` - 搜索网易云音乐歌曲
`/点歌 确认 [频道]` - 确认播放选择的歌曲
`/点歌 [歌曲ID] [频道]` - 通过网易云ID直接点歌
`/点歌 下一首` - 跳过当前播放的歌曲
`/点歌 歌单` - 查看当前歌单

**Minecraft 工具**
`/mcping [服务器IP]` - 查询 MC 服务器状态
`/错误日志 [日志内容]` - 上传 MC 错误报告

**日志上传**
直接上传 `.log` 文件即可自动上传到 McLogs 平台

**其他**
`/ping` - 测试机器人连接
`/status` - 查看机器人状态
`/help` - 显示此帮助信息''',
                        Types.Text.KMD
                    )
                ),
                Module.Divider(),
                Module.Context(
                    Element.Text('提示：每日签到前三名有额外积分奖励 | 90抽保底出5星', Types.Text.KMD)
                ),
                color='#1890FF'
            )
        )
        await msg.reply(help_card)

    # ── 点歌功能命令 ──

    @bot.command(name='点歌')
    async def music_command(msg: Message, *args: str):
        """点歌命令入口。子命令: 搜索/确认/歌单/[歌曲ID]"""
        if not music_handler:
            await msg.reply("点歌功能未启用，请在 config.toml 中启用 [music] 配置")
            return

        arg_list = list(args)
        sub_cmd = arg_list[0] if arg_list else ''

        if sub_cmd == '搜索':
            keyword = ' '.join(arg_list[1:]) if len(arg_list) > 1 else ''
            await music_handler.handle_search(msg, keyword)
        elif sub_cmd == '确认':
            channel_alias = arg_list[1] if len(arg_list) > 1 else ''
            await music_handler.handle_confirm(msg, bot, channel_alias)
        elif sub_cmd == '歌单':
            await music_handler.handle_playlist(msg)
        elif sub_cmd == '下一首':
            await music_handler.handle_skip(msg)
        elif sub_cmd.isdigit():
            # /点歌 [歌曲ID] [频道别名]
            channel_alias = arg_list[1] if len(arg_list) > 1 else ''
            await music_handler.handle_direct_play(msg, sub_cmd, bot, channel_alias)
        else:
            await msg.reply(MusicHandler._card_error(
                '参数错误',
                '用法：\n'
                '`/点歌 搜索 [歌曲名]` - 搜索歌曲\n'
                '`/点歌 确认 [频道]` - 确认选择\n'
                '`/点歌 [歌曲ID] [频道]` - 直接点歌\n'
                '`/点歌 下一首` - 跳过当前歌曲\n'
                '`/点歌 歌单` - 查看歌单\n\n'
                '频道可选，如：`/点歌 123456 华北加速`',
            ))

    @bot.command(name='点歌管理')
    async def music_admin_command(msg: Message, *args: str):
        """点歌管理命令入口。子命令: 强制结束/删除歌单"""
        if not music_handler:
            await msg.reply("点歌功能未启用")
            return

        sub_cmd = args[0] if args else ''

        if sub_cmd == '强制结束':
            await music_handler.handle_admin_stop(msg)
        elif sub_cmd == '删除歌单':
            await music_handler.handle_admin_clear(msg)
        else:
            await msg.reply(MusicHandler._card_error(
                '参数错误',
                '管理命令：\n'
                '`/点歌管理 强制结束` - 强制结束当前歌曲\n'
                '`/点歌管理 删除歌单` - 清空歌单',
            ))

    # 点歌按钮点击事件处理
    @bot.on_event(EventTypes.MESSAGE_BTN_CLICK)
    async def on_music_button_click(_, event_data):
        """处理搜索结果卡片的按钮点击。"""
        if music_handler:
            await music_handler.handle_button_click(event_data)

    # MC 聊天同步：监听同步频道消息转发到 MC 服务器
    @bot.on_message()
    async def handle_mc_chat_sync(msg: Message):
        """拦截 sync_channel 频道中的消息，转发到 MC 服务器。"""
        if mc_sync is None:
            return
        # 只处理同步频道中的消息
        channel_id = str(msg.channel.id) if msg.channel else ''
        if channel_id != mc_sync.sync_channel:
            return
        logger.info(f"MC同步频道收到消息: 频道={channel_id}, 用户={msg.author_id}, 类型={msg.type}")
        # 排除 Bot 自身消息
        if bot_self_id and msg.author_id == bot_self_id:
            return
        # 排除系统消息、文件、图片等（接受 TEXT 和 KMarkdown）
        if msg.type not in (MessageTypes.TEXT, MessageTypes.KMD):
            return
        # 检查是否是 Bot 自己转发的消息（防循环）
        content = msg.content.strip()
        if not content:
            return
        if mc_sync.is_own_message(content):
            logger.debug(f"跳过 Bot 自身转发消息: {content[:50]}")
            return
        # 获取用户昵称
        try:
            user = await bot.client.fetch_user(msg.author_id)
            username = user.username
        except Exception:
            username = msg.author_id
        # 转发到 MC 服务器
        logger.info(f"正在转发 KOOK→MC: [{username}] {content}")
        try:
            success = await mc_sync.send_to_server(username, content)
            if success:
                logger.info(f"KOOK→MC: [{username}] {content}")
            else:
                logger.warning(f"KOOK→MC 转发失败: [{username}] {content}")
        except Exception as e:
            logger.error(f"KOOK→MC 转发异常: {e}", exc_info=True)

    # 自动检测并上传 .log 文件
    @bot.on_message()
    async def handle_log_file(msg: Message):
        """自动检测 .log 文件并上传到 McLogs。"""
        # 处理 CARD 类型消息（命令+附件的情况）
        if msg.type == MessageTypes.CARD:
            try:
                # 解析 content - 可能是 JSON 字符串、字典或列表
                if isinstance(msg.content, str):
                    card_obj = json.loads(msg.content)
                elif isinstance(msg.content, dict):
                    card_obj = msg.content
                elif isinstance(msg.content, list):
                    card_obj = msg.content
                else:
                    logger.error(f"未知的 content 类型: {type(msg.content)}")
                    return

                # 获取 modules 数组
                # 如果 card_obj 是列表，直接作为 modules；如果是字典，从中获取 modules
                if isinstance(card_obj, list):
                    modules = card_obj
                else:
                    modules = card_obj.get('modules', [])

                # 查找文件模块
                for module in modules:
                    if module.get('type') == 'file':
                        file_title = module.get('title', '')
                        file_src = module.get('src', '')

                        # 检查文件名是否以 .log 结尾
                        if not file_title.lower().endswith('.log'):
                            return

                        # 上传文件
                        await upload_log_file(msg, file_src, file_title)
                        return
            except json.JSONDecodeError:
                logger.error(f"解析卡片 JSON 失败: {msg.content}")
            except Exception as e:
                logger.error(f"处理卡片消息异常: {e}", exc_info=True)
            return

        # 处理纯 FILE 类型消息
        if msg.type != MessageTypes.FILE:
            return

        # 检查文件名是否以 .log 结尾
        content = str(msg.content) if msg.content else ''
        if not content.lower().endswith('.log'):
            return

        await upload_log_file(msg, content, content.split('/')[-1])


    # 处理并上传日志文件的通用函数
    async def upload_log_file(msg: Message, file_url: str, file_name: str):
        """下载并上传日志文件到 McLogs。"""
        logger.info(f"收到来自 {msg.author_id} 的 .log 文件，准备上传")

        # 添加上传中的提示
        await msg.add_reaction('🕐')

        try:
            # 下载文件内容
            async with aiohttp.ClientSession() as session:
                async with session.get(file_url, timeout=aiohttp.ClientTimeout(total=60)) as response:
                    if response.status != 200:
                        await msg.delete_reaction('🕐')
                        error_card = CardMessage()
                        error_card.append(
                            Card(
                                Module.Header('下载失败'),
                                Module.Section(
                                    Element.Text(
                                        f'**文件下载失败**\n\n'
                                        f'状态码: {response.status}',
                                        Types.Text.KMD
                                    )
                                ),
                                color='#FF4D4F'
                            )
                        )
                        await msg.reply(error_card)
                        logger.warning(f"下载文件失败，状态码: {response.status}")
                        return

                    # 读取文件内容
                    log_content = await response.text()
                    file_size = len(log_content)

                    # 检查文件大小是否超过 mclogs 限制 (10MB)
                    max_size = 10 * 1024 * 1024  # 10MB
                    if file_size > max_size:
                        await msg.delete_reaction('🕐')
                        error_card = CardMessage()
                        error_card.append(
                            Card(
                                Module.Header('文件过大'),
                                Module.Section(
                                    Element.Text(
                                        f'**文件过大，无法上传**\n\n'
                                        f'文件大小: {file_size / 1024 / 1024:.2f} MB\n'
                                        f'最大支持: 10 MB',
                                        Types.Text.KMD
                                    )
                                ),
                                color='#FF4D4F'
                            )
                        )
                        await msg.reply(error_card)
                        logger.warning(f"文件过大: {file_size / 1024 / 1024:.2f} MB（上限 10 MB）")
                        return

                    # 上传日志到 mclogs API
                    data = {'content': log_content}
                    async with session.post(
                        'https://api.mclo.gs/1/log',
                        data=data,
                        timeout=aiohttp.ClientTimeout(total=30)
                    ) as upload_response:
                        await msg.delete_reaction('🕐')

                        if upload_response.status != 200:
                            error_text = await upload_response.text()
                            error_card = CardMessage()
                            error_card.append(
                                Card(
                                    Module.Header('上传失败'),
                                    Module.Section(
                                        Element.Text(
                                            f'**错误报告上传失败**\n\n'
                                            f'状态码: {upload_response.status}\n'
                                            f'错误信息: {error_text}',
                                            Types.Text.KMD
                                        )
                                    ),
                                    color='#FF4D4F'
                                )
                            )
                            await msg.reply(error_card)
                            logger.warning(f"上传日志失败，状态码: {upload_response.status}, 错误: {error_text}")
                            return

                        result = await upload_response.json()

                        if not result.get('success', False):
                            error_card = CardMessage()
                            error_card.append(
                                Card(
                                    Module.Header('上传失败'),
                                    Module.Section(
                                        Element.Text(
                                            f'**错误报告上传失败**\n\n'
                                            f'原因: {result.get("error", "未知错误")}',
                                            Types.Text.KMD
                                        )
                                    ),
                                    color='#FF4D4F'
                                )
                            )
                            await msg.reply(error_card)
                            logger.warning(f"上传日志失败: {result.get('error')}")
                            return

                        # 上传成功，返回卡片
                        log_url = result.get('url', '')
                        await msg.add_reaction('✅')
                        success_card = CardMessage()
                        success_card.append(
                            Card(
                                Module.Header('上传成功'),
                                Module.Section(
                                    Element.Text(
                                        '**错误报告已上传**\n\n'
                                        f'文件名: {file_name}\n'
                                        f'日志 ID: `{result.get("id", "")}`\n'
                                        f'分析链接: {log_url}',
                                        Types.Text.KMD
                                    ),
                                    Element.Button(
                                        '前往 McLogs 平台',
                                        value=log_url,
                                        click=Types.Click.LINK
                                    )
                                ),
                                color='#52C41A'
                            )
                        )
                        await msg.reply(success_card)
                        logger.info(f"日志上传成功，ID: {result.get('id')}, 链接: {log_url}")

        except aiohttp.ClientError as e:
            await msg.delete_reaction('🕐')
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('下载失败'),
                    Module.Section(
                        Element.Text(
                            f'**网络请求失败**\n\n'
                            f'错误信息: {str(e)}',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.error(f"下载/上传日志网络错误: {e}", exc_info=True)
        except Exception as e:
            await msg.delete_reaction('🕐')
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('处理失败'),
                    Module.Section(
                        Element.Text(
                            f'**发生未知错误**\n\n'
                            f'错误信息: {str(e)}',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.error(f"处理日志文件异常: {e}", exc_info=True)

    # 错误日志上传命令
    @bot.command(name='错误日志')
    async def upload_log(msg: Message, *args: str):
        """上传 Minecraft 错误报告到 McLogs 平台。"""
        log_content = ' '.join(args).strip()

        if not log_content:
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('参数错误'),
                    Module.Section(
                        Element.Text(
                            '**请提供错误日志内容**\n\n正确格式：\n`/错误日志 错误日志内容`\n\n提示：支持直接粘贴日志文本',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.info(f"用户 {msg.author_id} 使用 错误日志 命令但未提供内容")
            return

        logger.info(f"收到来自 {msg.author_id} 的 错误日志 命令，准备上传")

        try:
            # 上传日志到 mclogs API
            async with aiohttp.ClientSession() as session:
                data = {'content': log_content}
                async with session.post(
                    'https://api.mclo.gs/1/log',
                    data=data,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        error_card = CardMessage()
                        error_card.append(
                            Card(
                                Module.Header('上传失败'),
                                Module.Section(
                                    Element.Text(
                                        f'**错误报告上传失败**\n\n'
                                        f'状态码: {response.status}\n'
                                        f'错误信息: {error_text}',
                                        Types.Text.KMD
                                    )
                                ),
                                color='#FF4D4F'
                            )
                        )
                        await msg.reply(error_card)
                        logger.warning(f"上传日志失败，状态码: {response.status}, 错误: {error_text}")
                        return

                    result = await response.json()

                    if not result.get('success', False):
                        error_card = CardMessage()
                        error_card.append(
                            Card(
                                Module.Header('上传失败'),
                                Module.Section(
                                    Element.Text(
                                        f'**错误报告上传失败**\n\n'
                                        f'原因: {result.get("error", "未知错误")}',
                                        Types.Text.KMD
                                    )
                                ),
                                color='#FF4D4F'
                            )
                        )
                        await msg.reply(error_card)
                        logger.warning(f"上传日志失败: {result.get('error')}")
                        return

                    # 上传成功，返回卡片
                    log_url = result.get('url', '')
                    success_card = CardMessage()
                    success_card.append(
                        Card(
                            Module.Header('上传成功'),
                            Module.Section(
                                Element.Text(
                                    '**错误报告已上传**\n\n'
                                    f'日志 ID: `{result.get("id", "")}`\n'
                                    f'分析链接: {log_url}',
                                    Types.Text.KMD
                                ),
                                Element.Button(
                                    '前往 McLogs 平台',
                                    value=log_url,
                                    click=Types.Click.LINK
                                )
                            ),
                            color='#52C41A'
                        )
                    )
                    await msg.reply(success_card)
                    logger.info(f"日志上传成功，ID: {result.get('id')}, 链接: {log_url}")

        except aiohttp.ClientError as e:
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('上传失败'),
                    Module.Section(
                        Element.Text(
                            f'**网络请求失败**\n\n'
                            f'错误信息: {str(e)}',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.error(f"上传日志网络错误: {e}", exc_info=True)
        except Exception as e:
            error_card = CardMessage()
            error_card.append(
                Card(
                    Module.Header('上传失败'),
                    Module.Section(
                        Element.Text(
                            f'**发生未知错误**\n\n'
                            f'错误信息: {str(e)}',
                            Types.Text.KMD
                        )
                    ),
                    color='#FF4D4F'
                )
            )
            await msg.reply(error_card)
            logger.error(f"上传日志异常: {e}", exc_info=True)

    # 注册启动处理器，设置机器人状态
    @bot.on_startup
    async def on_startup(bot_obj):
        """机器人连接成功后设置游戏状态。"""
        nonlocal db_enabled

        try:
            # 初始化数据库
            logger.info("正在初始化数据库连接...")
            db_enabled = await initialize_database(config_obj)
        except Exception as e:
            logger.error(f"数据库初始化失败: {e}", exc_info=True)
            db_enabled = False

        # 启动 MC 聊天同步（如果已启用）
        nonlocal mc_sync, bot_self_id

        # 获取 Bot 自身用户 ID
        try:
            me = await bot_obj.client.fetch_me()
            bot_self_id = me.id
            logger.info(f"机器人用户 ID: {bot_self_id}")
        except Exception as e:
            logger.warning(f"获取 Bot 用户 ID 失败: {e}")
        if mc_chat_cfg['enabled'] and mc_chat_cfg['sync_channel']:
            try:
                mc_sync = MCChatSync(
                    api_url=mc_chat_cfg['api_url'],
                    sync_channel=mc_chat_cfg['sync_channel'],
                    poll_interval=mc_chat_cfg['poll_interval'],
                )
                asyncio.create_task(mc_sync.start_poll_loop(bot_obj))
                logger.info("MC聊天同步已启动")
            except Exception as e:
                logger.error(f"MC聊天同步启动失败: {e}", exc_info=True)
        else:
            logger.info("MC聊天同步未启用（mc_chat.enabled=false 或 sync_channel 未配置）")

        # 初始化点歌功能（如果已启用）
        nonlocal music_handler
        if music_cfg['enabled']:
            try:
                music_handler = MusicHandler(
                    bot_token=config_obj.bot_token,
                    netease_cookie=music_cfg['netease_cookie'],
                    admin_users=music_cfg['admin_users'],
                    default_voice_channel=music_cfg['default_voice_channel'],
                    voice_channel_aliases=music_cfg['voice_channel_aliases'],
                )
                logger.info(
                    f"点歌功能已启用 | 管理员: {len(music_cfg['admin_users'])} 人 | "
                    f"VIP: {'已配置Cookie' if music_cfg['netease_cookie'] else '未配置'}"
                )
            except Exception as e:
                logger.error(f"点歌功能初始化失败: {e}", exc_info=True)
                music_handler = None
        else:
            logger.info("点歌功能未启用（music.enabled=false）")

        try:
            # 设置机器人状态为"正在玩 原神" (ID: 16301)
            await bot_obj.client.update_playing_game(16301)
            logger.info("机器人状态已设置为: 正在玩 原神 (ID: 16301)")
        except Exception as e:
            logger.error(f"设置游戏状态失败: {e}", exc_info=True)

    # 注册关闭处理器
    @bot.on_shutdown
    async def on_shutdown(bot_obj):
        """机器人关闭时的处理函数。"""
        logger.info("用户请求关闭机器人，正在向服务器声明下线...")
        try:
            await bot_obj.client.offline()
            logger.info("机器人已成功下线")
        except Exception as e:
            logger.error(f"下线时发生错误: {e}", exc_info=True)
        finally:
            # 关闭点歌功能
            if music_handler:
                await music_handler.close()
                logger.info("点歌功能已关闭")
            # 关闭 MC 聊天同步
            if mc_sync:
                await mc_sync.close()
                logger.info("MC聊天同步已关闭")
            # 关闭数据库连接池
            if db_pool.is_initialized:
                await db_pool.close()
                logger.info("数据库连接池已关闭")

    # 启动机器人
    bot.run()


if __name__ == '__main__':
    main()
