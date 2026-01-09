"""
认证 API Blueprint
"""
from flask import Blueprint, jsonify, request
import logging

from services.auth_service import auth_service
from services.captcha_service import CaptchaService
from utils.exception_handler import handle_exception
from utils.security import csrf_exempt
from utils.db import get_db_connection, get_param_placeholder
from utils.common import safe_row_to_dict

logger = logging.getLogger("app")

from flask import session
import os

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

captcha_service = auth_service.captcha_service


@auth_bp.route("/me", methods=["GET"])
def auth_me():
    """返回当前登录用户信息"""
    user = auth_service.get_current_user()
    if not user:
        return jsonify({"authenticated": False})
    return jsonify({"authenticated": True, "user": auth_service.sanitize_user(user)})


@auth_bp.route("/login", methods=["POST"])
@csrf_exempt
def auth_login():
    """用户名+密码登录"""
    try:
        payload = request.get_json(silent=True) or {}
        username = (payload.get("username") or "").strip()
        password = (payload.get("password") or "").strip()
        ok, body, status = auth_service.login(username, password)
        return jsonify(body), status
    except Exception as e:  # noqa: BLE001
        handle_exception(
            exception=e,
            context="用户登录",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"success": False, "message": "登录失败"}), 500


@auth_bp.route("/captcha", methods=["GET"])
def auth_captcha():
    """获取注册验证码"""
    if not auth_service.config.captcha.enabled:
        return jsonify(
            {
                "success": True,
                "captcha_enabled": False,
            }
        )
    try:
        token, image_data = captcha_service.issue_captcha_challenge()
        return jsonify(
            {
                "success": True,
                "captcha_enabled": True,
                "captcha_token": token,
                "image": image_data,
                "expires_in": auth_service.config.captcha.expires_seconds,
            }
        )
    except Exception as e:  # noqa: BLE001
        handle_exception(
            exception=e,
            context="生成注册验证码",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"success": False, "message": "验证码生成失败，请稍后重试"}), 500


@auth_bp.route("/run-password", methods=["POST"])
@csrf_exempt
def verify_run_password():
    data = request.get_json(force=True, silent=True) or {}
    password = (data.get("password") or "").strip()
    real = os.getenv("RUN_PASSWORD") or ""
    if not real:
        return jsonify({"success": False, "message": "系统未配置刷新密码，请联系管理员"}), 500
    if password == real:
        session["run_password_authorized"] = True
        return jsonify({"success": True})
    else:
        session.pop("run_password_authorized", None)
        return jsonify({"success": False, "message": "刷新密码错误"}), 401

@auth_bp.route("/register", methods=["POST"])
@csrf_exempt
def auth_register():
    """注册新用户并自动登录"""
    try:
        payload = request.get_json(silent=True) or {}
        username = (payload.get("username") or "").strip()
        password = (payload.get("password") or "").strip()
        captcha_token = (payload.get("captcha_token") or "").strip()
        captcha_code = (payload.get("captcha_code") or "").strip()

        ok, body, status = auth_service.register(username, password, captcha_token, captcha_code)
        return jsonify(body), status
    except Exception as e:  # noqa: BLE001
        handle_exception(
            exception=e,
            context="用户注册",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"success": False, "message": "注册失败，请稍后重试"}), 500


@auth_bp.route("/logout", methods=["POST"])
@csrf_exempt
def auth_logout():
    """退出登录"""
    return jsonify(auth_service.logout())


@auth_bp.route("/pending-users", methods=["GET"])
@auth_service.role_required("admin")
def list_pending_users():
    """列出所有非管理员用户（含待审核/已通过/已拒绝/已停用），仅管理员可见"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholder = get_param_placeholder()
        cursor.execute(
            f"SELECT id, username, role, is_active, status, created_at "
            f"FROM users "
            f"WHERE role <> {placeholder} "
            f"ORDER BY created_at ASC",
            ("admin",),
        )
        rows = cursor.fetchall() or []
        users = []
        for row in rows:
            data = safe_row_to_dict(row, cursor) or {}
            if not data:
                continue
            users.append(
                {
                    "id": data.get("id"),
                    "username": data.get("username"),
                    "role": data.get("role"),
                    "is_active": bool(data.get("is_active")),
                    "status": data.get("status"),
                    "created_at": data.get("created_at"),
                }
            )
        return jsonify({"success": True, "users": users}), 200
    except Exception as e:  # noqa: BLE001
        handle_exception(
            exception=e,
            context="获取待审核用户列表",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True,
        )
        return (
            jsonify({"success": False, "message": "获取待审核用户列表失败，请稍后重试"}),
            500,
        )


@auth_bp.route("/users/<int:user_id>/approve", methods=["POST"])
@csrf_exempt
@auth_service.role_required("admin")
def approve_user(user_id: int):
    """通过用户审核：将 is_active 置为 1，status 置为 'approved'，仅管理员可操作"""
    conn = get_db_connection()
    cursor = conn.cursor()
    placeholder = get_param_placeholder()
    try:
        cursor.execute(
            f"SELECT id, username, role, is_active, status, created_at FROM users WHERE id = {placeholder}",
            (user_id,),
        )
        row = cursor.fetchone()
        user = safe_row_to_dict(row, cursor) or {}
        if not user:
            return jsonify({"success": False, "message": "用户不存在"}), 404
        if user.get("role") == "admin":
            return jsonify({"success": False, "message": "不能修改管理员账号的状态"}), 400
        if user.get("is_active") and str(user.get("status") or "").lower() == "approved":
            return jsonify({"success": False, "message": "该用户已是激活状态"}), 400

        cursor.execute(
            f"UPDATE users SET is_active = 1, status = 'approved' WHERE id = {placeholder}",
            (user_id,),
        )
        conn.commit()
        return jsonify({"success": True, "message": "已通过该用户的注册审核"}), 200
    except Exception as e:  # noqa: BLE001
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        handle_exception(
            exception=e,
            context="通过用户审核",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"success": False, "message": "审核失败，请稍后重试"}), 500


@auth_bp.route("/users/<int:user_id>/reject", methods=["POST"])
@csrf_exempt
@auth_service.role_required("admin")
def reject_user(user_id: int):
    """拒绝用户审核：标记为拒绝（status='rejected'，is_active=0），仅管理员可操作"""
    conn = get_db_connection()
    cursor = conn.cursor()
    placeholder = get_param_placeholder()
    try:
        cursor.execute(
            f"SELECT id, username, role, is_active, status FROM users WHERE id = {placeholder}",
            (user_id,),
        )
        row = cursor.fetchone()
        user = safe_row_to_dict(row, cursor) or {}
        if not user:
            return jsonify({"success": False, "message": "用户不存在"}), 404
        if user.get("role") == "admin":
            return jsonify({"success": False, "message": "不能修改管理员账号的状态"}), 400

        # 无论当前是否为待审核/已拒绝/已激活，一旦被拒绝则标记为不可登录 + 拒绝状态
        cursor.execute(
            f"UPDATE users SET is_active = 0, status = 'rejected' WHERE id = {placeholder}",
            (user_id,),
        )
        conn.commit()
        return jsonify({"success": True, "message": "已将该用户标记为拒绝，如有需要可再次通过审核重新启用"}), 200
    except Exception as e:  # noqa: BLE001
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        handle_exception(
            exception=e,
            context="拒绝用户审核",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"success": False, "message": "操作失败，请稍后重试"}), 500

