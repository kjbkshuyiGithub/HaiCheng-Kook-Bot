"""
数据库仓库模块。
"""

from database.repositories.base import BaseRepository
from database.repositories.user_repo import UserRepository
from database.repositories.checkin_repo import CheckinRepository
from database.repositories.points_repo import PointsRepository
from database.repositories.wife_repo import WifeRepository
from database.repositories.gacha_repo import GachaRepository

__all__ = [
    'BaseRepository',
    'UserRepository',
    'CheckinRepository',
    'PointsRepository',
    'WifeRepository',
    'GachaRepository',
]
