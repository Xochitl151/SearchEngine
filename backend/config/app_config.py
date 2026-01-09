"""
应用配置管理
集中管理所有配置项，支持环境变量覆盖，包含配置验证
"""
import os
import string
from typing import Optional, Dict, Any
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class FlaskConfig:
    """Flask应用配置"""
    secret_key: str
    json_as_ascii: bool = False
    templates_auto_reload: bool = True
    send_file_max_age_default: int = 0
    session_cookie_httponly: bool = True
    session_cookie_secure: bool = False


@dataclass
class SecurityConfig:
    """安全相关配置"""
    # SQL注入防护
    allowed_sort_fields: Dict[str, str] = field(default_factory=lambda: {'time': 'time'})
    allowed_sort_orders: set = field(default_factory=lambda: {'asc', 'desc'})
    
    # 输入验证限制
    max_keyword_length: int = 100
    max_source_length: int = 50
    max_page_size: int = 100
    min_page_size: int = 1
    default_page_size: int = 10
    max_runtime_keywords_per_task: int = 10
    
    # 认证配置
    run_token: str = ""
    admin_default_password: str = ""
    session_user_key: str = 'user_id'


@dataclass
class CaptchaConfig:
    """验证码配置"""
    enabled: bool = True
    code_length: int = 5
    expires_seconds: int = 300
    store_limit: int = 1000
    max_attempts: int = 5
    charset: str = ""
    font_path: Optional[str] = None


@dataclass
class LoggingConfig:
    """日志配置"""
    log_format: str = ""  # 'json' 或空字符串
    log_structured: bool = False
    log_max_bytes: int = 10 * 1024 * 1024  # 10MB
    log_backup_count: int = 5
    log_level: str = "INFO"


@dataclass
class RateLimitConfig:
    """速率限制配置"""
    default_limits: list = field(default_factory=lambda: ["200 per hour", "50 per minute"])
    storage_uri: str = "memory://"


@dataclass
class CrawlerConfig:
    """爬虫配置"""
    # 关键词配置
    default_keywords: list = field(default_factory=lambda: ["专线", "短信", "智慧", "公有云", "私有云", "政务云", "云计算", "云", "广东"])
    
    # 通用运行时设置
    headless: bool = True
    timeout_ms: int = 90000
    max_retries: int = 3
    storage_state: str = "storage_state.json"
    
    # 站点特定配置
    site_5_des_keys: list = field(default_factory=lambda: ["1qaz@wsx", "1qaz@wsx3e"])
    request_block_resource_types: list = field(default_factory=lambda: ["image", "font", "media"])
    
    # 代理设置
    proxy_url: str = ""
    proxy_username: Optional[str] = None
    proxy_password: Optional[str] = None
    proxy_api_url: str = ""
    proxy_api_refresh_seconds: int = 300
    proxy_api_max_count: int = 3
    proxy_api_default_scheme: str = "http"
    proxy_api_timeout: int = 15


@dataclass
class AppConfig:
    """应用主配置类"""
    flask: FlaskConfig
    security: SecurityConfig
    captcha: CaptchaConfig
    logging: LoggingConfig
    rate_limit: RateLimitConfig
    crawler: CrawlerConfig
    
    # 应用路径
    template_dir: Path
    static_dir: Path
    base_dir: Path
    logs_dir: Path
    
    # 环境
    environment: str = "production"
    port: int = 5000
    debug: bool = False
    
    # 可选功能
    pil_available: bool = False
    flask_limiter_available: bool = False
    github_sync_available: bool = False


def _get_flask_config() -> FlaskConfig:
    """获取Flask配置"""
    secret_key = os.getenv('FLASK_SECRET_KEY', '').strip()
    if not secret_key:
        import secrets
        secret_key = secrets.token_urlsafe(32)
    
    return FlaskConfig(
        secret_key=secret_key,
        json_as_ascii=False,
        templates_auto_reload=True,
        send_file_max_age_default=0,
        session_cookie_httponly=True,
        session_cookie_secure=os.getenv('FLASK_SESSION_SECURE', 'false').lower() == 'true'
    )


def _get_security_config() -> SecurityConfig:
    """获取安全配置"""
    # RUN_TOKEN 默认值（本地开发使用），可通过环境变量覆盖
    run_token = (os.getenv('RUN_TOKEN') or 'zgl6688Run').strip()
    if not run_token:
        raise RuntimeError(
            "RUN_TOKEN 未配置：请设置运行任务接口所需的管理 Token，例如 "
            "PowerShell: $env:RUN_TOKEN='your-run-token'"
        )
    
    return SecurityConfig(
        allowed_sort_fields={'time': 'time'},
        allowed_sort_orders={'asc', 'desc'},
        max_keyword_length=100,
        max_source_length=50,
        max_page_size=100,
        min_page_size=1,
        default_page_size=10,
        max_runtime_keywords_per_task=10,
        run_token=run_token,
        admin_default_password=(os.getenv('ADMIN_DEFAULT_PASSWORD') or '').strip(),
        session_user_key='user_id'
    )


def _get_captcha_config() -> CaptchaConfig:
    """获取验证码配置"""
    enabled = os.getenv('REGISTRATION_CAPTCHA_ENABLED', 'true').lower() == 'true'
    code_length = max(4, int(os.getenv('CAPTCHA_CODE_LENGTH', '5')))
    expires_seconds = max(60, int(os.getenv('CAPTCHA_EXPIRES_SECONDS', '300')))
    store_limit = max(200, int(os.getenv('CAPTCHA_STORE_LIMIT', '1000')))
    max_attempts = max(1, int(os.getenv('CAPTCHA_MAX_ATTEMPTS', '5')))
    charset = ''.join(ch for ch in (string.ascii_uppercase + string.digits) if ch not in {'O', '0', 'I', '1'})
    font_path = (os.getenv('CAPTCHA_FONT_PATH') or '').strip() or None
    
    return CaptchaConfig(
        enabled=enabled,
        code_length=code_length,
        expires_seconds=expires_seconds,
        store_limit=store_limit,
        max_attempts=max_attempts,
        charset=charset,
        font_path=font_path
    )


def _get_logging_config() -> LoggingConfig:
    """获取日志配置"""
    log_format_env = os.getenv('LOG_FORMAT', '').strip().lower()
    if log_format_env:
        structured = log_format_env == 'json'
    else:
        structured_env = os.getenv('LOG_STRUCTURED')
        structured = False if structured_env is None else structured_env.lower() == 'true'
    
    return LoggingConfig(
        log_format=log_format_env,
        log_structured=structured,
        log_max_bytes=int(os.getenv('LOG_MAX_BYTES', str(10 * 1024 * 1024))),
        log_backup_count=int(os.getenv('LOG_BACKUP_COUNT', '5')),
        log_level=os.getenv('LOG_LEVEL', 'INFO')
    )


def _get_rate_limit_config() -> RateLimitConfig:
    """获取速率限制配置"""
    return RateLimitConfig(
        default_limits=["200 per hour", "50 per minute"],
        storage_uri="memory://"
    )


def _get_user_keywords() -> list:
    """
    从数据库读取用户自定义关键词
    
    Returns:
        List[str]: 用户启用的关键词列表
    """
    try:
        from utils.db import get_db_connection, get_param_placeholder
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        cursor.execute(f'SELECT keyword FROM user_keywords WHERE enabled = {placeholder}', (1,))
        keywords = [row[0] for row in cursor.fetchall()]
        return keywords
    except Exception:
        # 如果数据库不存在或出错，返回空列表
        return []


def _get_crawler_config() -> CrawlerConfig:
    """获取爬虫配置"""
    # 默认关键词
    default_keywords = ["专线", "短信", "智慧", "公有云", "私有云", "政务云", "云计算", "云", "广东"]
    
    # 获取关键词（优先级：环境变量 > 数据库用户关键词 + 默认关键词 > 默认关键词）
    crawler_keywords_env = os.getenv('CRAWLER_KEYWORDS', '').strip()
    if crawler_keywords_env:
        keywords = [kw.strip() for kw in crawler_keywords_env.split(',') if kw.strip()]
    else:
        user_keywords = _get_user_keywords()
        keywords = list(set(default_keywords + user_keywords))
    
    return CrawlerConfig(
        default_keywords=default_keywords,
        headless=os.getenv('HEADLESS', 'True').lower() == 'true',
        timeout_ms=int(os.getenv('TIMEOUT_MS', '90000')),
        max_retries=int(os.getenv('MAX_RETRIES', '3')),
        storage_state=os.getenv('STORAGE_STATE', 'storage_state.json'),
        site_5_des_keys=["1qaz@wsx", "1qaz@wsx3e"],
        request_block_resource_types=["image", "font", "media"],
        proxy_url=os.getenv('PROXY_URL', '').strip(),
        proxy_username=os.getenv('PROXY_USERNAME', '').strip() or None,
        proxy_password=os.getenv('PROXY_PASSWORD', '').strip() or None,
        proxy_api_url=os.getenv('PROXY_API_URL', '').strip(),
        proxy_api_refresh_seconds=int(os.getenv('PROXY_API_REFRESH_SECONDS', '300')),
        proxy_api_max_count=int(os.getenv('PROXY_API_MAX_COUNT', '3')),
        proxy_api_default_scheme=os.getenv('PROXY_API_DEFAULT_SCHEME', 'http').strip() or 'http',
        proxy_api_timeout=int(os.getenv('PROXY_API_TIMEOUT', '15'))
    )


# 向后兼容的全局变量
DEFAULT_KEYWORDS = ["专线", "短信", "智慧", "公有云", "私有云", "政务云", "云计算", "云", "广东"]


def get_keywords() -> list:
    """
    获取当前使用的关键词列表（合并默认和用户关键词）
    
    Returns:
        List[str]: 关键词列表
    """
    crawler_keywords_env = os.getenv('CRAWLER_KEYWORDS', '').strip()
    if crawler_keywords_env:
        return [kw.strip() for kw in crawler_keywords_env.split(',') if kw.strip()]
    else:
        user_keywords = _get_user_keywords()
        return list(set(DEFAULT_KEYWORDS + user_keywords))


def _check_captcha_dependencies(config: CaptchaConfig) -> None:
    """检查验证码依赖"""
    if config.enabled:
        try:
            from PIL import Image
        except ImportError:
            raise RuntimeError("注册验证码已启用，但 Pillow 未安装。请运行: pip install Pillow")


def get_app_config() -> AppConfig:
    """
    获取应用配置（单例模式）
    
    Returns:
        AppConfig: 应用配置对象
    """
    from paths import BASE_DIR, LOGS_DIR
    
    flask_config = _get_flask_config()
    security_config = _get_security_config()
    captcha_config = _get_captcha_config()
    logging_config = _get_logging_config()
    rate_limit_config = _get_rate_limit_config()
    crawler_config = _get_crawler_config()
    
    # 检查依赖
    _check_captcha_dependencies(captcha_config)
    
    # 检查可选功能
    try:
        from PIL import Image
        pil_available = True
    except ImportError:
        pil_available = False
    
    try:
        from flask_limiter import Limiter
        flask_limiter_available = True
    except ImportError:
        flask_limiter_available = False
    
    try:
        from utils.github_sync import sync_sms_json_to_github
        github_sync_available = True
    except ImportError:
        github_sync_available = False
    
    template_dir = BASE_DIR / 'templates'
    static_dir = BASE_DIR / 'static'
    
    return AppConfig(
        flask=flask_config,
        security=security_config,
        captcha=captcha_config,
        logging=logging_config,
        rate_limit=rate_limit_config,
        crawler=crawler_config,
        template_dir=template_dir,
        static_dir=static_dir,
        base_dir=BASE_DIR,
        logs_dir=LOGS_DIR,
        environment=os.getenv('ENVIRONMENT', 'production'),
        port=int(os.getenv('PORT', '5000')),
        debug=os.getenv('FLASK_DEBUG', '0') == '1',
        pil_available=pil_available,
        flask_limiter_available=flask_limiter_available,
        github_sync_available=github_sync_available
    )

