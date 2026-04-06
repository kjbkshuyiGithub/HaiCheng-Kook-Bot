"""
用户相关数据库操作。
"""
import logging
from typing import Optional
from .base import BaseRepository

logger = logging.getLogger('bot.database.user')


class UserRepository(BaseRepository):
    """用户操作仓库。"""

    async def ensure_user_exists(self, user_id: str) -> bool:
        """确保用户存在于数据库中，如果不存在则创建。"""
        try:
            # 检查用户是否存在
            existing = await self.fetch_one(
                "SELECT user_id FROM users WHERE user_id = %s",
                (user_id,)
            )

            if existing:
                return True

            # 创建用户
            await self.execute(
                """
                INSERT INTO users (user_id)
                VALUES (%s)
                """,
                (user_id,)
            )
            logger.info(f"已创建用户记录: {user_id}")
            return True
        except Exception as e:
            logger.error(f"确保用户 {user_id} 存在时失败: {e}")
            return False

    async def get_user(self, user_id: str) -> Optional[dict]:
        """根据用户 ID 获取用户信息。"""
        query = """
        SELECT user_id, created_at, updated_at
        FROM users
        WHERE user_id = %s
        """
        return await self.fetch_one(query, (user_id,))

    async def user_exists(self, user_id: str) -> bool:
        """检查用户是否存在。"""
        query = "SELECT COUNT(*) as count FROM users WHERE user_id = %s"
        result = await self.fetch_one(query, (user_id,))
        return result['count'] > 0 if result else False
