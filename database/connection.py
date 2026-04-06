"""
数据库连接池管理模块（基于 aiomysql）。
"""
import logging
import warnings
import aiomysql
from typing import Optional
from dataclasses import dataclass

# 抑制 aiomysql 的警告
warnings.filterwarnings('ignore', category=Warning, module='aiomysql')

logger = logging.getLogger('bot.database')


@dataclass
class DatabaseConfig:
    """数据库连接配置。"""
    host: str
    port: int
    user: str
    password: str
    database: str
    minsize: int = 5
    maxsize: int = 10
    charset: str = 'utf8mb4'
    autocommit: bool = False


class DatabasePool:
    """数据库连接池单例。"""

    _instance: Optional['DatabasePool'] = None
    _pool: Optional[aiomysql.Pool] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    async def initialize(self, config: DatabaseConfig) -> None:
        """初始化连接池。"""
        if self._pool is not None:
            logger.warning("数据库连接池已初始化")
            return

        try:
            self._pool = await aiomysql.create_pool(
                host=config.host,
                port=config.port,
                user=config.user,
                password=config.password,
                db=config.database,
                minsize=config.minsize,
                maxsize=config.maxsize,
                charset=config.charset,
                autocommit=config.autocommit,
                echo=False
            )
            logger.info(f"数据库连接池已创建: {config.host}:{config.port}/{config.database}")
        except Exception as e:
            logger.error(f"创建数据库连接池失败: {e}", exc_info=True)
            raise

    async def acquire(self) -> aiomysql.Connection:
        """从连接池获取连接。"""
        if self._pool is None:
            raise RuntimeError("数据库连接池未初始化")
        return await self._pool.acquire()

    async def release(self, conn: aiomysql.Connection) -> None:
        """将连接释放回连接池。"""
        if self._pool is not None:
            self._pool.release(conn)

    async def close(self) -> None:
        """关闭连接池中的所有连接。"""
        if self._pool is not None:
            self._pool.close()
            await self._pool.wait_closed()
            self._pool = None
            logger.info("数据库连接池已关闭")

    @property
    def is_initialized(self) -> bool:
        """检查连接池是否已初始化。"""
        return self._pool is not None


# 全局连接池实例
db_pool = DatabasePool()
