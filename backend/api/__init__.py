"""
API Blueprints模块
分离API路由
"""
from typing import Optional, Any
from backend.api.sms_api import sms_bp
from backend.api.auth_api import auth_bp
from backend.api.task_api import task_bp
from backend.api.keyword_api import keyword_bp
from backend.api.data_api import data_bp
from backend.api.health_api import health_bp
from backend.api.user_admin_api import user_admin_bp
from backend.api.dashboard_api import dashboard_bp

# 可选：API文档Blueprint
try:
    from backend.api.docs_api import docs_bp
except ImportError:
    docs_bp: Optional[Any] = None  # type: ignore[assignment,no-redef]

__all__ = [
    'sms_bp',
    'auth_bp',
    'task_bp',
    'keyword_bp',
    'data_bp',
    'health_bp',
    'user_admin_bp',
    'dashboard_bp',
    'docs_bp',
]

