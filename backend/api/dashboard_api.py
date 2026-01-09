"""
管理员数据看板相关 API

目标：提供一个简单的统计接口，给「我的」页面中的管理员看板使用，
      只做轻量级聚合，不做复杂业务逻辑。
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List

from flask import Blueprint, jsonify

from services.auth_service import auth_service
from utils.db import DatabaseContext, get_param_placeholder
from utils.exception_handler import handle_exception

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/admin/dashboard")


@dashboard_bp.route("/summary", methods=["GET"])
@auth_service.role_required("admin")
def dashboard_summary():
    """
    管理员数据看板：核心统计汇总

    返回内容尽量简单，方便前端快速渲染：
        - 数据采集概况：近 7 / 30 天数量、总量、按 source TOP5
        - 关键词概况：近 30 天 keyword TOP10
        - 数据质量：缺失率、重复率（按 url）
    """
    try:
        today = datetime.utcnow().date()
        start_7d = (today - timedelta(days=6)).strftime("%Y-%m-%d")
        start_30d = (today - timedelta(days=29)).strftime("%Y-%m-%d")

        overview: Dict[str, Any] = {
            "total": 0,
            "total_7d": 0,
            "total_30d": 0,
            "by_source_top5": [],
        }
        keyword_stats: Dict[str, Any] = {
            "top_keywords_30d": [],
        }
        quality: Dict[str, Any] = {
            "total": 0,
            "missing_rates": {},
            "duplicate_rate": 0.0,
        }

        with DatabaseContext() as (conn, cursor):
            placeholder = get_param_placeholder()

            # 总量 & 7 / 30 天数量
            cursor.execute("SELECT COUNT(*) FROM sms")
            row = cursor.fetchone()
            total = int(list(row.values())[0]) if isinstance(row, dict) else int(
                row[0] if row and len(row) > 0 else 0
            )
            overview["total"] = total
            quality["total"] = total

            # 近 7 天
            cursor.execute(
                f"SELECT COUNT(*) FROM sms WHERE time >= {placeholder}",
                (start_7d,),
            )
            row = cursor.fetchone()
            overview["total_7d"] = int(
                list(row.values())[0]
            ) if isinstance(row, dict) else int(row[0] if row and len(row) > 0 else 0)

            # 近 30 天
            cursor.execute(
                f"SELECT COUNT(*) FROM sms WHERE time >= {placeholder}",
                (start_30d,),
            )
            row = cursor.fetchone()
            overview["total_30d"] = int(
                list(row.values())[0]
            ) if isinstance(row, dict) else int(row[0] if row and len(row) > 0 else 0)

            # 按来源 TOP5（近 30 天）
            cursor.execute(
                f"""
                SELECT source, COUNT(*) AS cnt
                FROM sms
                WHERE time >= {placeholder}
                GROUP BY source
                ORDER BY cnt DESC
                LIMIT 5
                """,
                (start_30d,),
            )
            by_source: List[Dict[str, Any]] = []
            for r in cursor.fetchall() or []:
                if isinstance(r, dict):
                    src = (r.get("source") or "").strip() or "未填写来源"
                    cnt = int(r.get("cnt") or 0)
                else:
                    src = (r[0] if len(r) > 0 else "") or "未填写来源"
                    cnt = int(r[1] if len(r) > 1 else 0)
                by_source.append({"source": src, "count": cnt})
            overview["by_source_top5"] = by_source

            # 近 30 天关键词 TOP10（基于 sms.keyword 字段）
            cursor.execute(
                f"""
                SELECT keyword, COUNT(*) AS cnt
                FROM sms
                WHERE time >= {placeholder}
                  AND keyword IS NOT NULL
                  AND keyword <> ''
                GROUP BY keyword
                ORDER BY cnt DESC
                LIMIT 10
                """,
                (start_30d,),
            )
            top_keywords: List[Dict[str, Any]] = []
            for r in cursor.fetchall() or []:
                if isinstance(r, dict):
                    kw = (r.get("keyword") or "").strip()
                    cnt = int(r.get("cnt") or 0)
                else:
                    kw = (r[0] if len(r) > 0 else "") or ""
                    cnt = int(r[1] if len(r) > 1 else 0)
                if not kw:
                    continue
                top_keywords.append({"keyword": kw, "count": cnt})
            keyword_stats["top_keywords_30d"] = top_keywords

            # 数据质量：缺失率（简单选几个关键字段）
            if total > 0:
                fields = {
                    "title": "title",
                    "url": "url",
                    "time": "time",
                    "source": "source",
                }
                missing_rates: Dict[str, float] = {}
                for key, col in fields.items():
                    cursor.execute(
                        f"SELECT COUNT(*) FROM sms WHERE {col} IS NULL OR {col} = ''"
                    )
                    r = cursor.fetchone()
                    missing = int(
                        list(r.values())[0]
                    ) if isinstance(r, dict) else int(
                        r[0] if r and len(r) > 0 else 0
                    )
                    missing_rates[key] = round(missing / total, 4)
                quality["missing_rates"] = missing_rates

                # 重复率：基于 url
                cursor.execute("SELECT COUNT(*) AS c, COUNT(DISTINCT url) AS d FROM sms")
                r = cursor.fetchone()
                if isinstance(r, dict):
                    c_total = int(r.get("c") or 0)
                    d_total = int(r.get("d") or 0)
                else:
                    c_total = int(r[0] if r and len(r) > 0 else 0)
                    d_total = int(r[1] if r and len(r) > 1 else 0)
                dup = max(c_total - d_total, 0)
                quality["duplicate_rate"] = (
                    round(dup / c_total, 4) if c_total > 0 else 0.0
                )

        return (
            jsonify(
                {
                    "success": True,
                    "overview": overview,
                    "keywords": keyword_stats,
                    "quality": quality,
                }
            ),
            200,
        )
    except Exception as e:  # noqa: BLE001
        handle_exception(
            exception=e,
            context="管理员数据看板统计",
            log_level=None,
            reraise=False,
            send_to_monitoring=True,
        )
        return jsonify({"success": False, "message": "获取数据看板统计失败，请稍后再试"}), 500


