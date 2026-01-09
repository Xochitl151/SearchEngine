"""
统一调度脚本 - 批量运行所有爬虫任务

功能：
1. 依次运行所有爬虫脚本（1_china_gov.py, 2_guangdong_gov.py, 3_public_resources.py, 4_china_post.py, 5_national_tender.py）
2. 合并所有爬虫输出的 JSON 文件
3. 自动导入数据到数据库并更新最后更新时间

执行流程：
  爬虫脚本 → outputs/*.json → merge.py → sms.json → 数据库 → 更新最后更新时间

使用方式：
  - 手动运行：python backend/run_spiders.py
  - 定时任务：配置 Windows 任务计划程序或 Linux Cron（参考 SCHEDULE_CONFIG.md）
  - 前端触发：通过 /api/task/run 接口触发（后台执行）
"""
# ==================== 导入模块 ====================
import os
import sys
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

# 导入日志工具模块
from utils.logger import setup_logging, get_logger
from utils.db import get_db_connection, get_param_placeholder, is_mysql
from utils.common import get_china_time_str
from paths import SMS_JSON_PATH, DATABASE_PATH, BACKEND_DIR

# ==================== 初始化日志 ====================
setup_logging(log_dir='logs')
logger = get_logger(__name__)


# ==================== 依赖检查 ====================
def check_dependencies():
    """检查必要的Python模块是否已安装
    
    Returns:
        tuple: (是否通过检查, 缺失的模块列表)
    """
    required_modules = [
        ('requests', 'requests'),
        ('bs4', 'beautifulsoup4'),
        ('flask', 'flask'),
        # sqlite3是标准库，通常不需要检查
    ]
    
    missing_modules = []
    for module_name, package_name in required_modules:
        try:
            __import__(module_name)
        except ImportError:
            missing_modules.append((module_name, package_name))
    
    if missing_modules:
        logger.error("=" * 60)
        logger.error("缺少必要的Python模块，请先安装依赖：")
        module_names = [m[0] for m in missing_modules]
        logger.error(f"缺失模块: {', '.join(module_names)}")
        logger.error("")
        logger.error("安装方法：")
        logger.error("  1. 推荐：安装所有依赖")
        logger.error("     pip install -r requirements.txt")
        logger.error("")
        logger.error("  2. 或单独安装缺失的模块：")
        for module_name, package_name in missing_modules:
            logger.error(f"     pip install {package_name}")
        logger.error("")
        logger.error("  3. 如果使用虚拟环境，请先激活虚拟环境：")
        logger.error("     Windows: venv\\Scripts\\activate")
        logger.error("     Linux/Mac: source venv/bin/activate")
        logger.error("=" * 60)
        return False, [m[0] for m in missing_modules]
    
    return True, []

# ==================== 脚本执行函数 ====================
def run_script(script_path: str, script_name: str) -> bool:
    """运行单个爬虫脚本
    
    Args:
        script_path: 脚本文件路径（如 '1_china_gov.py'）
        script_name: 脚本名称（用于日志显示，如 '中国政府采购网爬虫'）
    
    Returns:
        True: 脚本执行成功
        False: 脚本执行失败或超时
    
    注意：
        - 每个脚本最多执行 30 分钟，超时则终止
        - 脚本输出会记录到日志中
    """
    logger.info(f"开始运行: {script_name}")
    start_time = time.time()
    
    try:
        # 设置环境变量，确保子进程使用 UTF-8 编码
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        if sys.platform == 'win32':
            env['PYTHONUTF8'] = '1'
        pythonpath = env.get('PYTHONPATH', '')
        env['PYTHONPATH'] = os.pathsep.join(
            filter(None, [str(BACKEND_DIR), pythonpath])
        )
        
        # 使用 subprocess 在独立进程中运行脚本
        result = subprocess.run(
            [sys.executable, script_path],
            capture_output=True,  # 捕获标准输出和错误输出
            text=True,            # 以文本模式处理输出
            encoding='utf-8',      # 明确指定 UTF-8 编码
            errors='replace',     # 遇到编码错误时替换为占位符，避免崩溃
            timeout=1800,         # 30分钟超时（防止脚本卡死）
            env=env,
            cwd=str(BACKEND_DIR)
        )
        
        elapsed_time = time.time() - start_time
        
        # 检查执行结果
        if result.returncode == 0:
            logger.info(f"{script_name} 运行成功，耗时 {elapsed_time:.2f} 秒")
            if result.stdout:
                logger.debug(f"{script_name} 输出:\n{result.stdout}")
            return True
        else:
            logger.error(f"{script_name} 运行失败，返回码: {result.returncode}")
            if result.stderr:
                logger.error(f"{script_name} 错误输出:\n{result.stderr}")
            if result.stdout:
                logger.debug(f"{script_name} 输出:\n{result.stdout}")
            return False
            
    except subprocess.TimeoutExpired:
        logger.error(f"{script_name} 运行超时（超过30分钟）")
        return False
    except Exception as e:
        logger.error(f"{script_name} 运行异常: {e}", exc_info=True)
        return False


# ==================== 主流程 ====================
def main() -> int:
    """主函数：批量运行所有爬虫任务并处理数据
    
    执行流程：
    1. 依次运行所有爬虫脚本（每个脚本间隔30秒）
    2. 运行 merge.py 合并所有 JSON 文件
    3. 自动导入合并后的数据到数据库
    4. 更新最后更新时间
    5. 输出执行结果汇总
    
    Returns:
        0: 所有任务执行成功
        1: 部分任务执行失败
    """
    logger.info("=== 开始批量运行爬虫任务 ===")
    
    # ==================== 步骤1：定义爬虫脚本列表 ====================
    # 脚本列表格式：(脚本路径, 脚本名称, 环境变量控制键)
    # 注意：如需临时禁用某个爬虫，可以注释掉对应行，或设置环境变量 DISABLE_SPIDER_X=true
    all_scripts = [
        ('1_china_gov.py', '中国政府采购网爬虫', 'DISABLE_SPIDER_1'),
        ('2_guangdong_gov.py', '广东政府采购网爬虫', 'DISABLE_SPIDER_2'),  # 需要 Playwright
        ('3_public_resources.py', '全国公共资源交易平台爬虫', 'DISABLE_SPIDER_3'),
        ('4_china_post.py', '中国邮政爬虫', 'DISABLE_SPIDER_4'),
        ('5_national_tender.py', '全国招标公告公示爬虫', 'DISABLE_SPIDER_5'),  # 需要 Playwright
    ]
    
    # 根据环境变量过滤脚本（允许通过环境变量禁用某些爬虫）
    scripts = []
    for script_filename, script_name, env_key in all_scripts:
        if os.getenv(env_key, '').lower() == 'true':
            logger.info(f"爬虫 {script_name} 已通过环境变量 {env_key} 禁用，跳过")
            continue
        scripts.append((Path('spiders') / script_filename, script_name))
    
    if not scripts:
        logger.warning("所有爬虫已被禁用，请检查环境变量配置")
        return 1
    
    logger.info(f"将执行 {len(scripts)} 个爬虫脚本")
    
    results = {}  # 存储每个任务的执行结果
    
    # ==================== 步骤2：依次运行所有爬虫脚本 ====================
    for idx, (script_rel_path, script_name) in enumerate(scripts):
        script_abs_path = BACKEND_DIR / script_rel_path
        if script_abs_path.exists():
            # 执行脚本
            success = run_script(str(script_rel_path), script_name)
            results[script_name] = success
            
            # 脚本之间间隔30秒，避免对服务器和目标网站造成过大压力
            # 注意：最后一个脚本执行完后不需要等待
            if idx != len(scripts) - 1:
                logger.debug(f"等待30秒后执行下一个脚本...")
                time.sleep(30)
        else:
            logger.warning(f"脚本不存在: {script_abs_path}，跳过")
            results[script_name] = False
    
    # ==================== 步骤3：合并所有爬虫输出的 JSON 文件 ====================
    merge_script = Path('merge.py')
    if (BACKEND_DIR / merge_script).exists():
        logger.info("开始合并数据...")
        success = run_script(str(merge_script), '数据合并')
        results['数据合并'] = success
        
        # ==================== 步骤4：自动导入数据到数据库 ====================
        # 如果合并成功，自动将 sms.json 导入到数据库并更新最后更新时间
        if success:
            logger.info("开始导入数据到数据库...")
            try:
                import json
                
                # 检查合并后的文件是否存在
                sms_json_file = str(SMS_JSON_PATH)
                if os.path.exists(sms_json_file):
                    # 读取合并后的 JSON 文件
                    with open(sms_json_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    # 连接数据库（使用统一的数据库连接函数，支持 SQLite 和 MySQL）
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    
                    # 如果是 SQLite，配置性能参数（与app.py保持一致）
                    if not is_mysql():
                        conn.execute('PRAGMA journal_mode=WAL')  # 启用WAL模式，提升并发性能
                        conn.execute('PRAGMA synchronous=NORMAL')  # 平衡性能和安全性
                        conn.execute('PRAGMA cache_size=-64000')  # 设置缓存大小为64MB
                        conn.execute('PRAGMA temp_store=MEMORY')  # 临时表存储在内存中
                        conn.execute('PRAGMA mmap_size=268435456')  # 启用内存映射，256MB
                        conn.execute('PRAGMA busy_timeout=30000')  # 设置忙等待超时为30秒
                    
                    # 导入数据处理模块（用于数据验证和清洗）
                    from utils.data_processor import process_data
                    
                    # 统一数据处理：验证 -> 清洗 -> 去重
                    logger.info("开始数据处理（验证、清洗、去重）...")
                    data = process_data(
                        data,
                        validate=True,      # 验证数据格式
                        clean=True,          # 清洗数据
                        deduplicate=True,    # 去重
                        deduplicate_method='url'  # 使用URL去重
                    )
                    logger.info(f"数据处理完成: 最终 {len(data)} 条有效数据")
                    
                    # 增量更新：依赖唯一索引自动跳过重复 URL
                    logger.info("开始增量更新数据库（使用 INSERT OR IGNORE / INSERT IGNORE 自动跳过重复 URL）...")
                    
                    # 获取参数占位符（? 或 %s）
                    placeholder = get_param_placeholder()
                    
                    # 根据数据库类型选择 INSERT 语法
                    if is_mysql():
                        insert_sql = f'INSERT IGNORE INTO sms (title, url, time, source, keyword) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})'
                    else:
                        insert_sql = f'INSERT OR IGNORE INTO sms (title, url, time, source, keyword) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})'
                    
                    insert_data = [
                        (
                            item['title'],
                            item['url'],
                            item['time'],
                            item.get('source', ''),
                            item.get('keyword', '')
                        )
                        for item in data
                    ]
                    logger.info(f"准备导入 {len(insert_data)} 条记录")
                    
                    skipped_count = 0
                    
                    # 批量插入新数据（提高性能）
                    total_inserted = 0
                    if insert_data:
                        batch_size = 1000
                        batch_count = (len(insert_data) + batch_size - 1) // batch_size
                        logger.info(f"开始批量插入 {len(insert_data)} 条新数据（分 {batch_count} 批）...")
                        
                        for i in range(0, len(insert_data), batch_size):
                            batch = insert_data[i:i + batch_size]
                            try:
                                # 批量插入（使用 INSERT OR IGNORE / INSERT IGNORE 避免潜在的并发冲突）
                                cursor.executemany(insert_sql, batch)
                                inserted = cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
                                total_inserted += inserted
                                skipped_count += len(batch) - inserted
                                conn.commit()
                            except Exception as e:
                                logger.warning(f"批量插入时出错: {e}，改为逐条插入...")
                                conn.rollback()
                                # 降级为逐条插入
                                for item in batch:
                                    try:
                                        cursor.execute(insert_sql, item)
                                        if cursor.rowcount and cursor.rowcount > 0:
                                            total_inserted += 1
                                        else:
                                            skipped_count += 1
                                    except Exception as e2:
                                        logger.debug(f"插入数据失败: {e2}")
                                conn.commit()
                            
                            # 每10批输出一次进度
                            if (i // batch_size + 1) % 10 == 0 or (i + batch_size) >= len(insert_data):
                                logger.info(f"已插入 {total_inserted} 条新数据（进度: {min(i + batch_size, len(insert_data))}/{len(insert_data)}）")
                    else:
                        logger.info("没有新数据需要插入")
                    
                    # 可选：自动清理旧数据（超过指定天数的数据）
                    # 通过环境变量 AUTO_CLEAN_DAYS 控制，默认不清理（设为0或负数）
                    auto_clean_days = int(os.getenv('AUTO_CLEAN_DAYS', '0'))
                    if auto_clean_days > 0:
                        logger.info(f"开始清理 {auto_clean_days} 天前的旧数据...")
                        cutoff_date = (datetime.now() - timedelta(days=auto_clean_days)).strftime('%Y-%m-%d')
                        delete_sql = f'DELETE FROM sms WHERE time < {placeholder}'
                        cursor.execute(delete_sql, (cutoff_date,))
                        deleted_count = cursor.rowcount
                        conn.commit()
                        if deleted_count > 0:
                            logger.info(f"已清理 {deleted_count} 条 {auto_clean_days} 天前的旧数据")
                        else:
                            logger.info("没有需要清理的旧数据")
                    
                    # 更新最后更新时间为爬虫运行时间（使用中国时区，精确到秒，用于前端显示）
                    now = get_china_time_str()
                    key_column = '`key`' if is_mysql() else 'key'
                    update_sql = f'UPDATE metadata SET value = {placeholder} WHERE {key_column} = {placeholder}'
                    cursor.execute(update_sql, (now, 'last_updated'))
                    conn.commit()
                    logger.info(f"已更新最后更新时间为: {now}")
                    
                    # 获取当前数据库总记录数
                    cursor.execute(f'SELECT COUNT(*) FROM sms')
                    result = cursor.fetchone()
                    # 处理不同的返回格式（DictCursor/Row 返回字典，普通游标返回元组）
                    if result is not None:
                        try:
                            if isinstance(result, dict):
                                total_count = list(result.values())[0]
                            else:
                                total_count = result[0]
                        except (KeyError, IndexError, TypeError):
                            total_count = 0
                    else:
                        total_count = 0
                    
                    # 提交事务（注意：不要关闭连接，因为 get_db_connection 使用线程本地存储，Flask 会自动管理）
                    conn.commit()
                    logger.info(f"数据增量更新完成：新增 {total_inserted} 条，跳过 {skipped_count} 条重复数据，数据库总计 {total_count} 条，最后更新时间: {now}")
                else:
                    logger.warning("sms.json 不存在，跳过数据库导入")
            except Exception as e:
                logger.error(f"数据导入到数据库失败: {e}", exc_info=True)
    else:
        logger.warning("merge.py 不存在，跳过数据合并")
        results['数据合并'] = False
    
    # ==================== 步骤5：输出执行结果汇总 ====================
    logger.info("=== 任务执行结果汇总 ===")
    for script_name, success in results.items():
        status = "[成功]" if success else "[失败]"
        logger.info(f"{script_name}: {status}")
    
    # 统计成功率
    total = len(results)
    success_count = sum(1 for v in results.values() if v)
    success_rate = (success_count / total * 100) if total > 0 else 0
    
    logger.info(f"总计: {total} 个任务，成功: {success_count} 个，失败: {total - success_count} 个")
    logger.info(f"成功率: {success_rate:.1f}%")
    
    # 返回退出码（用于定时任务判断执行结果）
    # 0: 所有任务成功，非0: 有任务失败
    if success_count < total:
        logger.warning("部分任务执行失败")
        return 1
    else:
        logger.info("所有任务执行成功")
        return 0


# ==================== 程序入口 ====================
if __name__ == '__main__':
    """
    程序入口点
    
    执行方式：
    1. 手动运行：python backend/run_spiders.py
    2. 定时任务：配置系统定时任务自动执行
    3. 前端触发：通过 Flask API 接口触发（后台执行）
    """
    try:
        logger.info("=" * 50)
        logger.info("爬虫任务调度器启动")
        logger.info("=" * 50)
        
        # 检查依赖
        deps_ok, missing = check_dependencies()
        if not deps_ok:
            logger.error("依赖检查失败，程序退出")
            sys.exit(1)
        
        exit_code = main()
        
        logger.info("=" * 50)
        logger.info(f"爬虫任务调度器完成，退出码: {exit_code}")
        logger.info("=" * 50)
        
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("用户中断操作")
        sys.exit(1)
    except Exception as e:
        logger.error(f"程序异常退出: {e}", exc_info=True)
        sys.exit(1)

