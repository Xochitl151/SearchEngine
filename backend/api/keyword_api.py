"""
关键词管理 API Blueprint
"""
from flask import Blueprint, jsonify, request
from typing import Any, Dict, List, Optional

from services.validation_service import ValidationService
from services.auth_service import auth_service
from utils.db import get_db_connection, get_param_placeholder, is_mysql, DatabaseContext
from utils.exception_handler import handle_exception
from utils.security import csrf_exempt

keyword_bp = Blueprint("keyword", __name__, url_prefix="/api")
validation_service = ValidationService()


def _fetch_default_keywords() -> List[str]:
    """
    尝试从配置导入默认关键词；若失败则返回内置默认列表。
    """
    try:
        from config import DEFAULT_KEYWORDS
        return list(DEFAULT_KEYWORDS)
    except ImportError:
        try:
            from backend.config import DEFAULT_KEYWORDS
            return list(DEFAULT_KEYWORDS)
        except ImportError:
            return ["专线", "短信", "智慧", "公有云", "私有云", "政务云", "云计算", "云", "广东"]


@keyword_bp.route("/keywords", methods=["GET"])
def get_keywords() -> tuple:
    """
    获取关键词列表（用户 + 默认）
    """
    try:
        with DatabaseContext() as (conn, cursor):
            cursor.execute(
                """
                SELECT id, keyword, enabled, created_at, updated_at
                FROM user_keywords
                ORDER BY created_at DESC
                """
            )
            keywords: List[Dict[str, Any]] = []
            for row in cursor.fetchall():
                if isinstance(row, dict):
                    keywords.append(
                        {
                            "id": row.get("id", 0),
                            "keyword": row.get("keyword", ""),
                            "enabled": bool(row.get("enabled", 0)),
                            "created_at": row.get("created_at", ""),
                            "updated_at": row.get("updated_at", ""),
                            "is_default": False,
                        }
                    )
                else:
                    keywords.append(
                        {
                            "id": row[0],
                            "keyword": row[1],
                            "enabled": bool(row[2]),
                            "created_at": row[3],
                            "updated_at": row[4],
                            "is_default": False,
                        }
                    )

            for kw in _fetch_default_keywords():
                exists = any(k["keyword"] == kw for k in keywords)
                if not exists:
                    keywords.append(
                        {
                            "id": None,
                            "keyword": kw,
                            "enabled": True,
                            "created_at": None,
                            "updated_at": None,
                            "is_default": True,
                        }
                    )

            return jsonify({"keywords": keywords}), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="获取关键词列表",
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"error": f"获取关键词列表失败: {str(e)}"}), 500


@keyword_bp.route("/keywords", methods=["POST"])
@csrf_exempt
@auth_service.role_required("admin")
def add_keyword() -> tuple:
    """
    添加用户关键词
    """
    try:
        data = request.get_json(force=True, silent=True) or {}
        keyword = (data.get("keyword") or "").strip()

        if not keyword:
            return jsonify({"error": "关键词不能为空"}), 400
        if len(keyword) < 2:
            return jsonify({"error": "关键词至少2个字符"}), 400
        if len(keyword) > 50:
            return jsonify({"error": "关键词不能超过50个字符"}), 400

        if keyword in _fetch_default_keywords():
            return jsonify({"error": "该关键词为系统默认关键词，无需添加"}), 400

        try:
            with DatabaseContext() as (conn, cursor):
                placeholder = get_param_placeholder()
                cursor.execute(
                    f"""
                    INSERT INTO user_keywords (keyword, enabled)
                    VALUES ({placeholder}, 1)
                    """,
                    (keyword,),
                )
                conn.commit()
                keyword_id = cursor.lastrowid
                return (
                    jsonify(
                        {
                            "success": True,
                            "message": "关键词添加成功",
                            "id": keyword_id,
                        }
                    ),
                    200,
                )
        except Exception as e:  # integrity handled generically
            handle_exception(
                exception=e,
                context="添加关键词（内部）",
                reraise=False,
                send_to_monitoring=True,
            )
            return jsonify({"error": f"添加失败: {str(e)}"}), 500
    except Exception as e:
        handle_exception(
            exception=e,
            context="添加关键词",
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"error": f"添加关键词失败: {str(e)}"}), 500


@keyword_bp.route("/keywords/<int:keyword_id>", methods=["PUT"])
@csrf_exempt
@auth_service.role_required("admin")
def update_keyword(keyword_id: int) -> tuple:
    """
    更新关键词（启用/禁用）
    """
    try:
        data = request.get_json(force=True, silent=True) or {}
        enabled = bool(data.get("enabled", True))

        with DatabaseContext() as (conn, cursor):
            placeholder = get_param_placeholder()
            datetime_func = "NOW()" if is_mysql() else "datetime('now')"
            cursor.execute(
                f"""
                UPDATE user_keywords
                SET enabled = {placeholder}, updated_at = {datetime_func}
                WHERE id = {placeholder}
                """,
                (1 if enabled else 0, keyword_id),
            )
            conn.commit()

            if cursor.rowcount == 0:
                return jsonify({"error": "关键词不存在"}), 404

            return jsonify({"success": True, "message": "更新成功"}), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="更新关键词",
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"error": f"更新失败: {str(e)}"}), 500


@keyword_bp.route("/keywords/<int:keyword_id>", methods=["DELETE"])
@csrf_exempt
@auth_service.role_required("admin")
def delete_keyword(keyword_id: int) -> tuple:
    """
    删除关键词
    """
    try:
        with DatabaseContext() as (conn, cursor):
            placeholder = get_param_placeholder()
            cursor.execute(
                f"SELECT keyword FROM user_keywords WHERE id = {placeholder}",
                (keyword_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return jsonify({"error": "关键词不存在"}), 404

            keyword_name = row.get("keyword") if isinstance(row, dict) else row[0]

            cursor.execute(
                f"DELETE FROM user_keywords WHERE id = {placeholder}",
                (keyword_id,),
            )
            conn.commit()

            return jsonify({"success": True, "message": "删除成功"}), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="删除关键词",
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"error": f"删除失败: {str(e)}"}), 500

