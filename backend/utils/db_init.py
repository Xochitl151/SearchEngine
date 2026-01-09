"""
数据库初始化模块
负责数据库表结构创建、迁移和元数据管理
"""
import logging
import os
from datetime import datetime
from werkzeug.security import generate_password_hash

from utils.db import (
    get_db_connection,
    get_db_type,
    get_param_placeholder,
    is_mysql,
    check_column_exists,
    check_index_exists,
)
from utils.common import safe_row_to_dict, extract_first_value, get_china_time_str

logger = logging.getLogger("app")


def maybe_initialize_admin_password():
    """
    如果设置了 ADMIN_DEFAULT_PASSWORD 且管理员密码为占位符，则自动初始化
    
    功能：
        - 检查环境变量 ADMIN_DEFAULT_PASSWORD 是否设置
        - 如果管理员密码为占位符 'TO_BE_SET'，则使用环境变量中的密码进行初始化
        - 适用于首次部署时自动设置管理员密码的场景
    
    注意：
        - 仅在密码为占位符时才会更新，已设置的密码不会被覆盖
    """
    admin_default_password = (os.getenv('ADMIN_DEFAULT_PASSWORD') or '').strip()
    if not admin_default_password:
        return
    conn = get_db_connection()
    cursor = conn.cursor()
    placeholder = get_param_placeholder()
    cursor.execute(
        f'SELECT id, password_hash FROM users WHERE username = {placeholder}',
        ('admin',)
    )
    admin_row = safe_row_to_dict(cursor.fetchone(), cursor)
    if not admin_row:
        return
    current_hash = admin_row.get('password_hash')
    if current_hash and current_hash != 'TO_BE_SET':
        return
    new_hash = generate_password_hash(admin_default_password)
    cursor.execute(
        f'UPDATE users SET password_hash = {placeholder} WHERE id = {placeholder}',
        (new_hash, admin_row['id'])
    )
    conn.commit()
    logger.info("✓ 已根据 ADMIN_DEFAULT_PASSWORD 初始化管理员密码")


def warn_if_admin_password_missing():
    """
    在日志中提示管理员密码未设置
    
    功能：
        - 检查管理员账号的密码是否已设置
        - 如果密码为占位符或未设置，在日志中输出警告信息
        - 提示用户设置环境变量 ADMIN_DEFAULT_PASSWORD 或手动更新密码
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    placeholder = get_param_placeholder()
    cursor.execute(
        f'SELECT password_hash FROM users WHERE username = {placeholder}',
        ('admin',)
    )
    admin_row = safe_row_to_dict(cursor.fetchone(), cursor)
    if not admin_row:
        return
    current_hash = admin_row.get('password_hash')
    if not current_hash or current_hash == 'TO_BE_SET':
        logger.warning("⚠️ 管理员账号：admin 尚未设置密码。")
        logger.warning("   请设置环境变量 ADMIN_DEFAULT_PASSWORD 或手动更新 users 表中的密码哈希。")


def init_db():
    """
    初始化数据库（首次运行时执行）
    
    功能：
        1. 创建 sms 表（存储招投标数据）
        2. 创建 metadata 表（存储元数据，如最后更新时间）
        3. 初始化最后更新时间
        4. 数据库迁移：为旧表添加新字段（source, keyword）
    
    支持 SQLite 和 MySQL
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 确定参数占位符和 SQL 语法
    if is_mysql():
        param_placeholder = '%s'
        auto_increment = 'INT AUTO_INCREMENT PRIMARY KEY'
        datetime_func = 'NOW()'
        text_type = 'TEXT'
        varchar_type = 'VARCHAR(255)'  # MySQL 中主键不能使用 TEXT，使用 VARCHAR
        varchar_long = 'VARCHAR(500)'  # 用于较长的字段，如 URL
        varchar_keyword = 'VARCHAR(200)'  # 用于关键词字段，支持 UNIQUE 约束
    else:
        param_placeholder = '?'
        auto_increment = 'INTEGER PRIMARY KEY AUTOINCREMENT'
        datetime_func = "datetime('now')"
        text_type = 'TEXT'
        varchar_type = 'TEXT'  # SQLite 中可以使用 TEXT 作为主键
        varchar_long = 'TEXT'  # SQLite 中所有文本都是 TEXT
        varchar_keyword = 'TEXT'  # SQLite 中可以使用 TEXT 作为 UNIQUE

    # 创建短信表 - 适配title, url, time, source, keyword字段
    # MySQL 中 url 使用 VARCHAR 以支持唯一索引
    if is_mysql():
        create_sms_sql = f'''
            CREATE TABLE IF NOT EXISTS sms (
                id {auto_increment},
                title {text_type} NOT NULL,
                url {varchar_long} NOT NULL,
                time {varchar_type} NOT NULL,
                source {varchar_type},
                keyword {varchar_keyword}
            )
        '''
    else:
        create_sms_sql = f'''
            CREATE TABLE IF NOT EXISTS sms (
                id {auto_increment},
                title {text_type} NOT NULL,
                url {text_type} NOT NULL,
                time {text_type} NOT NULL,
                source {text_type},
                keyword {text_type}
            )
        '''
    cursor.execute(create_sms_sql)

    # 检查并添加新字段（用于数据库迁移）
    if not check_column_exists(conn, 'sms', 'source'):
        try:
            source_type = varchar_type if is_mysql() else text_type
            cursor.execute(f'ALTER TABLE sms ADD COLUMN source {source_type}')
            logger.info("✓ 添加 source 字段成功")
        except Exception as e:
            logger.warning(f"添加 source 字段失败: {e}")
    
    if not check_column_exists(conn, 'sms', 'keyword'):
        try:
            keyword_type = varchar_keyword if is_mysql() else text_type
            cursor.execute(f'ALTER TABLE sms ADD COLUMN keyword {keyword_type}')
            logger.info("✓ 添加 keyword 字段成功")
        except Exception as e:
            logger.warning(f"添加 keyword 字段失败: {e}")

    # 创建元数据表（存储统计信息）
    create_metadata_sql = f'''
        CREATE TABLE IF NOT EXISTS metadata (
            `key` {varchar_type} PRIMARY KEY,
            value {text_type}
        )
    '''
    cursor.execute(create_metadata_sql)
    
    # 创建用户表
    if is_mysql():
        create_users_sql = '''
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(50) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL DEFAULT 'user',
                is_active TINYINT(1) NOT NULL DEFAULT 1,
                status VARCHAR(20) NOT NULL DEFAULT 'approved',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            )
        '''
    else:
        create_users_sql = f'''
            CREATE TABLE IF NOT EXISTS users (
                id {auto_increment},
                username {text_type} NOT NULL UNIQUE,
                password_hash {text_type} NOT NULL,
                role {text_type} NOT NULL DEFAULT 'user',
                is_active INTEGER NOT NULL DEFAULT 1,
                status {text_type} NOT NULL DEFAULT 'approved',
                created_at {text_type} NOT NULL DEFAULT ({datetime_func}),
                updated_at {text_type} NOT NULL DEFAULT ({datetime_func})
            )
        '''
    cursor.execute(create_users_sql)

    # 确保用户表中存在 status 列（审核状态：pending/approved/rejected）
    try:
        if not check_column_exists(conn, 'users', 'status'):
            if is_mysql():
                cursor.execute(
                    "ALTER TABLE users ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'approved'"
                )
            else:
                cursor.execute(
                    "ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'approved'"
                )
            conn.commit()
            logger.info("✓ 已为 users 表添加 status 列（审核状态）")
    except Exception as e:
        logger.warning(f"⚠ 无法为 users 表添加 status 列: {e}")

    username_index = 'idx_users_username_unique'
    if is_mysql():
        if not check_index_exists(conn, username_index, 'users'):
            try:
                cursor.execute(f'ALTER TABLE users ADD CONSTRAINT {username_index} UNIQUE (username)')
                conn.commit()
                logger.info("✓ 已创建 users.username 唯一约束")
            except Exception as e:
                logger.warning(f"⚠ 无法创建 users.username 唯一约束: {e}")
    else:
        cursor.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS {username_index} ON users(username)')
        conn.commit()
        logger.info("✓ 已确保 SQLite users.username 唯一索引存在")

    # 确保默认管理员账号存在
    cursor.execute(f'SELECT COUNT(*) FROM users WHERE username = {param_placeholder}', ('admin',))
    admin_count = extract_first_value(cursor.fetchone(), 0)
    if admin_count == 0:
        cursor.execute(
            f'INSERT INTO users (username, password_hash, role, is_active) VALUES ({param_placeholder}, {param_placeholder}, {param_placeholder}, 1)',
            ('admin', 'TO_BE_SET', 'admin')
        )
        conn.commit()
        logger.info("✓ 已创建默认管理员账号：admin / TO_BE_SET（请尽快设置密码）")

    # 创建用户关键词表（存储用户自定义的关键词）
    if is_mysql():
        # MySQL 中 keyword 使用 VARCHAR 以支持 UNIQUE 约束，datetime 使用 DATETIME 类型
        create_keywords_sql = f'''
            CREATE TABLE IF NOT EXISTS user_keywords (
                id {auto_increment},
                keyword {varchar_keyword} NOT NULL UNIQUE,
                enabled INTEGER DEFAULT 1,
                created_at DATETIME DEFAULT {datetime_func},
                updated_at DATETIME DEFAULT {datetime_func}
            )
        '''
    else:
        # SQLite 中 datetime 默认值语法
        create_keywords_sql = f'''
            CREATE TABLE IF NOT EXISTS user_keywords (
                id {auto_increment},
                keyword {text_type} NOT NULL UNIQUE,
                enabled INTEGER DEFAULT 1,
                created_at {text_type} DEFAULT ({datetime_func}),
                updated_at {text_type} DEFAULT ({datetime_func})
            )
        '''
    cursor.execute(create_keywords_sql)
    
    # 创建索引（MySQL 不支持 IF NOT EXISTS，需要先检查）
    if is_mysql():
        # MySQL 需要先检查索引是否存在
        if not check_index_exists(conn, 'idx_user_keywords_enabled', 'user_keywords'):
            cursor.execute('CREATE INDEX idx_user_keywords_enabled ON user_keywords(enabled)')
    else:
        # SQLite 支持 IF NOT EXISTS
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_keywords_enabled ON user_keywords(enabled)')

    # 初始化最后更新时间
    # 注意：key 是 MySQL 的保留字，需要使用反引号
    key_column = '`key`' if is_mysql() else 'key'
    cursor.execute(f'SELECT COUNT(*) FROM metadata WHERE {key_column} = {param_placeholder}', ('last_updated',))
    result = cursor.fetchone()
    # 处理不同的返回格式（DictCursor/Row 返回字典，普通游标返回元组）
    if result is not None:
        try:
            if isinstance(result, dict):
                count = list(result.values())[0]
            else:
                count = result[0]
        except (KeyError, IndexError, TypeError):
            count = 0
    else:
        count = 0  # 如果没有结果，视为0
    if count == 0:
        cursor.execute(f'INSERT INTO metadata ({key_column}, value) VALUES ({param_placeholder}, {param_placeholder})',
                       ('last_updated', '1970-01-01 00:00:00'))

    # 创建索引以提升查询性能
    # 优化策略：
    # 1. 单列索引：用于 WHERE 条件筛选
    # 2. 复合索引：用于多条件查询和排序（time + source, time + keyword）
    # 3. 前缀索引：用于 TEXT 类型的长字段（title）
    if is_mysql():
        # MySQL 需要先检查索引是否存在
        # 注意：对于 TEXT 类型的列，需要指定前缀长度
        indexes_to_create = [
            # 单列索引
            ('idx_time', 'sms', 'time', None),
            ('idx_source', 'sms', 'source', None),
            ('idx_keyword', 'sms', 'keyword', None),
            ('idx_title', 'sms', 'title', 255),  # TEXT 类型需要指定前缀长度
            # 复合索引：优化常见查询组合
            # time + source: 用于按时间和来源筛选
            ('idx_time_source', 'sms', 'time,source', None),
            # time + keyword: 用于按时间和关键词筛选
            ('idx_time_keyword', 'sms', 'time,keyword', None),
        ]
        for idx_name, table_name, column_name, prefix_length in indexes_to_create:
            if not check_index_exists(conn, idx_name, table_name):
                try:
                    if prefix_length:
                        # TEXT 类型使用前缀索引
                        cursor.execute(f'CREATE INDEX {idx_name} ON {table_name}({column_name}({prefix_length}))')
                    else:
                        # 普通索引或复合索引
                        cursor.execute(f'CREATE INDEX {idx_name} ON {table_name}({column_name})')
                    logger.debug(f"✓ 创建索引: {idx_name}")
                except Exception as e:
                    logger.warning(f"创建索引 {idx_name} 失败: {e}")
    else:
        # SQLite 支持 IF NOT EXISTS
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_time ON sms(time)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_source ON sms(source)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_keyword ON sms(keyword)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_title ON sms(title)')
        # SQLite 复合索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_time_source ON sms(time, source)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_time_keyword ON sms(time, keyword)')
    
    # 创建URL唯一索引，防止重复数据
    if not check_index_exists(conn, 'idx_url_unique', 'sms'):
        # 索引不存在，先清理可能的重复数据
        logger.info("检查并清理URL重复数据...")
        if is_mysql():
            # MySQL 不允许在 DELETE 中使用同一个表的子查询，需要使用临时表或 JOIN
            # 方法：使用 JOIN 语法
            cursor.execute('''
                DELETE s1 FROM sms s1
                INNER JOIN (
                    SELECT url, MIN(id) as min_id
                    FROM sms
                    GROUP BY url
                ) s2 ON s1.url = s2.url
                WHERE s1.id != s2.min_id
            ''')
        else:
            # SQLite 支持直接使用子查询
            cursor.execute('''
                DELETE FROM sms 
                WHERE id NOT IN (
                    SELECT MIN(id) FROM sms GROUP BY url
                )
            ''')
        deleted_count = cursor.rowcount
        if deleted_count > 0:
            logger.info(f"清理了 {deleted_count} 条重复数据")
        conn.commit()
        
        # 尝试创建唯一索引
        try:
            cursor.execute('CREATE UNIQUE INDEX idx_url_unique ON sms(url)')
            logger.info("✓ URL唯一索引创建成功")
        except Exception as e:
            # 如果仍有重复数据或其他错误，记录警告但不阻止启动
            logger.warning(f"⚠ 无法创建URL唯一索引: {e}，将在导入时去重")
    else:
        logger.info("✓ URL唯一索引已存在")

    # 创建迁移管理表（如果不存在）
    try:
        from utils.migration_manager import ensure_migrations_table
        ensure_migrations_table()
    except Exception as e:
        logger.warning(f"创建迁移管理表失败: {e}，迁移功能可能不可用")
    
    conn.commit()
    logger.info(f"✓ 数据库初始化完成（使用 {get_db_type().upper()}）")
    maybe_initialize_admin_password()
    warn_if_admin_password_missing()


def update_last_updated_from_db():
    """
    更新最后更新时间为当前时间（精确到秒）
    
    功能：
        - 将 metadata 表中的 last_updated 值更新为当前时间
        - 如果记录不存在，则创建新记录
        - 使用当前时间（精确到秒）作为最后更新时间
    
    Returns:
        Optional[str]: 更新后的时间字符串（格式：YYYY-MM-DD HH:MM:SS），
                       如果更新失败则返回 None
    
    注意：
        - 确保 metadata 表存在（如果不存在会自动创建）
        - 支持 MySQL 和 SQLite 数据库
    """
    try:
        # 确保 metadata 表存在
        ensure_metadata_table_exists()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        key_column = '`key`' if is_mysql() else 'key'
        
        # 使用中国时区当前时间（精确到秒）作为最后更新时间
        now = get_china_time_str()
        
        # 先尝试更新，如果记录不存在则插入
        cursor.execute(
            f'UPDATE metadata SET value = {placeholder} WHERE {key_column} = {placeholder}',
            (now, 'last_updated')
        )
        
        # 如果更新没有影响任何行，则插入新记录
        if cursor.rowcount == 0:
            if is_mysql():
                cursor.execute(
                    f'INSERT INTO metadata ({key_column}, value) VALUES ({placeholder}, {placeholder}) '
                    f'ON DUPLICATE KEY UPDATE value = {placeholder}',
                    ('last_updated', now, now)
                )
            else:
                cursor.execute(
                    f'INSERT OR REPLACE INTO metadata ({key_column}, value) VALUES ({placeholder}, {placeholder})',
                    ('last_updated', now)
                )
        
        conn.commit()
        logger.debug(f"已更新最后更新时间为: {now}")
        return now
    except Exception as e:
        logger.warning(f"更新最后更新时间失败: {e}")
    
    return None


# 使用模块级变量缓存表存在状态，避免重复检查
_metadata_table_checked = False
_metadata_table_exists = False


def ensure_metadata_table_exists():
    """
    确保 metadata 表存在，如果不存在则创建
    
    功能：
        - 检查 metadata 表是否存在
        - 如果不存在，创建表结构
        - 使用模块级缓存避免重复检查
    
    表结构：
        - key (VARCHAR/TEXT PRIMARY KEY): 键名
        - value (TEXT): 值
    
    注意：
        - 使用模块级变量缓存检查结果，避免重复查询
        - 支持 MySQL 和 SQLite 数据库
        - 如果创建失败，会记录警告但不抛出异常
    """
    global _metadata_table_checked, _metadata_table_exists
    
    # 如果已经检查过且表存在，直接返回
    if _metadata_table_checked and _metadata_table_exists:
        return
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 检查表是否存在
        if is_mysql():
            cursor.execute("""
                SELECT COUNT(*) 
                FROM information_schema.TABLES 
                WHERE TABLE_SCHEMA = DATABASE()
                AND TABLE_NAME = 'metadata'
            """)
        else:
            cursor.execute("""
                SELECT name 
                FROM sqlite_master 
                WHERE type='table' AND name='metadata'
            """)
        
        result = cursor.fetchone()
        table_exists = False
        
        if result is not None:
            if is_mysql():
                table_exists = result[0] > 0 if isinstance(result, (list, tuple)) else list(result.values())[0] > 0
            else:
                table_exists = bool(result)
        
        _metadata_table_exists = table_exists
        _metadata_table_checked = True
        
        if not table_exists:
            # 创建 metadata 表
            if is_mysql():
                create_sql = """
                    CREATE TABLE IF NOT EXISTS metadata (
                        `key` VARCHAR(255) PRIMARY KEY COMMENT '键名',
                        value TEXT COMMENT '值'
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            else:
                create_sql = """
                    CREATE TABLE IF NOT EXISTS metadata (
                        key TEXT PRIMARY KEY,
                        value TEXT
                    )
                """
            cursor.execute(create_sql)
            conn.commit()
            _metadata_table_exists = True
            logger.info("✓ metadata 表已创建")
    except Exception as e:
        logger.warning(f"检查/创建 metadata 表失败: {e}")
        _metadata_table_checked = True  # 即使失败也标记为已检查，避免重复尝试


def get_last_updated_time() -> str:
    """
    获取最后更新时间
    
    从 metadata 表中查询最后更新时间，用于在界面上显示数据最后更新时间。
    
    Returns:
        str: 最后更新时间字符串（格式：YYYY-MM-DD HH:MM:SS），
             如果查询失败或记录不存在则返回 '未知'
    
    处理逻辑：
        - 确保 metadata 表存在
        - 查询 key='last_updated' 的记录
        - 兼容不同的游标返回格式（DictCursor vs 普通游标）
        - 如果查询失败，返回默认值 '未知'
    
    注意：
        - 使用 try-except 完全包裹，避免任何可能的异常
        - 支持多种返回格式的兼容处理
    """
    try:
        # 确保 metadata 表存在
        ensure_metadata_table_exists()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        # key 是 MySQL 的保留字，需要使用反引号
        key_column = '`key`' if is_mysql() else 'key'
        cursor.execute(f'SELECT value FROM metadata WHERE {key_column} = {placeholder}', ('last_updated',))
        result = cursor.fetchone()
    except Exception as e:
        # 如果表不存在或查询失败，返回默认值
        logger.debug(f"获取最后更新时间失败（表可能不存在）: {e}")
        return '未知'
    
    # 处理不同的返回格式（DictCursor/Row 返回字典，普通游标返回元组）
    # 使用 try-except 完全包裹，避免任何可能的异常
    try:
        # 检查 result 是否为 None（使用 is None 避免触发对象的 __bool__ 方法）
        if result is None:
            return '未知'
        
        # 优先尝试字典方式访问（DictCursor）
        try:
            if hasattr(result, 'get'):
                value = result.get('value')
                if value is not None:
                    return str(value)
        except Exception:
            pass
        
        # 尝试直接字典键访问
        try:
            if isinstance(result, dict):
                value = result.get('value')
                if value is not None:
                    return str(value)
        except Exception:
            pass
        
        # 尝试序列索引访问（普通游标）
        try:
            if isinstance(result, (list, tuple)):
                if len(result) > 0:
                    value = result[0]
                    if value is not None:
                        return str(value)
        except Exception:
            pass
        
        # 最后尝试直接索引访问（兼容各种 Row 对象）
        try:
            value = result['value']
            if value is not None:
                return str(value)
        except (KeyError, TypeError):
            try:
                value = result[0]
                if value is not None:
                    return str(value)
            except (KeyError, IndexError, TypeError):
                pass
        
        # 所有方式都失败，返回默认值
        return '未知'
    except Exception as e:
        # 如果发生任何未预期的异常，记录并返回默认值
        logger.warning(f"获取最后更新时间失败: {e}, result类型: {type(result)}")
        return '未知'

