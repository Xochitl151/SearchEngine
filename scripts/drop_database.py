#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
删除数据库脚本
用于清理测试数据库（谨慎使用！）
"""
import os
import sys
from pathlib import Path

# 添加 backend 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'backend'))

def drop_database():
    """删除数据库"""
    print("=" * 60)
    print("⚠️  警告：此操作将删除整个数据库！")
    print("=" * 60)
    
    # 检查环境变量
    db_type = os.getenv('DB_TYPE', 'sqlite').lower()
    
    if db_type == 'mysql':
        from utils.db import MYSQL_CONFIG
        database = MYSQL_CONFIG['database']
        host = MYSQL_CONFIG['host']
        user = MYSQL_CONFIG['user']
        
        print(f"\n数据库信息：")
        print(f"  类型: MySQL")
        print(f"  主机: {host}")
        print(f"  用户: {user}")
        print(f"  数据库: {database}")
        
        confirm = input(f"\n确认要删除数据库 '{database}' 吗？(输入 'YES' 确认): ")
        if confirm != 'YES':
            print("操作已取消")
            return
        
        try:
            import pymysql
            
            # 连接到 MySQL 服务器（不指定数据库）
            conn = pymysql.connect(
                host=MYSQL_CONFIG['host'],
                port=MYSQL_CONFIG['port'],
                user=MYSQL_CONFIG['user'],
                password=MYSQL_CONFIG['password'],
                charset=MYSQL_CONFIG['charset']
            )
            
            cursor = conn.cursor()
            cursor.execute(f"DROP DATABASE IF EXISTS `{database}`")
            conn.commit()
            cursor.close()
            conn.close()
            
            print(f"\n✓ 数据库 '{database}' 已删除")
        except Exception as e:
            print(f"\n✗ 删除数据库失败: {e}")
            sys.exit(1)
    else:
        from utils.db import SQLITE_PATH
        db_path = Path(SQLITE_PATH)
        
        print(f"\n数据库信息：")
        print(f"  类型: SQLite")
        print(f"  路径: {db_path}")
        
        if not db_path.exists():
            print(f"\n数据库文件不存在，无需删除")
            return
        
        confirm = input(f"\n确认要删除数据库文件 '{db_path}' 吗？(输入 'YES' 确认): ")
        if confirm != 'YES':
            print("操作已取消")
            return
        
        try:
            db_path.unlink()
            print(f"\n✓ 数据库文件已删除")
        except Exception as e:
            print(f"\n✗ 删除数据库文件失败: {e}")
            sys.exit(1)

if __name__ == '__main__':
    drop_database()
































