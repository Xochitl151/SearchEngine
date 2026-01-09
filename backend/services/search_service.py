"""
搜索服务
处理数据查询和搜索业务逻辑
"""
from typing import Dict, Any, List, Optional, Tuple
from utils.db import get_db_connection, get_param_placeholder, is_mysql
from services.validation_service import ValidationService
from config import get_app_config
from utils.performance import get_cache, set_cache, get_cache_key, record_query_performance
from utils.common import safe_row_to_dict, extract_first_value
import re
import time
import logging

logger = logging.getLogger("app")


class SearchService:
    """
    搜索服务类
    
    负责处理招投标数据的查询和搜索业务逻辑，包括：
    - 分页查询所有数据
    - 关键词搜索
    - 日期范围筛选
    - 来源筛选
    - 结果缓存
    """
    
    def __init__(self):
        """
        初始化搜索服务
        
        初始化配置和验证服务实例。
        """
        self.config = get_app_config()
        self.validation_service = ValidationService()
    
    
    def _get_last_updated_time(self) -> str:
        """
        获取最后更新时间
        
        从 metadata 表中查询最后更新时间，用于在搜索结果中显示。
        
        Returns:
            str: 最后更新时间字符串，如果查询失败则返回 '未知'
        """
        try:
            from utils.db import get_param_placeholder, is_mysql
            from utils.db_init import ensure_metadata_table_exists
            
            # 确保 metadata 表存在
            ensure_metadata_table_exists()
            
            conn = get_db_connection()
            cursor = conn.cursor()
            placeholder = get_param_placeholder()
            key_column = '`key`' if is_mysql() else 'key'
            cursor.execute(f'SELECT value FROM metadata WHERE {key_column} = {placeholder}', ('last_updated',))
            result = cursor.fetchone()
            
            if result is None:
                return '未知'
            
            try:
                if isinstance(result, dict):
                    value = result.get('value')
                    if value is not None:
                        return str(value)
                elif isinstance(result, (list, tuple)):
                    if len(result) > 0:
                        value = result[0]
                        if value is not None:
                            return str(value)
                else:
                    value = result['value'] if hasattr(result, '__getitem__') else result[0]
                    if value is not None:
                        return str(value)
            except Exception:
                pass
            
            return '未知'
        except Exception:
            # 如果表不存在或查询失败，返回默认值
            return '未知'
    
    def get_all_sms(
        self,
        page: int = 1,
        per_page: int = 10,
        sort_by: str = 'time',
        order: str = 'desc',
        start_date: str = '',
        end_date: str = '',
        source: str = '',
        use_cache: bool = True,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        获取所有招投标数据
        
        Args:
            page: 页码
            per_page: 每页数量
            sort_by: 排序字段
            order: 排序方向
            start_date: 开始日期
            end_date: 结束日期
            source: 来源筛选
            use_cache: 是否使用缓存（默认True）
            user_id: 用户ID（用于查询限制）
        
        Returns:
            Dict: 包含数据列表和分页信息的字典
        """
        # 检查分页限制和每日查询限制
        if user_id:
            from services.query_limit_service import (
                check_page_limit, check_daily_limit, record_query
            )
            
            # 检查分页限制
            allowed, error_msg = check_page_limit(page)
            if not allowed:
                return {
                    'data': [],
                    'total_records': 0,
                    'last_updated': self._get_last_updated_time(),
                    'current_page': page,
                    'per_page': per_page,
                    'total_pages': 0,
                    'error': error_msg,
                    'limit_exceeded': True
                }
        
        start_time = time.time()
        
        # 尝试从缓存获取（仅当没有日期筛选时使用缓存，因为日期筛选结果可能变化）
        cache_key = None
        if use_cache and not start_date and not end_date:
            cache_key = get_cache_key('get_all_sms', page, per_page, sort_by, order, source)
            cached_result = get_cache(cache_key)
            if cached_result is not None:
                record_query_performance('get_all_sms', (time.time() - start_time) * 1000)
                return cached_result
        
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        
        # 构建WHERE条件
        where_conditions = []
        params = []
        
        # 时间段筛选
        if start_date:
            where_conditions.append(f'time >= {placeholder}')
            params.append(start_date)
        if end_date:
            where_conditions.append(f'time <= {placeholder}')
            params.append(end_date)
        
        # 来源筛选
        if source:
            where_conditions.append(f'source = {placeholder}')
            params.append(source)
        
        # 构建WHERE子句
        where_clause = ' AND '.join(where_conditions) if where_conditions else '1=1'
        
        # 查询总数
        count_sql = 'SELECT COUNT(*) FROM sms WHERE ' + where_clause
        count_params = tuple(params) if params else ()
        cursor.execute(count_sql, count_params)
        result = cursor.fetchone()
        total_records = extract_first_value(result, 0)
        
        # 优化分页查询
        # 使用索引友好的分页策略：
        # 1. 对于大数据量，使用基于索引的分页（如果可能）
        # 2. 限制最大偏移量，避免 OFFSET 过大导致性能问题
        offset = (page - 1) * per_page
        max_offset = 10000  # 最大偏移量限制，超过此值建议使用游标分页
        
        if offset > max_offset:
            logger.warning(f"分页偏移量过大 ({offset})，可能影响查询性能。建议使用更精确的筛选条件。")
        
        order_by_clause = f' ORDER BY {sort_by} {order}'
        limit_clause = ' LIMIT ' + placeholder + ' OFFSET ' + placeholder
        select_sql = 'SELECT title, url, time, source, keyword FROM sms WHERE ' + where_clause + order_by_clause + limit_clause
        query_params = tuple(params) + (per_page, offset)
        cursor.execute(select_sql, query_params)
        
        # 处理查询结果
        rows = cursor.fetchall()
        paginated_results = []
        for row in rows:
            if isinstance(row, dict):
                paginated_results.append(row)
            else:
                paginated_results.append(dict(row))
        
        # 检查每日查询限制（在查询后，返回结果前）
        if user_id:
            from services.query_limit_service import check_daily_limit, record_query
            allowed, error_msg, stats = check_daily_limit(user_id, len(paginated_results))
            if not allowed:
                return {
                    'data': [],
                    'total_records': total_records,
                    'last_updated': self._get_last_updated_time(),
                    'current_page': page,
                    'per_page': per_page,
                    'total_pages': (total_records + per_page - 1) // per_page if total_records > 0 else 0,
                    'error': error_msg,
                    'limit_exceeded': True,
                    'query_stats': stats
                }
            # 记录查询
            record_query(user_id, len(paginated_results), page)
        
        result = {
            'data': paginated_results,
            'total_records': total_records,
            'last_updated': self._get_last_updated_time(),
            'current_page': page,
            'per_page': per_page,
            'total_pages': (total_records + per_page - 1) // per_page if total_records > 0 else 0
        }
        
        # 记录性能
        duration_ms = (time.time() - start_time) * 1000
        record_query_performance('get_all_sms', duration_ms, select_sql)
        
        # 设置缓存（仅当没有日期筛选时）
        if cache_key and use_cache and not start_date and not end_date:
            set_cache(cache_key, result, ttl=300)  # 缓存5分钟
        
        return result
    
    def search_sms(
        self,
        keyword: str = '',
        mode: str = 'or',
        page: int = 1,
        per_page: int = 10,
        sort_by: str = 'time',
        order: str = 'desc',
        start_date: str = '',
        end_date: str = '',
        source: str = '',
        use_cache: bool = True,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        搜索招投标数据
        
        Args:
            keyword: 搜索关键词
            mode: 逻辑模式 'and' 或 'or'
            page: 页码
            per_page: 每页数量
            sort_by: 排序字段
            order: 排序方向
            start_date: 开始日期
            end_date: 结束日期
            source: 来源筛选
            use_cache: 是否使用缓存（默认True）
            user_id: 用户ID（用于查询限制）
        
        Returns:
            Dict: 包含数据列表和分页信息的字典
        """
        # 检查分页限制和每日查询限制
        if user_id:
            from services.query_limit_service import (
                check_page_limit, check_daily_limit, record_query
            )
            
            # 检查分页限制
            allowed, error_msg = check_page_limit(page)
            if not allowed:
                return {
                    'data': [],
                    'total_records': 0,
                    'last_updated': self._get_last_updated_time(),
                    'current_page': page,
                    'per_page': per_page,
                    'total_pages': 0,
                    'error': error_msg,
                    'limit_exceeded': True
                }
        
        start_time = time.time()
        
        # 尝试从缓存获取（仅当没有日期筛选时使用缓存）
        cache_key = None
        if use_cache and not start_date and not end_date:
            cache_key = get_cache_key('search_sms', keyword, mode, page, per_page, sort_by, order, source)
            cached_result = get_cache(cache_key)
            if cached_result is not None:
                record_query_performance('search_sms', (time.time() - start_time) * 1000)
                return cached_result
        
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        
        # 构建WHERE条件
        where_conditions = []
        params = []
        
        # 关键词搜索
        if keyword:
            # 统一空白与分隔符，支持中英文逗号/顿号/分号/竖线/空格/全角空格/不换行空格
            keyword_norm = (
                keyword.replace('\u3000', ' ')  # 全角空格 -> 半角
                .replace('\xa0', ' ')           # 不换行空格 -> 半角
            )
            tokens = [t for t in re.split(r'[\s,，、;；\|·]+', keyword_norm) if t]
            if tokens:
                like_clauses = []
                for t in tokens:
                    like_clauses.append(f'title LIKE {placeholder}')
                    params.append(f"%{t}%")
                joiner = ' AND ' if mode == 'and' else ' OR '
                where_conditions.append(f"({joiner.join(like_clauses)})")
        
        # 时间段筛选
        if start_date:
            where_conditions.append(f'time >= {placeholder}')
            params.append(start_date)
        if end_date:
            where_conditions.append(f'time <= {placeholder}')
            params.append(end_date)
        
        # 来源筛选
        if source:
            where_conditions.append(f'source = {placeholder}')
            params.append(source)
        
        # 构建WHERE子句
        where_clause = ' AND '.join(where_conditions) if where_conditions else '1=1'
        
        # 查询总数
        count_sql = 'SELECT COUNT(*) FROM sms WHERE ' + where_clause
        count_params = tuple(params) if params else ()
        cursor.execute(count_sql, count_params)
        result = cursor.fetchone()
        total_records = extract_first_value(result, 0)
        
        # 优化分页查询
        # 使用索引友好的分页策略：
        # 1. 对于大数据量，使用基于索引的分页（如果可能）
        # 2. 限制最大偏移量，避免 OFFSET 过大导致性能问题
        offset = (page - 1) * per_page
        max_offset = 10000  # 最大偏移量限制，超过此值建议使用游标分页
        
        if offset > max_offset:
            logger.warning(f"分页偏移量过大 ({offset})，可能影响查询性能。建议使用更精确的筛选条件。")
        
        order_by_clause = f' ORDER BY {sort_by} {order}'
        limit_clause = ' LIMIT ' + placeholder + ' OFFSET ' + placeholder
        select_sql = 'SELECT title, url, time, source, keyword FROM sms WHERE ' + where_clause + order_by_clause + limit_clause
        query_params = tuple(params) + (per_page, offset)
        cursor.execute(select_sql, query_params)
        
        # 处理查询结果
        rows = cursor.fetchall()
        paginated_results = []
        for row in rows:
            if isinstance(row, dict):
                paginated_results.append(row)
            else:
                paginated_results.append(dict(row))
        
        # 检查每日查询限制（在查询后，返回结果前）
        if user_id:
            from services.query_limit_service import check_daily_limit, record_query
            allowed, error_msg, stats = check_daily_limit(user_id, len(paginated_results))
            if not allowed:
                return {
                    'data': [],
                    'total_records': total_records,
                    'last_updated': self._get_last_updated_time(),
                    'current_page': page,
                    'per_page': per_page,
                    'total_pages': (total_records + per_page - 1) // per_page if total_records > 0 else 0,
                    'error': error_msg,
                    'limit_exceeded': True,
                    'query_stats': stats
                }
            # 记录查询
            record_query(user_id, len(paginated_results), page)
        
        result = {
            'data': paginated_results,
            'total_records': total_records,
            'last_updated': self._get_last_updated_time(),
            'current_page': page,
            'per_page': per_page,
            'total_pages': (total_records + per_page - 1) // per_page if total_records > 0 else 0
        }
        
        # 记录性能
        duration_ms = (time.time() - start_time) * 1000
        record_query_performance('search_sms', duration_ms, select_sql)
        
        # 设置缓存（仅当没有日期筛选时）
        if cache_key and use_cache and not start_date and not end_date:
            set_cache(cache_key, result, ttl=300)  # 缓存5分钟
        
        return result

