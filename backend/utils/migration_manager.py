"""
数据库迁移管理模块
提供数据库版本管理、迁移执行、备份和回滚功能

功能：
- 数据库版本管理（使用 schema_migrations 表）
- 自动执行迁移脚本
- 数据备份机制
- 迁移回滚支持
- 迁移脚本模板生成
"""
import os
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import json

from utils.db import (
    get_db_connection,
    is_mysql,
    is_sqlite,
    get_param_placeholder,
    check_table_exists,
    DatabaseContext,
)
from utils.common import safe_row_to_dict, extract_first_value

logger = logging.getLogger(__name__)

# 迁移脚本目录
MIGRATIONS_DIR = Path(__file__).parent.parent.parent / 'migrations'
MIGRATIONS_UP_DIR = MIGRATIONS_DIR / 'up'
MIGRATIONS_DOWN_DIR = MIGRATIONS_DIR / 'down'
BACKUP_DIR = Path(__file__).parent.parent.parent / 'backups'


def ensure_migrations_table():
    """
    确保 schema_migrations 表存在
    
    表结构：
    - version: 迁移版本号（主键）
    - name: 迁移脚本名称
    - applied_at: 应用时间
    - checksum: 迁移脚本的校验和（用于验证）
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if not check_table_exists(conn, 'schema_migrations'):
        if is_mysql():
            create_sql = """
                CREATE TABLE schema_migrations (
                    version VARCHAR(50) PRIMARY KEY COMMENT '迁移版本号',
                    name VARCHAR(255) NOT NULL COMMENT '迁移脚本名称',
                    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '应用时间',
                    checksum VARCHAR(64) COMMENT '迁移脚本校验和',
                    INDEX idx_applied_at (applied_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        else:
            create_sql = """
                CREATE TABLE schema_migrations (
                    version TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL DEFAULT (datetime('now')),
                    checksum TEXT
                )
            """
        cursor.execute(create_sql)
        conn.commit()
        logger.info("✓ schema_migrations 表已创建")


def get_applied_migrations() -> List[Dict[str, str]]:
    """
    获取已应用的迁移列表
    
    Returns:
        List[Dict]: 已应用的迁移列表，按版本号排序
    """
    ensure_migrations_table()
    conn = get_db_connection()
    cursor = conn.cursor()
    placeholder = get_param_placeholder()
    
    cursor.execute(
        f'SELECT version, name, applied_at, checksum FROM schema_migrations ORDER BY version',
    )
    
    results = []
    for row in cursor.fetchall():
        row_dict = safe_row_to_dict(row, cursor)
        if row_dict:
            results.append(row_dict)
    
    return results


def get_migration_files() -> List[Tuple[str, Path, Path]]:
    """
    获取所有迁移脚本文件
    
    Returns:
        List[Tuple[version, up_file, down_file]]: 迁移文件列表，按版本号排序
    """
    if not MIGRATIONS_UP_DIR.exists():
        MIGRATIONS_UP_DIR.mkdir(parents=True, exist_ok=True)
    if not MIGRATIONS_DOWN_DIR.exists():
        MIGRATIONS_DOWN_DIR.mkdir(parents=True, exist_ok=True)
    
    migrations = []
    for up_file in sorted(MIGRATIONS_UP_DIR.glob('*.sql')):
        version = up_file.stem  # 文件名（不含扩展名）作为版本号
        down_file = MIGRATIONS_DOWN_DIR / up_file.name
        
        if down_file.exists():
            migrations.append((version, up_file, down_file))
        else:
            logger.warning(f"迁移 {version} 缺少回滚脚本: {down_file}")
            migrations.append((version, up_file, None))
    
    return migrations


def calculate_checksum(file_path: Path) -> str:
    """
    计算文件校验和
    
    Args:
        file_path: 文件路径
        
    Returns:
        str: 文件内容的 MD5 校验和（简化版，使用文件大小和修改时间）
    """
    if not file_path.exists():
        return ''
    
    stat = file_path.stat()
    # 使用文件大小和修改时间作为简单的校验和
    return f"{stat.st_size}_{int(stat.st_mtime)}"


def backup_database(backup_name: Optional[str] = None) -> Optional[Path]:
    """
    备份数据库
    
    Args:
        backup_name: 备份文件名（可选，默认使用时间戳）
        
    Returns:
        Optional[Path]: 备份文件路径，失败返回 None
    """
    try:
        if not BACKUP_DIR.exists():
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        
        if backup_name is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            db_type = 'mysql' if is_mysql() else 'sqlite'
            backup_name = f"backup_{db_type}_{timestamp}"
        
        backup_path = BACKUP_DIR / backup_name
        
        if is_sqlite():
            # SQLite: 直接复制数据库文件
            from utils.db import SQLITE_PATH
            db_path = Path(SQLITE_PATH)
            if db_path.exists():
                shutil.copy2(db_path, backup_path)
                logger.info(f"✓ SQLite 数据库已备份到: {backup_path}")
                return backup_path
            else:
                logger.warning(f"SQLite 数据库文件不存在: {db_path}")
                return None
        else:
            # MySQL: 使用 mysqldump（如果可用）或导出为 SQL
            from utils.db import MYSQL_CONFIG
            backup_path = backup_path.with_suffix('.sql')
            
            # 尝试使用 mysqldump
            try:
                import subprocess
                cmd = [
                    'mysqldump',
                    f"--host={MYSQL_CONFIG['host']}",
                    f"--port={MYSQL_CONFIG['port']}",
                    f"--user={MYSQL_CONFIG['user']}",
                    f"--password={MYSQL_CONFIG['password']}",
                    f"--databases",
                    MYSQL_CONFIG['database'],
                    '--single-transaction',
                    '--routines',
                    '--triggers',
                ]
                
                with open(backup_path, 'w', encoding='utf-8') as f:
                    result = subprocess.run(
                        cmd,
                        stdout=f,
                        stderr=subprocess.PIPE,
                        text=True
                    )
                
                if result.returncode == 0:
                    logger.info(f"✓ MySQL 数据库已备份到: {backup_path}")
                    return backup_path
                else:
                    logger.warning(f"mysqldump 失败: {result.stderr}")
            except (FileNotFoundError, ImportError):
                logger.warning("mysqldump 不可用，跳过 MySQL 备份")
            
            # 如果 mysqldump 不可用，记录警告但不阻止迁移
            logger.warning("MySQL 备份需要 mysqldump 工具，请手动备份数据库")
            return None
            
    except Exception as e:
        logger.error(f"备份数据库失败: {e}", exc_info=True)
        return None


def execute_migration(version: str, up_file: Path, down_file: Optional[Path] = None) -> bool:
    """
    执行迁移脚本
    
    Args:
        version: 迁移版本号
        up_file: 升级脚本路径
        down_file: 回滚脚本路径（可选）
        
    Returns:
        bool: 是否成功
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        
        # 检查是否已应用
        cursor.execute(
            f'SELECT version FROM schema_migrations WHERE version = {placeholder}',
            (version,)
        )
        if cursor.fetchone():
            logger.info(f"迁移 {version} 已应用，跳过")
            return True
        
        # 读取迁移脚本
        if not up_file.exists():
            logger.error(f"迁移脚本不存在: {up_file}")
            return False
        
        with open(up_file, 'r', encoding='utf-8') as f:
            sql_content = f.read()
        
        # 计算校验和
        checksum = calculate_checksum(up_file)
        
        # 执行迁移（按语句分割，过滤注释和空行）
        statements = []
        for line in sql_content.split('\n'):
            line = line.strip()
            # 跳过注释和空行
            if line and not line.startswith('--'):
                statements.append(line)
        
        # 按分号分割语句
        full_statements = []
        current_statement = []
        for line in statements:
            current_statement.append(line)
            if ';' in line:
                stmt = ' '.join(current_statement).strip()
                if stmt and stmt != ';':
                    full_statements.append(stmt)
                current_statement = []
        
        # 处理最后一个语句（可能没有分号）
        if current_statement:
            stmt = ' '.join(current_statement).strip()
            if stmt:
                full_statements.append(stmt)
        
        # 执行所有语句
        for statement in full_statements:
            if statement and statement != ';':
                cursor.execute(statement)
        
        # 记录迁移
        cursor.execute(
            f'''INSERT INTO schema_migrations (version, name, checksum) 
                VALUES ({placeholder}, {placeholder}, {placeholder})''',
            (version, up_file.name, checksum)
        )
        
        conn.commit()
        logger.info(f"✓ 迁移 {version} 执行成功: {up_file.name}")
        return True
        
    except Exception as e:
        logger.error(f"执行迁移 {version} 失败: {e}", exc_info=True)
        if conn:
            try:
                conn.rollback()
            except:
                pass
        return False


def rollback_migration(version: str, down_file: Path) -> bool:
    """
    回滚迁移
    
    Args:
        version: 迁移版本号
        down_file: 回滚脚本路径
        
    Returns:
        bool: 是否成功
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        
        # 检查是否已应用
        cursor.execute(
            f'SELECT version FROM schema_migrations WHERE version = {placeholder}',
            (version,)
        )
        if not cursor.fetchone():
            logger.warning(f"迁移 {version} 未应用，无法回滚")
            return False
        
        # 读取回滚脚本
        if not down_file.exists():
            logger.error(f"回滚脚本不存在: {down_file}")
            return False
        
        with open(down_file, 'r', encoding='utf-8') as f:
            sql_content = f.read()
        
        # 执行回滚（按语句分割，过滤注释和空行）
        statements = []
        for line in sql_content.split('\n'):
            line = line.strip()
            # 跳过注释和空行
            if line and not line.startswith('--'):
                statements.append(line)
        
        # 按分号分割语句
        full_statements = []
        current_statement = []
        for line in statements:
            current_statement.append(line)
            if ';' in line:
                stmt = ' '.join(current_statement).strip()
                if stmt and stmt != ';':
                    full_statements.append(stmt)
                current_statement = []
        
        # 处理最后一个语句（可能没有分号）
        if current_statement:
            stmt = ' '.join(current_statement).strip()
            if stmt:
                full_statements.append(stmt)
        
        # 执行所有语句
        for statement in full_statements:
            if statement and statement != ';':
                cursor.execute(statement)
        
        # 删除迁移记录
        cursor.execute(
            f'DELETE FROM schema_migrations WHERE version = {placeholder}',
            (version,)
        )
        
        conn.commit()
        logger.info(f"✓ 迁移 {version} 回滚成功")
        return True
        
    except Exception as e:
        logger.error(f"回滚迁移 {version} 失败: {e}", exc_info=True)
        if conn:
            try:
                conn.rollback()
            except:
                pass
        return False


def run_migrations(backup: bool = True) -> Tuple[int, int]:
    """
    运行所有未应用的迁移
    
    Args:
        backup: 是否在执行迁移前备份数据库
        
    Returns:
        Tuple[int, int]: (成功数量, 失败数量)
    """
    ensure_migrations_table()
    
    # 获取已应用的迁移
    applied = {m['version'] for m in get_applied_migrations()}
    
    # 获取所有迁移文件
    migrations = get_migration_files()
    
    # 过滤出未应用的迁移
    pending = [(v, up, down) for v, up, down in migrations if v not in applied]
    
    if not pending:
        logger.info("✓ 没有待执行的迁移")
        return (0, 0)
    
    logger.info(f"发现 {len(pending)} 个待执行的迁移")
    
    # 备份数据库
    if backup:
        backup_path = backup_database()
        if backup_path:
            logger.info(f"数据库已备份: {backup_path}")
        else:
            logger.warning("数据库备份失败，但继续执行迁移")
    
    # 执行迁移
    success_count = 0
    fail_count = 0
    
    for version, up_file, down_file in pending:
        logger.info(f"执行迁移: {version} ({up_file.name})")
        if execute_migration(version, up_file, down_file):
            success_count += 1
        else:
            fail_count += 1
            logger.error(f"迁移 {version} 失败，停止后续迁移")
            break  # 失败后停止，避免数据不一致
    
    logger.info(f"迁移完成: 成功 {success_count} 个，失败 {fail_count} 个")
    return (success_count, fail_count)


def get_current_version() -> Optional[str]:
    """
    获取当前数据库版本（最新应用的迁移版本）
    
    Returns:
        Optional[str]: 当前版本号，如果没有迁移则返回 None
    """
    applied = get_applied_migrations()
    if applied:
        return applied[-1]['version']
    return None


def check_migration_status() -> Dict:
    """
    检查迁移状态
    
    Returns:
        Dict: 迁移状态信息
    """
    ensure_migrations_table()
    applied = get_applied_migrations()
    all_migrations = get_migration_files()
    
    applied_versions = {m['version'] for m in applied}
    all_versions = {v for v, _, _ in all_migrations}
    
    pending = all_versions - applied_versions
    current_version = applied[-1]['version'] if applied else None
    
    return {
        'current_version': current_version,
        'applied_count': len(applied),
        'total_count': len(all_migrations),
        'pending_count': len(pending),
        'pending_versions': sorted(pending),
        'applied_migrations': applied,
    }


def create_migration_template(name: str) -> Tuple[Path, Path]:
    """
    创建迁移脚本模板
    
    Args:
        name: 迁移名称（将自动添加时间戳作为版本号）
        
    Returns:
        Tuple[Path, Path]: (up_file, down_file) 迁移文件路径
    """
    # 确保目录存在
    MIGRATIONS_UP_DIR.mkdir(parents=True, exist_ok=True)
    MIGRATIONS_DOWN_DIR.mkdir(parents=True, exist_ok=True)
    
    # 生成版本号（使用时间戳）
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    version = f"{timestamp}_{name}"
    
    # 创建 up 脚本
    up_file = MIGRATIONS_UP_DIR / f"{version}.sql"
    up_content = f"""-- 迁移: {name}
-- 版本: {version}
-- 创建时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

-- 在此处编写升级 SQL 语句
-- 示例：
-- ALTER TABLE sms ADD COLUMN new_column TEXT;

"""
    
    # 创建 down 脚本
    down_file = MIGRATIONS_DOWN_DIR / f"{version}.sql"
    down_content = f"""-- 回滚: {name}
-- 版本: {version}
-- 创建时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

-- 在此处编写回滚 SQL 语句
-- 示例：
-- ALTER TABLE sms DROP COLUMN new_column;

"""
    
    with open(up_file, 'w', encoding='utf-8') as f:
        f.write(up_content)
    
    with open(down_file, 'w', encoding='utf-8') as f:
        f.write(down_content)
    
    logger.info(f"✓ 迁移模板已创建:")
    logger.info(f"  升级脚本: {up_file}")
    logger.info(f"  回滚脚本: {down_file}")
    
    return (up_file, down_file)

