"""
签到相关数据库操作。
"""
import logging
from typing import List, Optional
from .base import BaseRepository

logger = logging.getLogger('bot.database.checkin')


class CheckinRepository(BaseRepository):
    """签到操作仓库。"""

    async def create_checkin(self, user_id: str, checkin_time: str, checkin_date: str) -> bool:
        """创建签到记录。"""
        try:
            await self.execute(
                """
                INSERT INTO checkins (user_id, checkin_time, checkin_date)
                VALUES (%s, %s, %s)
                AS new
                ON DUPLICATE KEY UPDATE checkin_time = new.checkin_time
                """,
                (user_id, checkin_time, checkin_date)
            )
            logger.info(f"已为用户 {user_id} 创建签到记录，时间: {checkin_time}")
            return True
        except Exception as e:
            logger.error(f"为用户 {user_id} 创建签到记录失败: {e}")
            return False

    async def get_today_checkins(self, today_date: str) -> List[dict]:
        """获取指定日期的所有签到记录。"""
        query = """
        SELECT user_id, checkin_time, checkin_date
        FROM checkins
        WHERE checkin_date = %s
        ORDER BY checkin_time ASC
        """
        return await self.fetch_all(query, (today_date,))

    async def get_user_last_checkin(self, user_id: str) -> Optional[dict]:
        """获取用户最后一次签到记录。"""
        query = """
        SELECT user_id, checkin_time, checkin_date
        FROM checkins
        WHERE user_id = %s
        ORDER BY checkin_time DESC
        LIMIT 1
        """
        return await self.fetch_one(query, (user_id,))

    async def has_checked_in_today(self, user_id: str, today_date: str) -> bool:
        """检查用户今天是否已签到。"""
        query = """
        SELECT COUNT(*) as count
        FROM checkins
        WHERE user_id = %s AND checkin_date = %s
        """
        result = await self.fetch_one(query, (user_id, today_date))
        return result['count'] > 0 if result else False

    async def get_today_checkin_count(self, today_date: str) -> int:
        """获取今日签到总数。"""
        query = """
        SELECT COUNT(*) as count
        FROM checkins
        WHERE checkin_date = %s
        """
        result = await self.fetch_one(query, (today_date,))
        return result['count'] if result else 0

    async def get_top_today_checkins(self, today_date: str, limit: int = 3) -> List[dict]:
        """获取今日前几名签到记录（最早签到的用户）。"""
        query = """
        SELECT user_id, checkin_time, checkin_date
        FROM checkins
        WHERE checkin_date = %s
        ORDER BY checkin_time ASC
        LIMIT %s
        """
        return await self.fetch_all(query, (today_date, limit))

    async def get_user_checkin_by_date(self, user_id: str, checkin_date: str) -> Optional[dict]:
        """获取用户指定日期的签到记录。"""
        query = """
        SELECT user_id, checkin_time, checkin_date
        FROM checkins
        WHERE user_id = %s AND checkin_date = %s
        """
        return await self.fetch_one(query, (user_id, checkin_date))
