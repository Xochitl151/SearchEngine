"""
重试机制模块
支持装饰器和配置选项，指数退避策略
"""
import time
import functools
from typing import Callable, Tuple, Type, List, Optional
import logging

logger = logging.getLogger(__name__)


def retry_on_exception(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    on_retry: Optional[Callable[[Exception, int], None]] = None
):
    """
    重试装饰器
    
    Args:
        max_attempts: 最大尝试次数
        delay: 初始延迟时间（秒）
        backoff: 退避倍数（每次重试延迟时间 = delay * backoff^(attempt-1)）
        exceptions: 需要重试的异常类型元组
        on_retry: 重试时的回调函数，参数为(exception, attempt_count)
        
    Returns:
        装饰器函数
        
    Example:
        @retry_on_exception(max_attempts=3, delay=1.0, backoff=2.0)
        def fetch_data():
            # 可能失败的代码
            pass
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            current_delay = delay
            
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_attempts:
                        logger.warning(
                            f"函数 {func.__name__} 第 {attempt} 次尝试失败: {str(e)}. "
                            f"{current_delay:.2f}秒后重试..."
                        )
                        
                        if on_retry:
                            try:
                                on_retry(e, attempt)
                            except Exception as callback_error:
                                logger.error(f"重试回调函数执行失败: {callback_error}")
                        
                        time.sleep(current_delay)
                        current_delay *= backoff  # 指数退避
                    else:
                        logger.error(
                            f"函数 {func.__name__} 经过 {max_attempts} 次尝试后仍失败: {str(e)}"
                        )
            
            # 所有重试都失败，抛出最后一次异常
            raise last_exception
        
        return wrapper
    return decorator


def retry_on_false(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    on_retry: Optional[Callable[[int], None]] = None
):
    """
    重试装饰器（针对返回False的情况）
    
    Args:
        max_attempts: 最大尝试次数
        delay: 初始延迟时间（秒）
        backoff: 退避倍数
        on_retry: 重试时的回调函数，参数为attempt_count
        
    Returns:
        装饰器函数
        
    Example:
        @retry_on_false(max_attempts=3)
        def check_status():
            # 返回True/False
            return some_condition
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            current_delay = delay
            
            for attempt in range(1, max_attempts + 1):
                result = func(*args, **kwargs)
                if result:
                    return result
                
                if attempt < max_attempts:
                    logger.warning(
                        f"函数 {func.__name__} 第 {attempt} 次尝试返回False. "
                        f"{current_delay:.2f}秒后重试..."
                    )
                    
                    if on_retry:
                        try:
                            on_retry(attempt)
                        except Exception as callback_error:
                            logger.error(f"重试回调函数执行失败: {callback_error}")
                    
                    time.sleep(current_delay)
                    current_delay *= backoff
                else:
                    logger.error(
                        f"函数 {func.__name__} 经过 {max_attempts} 次尝试后仍返回False"
                    )
            
            return False
        
        return wrapper
    return decorator

