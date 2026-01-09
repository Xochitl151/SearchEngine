#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
检查和修复数据库 metadata 表
确保 last_updated 记录存在
"""

import os
import sys

# 设置 Windows 控制台编码
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.utils.db import get_db_connection, is_mysql, get_param_placeholder

def check_and_fix_metadata():
    """检查并修复 metadata 表"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        
        # 检查 metadata 表是否存在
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
            try:
                if isinstance(result, dict):
                    table_exists = list(result.values())[0] > 0
                else:
                    table_exists = result[0] > 0 if isinstance(result[0], (int, bool)) else bool(result[0])
            except (KeyError, IndexError, TypeError):
                table_exists = bool(result)
        
        if not table_exists:
            print("[!] metadata 表不存在，正在创建...")
            # 创建 metadata 表
            if is_mysql():
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS metadata (
                        `key` VARCHAR(255) PRIMARY KEY COMMENT '键名',
                        value TEXT COMMENT '值'
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
            else:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS metadata (
                        key VARCHAR(255) PRIMARY KEY,
                        value TEXT
                    )
                """)
            conn.commit()
            print("[OK] metadata 表创建成功")
        else:
            print("[OK] metadata 表已存在")
        
        # 检查 last_updated 记录是否存在
        key_column = '`key`' if is_mysql() else 'key'
        cursor.execute(f'SELECT value FROM metadata WHERE {key_column} = {placeholder}', ('last_updated',))
        result = cursor.fetchone()
        
        if result is None:
            print("[!] last_updated 记录不存在，正在插入...")
            cursor.execute(
                f'INSERT INTO metadata ({key_column}, value) VALUES ({placeholder}, {placeholder})',
                ('last_updated', '1970-01-01 00:00:00')
            )
            conn.commit()
            print("[OK] last_updated 记录已创建")
        else:
            # 获取当前值
            try:
                if isinstance(result, dict):
                    value = result.get('value', '')
                else:
                    value = result[0] if len(result) > 0 else ''
                print(f"[OK] last_updated 记录已存在，当前值: {value}")
            except Exception as e:
                print(f"[WARN] 读取 last_updated 值时出错: {e}")
                # 尝试修复
                if is_mysql():
                    cursor.execute(
                        f'INSERT INTO metadata ({key_column}, value) VALUES ({placeholder}, {placeholder}) '
                        f'ON DUPLICATE KEY UPDATE value = {placeholder}',
                        ('last_updated', '1970-01-01 00:00:00', '1970-01-01 00:00:00')
                    )
                else:
                    cursor.execute(
                        f'INSERT OR REPLACE INTO metadata ({key_column}, value) VALUES ({placeholder}, {placeholder})',
                        ('last_updated', '1970-01-01 00:00:00')
                    )
                conn.commit()
                print("[OK] 已尝试修复 last_updated 记录")
        
        print("\n[OK] 数据库检查完成！")
        return True
        
    except Exception as e:
        print(f"[ERROR] 检查数据库时出错: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 60)
    print("数据库检查和修复工具")
    print("=" * 60)
    print()
    
    success = check_and_fix_metadata()
    
    if success:
        print("\n现在可以重启应用，应该可以正常工作了！")
        sys.exit(0)
    else:
        print("\n修复失败，请检查错误信息")
        sys.exit(1)

