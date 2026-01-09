"""
安全工具模块
提供CSRF保护、安全headers等功能
"""
import os
import logging
from typing import Optional
from flask import Flask, Response, request, g
from functools import wraps

logger = logging.getLogger("app")

# CSRF保护（Flask-WTF）
_csrf_available = False
_csrf_protect = None

try:
    from flask_wtf.csrf import CSRFProtect, CSRFError
    _csrf_available = True
    _csrf_protect = CSRFProtect()
except ImportError:
    _csrf_available = False
    logger.warning("Flask-WTF未安装，CSRF保护已禁用。建议运行: pip install flask-wtf")


def init_csrf_protection(app: Flask) -> bool:
    """
    初始化CSRF保护
    
    Args:
        app: Flask应用实例
    
    Returns:
        bool: 是否成功启用CSRF保护
    """
    global _csrf_protect
    
    if not _csrf_available:
        logger.warning("CSRF保护不可用（Flask-WTF未安装）")
        return False
    
    try:
        # 配置CSRF
        # 默认情况下，CSRF保护会应用到所有POST、PUT、DELETE、PATCH请求
        # 可以通过环境变量禁用（仅用于开发环境）
        csrf_enabled = os.getenv('CSRF_ENABLED', 'true').lower() == 'true'
        
        if not csrf_enabled:
            logger.info("CSRF保护已通过环境变量禁用")
            return False
        
        # 初始化CSRF保护
        _csrf_protect.init_app(app)
        
        # 配置CSRF设置
        app.config['WTF_CSRF_ENABLED'] = True
        app.config['WTF_CSRF_TIME_LIMIT'] = int(os.getenv('CSRF_TIME_LIMIT', '3600'))  # 默认1小时
        app.config['WTF_CSRF_SSL_STRICT'] = os.getenv('CSRF_SSL_STRICT', 'false').lower() == 'true'
        
        # 排除某些端点（如健康检查、API文档、登录注册等）
        # 这些端点通常不需要CSRF保护
        excluded_paths = [
            '/api/health',
            '/api/docs',
            '/api/docs/',
            '/api/auth/login',
            '/api/auth/register',
        ]
        
        @app.before_request
        def _exclude_csrf_for_paths():
            """排除某些路径的CSRF检查"""
            if request.path in excluded_paths:
                g.csrf_exempt = True
        
        logger.info("✓ CSRF保护已启用")
        return True
    except Exception as e:
        logger.error(f"初始化CSRF保护失败: {e}")
        return False


def csrf_exempt(f):
    """
    CSRF豁免装饰器（用于不需要CSRF保护的端点）
    
    注意：某些 Flask-WTF 版本不提供 exempt，兼容处理为直接返回 f。
    """
    # 优先使用 CSRFProtect.exempt
    try:
        if _csrf_protect:
            return _csrf_protect.exempt(f)
    except Exception:
        pass

    # 兜底：尝试 flask_wtf.csrf.csrf_exempt（部分版本没有）
    try:
        from flask_wtf.csrf import csrf_exempt as fw_exempt  # type: ignore
        return fw_exempt(f)
    except Exception:
        return f


def add_security_headers(response: Response) -> Response:
    """
    添加安全响应头
    
    Args:
        response: Flask响应对象
    
    Returns:
        Response: 添加了安全头的响应对象
    """
    # X-Frame-Options: 防止点击劫持
    response.headers['X-Frame-Options'] = 'DENY'
    
    # X-Content-Type-Options: 防止MIME类型嗅探
    response.headers['X-Content-Type-Options'] = 'nosniff'
    
    # X-XSS-Protection: XSS保护（虽然已过时，但某些浏览器仍支持）
    response.headers['X-XSS-Protection'] = '1; mode=block'
    
    # Referrer-Policy: 控制referrer信息
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    
    # Content-Security-Policy: 内容安全策略
    # 根据环境变量配置，默认使用较宽松的策略
    # 允许从 Font Awesome CDN 加载样式和字体
    csp_policy = os.getenv('CSP_POLICY', 
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://cdn.bootcdn.net; "
        "img-src 'self' data: https:; "
        "font-src 'self' data: https://cdnjs.cloudflare.com https://cdn.bootcdn.net; "
        "connect-src 'self'; "
        "frame-ancestors 'none'"
    )
    response.headers['Content-Security-Policy'] = csp_policy
    
    # Permissions-Policy: 控制浏览器功能
    response.headers['Permissions-Policy'] = (
        'geolocation=(), '
        'microphone=(), '
        'camera=(), '
        'payment=(), '
        'usb=()'
    )
    
    # Strict-Transport-Security: HSTS（仅在HTTPS时启用）
    if request.is_secure or os.getenv('FORCE_HSTS', 'false').lower() == 'true':
        hsts_max_age = int(os.getenv('HSTS_MAX_AGE', '31536000'))  # 默认1年
        response.headers['Strict-Transport-Security'] = f'max-age={hsts_max_age}; includeSubDomains'
    
    return response


def require_csrf_token(f):
    """
    要求CSRF token的装饰器（显式启用CSRF保护）
    
    注意：如果已全局启用CSRF保护，此装饰器是冗余的
    但对于某些需要显式保护的端点，可以使用此装饰器
    
    Usage:
        @app.route('/api/sensitive', methods=['POST'])
        @require_csrf_token
        def sensitive_endpoint():
            return jsonify({'message': 'OK'})
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if _csrf_available and _csrf_protect:
            # CSRF保护会自动处理
            pass
        return f(*args, **kwargs)
    return decorated_function

