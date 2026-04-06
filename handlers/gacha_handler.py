"""
原神风格抽卡命令处理器。
"""
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

from khl import Message, MessageTypes
from khl.card import CardMessage, Card, Module, Element, Types

from database.repositories.gacha_repo import GachaRepository
from database.repositories.points_repo import PointsRepository
from handlers.gacha.gacha_probability import (
    GachaProbability, GachaPullResult, ItemType, StarRating
)

logger = logging.getLogger('bot.gacha')


# 抽卡成本
COST_SINGLE_PULL = 2   # 单抽消耗积分
COST_TEN_PULL = 20     # 十连消耗积分


class GachaHandler:
    """抽卡命令处理器"""

    def __init__(
        self,
        gacha_repo: GachaRepository,
        points_repo: PointsRepository
    ):
        self.gacha_repo = gacha_repo
        self.points_repo = points_repo

    def _create_pull_card(
        self,
        results: List[GachaPullResult],
        pull_type: str,
        cost_points: int,
        remaining_points: int,
        pity_4star: int,
        pity_5star: int,
        guarantee_5star: int
    ) -> CardMessage:
        """创建抽卡结果卡片"""
        # 构建结果文本 - 把所有抽卡物品都显示出来
        result_text = ""
        for result in results:
            star_symbol = '★' * result.star_rating.value
            if result.star_rating.value >= 4:
                # 4星和5星显示更详细信息
                up_mark = "UP " if result.is_up else ""
                result_text += f"{star_symbol} {up_mark} {result.item_name}**"
                if result.item_type == ItemType.CHARACTER:
                    result_text += f" ({result.element or ''})\n"
                else:
                    result_text += f" ({result.weapon_type or ''})\n"
            else:
                # 3星武器简化显示
                result_text += f"{star_symbol} {result.item_name}**\n"

        # 构建卡片
        card = CardMessage()

        # 根据是否有5星决定卡片颜色
        if any(r.star_rating.value >= 5 for r in results):
            color = '#FFD700'  # 金色
        elif any(r.star_rating.value == 4 for r in results):
            color = '#9932CC'  # 紫色
        else:
            color = '#808080'  # 灰色

        card.append(
            Card(
                Module.Header(f'{pull_type} 结果'),
                Module.Section(
                    Element.Text(
                        f'**消耗积分：{cost_points} 分 | 剩余积分：{remaining_points} 分**',
                        Types.Text.KMD
                    )
                ),
                Module.Divider(),
                Module.Header('抽卡结果'),
                Module.Section(
                    Element.Text(
                        result_text if result_text else '本次抽卡无稀有物品',
                        Types.Text.KMD
                    )
                ),
                Module.Divider(),
                Module.Context(
                    Element.Text(
                        f'保底: 4星 {pity_4star}/10 | 5星 {pity_5star}/90 '
                        f'{"(大保底)" if guarantee_5star >= 1 else "(小保底)"}',
                        Types.Text.KMD
                    )
                ),
                color=color
            )
        )

        return card

    def _create_inventory_card(
        self,
        inventory: List[Dict[str, Any]],
        user_points: int
    ) -> CardMessage:
        """创建用户背包卡片"""
        card = CardMessage()

        # 统计各星级数量
        star_counts = {5: {'character': 0, 'weapon': 0},
                      4: {'character': 0, 'weapon': 0},
                      3: {'character': 0, 'weapon': 0},
                      2: {'character': 0, 'weapon': 0},
                      1: {'character': 0, 'weapon': 0}}

        # 构建物品列表
        items_text = ""
        for item in inventory:
            star = item['star_rating']
            # 根据item_type选择中文字符串（使用枚举值）
            if item['item_type'] == ItemType.CHARACTER.value:
                item_type = 'character'
                item_type_text = '角色'
            elif item['item_type'] == ItemType.WEAPON.value:
                item_type = 'weapon'
                item_type_text = '武器'
            star_symbol = '★' * star
            star_counts[star][item_type] += item['count']
            # 5星和4星显示
            if star >= 4:
                items_text += f'{star_symbol} **{item["item_name"]}** ({item_type_text}) x{item["count"]}\n'

            # 5星和4星显示
            if star >= 4:
                items_text += f'{star_symbol} **{item["item_name"]}** ({item_type}) x{item["count"]}\n'

        # 统计文本
        stats_text = ""
        stats_text += f"**5星**: {star_counts[5]['character']} 角色 + {star_counts[5]['weapon']} 武器\n"
        stats_text += f"**4星**: {star_counts[4]['character']} 角色 + {star_counts[4]['weapon']} 武器\n"
        stats_text += f"**3星**: {star_counts[3]['character']} 角色 + {star_counts[3]['weapon']} 武器\n"
        stats_text += f"**2星**: {star_counts[2]['character']} 角色 + {star_counts[2]['weapon']} 武器\n"
        stats_text += f"**1星**: {star_counts[1]['character']} 角色 + {star_counts[1]['weapon']} 武器\n"

        card.append(
            Card(
                Module.Header('我的背包'),
                Module.Section(
                    Element.Text(
                        f'**当前积分：{user_points} 分**',
                        Types.Text.KMD
                    )
                ),
                Module.Divider(),
                Module.Header('物品统计'),
                Module.Section(
                    Element.Text(stats_text, Types.Text.KMD)
                ),
                Module.Divider(),
                Module.Header('稀有物品'),
                Module.Section(
                    Element.Text(
                        items_text if items_text else '暂无稀有物品',
                        Types.Text.KMD
                    )
                ),
                color='#1890FF'
            )
        )

        return card

    def _create_error_card(self, message: str) -> CardMessage:
        """创建错误卡片"""
        card = CardMessage()
        card.append(
            Card(
                Module.Header('错误'),
                Module.Section(
                    Element.Text(message, Types.Text.KMD)
                ),
                color='#FF4D4F'
            )
        )
        return card

    def _create_pity_card(
        self,
        stats: Dict[str, Any],
        pity_4star: int,
        pity_5star: int,
        guarantee_5star: int
    ) -> CardMessage:
        """创建保底信息卡片"""
        guarantee_text = "大保底（下次5星必出UP）" if guarantee_5star >= 1 else "小保底"

        card = CardMessage()
        card.append(
            Card(
                Module.Header('抽卡统计'),
                Module.Section(
                    Element.Text(
                        f'**总抽卡次数：{stats["total_pulls"]} 抽**\n\n'
                        f'**5星获得：{stats["five_star_count"]} 个**\n'
                        f'**4星获得：{stats["four_star_count"]} 个**\n'
                        f'**UP获得：{stats["up_count"]} 个**\n\n'
                        f'**平均5星：{stats["average_5star_pulls"]:.1f} 抽/个**',
                        Types.Text.KMD
                    )
                ),
                Module.Divider(),
                Module.Header('当前保底'),
                Module.Section(
                    Element.Text(
                        f'**4星保底：{pity_4star}/10 抽**\n'
                        f'**5星保底：{pity_5star}/90 抽**\n\n'
                        f'**当前状态：{guarantee_text}**',
                        Types.Text.KMD
                    )
                ),
                color='#1890FF'
            )
        )
        return card

    async def handle_pull(self, msg: Message, pull_type: str) -> None:
        """
        处理抽卡命令

        Args:
            msg: 消息对象
            pull_type: 抽卡类型 ('1抽' 或 '10抽')
        """
        user_id = msg.author_id
        is_ten_pull = (pull_type == '10抽')
        pull_count = 10 if is_ten_pull else 1
        cost_points = COST_TEN_PULL if is_ten_pull else COST_SINGLE_PULL

        logger.info(f"用户 {user_id} 请求{pull_type}")

        # 获取活跃卡池
        pool = await self.gacha_repo.get_active_pool()
        if not pool:
            await msg.reply(self._create_error_card('当前没有活跃的卡池，请联系管理员设置'))
            return

        pool_id = pool['id']
        logger.info(f"使用卡池: {pool['name']} (ID: {pool_id})")

        # 检查用户积分
        points_data = await self.points_repo.get_user_points(user_id)
        if not points_data:
            await msg.reply(self._create_error_card('用户积分数据不存在'))
            return

        current_points = points_data['total_points']
        if current_points < cost_points:
            await msg.reply(
                self._create_error_card(
                    f'积分不足！需要 {cost_points} 分，当前只有 {current_points} 分'
                )
            )
            return

        # 获取用户保底信息
        pity_data = await self.gacha_repo.ensure_user_pity(user_id, pool_id)
        pity_4star = pity_data['pity_4star']
        pity_5star = pity_data['pity_5star']
        guarantee_5star = pity_data['guarantee_5star']

        logger.info(f"保底: 4星={pity_4star}, 5星={pity_5star}, guarantee={guarantee_5star}")

        # 获取卡池中的角色和武器
        characters_4star = await self.gacha_repo.get_4star_characters()  # 4星属于常驻池
        characters_5star = await self.gacha_repo.get_5star_characters(pool_id)
        characters_5star_up = await self.gacha_repo.get_5star_up_characters(pool_id)
        characters_5star_nonup = await self.gacha_repo.get_5star_nonup_characters(pool_id)

        weapons_1star = await self.gacha_repo.get_weapons_by_star(1)
        weapons_2star = await self.gacha_repo.get_weapons_by_star(2)
        weapons_3star = await self.gacha_repo.get_weapons_by_star(3)
        weapons_4star = await self.gacha_repo.get_weapons_by_star(4)
        weapons_5star = await self.gacha_repo.get_weapons_by_star(5)

        # 创建概率计算器
        try:
            prob = GachaProbability(
                characters_4star=characters_4star,
                characters_5star=characters_5star,
                characters_5star_up=characters_5star_up,
                characters_5star_nonup=characters_5star_nonup,
                weapons_1star=weapons_1star,
                weapons_2star=weapons_2star,
                weapons_3star=weapons_3star,
                weapons_4star=weapons_4star,
                weapons_5star=weapons_5star
            )
        except ValueError as e:
            await msg.reply(self._create_error_card(f'卡池数据不完整: {str(e)}'))
            logger.error(f'创建概率计算器失败: {e}')
            return

        # 执行抽卡
        try:
            if is_ten_pull:
                results, new_pity_4star, new_pity_5star, new_guarantee_5star = prob.ten_pull(
                    pity_4star, pity_5star, guarantee_5star
                )
            else:
                # 单抽返回单个结果，需要转换为列表
                result, new_pity_4star, new_pity_5star, new_guarantee_5star = prob.single_pull(
                    pity_4star, pity_5star, guarantee_5star
                )
                results = [result]

            logger.info(f"抽卡结果: {[r.star_rating.value for r in results]}")

            # 创建抽卡记录
            record_id = await self.gacha_repo.create_gacha_record(
                user_id, pool_id, pull_count, cost_points
            )

            if not record_id:
                await msg.reply(self._create_error_card('创建抽卡记录失败'))
                return

            # 保存抽卡结果
            for i, result in enumerate(results):
                await self.gacha_repo.create_gacha_result(
                    record_id=record_id,
                    pull_position=i + 1,
                    item_type=result.item_type.value,
                    item_id=result.item_id,
                    item_name=result.item_name,
                    star_rating=result.star_rating.value,
                    is_up=1 if result.is_up else 0
                )

                # 添加到背包
                await self.gacha_repo.add_to_inventory(
                    user_id,
                    result.item_type.value,
                    result.item_id,
                    result.item_name,
                    result.star_rating.value
                )

            # 更新保底
            await self.gacha_repo.update_user_pity(
                user_id, pool_id, new_pity_4star, new_pity_5star, new_guarantee_5star
            )

            # 扣除积分
            new_points = current_points - cost_points
            await self.points_repo.update_user_points(
                user_id, new_points, points_data.get('consecutive_days', 0), points_data.get('last_sign_month')
            )

            # 添加积分历史
            await self.points_repo.add_points_history(
                user_id, -cost_points, f'抽卡({pull_type})',
                datetime.now().strftime('%Y-%m-%d %H:%M')
            )

            # 发送结果卡片
            await msg.reply(self._create_pull_card(
                results, pull_type, cost_points, new_points,
                new_pity_4star, new_pity_5star, new_guarantee_5star
            ))

            logger.info(f"用户 {user_id} 抽卡成功，消耗 {cost_points} 积分")

        except Exception as e:
            logger.error(f"抽卡过程发生错误: {e}", exc_info=True)
            await msg.reply(self._create_error_card('抽卡失败，请稍后重试'))

    async def handle_inventory(self, msg: Message) -> None:
        """处理背包查询命令"""
        user_id = msg.author_id

        logger.info(f"用户 {user_id} 查询背包")

        try:
            # 获取用户积分
            points_data = await self.points_repo.get_user_points(user_id)
            user_points = points_data['total_points'] if points_data else 0

            # 获取用户背包
            inventory = await self.gacha_repo.get_user_inventory(user_id)

            await msg.reply(self._create_inventory_card(inventory, user_points))

            logger.info(f"用户 {user_id} 背包查询成功，共 {len(inventory)} 种物品")

        except Exception as e:
            logger.error(f"查询背包失败: {e}", exc_info=True)
            await msg.reply(self._create_error_card('查询背包失败，请稍后重试'))

    async def handle_pity(self, msg: Message) -> None:
        """处理保底查询命令"""
        user_id = msg.author_id

        logger.info(f"用户 {user_id} 查询保底")

        try:
            # 获取活跃卡池
            pool = await self.gacha_repo.get_active_pool()
            if not pool:
                await msg.reply(self._create_error_card('当前没有活跃的卡池'))
                return

            pool_id = pool['id']

            # 获取保底信息
            pity_data = await self.gacha_repo.ensure_user_pity(user_id, pool_id)

            # 获取抽卡统计
            stats = await self.gacha_repo.get_user_gacha_stats(user_id, pool_id)

            await msg.reply(self._create_pity_card(
                stats,
                pity_data['pity_4star'],
                pity_data['pity_5star'],
                pity_data['guarantee_5star']
            ))

        except Exception as e:
            logger.error(f"查询保底失败: {e}", exc_info=True)
            await msg.reply(self._create_error_card('查询保底失败，请稍后重试'))


# 导出用于注册到bot的函数
async def gacha_pull_command(
    msg: Message,
    pull_type: str,
    gacha_repo: GachaRepository,
    points_repo: PointsRepository
) -> None:
    """抽卡命令入口"""
    handler = GachaHandler(gacha_repo, points_repo)
    await handler.handle_pull(msg, pull_type)


async def gacha_inventory_command(
    msg: Message,
    gacha_repo: GachaRepository,
    points_repo: PointsRepository
) -> None:
    """背包命令入口"""
    handler = GachaHandler(gacha_repo, points_repo)
    await handler.handle_inventory(msg)


async def gacha_pity_command(
    msg: Message,
    gacha_repo: GachaRepository,
    points_repo: PointsRepository
) -> None:
    """保底命令入口"""
    handler = GachaHandler(gacha_repo, points_repo)
    await handler.handle_pity(msg)
