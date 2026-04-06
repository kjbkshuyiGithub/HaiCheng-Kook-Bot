"""
Gacha data import script for Genshin-like characters and weapons.
原神角色和武器数据导入脚本

使用方法:
1. 准备数据JSON文件 (见 gacha_data.json 示例格式)
2. 运行此脚本: python scripts/import_gacha_data.py
"""
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Dict, List, Any

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from database.connection import DatabaseConfig, DatabasePool
from database.repositories.gacha_repo import GachaRepository


# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('gacha_import')


class GachaDataImporter:
    """抽卡数据导入器"""

    def __init__(self, db_config: DatabaseConfig):
        self.db_config = db_config
        self.pool = DatabasePool()
        self.repo = None

    async def initialize(self) -> bool:
        """初始化数据库连接"""
        try:
            await self.pool.initialize(self.db_config)
            self.repo = GachaRepository()
            logger.info("数据库连接成功")
            return True
        except Exception as e:
            logger.error(f"数据库连接失败: {e}")
            return False

    async def close(self):
        """关闭数据库连接"""
        if self.pool.is_initialized:
            await self.pool.close()
            logger.info("数据库连接已关闭")

    async def import_characters(self, characters: List[Dict[str, Any]]) -> int:
        """导入角色数据"""
        if not self.repo:
            raise RuntimeError("数据库未初始化")

        imported = 0
        skipped = 0

        for char in characters:
            try:
                # 检查是否已存在
                existing = await self.repo.fetch_one(
                    "SELECT id FROM gacha_characters WHERE name = %s",
                    (char['name'],)
                )

                if existing:
                    logger.info(f"角色 {char['name']} 已存在，跳过")
                    skipped += 1
                    continue

                # 插入角色
                await self.repo.execute(
                    """
                    INSERT INTO gacha_characters
                    (name, star_rating, element, weapon_type, image_url, icon_url, is_up)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        char['name'],
                        char['star_rating'],
                        char.get('element'),
                        char.get('weapon_type'),
                        char.get('image_url'),
                        char.get('icon_url'),
                        char.get('is_up', 0)
                    )
                )
                logger.info(f"已导入角色: {char['name']} ({char['star_rating']}星)")
                imported += 1

            except Exception as e:
                logger.error(f"导入角色 {char.get('name', 'unknown')} 失败: {e}")

        logger.info(f"角色导入完成: {imported} 个成功, {skipped} 个跳过")
        return imported

    async def import_weapons(self, weapons: List[Dict[str, Any]]) -> int:
        """导入武器数据"""
        if not self.repo:
            raise RuntimeError("数据库未初始化")

        imported = 0
        skipped = 0

        for weapon in weapons:
            try:
                # 检查是否已存在
                existing = await self.repo.fetch_one(
                    "SELECT id FROM gacha_weapons WHERE name = %s",
                    (weapon['name'],)
                )

                if existing:
                    logger.info(f"武器 {weapon['name']} 已存在，跳过")
                    skipped += 1
                    continue

                # 插入武器
                await self.repo.execute(
                    """
                    INSERT INTO gacha_weapons
                    (name, star_rating, weapon_type, image_url, icon_url)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        weapon['name'],
                        weapon['star_rating'],
                        weapon['weapon_type'],
                        weapon.get('image_url'),
                        weapon.get('icon_url')
                    )
                )
                logger.info(f"已导入武器: {weapon['name']} ({weapon['star_rating']}星)")
                imported += 1

            except Exception as e:
                logger.error(f"导入武器 {weapon.get('name', 'unknown')} 失败: {e}")

        logger.info(f"武器导入完成: {imported} 个成功, {skipped} 个跳过")
        return imported

    async def import_pool(self, pool_data: Dict[str, Any]) -> int:
        """导入卡池数据"""
        if not self.repo:
            raise RuntimeError("数据库未初始化")

        try:
            # 检查卡池是否已存在
            existing = await self.repo.fetch_one(
                "SELECT id FROM gacha_pools WHERE name = %s",
                (pool_data['name'],)
            )

            if existing:
                pool_id = existing['id']
                logger.info(f"卡池 {pool_data['name']} 已存在，ID: {pool_id}")
            else:
                # 插入卡池 - 使用同一连接获取ID
                async with self.repo._get_connection() as cursor:
                    await cursor.execute(
                        """
                        INSERT INTO gacha_pools
                        (name, description, start_time, end_time, is_active)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (
                            pool_data['name'],
                            pool_data.get('description', ''),
                            pool_data.get('start_time'),
                            pool_data.get('end_time'),
                            pool_data.get('is_active', 0)
                        )
                    )
                    # 获取新插入的ID（同一连接）
                    await cursor.execute("SELECT LAST_INSERT_ID() as id")
                    result = await cursor.fetchone()
                    pool_id = result['id']
                logger.info(f"已创建卡池: {pool_data['name']}, ID: {pool_id}")

            # 添加卡池角色 - 需要先根据名称获取ID
            up_character_names = pool_data.get('up_characters', [])
            all_character_names = pool_data.get('characters', [])
            up_weapon_names = pool_data.get('up_weapons', [])
            all_weapon_names = pool_data.get('weapons', [])

            # 根据名称获取ID
            up_character_ids = []
            for name in up_character_names:
                result = await self.repo.fetch_one(
                    "SELECT id FROM gacha_characters WHERE name = %s",
                    (name,)
                )
                if result:
                    up_character_ids.append(result['id'])
                else:
                    logger.warning(f"未找到角色: {name}")

            all_character_ids = []
            for name in all_character_names:
                result = await self.repo.fetch_one(
                    "SELECT id FROM gacha_characters WHERE name = %s",
                    (name,)
                )
                if result:
                    all_character_ids.append(result['id'])
                else:
                    logger.warning(f"未找到角色: {name}")

            # 根据名称获取ID
            up_weapon_ids = []
            for name in up_weapon_names:
                result = await self.repo.fetch_one(
                    "SELECT id FROM gacha_weapons WHERE name = %s",
                    (name,)
                )
                if result:
                    up_weapon_ids.append(result['id'])
                else:
                    logger.warning(f"未找到武器: {name}")

            all_weapon_ids = []
            for name in all_weapon_names:
                result = await self.repo.fetch_one(
                    "SELECT id FROM gacha_weapons WHERE name = %s",
                    (name,)
                )
                if result:
                    all_weapon_ids.append(result['id'])
                else:
                    logger.warning(f"未找到武器: {name}")

            # 导入UP角色
            for char_id in up_character_ids:
                try:
                    await self.repo.execute(
                        """
                        INSERT INTO gacha_pool_characters (pool_id, character_id, is_up)
                        VALUES (%s, %s, 1)
                        ON DUPLICATE KEY UPDATE is_up = 1
                        """,
                        (pool_id, char_id)
                    )
                    logger.info(f"已添加UP角色 ID {char_id} 到卡池 {pool_id}")
                except Exception as e:
                    logger.error(f"添加UP角色 {char_id} 失败: {e}")

            # 导入非UP角色
            for char_id in all_character_ids:
                if char_id not in up_character_ids:
                    try:
                        await self.repo.execute(
                            """
                            INSERT INTO gacha_pool_characters (pool_id, character_id, is_up)
                            VALUES (%s, %s, 0)
                            ON DUPLICATE KEY UPDATE is_up = 0
                            """,
                            (pool_id, char_id)
                        )
                        logger.info(f"已添加角色 ID {char_id} 到卡池 {pool_id}")
                    except Exception as e:
                        logger.error(f"添加角色 {char_id} 失败: {e}")

            # 导入UP武器
            for weapon_id in up_weapon_ids:
                try:
                    await self.repo.execute(
                        """
                        INSERT INTO gacha_pool_weapons (pool_id, weapon_id, is_up)
                        VALUES (%s, %s, 1)
                        ON DUPLICATE KEY UPDATE is_up = 1
                        """,
                        (pool_id, weapon_id)
                    )
                    logger.info(f"已添加UP武器 ID {weapon_id} 到卡池 {pool_id}")
                except Exception as e:
                    logger.error(f"添加UP武器 {weapon_id} 失败: {e}")

            # 导入非UP武器
            for weapon_id in all_weapon_ids:
                if weapon_id not in up_weapon_ids:
                    try:
                        await self.repo.execute(
                            """
                            INSERT INTO gacha_pool_weapons (pool_id, weapon_id, is_up)
                            VALUES (%s, %s, 0)
                            ON DUPLICATE KEY UPDATE is_up = 0
                            """,
                            (pool_id, weapon_id)
                        )
                        logger.info(f"已添加武器 ID {weapon_id} 到卡池 {pool_id}")
                    except Exception as e:
                        logger.error(f"添加武器 {weapon_id} 失败: {e}")

            # 如果是活跃卡池，设置为活跃
            if pool_data.get('is_active', 0):
                await self.repo.set_active_pool(pool_id)
                logger.info(f"已设置卡池 {pool_id} 为活跃状态")

            return pool_id

        except Exception as e:
            logger.error(f"导入卡池数据失败: {e}")
            raise

    async def import_from_json(self, json_file: str) -> Dict[str, Any]:
        """从JSON文件导入所有数据"""
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            results = {
                'characters': 0,
                'weapons': 0,
                'pools': 0
            }

            # 导入角色
            if 'characters' in data:
                results['characters'] = await self.import_characters(data['characters'])

            # 导入武器
            if 'weapons' in data:
                results['weapons'] = await self.import_weapons(data['weapons'])

            # 导入卡池
            if 'pools' in data:
                results['pools'] = len(data['pools'])
                for pool in data['pools']:
                    await self.import_pool(pool)

            logger.info(f"数据导入完成: {results}")
            return results

        except Exception as e:
            logger.error(f"从JSON文件导入数据失败: {e}")
            raise

    async def get_character_id_by_name(self, name: str) -> int:
        """根据角色名称获取ID"""
        result = await self.repo.fetch_one(
            "SELECT id FROM gacha_characters WHERE name = %s",
            (name,)
        )
        return result['id'] if result else None

    async def get_weapon_id_by_name(self, name: str) -> int:
        """根据武器名称获取ID"""
        result = await self.repo.fetch_one(
            "SELECT id FROM gacha_weapons WHERE name = %s",
            (name,)
        )
        return result['id'] if result else None


# ========== 示例数据格式 ==========
EXAMPLE_DATA = {
    "characters": [
        {
            "name": "角色名称",
            "star_rating": 5,
            "element": "Fire",  # Fire, Water, Wind, Electric, Grass, Ice, Rock
            "weapon_type": "Sword",  # Sword, Claymore, Polearm, Bow, Catalyst
            "image_url": "https://example.com/image.png",
            "icon_url": "https://example.com/icon.png",
            "is_up": 0
        }
    ],
    "weapons": [
        {
            "name": "武器名称",
            "star_rating": 4,
            "weapon_type": "Sword",  # Sword, Claymore, Polearm, Bow, Catalyst
            "image_url": "https://example.com/image.png",
            "icon_url": "https://example.com/icon.png"
        }
    ],
    "pools": [
        {
            "name": "卡池名称",
            "description": "卡池描述",
            "start_time": "2024-01-01 00:00:00",
            "end_time": "2024-01-31 23:59:59",
            "is_active": 1,
            "up_characters": ["UP角色名称"],  # UP角色名称列表
            "characters": ["角色名称1", "角色名称2"],  # 所有角色名称列表
            "up_weapons": ["UP武器名称"],  # UP武器名称列表
            "weapons": ["武器名称1", "武器名称2"]  # 所有武器名称列表
        }
    ]
}


async def main():
    """主函数"""
    print("=" * 60)
    print("抽卡数据导入工具")
    print("=" * 60)

    # 检查命令行参数
    if len(sys.argv) < 6:
        print("使用方法: python import_gacha_data.py <host> <port> <user> <password> <database> [json_file]")
        print("")
        print("示例: python import_gacha_data.py localhost 3306 bot_user password kook_bot_db gacha_data.json")
        print("")
        print("如果没有提供json_file，将生成示例数据文件")
        sys.exit(1)

    host = sys.argv[1]
    port = int(sys.argv[2])
    user = sys.argv[3]
    password = sys.argv[4]
    database = sys.argv[5]
    json_file = sys.argv[6] if len(sys.argv) > 6 else None

    # 如果没有提供JSON文件，生成示例文件
    if not json_file:
        json_file = "gacha_data.json"
        print(f"未提供数据文件，生成示例数据文件: {json_file}")
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(EXAMPLE_DATA, f, ensure_ascii=False, indent=2)
        print(f"请编辑 {json_file} 文件后重新运行导入")
        print(f"编辑完成后运行: python import_gacha_data.py {host} {port} {user} {password} {database} {json_file}")
        return

    # 检查JSON文件是否存在
    if not Path(json_file).exists():
        print(f"错误: 文件 {json_file} 不存在")
        sys.exit(1)

    # 创建数据库配置
    db_config = DatabaseConfig(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database
    )

    # 创建导入器
    importer = GachaDataImporter(db_config)

    try:
        # 初始化
        await importer.initialize()

        # 导入数据
        print(f"\n开始从 {json_file} 导入数据...")
        results = await importer.import_from_json(json_file)

        print("\n" + "=" * 60)
        print("导入完成!")
        print(f"  角色: {results['characters']} 个")
        print(f"  武器: {results['weapons']} 个")
        print(f"  卡池: {results['pools']} 个")
        print("=" * 60)

    except Exception as e:
        logger.error(f"导入过程发生错误: {e}", exc_info=True)
        sys.exit(1)
    finally:
        await importer.close()


if __name__ == '__main__':
    asyncio.run(main())
