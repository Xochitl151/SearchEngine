"""
Flask 后端应用 - 项目招投标搜索引擎
功能：
    - 提供 RESTful API 接口，支持数据查询、搜索、筛选
    - 管理爬虫任务执行状态（防止并发执行）
    - 数据导入和数据库管理
    - 前端页面服务
"""

# ==================== 导入模块 ====================
import sys
from pathlib import Path

# 获取当前文件的绝对路径
current_file_path = Path(__file__).resolve()
# 获取当前文件所在的目录 (backend)
current_dir = current_file_path.parent
# 获取项目根目录 (SearchEngine)
project_root = current_dir.parent

# 将项目根目录添加到 Python 路径，以便可以进行绝对导入
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import logging
import time
import uuid
import secrets
from datetime import datetime
from collections import defaultdict
from functools import wraps
from flask import Flask, jsonify, request, render_template, g, Response, session
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import RequestEntityTooLarge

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

# get_integrity_error 已移至 utils/db.py 统一管理
import threading
from typing import Optional, Any, Type, Union, Dict, Callable, Tuple
from pathlib import Path

# 计算项目根目录并添加到 sys.path
# 这确保了即使直接运行 app.py 也能正确解析 'backend' 包
current_dir = Path(__file__).resolve().parent
project_root = current_dir.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 可选导入：速率限制（如果未安装 flask-limiter，则跳过）
try:
    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address
    FLASK_LIMITER_AVAILABLE = True
except ImportError:
    FLASK_LIMITER_AVAILABLE = False
    # logger 还未定义，稍后在 logger 定义后记录警告

# 导入数据处理工具模块
from utils.data_processor import process_data, clean_data_item
from utils.logger import setup_logging
from paths import SMS_JSON_PATH, DATABASE_PATH, LOGS_DIR
BASE_DIR = project_root # 使用之前定义的 project_root 作为 BASE_DIR

# 导入数据库抽象层
from utils.db import (
    get_db_connection,
    close_db_connection,
    get_db_type,
    get_param_placeholder,
    is_mysql,
    is_sqlite,
    adapt_sql_for_db,
    check_column_exists,
    check_index_exists,
    check_table_exists,
    DatabaseContext
)

# 导入公共工具函数
from utils.common import safe_row_to_dict, extract_first_value

# 导入数据服务和数据库初始化模块
from services.data_service import (
    import_data,
    check_and_auto_import_data,
    extract_source,
)
from utils.db_init import (
    init_db,
    update_last_updated_from_db,
    get_last_updated_time,
)

# 导入异常处理模块
from utils.exception_handler import (
    exception_handler,
    handle_exception,
    init_error_monitoring,
    safe_execute
)

# 导入安全模块
from utils.security import (
    init_csrf_protection,
    add_security_headers,
    csrf_exempt
)

# 导入性能监控模块（增强版）
from utils.performance import (
    record_request_start,
    record_request_end,
    set_slow_query_threshold,
    get_slow_queries
)

# 导入 GitHub 同步模块（可选）
try:
    from utils.github_sync import sync_sms_json_to_github  # type: ignore[reportMissingModuleSource]  # 可选模块
    GITHUB_SYNC_AVAILABLE = True
except ImportError:
    GITHUB_SYNC_AVAILABLE = False
    # logger 还未定义，使用 print 或稍后在 logger 定义后记录

# ==================== Flask 应用初始化 ====================
TEMPLATE_DIR = BASE_DIR / 'templates'
STATIC_DIR = BASE_DIR / 'static'
RUN_SPIDERS_SCRIPT = Path(__file__).resolve().parent / 'run_spiders.py'
app = Flask(
    __name__,
    template_folder=str(TEMPLATE_DIR),
    static_folder=str(STATIC_DIR)
)
app.config['JSON_AS_ASCII'] = False  # 确保中文正常显示
app.config['TEMPLATES_AUTO_RELOAD'] = True  # 模板自动刷新
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # 禁止静态资源缓存（开发期）

# 请求体大小限制（防止过大的请求导致资源耗尽）
# 默认16MB，可通过环境变量 MAX_CONTENT_LENGTH 自定义（单位：字节）
max_content_length = int(os.getenv('MAX_CONTENT_LENGTH', 16 * 1024 * 1024))  # 默认16MB
app.config['MAX_CONTENT_LENGTH'] = max_content_length

# Flask session 密钥（用于加密 session cookie，维护登录状态）
# 如果未设置，会自动生成一个随机密钥（每次启动都不同，不推荐用于生产环境）
flask_secret_key = os.getenv('FLASK_SECRET_KEY', '').strip()
_flask_secret_auto_generated = False
if not flask_secret_key:
    import secrets
    flask_secret_key = secrets.token_urlsafe(32)  # 生成32字节的随机密钥
    _flask_secret_auto_generated = True  # 标记为自动生成，稍后输出警告
app.secret_key = flask_secret_key
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = os.getenv('FLASK_SESSION_SECURE', 'false').lower() == 'true'  # HTTPS 时启用

# 会话过期时间配置（单位：秒）
# 默认7天（604800秒），可通过环境变量 SESSION_LIFETIME 自定义
# 设置为 None 表示使用会话cookie（浏览器关闭时过期）
from datetime import timedelta
session_lifetime = os.getenv('SESSION_LIFETIME', '').strip()
_session_config_info = None  # 保存配置信息，等logger定义后记录
if session_lifetime:
    try:
        lifetime_seconds = int(session_lifetime)
        app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(seconds=lifetime_seconds)
        # 同时设置cookie的最大存活时间（Flask需要这个才能让cookie过期）
        app.config['SESSION_COOKIE_MAX_AGE'] = lifetime_seconds
        # 转换为可读格式
        if lifetime_seconds < 60:
            lifetime_str = f"{lifetime_seconds}秒"
        elif lifetime_seconds < 3600:
            lifetime_str = f"{lifetime_seconds // 60}分钟"
        elif lifetime_seconds < 86400:
            lifetime_str = f"{lifetime_seconds // 3600}小时"
        else:
            lifetime_str = f"{lifetime_seconds // 86400}天"
        _session_config_info = f"✓ 会话过期时间已设置: {lifetime_str} ({lifetime_seconds}秒)"
    except ValueError:
        _session_config_info = f"⚠️ 无效的 SESSION_LIFETIME 值: {session_lifetime}，使用默认值（会话cookie）"
else:
    # 默认使用会话cookie（浏览器关闭时过期）
    # 如果需要设置过期时间，可以取消下面的注释并设置时间
    # app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)  # 7天过期
    _session_config_info = "会话配置: 使用会话cookie（浏览器关闭时过期）"
    pass

# ==================== 日志配置 ====================
_log_format_env = os.getenv('LOG_FORMAT', '').strip().lower()
if _log_format_env:
    _structured_logging = _log_format_env == 'json'
else:
    _structured_env = os.getenv('LOG_STRUCTURED')
    # 默认使用普通格式（易读），如需JSON格式可设置 LOG_STRUCTURED=true
    _structured_logging = False if _structured_env is None else _structured_env.lower() == 'true'

setup_logging(
    log_dir=str(LOGS_DIR),
    max_bytes=int(os.getenv('LOG_MAX_BYTES', 10 * 1024 * 1024)),
    backup_count=int(os.getenv('LOG_BACKUP_COUNT', 5)),
    structured=_structured_logging,
    cleanup_retention_days=int(os.getenv('LOG_RETENTION_DAYS', '30'))
)
logger = logging.getLogger("app")

# 记录会话配置信息（logger定义后才能使用）
if _session_config_info:
    if _session_config_info.startswith("⚠️"):
        logger.warning(_session_config_info)
    else:
        logger.info(_session_config_info)

# 使用模块级变量确保警告只输出一次（避免重复导入时重复输出）
# 注意：在 Flask reloader 模式下，主进程和子进程是分开的，所以每个进程都会输出一次
# 这是正常的，但如果同一个进程内重复输出，则使用此变量防止
_secret_key_warning_shown = False
_github_warning_shown = False
_flask_limiter_warning_shown = False

# 如果 FLASK_SECRET_KEY 是自动生成的，现在输出警告（logger 已定义）
if not _secret_key_warning_shown and _flask_secret_auto_generated:
    logger.warning("=" * 60)
    logger.warning("⚠️  FLASK_SECRET_KEY 未配置，已自动生成临时密钥")
    logger.warning("    ⚠️  每次重启应用密钥都会变化，已登录的用户需要重新输入密码")
    logger.warning("    ⚠️  生产环境请设置环境变量：")
    logger.warning("       Windows: $env:FLASK_SECRET_KEY = 'your-fixed-secret-key'")
    logger.warning("       Linux:  export FLASK_SECRET_KEY='your-fixed-secret-key'")
    logger.warning("=" * 60)
    _secret_key_warning_shown = True

# 记录 GitHub 同步模块状态（如果不可用）
if not GITHUB_SYNC_AVAILABLE and not _github_warning_shown:
    logger.warning("GitHub 同步模块不可用，sms.json 将不会自动提交到 Git")
    _github_warning_shown = True

# 记录 flask-limiter 模块状态（如果不可用）
if not FLASK_LIMITER_AVAILABLE and not _flask_limiter_warning_shown:
    logger.warning("flask-limiter 未安装，速率限制功能已禁用。建议运行: pip install flask-limiter")
    _flask_limiter_warning_shown = True

# ==================== 安全功能初始化 ====================
# 初始化CSRF保护
_csrf_enabled = init_csrf_protection(app)
if _csrf_enabled:
    logger.info("✓ CSRF保护已启用")
else:
    logger.info("CSRF保护未启用（Flask-WTF未安装或已禁用）")

# 配置慢查询阈值（可通过环境变量配置，默认1秒）
slow_query_threshold = float(os.getenv('SLOW_QUERY_THRESHOLD_MS', '1000'))
set_slow_query_threshold(slow_query_threshold)
logger.info(f"慢查询阈值: {slow_query_threshold}ms")

# ==================== 速率限制初始化 ====================
# 使用IP地址作为限制标识（如果 flask-limiter 可用）
if FLASK_LIMITER_AVAILABLE:
    # 支持Redis存储（生产环境推荐）
    # 环境变量 REDIS_URL 格式: redis://localhost:6379/0 或 redis://:password@host:port/db
    redis_url = os.getenv('REDIS_URL', '').strip()
    
    if redis_url:
        # 使用Redis存储速率限制状态
        storage_uri = redis_url
        logger.info(f"使用Redis存储速率限制状态: {redis_url}")
    else:
        # 使用内存存储（开发环境，重启后限制会重置）
        storage_uri = "memory://"
        logger.warning(
            "使用内存存储速率限制状态（重启后限制会重置）。"
            "生产环境建议设置 REDIS_URL 环境变量使用Redis存储。"
        )
    
    limiter = Limiter(
        app=app,
        key_func=get_remote_address,
        default_limits=["200 per hour", "50 per minute"],  # 默认限制：每小时200次，每分钟50次
        storage_uri=        storage_uri
    )
    app.extensions['limiter'] = limiter # 将 limiter 实例添加到 Flask 扩展中
else:
    # 创建一个虚拟的 limiter 对象，避免装饰器报错
    class DummyLimiter:
        def limit(self, *args: Any, **kwargs: Any) -> Any:
            def decorator(f: Any) -> Any:
                return f
            return decorator
    limiter: Union[Any, DummyLimiter] = DummyLimiter()
    app.extensions['limiter'] = limiter # 将虚拟 limiter 实例添加到 Flask 扩展中
    logger.warning("flask-limiter 未安装，速率限制功能已禁用")

# ==================== 安全配置 ====================
# SQL 排序字段白名单（防止SQL注入）
ALLOWED_SORT_FIELDS = {
    'time': 'time'  # 只允许按时间排序
}

# SQL 排序方向白名单
ALLOWED_SORT_ORDERS = {'asc', 'desc'}

# 输入验证限制
MAX_KEYWORD_LENGTH = 100      # 关键词最大长度
MAX_SOURCE_LENGTH = 50        # 来源名称最大长度
MAX_PAGE_SIZE = 100           # 每页最大数量
MIN_PAGE_SIZE = 1             # 每页最小数量
DEFAULT_PAGE_SIZE = 10        # 默认每页数量
MAX_RUNTIME_KEYWORDS_PER_TASK = 10  # 单次运行可指定的最大关键词数量

# RUN_TOKEN 默认值（本地开发使用），可通过环境变量覆盖
RUN_TOKEN = (os.getenv('RUN_TOKEN') or 'zgl6688Run').strip()
if not RUN_TOKEN:
    raise RuntimeError(
        "RUN_TOKEN 未配置：请设置运行任务接口所需的管理 Token，例如 "
        "PowerShell: $env:RUN_TOKEN='your-run-token'"
    )

ADMIN_DEFAULT_PASSWORD = (os.getenv('ADMIN_DEFAULT_PASSWORD') or '').strip()
SESSION_USER_KEY = 'user_id'

# ==================== 任务与监控状态管理 ====================
# 任务状态已迁移到 TaskService（services/task_service.py）
# 在这里完成 task_service 的依赖注入
from services.task_service import TaskService

def _init_task_service():
    sync_fn = None
    if 'sync_sms_json_to_github' in globals() and GITHUB_SYNC_AVAILABLE:
        sync_fn = sync_sms_json_to_github
    # import_data 已从 services.data_service 导入
    return TaskService(
        run_token=RUN_TOKEN,
        base_dir=BASE_DIR,
        run_script=RUN_SPIDERS_SCRIPT,
        import_data_fn=import_data,  # 从 services.data_service 导入
        sync_github_fn=sync_fn,
        logger=logger,
        max_keyword_length=MAX_KEYWORD_LENGTH,
        max_runtime_keywords=MAX_RUNTIME_KEYWORDS_PER_TASK,
    )

# 简易监控指标
metrics_lock = threading.Lock()
metrics_state = {
    'start_time': time.time(),
    'request_total': 0,
    'request_duration_ms_total': 0.0,
    'request_by_method': defaultdict(int),
    'request_by_status': defaultdict(int),
    'last_request_at': None,
    'last_request_id': None,
    'health_checks': 0,
    'health_failures': 0,
    'last_health_status': None,
    'last_health_checked_at': None,
    'last_data_count': None,
}

# safe_row_to_dict 和 extract_first_value 已移至 utils.common
# 从 utils.common 导入使用


def fetch_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    if not username:
        return None
    try:
        with DatabaseContext() as (conn, cursor):
            placeholder = get_param_placeholder()
            cursor.execute(
                f'SELECT id, username, password_hash, role, is_active FROM users WHERE username = {placeholder}',
                (username,)
            )
            return safe_row_to_dict(cursor.fetchone(), cursor)
    except Exception as e:
        logger.warning(f"获取用户信息失败（username={username}）: {e}")
        return None


def fetch_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    if not user_id:
        return None
    try:
        with DatabaseContext() as (conn, cursor):
            placeholder = get_param_placeholder()
            cursor.execute(
                f'SELECT id, username, role, is_active FROM users WHERE id = {placeholder}',
                (user_id,)
            )
            return safe_row_to_dict(cursor.fetchone(), cursor)
    except Exception as e:
        logger.warning(f"获取用户信息失败（user_id={user_id}）: {e}")
        return None


def sanitize_user(user: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not user:
        return None
    return {
        'id': user.get('id'),
        'username': user.get('username'),
        'role': user.get('role'),
        'is_active': bool(user.get('is_active'))
    }


def set_user_session(user: Dict[str, Any]) -> None:
    session[SESSION_USER_KEY] = user['id']
    session['username'] = user.get('username')
    session['role'] = user.get('role')
    session['login_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    # 如果配置了 PERMANENT_SESSION_LIFETIME，则启用永久会话
    if app.config.get('PERMANENT_SESSION_LIFETIME'):
        session.permanent = True


def clear_user_session() -> None:
    session.pop(SESSION_USER_KEY, None)
    session.pop('username', None)
    session.pop('role', None)
    session.pop('login_at', None)


def get_current_user() -> Optional[Dict[str, Any]]:
    if hasattr(g, 'current_user'):
        return g.current_user
    user_id = session.get(SESSION_USER_KEY)
    
    # 检查会话是否过期（基于登录时间）
    if user_id and app.config.get('PERMANENT_SESSION_LIFETIME'):
        login_at_str = session.get('login_at')
        if login_at_str:
            try:
                login_time = datetime.strptime(login_at_str, '%Y-%m-%d %H:%M:%S')
                lifetime = app.config['PERMANENT_SESSION_LIFETIME']
                # 如果 lifetime 是 timedelta，转换为秒
                if isinstance(lifetime, timedelta):
                    lifetime_seconds = lifetime.total_seconds()
                else:
                    lifetime_seconds = lifetime
                expire_time = login_time + timedelta(seconds=lifetime_seconds)
                now = datetime.now()
                
                if now > expire_time:
                    # 会话已过期
                    logger.warning(f"⚠️ 会话已过期: user_id={user_id}, 登录时间={login_at_str}, 过期时间={expire_time.strftime('%Y-%m-%d %H:%M:%S')}, 当前时间={now.strftime('%Y-%m-%d %H:%M:%S')}")
                    clear_user_session()
                    user_id = None
            except (ValueError, TypeError) as e:
                logger.debug(f"解析登录时间失败: {e}, login_at={login_at_str}")
    
    user = fetch_user_by_id(user_id) if user_id else None
    if user and not user.get('is_active'):
        clear_user_session()
        user = None
    g.current_user = user
    return user


def login_required(func: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = get_current_user()
        if not user:
            # 记录会话过期日志
            logger.warning(f"⚠️ 访问受保护接口失败: {request.path} - 未登录或会话已过期 (IP: {request.remote_addr})")
            return jsonify({'success': False, 'message': '未登录或会话已过期'}), 401
        return func(*args, **kwargs)
    return wrapper


def role_required(*roles: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user = get_current_user()
            if not user:
                return jsonify({'success': False, 'message': '未登录或会话已过期'}), 401
            if roles and user.get('role') not in roles:
                return jsonify({'success': False, 'message': '权限不足'}), 403
            return func(*args, **kwargs)
        return wrapper
    return decorator


# maybe_initialize_admin_password 和 warn_if_admin_password_missing 已移至 utils/db_init.py

# ==================== 数据库操作函数 ====================
# 数据库连接函数已移至 utils/db.py，支持 SQLite 和 MySQL


# 注册Flask teardown回调，请求结束后自动关闭连接
app.teardown_appcontext(close_db_connection)

# ==================== 注册 Blueprints ====================
# 导入并注册已创建的 Blueprints（新代码结构）
# 注意：使用 try-except 确保即使 Blueprints 导入失败，应用仍能正常启动
try:
    # 尝试导入新的 Blueprints（如果存在）
    try:
        from backend.api import (  # 优先使用带包名前缀
            sms_bp,
            auth_bp,
            task_bp,
            keyword_bp,
            data_bp,
            health_bp,
            user_admin_bp,
            dashboard_bp,
            docs_bp,
        )
        from backend.views import page_bp
    except ImportError:
        # 如果相对导入失败，尝试直接从当前目录导入（兼容直接运行 app.py 的情况）
        # 这通常发生在直接运行 app.py 而不是作为包的一部分导入时
        from api import (  # type: ignore[import-not-found]
            sms_bp,
            auth_bp,
            task_bp,
            keyword_bp,
            data_bp,
            health_bp,
            user_admin_bp,
            dashboard_bp,
        )
        from views import page_bp  # type: ignore[import-not-found]
        docs_bp: Optional[Any] = None
    app.register_blueprint(sms_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(task_bp)
    app.register_blueprint(keyword_bp)
    app.register_blueprint(data_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(user_admin_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(page_bp)
    # 注册API文档Blueprint（如果可用）
    try:
        if docs_bp:
            app.register_blueprint(docs_bp)
            logger.info("✓ API文档Blueprint已注册: /api/docs/")
    except Exception as e:
        logger.debug(f"API文档Blueprint注册失败（可选功能）: {e}")
    logger.info("✓ Blueprints 注册成功: sms_bp, auth_bp, task_bp, keyword_bp, data_bp, health_bp, user_admin_bp, page_bp")
except ImportError as e:
    # Blueprints 不存在或导入失败，使用旧路由（向后兼容）
    logger.warning(f"⚠️  Blueprints 导入失败，使用旧路由: {e}")
    logger.warning(f"   提示：请检查 backend/api/ 和 backend/views/ 目录是否存在")
except Exception as e:
    # 其他错误，记录警告但继续运行
    logger.warning(f"⚠️  Blueprints 注册失败，使用旧路由: {e}")
    import traceback
    logger.warning(f"   错误详情: {traceback.format_exc()}")

@app.before_request
def _log_request_start() -> None:
    """
    记录请求开始时间与请求ID
    设置请求超时检查
    记录并发请求统计
    执行反爬虫检查
    """
    # 反爬虫检查（对API接口）
    if request.path.startswith('/api/'):
        try:
            from utils.anti_crawler import check_anti_crawler
            result = check_anti_crawler()
            if result is not None:
                # 返回错误响应，阻止请求继续
                return result[0], result[1]
        except ImportError:
            # 反爬虫模块不可用，跳过检查
            pass
        except Exception as e:
            logger.warning(f"反爬虫检查失败: {e}")
    
    g._req_start = time.time()
    g._req_id = str(uuid.uuid4())
    
    # 设置请求超时时间（默认60秒，可通过环境变量配置）
    request_timeout = int(os.getenv('REQUEST_TIMEOUT_SECONDS', '60'))
    g._req_timeout = request_timeout
    g._req_timeout_at = g._req_start + request_timeout
    
    # 记录请求开始（用于并发统计）
    record_request_start(g._req_id)

@app.after_request
def _log_request_end(response: Response) -> Response:
    """
    输出简单访问日志，并在响应头添加 X-Request-Id
    检查请求是否超时
    添加安全响应头
    """
    try:
        current_time = time.time()
        req_start = getattr(g, "_req_start", current_time)
        duration_ms = int((current_time - req_start) * 1000)
        method = request.method
        path = request.path
        status = response.status_code
        remote = request.headers.get('X-Forwarded-For', request.remote_addr)
        req_id = getattr(g, "_req_id", "-")
        req_timeout = getattr(g, "_req_timeout", 60)
        
        # 记录请求结束（用于并发统计）
        record_request_end(req_id)
        
        # 检查请求是否超时
        if duration_ms > req_timeout * 1000:
            logger.warning(
                f"请求超时: {method} {path} 耗时 {duration_ms}ms (超时阈值: {req_timeout * 1000}ms)",
                extra={
                    'request_id': req_id,
                    'http_method': method,
                    'path': path,
                    'duration_ms': duration_ms,
                    'timeout_threshold_ms': req_timeout * 1000
                }
            )
            # 在响应头中添加超时警告
            response.headers['X-Request-Timeout-Warning'] = 'true'
        
        # 仅记录精简的查询参数，避免过长
        qs = request.query_string.decode('utf-8')[:200]
        logger.info(
            "HTTP request completed",
            extra={
                'request_id': req_id,
                'http_method': method,
                'path': path,
                'status_code': status,
                'duration_ms': duration_ms,
                'remote_addr': remote,
                'query_string': qs
            }
        )
        response.headers['X-Request-Id'] = req_id
        
        # 添加安全响应头
        response = add_security_headers(response)
        
        with metrics_lock:
            metrics_state['request_total'] += 1
            metrics_state['request_duration_ms_total'] += duration_ms
            metrics_state['request_by_method'][method] += 1
            metrics_state['request_by_status'][str(status)] += 1
            metrics_state['last_request_at'] = datetime.utcnow().isoformat() + 'Z'
            metrics_state['last_request_id'] = req_id
    except Exception:
        pass
    return response


# ==================== 统一错误响应格式 ====================

def create_error_response(message: str, status_code: int = 400, error_code: Optional[str] = None, details: Optional[str] = None) -> Tuple[Response, int]:
    """
    创建统一的错误响应格式
    
    Args:
        message: 错误消息（用户友好）
        status_code: HTTP 状态码
        error_code: 错误代码（可选，用于客户端识别错误类型）
        details: 详细错误信息（仅开发环境返回）
    
    Returns:
        Flask Response 对象和状态码的元组
    """
    is_debug = os.getenv('FLASK_DEBUG', '0') == '1'
    
    response = {
        'error': message,
        'status_code': status_code
    }
    
    if error_code:
        response['error_code'] = error_code
    
    # 仅在调试模式下返回详细错误信息
    if is_debug and details:
        response['details'] = details
    
    return jsonify(response), status_code


# ==================== Flask 全局异常处理 ====================

@app.errorhandler(404)
def not_found(error: Exception) -> Tuple[Response, int]:
    """处理404错误"""
    return create_error_response('资源未找到', 404, 'NOT_FOUND')


@app.errorhandler(413)
def request_entity_too_large(error: Exception) -> Tuple[Response, int]:
    """处理413请求体过大错误"""
    max_size_mb = app.config.get('MAX_CONTENT_LENGTH', 16 * 1024 * 1024) / (1024 * 1024)
    return create_error_response(
        f'请求体过大，最大允许 {max_size_mb:.0f}MB',
        413,
        'REQUEST_ENTITY_TOO_LARGE'
    )


@app.errorhandler(429)
def rate_limit_exceeded(error: Exception) -> Tuple[Response, int]:
    """处理429速率限制错误"""
    # 对于任务状态接口，返回友好的错误信息而不是抛出异常
    if request.path == '/api/task/status':
        return jsonify({
            'error': '请求过于频繁，请稍后再试',
            'status_code': 429,
            'running': False,
            'status': 'idle',
            'start_time': None,
            'end_time': None,
            'message': '请求过于频繁'
        }), 429
    # 其他接口返回通用错误信息
    return create_error_response('请求过于频繁，请稍后再试', 429, 'RATE_LIMIT_EXCEEDED')


# CSRF错误处理（如果启用了CSRF保护）
try:
    from flask_wtf.csrf import CSRFError  # type: ignore[reportMissingModuleSource]  # 可选依赖，已处理 ImportError
    
    @app.errorhandler(CSRFError)
    def handle_csrf_error(error: CSRFError) -> Tuple[Response, int]:
        """处理CSRF验证错误"""
        logger.warning(
            f"CSRF验证失败: {request.method} {request.path}",
            extra={
                'remote_addr': request.remote_addr,
                'user_agent': request.headers.get('User-Agent', ''),
                'referer': request.headers.get('Referer', '')
            }
        )
        return create_error_response(
            'CSRF验证失败，请刷新页面后重试',
            400,
            'CSRF_ERROR'
        )
except ImportError:
    # Flask-WTF未安装，跳过CSRF错误处理
    pass


@app.errorhandler(500)
def internal_error(error: Exception) -> Tuple[Response, int]:
    """处理500错误"""
    is_debug = os.getenv('FLASK_DEBUG', '0') == '1'
    
    handle_exception(
        exception=error,
        context="Flask内部错误",
        log_level=logging.CRITICAL,
        reraise=False,
        send_to_monitoring=True
    )
    
    # 生产环境隐藏详细错误信息
    details = str(error) if is_debug else None
    return create_error_response('服务器内部错误', 500, 'INTERNAL_ERROR', details)


@app.errorhandler(Exception)
def handle_all_exceptions(error: Exception) -> Tuple[Response, int]:
    """处理所有未捕获的异常"""
    is_debug = os.getenv('FLASK_DEBUG', '0') == '1'
    
    # 检查是否是请求体过大异常
    if isinstance(error, RequestEntityTooLarge):
        max_size_mb = app.config.get('MAX_CONTENT_LENGTH', 16 * 1024 * 1024) / (1024 * 1024)
        return create_error_response(
            f'请求体过大，最大允许 {max_size_mb:.0f}MB',
            413,
            'REQUEST_ENTITY_TOO_LARGE'
        )
    
    # 检查是否是速率限制异常
    if FLASK_LIMITER_AVAILABLE:
        try:
            from flask_limiter.errors import RateLimitExceeded
            if isinstance(error, RateLimitExceeded):
                # 对于任务状态接口，返回友好的错误信息
                if request.path == '/api/task/status':
                    return jsonify({
                        'error': '请求过于频繁，请稍后再试',
                        'status_code': 429,
                        'running': False,
                        'status': 'idle',
                        'start_time': None,
                        'end_time': None,
                        'message': '请求过于频繁'
                    }), 429
                return create_error_response('请求过于频繁，请稍后再试', 429, 'RATE_LIMIT_EXCEEDED')
        except ImportError:
            pass
    
    # 记录异常
    handle_exception(
        exception=error,
        context="未捕获的异常",
        log_level=logging.ERROR,
        reraise=False,
        send_to_monitoring=True
    )
    
    # 生产环境隐藏详细错误信息
    details = str(error) if is_debug else None
    return create_error_response('服务器内部错误', 500, 'INTERNAL_ERROR', details)


# init_db, update_last_updated_from_db, get_last_updated_time 已移至 utils/db_init.py
# download_sms_json_from_github, check_and_auto_import_data 已移至 services/data_service.py


# ==================== 安全验证函数 ====================
# 验证函数已移至 config/validator.py（作为 ValidationService 的包装器）
# 如果需要使用，请从 config.validator 导入


# extract_source, backup_database, import_data 已移至 services/data_service.py


# ==================== 初始化任务服务（依赖 import_data 定义后） ====================
from services.task_service import set_task_service
task_service = _init_task_service()
set_task_service(task_service)


# ==================== API ROUTES ====================
# All legacy routes were migrated to Blueprints (backend/api/*).
# Data-related routes: data_api.py
# Health and metrics routes: health_api.py


# ==================== 页面路由 ====================

@app.route('/')
def home_page():
    """
    首页路由：展示营销型首页
    """
    return render_template('home.html')


@app.route('/search')
def search_page():
    """
    搜索页路由：渲染原有的搜索功能页面
    """
    return render_template('search.html')


@app.route('/login')
def login_page():
    """
    登录/注册页面
    """
    return render_template('login.html')


# Health and metrics routes were migrated to health_api.py


# ==================== 保活机制 ====================

def start_keepalive() -> None:
    """
    启动保活机制：定期访问健康检查端点，防止Render免费计划休眠
    
    功能：
        - 每10分钟访问一次 /health 端点
        - 保持服务器活跃状态，避免15分钟无活动后自动休眠
        - 可通过环境变量 KEEPALIVE_ENABLED 控制是否启用（默认关闭）
        - 可通过环境变量 KEEPALIVE_INTERVAL 控制间隔时间（默认600秒=10分钟）
    """
    keepalive_enabled = os.getenv('KEEPALIVE_ENABLED', 'false').lower() == 'true'
    if not keepalive_enabled:
        logger.info("保活机制已禁用（KEEPALIVE_ENABLED=false）")
        return
    
    try:
        keepalive_interval = int(os.getenv('KEEPALIVE_INTERVAL', '600'))  # 默认10分钟
        if keepalive_interval < 60:
            keepalive_interval = 60  # 最小间隔60秒，避免过于频繁
        logger.info(f"保活机制已启动，每 {keepalive_interval} 秒访问一次健康检查端点")
    except (ValueError, TypeError):
        keepalive_interval = 600
        logger.warning(f"KEEPALIVE_INTERVAL 配置无效，使用默认值 600 秒")
    
    def keepalive_worker():
        """保活工作线程"""
        time.sleep(5)  # 等待Flask应用完全启动
        
        while True:
            try:
                # 使用Flask的测试客户端访问健康检查端点（无需外部依赖）
                with app.test_client() as client:
                    response = client.get('/health')
                    if response.status_code == 200:
                        logger.debug("保活请求成功: /health")
                    else:
                        logger.warning(f"保活请求返回异常状态码: {response.status_code}")
            except Exception as e:
                # 如果是连接错误，可能是服务还未完全启动，不记录错误
                error_msg = str(e).lower()
                if "connection" in error_msg or "refused" in error_msg:
                    logger.debug(f"保活请求连接失败（服务可能未完全启动）: {e}")
                else:
                    logger.warning(f"保活请求失败: {e}")
            
            # 等待指定间隔后再次访问
            time.sleep(keepalive_interval)
    
    # 启动后台线程
    keepalive_thread = threading.Thread(target=keepalive_worker, daemon=True, name="KeepAlive")
    keepalive_thread.start()
    logger.info("✓ 保活线程已启动")


# ==================== 应用启动 ====================
if __name__ == '__main__':
    # 确保必要的目录存在
    os.makedirs('static/css', exist_ok=True)
    os.makedirs('static/js', exist_ok=True)
    os.makedirs('templates', exist_ok=True)

    # 初始化错误监控（Sentry，可选）
    # 从环境变量获取Sentry DSN，如果未设置则不启用
    sentry_dsn = os.getenv('SENTRY_DSN', None)
    environment = os.getenv('ENVIRONMENT', 'production')
    if sentry_dsn:
        init_error_monitoring(sentry_dsn=sentry_dsn, environment=environment)
    
    # 初始化Redis缓存（可选）
    try:
        from utils.performance import init_redis_cache
        redis_url = os.getenv('REDIS_URL', None)
        redis_host = os.getenv('REDIS_HOST', 'localhost')
        redis_port = int(os.getenv('REDIS_PORT', '6379'))
        redis_db = int(os.getenv('REDIS_DB', '0'))
        redis_password = os.getenv('REDIS_PASSWORD', None)
        if redis_url or redis_host:
            init_redis_cache(
                redis_url=redis_url,
                redis_host=redis_host,
                redis_port=redis_port,
                redis_db=redis_db,
                redis_password=redis_password
            )
    except Exception as e:
        logger.debug(f"Redis缓存初始化失败（可选功能）: {e}")

    # 初始化数据库（首次运行时创建表结构）
    init_db()
    
    # 执行数据库迁移
    try:
        from utils.migration_manager import run_migrations, check_migration_status
        migration_status = check_migration_status()
        if migration_status['pending_count'] > 0:
            logger.info(f"发现 {migration_status['pending_count']} 个待执行的数据库迁移")
            success, fail = run_migrations(backup=True)
            if fail > 0:
                logger.error(f"数据库迁移失败: {fail} 个迁移执行失败")
            elif success > 0:
                logger.info(f"✓ 数据库迁移完成: {success} 个迁移已应用")
        else:
            logger.info("✓ 数据库迁移状态正常，无需执行迁移")
    except Exception as e:
        logger.warning(f"数据库迁移检查失败: {e}，继续启动应用")
    
    # 检查数据库是否为空，如果为空则自动导入数据
    # 适用于 Render 免费计划：休眠后数据库可能丢失的情况
    check_and_auto_import_data()
    
    # 检查 RUN_TOKEN 环境变量
    logger.info("=" * 60)
    logger.info("✓ RUN_TOKEN 已设置，任务接口已受保护")
    logger.info(f"  Token 值: {RUN_TOKEN[:4]}**** (已隐藏)")
    logger.info("=" * 60)
    
    # 启动保活机制（防止Render免费计划休眠）
    start_keepalive()
    
    # 启动内部定时任务（如果启用，适用于私有仓库）
    try:
        from utils.internal_cron import start_internal_cron  # type: ignore[reportMissingModuleSource]  # 可选模块
        start_internal_cron()
    except ImportError:
        logger.warning("内部定时任务模块不可用")
    except Exception as e:
        logger.warning(f"启动内部定时任务失败: {e}")
    
    # 启动 Flask 应用
    # 生产环境建议关闭 debug，避免暴露敏感信息和性能损耗
    host = "0.0.0.0"
    port = int(os.getenv('PORT', '5000'))
    debug = os.getenv('FLASK_DEBUG', '0') == '1'
    try:
        logger.info(f"服务启动中: host={host} port={port} debug={debug} env={environment}")
    except Exception:
        pass
    app.run(host=host, debug=debug, port=port)
