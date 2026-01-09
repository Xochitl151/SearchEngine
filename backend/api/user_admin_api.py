"""
用户管理相关的管理端 API
目前主要用于：启用 / 停用普通用户账号
"""
from flask import Blueprint, jsonify

from services.auth_service import auth_service
from utils.db import get_db_connection, get_param_placeholder
from utils.common import safe_row_to_dict
from utils.exception_handler import handle_exception
from utils.security import csrf_exempt

user_admin_bp = Blueprint("user_admin", __name__, url_prefix="/api/users")


@user_admin_bp.route("/<int:user_id>/disable", methods=["POST"])
@csrf_exempt
@auth_service.role_required("admin")
def disable_user(user_id: int):
    """停用用户账号（status='disabled'，is_active=0），仅管理员可操作"""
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
        current_user = auth_service.get_current_user()
        current_user_id = current_user.get("id") if current_user else None

        if user.get("role") == "admin" and user.get("id") == current_user_id:
            return jsonify({"success": False, "message": "不能停用您自己的管理员账号"}), 400

        cursor.execute(
            f"UPDATE users SET is_active = 0, status = 'disabled' WHERE id = {placeholder}",
            (user_id,),
        )
        conn.commit()
        return jsonify({"success": True, "message": "已将该用户账号停用，无法再登录系统"}), 200
    except Exception as e:  # noqa: BLE001
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        handle_exception(
            exception=e,
            context="停用用户账号",
            log_level=None,
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"success": False, "message": "停用失败，请稍后重试"}), 500


