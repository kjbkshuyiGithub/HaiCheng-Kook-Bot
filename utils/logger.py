"""
日志配置模块。
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from typing import Optional


class ConsoleFilter(logging.Filter):
    """过滤器：隐藏详细的技术日志，只在控制台显示重要信息。"""

    # 需要隐藏在控制台显示的日志消息模式
    HIDDEN_PATTERNS = [
        '数据库连接池已创建',
        '数据库连接池已初始化',
        '数据库连接池已关闭',
        '正在从 JSON 迁移数据到 MySQL',
        '数据迁移完成',
        '数据库初始化完成',
        '签到记录迁移完成',
        '积分记录迁移完成',
        '老婆记录迁移完成',
        '迁移全部完成',
        '迁移完成',
        '迁移结果',
        'Table',
        'already exists',
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        # 始终显示 WARNING 及以上级别的日志
        if record.levelno >= logging.WARNING:
            return True

        # bot.database 和 bot.migration 的 INFO 日志不显示在控制台
        if record.name.startswith('bot.database') or record.name == 'bot.migration':
            return False

        # 检查消息中是否包含需要隐藏的模式
        message = record.getMessage()
        for pattern in self.HIDDEN_PATTERNS:
            if pattern in message:
                return False

        return True


def setup_logger(
    name: str = 'bot',
    level: int = logging.INFO,
    log_file: Optional[str] = None,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5
) -> logging.Logger:
    """
    初始化日志记录器，支持控制台和可选的文件输出。

    参数:
        name: 日志记录器名称
        level: 日志级别（默认: INFO）
        log_file: 日志文件路径（可选）
        max_bytes: 日志文件最大大小（轮转前）
        backup_count: 保留的备份文件数量
    """
    # 抑制 aiomysql 的警告日志
    logging.getLogger('aiomysql').setLevel(logging.ERROR)

    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 清除已有处理器，避免重复
    logger.handlers.clear()

    # 控制台处理器（带颜色支持和过滤器）
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.addFilter(ConsoleFilter())
    console_format = ColoredFormatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # 文件处理器（如果指定了日志文件路径）
    if log_file:
        log_dir = os.path.dirname(log_file)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)

        # 清空现有日志文件
        if os.path.exists(log_file):
            open(log_file, 'w', encoding='utf-8').close()

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(level)
        file_format = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

    return logger


class ColoredFormatter(logging.Formatter):
    """带颜色支持的日志格式化器。"""

    # ANSI 颜色代码
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
    }
    RESET = '\033[0m'

    def format(self, record: logging.LogRecord) -> str:
        # 为日志级别名称添加颜色
        level_color = self.COLORS.get(record.levelname, '')
        record.levelname = f"{level_color}{record.levelname}{self.RESET}"

        return super().format(record)


def get_logger(name: str = 'bot') -> logging.Logger:
    """
    获取已有的日志记录器实例。

    参数:
        name: 日志记录器名称

    返回:
        日志记录器实例
    """
    return logging.getLogger(name)
