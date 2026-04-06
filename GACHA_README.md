# 原神风格抽卡系统使用文档

## 功能概述

本系统实现了类似原神的抽卡机制，包括：

- **单抽/十连抽卡**：消耗积分进行抽卡
- **保底机制**：
  - 4星保底：每10抽至少一个4星
  - 5星小保底：90抽必出5星，50%概率是UP
  - 5星大保底：180抽必出UP
- **概率系统**：参考原神实际概率
- **背包系统**：存储用户获得的角色和武器
- **卡池管理**：支持多卡池切换

## 数据库表结构

| 表名 | 说明 |
|------|------|
| `gacha_characters` | 角色数据表 |
| `gacha_weapons` | 武器数据表 |
| `gacha_pools` | 卡池数据表 |
| `gacha_pool_characters` | 卡池-角色关联表 |
| `gacha_pool_weapons` | 卡池-武器关联表 |
| `user_gacha_records` | 用户抽卡记录表 |
| `user_gacha_results` | 抽卡结果详情表 |
| `user_gacha_pity` | 用户保底计数表 |
| `user_inventory` | 用户背包表 |

## 安装步骤

### 1. 更新数据库表结构

数据库表结构已更新到 `database/schemas/init.sql`。如果数据库已初始化，需要手动执行以下SQL（或在导入数据前运行）：

```sql
-- 在数据库中执行以下SQL创建新表

CREATE TABLE IF NOT EXISTS gacha_characters (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL COMMENT 'Character name',
    star_rating TINYINT NOT NULL COMMENT 'Star rating (4 or 5)',
    element VARCHAR(20) COMMENT 'Element (Fire, Water, Wind, Electric, Grass, Ice, Rock)',
    weapon_type VARCHAR(20) COMMENT 'Weapon type (Sword, Claymore, Polearm, Bow, Catalyst)',
    image_url VARCHAR(512) COMMENT 'Character image URL',
    icon_url VARCHAR(512) COMMENT 'Character icon URL',
    is_up TINYINT(1) DEFAULT 0 COMMENT 'Is this a rate-up character?',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_star_rating (star_rating),
    INDEX idx_is_up (is_up)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Gacha characters';

CREATE TABLE IF NOT EXISTS gacha_weapons (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL COMMENT 'Weapon name',
    star_rating TINYINT NOT NULL COMMENT 'Star rating (1-5)',
    weapon_type VARCHAR(20) NOT NULL COMMENT 'Weapon type (Sword, Claymore, Polearm, Bow, Catalyst)',
    image_url VARCHAR(512) COMMENT 'Weapon image URL',
    icon_url VARCHAR(512) COMMENT 'Weapon icon URL',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_star_rating (star_rating)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Gacha weapons';

CREATE TABLE IF NOT EXISTS gacha_pools (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL COMMENT 'Pool name',
    description VARCHAR(255) COMMENT 'Pool description',
    start_time DATETIME COMMENT 'Pool start time',
    end_time DATETIME COMMENT 'Pool end time',
    is_active TINYINT(1) DEFAULT 0 COMMENT 'Is this pool active?',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Gacha pools';

CREATE TABLE IF NOT EXISTS gacha_pool_characters (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    pool_id INT UNSIGNED NOT NULL,
    character_id INT UNSIGNED NOT NULL,
    is_up TINYINT(1) DEFAULT 0 COMMENT 'Is this a rate-up character in this pool?',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_pool_character (pool_id, character_id),
    FOREIGN KEY (pool_id) REFERENCES gacha_pools(id) ON DELETE CASCADE,
    FOREIGN KEY (character_id) REFERENCES gacha_characters(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Gacha pool character mappings';

CREATE TABLE IF NOT EXISTS gacha_pool_weapons (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    pool_id INT UNSIGNED NOT NULL,
    weapon_id INT UNSIGNED NOT NULL,
    is_up TINYINT(1) DEFAULT 0 COMMENT 'Is this a rate-up weapon in this pool?',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_pool_weapon (pool_id, weapon_id),
    FOREIGN KEY (pool_id) REFERENCES gacha_pools(id) ON DELETE CASCADE,
    FOREIGN KEY (weapon_id) REFERENCES gacha_weapons(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Gacha pool weapon mappings';

CREATE TABLE IF NOT EXISTS user_gacha_records (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL COMMENT 'KOOK user ID',
    pool_id INT UNSIGNED NOT NULL COMMENT 'Gacha pool ID',
    pull_count TINYINT NOT NULL COMMENT 'Number of pulls (1 or 10)',
    cost_points INT NOT NULL COMMENT 'Points cost (2 or 20)',
    pull_time DATETIME NOT NULL COMMENT 'Pull time (Beijing time)',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_pool_id (pool_id),
    INDEX idx_pull_time (pull_time),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (pool_id) REFERENCES gacha_pools(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User gacha pull records';

CREATE TABLE IF NOT EXISTS user_gacha_results (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    record_id BIGINT UNSIGNED NOT NULL COMMENT 'Reference to user_gacha_records',
    pull_position TINYINT NOT NULL COMMENT 'Position in pull (1-10)',
    item_type ENUM('character', 'weapon') NOT NULL COMMENT 'Type of item obtained',
    item_id INT UNSIGNED NOT NULL COMMENT 'ID of character or weapon',
    item_name VARCHAR(100) NOT NULL COMMENT 'Name of item obtained',
    star_rating TINYINT NOT NULL COMMENT 'Star rating (1-5)',
    is_up TINYINT(1) DEFAULT 0 COMMENT 'Is this a rate-up item?',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_record_id (record_id),
    INDEX idx_user_id (user_id),
    INDEX idx_star_rating (star_rating),
    FOREIGN KEY (record_id) REFERENCES user_gacha_records(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Individual gacha pull results';

CREATE TABLE IF NOT EXISTS user_gacha_pity (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL COMMENT 'KOOK user ID',
    pool_id INT UNSIGNED NOT NULL COMMENT 'Gacha pool ID',
    pity_4star INT NOT NULL DEFAULT 0 COMMENT '4-star pity counter (resets at 10)',
    pity_5star INT NOT NULL DEFAULT 0 COMMENT '5-star pity counter (resets at 90)',
    guarantee_5star TINYINT(1) DEFAULT 0 COMMENT '5-star guarantee counter (1 = next 5-star is guaranteed UP)',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uk_user_pool (user_id, pool_id),
    INDEX idx_user_id (user_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (pool_id) REFERENCES gacha_pools(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User gacha pity counters';

CREATE TABLE IF NOT EXISTS user_inventory (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL COMMENT 'KOOK user ID',
    item_type ENUM('character', 'weapon') NOT NULL COMMENT 'Type of item',
    item_id INT UNSIGNED NOT NULL COMMENT 'ID of character or weapon',
    item_name VARCHAR(100) NOT NULL COMMENT 'Name of item',
    star_rating TINYINT NOT NULL COMMENT 'Star rating',
    count INT NOT NULL DEFAULT 0 COMMENT 'Number owned',
    obtained_at DATETIME NOT NULL COMMENT 'First obtain time',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uk_user_item (user_id, item_type, item_id),
    INDEX idx_user_id (user_id),
    INDEX idx_item_type (item_type),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User inventory of characters and weapons';
```

### 2. 导入角色和武器数据

#### 准备数据文件

复制 `scripts/gacha_data_template.json` 为你的数据文件，然后编辑：

```bash
cp scripts/gacha_data.json scripts/gacha_data.json
```

编辑 `scripts/gacha_data.json`，填入真实的角色和武器信息：

**角色字段说明：**
- `name`: 角色名称
- `star_rating`: 星级 (4 或 5)
- `element`: 元素 (Fire, Water, Wind, Electric, Grass, Ice, Rock)
- `weapon_type`: 武器类型 (Sword, Claymore, Polearm, Bow, Catalyst)
- `image_url`: 角色图片URL
- `icon_url`: 角色图标URL
- `is_up`: 是否是UP角色 (0 或 1)

**武器字段说明：**
- `name`: 武器名称
- `star_rating`: 星级 (1-5)
- `weapon_type`: 武器类型 (Sword, Claymore, Polearm, Bow, Catalyst)
- `image_url`: 武器图片URL
- `icon_url`: 武器图标URL

**卡池字段说明：**
- `name`: 卡池名称
- `description`: 卡池描述
- `start_time`: 开始时间
- `end_time`: 结束时间
- `is_active`: 是否为当前活跃卡池 (0 或 1)
- `up_characters`: UP角色名称列表
- `characters`: 所有角色名称列表
- `up_weapons`: UP武器名称列表
- `weapons`: 所有武器名称列表

#### 运行导入脚本

```bash
python scripts/import_gacha_data.py <host> <port> <user> <password> <database> <json_file>
```

示例：
```bash
python scripts/import_gacha_data.py localhost 3306 bot_user your_password kook_bot_db scripts/gacha_data.json
```

## 抽卡概率说明

### 基础概率

| 物品类型 | 概率 |
|---------|------|
| 5星 | 0.6% |
| 4星 | 5.1% |
| 3星武器 | 94.3% |

### 保底机制

- **4星保底**: 每10抽至少一个4星
- **5星小保底**: 90抽必出5星，50%概率是UP
- **5星大保底**: 180抽必出UP

### 概率软提升

从第74抽开始，5星概率每抽提升6%：

| 抽数 | 5星概率 |
|------|---------|
| 1-73 | 0.6% |
| 74 | 6.6% |
| 75 | 12.6% |
| ... | ... |
| 89 | 96.6% |
| 90+ | 100% |

### 物品类型分布

**4星物品分布：**
- 4星角色: 50%
- 4星武器: 50%

**3星武器分布：**
- 1星武器: 25%
- 2星武器: 65%
- 3星武器: 10%

### 10连机制

- 10连中保证至少一个4星（5星出现时除外）
- 如果第10抽还没有4星，第10抽强制出4星
- 10连第一抽的4星概率稍高，使4星分布更均匀

## 集成到机器人

在 `bot.py` 中添加抽卡命令：

```python
from database.repositories.gacha_repo import GachaRepository
from handlers.gacha_handler import (
    gacha_pull_command,
    gacha_inventory_command,
    gacha_pity_command
)

# 在 main() 函数中初始化仓库
gacha_repo = GachaRepository()

# 注册命令
@bot.command(name='抽卡')
async def gacha_pull(msg: Message, pull_type: str = '1抽'):
    """抽卡命令 /抽卡 [1抽/10抽]"""
    if pull_type not in ['1抽', '10抽']:
        await msg.reply("请指定抽卡类型：1抽 或 10抽")
        return
    if db_enabled:
        await gacha_pull_command(msg, pull_type, gacha_repo, points_repo)
    else:
        await msg.reply("数据库未启用")

@bot.command(name='背包')
async def gacha_inventory(msg: Message):
    """查看背包"""
    if db_enabled:
        await gacha_inventory_command(msg, gacha_repo, points_repo)
    else:
        await msg.reply("数据库未启用")

@bot.command(name='保底')
async def gacha_pity(msg: Message):
    """查看保底"""
    if db_enabled:
        await gacha_pity_command(msg, gacha_repo, points_repo)
    else:
        await msg.reply("数据库未启用")

# 更新 help 命令
@bot.command(name='help')
async def help_command(msg: Message):
    """显示所有可用命令。"""
    help_card = CardMessage()
    help_card.append(
        Card(
            Module.Header('命令列表'),
            Module.Section(
                Element.Text(
                    '''**基础命令**
`/签到` - 每日签到获取积分
`/积分查询` - 查询当前积分和记录
`/今日签到记录` - 查看今日签到排行榜

**抽卡系统**
`/抽卡 [1抽/10抽]` - 进行抽卡（消耗2/20积分）
`/背包` - 查看我的角色和武器
`/保底` - 查看当前保底进度和抽卡统计

**其他**
`/ping` - 测试机器人连接
`/status` - 查看机器人状态
`/help` - 显示此帮助信息''',
                    Types.Text.KMD
                )
            ),
            color='#1890FF'
        )
    )
    await msg.reply(help_card)
```

## 用户命令

| 命令 | 说明 | 消耗 |
|------|------|------|
| `/抽卡 1抽` | 进行1次抽卡 | 2积分 |
| `/抽卡 10抽` | 进行10次抽卡 | 20积分 |
| `/背包` | 查看自己的角色和武器 | 无 |
| `/保底` | 查看保底进度和抽卡统计 | 无 |

## 卡池管理

### 切换活跃卡池

可以通过数据库直接切换卡池：

```sql
-- 查看所有卡池
SELECT id, name, is_active FROM gacha_pools;

-- 将指定卡池设为活跃（其他卡池自动变为非活跃）
UPDATE gacha_pools SET is_active = 0;
UPDATE gacha_pools SET is_active = 1 WHERE id = <pool_id>;
```

或者在 Python 代码中：

```python
pool_id = 1  # 要激活的卡池ID
await gacha_repo.set_active_pool(pool_id)
```

## 积分获取

用户可以通过以下方式获取积分：

- 每日签到：保底1分 + 连续签到奖励
- 排名奖励：前三名额外获得 3/2/1 分
- 其他功能（可自行添加）

## 文件结构

```
.
├── database/
│   ├── repositories/
│   │   ├── gacha_repo.py          # 抽卡数据仓库
│   │   └── ...
│   └── schemas/
│       └── init.sql                # 数据库表结构
├── handlers/
│   ├── gacha/
│   │   └── gacha_probability.py    # 抽卡概率计算
│   └── gacha_handler.py           # 抽卡命令处理器
└── scripts/
    ├── import_gacha_data.py        # 数据导入脚本
    └── gacha_data_template.json   # 数据模板文件
```

## 注意事项

1. **图片URL**：请确保使用可靠的图床服务，URL需要可公开访问
2. **数据完整性**：导入数据前确保至少有以下数据：
   - 至少1个5星角色
   - 至少1个4星角色
   - 至少1个3星武器
   - 至少1个4星武器
3. **积分消耗**：单抽2分，十连20分，请根据实际情况调整
4. **活跃卡池**：必须设置一个活跃卡池才能进行抽卡
