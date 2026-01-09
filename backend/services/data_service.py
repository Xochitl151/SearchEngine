"""
数据服务模块
负责数据导入、备份、GitHub同步等功能
"""
import json
import logging
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from paths import SMS_JSON_PATH, DATABASE_PATH
from utils.data_processor import process_data
from utils.db import (
    get_db_connection,
    get_param_placeholder,
    is_mysql,
    get_integrity_error,
)
from utils.common import extract_first_value, get_china_time_str

# 导入数据库异常类（支持 SQLite 和 MySQL，用于向后兼容）
try:
    import pymysql.err
    MySQLIntegrityError = pymysql.err.IntegrityError
except ImportError:
    try:
        import MySQLdb  # type: ignore[reportMissingModuleSource]  # 可选依赖，已处理 ImportError
        MySQLIntegrityError = MySQLdb.IntegrityError
    except ImportError:
        MySQLIntegrityError = None

logger = logging.getLogger("app")


def extract_source(url: str) -> str:
    """
    从URL中提取网站来源
    
    根据URL的域名判断数据来源，支持识别常见的招投标网站。
    
    Args:
        url: 完整的URL地址
    
    Returns:
        str: 网站来源名称（如：中国政府采购网、公共资源交易平台等）
            如果无法识别，则返回主域名或 '未知来源'
    
    示例:
        >>> extract_source('http://www.ccgp.gov.cn/xxx')
        '中国政府采购网'
        >>> extract_source('http://www.example.com/xxx')
        'example.com'
    """
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        
        # 根据域名判断来源
        if 'ccgp.gov.cn' in domain:
            return '中国政府采购网'
        elif 'ggzy.gov.cn' in domain:
            return '公共资源交易平台'
        elif 'chinabidding.com' in domain:
            return '中国招标网'
        elif 'bidding.com.cn' in domain:
            return '中国采购与招标网'
        else:
            # 提取主域名（去掉www）
            domain_parts = domain.replace('www.', '').split('.')
            if len(domain_parts) >= 2:
                return '.'.join(domain_parts[-2:])
            return domain
    except Exception:
        return '未知来源'


def backup_database() -> Optional[str]:
    """
    在导入前自动备份数据库
    
    功能：
        - 在数据导入前自动创建数据库备份
        - 备份文件保存在 backups 目录下
        - 文件名格式：sms_backup_YYYYMMDD_HHMMSS.db
    
    Returns:
        Optional[str]: 备份文件路径，如果备份失败或数据库不存在则返回 None
    
    注意：
        - 仅支持 SQLite 数据库备份（MySQL 需要其他备份方式）
        - 备份目录可通过环境变量 DB_BACKUP_DIR 配置，默认为 'backups'
    """
    db_path = os.getenv('DATABASE_PATH', str(DATABASE_PATH))
    if not os.path.exists(db_path):
        logger.warning("数据库文件不存在，跳过备份步骤")
        return None

    backup_dir = os.getenv('DB_BACKUP_DIR', 'backups')
    os.makedirs(backup_dir, exist_ok=True)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_path = os.path.join(backup_dir, f'sms_backup_{timestamp}.db')

    shutil.copy2(db_path, backup_path)
    logger.info(f"✓ 数据库已自动备份到 {backup_path}")
    return backup_path


def download_sms_json_from_github() -> Optional[str]:
    """
    从 GitHub 仓库下载 sms.json 文件
    
    功能：
        - 从 GitHub 仓库的 master/main 分支下载 sms.json
        - 保存到本地文件系统
        - 适用于 Render 免费计划：实例重启后文件丢失的情况
    
    Returns:
        str: 下载的文件路径，如果失败则返回 None
    """
    try:
        # 从环境变量获取仓库信息
        repo_owner = os.getenv('GITHUB_REPO_OWNER', '').strip()
        repo_name = os.getenv('GITHUB_REPO_NAME', '').strip()
        branch = os.getenv('GITHUB_BRANCH', 'master').strip()
        
        # 如果未配置仓库信息，尝试从环境变量或默认值获取
        if not repo_owner or not repo_name:
            # 尝试从 GITHUB_REPOSITORY 环境变量获取（格式：owner/repo）
            github_repo = os.getenv('GITHUB_REPOSITORY', '').strip()
            if github_repo and '/' in github_repo:
                repo_owner, repo_name = github_repo.split('/', 1)
            else:
                logger.warning("未配置 GitHub 仓库信息（GITHUB_REPO_OWNER/GITHUB_REPO_NAME），跳过从 GitHub 下载")
                return None
        
        # 构建 GitHub raw 文件 URL
        # 格式：https://raw.githubusercontent.com/owner/repo/branch/sms.json
        github_url = f"https://raw.githubusercontent.com/{repo_owner}/{repo_name}/{branch}/sms.json"
        
        logger.info(f"正在从 GitHub 下载 sms.json: {github_url}")
        
        # 使用 requests 下载（如果可用）
        try:
            import requests
            response = requests.get(github_url, timeout=30)
            if response.status_code == 200:
                # 保存到本地
                with SMS_JSON_PATH.open('w', encoding='utf-8') as f:
                    f.write(response.text)
                logger.info("✅ 从 GitHub 下载 sms.json 成功")
                return str(SMS_JSON_PATH)
            else:
                logger.warning(f"从 GitHub 下载失败，HTTP 状态码: {response.status_code}")
                return None
        except ImportError:
            # 如果没有 requests，尝试使用 urllib
            try:
                import urllib.request
                with urllib.request.urlopen(github_url, timeout=30) as response:
                    if response.status == 200:
                        content = response.read().decode('utf-8')
                        with SMS_JSON_PATH.open('w', encoding='utf-8') as f:
                            f.write(content)
                        logger.info("✅ 从 GitHub 下载 sms.json 成功")
                        return str(SMS_JSON_PATH)
                    else:
                        logger.warning(f"从 GitHub 下载失败，HTTP 状态码: {response.status}")
                        return None
            except Exception as e:
                logger.warning(f"从 GitHub 下载 sms.json 失败: {e}")
                return None
        except Exception as e:
            logger.warning(f"从 GitHub 下载 sms.json 失败: {e}")
            return None
            
    except Exception as e:
        logger.warning(f"从 GitHub 下载 sms.json 时出错: {e}", exc_info=True)
        return None


def import_data():
    """
    从 sms.json 文件导入数据到数据库
    
    功能：
        1. 检查 sms.json 是否存在，不存在则创建示例数据
        2. 读取 JSON 文件并验证数据格式
        3. 数据处理：验证、清洗、去重
        4. 导入前自动备份数据库（SQLite）
        5. 增量更新数据（新增/更新，基于 URL 唯一性）
        6. 更新最后更新时间
        7. 清除相关缓存
    
    处理流程：
        - 验证：检查必需字段（title, url, time）
        - 清洗：清理无效数据和格式问题
        - 去重：基于 URL 去除重复数据
        - 批量插入：使用批量操作提升性能
        - 增量更新：已存在的数据进行更新，新数据插入
    
    注意：
        - 如果数据项缺少 source 字段，会尝试从 URL 提取
        - 跳过缺少必需字段（title, url, time）的数据项
        - 使用 URL 作为唯一标识，防止重复数据
        - 批量大小根据数据量动态调整（小数据量1000，大数据量2000）
        - 如果处理后的数据为空或太少，会记录警告
    """
    # 导入 update_last_updated_from_db 函数（避免循环导入）
    from utils.db_init import update_last_updated_from_db
    
    # 检查JSON文件是否存在，如果不存在则创建示例数据
    sms_json_file = str(SMS_JSON_PATH)
    if not os.path.exists(sms_json_file):
        logger.info("未找到sms.json，创建示例数据...")
        sample_data = [
            {
                "title": "河北省公安厅交通管理局本级租赁中国电信公司专用线路及12123短信通道服务项目中标（成交）结果公告",
                "url": "http://www.ccgp.gov.cn/cggg/dfgg/zbgg/202510/t20251011_25483936.htm",
                "time": "2025-10-11"
            },
            {
                "title": "Z1300002529721501河北省公安厅交通管理局租赁中国电信公司专用线路及12123短信通道服务项目单一来源结果公告",
                "url": "http://www.ggzy.gov.cn/information/html/a/130000/0202/202510/11/00134316d0f6c3134ebfa4e0bc5ec912fd92.shtml",
                "time": "2025-10-10"
            },
            {
                "title": "短信标题3",
                "url": "http://example.com/3",
                "time": "2025-10-09"
            }
        ]
        with open(sms_json_file, 'w', encoding='utf-8') as f:
            json.dump(sample_data, f, ensure_ascii=False, indent=2)

    # 导入数据
    logger.info("开始导入数据：读取 sms.json 文件...")
    with open(sms_json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    original_count = len(data)
    logger.info(f"从文件读取到 {original_count} 条原始数据")
    
    # 统一数据处理：验证 -> 清洗 -> 去重
    # 注意：merge.py已经处理过，但这里再次处理以确保数据质量
    logger.info("开始数据处理（验证、清洗、去重）...")
    data = process_data(
        data,
        validate=True,      # 验证数据格式
        clean=True,          # 清洗数据
        deduplicate=True,    # 去重（防止merge.py遗漏）
        deduplicate_method='url'  # 使用URL去重
    )
    processed_count = len(data)
    logger.info(f"数据处理完成: 原始 {original_count} 条 -> 最终 {processed_count} 条有效数据（去除 {original_count - processed_count} 条无效/重复数据）")

    # 安全检查：如果处理后的数据为空或太少，不执行导入，避免清空数据库
    if processed_count == 0:
        logger.warning("⚠️ 处理后的数据为空，跳过导入以避免清空数据库")
        raise ValueError("处理后的数据为空，无法导入。请检查 sms.json 文件内容。")
    
    if processed_count < 10:
        logger.warning(f"⚠️ 处理后的数据只有 {processed_count} 条，可能不正常。如果确认要继续，请手动调用导入。")
        # 仍然允许导入，但记录警告

    backup_path = None
    try:
        backup_path = backup_database()
    except Exception as backup_err:
        logger.warning(f"⚠️ 数据库备份失败: {backup_err}")
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 先检查现有数据量
    cursor.execute('SELECT url FROM sms')
    rows = cursor.fetchall()
    # 处理不同的返回格式（DictCursor/Row 返回字典，普通游标返回元组）
    if rows and isinstance(rows[0], dict):
        existing_urls = {row.get('url', '') for row in rows}
    else:
        existing_urls = {row[0] for row in rows}
    existing_count = len(existing_urls)
    logger.info(f"数据库现有数据: {existing_count} 条，准备导入 {processed_count} 条新数据")
    
    # 如果现有数据很多，但新数据很少，给出警告
    if existing_count > 100 and processed_count < 50:
        logger.warning(f"⚠️ 警告：数据库现有 {existing_count} 条数据，但只准备导入 {processed_count} 条数据。这可能会丢失大量数据！")

    # 批量插入/更新数据（支持source和keyword字段）
    insert_data = []
    for item in data:
        try:
            # 处理可能缺失的字段
            source = item.get('source', '') or ''
            keyword = item.get('keyword', '') or ''
            # 如果source为空，尝试从URL提取
            if not source and item.get('url'):
                source = extract_source(item.get('url', ''))
            
            # 数据已经过验证和清洗，直接使用
            insert_data.append((
                item['title'],
                item['url'],
                item['time'],
                source or '',
                keyword or ''
            ))
        except Exception as e:
            logger.warning(f"处理数据项时出错: {e}, 数据项: {item}")
            continue
    
    # 优化批量插入：使用事务和批量操作
    # 根据数据量动态调整批量大小：小数据量用1000，大数据量用2000
    batch_size = 2000 if len(insert_data) > 10000 else 1000
    total_inserted = 0
    updated_count = 0
    skipped_count = 0
    
    # 根据 URL 判断新增或更新
    new_rows = []
    update_rows = []
    for row in insert_data:
        title, url, time_value, source, keyword = row
        if url in existing_urls:
            update_rows.append((title, time_value, source, keyword, url))
        else:
            new_rows.append(row)
    
    if new_rows:
        logger.info(f"开始插入新增数据，共 {len(new_rows)} 条（分 {(len(new_rows) + batch_size - 1) // batch_size} 批）...")
        for i in range(0, len(new_rows), batch_size):
            batch = new_rows[i:i + batch_size]
            try:
                # 适配参数占位符
                placeholder = get_param_placeholder()
                sql = f'INSERT INTO sms (title, url, time, source, keyword) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})'
                cursor.executemany(sql, batch)
                total_inserted += len(batch)
                conn.commit()
            except (sqlite3.IntegrityError if not MySQLIntegrityError else (sqlite3.IntegrityError, MySQLIntegrityError)):
                IntegrityError = get_integrity_error()
                conn.rollback()
                for item in batch:
                    try:
                        cursor.execute(sql, item)
                        total_inserted += 1
                    except IntegrityError:
                        skipped_count += 1
                conn.commit()
            if (i // batch_size + 1) % 10 == 0:
                logger.info(f"新增插入进度: {i + len(batch)}/{len(new_rows)}")
    
    if update_rows:
        logger.info(f"开始更新已有数据，共 {len(update_rows)} 条（分 {(len(update_rows) + batch_size - 1) // batch_size} 批）...")
        placeholder = get_param_placeholder()
        update_sql = f'UPDATE sms SET title = {placeholder}, time = {placeholder}, source = {placeholder}, keyword = {placeholder} WHERE url = {placeholder}'
        for i in range(0, len(update_rows), batch_size):
            batch = update_rows[i:i + batch_size]
            cursor.executemany(update_sql, batch)
            updated_count += cursor.rowcount if cursor.rowcount != -1 else len(batch)
            conn.commit()

    # 更新最后更新时间为数据库中最新数据的时间
    update_last_updated_from_db()
    
    # 清除相关缓存（数据已更新，需要清除搜索缓存）
    try:
        from utils.performance import clear_cache
        clear_cache('get_all_sms')
        clear_cache('search_sms')
        logger.debug("已清除搜索相关缓存")
    except Exception as e:
        logger.debug(f"清除缓存失败（可选功能）: {e}")
    
    # 注意：import_data 函数不在Flask请求上下文中，需要手动关闭
    conn.close()
    # 清理线程本地存储的连接（如果存在）
    try:
        from utils.db import _db_connection
        if hasattr(_db_connection, 'conn'):
            try:
                delattr(_db_connection, 'conn')
            except AttributeError:
                pass
    except (ImportError, AttributeError):
        pass
    
    # 记录详细的导入结果日志（使用中国时区）
    now = get_china_time_str()
    logger.info("=" * 60)
    logger.info("数据导入完成")
    if backup_path:
        logger.info(f"  备份文件: {backup_path}")
    logger.info(f"  原始数据: {original_count} 条")
    logger.info(f"  处理后数据: {processed_count} 条")
    logger.info(f"  新增: {total_inserted} 条")
    logger.info(f"  更新: {updated_count} 条")
    if skipped_count > 0:
        logger.info(f"  跳过重复: {skipped_count} 条（URL已存在）")
    logger.info(f"  最后更新时间: {now}")
    logger.info("=" * 60)


def check_and_auto_import_data():
    """
    检查数据库是否为空，如果为空则自动从 sms.json 导入数据
    
    功能：
        - 检查数据库中是否有数据
        - 如果数据库为空且 sms.json 存在，自动导入数据
        - 如果本地文件不存在，尝试从 GitHub 下载
        - 适用于 Render 免费计划：休眠后数据库可能丢失的情况
    
    处理流程：
        1. 检查数据库记录数
        2. 如果数据库不为空，跳过导入
        3. 如果数据库为空，查找数据文件（sms.json 或 dataList_latest.json）
        4. 如果本地文件不存在，尝试从 GitHub 下载
        5. 读取并处理数据（验证、清洗、去重）
        6. 批量导入数据
    
    注意：
        - 仅在数据库为空时导入，避免重复导入
        - 如果 sms.json 不存在，只记录警告，不阻止启动
        - 支持从多个位置查找数据文件
        - 数据处理使用与 import_data() 相同的逻辑
    """
    # 导入 update_last_updated_from_db 函数（避免循环导入）
    from utils.db_init import update_last_updated_from_db
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 检查数据库中是否有数据
        cursor.execute('SELECT COUNT(*) FROM sms')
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
            count = 0
        
        if count > 0:
            logger.info(f"数据库已有 {count} 条数据，跳过自动导入")
            return
        
        # 数据库为空，尝试从 sms.json 导入
        logger.info("数据库为空，检查是否存在 sms.json 文件...")
        
        # 检查 sms.json 是否存在
        json_files = [
            str(SMS_JSON_PATH),  # 默认位置
            'logs/dataList_latest.json',  # 备用位置（爬虫可能输出到这里）
        ]
        
        json_file = None
        for file_path in json_files:
            if os.path.exists(file_path):
                json_file = file_path
                logger.info(f"找到数据文件: {json_file}")
                break
        
        # 如果本地文件不存在，尝试从 GitHub 下载
        if not json_file:
            logger.info("本地未找到 sms.json，尝试从 GitHub 下载...")
            json_file = download_sms_json_from_github()
        
        if not json_file:
            logger.warning("未找到 sms.json 或 dataList_latest.json，数据库将保持为空")
            logger.warning("提示：可以运行爬虫任务生成数据，或通过 /api/import 接口手动导入")
            return
        
        # 读取并导入数据
        logger.info(f"开始自动导入数据: {json_file}")
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if not data:
                logger.warning(f"数据文件 {json_file} 为空，跳过导入")
                return
            
            # 使用数据处理工具进行验证和清洗
            data = process_data(
                data,
                validate=True,
                clean=True,
                deduplicate=True,
                deduplicate_method='url'
            )
            
            if not data:
                logger.warning("数据处理后为空，跳过导入")
                return
            
            # 批量插入数据
            insert_data = []
            for item in data:
                try:
                    source = item.get('source', '') or ''
                    keyword = item.get('keyword', '') or ''
                    if not source and item.get('url'):
                        source = extract_source(item.get('url', ''))
                    
                    insert_data.append((
                        item['title'],
                        item['url'],
                        item['time'],
                        source or '',
                        keyword or ''
                    ))
                except Exception as e:
                    logger.warning(f"处理数据项时出错: {e}, 跳过该条数据")
                    continue
            
            if not insert_data:
                logger.warning("没有有效数据可导入")
                return
            
            # 批量插入
            batch_size = 1000
            total_inserted = 0
            skipped_count = 0
            
            placeholder = get_param_placeholder()
            for i in range(0, len(insert_data), batch_size):
                batch = insert_data[i:i + batch_size]
                try:
                    sql = f'INSERT INTO sms (title, url, time, source, keyword) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})'
                    cursor.executemany(sql, batch)
                    total_inserted += len(batch)
                    conn.commit()
                except (sqlite3.IntegrityError if not MySQLIntegrityError else (sqlite3.IntegrityError, MySQLIntegrityError)):
                    # URL唯一索引冲突，逐条插入跳过重复
                    IntegrityError = get_integrity_error()
                    conn.rollback()
                    for item in batch:
                        try:
                            cursor.execute(sql, item)
                            total_inserted += 1
                        except IntegrityError:
                            skipped_count += 1
                    conn.commit()
            
            # 更新最后更新时间为数据库中最新数据的时间
            update_last_updated_from_db()
            
            logger.info("=" * 60)
            logger.info("✓ 自动导入数据完成")
            logger.info(f"  成功导入: {total_inserted} 条")
            if skipped_count > 0:
                logger.info(f"  跳过重复: {skipped_count} 条")
            logger.info("=" * 60)
            
        except json.JSONDecodeError as e:
            logger.error(f"数据文件 {json_file} JSON 格式错误: {e}")
        except Exception as e:
            logger.error(f"导入数据时出错: {e}", exc_info=True)
            
    except Exception as e:
        logger.error(f"检查数据库时出错: {e}", exc_info=True)

