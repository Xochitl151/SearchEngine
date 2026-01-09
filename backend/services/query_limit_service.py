"""
查询限制服务
提供每日查询限制、分页限制和异常查询监控功能
"""
import os
import time
import logging
import threading
from typing import Optional, Dict, Tuple
from datetime import datetime, timedelta
from collections import defaultdict, deque
from flask import g, request

logger = logging.getLogger("app")

# 配置参数（可通过环境变量配置）
MAX_PAGES_PER_QUERY = int(os.getenv('MAX_PAGES_PER_QUERY', '100'))  # 每次查询最多页数
MAX_DAILY_QUERIES = int(os.getenv('MAX_DAILY_QUERIES', '5000'))  # 每个用户每天最多查询记录数
MAX_DAILY_PAGE_REQUESTS = int(os.getenv('MAX_DAILY_PAGE_REQUESTS', '200'))  # 每个用户每天最多分页请求数
ABNORMAL_PATTERN_THRESHOLD = int(os.getenv('ABNORMAL_PATTERN_THRESHOLD', '50'))  # 异常模式阈值：1小时内超过50次分页请求

# 用户查询记录（用于每日限制和异常检测）
# 结构: {user_id: {'daily_count': int, 'daily_pages': int, 'last_reset': datetime, 'page_history': deque}}
_user_query_records: Dict[int, Dict] = defaultdict(lambda: {
    'daily_count': 0,
    'daily_pages': 0,
    'last_reset': datetime.now().date(),
    'page_history': deque(maxlen=1000)  # 记录最近1000次分页请求的时间
})
_query_records_lock = threading.Lock()

# 异常用户列表（需要额外监控）
_abnormal_users: set = set()
_abnormal_users_lock = threading.Lock()


def reset_daily_count_if_needed(user_id: int) -> None:
    """如果日期已变更，重置每日计数"""
    with _query_records_lock:
        record = _user_query_records[user_id]
        today = datetime.now().date()
        if record['last_reset'] != today:
            record['daily_count'] = 0
            record['daily_pages'] = 0
            record['last_reset'] = today
            record['page_history'].clear()
            logger.info(f"用户 {user_id} 的每日查询计数已重置")


def get_user_daily_count(user_id: int) -> Tuple[int, int]:
    """
    获取用户今日查询计数
    
    Returns:
        Tuple[int, int]: (今日查询记录数, 今日分页请求数)
    """
    reset_daily_count_if_needed(user_id)
    with _query_records_lock:
        record = _user_query_records[user_id]
        return record['daily_count'], record['daily_pages']


def record_query(user_id: int, records_count: int, page: int = 1) -> None:
    """
    记录用户查询
    
    Args:
        user_id: 用户ID
        records_count: 本次查询返回的记录数
        page: 页码
    """
    reset_daily_count_if_needed(user_id)
    now = time.time()
    
    with _query_records_lock:
        record = _user_query_records[user_id]
        record['daily_count'] += records_count
        if page > 1:  # 只统计分页请求（page > 1）
            record['daily_pages'] += 1
            record['page_history'].append(now)
        
        # 检测异常模式
        if _detect_abnormal_pattern(user_id, record):
            with _abnormal_users_lock:
                _abnormal_users.add(user_id)
            logger.warning(
                f"检测到用户 {user_id} 异常查询模式: "
                f"今日已查询 {record['daily_count']} 条记录, "
                f"分页请求 {record['daily_pages']} 次"
            )


def _detect_abnormal_pattern(user_id: int, record: Dict) -> bool:
    """
    检测异常查询模式
    
    异常模式：
    1. 1小时内超过阈值次数的分页请求
    2. 短时间内大量分页查询（连续分页）
    
    Returns:
        bool: 是否为异常模式
    """
    page_history = record['page_history']
    if len(page_history) < 10:  # 至少需要10次请求才检测
        return False
    
    now = time.time()
    one_hour_ago = now - 3600
    
    # 统计1小时内的分页请求数
    recent_pages = [t for t in page_history if t >= one_hour_ago]
    if len(recent_pages) >= ABNORMAL_PATTERN_THRESHOLD:
        return True
    
    # 检测连续分页模式（短时间内大量连续分页）
    if len(recent_pages) >= 20:
        # 检查是否有连续的分页请求（间隔小于5秒）
        consecutive_count = 0
        for i in range(1, len(recent_pages)):
            if recent_pages[i] - recent_pages[i-1] < 5:
                consecutive_count += 1
                if consecutive_count >= 10:  # 连续10次间隔小于5秒
                    return True
            else:
                consecutive_count = 0
    
    return False


def check_page_limit(page: int) -> Tuple[bool, Optional[str]]:
    """
    检查分页限制
    
    Args:
        page: 请求的页码
    
    Returns:
        Tuple[bool, Optional[str]]: (是否允许, 错误消息)
    """
    if page > MAX_PAGES_PER_QUERY:
        return False, f"分页查询超出限制，最多允许查询前 {MAX_PAGES_PER_QUERY} 页"
    return True, None


def check_daily_limit(user_id: int, records_count: int) -> Tuple[bool, Optional[str], Dict]:
    """
    检查每日查询限制
    
    Args:
        user_id: 用户ID
        records_count: 本次查询将返回的记录数
    
    Returns:
        Tuple[bool, Optional[str], Dict]: (是否允许, 错误消息, 当前使用情况)
    """
    reset_daily_count_if_needed(user_id)
    
    with _query_records_lock:
        record = _user_query_records[user_id]
        current_count = record['daily_count']
        current_pages = record['daily_pages']
        
        # 检查记录数限制
        if current_count + records_count > MAX_DAILY_QUERIES:
            remaining = MAX_DAILY_QUERIES - current_count
            return False, f"已达到每日查询限制（{MAX_DAILY_QUERIES} 条），今日还可查询 {remaining} 条", {
                'daily_count': current_count,
                'daily_pages': current_pages,
                'max_daily_queries': MAX_DAILY_QUERIES,
                'max_daily_pages': MAX_DAILY_PAGE_REQUESTS
            }
        
        # 检查分页请求数限制
        if current_pages >= MAX_DAILY_PAGE_REQUESTS:
            return False, f"已达到每日分页请求限制（{MAX_DAILY_PAGE_REQUESTS} 次），请明天再试", {
                'daily_count': current_count,
                'daily_pages': current_pages,
                'max_daily_queries': MAX_DAILY_QUERIES,
                'max_daily_pages': MAX_DAILY_PAGE_REQUESTS
            }
        
        return True, None, {
            'daily_count': current_count,
            'daily_pages': current_pages,
            'max_daily_queries': MAX_DAILY_QUERIES,
            'max_daily_pages': MAX_DAILY_PAGE_REQUESTS
        }


def is_abnormal_user(user_id: int) -> bool:
    """检查用户是否被标记为异常"""
    with _abnormal_users_lock:
        return user_id in _abnormal_users


def get_user_query_stats(user_id: int) -> Dict:
    """获取用户查询统计信息"""
    reset_daily_count_if_needed(user_id)
    with _query_records_lock:
        record = _user_query_records[user_id]
        return {
            'daily_count': record['daily_count'],
            'daily_pages': record['daily_pages'],
            'max_daily_queries': MAX_DAILY_QUERIES,
            'max_daily_pages': MAX_DAILY_PAGE_REQUESTS,
            'max_pages_per_query': MAX_PAGES_PER_QUERY,
            'is_abnormal': is_abnormal_user(user_id)
        }

