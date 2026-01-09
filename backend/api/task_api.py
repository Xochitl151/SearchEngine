"""
任务 API Blueprint
"""
from flask import Blueprint, jsonify, request
import logging

from services.task_service import task_service
from services.auth_service import auth_service
from utils.security import csrf_exempt

logger = logging.getLogger("app")

task_bp = Blueprint("task", __name__, url_prefix="/api/task")


@task_bp.route("/status", methods=["GET"])
@auth_service.login_required
def get_task_status():
    """获取任务状态（需要登录）"""
    status = task_service.get_status_snapshot() if task_service else {}
    return jsonify(status)


@task_bp.route("/run", methods=["POST"])
@csrf_exempt
def run_task():
    """执行爬虫任务（后台运行）"""
    from flask import session
    if not session.get("run_password_authorized"):
        return jsonify({"success": False, "message": "请先输入刷新密码验证后再进行操作"}), 403
    payload = request.get_json(silent=True) or {}
    current_user = auth_service.get_current_user()
    remote_addr = request.remote_addr or ""
    if not task_service:
        return jsonify({"success": False, "message": "任务服务未初始化"}), 500
    body, status = task_service.request_run(payload, current_user, remote_addr)
    return jsonify(body), status

