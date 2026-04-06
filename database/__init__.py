"""
KOOK 机器人数据库模块。

提供数据库连接池和仓库模式的数据访问操作。
"""

from database.connection import DatabaseConfig, DatabasePool, db_pool

__all__ = ['DatabaseConfig', 'DatabasePool', 'db_pool']
