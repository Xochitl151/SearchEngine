#!/usr/bin/env python
"""
数据库迁移管理命令行工具

用法:
    python scripts/manage_migrations.py status          # 查看迁移状态
    python scripts/manage_migrations.py migrate          # 执行迁移
    python scripts/manage_migrations.py rollback <version>  # 回滚指定版本
    python scripts/manage_migrations.py create <name>     # 创建迁移模板
    python scripts/manage_migrations.py backup            # 手动备份数据库
"""
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 设置环境变量（如果需要）
os.chdir(project_root)

from backend.utils.migration_manager import (
    check_migration_status,
    run_migrations,
    rollback_migration,
    create_migration_template,
    backup_database,
    get_applied_migrations,
    get_migration_files,
)


def print_status():
    """打印迁移状态"""
    status = check_migration_status()
    
    print("=" * 60)
    print("数据库迁移状态")
    print("=" * 60)
    print(f"当前版本: {status['current_version'] or '无'}")
    print(f"已应用: {status['applied_count']} 个")
    print(f"总迁移数: {status['total_count']} 个")
    print(f"待执行: {status['pending_count']} 个")
    
    if status['pending_versions']:
        print("\n待执行的迁移:")
        for version in status['pending_versions']:
            print(f"  - {version}")
    
    if status['applied_migrations']:
        print("\n已应用的迁移:")
        for mig in status['applied_migrations'][-10:]:  # 只显示最近10个
            print(f"  - {mig['version']} ({mig['name']}) - {mig['applied_at']}")
    
    print("=" * 60)


def cmd_migrate():
    """执行迁移"""
    print("开始执行数据库迁移...")
    success, fail = run_migrations(backup=True)
    
    if fail > 0:
        print(f"\n❌ 迁移失败: {fail} 个迁移执行失败")
        sys.exit(1)
    else:
        print(f"\n✓ 迁移成功: {success} 个迁移已应用")


def cmd_rollback(version: str):
    """回滚指定版本的迁移"""
    migrations = get_migration_files()
    down_file = None
    
    for v, up_file, df in migrations:
        if v == version:
            down_file = df
            break
    
    if not down_file or not down_file.exists():
        print(f"❌ 找不到版本 {version} 的回滚脚本")
        sys.exit(1)
    
    print(f"回滚迁移: {version}")
    confirm = input("确认回滚？这将撤销数据库变更 (y/N): ")
    if confirm.lower() != 'y':
        print("已取消")
        return
    
    # 备份数据库
    backup_path = backup_database()
    if backup_path:
        print(f"数据库已备份: {backup_path}")
    
    if rollback_migration(version, down_file):
        print(f"✓ 迁移 {version} 回滚成功")
    else:
        print(f"❌ 迁移 {version} 回滚失败")
        sys.exit(1)


def cmd_create(name: str):
    """创建迁移模板"""
    up_file, down_file = create_migration_template(name)
    print(f"\n✓ 迁移模板已创建:")
    print(f"  升级脚本: {up_file}")
    print(f"  回滚脚本: {down_file}")
    print(f"\n请编辑这些文件，添加你的 SQL 语句")


def cmd_backup():
    """手动备份数据库"""
    print("开始备份数据库...")
    backup_path = backup_database()
    if backup_path:
        print(f"✓ 数据库已备份到: {backup_path}")
    else:
        print("❌ 数据库备份失败")
        sys.exit(1)


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    
    command = sys.argv[1]
    
    try:
        if command == 'status':
            print_status()
        elif command == 'migrate':
            cmd_migrate()
        elif command == 'rollback':
            if len(sys.argv) < 3:
                print("❌ 请指定要回滚的版本号")
                print("用法: python scripts/manage_migrations.py rollback <version>")
                sys.exit(1)
            cmd_rollback(sys.argv[2])
        elif command == 'create':
            if len(sys.argv) < 3:
                print("❌ 请指定迁移名称")
                print("用法: python scripts/manage_migrations.py create <name>")
                sys.exit(1)
            cmd_create(sys.argv[2])
        elif command == 'backup':
            cmd_backup()
        else:
            print(f"❌ 未知命令: {command}")
            print(__doc__)
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n\n操作已取消")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()

