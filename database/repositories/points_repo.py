"""
积分相关数据库操作。
"""
import logging
from typing import List, Optional
from .base import BaseRepository

logger = logging.getLogger('bot.database.points')


class PointsRepository(BaseRepository):
    """积分操作仓库。"""

    async def get_user_points(self, user_id: str) -> Optional[dict]:
        """获取用户积分记录。"""
        query = """
        SELECT user_id, total_points, consecutive_days, last_sign_month
        FROM points
        WHERE user_id = %s
        """
        return await self.fetch_one(query, (user_id,))

    async def create_user_points(self, user_id: str) -> bool:
        """为用户创建积分记录。"""
        try:
            await self.execute(
                """
                INSERT INTO points (user_id, total_points, consecutive_days, last_sign_month)
                VALUES (%s, 0, 0, NULL)
                """,
                (user_id,)
            )
            logger.info(f"已为用户 {user_id} 创建积分记录")
            return True
        except Exception as e:
            logger.error(f"为用户 {user_id} 创建积分记录失败: {e}")
            return False

    async def update_user_points(
        self,
        user_id: str,
        total_points: int,
        consecutive_days: int,
        last_sign_month: Optional[str] = None
    ) -> bool:
        """更新用户积分记录。"""
        try:
            query = """
            UPDATE points
            SET total_points = %s, consecutive_days = %s, last_sign_month = %s
            WHERE user_id = %s
            """
            await self.execute(query, (total_points, consecutive_days, last_sign_month, user_id))
            logger.info(f"已更新用户 {user_id} 积分: {total_points} 分，连续签到: {consecutive_days} 天")
            return True
        except Exception as e:
            logger.error(f"更新用户 {user_id} 积分失败: {e}")
            return False

    async def add_points_history(
        self,
        user_id: str,
        points_change: int,
        reason: str,
        change_time: str
    ) -> bool:
        """添加积分历史记录。"""
        try:
            await self.execute(
                """
                INSERT INTO point_history (user_id, points_change, reason, change_time)
                VALUES (%s, %s, %s, %s)
                """,
                (user_id, points_change, reason, change_time)
            )
            return True
        except Exception as e:
            logger.error(f"为用户 {user_id} 添加积分历史记录失败: {e}")
            return False

    async def get_point_history(self, user_id: str, limit: int = 10) -> List[dict]:
        """获取用户积分历史记录。"""
        query = """
        SELECT points_change, reason, change_time, created_at
        FROM point_history
        WHERE user_id = %s
        ORDER BY change_time DESC
        LIMIT %s
        """
        return await self.fetch_all(query, (user_id, limit))

    async def get_leaderboard(self, limit: int = 10) -> List[dict]:
        """获取积分排行榜。"""
        query = """
        SELECT user_id, total_points, consecutive_days
        FROM points
        ORDER BY total_points DESC
        LIMIT %s
        """
        return await self.fetch_all(query, (limit,))

    async def ensure_user_points(self, user_id: str) -> dict:
        """确保用户有积分记录，如果没有则创建。"""
        points = await self.get_user_points(user_id)
        if not points:
            await self.create_user_points(user_id)
            points = {
                'user_id': user_id,
                'total_points': 0,
                'consecutive_days': 0,
                'last_sign_month': None
            }
        return points

    async def update_total_points(self, user_id: str, total_points: int) -> bool:
        """仅更新用户的总积分。"""
        try:
            await self.execute(
                "UPDATE points SET total_points = %s WHERE user_id = %s",
                (total_points, user_id)
            )
            return True
        except Exception as e:
            logger.error(f"更新用户 {user_id} 总积分失败: {e}")
            return False
