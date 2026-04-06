"""
时间工具模块 - 提供北京时间相关的时间处理函数。
北京时间 = UTC+8
"""
from datetime import datetime, timezone, timedelta


# 北京时区 (UTC+8)
BEIJING_TZ = timezone(timedelta(hours=8))


def get_beijing_now() -> datetime:
    """获取当前北京时间。"""
    return datetime.now(BEIJING_TZ)


def get_today() -> str:
    """获取今天的日期字符串（北京时间）。"""
    return get_beijing_now().strftime('%Y-%m-%d')


def get_current_time() -> str:
    """获取当前时间字符串（北京时间，精确到分）。"""
    return get_beijing_now().strftime('%Y-%m-%d %H:%M')


def get_current_time_with_seconds() -> str:
    """获取当前时间字符串（北京时间，精确到秒）。"""
    return get_beijing_now().strftime('%Y-%m-%d %H:%M:%S')


def get_yesterday() -> str:
    """获取昨天的日期字符串（北京时间）。"""
    return (get_beijing_now() - timedelta(days=1)).strftime('%Y-%m-%d')


def get_current_month() -> str:
    """获取当前月份字符串（格式：YYYY-MM）。"""
    return get_beijing_now().strftime('%Y-%m')


def calculate_consecutive_bonus(days: int) -> int:
    """
    根据连续签到天数计算额外奖励积分。
    规则：每连续3天额外+4分（即3天+4，6天+8，9天+12...）
    """
    return (days // 3) * 4
