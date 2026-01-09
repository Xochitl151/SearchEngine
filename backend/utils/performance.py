"""
性能监控和优化工具模块
提供数据库查询分析、缓存管理、性能监控等功能
"""
import time
import logging
import hashlib
import json
from typing import Dict, Any, Optional, Callable
from functools import wraps
from threading import Lock
from collections import defaultdict

logger = logging.getLogger("app")

# 缓存存储（内存缓存，可选Redis）
_cache: Dict[str, Dict[str, Any]] = {}
_cache_lock = Lock()
_cache_stats = {
    'hits': 0,
    'misses': 0,
    'sets': 0,
    'evictions': 0
}

# Redis客户端（可选）
_redis_client = None
_redis_available = False

try:
    import redis
    _redis_available = True
except ImportError:
    _redis_available = False


def init_redis_cache(redis_url: Optional[str] = None, redis_host: str = 'localhost', 
                     redis_port: int = 6379, redis_db: int = 0, redis_password: Optional[str] = None):
    """
    初始化Redis缓存（可选）
    
    Args:
        redis_url: Redis连接URL（格式：redis://[:password@]host[:port][/db]）
        redis_host: Redis主机地址
        redis_port: Redis端口
        redis_db: Redis数据库编号
        redis_password: Redis密码
    """
    global _redis_client, _redis_available
    
    if not _redis_available:
        logger.warning("Redis未安装，将使用内存缓存")
        return False
    
    try:
        if redis_url:
            _redis_client = redis.from_url(redis_url, decode_responses=True)
        else:
            _redis_client = redis.Redis(
                host=redis_host,
                port=redis_port,
                db=redis_db,
                password=redis_password,
                decode_responses=True
            )
        # 测试连接
        _redis_client.ping()
        logger.info("✓ Redis缓存已启用")
        return True
    except Exception as e:
        logger.warning(f"Redis连接失败，将使用内存缓存: {e}")
        _redis_client = None
        return False


def get_cache_key(prefix: str, *args, **kwargs) -> str:
    """
    生成缓存键
    
    Args:
        prefix: 缓存键前缀
        *args: 位置参数
        **kwargs: 关键字参数
    
    Returns:
        str: 缓存键
    """
    key_data = {
        'prefix': prefix,
        'args': args,
        'kwargs': sorted(kwargs.items())
    }
    key_str = json.dumps(key_data, sort_keys=True, ensure_ascii=False)
    return f"{prefix}:{hashlib.md5(key_str.encode('utf-8')).hexdigest()}"


def get_cache(key: str, default: Any = None) -> Any:
    """
    从缓存获取数据
    
    Args:
        key: 缓存键
        default: 默认值
    
    Returns:
        Any: 缓存的值，如果不存在则返回default
    """
    global _cache_stats
    
    # 尝试从Redis获取
    if _redis_client:
        try:
            value = _redis_client.get(key)
            if value is not None:
                _cache_stats['hits'] += 1
                return json.loads(value)
        except Exception as e:
            logger.debug(f"Redis获取缓存失败: {e}")
    
    # 从内存缓存获取
    with _cache_lock:
        if key in _cache:
            entry = _cache[key]
            # 检查是否过期
            if entry['expires_at'] is None or time.time() < entry['expires_at']:
                _cache_stats['hits'] += 1
                return entry['value']
            else:
                # 过期，删除
                del _cache[key]
                _cache_stats['evictions'] += 1
    
    _cache_stats['misses'] += 1
    return default


def set_cache(key: str, value: Any, ttl: Optional[int] = None):
    """
    设置缓存
    
    Args:
        key: 缓存键
        value: 缓存的值
        ttl: 过期时间（秒），None表示不过期
    """
    global _cache_stats
    
    # 尝试设置到Redis
    if _redis_client:
        try:
            if ttl:
                _redis_client.setex(key, ttl, json.dumps(value, ensure_ascii=False))
            else:
                _redis_client.set(key, json.dumps(value, ensure_ascii=False))
            _cache_stats['sets'] += 1
            return
        except Exception as e:
            logger.debug(f"Redis设置缓存失败: {e}")
    
    # 设置到内存缓存
    with _cache_lock:
        expires_at = time.time() + ttl if ttl else None
        _cache[key] = {
            'value': value,
            'expires_at': expires_at,
            'created_at': time.time()
        }
        _cache_stats['sets'] += 1
        
        # 简单的LRU清理：如果缓存超过1000个条目，删除最旧的
        if len(_cache) > 1000:
            oldest_key = min(_cache.keys(), key=lambda k: _cache[k]['created_at'])
            del _cache[oldest_key]
            _cache_stats['evictions'] += 1


def clear_cache(prefix: Optional[str] = None):
    """
    清除缓存
    
    Args:
        prefix: 缓存键前缀，如果提供则只清除匹配的缓存
    """
    global _cache
    
    if _redis_client:
        try:
            if prefix:
                keys = _redis_client.keys(f"{prefix}:*")
                if keys:
                    _redis_client.delete(*keys)
            else:
                _redis_client.flushdb()
            logger.info(f"已清除Redis缓存: {prefix or '全部'}")
        except Exception as e:
            logger.warning(f"清除Redis缓存失败: {e}")
    
    with _cache_lock:
        if prefix:
            keys_to_delete = [k for k in _cache.keys() if k.startswith(prefix)]
            for k in keys_to_delete:
                del _cache[k]
        else:
            _cache.clear()
        logger.info(f"已清除内存缓存: {prefix or '全部'}")


def invalidate_cache_pattern(pattern: str):
    """
    按模式失效缓存（支持通配符）
    
    Args:
        pattern: 缓存键模式（支持 * 通配符）
    """
    import fnmatch
    
    if _redis_client:
        try:
            # Redis支持keys命令，但生产环境建议使用SCAN
            keys = _redis_client.keys(pattern)
            if keys:
                _redis_client.delete(*keys)
                logger.info(f"已失效Redis缓存: {pattern} ({len(keys)}个键)")
        except Exception as e:
            logger.warning(f"失效Redis缓存失败: {e}")
    
    with _cache_lock:
        keys_to_delete = [k for k in _cache.keys() if fnmatch.fnmatch(k, pattern)]
        for k in keys_to_delete:
            del _cache[k]
        if keys_to_delete:
            logger.info(f"已失效内存缓存: {pattern} ({len(keys_to_delete)}个键)")


def warmup_cache(cache_items: Dict[str, Dict[str, Any]]):
    """
    缓存预热
    
    Args:
        cache_items: 缓存项字典，格式为 {key: {'value': value, 'ttl': ttl}}
    """
    warmed_count = 0
    
    for key, item in cache_items.items():
        value = item.get('value')
        ttl = item.get('ttl')
        
        if value is not None:
            set_cache(key, value, ttl)
            warmed_count += 1
    
    logger.info(f"缓存预热完成: {warmed_count}个缓存项")
    return warmed_count


def get_cache_keys(prefix: Optional[str] = None) -> list:
    """
    获取缓存键列表
    
    Args:
        prefix: 缓存键前缀，如果提供则只返回匹配的键
    
    Returns:
        list: 缓存键列表
    """
    if _redis_client:
        try:
            if prefix:
                keys = _redis_client.keys(f"{prefix}:*")
            else:
                keys = _redis_client.keys("*")
            return [k for k in keys]
        except Exception as e:
            logger.warning(f"获取Redis缓存键失败: {e}")
            return []
    
    with _cache_lock:
        if prefix:
            return [k for k in _cache.keys() if k.startswith(prefix)]
        else:
            return list(_cache.keys())


def get_cache_stats() -> Dict[str, Any]:
    """
    获取缓存统计信息
    
    Returns:
        Dict: 缓存统计信息
    """
    with _cache_lock:
        cache_size = len(_cache)
    
    total_requests = _cache_stats['hits'] + _cache_stats['misses']
    hit_rate = (_cache_stats['hits'] / total_requests * 100) if total_requests > 0 else 0
    
    return {
        'cache_type': 'redis' if _redis_client else 'memory',
        'cache_size': cache_size,
        'hits': _cache_stats['hits'],
        'misses': _cache_stats['misses'],
        'sets': _cache_stats['sets'],
        'evictions': _cache_stats['evictions'],
        'hit_rate': round(hit_rate, 2),
        'total_requests': total_requests
    }


def cached(prefix: str, ttl: Optional[int] = 300):
    """
    缓存装饰器
    
    Args:
        prefix: 缓存键前缀
        ttl: 缓存过期时间（秒），默认300秒
    
    Usage:
        @cached('search', ttl=600)
        def search_data(keyword):
            # 查询逻辑
            return result
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 生成缓存键
            cache_key = get_cache_key(prefix, *args, **kwargs)
            
            # 尝试从缓存获取
            cached_value = get_cache(cache_key)
            if cached_value is not None:
                return cached_value
            
            # 执行函数
            result = func(*args, **kwargs)
            
            # 设置缓存
            set_cache(cache_key, result, ttl)
            
            return result
        return wrapper
    return decorator


# 查询性能监控
_query_performance: Dict[str, list] = defaultdict(list)
_performance_lock = Lock()

# 慢查询告警配置
_slow_query_threshold_ms = 1000.0  # 默认1秒
_slow_queries: list = []  # 慢查询记录
_max_slow_query_records = 100  # 最多保留100条慢查询记录

# 响应时间分布统计
_response_time_distribution: Dict[str, Dict[str, int]] = defaultdict(lambda: {
    '0-100ms': 0,
    '100-500ms': 0,
    '500-1000ms': 0,
    '1000-3000ms': 0,
    '3000ms+': 0
})

# 并发请求统计
_active_requests: Dict[str, float] = {}  # 请求ID -> 开始时间
_max_concurrent_requests = 0
_current_concurrent_requests = 0


def set_slow_query_threshold(threshold_ms: float):
    """
    设置慢查询阈值
    
    Args:
        threshold_ms: 慢查询阈值（毫秒）
    """
    global _slow_query_threshold_ms
    _slow_query_threshold_ms = max(100.0, threshold_ms)  # 最小100ms
    logger.info(f"慢查询阈值已设置为: {_slow_query_threshold_ms}ms")


def get_slow_query_threshold() -> float:
    """
    获取慢查询阈值
    
    Returns:
        float: 慢查询阈值（毫秒）
    """
    return _slow_query_threshold_ms


def record_query_performance(query_type: str, duration_ms: float, query: Optional[str] = None):
    """
    记录查询性能
    
    Args:
        query_type: 查询类型（如：search, get_all, export等）
        duration_ms: 查询耗时（毫秒）
        query: 查询SQL（可选）
    """
    global _slow_queries, _max_slow_query_records
    
    with _performance_lock:
        # 记录查询性能
        _query_performance[query_type].append({
            'duration_ms': duration_ms,
            'timestamp': time.time(),
            'query': query
        })
        
        # 只保留最近1000条记录
        if len(_query_performance[query_type]) > 1000:
            _query_performance[query_type] = _query_performance[query_type][-1000:]
        
        # 更新响应时间分布
        if duration_ms < 100:
            _response_time_distribution[query_type]['0-100ms'] += 1
        elif duration_ms < 500:
            _response_time_distribution[query_type]['100-500ms'] += 1
        elif duration_ms < 1000:
            _response_time_distribution[query_type]['500-1000ms'] += 1
        elif duration_ms < 3000:
            _response_time_distribution[query_type]['1000-3000ms'] += 1
        else:
            _response_time_distribution[query_type]['3000ms+'] += 1
        
        # 慢查询告警
        if duration_ms >= _slow_query_threshold_ms:
            slow_query_record = {
                'query_type': query_type,
                'duration_ms': duration_ms,
                'timestamp': time.time(),
                'query': query[:500] if query else None  # 限制查询长度
            }
            
            _slow_queries.append(slow_query_record)
            
            # 只保留最近N条慢查询记录
            if len(_slow_queries) > _max_slow_query_records:
                _slow_queries = _slow_queries[-_max_slow_query_records:]
            
            # 记录警告日志
            logger.warning(
                f"慢查询告警: {query_type} 耗时 {duration_ms:.2f}ms (阈值: {_slow_query_threshold_ms}ms)",
                extra={
                    'query_type': query_type,
                    'duration_ms': duration_ms,
                    'threshold_ms': _slow_query_threshold_ms,
                    'query_preview': query[:200] if query else None
                }
            )


def get_query_performance_stats() -> Dict[str, Any]:
    """
    获取查询性能统计
    
    Returns:
        Dict: 性能统计信息，包括：
            - 基本统计（count, avg, min, max, p95, p99）
            - 响应时间分布
            - 慢查询数量
            - 并发请求统计
    """
    with _performance_lock:
        stats = {}
        for query_type, records in _query_performance.items():
            if not records:
                continue
            
            durations = [r['duration_ms'] for r in records]
            sorted_durations = sorted(durations)
            count = len(durations)
            
            stats[query_type] = {
                'count': count,
                'avg_duration_ms': round(sum(durations) / count, 2) if count > 0 else 0,
                'min_duration_ms': round(min(durations), 2) if durations else 0,
                'max_duration_ms': round(max(durations), 2) if durations else 0,
                'p50_duration_ms': round(sorted_durations[int(count * 0.50)], 2) if count > 0 else 0,
                'p95_duration_ms': round(sorted_durations[int(count * 0.95)], 2) if count > 0 else 0,
                'p99_duration_ms': round(sorted_durations[int(count * 0.99)], 2) if count > 0 else 0,
                'response_time_distribution': dict(_response_time_distribution.get(query_type, {})),
                'slow_query_count': sum(1 for r in _slow_queries if r['query_type'] == query_type)
            }
        
        # 添加全局统计
        stats['_global'] = {
            'slow_query_threshold_ms': _slow_query_threshold_ms,
            'total_slow_queries': len(_slow_queries),
            'current_concurrent_requests': _current_concurrent_requests,
            'max_concurrent_requests': _max_concurrent_requests
        }
        
        return stats


def get_slow_queries(limit: int = 50) -> list:
    """
    获取慢查询记录
    
    Args:
        limit: 返回记录数量限制
    
    Returns:
        list: 慢查询记录列表（按时间倒序）
    """
    with _performance_lock:
        # 返回最近的慢查询记录
        return _slow_queries[-limit:][::-1]  # 倒序，最新的在前


def clear_slow_queries():
    """清除慢查询记录"""
    global _slow_queries
    with _performance_lock:
        _slow_queries.clear()
        logger.info("慢查询记录已清除")


def record_request_start(request_id: str):
    """
    记录请求开始（用于并发统计）
    
    Args:
        request_id: 请求ID
    """
    global _active_requests, _current_concurrent_requests, _max_concurrent_requests
    
    with _performance_lock:
        _active_requests[request_id] = time.time()
        _current_concurrent_requests = len(_active_requests)
        if _current_concurrent_requests > _max_concurrent_requests:
            _max_concurrent_requests = _current_concurrent_requests


def record_request_end(request_id: str):
    """
    记录请求结束（用于并发统计）
    
    Args:
        request_id: 请求ID
    """
    global _active_requests, _current_concurrent_requests
    
    with _performance_lock:
        if request_id in _active_requests:
            del _active_requests[request_id]
            _current_concurrent_requests = len(_active_requests)


def get_concurrent_stats() -> Dict[str, Any]:
    """
    获取并发请求统计
    
    Returns:
        Dict: 并发统计信息
    """
    with _performance_lock:
        return {
            'current_concurrent_requests': _current_concurrent_requests,
            'max_concurrent_requests': _max_concurrent_requests,
            'active_request_count': len(_active_requests)
        }


def analyze_query_indexes(conn, query: str, params: tuple = ()) -> Dict[str, Any]:
    """
    分析查询的索引使用情况（MySQL）
    
    Args:
        conn: 数据库连接
        query: SQL查询
        params: 查询参数
    
    Returns:
        Dict: 索引分析结果
    """
    from utils.db import is_mysql
    
    if not is_mysql():
        return {'supported': False, 'message': '索引分析仅支持MySQL'}
    
    try:
        cursor = conn.cursor()
        # 使用EXPLAIN分析查询
        explain_query = f"EXPLAIN {query}"
        cursor.execute(explain_query, params)
        explain_result = cursor.fetchall()
        
        analysis = {
            'supported': True,
            'query': query,
            'explain_result': []
        }
        
        for row in explain_result:
            if isinstance(row, dict):
                analysis['explain_result'].append(dict(row))
            else:
                # 转换为字典
                columns = [desc[0] for desc in cursor.description] if cursor.description else []
                analysis['explain_result'].append(dict(zip(columns, row)))
        
        return analysis
    except Exception as e:
        logger.warning(f"查询索引分析失败: {e}")
        return {'supported': True, 'error': str(e)}


def get_database_indexes(conn) -> Dict[str, Any]:
    """
    获取数据库索引信息
    
    Args:
        conn: 数据库连接
    
    Returns:
        Dict: 索引信息
    """
    from utils.db import is_mysql, get_param_placeholder
    
    indexes_info = {}
    
    try:
        cursor = conn.cursor()
        
        if is_mysql():
            # MySQL: 查询所有表的索引
            cursor.execute("""
                SELECT 
                    TABLE_NAME,
                    INDEX_NAME,
                    COLUMN_NAME,
                    SEQ_IN_INDEX,
                    NON_UNIQUE,
                    INDEX_TYPE
                FROM information_schema.STATISTICS
                WHERE TABLE_SCHEMA = DATABASE()
                ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
            """)
        else:
            # SQLite: 查询索引信息
            cursor.execute("""
                SELECT 
                    name as INDEX_NAME,
                    tbl_name as TABLE_NAME,
                    sql as INDEX_SQL
                FROM sqlite_master
                WHERE type = 'index' AND name NOT LIKE 'sqlite_%'
                ORDER BY tbl_name, name
            """)
        
        rows = cursor.fetchall()
        
        for row in rows:
            if isinstance(row, dict):
                table_name = row.get('TABLE_NAME') or row.get('tbl_name', 'unknown')
                index_name = row.get('INDEX_NAME') or row.get('name', 'unknown')
            else:
                # 转换为字典
                columns = [desc[0] for desc in cursor.description] if cursor.description else []
                row_dict = dict(zip(columns, row))
                table_name = row_dict.get('TABLE_NAME') or row_dict.get('tbl_name', 'unknown')
                index_name = row_dict.get('INDEX_NAME') or row_dict.get('name', 'unknown')
            
            if table_name not in indexes_info:
                indexes_info[table_name] = {}
            if index_name not in indexes_info[table_name]:
                indexes_info[table_name][index_name] = {
                    'columns': [],
                    'unique': row.get('NON_UNIQUE', 0) == 0 if is_mysql() else 'UNIQUE' in str(row.get('INDEX_SQL', '')),
                    'type': row.get('INDEX_TYPE', 'BTREE') if is_mysql() else 'BTREE'
                }
            
            if is_mysql():
                col_name = row.get('COLUMN_NAME')
                if col_name:
                    indexes_info[table_name][index_name]['columns'].append(col_name)
        
        return indexes_info
    except Exception as e:
        logger.warning(f"获取索引信息失败: {e}")
        return {'error': str(e)}

