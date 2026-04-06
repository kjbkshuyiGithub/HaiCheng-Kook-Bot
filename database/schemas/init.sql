-- KOOK Bot Database Schema
-- MySQL database initialization script

-- Create users table
CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(32) PRIMARY KEY COMMENT 'KOOK user ID',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'User creation time',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Last update time',
    INDEX idx_created_at (created_at),
    INDEX idx_updated_at (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User profiles';

-- Create checkins table
CREATE TABLE IF NOT EXISTS checkins (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL COMMENT 'KOOK user ID',
    checkin_time DATETIME NOT NULL COMMENT 'Check-in datetime (Beijing time)',
    checkin_date DATE NOT NULL COMMENT 'Check-in date (Beijing date)',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_user_date (user_id, checkin_date) COMMENT 'Prevent duplicate daily check-ins',
    INDEX idx_checkin_date (checkin_date),
    INDEX idx_checkin_time (checkin_time),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User check-in records';

-- Create points table
CREATE TABLE IF NOT EXISTS points (
    user_id VARCHAR(32) PRIMARY KEY COMMENT 'KOOK user ID',
    total_points INT NOT NULL DEFAULT 0 COMMENT 'Total accumulated points',
    consecutive_days INT NOT NULL DEFAULT 0 COMMENT 'Consecutive check-in days',
    last_sign_month VARCHAR(7) DEFAULT NULL COMMENT 'Last sign-in month (YYYY-MM)',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_total_points (total_points DESC),
    INDEX idx_consecutive_days (consecutive_days DESC),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User points and streak data';

-- Create point_history table
CREATE TABLE IF NOT EXISTS point_history (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL COMMENT 'KOOK user ID',
    points_change INT NOT NULL COMMENT 'Points gained or lost (can be negative)',
    reason VARCHAR(255) NOT NULL COMMENT 'Reason for point change',
    change_time DATETIME NOT NULL COMMENT 'Time of point change (Beijing time)',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_change_time (change_time DESC),
    INDEX idx_user_time (user_id, change_time DESC),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Point transaction history';

-- Create daily_wife table
CREATE TABLE IF NOT EXISTS daily_wife (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL COMMENT 'KOOK user ID',
    assign_date DATE NOT NULL COMMENT 'Assignment date (Beijing date)',
    image_url VARCHAR(512) NOT NULL COMMENT 'Wife image URL',
    tags INT NOT NULL COMMENT 'Random tag used for assignment',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_user_date (user_id, assign_date) COMMENT 'Prevent duplicate daily assignments',
    INDEX idx_assign_date (assign_date),
    INDEX idx_user_id (user_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Daily wife assignments';

-- ==================== GACHA SYSTEM TABLES ====================

-- Create gacha_characters table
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

-- Create gacha_weapons table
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

-- Create gacha_pools table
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

-- Create gacha_pool_characters table (many-to-many)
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

-- Create gacha_pool_weapons table (many-to-many)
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

-- Create user_gacha_records table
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

-- Create user_gacha_results table (stores individual pull results)
CREATE TABLE IF NOT EXISTS user_gacha_results (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    record_id BIGINT UNSIGNED NOT NULL COMMENT 'Reference to user_gacha_records',
    pull_position TINYINT NOT NULL COMMENT 'Position in the pull (1-10)',
    item_type ENUM('character', 'weapon') NOT NULL COMMENT 'Type of item obtained',
    item_id INT UNSIGNED NOT NULL COMMENT 'ID of character or weapon',
    item_name VARCHAR(100) NOT NULL COMMENT 'Name of item obtained',
    star_rating TINYINT NOT NULL COMMENT 'Star rating (1-5)',
    is_up TINYINT(1) DEFAULT 0 COMMENT 'Is this a rate-up item?',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_record_id (record_id),
    INDEX idx_star_rating (star_rating),
    FOREIGN KEY (record_id) REFERENCES user_gacha_records(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Individual gacha pull results';

-- Create user_gacha_pity table (tracks pity counters)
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

-- Create user_inventory table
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
