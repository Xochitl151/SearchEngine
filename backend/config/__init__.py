"""
集中配置管理模块
提供统一的配置访问接口，包含配置验证和默认值
"""
from .app_config import AppConfig, get_app_config, DEFAULT_KEYWORDS, get_keywords

__all__ = ['AppConfig', 'get_app_config', 'DEFAULT_KEYWORDS', 'get_keywords']

