"""
配置加载模块。
"""
import os
import toml
from typing import Any, List


class Config:
    """配置管理类。"""

    def __init__(self, config_path: str = "config/config.toml"):
        self.config_path = config_path
        self._config: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        """从 TOML 文件加载配置。"""
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(
                f"配置文件未找到: {self.config_path}\n"
                "请将 config/config.example.toml 复制为 config/config.toml "
                "并填入您的配置值。"
            )

        with open(self.config_path, 'r', encoding='utf-8') as f:
            self._config = toml.load(f)

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值（支持用点号分隔的嵌套键）。"""
        keys = key.split('.')
        value = self._config

        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default

        return value

    @property
    def bot_token(self) -> str:
        """获取机器人令牌。"""
        token = self.get('bot.token')
        if not token or token == "your_bot_token_here":
            raise ValueError("请在 config.toml 中配置 bot.token")
        return token

    @property
    def using_ws(self) -> bool:
        """是否使用 WebSocket 连接模式。"""
        return self.get('bot.using_ws', True)

    @property
    def webhook_config(self) -> dict[str, Any]:
        """获取 Webhook 配置。"""
        return {
            'host': self.get('webhook.host', '0.0.0.0'),
            'port': self.get('webhook.port', 8080),
            'verify_token': self.get('webhook.verify_token', ''),
            'encrypt_key': self.get('webhook.encrypt_key', ''),
        }

    @property
    def command_channels(self) -> List[str]:
        """获取命令频道 ID 列表。"""
        return self.get('channels.command_channels', [])

    @property
    def log_level(self) -> str:
        """获取日志级别。"""
        return self.get('logging.level', 'INFO')

    @property
    def log_file(self) -> str:
        """获取日志文件路径。"""
        return self.get('logging.log_file', 'logs/bot.log')

    @property
    def log_max_size_mb(self) -> int:
        """获取日志文件最大大小（MB）。"""
        return self.get('logging.max_size_mb', 10)

    @property
    def log_backup_count(self) -> int:
        """获取备份日志文件数量。"""
        return self.get('logging.backup_count', 5)

    @property
    def mysql_config(self) -> dict[str, Any]:
        """获取 MySQL 配置。"""
        return {
            'host': self.get('mysql.host', 'localhost'),
            'port': self.get('mysql.port', 3306),
            'user': self.get('mysql.user', 'bot_user'),
            'password': self.get('mysql.password', ''),
            'database': self.get('mysql.database', 'kook_bot_db'),
            'minsize': self.get('mysql.min_connections', 5),
            'maxsize': self.get('mysql.max_connections', 10),
        }

    @property
    def auto_migrate(self) -> bool:
        """是否启用自动迁移。"""
        return self.get('mysql.auto_migrate', True)

    @property
    def auto_init_database(self) -> bool:
        """是否启用自动数据库初始化。"""
        return self.get('mysql.auto_init_database', True)

    @property
    def mc_chat_config(self) -> dict[str, Any]:
        """获取 MC 聊天同步配置。"""
        return {
            'enabled': self.get('mc_chat.enabled', False),
            'api_url': self.get('mc_chat.api_url', 'http://127.0.0.1:8888'),
            'sync_channel': self.get('mc_chat.sync_channel', ''),
            'poll_interval': self.get('mc_chat.poll_interval', 2),
        }

    @property
    def music_config(self) -> dict[str, Any]:
        """获取点歌功能配置。"""
        return {
            'enabled': self.get('music.enabled', False),
            'netease_cookie': self.get('music.netease_cookie', ''),
            'admin_users': self.get('music.admin_users', []),
            'default_voice_channel': self.get('music.default_voice_channel', ''),
            'voice_channel_aliases': self.get('music.voice_channel_aliases', {}),
        }
