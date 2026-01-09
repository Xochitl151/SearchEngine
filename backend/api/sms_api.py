"""
招投标数据API Blueprint
提供数据查询、搜索、筛选接口
"""
from flask import Blueprint, jsonify, request, Response, current_app
from werkzeug.local import LocalProxy
from typing import Dict, Any
from services.validation_service import ValidationService
from services.search_service import SearchService
from services.auth_service import auth_service
from utils.exception_handler import handle_exception
import json
import logging

logger = logging.getLogger("app")

# 使用 LocalProxy 延迟访问 limiter（增加上下文安全和兼容性）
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
    _limiter_wrapper = LocalProxy(_get_limiter)
except ImportError:
    class DummyLimiter:
        def limit(self, *args, **kwargs):
            def decorator(f):
                return f
            return decorator
    _limiter_wrapper = DummyLimiter()

# 创建Blueprint
sms_bp = Blueprint('sms', __name__, url_prefix='/api')

# 初始化服务
validation_service = ValidationService()
search_service = SearchService()




@sms_bp.route('/sms', methods=['GET'])
@_limiter_wrapper.limit("30 per hour")  # 严格的速率限制：每小时30次
@auth_service.login_required  # 需要登录才能访问，防止数据被爬取
def get_all_sms() -> tuple:
    """
    API：获取所有招投标数据（支持分页、排序、时间段、来源筛选）
    
    查询参数：
        - page (int): 页码，默认 1
        - per_page (int): 每页数量，默认 10
        - sort_by (str): 排序字段，仅支持 'time'（按时间排序）
        - order (str): 排序方向，'desc'（降序）或 'asc'（升序），默认 'desc'
        - start_date (str): 开始日期，格式 'YYYY-MM-DD'
        - end_date (str): 结束日期，格式 'YYYY-MM-DD'
        - source (str): 网站来源筛选
    
    返回：
        JSON 格式：
        {
            'data': [...],              # 数据列表
            'total_records': int,       # 总记录数
            'last_updated': str,        # 最后更新时间
            'current_page': int,        # 当前页码
            'per_page': int,            # 每页数量
            'total_pages': int          # 总页数
        }
    """
    try:
        # 获取并验证输入参数
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        sort_by = request.args.get('sort_by', 'time')
        order = request.args.get('order', 'desc')
        start_date = request.args.get('start_date', '').strip()
        end_date = request.args.get('end_date', '').strip()
        source = request.args.get('source', '').strip()

        # 使用验证服务
        sort_by = validation_service.validate_and_sanitize_sort_field(sort_by)
        order = validation_service.validate_and_sanitize_sort_order(order)
        page, per_page = validation_service.validate_pagination_params(page, per_page)
        start_date = validation_service.validate_date_format(start_date)
        end_date = validation_service.validate_date_format(end_date)
        source = validation_service.validate_and_sanitize_source(source)

        # 获取当前用户ID（用于查询限制）
        current_user = auth_service.get_current_user()
        user_id = current_user.get('id') if current_user else None
        
        # 使用搜索服务查询数据
        result = search_service.get_all_sms(
            page=page,
            per_page=per_page,
            sort_by=sort_by,
            order=order,
            start_date=start_date,
            end_date=end_date,
            source=source,
            user_id=user_id
        )
        
        # 如果达到限制，返回403状态码
        if result.get('limit_exceeded'):
            return jsonify(result), 403

        # 使用 jsonify 返回，Flask 会自动处理 JSON_AS_ASCII=False 配置
        # 确保中文正常显示，不使用 Unicode 转义
        return jsonify(result), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="获取招投标数据",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True
        )
        error_msg = f'获取短信数据失败: {str(e)}'
        return jsonify({'error': error_msg}), 500




@sms_bp.route('/search', methods=['GET'])
@_limiter_wrapper.limit("30 per hour")  # 严格的速率限制：每小时30次
@auth_service.login_required  # 需要登录才能访问，防止数据被爬取
def search_sms() -> tuple:
    """
    API：搜索招投标数据（按标题关键词、时间段、网站来源）
    
    查询参数：
        - q (str): 搜索关键词（标题模糊匹配）
        - mode (str): 逻辑模式 'and' 或 'or'，默认 'or'
        - page (int): 页码，默认 1
        - per_page (int): 每页数量，默认 10
        - sort_by (str): 排序字段，仅支持 'time'
        - order (str): 排序方向，'desc' 或 'asc'，默认 'desc'
        - start_date (str): 开始日期，格式 'YYYY-MM-DD'
        - end_date (str): 结束日期，格式 'YYYY-MM-DD'
        - source (str): 网站来源筛选
    
    返回：
        JSON 格式（同 /api/sms）
    """
    try:
        # 获取并验证输入参数
        raw_q = request.args.get('q', '').strip()
        mode = (request.args.get('mode', 'or') or 'or').lower()
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        sort_by = request.args.get('sort_by', 'time')
        order = request.args.get('order', 'desc')
        start_date = request.args.get('start_date', '').strip()
        end_date = request.args.get('end_date', '').strip()
        source = request.args.get('source', '').strip()

        # 使用验证服务
        keyword = validation_service.validate_and_sanitize_keyword(raw_q)
        mode = 'and' if mode == 'and' else 'or'
        sort_by = validation_service.validate_and_sanitize_sort_field(sort_by)
        order = validation_service.validate_and_sanitize_sort_order(order)
        page, per_page = validation_service.validate_pagination_params(page, per_page)
        start_date = validation_service.validate_date_format(start_date)
        end_date = validation_service.validate_date_format(end_date)
        source = validation_service.validate_and_sanitize_source(source)

        # 获取当前用户ID（用于查询限制）
        current_user = auth_service.get_current_user()
        user_id = current_user.get('id') if current_user else None
        
        # 使用搜索服务搜索数据
        result = search_service.search_sms(
            keyword=keyword,
            mode=mode,
            page=page,
            per_page=per_page,
            sort_by=sort_by,
            order=order,
            start_date=start_date,
            end_date=end_date,
            source=source,
            user_id=user_id
        )
        
        # 如果达到限制，返回403状态码
        if result.get('limit_exceeded'):
            return jsonify(result), 403

        # 使用 jsonify 返回，Flask 会自动处理 JSON_AS_ASCII=False 配置
        # 确保中文正常显示，不使用 Unicode 转义
        return jsonify(result), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="搜索招投标数据",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True
        )
        return jsonify({'error': f'搜索失败: {str(e)}'}), 500


@sms_bp.route('/query/stats', methods=['GET'])
@auth_service.login_required  # 需要登录才能查看统计
def get_query_stats() -> tuple:
    """
    API：获取当前用户的查询统计信息
    
    返回：
        JSON 格式：
        {
            'daily_count': int,           # 今日已查询记录数
            'daily_pages': int,           # 今日分页请求数
            'max_daily_queries': int,     # 每日最大查询记录数
            'max_daily_pages': int,       # 每日最大分页请求数
            'max_pages_per_query': int,   # 每次查询最多页数
            'is_abnormal': bool           # 是否被标记为异常用户
        }
    """
    try:
        current_user = auth_service.get_current_user()
        if not current_user:
            return jsonify({'error': '未登录'}), 401
        
        user_id = current_user.get('id')
        if not user_id:
            return jsonify({'error': '无法获取用户ID'}), 400
        
        from services.query_limit_service import get_user_query_stats
        stats = get_user_query_stats(user_id)
        
        return jsonify(stats), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="获取查询统计信息",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True
        )
        return jsonify({'error': f'获取统计信息失败: {str(e)}'}), 500

