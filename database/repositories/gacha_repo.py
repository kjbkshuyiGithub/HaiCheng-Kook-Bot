"""
抽卡相关数据库操作。
"""
import logging
import aiomysql
from typing import Optional, List, Dict, Any
from datetime import datetime
from .base import BaseRepository

logger = logging.getLogger('bot.database.gacha')


class GachaRepository(BaseRepository):
    """抽卡操作仓库。"""

    # ==================== POOL MANAGEMENT ====================

    async def get_active_pool(self) -> Optional[Dict[str, Any]]:
        """获取当前活跃的卡池。"""
        query = """
        SELECT id, name, description, start_time, end_time
        FROM gacha_pools
        WHERE is_active = 1
        ORDER BY updated_at DESC
        LIMIT 1
        """
        return await self.fetch_one(query)

    async def get_pool_by_id(self, pool_id: int) -> Optional[Dict[str, Any]]:
        """根据ID获取卡池信息。"""
        query = """
        SELECT id, name, description, start_time, end_time, is_active
        FROM gacha_pools
        WHERE id = %s
        """
        return await self.fetch_one(query, (pool_id,))

    async def set_active_pool(self, pool_id: int) -> bool:
        """设置指定卡池为活跃状态（其他卡池设为非活跃）。"""
        try:
            # 先将所有卡池设为非活跃
            await self.execute(
                "UPDATE gacha_pools SET is_active = 0"
            )
            # 设置指定卡池为活跃
            await self.execute(
                "UPDATE gacha_pools SET is_active = 1 WHERE id = %s",
                (pool_id,)
            )
            logger.info(f"已设置卡池 {pool_id} 为活跃状态")
            return True
        except Exception as e:
            logger.error(f"设置活跃卡池失败: {e}")
            return False

    # ==================== CHARACTER & WEAPON RETRIEVAL ====================

    async def get_4star_characters(self, pool_id: int = None) -> List[Dict[str, Any]]:
        """获取所有4星角色（4星角色属于常驻池，不属于特定卡池）。"""
        query = """
        SELECT id, name, element, weapon_type, image_url, icon_url, is_up
        FROM gacha_characters
        WHERE star_rating = 4
        """
        return await self.fetch_all(query)

    async def get_5star_characters(self, pool_id: int) -> List[Dict[str, Any]]:
        """获取卡池中的5星角色。"""
        query = """
        SELECT c.id, c.name, c.element, c.weapon_type, c.image_url, c.icon_url,
               pc.is_up
        FROM gacha_characters c
        INNER JOIN gacha_pool_characters pc ON c.id = pc.character_id
        WHERE pc.pool_id = %s AND c.star_rating = 5
        """
        return await self.fetch_all(query, (pool_id,))

    async def get_all_characters(self, star_rating: Optional[int] = None) -> List[Dict[str, Any]]:
        """获取所有角色（可按星级筛选）。"""
        if star_rating:
            query = """
            SELECT id, name, star_rating, element, weapon_type, image_url, icon_url, is_up
            FROM gacha_characters
            WHERE star_rating = %s
            """
            return await self.fetch_all(query, (star_rating,))
        else:
            query = """
            SELECT id, name, star_rating, element, weapon_type, image_url, icon_url, is_up
            FROM gacha_characters
            """
            return await self.fetch_all(query)

    async def get_weapons_by_star(self, star_rating: int) -> List[Dict[str, Any]]:
        """获取指定星级的武器。"""
        query = """
        SELECT id, name, star_rating, weapon_type, image_url, icon_url
        FROM gacha_weapons
        WHERE star_rating = %s
        """
        return await self.fetch_all(query, (star_rating,))

    async def get_all_weapons(self) -> List[Dict[str, Any]]:
        """获取所有武器。"""
        query = """
        SELECT id, name, star_rating, weapon_type, image_url, icon_url
        FROM gacha_weapons
        """
        return await self.fetch_all(query)

    async def get_5star_up_characters(self, pool_id: int) -> List[Dict[str, Any]]:
        """获取卡池中的UP角色（5星）。"""
        query = """
        SELECT c.id, c.name, c.element, c.weapon_type, c.image_url, c.icon_url
        FROM gacha_characters c
        INNER JOIN gacha_pool_characters pc ON c.id = pc.character_id
        WHERE pc.pool_id = %s AND c.star_rating = 5 AND pc.is_up = 1
        """
        return await self.fetch_all(query, (pool_id,))

    async def get_5star_nonup_characters(self, pool_id: int) -> List[Dict[str, Any]]:
        """获取卡池中的非UP角色（5星）。"""
        query = """
        SELECT c.id, c.name, c.element, c.weapon_type, c.image_url, c.icon_url
        FROM gacha_characters c
        INNER JOIN gacha_pool_characters pc ON c.id = pc.character_id
        WHERE pc.pool_id = %s AND c.star_rating = 5 AND pc.is_up = 0
        """
        return await self.fetch_all(query, (pool_id,))

    # ==================== PITY COUNTERS ====================

    async def get_user_pity(self, user_id: str, pool_id: int) -> Optional[Dict[str, Any]]:
        """获取用户在指定卡池的保底计数。"""
        query = """
        SELECT pity_4star, pity_5star, guarantee_5star
        FROM user_gacha_pity
        WHERE user_id = %s AND pool_id = %s
        """
        return await self.fetch_one(query, (user_id, pool_id))

    async def ensure_user_pity(self, user_id: str, pool_id: int) -> Dict[str, Any]:
        """确保用户有保底记录，如果没有则创建。"""
        existing = await self.get_user_pity(user_id, pool_id)
        if existing:
            return existing

        await self.execute(
            """
            INSERT INTO user_gacha_pity (user_id, pool_id, pity_4star, pity_5star, guarantee_5star)
            VALUES (%s, %s, 0, 0, 0)
            """,
            (user_id, pool_id)
        )
        logger.info(f"为用户 {user_id} 创建了卡池 {pool_id} 的保底记录")
        return {'pity_4star': 0, 'pity_5star': 0, 'guarantee_5star': 0}

    async def update_user_pity(
        self,
        user_id: str,
        pool_id: int,
        pity_4star: int,
        pity_5star: int,
        guarantee_5star: int
    ) -> bool:
        """更新用户的保底计数。"""
        try:
            await self.execute(
                """
                UPDATE user_gacha_pity
                SET pity_4star = %s, pity_5star = %s, guarantee_5star = %s
                WHERE user_id = %s AND pool_id = %s
                """,
                (pity_4star, pity_5star, guarantee_5star, user_id, pool_id)
            )
            return True
        except Exception as e:
            logger.error(f"更新用户 {user_id} 保底计数失败: {e}")
            return False

    # ==================== GACHA RECORDS ====================

    async def create_gacha_record(
        self,
        user_id: str,
        pool_id: int,
        pull_count: int,
        cost_points: int
    ) -> Optional[int]:
        """创建抽卡记录，返回记录ID。"""
        pull_time = datetime.now()
        # 在同一个连接上下文中执行INSERT和LAST_INSERT_ID
        conn = None
        try:
            conn = await self._pool.acquire()
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                # 执行插入
                await cursor.execute(
                    """
                    INSERT INTO user_gacha_records (user_id, pool_id, pull_count, cost_points, pull_time)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (user_id, pool_id, pull_count, cost_points, pull_time)
                )
                # 在同一连接中获取插入的ID
                await cursor.execute("SELECT LAST_INSERT_ID() as id")
                record = await cursor.fetchone()
                record_id = record['id'] if record else None
            await conn.commit()
            return record_id
        except Exception as e:
            if conn:
                await conn.rollback()
            logger.error(f"创建抽卡记录失败: {e}")
            raise
        finally:
            if conn:
                await self._pool.release(conn)

    async def create_gacha_result(
        self,
        record_id: int,
        pull_position: int,
        item_type: str,
        item_id: int,
        item_name: str,
        star_rating: int,
        is_up: int = 0
    ) -> bool:
        """创建单次抽卡结果记录。"""
        try:
            await self.execute(
                """
                INSERT INTO user_gacha_results
                (record_id, pull_position, item_type, item_id, item_name, star_rating, is_up)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (record_id, pull_position, item_type, item_id, item_name, star_rating, is_up)
            )
            return True
        except Exception as e:
            logger.error(f"创建抽卡结果失败: {e}")
            return False

    # ==================== INVENTORY ====================

    async def get_user_inventory(self, user_id: str) -> List[Dict[str, Any]]:
        """获取用户的所有物品。"""
        query = """
        SELECT item_type, item_id, item_name, star_rating, count, obtained_at
        FROM user_inventory
        WHERE user_id = %s
        ORDER BY star_rating DESC, item_type, item_name
        """
        return await self.fetch_all(query, (user_id,))

    async def add_to_inventory(
        self,
        user_id: str,
        item_type: str,
        item_id: int,
        item_name: str,
        star_rating: int
    ) -> bool:
        """添加物品到用户背包（数量+1）。"""
        try:
            # 检查是否已存在
            existing = await self.fetch_one(
                """
                SELECT count FROM user_inventory
                WHERE user_id = %s AND item_type = %s AND item_id = %s
                """,
                (user_id, item_type, item_id)
            )

            if existing:
                # 更新数量
                await self.execute(
                    """
                    UPDATE user_inventory
                    SET count = count + 1, updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s AND item_type = %s AND item_id = %s
                    """,
                    (user_id, item_type, item_id)
                )
            else:
                # 新增记录
                await self.execute(
                    """
                    INSERT INTO user_inventory
                    (user_id, item_type, item_id, item_name, star_rating, count, obtained_at)
                    VALUES (%s, %s, %s, %s, %s, 1, CURRENT_TIMESTAMP)
                    """,
                    (user_id, item_type, item_id, item_name, star_rating)
                )
            return True
        except Exception as e:
            logger.error(f"添加物品到背包失败: {e}")
            return False

    # ==================== STATISTICS ====================

    async def get_user_gacha_stats(self, user_id: str, pool_id: int) -> Dict[str, Any]:
        """获取用户的抽卡统计。"""
        # 总抽卡次数
        total_pulls = await self.fetch_value(
            """
            SELECT SUM(pull_count) FROM user_gacha_records
            WHERE user_id = %s AND pool_id = %s
            """,
            (user_id, pool_id)
        ) or 0

        # 5星数量
        five_star_count = await self.fetch_value(
            """
            SELECT COUNT(*) FROM user_gacha_results r
            INNER JOIN user_gacha_records rec ON r.record_id = rec.id
            WHERE rec.user_id = %s AND rec.pool_id = %s AND r.star_rating = 5
            """,
            (user_id, pool_id)
        ) or 0

        # 4星数量
        four_star_count = await self.fetch_value(
            """
            SELECT COUNT(*) FROM user_gacha_results r
            INNER JOIN user_gacha_records rec ON r.record_id = rec.id
            WHERE rec.user_id = %s AND rec.pool_id = %s AND r.star_rating = 4
            """,
            (user_id, pool_id)
        ) or 0

        # UP角色数量
        up_count = await self.fetch_value(
            """
            SELECT COUNT(*) FROM user_gacha_results r
            INNER JOIN user_gacha_records rec ON r.record_id = rec.id
            WHERE rec.user_id = %s AND rec.pool_id = %s AND r.is_up = 1
            """,
            (user_id, pool_id)
        ) or 0

        return {
            'total_pulls': total_pulls,
            'five_star_count': five_star_count,
            'four_star_count': four_star_count,
            'up_count': up_count,
            'average_5star_pulls': total_pulls / five_star_count if five_star_count > 0 else 0
        }

    async def get_recent_pulls(self, user_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """获取用户最近的抽卡记录。"""
        query = """
        SELECT r.item_type, r.item_name, r.star_rating, r.is_up,
               rec.pull_time
        FROM user_gacha_results r
        INNER JOIN user_gacha_records rec ON r.record_id = rec.id
        WHERE rec.user_id = %s
        ORDER BY r.created_at DESC
        LIMIT %s
        """
        return await self.fetch_all(query, (user_id, limit))
