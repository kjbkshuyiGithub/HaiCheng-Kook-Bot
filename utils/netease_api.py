"""
网易云音乐 API 客户端。

提供歌曲搜索、播放URL获取、歌曲详情查询等功能。
支持使用 Cookie 解锁 VIP 歌曲播放。
"""
import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Optional

import aiohttp

logger = logging.getLogger('bot.netease')


@dataclass
class Song:
    """歌曲信息数据模型。"""
    id: int
    name: str
    artist: str
    album: str = ''
    duration: int = 0  # 毫秒
    pic_url: str = ''

    @property
    def duration_str(self) -> str:
        """格式化时长为 mm:ss。"""
        if self.duration <= 0:
            return '--:--'
        seconds = self.duration // 1000
        minutes, seconds = divmod(seconds, 60)
        return f'{minutes:02d}:{seconds:02d}'


class NetEaseMusicAPI:
    """网易云音乐 API 客户端。

    支持搜索歌曲、获取播放 URL、查询歌曲详情。
    可通过配置 Cookie 来解锁 VIP 歌曲的播放。

    使用示例:
        api = NetEaseMusicAPI()
        songs = await api.search('周杰伦')
        url = await api.get_song_url(songs[0].id)
    """

    BASE_URL = 'https://music.163.com/api'

    def __init__(self, cookie: str = ''):
        self.cookie = cookie
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 aiohttp 会话。"""
        if self._session is None or self._session.closed:
            headers = {
                'Referer': 'https://music.163.com/',
                'User-Agent': (
                    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                    'AppleWebKit/537.36 (KHTML, like Gecko) '
                    'Chrome/120.0.0.0 Safari/537.36'
                ),
                'Accept': '*/*',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            }
            if self.cookie:
                headers['Cookie'] = self.cookie
            self._session = aiohttp.ClientSession(headers=headers)
        return self._session

    async def close(self) -> None:
        """关闭 API 会话，释放资源。"""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def search(self, keyword: str, limit: int = 10) -> list[Song]:
        """搜索歌曲。

        Args:
            keyword: 搜索关键词（歌名/歌手/歌词）
            limit: 返回结果数量（最大 30）

        Returns:
            歌曲列表，搜索失败时返回空列表
        """
        session = await self._get_session()
        params = {
            's': keyword,
            'type': 1,  # 搜索类型: 1=歌曲
            'offset': 0,
            'limit': min(limit, 30),
        }

        try:
            async with session.get(
                f'{self.BASE_URL}/search/get',
                params=params,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    logger.warning(f"搜索请求失败，状态码: {resp.status}")
                    return []

                data = json.loads(await resp.text())
                if data.get('code') != 200:
                    logger.warning(f"搜索返回错误码: {data.get('code')}, 消息: {data.get('message', '')}")
                    return []

                result_songs = data.get('result', {}).get('songs', [])
                songs = []

                for item in result_songs:
                    artists = item.get('artists', [])
                    artist_name = '/'.join(a.get('name', '') for a in artists)

                    album = item.get('album', {})
                    pic_url = album.get('picUrl', '') or album.get('blurPicUrl', '')

                    songs.append(Song(
                        id=item.get('id', 0),
                        name=item.get('name', '未知'),
                        artist=artist_name or '未知歌手',
                        album=album.get('name', ''),
                        duration=item.get('duration', 0),
                        pic_url=pic_url,
                    ))

                logger.debug(f"搜索 '{keyword}' 返回 {len(songs)} 首歌曲")
                return songs

        except asyncio.TimeoutError:
            logger.warning(f"搜索 '{keyword}' 超时")
            return []
        except aiohttp.ClientError as e:
            logger.error(f"搜索网络错误: {e}")
            return []
        except Exception as e:
            logger.error(f"搜索异常: {e}", exc_info=True)
            return []

    async def get_song_url(self, song_id: int) -> Optional[str]:
        """获取歌曲播放 URL。

        依次尝试以下方式获取:
        1. 增强播放 URL API（支持 Cookie 解锁 VIP）
        2. 外链重定向 URL

        Args:
            song_id: 网易云音乐歌曲 ID

        Returns:
            音频文件 URL，获取失败返回 None
        """
        session = await self._get_session()

        # 方法1: 增强播放 URL API
        url = await self._get_url_via_api(session, song_id)
        if url:
            return url

        # 方法2: 外链重定向
        url = await self._get_url_via_outer(session, song_id)
        if url:
            return url

        logger.warning(f"获取歌曲 {song_id} 播放URL失败（可能需要VIP/Cookie）")
        return None

    async def _get_url_via_api(
        self, session: aiohttp.ClientSession, song_id: int
    ) -> Optional[str]:
        """通过增强播放 URL API 获取。有 Cookie 时尝试无损音质。"""
        # 比特率: 999000=无损/Hi-Res, 320000=极高(320k), 192000=较高, 128000=标准
        bitrates = [999000, 320000] if self.cookie else [320000]

        for br in bitrates:
            try:
                params = {
                    'id': song_id,
                    'ids': f'[{song_id}]',
                    'br': br,
                }
                async with session.get(
                    f'{self.BASE_URL}/song/enhance/player/url',
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    if resp.status != 200:
                        continue

                    data = json.loads(await resp.text())
                    if data.get('code') != 200:
                        continue

                    url_data = data.get('data', [])
                    if url_data and isinstance(url_data, list):
                        audio_url = url_data[0].get('url')
                        if audio_url:
                            logger.debug(f"API获取歌曲 {song_id} URL成功 (br={br})")
                            return audio_url
            except Exception as e:
                logger.debug(f"API方式获取URL失败 (br={br}): {e}")

        return None

    async def _get_url_via_outer(
        self, session: aiohttp.ClientSession, song_id: int
    ) -> Optional[str]:
        """通过外链重定向获取播放 URL。"""
        try:
            async with session.get(
                f'https://music.163.com/song/media/outer/url?id={song_id}.mp3',
                timeout=aiohttp.ClientTimeout(total=15),
                allow_redirects=False,
            ) as resp:
                if resp.status in (301, 302):
                    location = resp.headers.get('Location', '')
                    if location and 'music.126.net' in location:
                        logger.debug(f"外链获取歌曲 {song_id} URL成功")
                        return location
                elif resp.status == 200:
                    # 某些情况下直接返回内容
                    final_url = str(resp.url)
                    if 'music.126.net' in final_url:
                        return final_url
        except Exception as e:
            logger.debug(f"外链方式获取URL失败: {e}")
        return None

    async def get_song_detail(self, song_id: int) -> Optional[Song]:
        """获取歌曲详情。

        Args:
            song_id: 网易云音乐歌曲 ID

        Returns:
            歌曲信息，获取失败返回 None
        """
        session = await self._get_session()
        params = {
            'id': song_id,
            'ids': f'[{song_id}]',
        }

        try:
            async with session.get(
                f'{self.BASE_URL}/song/detail',
                params=params,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return None

                data = json.loads(await resp.text())
                if data.get('code') != 200:
                    return None

                songs = data.get('songs', [])
                if not songs:
                    return None

                item = songs[0]
                artists = item.get('artists', [])
                artist_name = '/'.join(a.get('name', '') for a in artists)
                album = item.get('album', {})

                return Song(
                    id=item.get('id', song_id),
                    name=item.get('name', '未知'),
                    artist=artist_name or '未知歌手',
                    album=album.get('name', ''),
                    duration=item.get('duration', 0),
                    pic_url=album.get('picUrl', ''),
                )
        except Exception as e:
            logger.error(f"获取歌曲详情异常: {e}", exc_info=True)
            return None