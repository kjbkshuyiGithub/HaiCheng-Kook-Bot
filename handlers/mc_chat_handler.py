"""
MC-KOOK 双向消息同步处理器。

通过轮询 McKookChat REST API 获取 MC 聊天消息并转发到指定 KOOK 频道，
同时监听该频道的消息并转发到 MC 服务器。
"""
import asyncio
import logging
import time
from typing import List, Optional, Tuple

import aiohttp

logger = logging.getLogger('bot')


class MCChatSync:
    """封装与 McKookChat API 的交互，提供双向消息同步。"""

    def __init__(self, api_url: str, sync_channel: str, poll_interval: int = 2):
        self.api_url = api_url.rstrip('/')
        self.sync_channel = sync_channel
        self.poll_interval = poll_interval

        # 记录最新消息时间戳，用于去重（毫秒，与 API 一致）
        self._last_timestamp: int = int(time.time() * 1000)

        # 记录 Bot 最近转发到 KOOK 的消息，用于防止循环
        # 格式: [(content, timestamp), ...]
        self._recent_sent_messages: List[Tuple[str, float]] = []
        self._max_recent = 50

        # aiohttp session（在 start_poll_loop 中创建）
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 aiohttp session。"""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=10)
            )
        return self._session

    async def close(self):
        """关闭 aiohttp session。"""
        if self._session and not self._session.closed:
            await self._session.close()

    async def get_status(self) -> Optional[dict]:
        """调用 GET /api/status 获取 MC 服务器状态。"""
        session = await self._get_session()
        try:
            async with session.get(f'{self.api_url}/api/status') as resp:
                if resp.status == 200:
                    return await resp.json()
                logger.warning(f"MC status API 返回非200状态码: {resp.status}")
                return None
        except aiohttp.ClientError as e:
            logger.error(f"获取 MC 状态失败: {e}")
            return None

    async def poll_messages(self, after_timestamp: float) -> Tuple[List[dict], float]:
        """
        调用 GET /api/messages?after=xxx 获取新消息。

        返回: (新消息列表, 最新时间戳)
        """
        session = await self._get_session()
        try:
            url = f'{self.api_url}/api/messages?after={after_timestamp}'
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    logger.debug(f"MC messages API 响应: {data}")
                    # 兼容两种响应格式：{messages: [...]} 或直接返回列表
                    if isinstance(data, list):
                        messages = data
                    elif isinstance(data, dict):
                        messages = data.get('messages', [])
                    else:
                        logger.warning(f"MC messages API 返回了意外的数据类型: {type(data)}")
                        messages = []

                    # 更新最新时间戳
                    latest_ts = after_timestamp
                    for msg in messages:
                        msg_ts = msg.get('timestamp', 0)
                        if msg_ts > latest_ts:
                            latest_ts = msg_ts
                    return messages, latest_ts
                else:
                    text = await resp.text()
                    logger.warning(f"MC messages API 返回非200状态码: {resp.status} - {text}")
                return [], after_timestamp
        except aiohttp.ClientError as e:
            logger.error(f"轮询 MC 消息失败: {e}")
            return [], after_timestamp

    async def send_to_server(self, username: str, content: str) -> bool:
        """
        调用 POST /api/kook/message 将 KOOK 消息发送到 MC 服务器。

        返回: 是否发送成功
        """
        session = await self._get_session()
        try:
            payload = {
                'username': username,
                'content': content,
            }
            logger.info(f"POST {self.api_url}/api/kook/message payload={payload}")
            async with session.post(
                f'{self.api_url}/api/kook/message',
                json=payload,
            ) as resp:
                resp_text = await resp.text()
                logger.info(f"MC API 响应: status={resp.status}, body={resp_text}")
                if resp.status == 200:
                    return True
                else:
                    logger.warning(f"转发消息到 MC 失败: {resp.status} - {resp_text}")
                    return False
        except aiohttp.ClientError as e:
            logger.error(f"转发消息到 MC 网络错误: {e}")
            return False

    def record_sent_message(self, content: str):
        """记录 Bot 发送到 KOOK 的消息内容，用于防循环检测。"""
        self._recent_sent_messages.append((content, time.time()))
        # 清理超过 30 秒的记录
        cutoff = time.time() - 30
        self._recent_sent_messages = [
            (c, t) for c, t in self._recent_sent_messages if t > cutoff
        ]
        # 限制列表大小
        if len(self._recent_sent_messages) > self._max_recent:
            self._recent_sent_messages = self._recent_sent_messages[-self._max_recent:]

    def is_own_message(self, content: str) -> bool:
        """
        检查消息是否是 Bot 自己发送的（防循环）。

        匹配逻辑：Bot 转发到 KOOK 的格式为 "[玩家名] 消息内容"，
        检查最近 30 秒内是否有相同内容的记录。
        """
        now = time.time()
        for sent_content, sent_time in self._recent_sent_messages:
            if now - sent_time > 30:
                continue
            if sent_content == content:
                return True
        return False

    async def start_poll_loop(self, bot):
        """
        后台轮询任务：定期从 MC 服务器拉取消息并转发到 KOOK 频道。
        """
        logger.info(
            f"MC聊天同步轮询已启动 - API: {self.api_url}, "
            f"频道: {self.sync_channel}, 间隔: {self.poll_interval}s"
        )

        first_poll = True

        while True:
            try:
                messages, new_ts = await self.poll_messages(self._last_timestamp)

                if first_poll:
                    first_poll = False
                    logger.info(f"MC 首次轮询结果: {len(messages)} 条消息, 当前时间戳: {self._last_timestamp}")

                if messages:
                    self._last_timestamp = new_ts

                    for msg in messages:
                        # 只转发 source=minecraft 的消息
                        source = msg.get('source', '')
                        if source != 'minecraft':
                            continue

                        # 兼容 playerName/username 和 message/content 两种字段名
                        username = msg.get('playerName', msg.get('username', 'Unknown'))
                        content = msg.get('message', msg.get('content', ''))
                        if not content:
                            continue

                        # 格式化为纯文本
                        formatted = f"[{username}] {content}"

                        # 发送到 KOOK 频道
                        try:
                            channel = await bot.client.fetch_public_channel(
                                self.sync_channel
                            )
                            await channel.send(formatted)

                            # 记录已发送的消息（防循环）
                            self.record_sent_message(formatted)

                            logger.info(f"MC→KOOK: {formatted}")
                        except Exception as e:
                            logger.error(f"转发 MC 消息到 KOOK 失败: {e}")

                elif new_ts > self._last_timestamp:
                    # 没有新消息但时间戳更新了（比如有非 minecraft 消息）
                    self._last_timestamp = new_ts

            except Exception as e:
                logger.error(f"MC 聊天同步轮询异常: {e}", exc_info=True)

            await asyncio.sleep(self.poll_interval)
