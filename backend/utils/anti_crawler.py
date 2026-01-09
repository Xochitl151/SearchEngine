"""
反爬虫工具模块
提供IP黑名单、User-Agent检测、请求频率异常检测等功能
"""
import os
import time
import logging
import threading
from typing import Optional, Set, Dict, Tuple
from collections import defaultdict, deque
from datetime import datetime, timedelta
from flask import request, jsonify, g

logger = logging.getLogger("app")

# IP黑名单和白名单（从环境变量读取）
BLOCKED_IPS: Set[str] = set()
ALLOWED_IPS: Set[str] = set()

# 请求历史记录（用于异常检测）
_request_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=1000))
_request_history_lock = threading.Lock()

# 可疑IP列表（需要验证码）
_suspicious_ips: Set[str] = set()
_suspicious_ips_lock = threading.Lock()

# 配置参数
ABNORMAL_REQUEST_THRESHOLD = int(os.getenv('ABNORMAL_REQUEST_THRESHOLD', '100'))  # 1小时内超过100次请求视为异常
ABNORMAL_TIME_WINDOW = int(os.getenv('ABNORMAL_TIME_WINDOW', '3600'))  # 时间窗口：1小时（秒）
SUSPICIOUS_IP_DURATION = int(os.getenv('SUSPICIOUS_IP_DURATION', '3600'))  # 可疑IP标记持续时间：1小时（秒）

# 可疑User-Agent列表
SUSPICIOUS_USER_AGENTS = [
    'scrapy', 'requests', 'curl', 'wget', 'python-requests',
    'go-http-client', 'java/', 'okhttp', 'apache-httpclient',
    'postman', 'insomnia', 'httpie', 'rest-client'
]


def init_ip_lists():
    """初始化IP黑名单和白名单"""
    global BLOCKED_IPS, ALLOWED_IPS
    
    blocked_ips_env = os.getenv('BLOCKED_IPS', '').strip()
    allowed_ips_env = os.getenv('ALLOWED_IPS', '').strip()
    
    if blocked_ips_env:
        BLOCKED_IPS = set(ip.strip() for ip in blocked_ips_env.split(',') if ip.strip())
        logger.info(f"已加载 {len(BLOCKED_IPS)} 个IP到黑名单")
    
    if allowed_ips_env:
        ALLOWED_IPS = set(ip.strip() for ip in allowed_ips_env.split(',') if ip.strip())
        logger.info(f"已加载 {len(ALLOWED_IPS)} 个IP到白名单")


def get_client_ip() -> str:
    """获取客户端真实IP地址"""
    # 优先从X-Forwarded-For获取（适用于反向代理）
    forwarded_for = request.headers.get('X-Forwarded-For')
    if forwarded_for:
        # X-Forwarded-For可能包含多个IP，取第一个
        ip = forwarded_for.split(',')[0].strip()
        if ip:
            return ip
    
    # 其次从X-Real-IP获取
    real_ip = request.headers.get('X-Real-IP')
    if real_ip:
        return real_ip.strip()
    
    # 最后使用remote_addr
    return request.remote_addr or 'unknown'


def is_ip_blocked(ip: str) -> bool:
    """检查IP是否在黑名单中"""
    if not BLOCKED_IPS:
        return False
    return ip in BLOCKED_IPS


def is_ip_allowed(ip: str) -> bool:
    """检查IP是否在白名单中（如果设置了白名单，则只允许白名单IP）"""
    if not ALLOWED_IPS:
        return True  # 未设置白名单，允许所有IP
    return ip in ALLOWED_IPS


def is_suspicious_user_agent(user_agent: str) -> bool:
    """检测可疑的User-Agent"""
    if not user_agent:
        return True  # 没有User-Agent视为可疑
    
    user_agent_lower = user_agent.lower()
    return any(suspicious in user_agent_lower for suspicious in SUSPICIOUS_USER_AGENTS)


def record_request(ip: str, path: str):
    """记录请求历史"""
    now = time.time()
    
    with _request_history_lock:
        key = f"{ip}:{path}"
        _request_history[key].append(now)
        
        # 清理过期记录（超过时间窗口的记录）
        cutoff_time = now - ABNORMAL_TIME_WINDOW
        while _request_history[key] and _request_history[key][0] < cutoff_time:
            _request_history[key].popleft()


def is_abnormal_request_frequency(ip: str, path: str) -> Tuple[bool, int]:
    """
    检测请求频率是否异常
    
    Returns:
        Tuple[bool, int]: (是否异常, 请求次数)
    """
    key = f"{ip}:{path}"
    
    with _request_history_lock:
        requests = _request_history.get(key, deque())
        if not requests:
            return False, 0
        
        now = time.time()
        cutoff_time = now - ABNORMAL_TIME_WINDOW
        
        # 统计时间窗口内的请求数
        recent_requests = [req_time for req_time in requests if req_time >= cutoff_time]
        count = len(recent_requests)
        
        is_abnormal = count >= ABNORMAL_REQUEST_THRESHOLD
        
        if is_abnormal:
            logger.warning(
                f"检测到异常请求频率: IP={ip}, Path={path}, "
                f"过去{ABNORMAL_TIME_WINDOW}秒内请求{count}次"
            )
        
        return is_abnormal, count


def mark_suspicious_ip(ip: str):
    """标记IP为可疑（需要验证码）"""
    with _suspicious_ips_lock:
        _suspicious_ips.add(ip)
        logger.warning(f"标记可疑IP: {ip}")


def is_suspicious_ip(ip: str) -> bool:
    """检查IP是否被标记为可疑"""
    with _suspicious_ips_lock:
        return ip in _suspicious_ips


def clear_suspicious_ip(ip: str):
    """清除可疑IP标记"""
    with _suspicious_ips_lock:
        _suspicious_ips.discard(ip)


def check_anti_crawler() -> Optional[Tuple[Dict, int]]:
    """
    综合反爬虫检查
    
    Returns:
        None: 通过检查
        Tuple[Dict, int]: (错误响应, 状态码) - 未通过检查
    """
    client_ip = get_client_ip()
    user_agent = request.headers.get('User-Agent', '')
    path = request.path
    
    # 1. 检查IP黑名单
    if is_ip_blocked(client_ip):
        logger.warning(f"黑名单IP访问被拒绝: {client_ip}, Path={path}")
        return jsonify({
            'error': '访问被拒绝',
            'status_code': 403,
            'error_code': 'IP_BLOCKED'
        }), 403
    
    # 2. 检查IP白名单（如果设置了白名单）
    if not is_ip_allowed(client_ip):
        logger.warning(f"非白名单IP访问被拒绝: {client_ip}, Path={path}")
        return jsonify({
            'error': '访问被拒绝',
            'status_code': 403,
            'error_code': 'IP_NOT_ALLOWED'
        }), 403
    
    # 3. 检测可疑User-Agent
    if is_suspicious_user_agent(user_agent):
        logger.info(f"检测到可疑User-Agent: {user_agent}, IP={client_ip}")
        # 标记为可疑IP，但不直接拒绝（可能误判正常用户）
        mark_suspicious_ip(client_ip)
    
    # 4. 记录请求并检测异常频率
    record_request(client_ip, path)
    is_abnormal, request_count = is_abnormal_request_frequency(client_ip, path)
    
    if is_abnormal:
        # 标记为可疑IP
        mark_suspicious_ip(client_ip)
        
        # 对于异常频繁的请求，直接拒绝
        logger.warning(
            f"拒绝异常频繁请求: IP={client_ip}, Path={path}, "
            f"过去{ABNORMAL_TIME_WINDOW}秒内请求{request_count}次"
        )
        return jsonify({
            'error': '请求过于频繁，请稍后再试',
            'status_code': 429,
            'error_code': 'RATE_LIMIT_EXCEEDED',
            'retry_after': ABNORMAL_TIME_WINDOW
        }), 429
    
    # 5. 检查用户异常查询模式（如果已登录）
    try:
        from services.auth_service import auth_service
        from services.query_limit_service import is_abnormal_user
        current_user = auth_service.get_current_user()
        if current_user:
            user_id = current_user.get('id')
            if user_id and is_abnormal_user(user_id):
                # 记录异常用户访问
                logger.warning(
                    f"异常用户访问: UserID={user_id}, IP={client_ip}, Path={path}"
                )
                # 对于搜索和查询接口，可以要求验证码或限制访问
                if path in ['/api/search', '/api/sms']:
                    g.requires_captcha = True
    except Exception as e:
        # 如果导入失败或检查出错，不影响正常流程
        logger.debug(f"检查用户异常查询模式失败: {e}")
    
    # 6. 检查是否被标记为可疑IP（需要验证码）
    # 注意：这个检查不在这里直接拒绝，而是返回一个标志，让调用者决定是否需要验证码
    if is_suspicious_ip(client_ip):
        g.requires_captcha = True
    else:
        if not hasattr(g, 'requires_captcha'):
            g.requires_captcha = False
    
    return None  # 通过检查


def requires_captcha_check() -> bool:
    """检查当前请求是否需要验证码"""
    return getattr(g, 'requires_captcha', False)


# 初始化IP列表
init_ip_lists()

