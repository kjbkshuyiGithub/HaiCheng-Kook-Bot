"""
JSON 数据迁移到 MySQL 的脚本。
"""
import json
import os
import logging
from datetime import datetime
from pathlib import Path

from database.connection import DatabaseConfig, DatabasePool, db_pool
from database.repositories.user_repo import UserRepository
from database.repositories.checkin_repo import CheckinRepository
from database.repositories.points_repo import PointsRepository
from database.repositories.wife_repo import WifeRepository

logger = logging.getLogger('bot.migration')


class JsonToMysqlMigrator:
    """JSON 到 MySQL 数据迁移器。"""

    def __init__(self, db_config: DatabaseConfig, data_dir: str = "data", auto_init: bool = True):
        self.db_config = db_config
        self.data_dir = data_dir
        self.pool = db_pool
        self.auto_init = auto_init

        # 初始化仓库
        self.user_repo = UserRepository()
        self.checkin_repo = CheckinRepository()
        self.points_repo = PointsRepository()
        self.wife_repo = WifeRepository()

    async def initialize_database(self) -> None:
        """初始化数据库连接和表结构。"""
        await self.pool.initialize(self.db_config)

        # 读取并执行表结构 SQL
        schema_path = Path(__file__).parent.parent / "schemas" / "init.sql"
        if schema_path.exists():
            with open(schema_path, 'r', encoding='utf-8') as f:
                schema_sql = f.read()

            # 分割 SQL 语句
            statements = [s.strip() for s in schema_sql.split(';') if s.strip()]

            conn = await self.pool.acquire()
            try:
                async with conn.cursor() as cursor:
                    for stmt in statements:
                        if stmt:
                            await cursor.execute(stmt)
                    await conn.commit()
            finally:
                await self.pool.release(conn)

            logger.info("数据库表结构初始化成功")
        else:
            logger.warning(f"未找到表结构文件: {schema_path}")

    async def migrate_checkins(self) -> dict:
        """迁移 checkin.json 到 MySQL。"""
        checkin_file = os.path.join(self.data_dir, "checkin.json")

        if not os.path.exists(checkin_file):
            logger.warning(f"签到文件不存在: {checkin_file}")
            return {"migrated": 0, "skipped": 0}

        with open(checkin_file, 'r', encoding='utf-8') as f:
            checkin_data = json.load(f)

        migrated = 0
        skipped = 0

        for user_id, checkin_time in checkin_data.items():
            try:
                checkin_date = checkin_time.split(' ')[0]

                # 确保用户存在
                await self.user_repo.ensure_user_exists(user_id)

                # 创建签到记录
                success = await self.checkin_repo.create_checkin(user_id, checkin_time, checkin_date)
                if success:
                    migrated += 1
                else:
                    skipped += 1
            except Exception as e:
                logger.error(f"迁移用户 {user_id} 的签到记录失败: {e}")
                skipped += 1

        logger.info(f"签到记录迁移完成: {migrated} 条已迁移, {skipped} 条已跳过")
        return {"migrated": migrated, "skipped": skipped}

    async def migrate_points(self) -> dict:
        """迁移 points.json 到 MySQL。"""
        points_file = os.path.join(self.data_dir, "points.json")

        if not os.path.exists(points_file):
            logger.warning(f"积分文件不存在: {points_file}")
            return {"migrated": 0, "skipped": 0, "history": 0}

        with open(points_file, 'r', encoding='utf-8') as f:
            points_data = json.load(f)

        migrated = 0
        skipped = 0
        history_migrated = 0

        for user_id, user_info in points_data.items():
            try:
                # 确保用户存在
                await self.user_repo.ensure_user_exists(user_id)

                # 获取积分数据
                total_points = user_info.get('points', 0)
                consecutive_days = user_info.get('consecutive_days', 0)
                last_sign_month = user_info.get('last_sign_month')
                history = user_info.get('history', [])

                # 创建或更新积分记录
                existing = await self.points_repo.get_user_points(user_id)
                if existing:
                    await self.points_repo.update_user_points(
                        user_id, total_points, consecutive_days, last_sign_month
                    )
                else:
                    await self.points_repo.create_user_points(user_id)
                    await self.points_repo.update_user_points(
                        user_id, total_points, consecutive_days, last_sign_month
                    )

                migrated += 1

                # 迁移历史记录
                for record in history:
                    points_change = record.get('points', 0)
                    reason = record.get('reason', '未知')
                    time_str = record.get('time', '')

                    if time_str:
                        try:
                            await self.points_repo.add_points_history(
                                user_id, points_change, reason, time_str
                            )
                            history_migrated += 1
                        except ValueError:
                            logger.warning(f"历史记录中的时间格式无效: {time_str}")
            except Exception as e:
                logger.error(f"迁移用户 {user_id} 的积分记录失败: {e}")
                skipped += 1

        logger.info(f"积分记录迁移完成: {migrated} 条已迁移, {skipped} 条已跳过, {history_migrated} 条历史记录")
        return {"migrated": migrated, "skipped": skipped, "history": history_migrated}

    async def migrate_wife(self) -> dict:
        """迁移 wife.json 到 MySQL。"""
        wife_file = os.path.join(self.data_dir, "wife.json")

        if not os.path.exists(wife_file):
            logger.warning(f"今日老婆文件不存在: {wife_file}")
            return {"migrated": 0, "skipped": 0}

        with open(wife_file, 'r', encoding='utf-8') as f:
            wife_data = json.load(f)

        migrated = 0
        skipped = 0

        for user_id, wife_info in wife_data.items():
            try:
                # 确保用户存在
                await self.user_repo.ensure_user_exists(user_id)

                # 获取今日老婆数据
                assign_date_str = wife_info.get('date', '')
                image_url = wife_info.get('url', '')
                tags = wife_info.get('tags', 0)

                if assign_date_str and image_url:
                    success = await self.wife_repo.create_wife_assignment(
                        user_id, assign_date_str, image_url, tags
                    )
                    if success:
                        migrated += 1
                    else:
                        skipped += 1
                else:
                    skipped += 1
            except Exception as e:
                logger.error(f"迁移用户 {user_id} 的今日老婆记录失败: {e}")
                skipped += 1

        logger.info(f"今日老婆记录迁移完成: {migrated} 条已迁移, {skipped} 条已跳过")
        return {"migrated": migrated, "skipped": skipped}

    async def migrate_all(self) -> dict:
        """执行完整迁移。"""
        logger.info("开始从 JSON 到 MySQL 的完整数据迁移...")

        results = {
            "checkins": {},
            "points": {},
            "wife": {}
        }

        try:
            # 根据配置决定是否初始化数据库表结构
            if self.auto_init:
                await self.initialize_database()
            else:
                logger.info("数据库表结构初始化已跳过（配置已禁用）")

            # 迁移签到记录
            results["checkins"] = await self.migrate_checkins()

            # 迁移积分记录
            results["points"] = await self.migrate_points()

            # 迁移今日老婆记录
            results["wife"] = await self.migrate_wife()

            logger.info("完整数据迁移成功完成")
            logger.info(f"迁移结果: {results}")

        except Exception as e:
            logger.error(f"数据迁移失败: {e}", exc_info=True)
            raise
        # 不关闭连接池，由主程序管理

        return results


async def run_migration(db_config: DatabaseConfig) -> dict:
    """执行迁移。"""
    migrator = JsonToMysqlMigrator(db_config)
    results = await migrator.migrate_all()
    return results


if __name__ == '__main__':
    import asyncio

    # 示例用法 - 替换为实际配置
    config = DatabaseConfig(
        host="localhost",
        port=3306,
        user="bot_user",
        password="password",
        database="kook_bot_db"
    )

    asyncio.run(run_migration(config))
