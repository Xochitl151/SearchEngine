"""
数据库抽象层 - 支持 SQLite 和 MySQL
通过环境变量配置数据库类型和连接参数
支持 MySQL 连接池，提高性能和稳定性
"""
import os
import threading
from typing import Optional, Any, Union, Type
import logging
import time
import sqlite3

logger = logging.getLogger(__name__)

# 导入数据库异常类（支持 SQLite 和 MySQL）
try:
    import pymysql.err
    MySQLIntegrityError = pymysql.err.IntegrityError
except ImportError:
    try:
        import MySQLdb  # type: ignore[reportMissingModuleSource]  # 可选依赖，已处理 ImportError
        MySQLIntegrityError = MySQLdb.IntegrityError
    except ImportError:
        MySQLIntegrityError = None

# 数据库连接池（线程本地存储）
_db_connection = threading.local()

# MySQL 连接池（全局单例）
_mysql_pool: Optional[Any] = None
_mysql_pool_lock = threading.Lock()

# 数据库类型：'sqlite' 或 'mysql'
DB_TYPE = os.getenv('DB_TYPE', 'sqlite').lower()

# MySQL 连接参数
MYSQL_CONFIG = {
    'host': os.getenv('MYSQL_HOST', 'localhost'),
    'port': int(os.getenv('MYSQL_PORT', '3306')),
    'user': os.getenv('MYSQL_USER', 'root'),
    'password': os.getenv('MYSQL_PASSWORD', ''),
    'database': os.getenv('MYSQL_DATABASE', 'searchengine'),
    'charset': os.getenv('MYSQL_CHARSET', 'utf8mb4'),
    'autocommit': False,
    'connect_timeout': 20,
}

# MySQL 连接池配置
MYSQL_POOL_SIZE = int(os.getenv('MYSQL_POOL_SIZE', '10'))  # 连接池大小，默认10
MYSQL_POOL_MAX_OVERFLOW = int(os.getenv('MYSQL_POOL_MAX_OVERFLOW', '5'))  # 最大溢出连接数
MYSQL_POOL_TIMEOUT = int(os.getenv('MYSQL_POOL_TIMEOUT', '30'))  # 获取连接超时时间（秒）

# MySQL 连接健康检查配置
MYSQL_PING_INTERVAL = int(os.getenv('MYSQL_PING_INTERVAL', '300'))  # 5分钟检查一次连接健康

# SQLite 配置
SQLITE_PATH = os.getenv('DATABASE_PATH', 'data/sms.db')


def get_db_connection():
    """
    获取数据库连接（使用线程本地存储，每个线程复用同一个连接）
    
    支持 SQLite 和 MySQL，通过环境变量 DB_TYPE 切换
    
    Returns:
        数据库连接对象（sqlite3.Connection 或 pymysql.Connection）
    """
    # 如果当前线程已有连接，直接返回
    if hasattr(_db_connection, 'conn'):
        return _db_connection.conn
    
    if DB_TYPE == 'mysql':
        return _get_mysql_connection()
    else:
        return _get_sqlite_connection()


def _get_sqlite_connection():
    """获取 SQLite 连接"""
    import sqlite3
    from pathlib import Path
    
    # 确保数据库目录存在
    db_path = Path(SQLITE_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 创建新连接
    conn = sqlite3.connect(
        str(db_path),
        check_same_thread=False,
        timeout=20.0
    )
    
    # 配置 SQLite 性能参数
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=NORMAL')
    conn.execute('PRAGMA cache_size=-64000')
    conn.execute('PRAGMA temp_store=MEMORY')
    conn.execute('PRAGMA mmap_size=268435456')
    
    # 设置 Row 工厂模式（返回字典格式）
    conn.row_factory = sqlite3.Row
    
    # 保存到线程本地存储
    _db_connection.conn = conn
    _db_connection.db_type = 'sqlite'
    
    return conn


def _check_mysql_connection(conn):
    """
    检查 MySQL 连接是否健康
    
    Args:
        conn: MySQL 连接对象
        
    Returns:
        bool: 连接是否健康
    """
    try:
        # 使用 ping() 方法检查连接（pymysql 支持）
        if hasattr(conn, 'ping'):
            conn.ping(reconnect=False)
            return True
        else:
            # 如果没有 ping 方法，执行简单查询
            cursor = conn.cursor()
            cursor.execute('SELECT 1')
            cursor.close()
            return True
    except Exception as e:
        logger.debug(f"MySQL 连接健康检查失败: {e}")
        return False


def _init_mysql_pool():
    """
    初始化 MySQL 连接池（全局单例）
    
    使用 DBUtils.PooledDB 实现真正的连接池（如果可用）
    否则回退到单连接模式
    支持连接复用、连接数限制、自动重连等功能
    """
    global _mysql_pool
    
    if _mysql_pool is not None:
        return _mysql_pool
    
    with _mysql_pool_lock:
        # 双重检查，避免重复初始化
        if _mysql_pool is not None:
            return _mysql_pool
        
        # 尝试使用 DBUtils 连接池（推荐）
        # 注意：PyPI 包名为 "DBUtils"，但实际导入模块通常为 "dbutils"
        # 这里同时兼容两种写法，避免因大小写差异导致导入失败
        try:
            try:
                from DBUtils.PooledDB import PooledDB  # 一些环境下的旧写法
            except ImportError:  # pragma: no cover - 兼容分支
                from dbutils.pooled_db import PooledDB  # PyPI 官方推荐写法

            import pymysql
            from pymysql.cursors import DictCursor
            
            # 创建连接池配置
            pool_config = {
                'creator': pymysql,
                'mincached': 1,  # 初始连接数
                'maxcached': MYSQL_POOL_SIZE,  # 最大缓存连接数
                'maxconnections': MYSQL_POOL_SIZE + MYSQL_POOL_MAX_OVERFLOW,  # 最大连接数
                'blocking': True,  # 连接池满时是否阻塞等待
                'maxusage': None,  # 连接最大使用次数，None表示无限制
                'setsession': [],  # 连接建立后执行的SQL语句
                'ping': 1,  # 每次使用连接前ping，确保连接有效
                'host': MYSQL_CONFIG['host'],
                'port': MYSQL_CONFIG['port'],
                'user': MYSQL_CONFIG['user'],
                'password': MYSQL_CONFIG['password'],
                'database': MYSQL_CONFIG['database'],
                'charset': MYSQL_CONFIG['charset'],
                'cursorclass': DictCursor,
                'autocommit': False,
                'connect_timeout': MYSQL_CONFIG['connect_timeout'],
            }
            
            # 确保数据库存在
            database_name = MYSQL_CONFIG['database']
            try:
                # 先测试连接，确保数据库存在
                test_conn = pymysql.connect(
                    host=MYSQL_CONFIG['host'],
                    port=MYSQL_CONFIG['port'],
                    user=MYSQL_CONFIG['user'],
                    password=MYSQL_CONFIG['password'],
                    database=database_name,
                    charset=MYSQL_CONFIG['charset'],
                    cursorclass=DictCursor,
                    connect_timeout=MYSQL_CONFIG['connect_timeout'],
                )
                test_conn.close()
            except Exception as e:
                error_msg = str(e).lower()
                if 'unknown database' in error_msg or '1049' in error_msg:
                    logger.info(f"数据库 '{database_name}' 不存在，正在自动创建...")
                    # 创建数据库
                    server_conn = pymysql.connect(
                        host=MYSQL_CONFIG['host'],
                        port=MYSQL_CONFIG['port'],
                        user=MYSQL_CONFIG['user'],
                        password=MYSQL_CONFIG['password'],
                        charset=MYSQL_CONFIG['charset'],
                        connect_timeout=MYSQL_CONFIG['connect_timeout'],
                    )
                    cursor = server_conn.cursor()
                    charset = MYSQL_CONFIG.get('charset', 'utf8mb4')
                    cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{database_name}` CHARACTER SET {charset} COLLATE {charset}_unicode_ci")
                    server_conn.commit()
                    cursor.close()
                    server_conn.close()
                    logger.info(f"✓ 数据库 '{database_name}' 创建成功")
                else:
                    raise
            
            # 创建连接池
            _mysql_pool = PooledDB(**pool_config)
            
            logger.info(f"✓ MySQL 连接池初始化成功 (DBUtils): 池大小={MYSQL_POOL_SIZE}, 最大连接数={MYSQL_POOL_SIZE + MYSQL_POOL_MAX_OVERFLOW}")
            return _mysql_pool
            
        except ImportError:
            # DBUtils 不可用，尝试使用 pymysql 内置连接池（如果支持）
            try:
                import pymysql
                # pymysql 1.0.0+ 可能支持连接池，但需要检查
                if hasattr(pymysql, 'pooling'):
                    logger.warning("pymysql 连接池需要 DBUtils，请安装: pip install DBUtils")
                else:
                    logger.warning("MySQL 连接池需要 DBUtils，回退到单连接模式。建议安装: pip install DBUtils")
            except ImportError:
                pass
            return None
        except Exception as e:
            logger.error(f"初始化 MySQL 连接池失败: {e}")
            logger.warning("回退到单连接模式")
            return None


def _get_mysql_connection():
    """
    从连接池获取 MySQL 连接，如果连接池不可用则创建新连接
    
    支持连接健康检查和自动重连
    """
    global _mysql_pool
    
    # 尝试使用连接池
    if _mysql_pool is None:
        _init_mysql_pool()
    
    # 如果连接池初始化成功，从池中获取连接
    if _mysql_pool is not None:
        try:
            # DBUtils 连接池会自动管理连接的获取和释放
            conn = _mysql_pool.connection()
            # 连接池已经处理了连接健康检查（通过ping参数）
            return conn
        except Exception as e:
            logger.warning(f"从连接池获取连接失败: {e}，回退到单连接模式")
            # 连接池失败，回退到单连接模式
    
    # 回退到单连接模式（原有逻辑）
    try:
        import pymysql
        from pymysql.cursors import DictCursor
        mysql = pymysql
        use_dict_cursor = True
    except ImportError:
        try:
            import MySQLdb as mysql  # type: ignore[reportMissingModuleSource]  # 可选依赖，已处理 ImportError
            use_dict_cursor = False
        except ImportError:
            raise ImportError(
                "MySQL 驱动未安装。请运行: pip install pymysql\n"
                "或者: pip install mysqlclient"
            )
    
    # 检查线程本地存储中是否已有连接，如果有则检查健康状态
    if hasattr(_db_connection, 'conn') and hasattr(_db_connection, 'last_ping_time'):
        last_ping = _db_connection.last_ping_time
        # 如果距离上次检查超过配置的时间，重新检查连接健康
        if time.time() - last_ping > MYSQL_PING_INTERVAL:
            if not _check_mysql_connection(_db_connection.conn):
                # 连接不健康，关闭并重新创建
                try:
                    _db_connection.conn.close()
                except:
                    pass
                # 清除连接，下面会重新创建
                delattr(_db_connection, 'conn')
                if hasattr(_db_connection, 'last_ping_time'):
                    delattr(_db_connection, 'last_ping_time')
            else:
                # 连接健康，更新检查时间
                _db_connection.last_ping_time = time.time()
                return _db_connection.conn
        else:
            # 连接还在有效期内，直接返回
            return _db_connection.conn
    
    # 创建 MySQL 连接配置（移除 autocommit，因为我们在代码中手动控制）
    mysql_config = MYSQL_CONFIG.copy()
    database_name = mysql_config.pop('database')  # 先移除 database，用于连接服务器
    mysql_config.pop('autocommit', None)
    
    try:
        # 尝试连接到指定数据库
        if use_dict_cursor:
            conn = mysql.connect(cursorclass=DictCursor, database=database_name, **mysql_config)
        else:
            conn = mysql.connect(database=database_name, **mysql_config)
    except Exception as e:
        error_msg = str(e).lower()
        # 如果错误是数据库不存在，尝试创建数据库
        if 'unknown database' in error_msg or '1049' in error_msg:
            logger.info(f"数据库 '{database_name}' 不存在，正在自动创建...")
            try:
                # 连接到 MySQL 服务器（不指定数据库）
                if use_dict_cursor:
                    server_conn = mysql.connect(cursorclass=DictCursor, **mysql_config)
                else:
                    server_conn = mysql.connect(**mysql_config)
                
                cursor = server_conn.cursor()
                # 创建数据库
                charset = MYSQL_CONFIG.get('charset', 'utf8mb4')
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{database_name}` CHARACTER SET {charset} COLLATE {charset}_unicode_ci")
                server_conn.commit()
                cursor.close()
                server_conn.close()
                
                logger.info(f"✓ 数据库 '{database_name}' 创建成功")
                
                # 重新连接到新创建的数据库
                if use_dict_cursor:
                    conn = mysql.connect(cursorclass=DictCursor, database=database_name, **mysql_config)
                else:
                    conn = mysql.connect(database=database_name, **mysql_config)
            except Exception as create_error:
                logger.error(f"创建数据库失败: {create_error}")
                raise Exception(f"无法创建数据库 '{database_name}': {create_error}")
        else:
            # 其他错误直接抛出
            raise
    
    # 设置字符集
    if hasattr(conn, 'set_charset'):
        conn.set_charset(MYSQL_CONFIG['charset'])
    elif hasattr(conn, 'charset'):
        conn.charset = MYSQL_CONFIG['charset']
    
    # 保存到线程本地存储
    _db_connection.conn = conn
    _db_connection.db_type = 'mysql'
    _db_connection.last_ping_time = time.time()  # 记录连接创建/检查时间
    
    logger.debug(f"✓ MySQL 连接成功: {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{database_name}")
    
    return conn


def close_db_connection(error=None):
    """
    关闭数据库连接（Flask teardown回调）
    
    注意：
    - 对于 MySQL 连接池：连接会返回到池中，不会真正关闭
    - 对于 SQLite 或单连接模式：连接会被关闭
    - 只有在请求结束时才执行此操作
    - 改进异常处理，确保连接正确回收，避免资源泄漏
    
    Args:
        error: 如果有错误发生，会传入错误对象
    """
    if not hasattr(_db_connection, 'conn'):
        return
    
    conn = _db_connection.conn
    conn_closed = False
    
    try:
        # 对于 MySQL 连接池，连接会自动返回到池中
        # 对于单连接模式或 SQLite，需要手动关闭
        if hasattr(_db_connection, 'db_type') and _db_connection.db_type == 'mysql':
            # 检查是否是从连接池获取的连接
            if _mysql_pool is not None:
                # DBUtils 连接池模式：连接会自动返回到池中
                # 需要手动关闭，DBUtils 会处理连接的归还
                try:
                    # 检查连接是否健康
                    if _check_mysql_connection(conn):
                        conn.close()  # DBUtils 会处理连接的归还
                        conn_closed = True
                    else:
                        logger.warning("MySQL 连接不健康，强制关闭")
                        try:
                            conn.close()
                            conn_closed = True
                        except Exception:
                            # 连接可能已经关闭，忽略错误
                            pass
                except Exception as e:
                    logger.warning(f"关闭 MySQL 连接池连接时出错: {e}")
                    # 尝试强制关闭
                    try:
                        conn.close()
                        conn_closed = True
                    except Exception:
                        pass
            else:
                # 单连接模式：需要手动关闭
                try:
                    if not _check_mysql_connection(conn):
                        logger.warning("MySQL 连接不健康，关闭连接")
                    conn.close()
                    conn_closed = True
                except Exception as e:
                    logger.warning(f"关闭 MySQL 单连接时出错: {e}")
        else:
            # SQLite 或其他，直接关闭
            try:
                # 如果有未提交的事务，尝试回滚
                try:
                    conn.rollback()
                except Exception:
                    # SQLite 可能不支持 rollback，忽略
                    pass
                conn.close()
                conn_closed = True
            except Exception as e:
                logger.warning(f"关闭 SQLite 连接时出错: {e}")
    except Exception as e:
        logger.error(f"关闭数据库连接时发生未预期的错误: {e}", exc_info=True)
    finally:
        # 清理线程本地存储，确保资源释放
        try:
            if hasattr(_db_connection, 'conn'):
                delattr(_db_connection, 'conn')
            if hasattr(_db_connection, 'db_type'):
                delattr(_db_connection, 'db_type')
            if hasattr(_db_connection, 'last_ping_time'):
                delattr(_db_connection, 'last_ping_time')
        except Exception as e:
            logger.warning(f"清理线程本地存储时出错: {e}")
        
        # 如果连接未正确关闭，记录警告
        if not conn_closed:
            logger.warning("数据库连接可能未正确关闭，存在资源泄漏风险")


def get_db_type() -> str:
    """获取当前数据库类型"""
    return getattr(_db_connection, 'db_type', DB_TYPE)


def is_mysql() -> bool:
    """判断是否使用 MySQL"""
    return get_db_type() == 'mysql'


def is_sqlite() -> bool:
    """判断是否使用 SQLite"""
    return get_db_type() == 'sqlite'


def adapt_sql_for_db(sql: str) -> str:
    """
    将 SQL 语句适配到当前数据库类型
    
    Args:
        sql: 原始 SQL 语句（SQLite 格式）
    
    Returns:
        适配后的 SQL 语句
    """
    if is_mysql():
        # SQLite -> MySQL 转换
        # AUTOINCREMENT -> AUTO_INCREMENT
        sql = sql.replace('INTEGER PRIMARY KEY AUTOINCREMENT', 'INT AUTO_INCREMENT PRIMARY KEY')
        sql = sql.replace('AUTOINCREMENT', 'AUTO_INCREMENT')
        # TEXT -> VARCHAR(500) 或 TEXT（根据上下文）
        # 这里保持 TEXT，MySQL 也支持
        # datetime('now') -> NOW()
        sql = sql.replace("datetime('now')", "NOW()")
        # 参数占位符 ? -> %s
        sql = sql.replace('?', '%s')
    else:
        # SQLite 格式，保持原样
        pass
    
    return sql


def check_column_exists(conn, table_name: str, column_name: str) -> bool:
    """
    检查表中是否存在指定列
    
    Args:
        conn: 数据库连接
        table_name: 表名
        column_name: 列名
    
    Returns:
        bool: 列是否存在
    """
    cursor = conn.cursor()
    
    try:
        if is_mysql():
            cursor.execute("""
                SELECT COUNT(*) 
                FROM information_schema.COLUMNS 
                WHERE TABLE_SCHEMA = %s 
                AND TABLE_NAME = %s 
                AND COLUMN_NAME = %s
            """, (MYSQL_CONFIG['database'], table_name, column_name))
        else:
            cursor.execute("""
                SELECT COUNT(*) 
                FROM pragma_table_info(?)
                WHERE name = ?
            """, (table_name, column_name))
        
        result = cursor.fetchone()
        # 处理不同的返回格式
        if result:
            if isinstance(result, dict):
                count = list(result.values())[0]
            else:
                count = result[0]
            return count > 0
        return False
    except Exception as e:
        logger.warning(f"检查列是否存在时出错: {e}")
        return False


def check_index_exists(conn, index_name: str, table_name: Optional[str] = None) -> bool:
    """
    检查索引是否存在
    
    Args:
        conn: 数据库连接
        index_name: 索引名
        table_name: 表名（MySQL 需要，SQLite 可选）
    
    Returns:
        bool: 索引是否存在
    """
    cursor = conn.cursor()
    
    try:
        if is_mysql():
            if table_name:
                cursor.execute("""
                    SELECT COUNT(*) 
                    FROM information_schema.STATISTICS 
                    WHERE TABLE_SCHEMA = %s 
                    AND TABLE_NAME = %s
                    AND INDEX_NAME = %s
                """, (MYSQL_CONFIG['database'], table_name, index_name))
            else:
                # 如果没有指定表名，检查所有表
                cursor.execute("""
                    SELECT COUNT(*) 
                    FROM information_schema.STATISTICS 
                    WHERE TABLE_SCHEMA = %s 
                    AND INDEX_NAME = %s
                """, (MYSQL_CONFIG['database'], index_name))
        else:
            cursor.execute("""
                SELECT name 
                FROM sqlite_master 
                WHERE type='index' AND name=?
            """, (index_name,))
        
        result = cursor.fetchone()
        if result:
            if isinstance(result, dict):
                count = list(result.values())[0]
            else:
                count = result[0]
            return count > 0
        return False
    except Exception as e:
        logger.warning(f"检查索引是否存在时出错: {e}")
        return False


def check_table_exists(conn, table_name: str) -> bool:
    """
    检查表是否存在
    
    Args:
        conn: 数据库连接
        table_name: 表名
    
    Returns:
        bool: 表是否存在
    """
    cursor = conn.cursor()
    
    if is_mysql():
        cursor.execute("""
            SELECT COUNT(*) 
            FROM information_schema.TABLES 
            WHERE TABLE_SCHEMA = %s 
            AND TABLE_NAME = %s
        """, (MYSQL_CONFIG['database'], table_name))
    else:
        cursor.execute("""
            SELECT name 
            FROM sqlite_master 
            WHERE type='table' AND name=?
        """, (table_name,))
    
    result = cursor.fetchone()
    if result is not None:
        try:
            if isinstance(result, dict):
                value = list(result.values())[0]
            else:
                value = result[0]
            return value > 0
        except (KeyError, IndexError, TypeError):
            return False
    return False


def get_param_placeholder() -> str:
    """
    获取当前数据库的参数占位符
    
    Returns:
        str: '?' for SQLite, '%s' for MySQL
    """
    return '%s' if is_mysql() else '?'


def get_integrity_error() -> Type[Exception]:
    """
    获取数据库完整性错误异常类
    
    根据当前数据库类型返回相应的完整性错误异常类：
    - SQLite: sqlite3.IntegrityError
    - MySQL: pymysql.err.IntegrityError 或 MySQLdb.IntegrityError
    - 如果 MySQL 驱动不可用，返回通用 Exception
    
    Returns:
        Type[Exception]: 完整性错误异常类
    """
    if is_mysql():
        if MySQLIntegrityError:
            return MySQLIntegrityError
        else:
            # 如果没有 MySQL 驱动，返回通用异常
            return Exception
    else:
        return sqlite3.IntegrityError


def execute_sql(cursor, sql: str, params: Optional[tuple] = None):
    """
    执行 SQL 语句，自动适配参数占位符
    
    Args:
        cursor: 数据库游标
        sql: SQL 语句（可以使用 ? 占位符，会自动转换）
        params: 参数元组
    
    Returns:
        执行结果
    """
    if is_mysql() and '?' in sql:
        # 将 SQLite 的 ? 占位符转换为 MySQL 的 %s
        sql = sql.replace('?', '%s')
    
    if params:
        return cursor.execute(sql, params)
    else:
        return cursor.execute(sql)


class DatabaseContext:
    """
    数据库操作上下文管理器
    自动管理数据库连接和游标，确保资源正确释放
    
    使用示例:
        with DatabaseContext() as (conn, cursor):
            cursor.execute('SELECT * FROM sms')
            results = cursor.fetchall()
            conn.commit()
    """
    
    def __init__(self, autocommit: bool = False):
        """
        初始化数据库上下文管理器
        
        Args:
            autocommit: 是否自动提交事务（默认 False，需要手动 commit）
        """
        self.conn = None
        self.cursor = None
        self.autocommit = autocommit
        self._should_close_cursor = False
    
    def __enter__(self):
        """进入上下文，获取连接和游标"""
        try:
            self.conn = get_db_connection()
            self.cursor = self.conn.cursor()
            self._should_close_cursor = True
            return (self.conn, self.cursor)
        except Exception as e:
            # 如果获取连接或游标失败，确保清理
            self._cleanup()
            logger.error(f"获取数据库连接或游标失败: {e}")
            raise
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文，清理资源"""
        try:
            # 如果有异常且未提交，尝试回滚
            if exc_type is not None:
                try:
                    if self.conn:
                        self.conn.rollback()
                        logger.debug("事务已回滚（发生异常）")
                except Exception as rollback_error:
                    logger.warning(f"回滚事务失败: {rollback_error}")
            
            # 如果设置了自动提交且没有异常，自动提交
            if self.autocommit and exc_type is None:
                try:
                    if self.conn:
                        self.conn.commit()
                        logger.debug("事务已自动提交")
                except Exception as commit_error:
                    logger.warning(f"自动提交事务失败: {commit_error}")
                    # 提交失败时尝试回滚
                    try:
                        if self.conn:
                            self.conn.rollback()
                    except Exception:
                        pass
        finally:
            # 确保清理游标和连接
            self._cleanup()
        
        # 不捕获异常，让异常继续传播
        return False
    
    def _cleanup(self):
        """清理游标和连接资源"""
        # 关闭游标
        if self._should_close_cursor and self.cursor:
            try:
                self.cursor.close()
            except Exception as e:
                logger.warning(f"关闭游标失败: {e}")
            finally:
                self.cursor = None
                self._should_close_cursor = False
        
        # 注意：连接由 Flask 的 teardown_appcontext 自动管理
        # 这里不需要手动关闭连接，避免干扰连接池管理
        self.conn = None
