"""
任务服务
负责任务状态管理与运行爬虫脚本
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


class TaskService:
    def __init__(
        self,
        *,
        run_token: str,
        base_dir: Path,
        run_script: Path,
        import_data_fn: Callable[[], None],
        sync_github_fn: Optional[Callable[[], Tuple[bool, str]]],
        logger,
        max_keyword_length: int,
        max_runtime_keywords: int,
    ) -> None:
        self.run_token = run_token
        self.base_dir = base_dir
        self.run_script = run_script
        self.import_data_fn = import_data_fn
        self.sync_github_fn = sync_github_fn
        self.logger = logger
        self.max_keyword_length = max_keyword_length
        self.max_runtime_keywords = max_runtime_keywords

        self.task_status: Dict[str, Any] = {
            "running": False,
            "start_time": None,
            "end_time": None,
            "status": "idle",
            "message": "",
        }
        self.task_lock = threading.Lock()

    # ---------- 状态 ----------
    def get_status_snapshot(self) -> Dict[str, Any]:
        with self.task_lock:
            return dict(self.task_status)

    # ---------- 入口校验 ----------
    def _sanitize_keywords(self, requested_keywords: Optional[List[str]]) -> Tuple[bool, Optional[List[str]], Optional[str], int]:
        if requested_keywords is None:
            return True, None, None, 200
        if not isinstance(requested_keywords, list):
            return False, None, "keywords 参数必须为字符串数组", 400

        sanitized: List[str] = []
        seen = set()
        for kw in requested_keywords:
            if not isinstance(kw, str):
                continue
            trimmed = kw.strip()
            if not trimmed or trimmed in seen:
                continue
            sanitized.append(trimmed[: self.max_keyword_length])
            seen.add(trimmed)
            if len(sanitized) >= self.max_runtime_keywords:
                break

        if not sanitized:
            return False, None, "关键词参数为空或无效", 400
        return True, sanitized, None, 200

    def _authorize(self, current_user: Optional[Dict[str, str]], provided_token: str, remote_addr: str) -> Tuple[bool, Dict[str, Any], int]:
        authorized = False
        if current_user:
            authorized = True
        elif provided_token and provided_token == self.run_token:
            authorized = True

        if not authorized:
            self.logger.warning(f"任务接口验证失败: from {remote_addr}")
            return False, {
                "success": False,
                "message": "需要登录或提供有效的运行 Token",
                "status": "unauthorized",
            }, 401
        return True, {}, 200

    # ---------- 运行任务 ----------
    def request_run(self, payload: Dict, current_user: Optional[Dict[str, str]], remote_addr: str) -> Tuple[Dict, int]:
        provided_token = payload.get("token", "") or ""
        ok_auth, auth_body, status = self._authorize(current_user, provided_token, remote_addr)
        if not ok_auth:
            return auth_body, status

        requested_keywords = payload.get("keywords") if isinstance(payload, dict) else None
        ok_kw, keyword_subset, kw_msg, kw_status = self._sanitize_keywords(requested_keywords)
        if not ok_kw:
            return {"success": False, "message": kw_msg}, kw_status

        with self.task_lock:
            if self.task_status["running"]:
                return {
                    "success": False,
                    "message": "任务正在运行中，请勿重复触发",
                    "status": self.task_status["status"],
                    "start_time": self.task_status["start_time"],
                    "note": "这是正常情况，说明之前的任务已成功启动。请等待任务完成或查看 /api/task/status 了解详情。",
                }, 400

            # 标记任务开始
            self.task_status["running"] = True
            self.task_status["status"] = "running"
            self.task_status["start_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.task_status["end_time"] = None
            if keyword_subset:
                self.task_status["message"] = f"任务已启动，仅刷新关键词：{', '.join(keyword_subset)}"
            else:
                self.task_status["message"] = "任务已启动，正在后台执行..."

        thread = threading.Thread(
            target=self._run_task_thread,
            kwargs={"keyword_subset": keyword_subset},
            daemon=True,
        )
        thread.start()

        return {
            "success": True,
            "message": "任务已启动，正在后台执行" if not keyword_subset else f"任务已启动，仅刷新关键词：{', '.join(keyword_subset)}",
            "status": "running",
            "requested_keywords": keyword_subset or [],
        }, 200

    def _run_task_thread(self, keyword_subset: Optional[List[str]]) -> None:
        try:
            env = os.environ.copy()
            if keyword_subset:
                env["CRAWLER_KEYWORDS"] = ",".join(keyword_subset)
                self.logger.info("以关键词模式运行任务：%s", env["CRAWLER_KEYWORDS"])
            else:
                self.logger.info("以全量模式运行爬虫任务")

            # 使用 docker exec 调用容器内的爬虫环境
            result = subprocess.run(
                [
                    'docker', 'exec', 'searchengine-crawler',
                    'python', '/app/backend/run_spiders.py'
                ],
                capture_output=True,
                text=True,
                timeout=3600,
                cwd=os.fspath(self.base_dir),
                env=env,
            )


            data_imported = False
            try:
                self.import_data_fn()
                data_imported = True
                self.logger.info("任务完成后自动导入数据成功")
            except Exception as import_err:  # noqa: BLE001
                self.logger.warning(f"任务完成后自动导入数据失败: {import_err}")

            github_synced = False
            if data_imported and self.sync_github_fn:
                try:
                    success, message = self.sync_github_fn()
                    if success:
                        github_synced = True
                        self.logger.info(f"✅ {message}")
                    else:
                        self.logger.warning(f"⚠️ GitHub 同步失败: {message}")
                except Exception as sync_err:  # noqa: BLE001
                    self.logger.warning(f"GitHub 同步异常: {sync_err}")

            with self.task_lock:
                self.task_status["running"] = False
                self.task_status["end_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                if result.returncode == 0:
                    status_msg = "任务执行成功"
                    if data_imported:
                        status_msg += "，数据已更新"
                    if github_synced:
                        status_msg += "，已同步到 Git"
                    if keyword_subset:
                        status_msg += f"（关键词：{', '.join(keyword_subset)}）"
                    self.task_status["status"] = "success"
                    self.task_status["message"] = status_msg
                else:
                    error_info: List[str] = []
                    if result.stderr:
                        stderr_lines = result.stderr.strip().split("\n")
                        if len(stderr_lines) > 5:
                            error_info.append("\n".join(stderr_lines[-5:]))
                        else:
                            error_info.append(result.stderr[:300])
                    elif result.stdout:
                        stdout_lines = result.stdout.strip().split("\n")
                        error_lines = [
                            line for line in stdout_lines if "error" in line.lower() or "失败" in line or "错误" in line or "exception" in line.lower()
                        ]
                        if error_lines:
                            error_info.append("\n".join(error_lines[-3:]))

                    if not error_info:
                        error_info.append("部分爬虫执行失败，请查看日志了解详情")

                    error_msg = "\n".join(error_info)
                    if data_imported:
                        status_msg = "部分爬虫失败，但数据已更新"
                        if github_synced:
                            status_msg += "，已同步到 Git"
                        if keyword_subset:
                            status_msg += f"（关键词：{', '.join(keyword_subset)}）"
                        status_msg += f"。错误: {error_msg[:200]}"
                        self.task_status["status"] = "partial_success"
                        self.task_status["message"] = status_msg
                    else:
                        self.task_status["status"] = "failed"
                        failure_msg = f"任务执行失败: {error_msg[:200]}"
                        if keyword_subset:
                            failure_msg += f"（关键词：{', '.join(keyword_subset)}）"
                        self.task_status["message"] = failure_msg
        except subprocess.TimeoutExpired:
            self._on_timeout(keyword_subset)
        except Exception as e:  # noqa: BLE001
            self._on_exception(keyword_subset, e)

    def _on_timeout(self, keyword_subset: Optional[List[str]]) -> None:
        try:
            self.import_data_fn()
            self.logger.info("任务超时后尝试导入数据成功")
            if self.sync_github_fn:
                try:
                    success, message = self.sync_github_fn()
                    if success:
                        self.logger.info(f"✅ {message}")
                except Exception:
                    pass
        except Exception:
            pass

        with self.task_lock:
            self.task_status["running"] = False
            self.task_status["status"] = "failed"
            self.task_status["end_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            timeout_msg = "任务执行超时（超过1小时）"
            if keyword_subset:
                timeout_msg += f"（关键词：{', '.join(keyword_subset)}）"
            self.task_status["message"] = timeout_msg

    def _on_exception(self, keyword_subset: Optional[List[str]], exc: Exception) -> None:
        try:
            self.import_data_fn()
            self.logger.info("任务异常后尝试导入数据成功")
            if self.sync_github_fn:
                try:
                    success, message = self.sync_github_fn()
                    if success:
                        self.logger.info(f"✅ {message}")
                except Exception:
                    pass
        except Exception:
            pass

        with self.task_lock:
            self.task_status["running"] = False
            self.task_status["status"] = "failed"
            self.task_status["end_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            exception_msg = f"任务执行异常: {str(exc)[:200]}"
            if keyword_subset:
                exception_msg += f"（关键词：{', '.join(keyword_subset)}）"
            self.task_status["message"] = exception_msg


# 单例在 app.py 中初始化（需要依赖注入）
task_service: Optional[TaskService] = None

def set_task_service(instance: TaskService) -> None:
    global task_service
    task_service = instance

