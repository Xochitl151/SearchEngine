"""
数据管理API Blueprint
提供数据导入、导出、下载、来源列表接口
"""
from flask import Blueprint, jsonify, request, render_template, Response
from typing import Dict, Any
from utils.exception_handler import handle_exception
from utils.db import get_db_connection, is_mysql, get_param_placeholder, DatabaseContext
from services.validation_service import ValidationService
from utils.security import csrf_exempt
from paths import SMS_JSON_PATH
import logging
import csv
import io
import os
from datetime import datetime

logger = logging.getLogger("app")

# 创建Blueprint
data_bp = Blueprint('data', __name__, url_prefix='/api')

# 初始化服务
validation_service = ValidationService()

# 导入必要的函数（从 data_service 和 db_init）
from services.data_service import import_data, extract_source
from utils.db_init import get_last_updated_time

# 导入速率限制器，使用 LocalProxy 方式（与 sms_api.py 做法一致，防止循环import）
try:
    from flask import current_app
    from werkzeug.local import LocalProxy
    def _get_limiter():
        try:
            return current_app.extensions["limiter"]
        except Exception:
            class DummyLimiter:
                def limit(self, *args, **kwargs):
                    def decorator(f):
                        return f
                    return decorator
            return DummyLimiter()
    limiter = LocalProxy(_get_limiter)
except ImportError:
    class DummyLimiter:
        def limit(self, *args, **kwargs):
            def decorator(f):
                return f
            return decorator
    limiter = DummyLimiter()

# 导入认证服务
from services.auth_service import auth_service


@data_bp.route('/import', methods=['GET', 'POST'])
@csrf_exempt
@auth_service.role_required('admin')  # 仅管理员可以导入数据
def import_data_api():
    """
    API：重新导入数据（从 sms.json 导入到数据库并更新最后更新时间）
    
    功能：
        - 手动触发数据导入（仅导入，不执行爬虫）
        - 适用于：已手动运行爬虫脚本后，需要更新数据库的场景
        - 支持 GET 和 POST 方法
        - 需要管理员权限
    
    GET 请求：
        - 返回帮助页面，说明如何使用此接口
    
    POST 请求：
        - 执行数据导入
        返回：
        JSON 格式：
        {
            'success': bool,        # 是否成功
            'message': str,          # 状态消息
            'last_updated': str      # 最后更新时间
        }
    """
    # GET 请求：返回说明页面
    if request.method == 'GET':
        return render_template('import_help.html', 
                             api_url=request.url,
                             post_url=request.url)
    
    # POST 请求：执行导入
    try:
        import_data()
        return jsonify({
            'success': True,
            'message': '数据导入成功',
            'last_updated': get_last_updated_time()
        })
    except Exception as e:
        # 使用统一异常处理
        handle_exception(
            exception=e,
            context="数据导入",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True
        )
        error_msg = f'数据导入失败: {str(e)}'
        return jsonify({'error': error_msg}), 500


@data_bp.route('/download/sms.json', methods=['GET'])
@limiter.limit("5 per hour")  # 严格的速率限制：每小时5次
@auth_service.login_required  # 需要登录才能下载，防止数据被爬取
def download_sms_json():
    """
    API：下载 sms.json 文件
    
    功能：
        - 返回最新的 sms.json 文件内容
        - 用于 GitHub Actions 自动同步到仓库
        - 需要登录才能访问，防止数据被批量爬取
    
    返回：
        JSON 文件内容
    """
    try:
        if not SMS_JSON_PATH.exists():
            return jsonify({'error': 'sms.json 文件不存在'}), 404
        
        # 读取文件内容
        with SMS_JSON_PATH.open('r', encoding='utf-8') as f:
            content = f.read()
        
        # 返回文件内容，设置正确的 Content-Type
        return Response(
            content,
            mimetype='application/json',
            headers={
                'Content-Disposition': 'attachment; filename=sms.json',
                'Content-Type': 'application/json; charset=utf-8'
            }
        )
    except Exception as e:
        # 使用统一异常处理
        handle_exception(
            exception=e,
            context="下载 sms.json 文件",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True
        )
        error_msg = f'下载文件失败: {str(e)}'
        return jsonify({'error': error_msg}), 500


@data_bp.route('/sources', methods=['GET'])
def get_sources():
    """
    API：获取所有网站来源列表
    
    功能：
        - 从数据库中提取所有不重复的网站来源
        - 对于 source 字段为空的记录，从 URL 提取来源
    
    返回：
        JSON 格式：
        {
            'sources': [str, ...]   # 来源列表（已排序）
        }
    """
    try:
        with DatabaseContext() as (conn, cursor):
            # 直接从数据库的source字段获取，如果没有则从URL提取
            cursor.execute('SELECT DISTINCT source, url FROM sms WHERE source IS NOT NULL AND source != ""')
            sources_from_db = set()
            rows = cursor.fetchall()
            for row in rows:
                if isinstance(row, dict):
                    sources_from_db.add(row.get('source', ''))
                else:
                    sources_from_db.add(row[0] if len(row) > 0 else '')
            
            # 对于source为空的记录，从URL提取
            cursor.execute('SELECT DISTINCT url FROM sms WHERE source IS NULL OR source = ""')
            urls = cursor.fetchall()
            for url_row in urls:
                if isinstance(url_row, dict):
                    url = url_row.get('url', '')
                else:
                    url = url_row[0] if len(url_row) > 0 else ''
                if url:
                    source = extract_source(url)
                    if source:
                        sources_from_db.add(source)
        
        return jsonify({
            'sources': sorted(list(sources_from_db))
        })
    except Exception as e:
        # 使用统一异常处理
        handle_exception(
            exception=e,
            context="获取网站来源列表",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True
        )
        error_msg = f'获取来源列表失败: {str(e)}'
        return jsonify({'error': error_msg}), 500


@data_bp.route('/export', methods=['GET'])
@limiter.limit("10 per minute")  # 限制每分钟10次导出请求
@auth_service.login_required  # 需要登录才能导出数据
def export_data():
    """
    导出数据为 CSV 格式
    
    根据查询条件导出招投标数据为CSV文件，支持流式处理以避免内存溢出。
    
    查询参数（与 /api/search 相同）：
        - q (str): 搜索关键词，支持多个关键词用逗号分隔
        - mode (str): 逻辑模式 'and' 或 'or'，默认为 'or'
        - start_date (str): 开始日期，格式：YYYY-MM-DD
        - end_date (str): 结束日期，格式：YYYY-MM-DD
        - source (str): 网站来源筛选
    
    返回：
        Response: CSV 文件下载响应（最大 5000 行）
            - Content-Type: text/csv; charset=utf-8
            - 包含 UTF-8 BOM，确保 Excel 正确识别中文
            - 文件名格式：tender_data_YYYYMMDD_HHMMSS.csv
    
    注意：
        - 使用流式处理，避免大数据量时内存溢出
        - 限制最大导出 5000 行数据
        - 关键词数量限制为 10 个，超出部分会被截断
    """
    try:
        # 获取筛选参数（与搜索接口相同）
        keyword = request.args.get('q', '').strip()
        mode = request.args.get('mode', 'or').strip().lower()
        start_date = request.args.get('start_date', '').strip()
        end_date = request.args.get('end_date', '').strip()
        source = request.args.get('source', '').strip()
        
        # 验证参数
        keyword = validation_service.validate_and_sanitize_keyword(keyword)
        start_date = validation_service.validate_date_format(start_date)
        end_date = validation_service.validate_date_format(end_date)
        source = validation_service.validate_and_sanitize_source(source)
        mode = mode if mode in ('and', 'or') else 'or'
        
        # 获取参数占位符（MySQL 用 %s，SQLite 用 ?）
        placeholder = get_param_placeholder()
        
        # 构建 WHERE 条件（与搜索接口逻辑相同）
        where_conditions = []
        params = []
        keywords = []  # 初始化关键词列表
        
        # 关键词搜索（优化：如果关键词太多，限制数量）
        if keyword:
            keywords = [k.strip() for k in keyword.replace('，', ',').split(',') if k.strip()]
            # 限制关键词数量，避免查询过慢
            if len(keywords) > 10:
                keywords = keywords[:10]
                logger.warning(f"关键词数量过多（{len(keywords)}个），已限制为前10个")
            
            if keywords:
                if mode == 'and':
                    # AND 模式：所有关键词都必须匹配
                    title_conditions = []
                    for kw in keywords:
                        title_conditions.append(f'title LIKE {placeholder}')
                        params.append(f"%{kw}%")
                    where_conditions.append(f"({' AND '.join(title_conditions)})")
                else:
                    # OR 模式：任意关键词匹配
                    title_conditions = []
                    for kw in keywords:
                        title_conditions.append(f'title LIKE {placeholder}')
                        params.append(f"%{kw}%")
                    where_conditions.append(f"({' OR '.join(title_conditions)})")
        
        # 时间段筛选
        if start_date:
            where_conditions.append(f'time >= {placeholder}')
            params.append(start_date)
        if end_date:
            where_conditions.append(f'time <= {placeholder}')
            params.append(end_date)
        
        # 网站来源筛选
        if source:
            where_conditions.append(f'source = {placeholder}')
            params.append(source)
        
        where_clause = ' AND '.join(where_conditions) if where_conditions else '1=1'
        
        # 记录查询开始时间
        import time as _time
        query_start = _time.time()
        logger.info(f"开始导出 CSV，查询条件: {where_clause[:100]}")
        
        # 使用流式处理生成 CSV，避免一次性加载到内存
        def generate_csv_stream():
            """
            流式生成 CSV 内容
            
            使用生成器逐行生成 CSV 内容，从数据库查询到CSV生成全程流式处理，
            避免一次性将所有数据加载到内存。这对于大数据量导出非常重要，可以防止内存溢出。
            
            Yields:
                str: CSV 内容的字符串片段（UTF-8编码的字节）
            """
            # 写入 BOM（UTF-8 BOM，Excel 可正确识别中文）
            yield '\ufeff'.encode('utf-8')
            
            # 创建 CSV writer（使用临时缓冲区）
            output = io.StringIO()
            writer = csv.writer(output)
            
            # 写入表头
            writer.writerow(['标题', '链接', '时间', '来源', '关键词'])
            yield output.getvalue().encode('utf-8')
            output.seek(0)
            output.truncate(0)
            
            # 使用数据库连接上下文管理器，确保连接正确管理
            with DatabaseContext() as (conn, cursor):
                # 设置查询超时（30秒）- 仅 SQLite 支持
                if not is_mysql():
                    conn.execute('PRAGMA busy_timeout=30000')
                
                # 查询数据（限制最大 5000 行）
                # 使用字符串拼接构建SQL，但所有用户输入都通过参数化查询传递
                # 注意：where_clause 是通过参数化查询构建的，不包含用户输入的直接拼接
                select_sql = 'SELECT title, url, time, source, keyword FROM sms WHERE ' + where_clause + ' ORDER BY time DESC LIMIT 5000'
                cursor.execute(select_sql, tuple(params) if params else ())
                
                query_time = _time.time() - query_start
                logger.info(f"查询完成，耗时: {query_time:.2f}秒，开始流式生成 CSV...")
                
                # 流式处理：逐行读取数据库结果并生成CSV，避免一次性加载所有数据
                row_count = 0
                batch_buffer = []
                batch_size = 100  # 每100行输出一次
                
                # 使用游标迭代器，逐行处理数据（真正的流式处理）
                for row in cursor:
                    row_count += 1
                    
                    # 处理不同的返回格式（DictCursor vs 普通游标）
                    if isinstance(row, dict):
                        title = row.get('title', '') or ''
                        url = row.get('url', '') or ''
                        time_val = row.get('time', '') or ''
                        source_val = row.get('source', '') or ''
                        db_keyword = row.get('keyword', '') or ''
                    else:
                        title = (row[0] if len(row) > 0 else '') or ''
                        url = (row[1] if len(row) > 1 else '') or ''
                        time_val = (row[2] if len(row) > 2 else '') or ''
                        source_val = (row[3] if len(row) > 3 else '') or ''
                        db_keyword = (row[4] if len(row) > 4 else '') or ''
                    
                    # 如果有关键词搜索，检查标题匹配了哪些关键词
                    matched_keywords = []
                    if keyword and keywords:
                        for kw in keywords:
                            if kw.lower() in title.lower():
                                matched_keywords.append(kw)
                    
                    # 如果找到了匹配的关键词，显示它们；否则显示数据库中的关键词
                    if matched_keywords:
                        display_keyword = '、'.join(matched_keywords)  # 用顿号连接多个关键词
                    else:
                        display_keyword = db_keyword
                    
                    # 写入一行数据到缓冲区
                    writer.writerow([
                        title,
                        url,
                        time_val,
                        source_val,
                        display_keyword
                    ])
                    batch_buffer.append(output.getvalue())
                    output.seek(0)
                    output.truncate(0)
                    
                    # 每处理 batch_size 行数据就输出一次，避免缓冲区过大
                    if row_count % batch_size == 0:
                        yield ''.join(batch_buffer).encode('utf-8')
                        batch_buffer = []
                
                # 输出剩余的数据
                if batch_buffer:
                    yield ''.join(batch_buffer).encode('utf-8')
                
                logger.info(f"CSV 生成完成，共处理 {row_count} 行数据")
        
        # 生成文件名（使用英文文件名避免编码问题，用户下载后可以重命名）
        filename = f"tender_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        # 使用流式响应，避免一次性加载所有数据到内存
        # Flask 的 Response 支持生成器，会自动处理流式响应
        response = Response(
            generate_csv_stream(),  # 直接使用生成器，Flask 会自动处理流式响应
            mimetype='text/csv; charset=utf-8',
            headers={
                'Content-Disposition': f'attachment; filename="{filename}"'
            }
        )
        
        return response
        
    except Exception as e:
        handle_exception(
            exception=e,
            context="导出数据",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True
        )
        return jsonify({'error': f'导出失败: {str(e)}'}), 500

