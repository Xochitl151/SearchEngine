"""
健康检查和监控API Blueprint
提供健康检查、监控指标接口
"""
from flask import Blueprint, jsonify, Response
from typing import Dict, Any
from utils.exception_handler import handle_exception
from utils.db import get_db_connection, DatabaseContext, get_db_type
from paths import SMS_JSON_PATH
import logging
import time
import os
import threading
from collections import defaultdict

logger = logging.getLogger("app")

# 创建Blueprint
health_bp = Blueprint('health', __name__)

# 导入必要的函数（从 utils.db_init）
from utils.db_init import get_last_updated_time

# 导入任务服务（如果可用）
try:
    from services.task_service import task_service
    TASK_SERVICE_AVAILABLE = True
except ImportError:
    TASK_SERVICE_AVAILABLE = False
    task_service = None

# 避免循环引用：不要从 app.py 导入任何对象，全部本地初始化，防止 Blueprint 在 app.register_blueprint 之后继续注册路由/变量。
metrics_lock = threading.Lock()
metrics_state = {
    'start_time': time.time(),
    'request_total': 0,
    'request_duration_ms_total': 0.0,
    'request_by_method': defaultdict(int),
    'request_by_status': defaultdict(int),
    'last_request_at': None,
    'last_request_id': None,
    'health_checks': 0,
    'health_failures': 0,
    'last_health_status': None,
    'last_health_checked_at': None,
    'last_data_count': None,
}


@health_bp.route('/health', methods=['GET'])
def health():
    """
    健康检查：应用在线、数据库连通、最后更新时间、数据条数
    """
    ok = True
    db_ok = True
    last_updated = '未知'
    data_count = 0
    message = ''
    db_type = 'unknown'
    db_target = 'unknown'
    
    try:
        db_type = get_db_type().upper()
        # 尽可能把“正在连哪个库”暴露出来，便于排查“爬虫写A库/搜索读B库”问题
        if db_type.lower() == 'mysql':
            db_target = f"{os.getenv('MYSQL_HOST', 'localhost')}:{os.getenv('MYSQL_PORT', '3306')}/{os.getenv('MYSQL_DATABASE', 'searchengine')}"
        else:
            db_target = os.getenv('DATABASE_PATH', 'data/sms.db')

        with DatabaseContext() as (conn, cursor):
            cursor.execute('SELECT 1')
            _ = cursor.fetchone()
            last_updated = get_last_updated_time()
            
            # 检查数据条数
            cursor.execute('SELECT COUNT(*) FROM sms')
            result = cursor.fetchone()
            # 处理不同的返回格式（DictCursor/Row 返回字典，普通游标返回元组）
            if result is not None:
                try:
                    if isinstance(result, dict):
                        data_count = list(result.values())[0]
                    else:
                        data_count = result[0]
                except (KeyError, IndexError, TypeError):
                    data_count = 0
            else:
                data_count = 0
            
            # 如果数据库为空，尝试自动导入（仅在健康检查时，避免频繁导入）
            if data_count == 0:
                # 检查是否有数据文件可以导入
                json_files = [str(SMS_JSON_PATH), 'logs/dataList_latest.json']
                has_data_file = any(os.path.exists(f) for f in json_files)
                if has_data_file:
                    message = '数据库为空，检测到数据文件，建议运行 /api/import 接口导入数据'
                else:
                    message = '数据库为空，建议运行爬虫任务生成数据'
    except Exception as e:
        db_ok = False
        ok = False
        message = f'数据库连接失败: {str(e)}'
        handle_exception(
            exception=e,
            context="健康检查数据库",
            log_level=logging.WARNING,
            reraise=False,
            send_to_monitoring=False
        )
    
    # 注意：logging 的 extra 中不能使用 'message' 关键字，避免 KeyError
    logger.info(
        "health check evaluated",
        extra={
            'health_ok': ok,
            'db_ok': db_ok,
            'data_count': data_count,
            'health_message': message or '',
            'last_updated': last_updated
        }
    )

    with metrics_lock:
        metrics_state['health_checks'] += 1
        metrics_state['last_health_status'] = ok
        from datetime import datetime
        metrics_state['last_health_checked_at'] = datetime.utcnow().isoformat() + 'Z'
        metrics_state['last_data_count'] = data_count
        if not ok:
            metrics_state['health_failures'] += 1

    response_data = {
        'ok': ok,
        'db': db_ok,
        'db_type': db_type,
        'db_target': db_target,
        'last_updated': last_updated,
        'data_count': data_count
    }
    if message:
        response_data['message'] = message
    
    return jsonify(response_data), (200 if ok else 500)


@health_bp.route('/metrics', methods=['GET'])
def metrics():
    """
    基础运行指标，用于外部监控或告警系统采集。
    """
    with metrics_lock:
        uptime_seconds = int(time.time() - metrics_state['start_time'])
        total = metrics_state['request_total'] or 1
        
        # 获取任务状态（如果可用）
        task_snapshot = {}
        if TASK_SERVICE_AVAILABLE and task_service:
            try:
                task_snapshot = task_service.get_status_snapshot()
            except Exception:
                task_snapshot = {'running': False, 'status': 'unknown'}
        else:
            task_snapshot = {'running': False, 'status': 'unknown'}
        
        response = {
            'uptime_seconds': uptime_seconds,
            'request_total': metrics_state['request_total'],
            'request_average_duration_ms': round(metrics_state['request_duration_ms_total'] / total, 2),
            'request_by_method': dict(metrics_state['request_by_method']),
            'request_by_status': dict(metrics_state['request_by_status']),
            'last_request_at': metrics_state['last_request_at'],
            'last_request_id': metrics_state['last_request_id'],
            'health_checks': metrics_state['health_checks'],
            'health_failures': metrics_state['health_failures'],
            'last_health_status': metrics_state['last_health_status'],
            'last_health_checked_at': metrics_state['last_health_checked_at'],
            'last_data_count': metrics_state['last_data_count'],
            'task_running': task_snapshot.get('running'),
            'task_status': task_snapshot.get('status'),
        }

    return jsonify(response)


@health_bp.route('/e2cca4c2f84732b90eaf928c63f4c61c.txt')
def verification_file():
    """
    搜索引擎/平台验证文件，直接返回指定内容。
    """
    content = "f6277f86862a1d412a807ce7c212bc93211f20c8"
    return Response(content, mimetype='text/plain')


@health_bp.route('/performance', methods=['GET'])
def performance():
    """
    性能监控：查询性能统计、缓存统计、并发统计
    """
    try:
        from utils.performance import (
            get_query_performance_stats, 
            get_cache_stats,
            get_concurrent_stats,
            get_slow_queries
        )
        
        query_stats = get_query_performance_stats()
        cache_stats = get_cache_stats()
        concurrent_stats = get_concurrent_stats()
        slow_queries = get_slow_queries(limit=20)  # 获取最近20条慢查询
        
        response = {
            'query_performance': query_stats,
            'cache_stats': cache_stats,
            'concurrent_stats': concurrent_stats,
            'slow_queries': slow_queries
        }
        
        return jsonify(response), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="获取性能监控数据",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=False
        )
        return jsonify({'error': f'获取性能监控数据失败: {str(e)}'}), 500


@health_bp.route('/indexes', methods=['GET'])
def indexes():
    """
    数据库索引分析：显示所有表的索引信息
    """
    try:
        from utils.performance import get_database_indexes
        
        with DatabaseContext() as (conn, cursor):
            indexes_info = get_database_indexes(conn)
        
        return jsonify({
            'indexes': indexes_info
        }), 200
    except Exception as e:
        handle_exception(
            exception=e,
            context="获取索引信息",
            log_level=logging.ERROR,
            reraise=False,
            send_to_monitoring=False
        )
        return jsonify({'error': f'获取索引信息失败: {str(e)}'}), 500
