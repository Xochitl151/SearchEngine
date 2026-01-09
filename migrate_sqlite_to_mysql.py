#!/usr/bin/env python3
"""
SQLite 到 MySQL 数据迁移脚本
从旧的 SQLite 数据库导出数据，导入到新的 MySQL 数据库
"""
import os
import sys
import sqlite3
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

# 设置环境变量（指向 MySQL）
os.environ['DB_TYPE'] = 'mysql'
os.environ['MYSQL_HOST'] = '127.0.0.1'
os.environ['MYSQL_PORT'] = '3307'
os.environ['MYSQL_USER'] = 'searchengine'
os.environ['MYSQL_PASSWORD'] = '123456'
os.environ['MYSQL_DATABASE'] = 'searchengine'
os.environ['MYSQL_CHARSET'] = 'utf8mb4'

from backend.utils.db import get_db_connection, is_mysql, get_param_placeholder
from backend.utils.common import safe_row_to_dict

def migrate_data():
    """从 SQLite 迁移数据到 MySQL"""
    # 1. 找到旧的 SQLite 数据库
    sqlite_paths = [
        Path('/home/spider/SearchEngine/data/sms.db'),
        Path('/home/spider/SearchEngine/sms.db'),
        Path('data/sms.db'),
        Path('sms.db'),
    ]
    
    sqlite_path = None
    for path in sqlite_paths:
        if path.exists():
            sqlite_path = path
            break
    
    if not sqlite_path:
        print("❌ 未找到 SQLite 数据库文件")
        print("   请检查以下位置：")
        for p in sqlite_paths:
            print(f"   - {p}")
        return False
    
    print(f"✓ 找到 SQLite 数据库: {sqlite_path}")
    
    # 2. 连接 SQLite
    sqlite_conn = sqlite3.connect(str(sqlite_path))
    sqlite_cursor = sqlite_conn.cursor()
    
    # 3. 检查表是否存在
    sqlite_cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='sms'")
    if not sqlite_cursor.fetchone():
        print("❌ SQLite 数据库中不存在 sms 表")
        sqlite_conn.close()
        return False
    
    # 4. 统计 SQLite 中的数据量
    sqlite_cursor.execute("SELECT COUNT(*) FROM sms")
    sqlite_count = sqlite_cursor.fetchone()[0]
    print(f"✓ SQLite 中有 {sqlite_count} 条数据")
    
    if sqlite_count == 0:
        print("⚠️  SQLite 数据库为空，无需迁移")
        sqlite_conn.close()
        return True
    
    # 5. 连接 MySQL
    print("\n正在连接 MySQL...")
    mysql_conn = get_db_connection()
    mysql_cursor = mysql_conn.cursor()
    
    if not is_mysql():
        print("❌ 当前配置不是 MySQL，请检查环境变量")
        sqlite_conn.close()
        return False
    
    print("✓ MySQL 连接成功")
    
    # 6. 检查 MySQL 中是否已有数据
    mysql_cursor.execute("SELECT COUNT(*) as cnt FROM sms")
    row = mysql_cursor.fetchone()
    # 兼容字典和元组两种游标类型
    if isinstance(row, dict):
        mysql_count = row['cnt']
    else:
        mysql_count = row[0]
    print(f"✓ MySQL 中当前有 {mysql_count} 条数据")
    
    if mysql_count > 0:
        response = input(f"\n⚠️  MySQL 中已有 {mysql_count} 条数据，是否继续迁移？(y/n): ")
        if response.lower() != 'y':
            print("取消迁移")
            sqlite_conn.close()
            mysql_conn.close()
            return False
    
    # 7. 读取 SQLite 数据
    print("\n开始读取 SQLite 数据...")
    sqlite_cursor.execute("SELECT title, url, time, source, keyword FROM sms")
    rows = sqlite_cursor.fetchall()
    print(f"✓ 读取到 {len(rows)} 条数据")
    
    # 8. 导入到 MySQL
    print("\n开始导入到 MySQL...")
    param_placeholder = get_param_placeholder()
    insert_sql = f"""
        INSERT INTO sms (title, url, time, source, keyword)
        VALUES ({param_placeholder}, {param_placeholder}, {param_placeholder}, {param_placeholder}, {param_placeholder})
    """
    
    imported = 0
    skipped = 0
    
    for row in rows:
        title, url, time_val, source, keyword = row
        try:
            mysql_cursor.execute(insert_sql, (title, url, time_val, source, keyword))
            imported += 1
            if imported % 100 == 0:
                print(f"   已导入 {imported} 条...")
        except Exception as e:
            # 可能是重复数据（URL 唯一约束）
            if 'Duplicate' in str(e) or 'UNIQUE' in str(e):
                skipped += 1
            else:
                print(f"   ⚠️  导入失败: {e}")
                print(f"   数据: title={title[:50]}...")
    
    mysql_conn.commit()
    
    # 9. 迁移 metadata 表（最后更新时间）
    print("\n迁移 metadata 表...")
    sqlite_cursor.execute("SELECT `key`, value FROM metadata WHERE `key` = 'last_updated'")
    metadata_row = sqlite_cursor.fetchone()
    if metadata_row:
        key, value = metadata_row
        mysql_cursor.execute(
            f"INSERT INTO metadata (`key`, value) VALUES ({param_placeholder}, {param_placeholder}) "
            f"ON DUPLICATE KEY UPDATE value = {param_placeholder}",
            (key, value, value)
        )
        mysql_conn.commit()
        print(f"✓ 最后更新时间已迁移: {value}")
    
    # 10. 验证结果（在关闭连接前）
    print("\n验证迁移结果...")
    mysql_cursor.execute("SELECT COUNT(*) as cnt FROM sms")
    row = mysql_cursor.fetchone()
    # 兼容字典和元组两种游标类型
    if isinstance(row, dict):
        final_count = row['cnt']
    else:
        final_count = row[0]
    
    # 11. 关闭连接
    sqlite_conn.close()
    mysql_conn.close()
    
    print(f"\n{'='*60}")
    print(f"✓ 迁移完成！")
    print(f"   SQLite 数据: {sqlite_count} 条")
    print(f"   成功导入: {imported} 条")
    print(f"   跳过（重复）: {skipped} 条")
    print(f"   MySQL 当前总数: {final_count} 条")
    print(f"{'='*60}")
    
    return True

if __name__ == '__main__':
    try:
        migrate_data()
    except KeyboardInterrupt:
        print("\n\n用户取消操作")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 迁移失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

