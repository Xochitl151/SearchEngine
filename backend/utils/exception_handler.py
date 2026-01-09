"""
统一异常处理模块
提供装饰器和工具函数，确保所有异常都被正确记录和处理
"""
import functools
import traceback
from typing import Callable, Optional, Type, Tuple, Any
import logging

logger = logging.getLogger(__name__)

# 可选：Sentry错误监控（如果安装了sentry-sdk）
try:
    import sentry_sdk
    from sentry_sdk.integrations.logging import LoggingIntegration
    SENTRY_AVAILABLE = True
except ImportError:
    SENTRY_AVAILABLE = False
    sentry_sdk = None


def init_error_monitoring(sentry_dsn: Optional[str] = None, environment: str = 'production'):
    """
    初始化错误监控（Sentry）
    
    Args:
        sentry_dsn: Sentry DSN（如果为None，则不启用Sentry）
        environment: 环境名称（production, development, staging等）
    
    注意：
        - 需要先安装: pip install sentry-sdk
        - 如果未安装或dsn为None，则静默跳过
    """
    if not SENTRY_AVAILABLE:
        logger.debug("Sentry未安装，跳过错误监控初始化")
        return False
    
    if not sentry_dsn:
        logger.debug("Sentry DSN未配置，跳过错误监控初始化")
        return False
    
    try:
        sentry_sdk.init(
            dsn=sentry_dsn,
            environment=environment,
            # 集成日志系统
            integrations=[
                LoggingIntegration(
                    level=logging.INFO,        # 捕获INFO及以上级别的日志
                    event_level=logging.ERROR  # 只将ERROR及以上级别发送到Sentry
                )
            ],
            # 性能监控
            traces_sample_rate=0.1,  # 10%的请求会被追踪（生产环境建议0.1）
            # 发送前处理
            before_send=lambda event, hint: event,  # 可以在这里过滤或修改事件
        )
        logger.info(f"Sentry错误监控已启用（环境: {environment}）")
        return True
    except Exception as e:
        logger.warning(f"初始化Sentry失败: {e}")
        return False


def handle_exception(
    exception: Exception,
    context: str = "",
    log_level: int = logging.ERROR,
    reraise: bool = False,
    send_to_monitoring: bool = True
):
    """
    统一异常处理函数
    
    Args:
        exception: 异常对象
        context: 上下文信息（如函数名、操作描述等）
        log_level: 日志级别（logging.ERROR, logging.WARNING等）
        reraise: 是否重新抛出异常
        send_to_monitoring: 是否发送到错误监控（如Sentry）
    
    Returns:
        None（如果reraise=False）或重新抛出异常
    """
    # 构建错误消息
    error_msg = f"{context}: {type(exception).__name__}: {str(exception)}" if context else f"{type(exception).__name__}: {str(exception)}"
    
    # 记录日志（包含完整堆栈跟踪）
    logger.log(log_level, error_msg, exc_info=True)
    
    # 发送到错误监控（如果启用）
    if send_to_monitoring and SENTRY_AVAILABLE and sentry_sdk:
        try:
            # 添加上下文信息
            with sentry_sdk.push_scope() as scope:
                if context:
                    scope.set_tag("context", context)
                scope.set_level("error" if log_level >= logging.ERROR else "warning")
                sentry_sdk.capture_exception(exception)
        except Exception as e:
            logger.warning(f"发送异常到Sentry失败: {e}")
    
    # 是否重新抛出异常
    if reraise:
        raise


def exception_handler(
    context: Optional[str] = None,
    log_level: int = logging.ERROR,
    reraise: bool = False,
    send_to_monitoring: bool = True,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    default_return: Any = None
):
    """
    统一异常处理装饰器
    
    Args:
        context: 上下文信息（如函数名），如果为None则自动使用函数名
        log_level: 日志级别
        reraise: 是否重新抛出异常
        send_to_monitoring: 是否发送到错误监控
        exceptions: 要捕获的异常类型元组
        default_return: 异常发生时的默认返回值（如果reraise=False）
    
    Returns:
        装饰器函数
    
    Example:
        @exception_handler(context="数据获取", default_return=[])
        def fetch_data():
            # 可能失败的代码
            pass
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # 确定上下文信息
            ctx = context if context else f"{func.__module__}.{func.__name__}"
            
            try:
                return func(*args, **kwargs)
            except exceptions as e:
                handle_exception(
                    exception=e,
                    context=ctx,
                    log_level=log_level,
                    reraise=reraise,
                    send_to_monitoring=send_to_monitoring
                )
                
                # 如果不重新抛出，返回默认值
                if not reraise:
                    return default_return
                raise
        
        return wrapper
    return decorator


def safe_execute(
    func: Callable,
    *args,
    context: Optional[str] = None,
    default_return: Any = None,
    log_level: int = logging.ERROR,
    **kwargs
) -> Any:
    """
    安全执行函数（不抛出异常）
    
    Args:
        func: 要执行的函数
        *args: 函数的位置参数
        context: 上下文信息
        default_return: 异常发生时的默认返回值
        log_level: 日志级别
        **kwargs: 函数的关键字参数
    
    Returns:
        函数返回值或default_return
    
    Example:
        result = safe_execute(fetch_data, context="获取数据", default_return=[])
    """
    ctx = context if context else f"{func.__module__}.{func.__name__}"
    
    try:
        return func(*args, **kwargs)
    except Exception as e:
        handle_exception(
            exception=e,
            context=ctx,
            log_level=log_level,
            reraise=False,
            send_to_monitoring=True
        )
        return default_return


class CrawlerException(Exception):
    """爬虫相关异常基类"""
    pass


class NetworkException(CrawlerException):
    """网络相关异常"""
    pass


class ParseException(CrawlerException):
    """解析相关异常"""
    pass


class ValidationException(CrawlerException):
    """数据验证异常"""
    pass


class DatabaseException(CrawlerException):
    """数据库相关异常"""
    pass

