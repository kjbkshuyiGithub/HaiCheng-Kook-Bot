"""
Gacha probability calculator for Genshin-like gacha system.
原神风格抽卡概率计算模块
"""
import random
from typing import List, Dict, Any, Tuple, Optional
from enum import Enum


class ItemType(Enum):
    """物品类型枚举"""
    CHARACTER = 'character'
    WEAPON = 'weapon'


class StarRating(Enum):
    """星级枚举"""
    ONE_STAR = 1
    TWO_STAR = 2
    THREE_STAR = 3
    FOUR_STAR = 4
    FIVE_STAR = 5


class GachaPullResult:
    """单次抽卡结果"""

    def __init__(
        self,
        item_type: ItemType,
        item_id: int,
        item_name: str,
        star_rating: StarRating,
        is_up: bool = False,
        element: Optional[str] = None,
        weapon_type: Optional[str] = None,
        image_url: Optional[str] = None,
        icon_url: Optional[str] = None
    ):
        self.item_type = item_type
        self.item_id = item_id
        self.item_name = item_name
        self.star_rating = star_rating
        self.is_up = is_up
        self.element = element
        self.weapon_type = weapon_type
        self.image_url = image_url
        self.icon_url = icon_url

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'item_type': self.item_type.value,
            'item_id': self.item_id,
            'item_name': self.item_name,
            'star_rating': self.star_rating.value,
            'is_up': 1 if self.is_up else 0,
            'element': self.element,
            'weapon_type': self.weapon_type,
            'image_url': self.image_url,
            'icon_url': self.icon_url
        }


class GachaProbability:
    """抽卡概率计算器

    参考原神概率系统：
    - 5星：0.6% (每抽)
    - 4星：5.1% (每抽)
    - 3星：94.3% (每抽)

    保底机制：
    - 4星保底：每10抽至少一个4星
    - 5星小保底：90抽必出5星，50%概率是UP
    - 5星大保底：180抽必出UP
    """

    # 基础概率
    BASE_RATE_5STAR = 0.006      # 0.6%
    BASE_RATE_4STAR = 0.051      # 5.1%
    BASE_RATE_3STAR = 0.943      # 94.3%

    # 保底阈值
    PITY_4STAR = 10              # 4星保底：10抽
    PITY_5STAR_SOFT = 90         # 5星小保底：90抽
    PITY_5STAR_HARD = 180        # 5星大保底：180抽

    # 5星UP概率（小保底时）
    RATE_5STAR_UP = 0.5          # 50%

    # 4星物品类型分布（在4星中）
    RATE_4STAR_CHARACTER = 0.5   # 50% 角色武器
    RATE_4STAR_WEAPON = 0.5      # 50% 武器

    # 3星武器星级分布（在3星物品中）- 降低武器概率
    RATE_1STAR_WEAPON = 0.15     # 15% 1星武器（降低）
    RATE_2STAR_WEAPON = 0.40     # 40% 2星武器（降低）
    RATE_3STAR_WEAPON = 0.05     # 5% 3星武器（降低）

    def __init__(
        self,
        characters_4star: List[Dict[str, Any]],
        characters_5star: List[Dict[str, Any]],
        characters_5star_up: List[Dict[str, Any]],
        characters_5star_nonup: List[Dict[str, Any]],
        weapons_1star: List[Dict[str, Any]],
        weapons_2star: List[Dict[str, Any]],
        weapons_3star: List[Dict[str, Any]],
        weapons_4star: List[Dict[str, Any]],
        weapons_5star: List[Dict[str, Any]]
    ):
        """
        初始化概率计算器

        Args:
            characters_4star: 4星角色列表
            characters_5star: 5星角色列表
            characters_5star_up: 5星UP角色列表
            characters_5star_nonup: 5星非UP角色列表
            weapons_1star: 1星武器列表
            weapons_2star: 2星武器列表
            weapons_3star: 3星武器列表
            weapons_4star: 4星武器列表
            weapons_5star: 5星武器列表
        """
        self.characters_4star = characters_4star or []
        self.characters_5star = characters_5star or []
        self.characters_5star_up = characters_5star_up or []
        self.characters_5star_nonup = characters_5star_nonup or []
        self.weapons_1star = weapons_1star or []
        self.weapons_2star = weapons_2star or []
        self.weapons_3star = weapons_3star or []
        self.weapons_4star = weapons_4star or []
        self.weapons_5star = weapons_5star or []

        # 验证数据完整性
        self._validate_data()

    def _validate_data(self) -> None:
        """验证数据完整性"""
        if not self.characters_5star:
            raise ValueError("5星角色列表不能为空")
        if not self.characters_4star:
            raise ValueError("4星角色列表不能为空")
        if not self.weapons_3star:
            raise ValueError("3星武器列表不能为空")
        if not self.weapons_4star:
            raise ValueError("4星武器列表不能为空")

    def _calculate_5star_rate(self, pity_5star: int) -> float:
        """
        计算5星概率（考虑保底软提升）

        原神机制：从第74抽开始，5星概率每抽提升6%

        Args:
            pity_5star: 当前的5星保底计数

        Returns:
            5星概率 (0-1)
        """
        if pity_5star >= self.PITY_5STAR_SOFT:
            return 1.0  # 必出
        elif pity_5star >= 74:
            # 从第74抽开始，每抽提升6%
            increased_rate = self.BASE_RATE_5STAR + (pity_5star - 73) * 0.06
            return min(increased_rate, 1.0)
        else:
            return self.BASE_RATE_5STAR

    def _calculate_4star_rate(self, pity_4star: int, is_first_10pull: bool) -> float:
        """
        计算4星概率（考虑保底和10连机制）

        Args:
            pity_4star: 当前的4星保底计数
            is_first_10pull: 是否是10连的第一抽

        Returns:
            4星概率 (0-1)
        """
        if pity_4star >= self.PITY_4STAR:
            return 1.0  # 必出

        # 10连第一抽稍高的概率，保证10连中4星分布更均匀
        if is_first_10pull:
            return self.BASE_RATE_4STAR * 1.5

        return self.BASE_RATE_4STAR

    def _pull_5star_character(
        self,
        guarantee_5star: int,
        in_10pull: bool = False
    ) -> GachaPullResult:
        """
        抽取5星角色

        Args:
            guarantee_5star: 5星保底计数（0=无保底，1=大保底）
            in_10pull: 是否在10连中

        Returns:
            抽卡结果
        """
        # 决定是UP还是非UP
        if guarantee_5star >= 1:
            # 大保底，必出UP
            character_pool = self.characters_5star_up
            is_up = True
        else:
            # 小保底，50%概率是UP
            is_up = random.random() < self.RATE_5STAR_UP
            if is_up:
                character_pool = self.characters_5star_up
            else:
                character_pool = self.characters_5star_nonup

        # 随机选择一个角色
        if not character_pool:
            # 如果没有UP或非UP池，从所有5星中选
            character_pool = self.characters_5star

        character = random.choice(character_pool)

        return GachaPullResult(
            item_type=ItemType.CHARACTER,
            item_id=character['id'],
            item_name=character['name'],
            star_rating=StarRating.FIVE_STAR,
            is_up=is_up,
            element=character.get('element'),
            weapon_type=character.get('weapon_type'),
            image_url=character.get('image_url'),
            icon_url=character.get('icon_url')
        )

    def _pull_4star_character(self) -> GachaPullResult:
        """抽取4星角色"""
        character = random.choice(self.characters_4star)

        return GachaPullResult(
            item_type=ItemType.CHARACTER,
            item_id=character['id'],
            item_name=character['name'],
            star_rating=StarRating.FOUR_STAR,
            is_up=character.get('is_up', 0) == 1,
            element=character.get('element'),
            weapon_type=character.get('weapon_type'),
            image_url=character.get('image_url'),
            icon_url=character.get('icon_url')
        )

    def _pull_4star_weapon(self) -> GachaPullResult:
        """抽取4星武器"""
        weapon = random.choice(self.weapons_4star)

        return GachaPullResult(
            item_type=ItemType.WEAPON,
            item_id=weapon['id'],
            item_name=weapon['name'],
            star_rating=StarRating.FOUR_STAR,
            is_up=False,
            weapon_type=weapon.get('weapon_type'),
            image_url=weapon.get('image_url'),
            icon_url=weapon.get('icon_url')
        )

    def _pull_4star_item(self) -> GachaPullResult:
        """
        抽取4星物品（角色或武器）

        在4星中，60%是角色，40%是武器（降低）
        """
        if random.random() < self.RATE_4STAR_CHARACTER and self.characters_4star:
            return self._pull_4star_character()
        else:
            return self._pull_4star_weapon()

    def _pull_3star_weapon(self) -> GachaPullResult:
        """
        抽取3星武器（1-3星）

        在3星武器中：
        - 25% 是1星武器
        - 65% 是2星武器
        - 10% 是3星武器
        """
        rand = random.random()

        if rand < self.RATE_1STAR_WEAPON and self.weapons_1star:
            weapon = random.choice(self.weapons_1star)
            star = StarRating.ONE_STAR
        elif rand < self.RATE_1STAR_WEAPON + self.RATE_2STAR_WEAPON and self.weapons_2star:
            weapon = random.choice(self.weapons_2star)
            star = StarRating.TWO_STAR
        else:
            weapon = random.choice(self.weapons_3star)
            star = StarRating.THREE_STAR

        return GachaPullResult(
            item_type=ItemType.WEAPON,
            item_id=weapon['id'],
            item_name=weapon['name'],
            star_rating=star,
            is_up=False,
            weapon_type=weapon.get('weapon_type'),
            image_url=weapon.get('image_url'),
            icon_url=weapon.get('icon_url')
        )

    def single_pull(
        self,
        pity_4star: int,
        pity_5star: int,
        guarantee_5star: int,
        is_first_10pull: bool = False,
        in_10pull: bool = False
    ) -> Tuple[GachaPullResult, int, int, int]:
        """
        执行单次抽卡

        Args:
            pity_4star: 当前4星保底计数
            pity_5star: 当前5星保底计数
            guarantee_5star: 5星保底计数（0=无保底，1=大保底）
            is_first_10pull: 是否是10连的第一抽
            in_10pull: 是否在10连中

        Returns:
            (抽卡结果, 新的4星保底, 新的5星保底, 新的5星保底计数)
        """
        # 计算各星级的概率
        rate_5star = self._calculate_5star_rate(pity_5star)
        rate_4star = self._calculate_4star_rate(pity_4star, is_first_10pull)

        rand = random.random()

        # 判断5星
        if rand < rate_5star:
            result = self._pull_5star_character(guarantee_5star, in_10pull)
            # 重置保底
            new_pity_4star = 0
            new_pity_5star = 0
            # 更新保底计数
            new_guarantee_5star = 0 if result.is_up or guarantee_5star >= 1 else 1
            return result, new_pity_4star, new_pity_5star, new_guarantee_5star

        # 判断4星
        elif rand < rate_5star + rate_4star:
            result = self._pull_4star_item()
            # 重置4星保底，保留5星保底
            new_pity_4star = 0
            new_pity_5star = pity_5star + 1
            return result, new_pity_4star, new_pity_5star, guarantee_5star

        # 3星武器
        else:
            result = self._pull_3star_weapon()
            # 保底都增加
            new_pity_4star = pity_4star + 1
            new_pity_5star = pity_5star + 1
            return result, new_pity_4star, new_pity_5star, guarantee_5star

    def ten_pull(
        self,
        pity_4star: int,
        pity_5star: int,
        guarantee_5star: int
    ) -> Tuple[List[GachaPullResult], int, int, int]:
        """
        执行10连抽

        原神机制：
        - 10连中保证至少一个4星角色（不管是否出5星）

        Args:
            pity_4star: 当前4星保底计数
            pity_5star: 当前5星保底计数
            guarantee_5star: 5星保底计数

        Returns:
            (抽卡结果列表, 新的4星保底, 新的5星保底, 新的5星保底计数)
        """
        results = []
        has_4star = False

        for i in range(10):
            is_first_10pull = (i == 0)
            is_last_10pull = (i == 9)

            # 执行单抽
            result, new_pity_4star, new_pity_5star, new_guarantee_5star = self.single_pull(
                pity_4star,
                pity_5star,
                guarantee_5star,
                is_first_10pull,
                in_10pull=True
            )

            # 检查是否抽到4星角色
            if result.star_rating.value == 4 and result.item_type == ItemType.CHARACTER:
                has_4star = True

            # 如果是最后一抽且还没有4星，强制出4星角色
            if is_last_10pull and not has_4star:
                # 强制出4星角色
                result = self._pull_4star_character()
                new_pity_4star = 0
                new_pity_5star = pity_5star + 10
                results.append(result)
                break

            if result.star_rating.value >= 4:
                has_4star = True

            # 更新保底计数供下一次使用
            pity_4star = new_pity_4star
            pity_5star = new_pity_5star
            guarantee_5star = new_guarantee_5star

            results.append(result)

        return results, pity_4star, pity_5star, guarantee_5star
