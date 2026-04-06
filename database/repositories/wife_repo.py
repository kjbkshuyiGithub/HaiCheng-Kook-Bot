"""
今日老婆分配相关数据库操作。
"""
import logging
from typing import Optional
from .base import BaseRepository

logger = logging.getLogger('bot.database.wife')


class WifeRepository(BaseRepository):
    """今日老婆操作仓库。"""

    async def get_today_wife(self, user_id: str, assign_date: str) -> Optional[dict]:
        """获取用户指定日期的今日老婆分配记录。"""
        query = """
        SELECT user_id, assign_date, image_url, tags
        FROM daily_wife
        WHERE user_id = %s AND assign_date = %s
        """
        return await self.fetch_one(query, (user_id, assign_date))

    async def create_wife_assignment(
        self,
        user_id: str,
        assign_date: str,
        image_url: str,
        tags: int
    ) -> bool:
        """创建今日老婆分配记录。"""
        try:
            await self.execute(
                """
                INSERT INTO daily_wife (user_id, assign_date, image_url, tags)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE image_url = VALUES(image_url), tags = VALUES(tags)
                """,
                (user_id, assign_date, image_url, tags)
            )
            logger.info(f"已为用户 {user_id} 创建今日老婆分配记录，日期: {assign_date}")
            return True
        except Exception as e:
            logger.error(f"为用户 {user_id} 创建今日老婆分配记录失败: {e}")
            return False

    async def has_wife_today(self, user_id: str, assign_date: str) -> bool:
        """检查用户今天是否已分配今日老婆。"""
        query = """
        SELECT COUNT(*) as count
        FROM daily_wife
        WHERE user_id = %s AND assign_date = %s
        """
        result = await self.fetch_one(query, (user_id, assign_date))
        return result['count'] > 0 if result else False
