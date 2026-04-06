"""
基础仓库类，包含通用数据库操作。
"""
import logging
import aiomysql
from typing import Optional, Any, List, Dict
from contextlib import asynccontextmanager
from database.connection import db_pool

logger = logging.getLogger('bot.database')


class BaseRepository:
    """基础仓库类，包含通用数据库操作。"""

    def __init__(self):
        self._pool = db_pool

    @asynccontextmanager
    async def _get_connection(self):
        """获取和释放连接的上下文管理器。"""
        conn = None
        try:
            conn = await self._pool.acquire()
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                yield cursor
                await conn.commit()
        except Exception as e:
            if conn:
                await conn.rollback()
            logger.error(f"数据库操作失败: {e}", exc_info=True)
            raise
        finally:
            if conn:
                await self._pool.release(conn)

    async def execute(self, query: str, params: tuple = ()) -> int:
        """执行查询并返回影响的行数。"""
        async with self._get_connection() as cursor:
            result = await cursor.execute(query, params)
            return result

    async def fetch_one(self, query: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        """获取单行数据。"""
        async with self._get_connection() as cursor:
            await cursor.execute(query, params)
            return await cursor.fetchone()

    async def fetch_all(self, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
        """获取所有行数据。"""
        async with self._get_connection() as cursor:
            await cursor.execute(query, params)
            return await cursor.fetchall()

    async def fetch_value(self, query: str, params: tuple = ()) -> Optional[Any]:
        """从第一列获取单个值。"""
        async with self._get_connection() as cursor:
            await cursor.execute(query, params)
            row = await cursor.fetchone()
            return list(row.values())[0] if row else None
