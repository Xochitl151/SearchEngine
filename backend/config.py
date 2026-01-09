"""
爬虫配置文件（已废弃，请使用 config.app_config）
此文件仅用于向后兼容，所有新代码应使用 config.app_config
"""
import warnings
from typing import List, Optional

# 从新的配置系统导入
from config.app_config import (
    get_app_config,
    DEFAULT_KEYWORDS,
    get_keywords,
)

# 发出废弃警告（但只在第一次导入时）
if not hasattr(warnings, '_config_warned'):
    warnings._config_warned = True
    import sys
    if sys.argv and 'pytest' not in sys.argv[0]:
        warnings.warn(
            "直接导入 config 模块已废弃，请使用 'from config.app_config import get_app_config'",
            DeprecationWarning,
            stacklevel=2
        )


def get_user_keywords() -> List[str]:
    """
    从数据库读取用户自定义关键词（向后兼容函数）
    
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
        return []


# 延迟加载配置，避免循环导入
_config_cache = None


def _get_crawler_config():
    """获取爬虫配置（延迟加载）"""
    global _config_cache
    if _config_cache is None:
        app_config = get_app_config()
        _config_cache = app_config.crawler
    return _config_cache


# 向后兼容的全局变量（使用函数属性实现延迟加载）
def _make_lazy_property(name: str, getter):
    """创建延迟加载的属性"""
    def getter_func():
        return getter()
    getter_func.__name__ = name
    return property(lambda self: getter_func())


# 使用模块级别的属性访问器
class _LazyConfig:
    """延迟加载的配置访问器"""
    
    @property
    def KEYWORDS(self) -> List[str]:
        return get_keywords()
    
    @property
    def DEFAULT_KEYWORDS(self) -> List[str]:
        return DEFAULT_KEYWORDS
    
    @property
    def HEADLESS(self) -> bool:
        return _get_crawler_config().headless
    
    @property
    def TIMEOUT_MS(self) -> int:
        return _get_crawler_config().timeout_ms
    
    @property
    def MAX_RETRIES(self) -> int:
        return _get_crawler_config().max_retries
    
    @property
    def STORAGE_STATE(self) -> str:
        return _get_crawler_config().storage_state
    
    @property
    def SITE_5_DES_KEYS(self) -> List[str]:
        return _get_crawler_config().site_5_des_keys
    
    @property
    def REQUEST_BLOCK_RESOURCE_TYPES(self) -> List[str]:
        return _get_crawler_config().request_block_resource_types
    
    @property
    def PROXY_URL(self) -> str:
        return _get_crawler_config().proxy_url
    
    @property
    def PROXY_USERNAME(self) -> Optional[str]:
        return _get_crawler_config().proxy_username
    
    @property
    def PROXY_PASSWORD(self) -> Optional[str]:
        return _get_crawler_config().proxy_password
    
    @property
    def PROXY_API_URL(self) -> str:
        return _get_crawler_config().proxy_api_url
    
    @property
    def PROXY_API_REFRESH_SECONDS(self) -> int:
        return _get_crawler_config().proxy_api_refresh_seconds
    
    @property
    def PROXY_API_MAX_COUNT(self) -> int:
        return _get_crawler_config().proxy_api_max_count
    
    @property
    def PROXY_API_DEFAULT_SCHEME(self) -> str:
        return _get_crawler_config().proxy_api_default_scheme
    
    @property
    def PROXY_API_TIMEOUT(self) -> int:
        return _get_crawler_config().proxy_api_timeout


# 创建单例实例
_lazy_config = _LazyConfig()

# 导出向后兼容的变量（使用函数来模拟模块级变量）
def _get_keywords():
    return _lazy_config.KEYWORDS

def _get_default_keywords():
    return _lazy_config.DEFAULT_KEYWORDS

def _get_headless():
    return _lazy_config.HEADLESS

def _get_timeout_ms():
    return _lazy_config.TIMEOUT_MS

def _get_max_retries():
    return _lazy_config.MAX_RETRIES

def _get_storage_state():
    return _lazy_config.STORAGE_STATE

def _get_site_5_des_keys():
    return _lazy_config.SITE_5_DES_KEYS

def _get_request_block_resource_types():
    return _lazy_config.REQUEST_BLOCK_RESOURCE_TYPES

def _get_proxy_url():
    return _lazy_config.PROXY_URL

def _get_proxy_username():
    return _lazy_config.PROXY_USERNAME

def _get_proxy_password():
    return _lazy_config.PROXY_PASSWORD

def _get_proxy_api_url():
    return _lazy_config.PROXY_API_URL

def _get_proxy_api_refresh_seconds():
    return _lazy_config.PROXY_API_REFRESH_SECONDS

def _get_proxy_api_max_count():
    return _lazy_config.PROXY_API_MAX_COUNT

def _get_proxy_api_default_scheme():
    return _lazy_config.PROXY_API_DEFAULT_SCHEME

def _get_proxy_api_timeout():
    return _lazy_config.PROXY_API_TIMEOUT


# 使用 __getattr__ 来实现模块级属性的延迟加载
def __getattr__(name: str):
    """动态属性访问，实现向后兼容"""
    if name == 'KEYWORDS':
        return _get_keywords()
    elif name == 'DEFAULT_KEYWORDS':
        return _get_default_keywords()
    elif name == 'HEADLESS':
        return _get_headless()
    elif name == 'TIMEOUT_MS':
        return _get_timeout_ms()
    elif name == 'MAX_RETRIES':
        return _get_max_retries()
    elif name == 'STORAGE_STATE':
        return _get_storage_state()
    elif name == 'SITE_5_DES_KEYS':
        return _get_site_5_des_keys()
    elif name == 'REQUEST_BLOCK_RESOURCE_TYPES':
        return _get_request_block_resource_types()
    elif name == 'PROXY_URL':
        return _get_proxy_url()
    elif name == 'PROXY_USERNAME':
        return _get_proxy_username()
    elif name == 'PROXY_PASSWORD':
        return _get_proxy_password()
    elif name == 'PROXY_API_URL':
        return _get_proxy_api_url()
    elif name == 'PROXY_API_REFRESH_SECONDS':
        return _get_proxy_api_refresh_seconds()
    elif name == 'PROXY_API_MAX_COUNT':
        return _get_proxy_api_max_count()
    elif name == 'PROXY_API_DEFAULT_SCHEME':
        return _get_proxy_api_default_scheme()
    elif name == 'PROXY_API_TIMEOUT':
        return _get_proxy_api_timeout()
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
