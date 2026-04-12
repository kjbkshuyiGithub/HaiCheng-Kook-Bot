"""
点歌功能处理器。

提供歌曲搜索、队列管理、语音频道播放等完整点歌体验。
支持多用户点歌、VIP 歌曲解锁、管理员控制等功能。
"""
import asyncio
import logging
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import aiohttp

from khl import Bot, Message
from khl.card import CardMessage, Card, Module, Element, Types

from utils.netease_api import NetEaseMusicAPI, Song

logger = logging.getLogger('bot.music')

# 项目内音频缓存目录
_MUSIC_CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'music_cache')


def _esc(text: str) -> str:
    """转义 KMarkdown 特殊字符，防止歌曲名中的括号等被误解析。"""
    for ch in r'\()[]{}@#*~`':
        text = text.replace(ch, '\\' + ch)
    return text


def _ensure_cache_dir() -> str:
    """确保缓存目录存在并返回路径。"""
    os.makedirs(_MUSIC_CACHE_DIR, exist_ok=True)
    return _MUSIC_CACHE_DIR


def _find_ffmpeg() -> Optional[str]:
    """查找系统中的 FFmpeg 可执行文件路径。"""
    path = shutil.which('ffmpeg')
    if path:
        return path
    # Windows 常见路径兜底
    if os.name == 'nt':
        common = [
            os.path.join(os.environ.get('ProgramFiles', ''), 'ffmpeg', 'bin', 'ffmpeg.exe'),
            os.path.join(os.environ.get('ProgramFiles', ''), 'FFmpeg', 'bin', 'ffmpeg.exe'),
            os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'ffmpeg', 'bin', 'ffmpeg.exe'),
            'ffmpeg.exe',
        ]
        for p in common:
            if p and os.path.isfile(p):
                return p
    return None


# ─── 数据模型 ───────────────────────────────────────────


@dataclass
class QueuedSong:
    """队列中的歌曲条目。"""
    song: Song
    user_id: str
    user_name: str
    added_at: datetime = field(default_factory=datetime.now)
    channel_id: str = ''
    guild_id: str = ''
    target_channel: str = ''  # 指定播放的语音频道 ID（优先于 default_voice_channel）


# ─── 歌曲队列 ───────────────────────────────────────────


class MusicQueue:
    """线程安全的歌曲队列（内存存储）。"""

    def __init__(self):
        self._queue: list[QueuedSong] = []

    def add(self, item: QueuedSong) -> int:
        """添加歌曲到队尾。返回排队位置（从1开始）。"""
        self._queue.append(item)
        return len(self._queue)

    def get_next(self) -> Optional[QueuedSong]:
        """取出并返回队首歌曲。"""
        return self._queue.pop(0) if self._queue else None

    def peek(self) -> Optional[QueuedSong]:
        """查看队首歌曲但不移除。"""
        return self._queue[0] if self._queue else None

    def remove(self, index: int) -> bool:
        """移除指定下标（从0开始）的歌曲。"""
        if 0 <= index < len(self._queue):
            self._queue.pop(index)
            return True
        return False

    def clear(self) -> int:
        """清空队列，返回被清除的歌曲数量。"""
        count = len(self._queue)
        self._queue.clear()
        return count

    def is_empty(self) -> bool:
        return len(self._queue) == 0

    @property
    def size(self) -> int:
        return len(self._queue)

    def get_all(self) -> list[QueuedSong]:
        """返回队列的浅拷贝。"""
        return list(self._queue)


# ─── KOOK 语音连接 ──────────────────────────────────────


class VoiceConnection:
    """管理 KOOK 语音频道的连接与 RTP 音频推流。

    使用 KOOK 官方语音 API:
    - POST /api/v3/voice/join  加入语音频道，获取 RTP 推流参数
    - POST /api/v3/voice/leave 离开语音频道
    - POST /api/v3/voice/keep-alive  保持连接

    音频编码: Opus (libopus)，通过 FFmpeg 推流到 RTP 端点。
    """

    API_BASE = 'https://www.kookapp.cn/api/v3'

    def __init__(self, bot_token: str):
        self._token = bot_token
        self._channel_id: Optional[str] = None
        # RTP 推流参数（由 /voice/join 返回）
        self._rtp_ip: Optional[str] = None
        self._rtp_port: Optional[int] = None
        self._rtcp_port: Optional[int] = None
        self._rtcp_mux: bool = True
        self._bitrate: int = 48000
        self._audio_ssrc: str = '1111'
        self._audio_pt: str = '111'
        self._keepalive_task: Optional[asyncio.Task] = None
        self._keepalive_session: Optional[aiohttp.ClientSession] = None

    @property
    def is_connected(self) -> bool:
        return self._channel_id is not None and self._rtp_ip is not None

    @property
    def channel_id(self) -> Optional[str]:
        return self._channel_id

    @property
    def rtp_url(self) -> Optional[str]:
        """构建 RTP 推流 URL（供 FFmpeg 使用）。"""
        if not self._rtp_ip or not self._rtp_port:
            return None
        if self._rtcp_mux:
            return f'rtp://{self._rtp_ip}:{self._rtp_port}'
        return f'rtp://{self._rtp_ip}:{self._rtp_port}?rtcpport={self._rtcp_port}'

    def _api_headers(self) -> dict:
        return {
            'Authorization': f'Bot {self._token}',
            'Content-Type': 'application/json',
        }

    async def join(self, channel_id: str, *, force: bool = False) -> bool:
        """加入指定语音频道，获取 RTP 推流参数。

        Args:
            channel_id: 目标语音频道 ID
            force: 先离开再重新加入，获取新 RTP 端口

        Returns:
            是否成功加入
        """
        # 已在同一频道且不需要刷新端口，直接返回
        if not force and self._channel_id == channel_id and self.is_connected:
            return True

        # force 模式或切换频道：先离开（静默，不日志）
        if self._channel_id:
            await self._silent_leave()

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f'{self.API_BASE}/voice/join',
                    headers=self._api_headers(),
                    json={
                        'channel_id': channel_id,
                        'audio_ssrc': self._audio_ssrc,
                        'audio_pt': self._audio_pt,
                        'rtcp_mux': True,
                    },
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        logger.error(f"加入语音频道失败 HTTP {resp.status}: {text[:300]}")
                        return False

                    import json as _json
                    data = _json.loads(await resp.text())
                    if data.get('code') != 0:
                        logger.error(
                            f"加入语音频道 API 错误: code={data.get('code')}, "
                            f"msg={data.get('message', '')}"
                        )
                        return False

                    voice_data = data.get('data', {})

                    self._channel_id = channel_id
                    self._rtp_ip = voice_data.get('ip')
                    self._rtp_port = int(voice_data.get('port', 0))
                    self._rtcp_port = int(voice_data.get('rtcp_port', 0))
                    self._rtcp_mux = voice_data.get('rtcp_mux', True)
                    self._bitrate = int(voice_data.get('bitrate', 48000))
                    self._audio_ssrc = str(voice_data.get('audio_ssrc', self._audio_ssrc))
                    self._audio_pt = str(voice_data.get('audio_pt', self._audio_pt))

                    logger.info(f"已加入语音频道: {channel_id}")

                    # 启动 keep-alive（每45秒）
                    if self._keepalive_task is None or self._keepalive_task.done():
                        self._keepalive_task = asyncio.create_task(self._keep_alive())
                    return True

        except Exception as e:
            logger.error(f"加入语音频道异常: {e}", exc_info=True)
            return False

    async def _silent_leave(self) -> None:
        """静默离开语音频道（用于切歌时获取新端口）。"""
        # 1. 取消 keep-alive 任务
        if self._keepalive_task and not self._keepalive_task.done():
            self._keepalive_task.cancel()
            try:
                await self._keepalive_task
            except asyncio.CancelledError:
                pass
        self._keepalive_task = None
        # keepalive 的 finally 块会关闭 _keepalive_session

        # 2. 确保 keep-alive 会话已关闭
        if self._keepalive_session and not self._keepalive_session.closed:
            await self._keepalive_session.close()
        self._keepalive_session = None

        # 3. 调 API 离开
        if self._channel_id:
            try:
                async with aiohttp.ClientSession() as session:
                    await session.post(
                        f'{self.API_BASE}/voice/leave',
                        headers=self._api_headers(),
                        json={'channel_id': self._channel_id},
                        timeout=aiohttp.ClientTimeout(total=5),
                    )
                    await asyncio.sleep(0.1)  # 确保响应完全读取
            except Exception:
                pass

            # 等 KOOK 服务端释放资源
            await asyncio.sleep(1)

        self._channel_id = None
        self._rtp_ip = None
        self._rtp_port = None
        self._rtcp_port = None

    async def _keep_alive(self) -> None:
        """定期发送 keep-alive 请求，防止 RTP 端口被回收。"""
        self._keepalive_session = aiohttp.ClientSession()
        try:
            while self._channel_id:
                await asyncio.sleep(45)
                if not self._channel_id:
                    break
                try:
                    await self._keepalive_session.post(
                        f'{self.API_BASE}/voice/keep-alive',
                        headers=self._api_headers(),
                        json={'channel_id': self._channel_id},
                        timeout=aiohttp.ClientTimeout(total=5),
                    )
                except Exception:
                    pass
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"Keep-alive 异常: {e}")
        finally:
            if self._keepalive_session and not self._keepalive_session.closed:
                await self._keepalive_session.close()
            self._keepalive_session = None

    async def leave(self) -> None:
        """离开语音频道并清理资源。"""
        await self._silent_leave()
        logger.info("已离开语音频道")


# ─── 音频播放器 ─────────────────────────────────────────


class MusicPlayer:
    """音频播放器，负责下载音频并通过 RTP 推流到 KOOK 语音频道。

    使用 FFmpeg 将音频转码为 Opus 并推流到 KOOK 的 RTP 端点。
    系统需安装 FFmpeg。
    """

    def __init__(self, voice: VoiceConnection, api: NetEaseMusicAPI):
        self.voice = voice
        self.api = api
        self._ffmpeg: Optional[asyncio.subprocess.Process] = None
        self._current: Optional[QueuedSong] = None
        self._playing = False
        self._temp_file: Optional[str] = None

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def current_song(self) -> Optional[QueuedSong]:
        return self._current

    async def play(self, queued: QueuedSong) -> bool:
        """开始播放指定歌曲。

        Args:
            queued: 要播放的队列条目

        Returns:
            是否成功开始播放
        """
        if self._playing:
            return False

        song = queued.song
        self._current = queued
        self._playing = True

        try:
            # 获取音频 URL
            audio_url = await self.api.get_song_url(song.id)
            if not audio_url:
                logger.warning(f"无法获取歌曲播放URL: {song.name} (ID: {song.id})")
                self._reset()
                return False

            # 确认语音频道已连接
            if not self.voice.is_connected:
                logger.error("语音频道未连接，无法播放")
                self._reset()
                return False

            rtp_url = self.voice.rtp_url
            bitrate = self.voice._bitrate
            ssrc = self.voice._audio_ssrc
            pt = self.voice._audio_pt

            if rtp_url:
                # 先下载到临时文件，再用 FFmpeg 推流
                local_file = await self._download_audio(audio_url)
                if not local_file:
                    self._reset()
                    return False

                # 通过 FFmpeg 以 Opus 编码推流到 RTP
                await self._stream_rtp(local_file, rtp_url, bitrate, ssrc, pt)
            else:
                logger.error("无 RTP 推流地址，无法播放")
                self._reset()
                return False

            self._reset()
            return True

        except Exception as e:
            logger.error(f"播放歌曲异常: {e}", exc_info=True)
            self._reset()
            return False

    async def _download_audio(self, audio_url: str) -> Optional[str]:
        """下载音频到项目缓存目录。返回文件路径，失败返回 None。"""
        cache_dir = _ensure_cache_dir()
        self._temp_file = os.path.join(
            cache_dir,
            f'music_{datetime.now().strftime("%Y%m%d%H%M%S%f")}.mp3',
        )
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    audio_url,
                    timeout=aiohttp.ClientTimeout(total=120),
                ) as resp:
                    if resp.status != 200:
                        logger.error(f"下载音频失败 HTTP {resp.status}")
                        self._cleanup_temp()
                        return None
                    with open(self._temp_file, 'wb') as f:
                        async for chunk in resp.content.iter_chunked(8192):
                            f.write(chunk)
            logger.info(f"音频下载完成: {os.path.basename(self._temp_file)}")
            return self._temp_file
        except Exception as e:
            logger.error(f"下载音频异常: {e}", exc_info=True)
            self._cleanup_temp()
            return None

    async def _stream_rtp(
        self, input_file: str, rtp_url: str,
        bitrate: int, ssrc: str, pt: str,
    ) -> None:
        """通过 FFmpeg 将音频以 Opus 编码推流到 RTP 端点。"""
        # 构造 tee 输出格式，包含 SSRC 和 payload type
        tee_output = (
            f'[select=a:f=rtp:ssrc={ssrc}:payload_type={pt}]{rtp_url}'
        )

        cmd = [
            'ffmpeg',
            '-re',
            '-i', input_file,
            '-map', '0:a:0',
            '-acodec', 'libopus',
            '-ab', str(bitrate),
            '-ac', '2',
            '-ar', '48000',
            '-filter:a', 'volume=0.8',
            '-f', 'tee',
            tee_output,
        ]

        ffmpeg_path = _find_ffmpeg()
        if not ffmpeg_path:
            logger.error("FFmpeg 未安装，无法推流")
            return

        cmd[0] = ffmpeg_path  # 替换 'ffmpeg' 为完整路径

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self._ffmpeg = proc

        _, stderr = await proc.communicate()
        ret_code = proc.returncode

        # 如果 stop() 已清理引用，不再重复操作
        if self._ffmpeg is proc:
            self._ffmpeg = None

        if ret_code and ret_code != 0:
            stderr_text = stderr.decode(errors='replace')[-500:] if stderr else ''
            logger.debug(f"FFmpeg 退出码 {ret_code}: {stderr_text}")
        else:
            logger.debug("FFmpeg 推流结束")

    async def stop(self) -> bool:
        """停止当前播放。

        Returns:
            是否有播放被停止
        """
        if not self._playing:
            return False

        self._playing = False

        # 终止 FFmpeg
        if self._ffmpeg and self._ffmpeg.returncode is None:
            try:
                self._ffmpeg.terminate()
                await asyncio.wait_for(self._ffmpeg.wait(), timeout=5)
            except asyncio.TimeoutError:
                self._ffmpeg.kill()
            except Exception:
                pass
        self._ffmpeg = None

        self._cleanup_temp()
        self._current = None
        logger.info("已停止播放")
        return True

    async def close(self) -> None:
        """关闭播放器，释放所有资源。"""
        await self.stop()

    def _reset(self) -> None:
        """重置播放状态。"""
        self._playing = False
        self._current = None
        self._ffmpeg = None
        self._cleanup_temp()

    def _cleanup_temp(self) -> None:
        """清理临时文件。"""
        if self._temp_file and os.path.exists(self._temp_file):
            try:
                os.remove(self._temp_file)
            except OSError:
                pass
            self._temp_file = None


# ─── 点歌处理器 ─────────────────────────────────────────


class MusicHandler:
    """点歌功能主处理器。

    管理搜索缓存、歌曲队列、音频播放的完整生命周期。

    命令:
    - /点歌 搜索 [歌曲名]   搜索歌曲并返回带按钮的卡片
    - /点歌 确认            确认搜索中选择的歌曲
    - /点歌 [网易云ID]      直接通过歌曲 ID 点歌
    - /点歌 歌单            查看当前歌单

    管理员命令:
    - /点歌管理 强制结束     强制结束当前歌曲
    - /点歌管理 删除歌单     清空整个歌单
    """

    # 用户搜索结果缓存: user_id -> (songs, selected_index)
    # selected_index 为 -1 表示尚未选择
    # _search_cache: user_id -> (songs, selected_index, text_channel_id, guild_id)
    _search_cache: dict[str, tuple[list[Song], int, str, str]]

    def __init__(
        self,
        bot_token: str,
        netease_cookie: str = '',
        admin_users: Optional[list[str]] = None,
        default_voice_channel: str = '',
        voice_channel_aliases: Optional[dict[str, str]] = None,
        bot: Optional[Bot] = None,
    ):
        self.api = NetEaseMusicAPI(cookie=netease_cookie)
        self.voice = VoiceConnection(bot_token)
        self.player = MusicPlayer(self.voice, self.api)
        self.queue = MusicQueue()
        self.admin_users: list[str] = admin_users or []
        self.default_voice_channel = default_voice_channel
        self.voice_channel_aliases: dict[str, str] = voice_channel_aliases or {}
        self._bot = bot
        self._search_cache = {}
        self._play_task: Optional[asyncio.Task] = None

    # ── 权限 ──

    def is_admin(self, user_id: str) -> bool:
        return user_id in self.admin_users

    # ── 生命周期 ──

    async def close(self) -> None:
        """关闭处理器，释放所有资源。"""
        # 1. 停止播放任务
        if self._play_task and not self._play_task.done():
            self._play_task.cancel()
            try:
                await self._play_task
            except asyncio.CancelledError:
                pass
        self._play_task = None

        # 2. 停止播放器（终止 FFmpeg）
        await self.player.close()

        # 3. 离开语音频道（关闭 keepalive session + 调 API leave）
        await self.voice.leave()

        # 4. 关闭网易云 API session
        await self.api.close()

    # ── 命令处理 ──

    async def handle_search(self, msg: Message, keyword: str) -> None:
        """处理 /点歌 搜索 [歌曲名]"""
        if not keyword.strip():
            await msg.reply(self._card_error('请输入歌曲名称', '用法：/点歌 搜索 [歌曲名称]'))
            return

        songs = await self.api.search(keyword.strip(), limit=8)

        if not songs:
            await msg.reply(self._card_error('未找到相关歌曲', f'搜索 "{keyword.strip()}" 无结果'))
            return

        # 缓存搜索结果及频道信息（用于按钮直接点歌时发送反馈）
        text_ch_id = ''
        guild_id = ''
        try:
            if msg.channel:
                text_ch_id = str(msg.channel.id)
            if hasattr(msg.channel, 'guild_id'):
                guild_id = str(msg.channel.guild_id)  # type: ignore[attr-defined]
        except Exception:
            pass
        self._search_cache[msg.author_id] = (songs, -1, text_ch_id, guild_id)

        card = self._build_search_card(songs, msg.author_id)
        await msg.reply(card)
        logger.info(f"用户 {msg.author_id} 搜索 '{keyword.strip()}'，返回 {len(songs)} 首")

    async def handle_confirm(self, msg: Message, bot: Bot, channel_alias: str = '') -> None:
        """处理 /点歌 确认 [频道别名]"""
        cache_entry = self._search_cache.get(msg.author_id)
        if not cache_entry:
            await msg.reply(self._card_error(
                '没有待确认的歌曲',
                '请先使用 /点歌 搜索 [歌曲名称] 搜索并选择歌曲',
            ))
            return

        songs, selected_idx, _, _ = cache_entry
        if selected_idx < 0 or selected_idx >= len(songs):
            await msg.reply(self._card_error(
                '尚未选择歌曲',
                '请先在搜索结果中点击按钮选择一首歌曲，再使用 /点歌 确认',
            ))
            return

        song = songs[selected_idx]

        # 清除缓存
        del self._search_cache[msg.author_id]

        # 解析频道别名
        target_channel = self._resolve_channel(channel_alias)

        # 添加到队列
        await self._enqueue_and_maybe_play(msg, song, bot, target_channel=target_channel)

    async def handle_direct_play(self, msg: Message, song_id_str: str, bot: Bot, channel_alias: str = '') -> None:
        """处理 /点歌 [网易云歌曲ID] [频道别名]"""
        try:
            song_id = int(song_id_str.strip())
        except ValueError:
            await msg.reply(self._card_error(
                '歌曲 ID 无效',
                f'"{song_id_str}" 不是有效的网易云歌曲 ID（应为纯数字）',
            ))
            return

        # 获取歌曲详情
        song = await self.api.get_song_detail(song_id)
        if not song:
            await msg.reply(self._card_error(
                '获取歌曲信息失败',
                f'未找到 ID 为 {song_id} 的歌曲',
            ))
            return

        # 解析频道别名
        target_channel = self._resolve_channel(channel_alias)

        await self._enqueue_and_maybe_play(msg, song, bot, target_channel=target_channel)

    async def handle_skip(self, msg: Message) -> None:
        """处理 /点歌 下一首"""
        current = self.player.current_song
        song_name = _esc(current.song.name) if current else ''

        if not self.player.is_playing and self.queue.is_empty():
            await msg.reply(self._card_info('提示', '当前没有在播放的歌曲，歌单也为空'))
            return

        await self.player.stop()

        if song_name:
            await msg.reply(self._card_success('已跳过', f'跳过歌曲：**{song_name}**'))
        else:
            await msg.reply(self._card_success('已跳过', '已跳过当前歌曲'))

        # 播放下一首
        await self._try_play_next()

    async def handle_playlist(self, msg: Message) -> None:
        """处理 /点歌 歌单"""
        current = self.player.current_song
        queued = self.queue.get_all()

        if not current and not queued:
            await msg.reply(self._card_info('当前歌单', '歌单为空，快使用 /点歌 搜索 来点歌吧'))
            return

        sections = []

        if current:
            sections.append(
                f'正在播放：**{_esc(current.song.name)}** - {_esc(current.song.artist)}\n'
                f'点歌人：{current.user_name} | 时长：{current.song.duration_str}'
            )

        if queued:
            queue_lines = []
            for i, item in enumerate(queued):
                queue_lines.append(
                    f'{i + 1}. **{_esc(item.song.name)}** - {_esc(item.song.artist)}\n'
                    f'   点歌人：{item.user_name} | 时长：{item.song.duration_str}'
                )
            sections.append(
                f'排队中（{len(queued)} 首）：\n' + '\n'.join(queue_lines)
            )

        card = CardMessage()
        card.append(Card(
            Module.Header('当前歌单'),
            Module.Section(Element.Text('\n\n'.join(sections), Types.Text.KMD)),
            Module.Divider(),
            Module.Context(
                Element.Text(f'共 {len(queued)} 首在排队 | 使用 /点歌 搜索 添加更多', Types.Text.KMD),
            ),
            color='#1890FF',
        ))
        await msg.reply(card)

    async def handle_admin_stop(self, msg: Message) -> None:
        """处理 /点歌管理 强制结束"""
        if not self.is_admin(msg.author_id):
            await msg.reply(self._card_error('权限不足', '只有管理员可以执行此操作'))
            return

        if not self.player.is_playing:
            await msg.reply(self._card_info('提示', '当前没有正在播放的歌曲'))
            return

        current = self.player.current_song
        song_name = _esc(current.song.name) if current else '未知'

        await self.player.stop()

        await msg.reply(self._card_success('已停止播放', f'强制结束歌曲：**{song_name}**'))
        logger.info(f"管理员 {msg.author_id} 强制停止歌曲: {song_name}")

        # 继续播放下一首
        await self._try_play_next()

    async def handle_admin_clear(self, msg: Message) -> None:
        """处理 /点歌管理 删除歌单"""
        if not self.is_admin(msg.author_id):
            await msg.reply(self._card_error('权限不足', '只有管理员可以执行此操作'))
            return

        count = self.queue.clear()
        await msg.reply(self._card_success('歌单已清空', f'已移除 {count} 首排队中的歌曲'))
        logger.info(f"管理员 {msg.author_id} 清空歌单（{count} 首）")

    async def handle_button_click(self, event_data) -> None:
        """处理搜索结果卡片的按钮点击事件，直接将歌曲加入播放队列。"""
        try:
            body = event_data.body if hasattr(event_data, 'body') else event_data

            value = body.get('value', '')
            if not value.startswith('music_select:'):
                return

            parts = value.split(':')
            if len(parts) != 3:
                return

            user_id = parts[1]
            try:
                song_index = int(parts[2])
            except ValueError:
                return

            # 查找该用户的搜索缓存
            cache_entry = self._search_cache.get(user_id)
            if not cache_entry:
                return

            songs, _, text_channel_id, guild_id = cache_entry
            if song_index < 0 or song_index >= len(songs):
                return

            song = songs[song_index]

            # 获取用户名
            user_name = user_id
            if self._bot:
                try:
                    user = await self._bot.client.fetch_user(user_id)
                    user_name = user.username
                except Exception:
                    pass

            queued = QueuedSong(
                song=song,
                user_id=user_id,
                user_name=user_name,
                channel_id=text_channel_id,
                guild_id=guild_id,
            )

            # 加入队列并构建反馈卡片
            if self.player.is_playing:
                pos = self.queue.add(queued)
                card = self._card_success(
                    '已加入歌单',
                    f'**{_esc(song.name)}** - {_esc(song.artist)}\n'
                    f'专辑：{_esc(song.album)} | 时长：{song.duration_str}\n'
                    f'排队位置：第 {pos} 位',
                )
            else:
                self.queue.add(queued)
                card = self._card_success(
                    '正在准备播放',
                    f'**{_esc(song.name)}** - {_esc(song.artist)}\n'
                    f'专辑：{_esc(song.album)} | 时长：{song.duration_str}',
                )

            # 发送反馈到频道
            if self._bot and text_channel_id:
                try:
                    ch = await self._bot.client.fetch_public_channel(text_channel_id)
                    await ch.send(card)
                except Exception as e:
                    logger.debug(f"按钮点歌回复失败: {e}")

            # 空闲时开始播放
            if not self.player.is_playing:
                await self._try_play_next()

            logger.info(f"用户 {user_id} 通过按钮点歌: {song.name}")

        except Exception as e:
            logger.error(f"处理按钮点击异常: {e}", exc_info=True)

    # ── 内部方法 ──

    def _resolve_channel(self, alias: str = '') -> str:
        """将频道别名解析为频道 ID。

        Args:
            alias: 用户输入的别名（如"华北加速"），为空则返回默认频道

        Returns:
            频道 ID，未匹配则返回空字符串
        """
        if not alias:
            return self.default_voice_channel
        return self.voice_channel_aliases.get(alias, '')

    async def _enqueue_and_maybe_play(
        self, msg: Message, song: Song, bot: Bot, *, target_channel: str = '',
    ) -> None:
        """将歌曲加入队列，若当前空闲则立即开始播放。

        Args:
            target_channel: 指定播放的语音频道 ID（由频道别名解析而来）
        """
        user_name = msg.author_id
        try:
            user = await bot.client.fetch_user(msg.author_id)
            user_name = user.username
        except Exception:
            pass

        channel_id = ''
        try:
            if msg.channel:
                channel_id = str(msg.channel.id)
        except Exception:
            pass

        guild_id = ''
        try:
            if msg.channel and hasattr(msg.channel, 'guild_id'):
                guild_id = str(msg.channel.guild_id)  # type: ignore[attr-defined]
        except Exception:
            pass

        queued = QueuedSong(
            song=song,
            user_id=msg.author_id,
            user_name=user_name,
            channel_id=channel_id,
            guild_id=guild_id,
            target_channel=target_channel,
        )

        if self.player.is_playing:
            pos = self.queue.add(queued)
            await msg.reply(self._card_success(
                '已加入歌单',
                f'**{_esc(song.name)}** - {_esc(song.artist)}\n'
                f'专辑：{_esc(song.album)} | 时长：{song.duration_str}\n'
                f'排队位置：第 {pos} 位',
            ))
        else:
            self.queue.add(queued)
            await msg.reply(self._card_success(
                '正在准备播放',
                f'**{_esc(song.name)}** - {_esc(song.artist)}\n'
                f'专辑：{_esc(song.album)} | 时长：{song.duration_str}',
            ))
            await self._try_play_next()

    async def _try_play_next(self, _depth: int = 0) -> None:
        """若当前未在播放，从队列取下一首并播放。"""
        if self.player.is_playing or _depth > 20:
            return

        next_item = self.queue.get_next()
        if not next_item:
            return

        # 确定语音频道（优先使用点歌时指定的频道）
        channel_id = (
            next_item.target_channel
            or self.default_voice_channel
            or next_item.channel_id
        )
        if not channel_id:
            logger.warning("无法确定语音频道，放弃播放")
            return

        joined = await self.voice.join(channel_id, force=True)
        if not joined:
            logger.error(f"无法加入语音频道 {channel_id}，跳过此歌曲")
            await self._try_play_next(_depth=_depth + 1)
            return

        self._play_task = asyncio.create_task(self._play_and_continue(next_item))

    async def _play_and_continue(self, queued: QueuedSong) -> None:
        """播放一首歌，完成后自动继续下一首。"""
        logger.info(f"播放: {queued.song.name} (点歌人: {queued.user_name})")
        success = await self.player.play(queued)

        if not success:
            logger.warning(f"播放失败: {queued.song.name}")

        # 延迟后尝试下一首
        await asyncio.sleep(2)
        has_more = not self.queue.is_empty()
        await self._try_play_next()

        # 歌单已空且不在播放中，自动离开语音频道
        # 必须在 _try_play_next 之前用 has_more 判断，
        # 因为 _try_play_next 创建新 task 后立即返回，新 task 可能还没开始执行
        if not has_more and not self.player.is_playing:
            await self.voice.leave()
            logger.info("歌单已播放完毕，已自动离开语音频道")

    # ── 卡片构建 ──

    def _build_search_card(self, songs: list[Song], user_id: str) -> CardMessage:
        """构建搜索结果卡片（含歌曲信息和选择按钮）。"""
        song_lines = []
        for i, s in enumerate(songs):
            song_lines.append(
                f'{i + 1}. **{_esc(s.name)}** - {_esc(s.artist)}\n'
                f'   专辑：{_esc(s.album)} | 时长：{s.duration_str}'
            )

        # KOOK action-group 最多 4 个按钮
        buttons = []
        for i, s in enumerate(songs[:4]):
            label = f'{i + 1}. {s.name}'
            if len(label) > 20:
                label = label[:18] + '..'
            theme = Types.Theme.PRIMARY if i == 0 else Types.Theme.SECONDARY
            buttons.append(Element.Button(
                label,
                value=f'music_select:{user_id}:{i}',
                click=Types.Click.RETURN_VAL,
                theme=theme,
            ))

        card = CardMessage()
        card.append(Card(
            Module.Header('搜索结果'),
            Module.Section(Element.Text('\n'.join(song_lines), Types.Text.KMD)),
            Module.Divider(),
            Module.Header('点击按钮直接点歌'),
            Module.ActionGroup(*buttons),
            Module.Divider(),
            Module.Context(
                Element.Text(
                    f'找到 {len(songs)} 首歌曲 | 点击按钮直接点歌 | 或使用 /点歌 [歌曲ID] 直接播放',
                    Types.Text.KMD,
                ),
            ),
            color='#9932CC',
        ))
        return card

    # ── 通用卡片 ──

    @staticmethod
    def _card_error(title: str, body: str) -> CardMessage:
        cm = CardMessage()
        cm.append(Card(
            Module.Header(title),
            Module.Section(Element.Text(f'**{body}**', Types.Text.KMD)),
            color='#FF4D4F',
        ))
        return cm

    @staticmethod
    def _card_success(title: str, body: str) -> CardMessage:
        cm = CardMessage()
        cm.append(Card(
            Module.Header(title),
            Module.Section(Element.Text(body, Types.Text.KMD)),
            color='#52C41A',
        ))
        return cm

    @staticmethod
    def _card_info(title: str, body: str) -> CardMessage:
        cm = CardMessage()
        cm.append(Card(
            Module.Header(title),
            Module.Section(Element.Text(f'**{body}**', Types.Text.KMD)),
            color='#1890FF',
        ))
        return cm