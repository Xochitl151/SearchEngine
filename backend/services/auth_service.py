"""
认证服务
处理用户认证、会话管理、验证码校验等逻辑
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple, Callable, TypeVar

from flask import session, g, jsonify
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

F = TypeVar('F', bound=Callable[..., Any])

from utils.db import get_db_connection, get_param_placeholder, get_integrity_error
from utils.db_init import init_db  # 确保数据库结构（包括 users.status 列）已初始化
from services.captcha_service import CaptchaService
from config import get_app_config


# 使用公共工具函数
from utils.common import safe_row_to_dict


class AuthService:
    """认证服务类"""

    SESSION_USER_KEY = "user_id"

    def __init__(self) -> None:
        self.config = get_app_config()
        self.captcha_service = CaptchaService()

    # ---------- 数据访问 ----------
    def fetch_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        if not username:
            return None
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        cursor.execute(
            f"SELECT id, username, password_hash, role, is_active FROM users WHERE username = {placeholder}",
            (username,),
        )
        return safe_row_to_dict(cursor.fetchone(), cursor)

    def fetch_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        if not user_id:
            return None
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        cursor.execute(
            f"SELECT id, username, role, is_active FROM users WHERE id = {placeholder}",
            (user_id,),
        )
        return safe_row_to_dict(cursor.fetchone(), cursor)

    # ---------- 会话管理 ----------
    def sanitize_user(self, user: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not user:
            return None
        return {
            "id": user.get("id"),
            "username": user.get("username"),
            "role": user.get("role"),
            "is_active": bool(user.get("is_active")),
        }

    def set_user_session(self, user: Dict[str, Any]) -> None:
        from flask import current_app
        import logging
        logger = logging.getLogger("app")
        
        session[self.SESSION_USER_KEY] = user["id"]
        session["username"] = user.get("username")
        session["role"] = user.get("role")
        login_time = datetime.now()
        session["login_at"] = login_time.strftime("%Y-%m-%d %H:%M:%S")
        
        # 如果配置了 PERMANENT_SESSION_LIFETIME，则启用永久会话
        if current_app.config.get('PERMANENT_SESSION_LIFETIME'):
            session.permanent = True
            lifetime = current_app.config['PERMANENT_SESSION_LIFETIME']
            if isinstance(lifetime, timedelta):
                lifetime_seconds = lifetime.total_seconds()
            else:
                lifetime_seconds = lifetime
            expire_time = login_time + timedelta(seconds=lifetime_seconds)
            logger.info(f"✓ 用户登录成功: user_id={user['id']}, username={user.get('username')}, 登录时间={login_time.strftime('%Y-%m-%d %H:%M:%S')}, 会话将在 {expire_time.strftime('%Y-%m-%d %H:%M:%S')} 过期（{int(lifetime_seconds)}秒后）")

    def clear_user_session(self) -> None:
        session.pop(self.SESSION_USER_KEY, None)
        session.pop("username", None)
        session.pop("role", None)
        session.pop("login_at", None)

    def get_current_user(self) -> Optional[Dict[str, Any]]:
        if hasattr(g, "current_user"):
            return g.current_user
        user_id = session.get(self.SESSION_USER_KEY)
        
        # 检查会话是否过期（基于登录时间）
        from flask import current_app
        import logging
        logger = logging.getLogger("app")
        
        if user_id and current_app.config.get('PERMANENT_SESSION_LIFETIME'):
            login_at_str = session.get('login_at')
            if login_at_str:
                try:
                    from datetime import datetime, timedelta
                    login_time = datetime.strptime(login_at_str, "%Y-%m-%d %H:%M:%S")
                    lifetime = current_app.config['PERMANENT_SESSION_LIFETIME']
                    # 如果 lifetime 是 timedelta，转换为秒
                    if isinstance(lifetime, timedelta):
                        lifetime_seconds = lifetime.total_seconds()
                    else:
                        lifetime_seconds = lifetime
                    expire_time = login_time + timedelta(seconds=lifetime_seconds)
                    now = datetime.now()
                    
                    # 添加调试日志
                    logger.debug(f"会话检查: user_id={user_id}, 登录时间={login_at_str}, 过期时间={expire_time.strftime('%Y-%m-%d %H:%M:%S')}, 当前时间={now.strftime('%Y-%m-%d %H:%M:%S')}, 剩余时间={int((expire_time - now).total_seconds())}秒")
                    
                    if now > expire_time:
                        # 会话已过期
                        logger.warning(f"⚠️ 会话已过期: user_id={user_id}, 登录时间={login_at_str}, 过期时间={expire_time.strftime('%Y-%m-%d %H:%M:%S')}, 当前时间={now.strftime('%Y-%m-%d %H:%M:%S')}")
                        self.clear_user_session()
                        user_id = None
                except (ValueError, TypeError) as e:
                    logger.debug(f"解析登录时间失败: {e}, login_at={login_at_str}")
            else:
                logger.debug(f"会话中没有login_at字段: user_id={user_id}")
        elif user_id:
            logger.debug(f"会话检查: user_id={user_id}, 未配置PERMANENT_SESSION_LIFETIME，使用会话cookie")
        
        user = self.fetch_user_by_id(user_id) if user_id else None
        if user and not user.get("is_active"):
            self.clear_user_session()
            user = None
        # 记录会话过期情况（user_id存在但找不到用户，可能是会话过期）
        if user_id and not user:
            logger.warning(f"⚠️ 会话已过期或无效: user_id={user_id}，需要重新登录")
        g.current_user = user
        return user

    # ---------- 业务操作 ----------
    def login(self, username: str, password: str) -> Tuple[bool, Dict[str, Any], int]:
        if not username or not password:
            return False, {"success": False, "message": "请输入用户名和密码"}, 400

        user = self.fetch_user_by_username(username)
        if not user or not user.get("is_active"):
            return False, {
                "success": False,
                "message": "账号不存在、已停用或尚未通过管理员审核，请联系管理员或稍后再试",
            }, 401

        stored_hash = user.get("password_hash")
        if not stored_hash or stored_hash == "TO_BE_SET":
            return False, {"success": False, "message": "管理员密码尚未设置，请联系系统管理员"}, 403

        if not check_password_hash(stored_hash, password):
            return False, {"success": False, "message": "用户名或密码错误"}, 401

        self.clear_user_session()
        self.set_user_session(user)
        return True, {"success": True, "user": self.sanitize_user(user)}, 200

    def register(self, username: str, password: str, captcha_token: str, captcha_code: str) -> Tuple[bool, Dict[str, Any], int]:
        if not username or not password:
            return False, {"success": False, "message": "请输入用户名和密码"}, 400

        if self.config.captcha.enabled:
            passed, captcha_error = self.captcha_service.validate_captcha_submission(captcha_token, captcha_code)
            if not passed:
                return False, {"success": False, "message": captcha_error or "验证码错误"}, 400

        if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
            return False, {"success": False, "message": "用户名需为3-20位字母、数字或下划线"}, 400

        if len(password) < 6:
            return False, {"success": False, "message": "密码长度至少6位"}, 400

        if self.fetch_user_by_username(username):
            return False, {"success": False, "message": "用户名已存在"}, 409

        # 确保数据库已初始化（包括 users.status 列）
        try:
            init_db()
        except Exception:
            # 初始化失败不阻止注册流程，后续 SQL 执行时如果缺列会抛错并返回给用户
            pass

        password_hash = generate_password_hash(password)
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        try:
            # 新用户注册：默认 is_active = 0，status = 'pending'（待审核）
            cursor.execute(
                f"INSERT INTO users (username, password_hash, role, is_active, status) "
                f"VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})",
                (username, password_hash, "user", 0, "pending"),
            )
            conn.commit()
        except get_integrity_error() as db_error:
            conn.rollback()
            return False, {"success": False, "message": "用户名已存在"}, 409
        except Exception as e:
            conn.rollback()
            return False, {"success": False, "message": f"注册失败: {str(e)}"}, 500

        # 不自动登录，等待管理员审核后再登录
        return True, {
            "success": True,
            "message": "注册成功，已提交管理员审核，通过后才能登录使用。",
        }, 200

    def logout(self) -> Dict[str, Any]:
        self.clear_user_session()
        return {"success": True, "message": "已退出登录"}

    # ---------- 装饰器 ----------
    def login_required(self, func: F) -> F:
        """登录要求装饰器"""
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user = self.get_current_user()
            if not user:
                return jsonify({'success': False, 'message': '未登录或会话已过期'}), 401
            return func(*args, **kwargs)
        return wrapper  # type: ignore[return-value]

    def role_required(self, *roles: str):
        """角色要求装饰器"""
        def decorator(func: F) -> F:
            @wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                user = self.get_current_user()
                if not user:
                    return jsonify({'success': False, 'message': '未登录或会话已过期'}), 401
                user_role = user.get('role')
                if roles and user_role not in roles:
                    # 如果请求的是admin权限，也允许superuser通过
                    if 'admin' in roles and user_role == 'superuser':
                        return func(*args, **kwargs)

                    # 根据需要的角色生成更明确的错误消息
                    if 'admin' in roles:
                        error_msg = '需要管理员或超级用户权限'
                    elif len(roles) == 1:
                        error_msg = f'需要{roles[0]}角色权限'
                    else:
                        error_msg = f'需要以下角色之一：{", ".join(roles)}'
                    return jsonify({'success': False, 'message': error_msg, 'error': error_msg}), 403
                return func(*args, **kwargs)
            return wrapper  # type: ignore[return-value]
        return decorator


# 单例
auth_service = AuthService()

