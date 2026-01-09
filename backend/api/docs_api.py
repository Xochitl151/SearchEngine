"""
API文档生成 Blueprint
使用 flask-restx 生成 Swagger/OpenAPI 文档
"""
from flask import Blueprint
from typing import Optional
import logging

logger = logging.getLogger("app")

# 尝试导入 flask-restx
try:
    from flask_restx import Api, Resource, fields, Namespace
    FLASK_RESTX_AVAILABLE = True
except ImportError:
    FLASK_RESTX_AVAILABLE = False
    logger.warning("flask-restx 未安装，API文档功能已禁用。建议运行: pip install flask-restx")

# 创建Blueprint
docs_bp = Blueprint('docs', __name__, url_prefix='/api/docs')

# 创建API文档对象
if FLASK_RESTX_AVAILABLE:
    api = Api(
        docs_bp,
        version='1.0',
        title='项目招投标搜索引擎 API',
        description='提供数据查询、搜索、筛选、导入导出等功能的RESTful API',
        doc='/',  # Swagger UI路径
        prefix='/api/docs'
    )
    
    # 定义命名空间
    ns_sms = Namespace('sms', description='招投标数据相关接口')
    ns_auth = Namespace('auth', description='认证相关接口')
    ns_task = Namespace('task', description='任务管理相关接口')
    ns_keyword = Namespace('keyword', description='关键词管理相关接口')
    ns_data = Namespace('data', description='数据管理相关接口')
    ns_health = Namespace('health', description='健康检查和监控相关接口')
    
    api.add_namespace(ns_sms)
    api.add_namespace(ns_auth)
    api.add_namespace(ns_task)
    api.add_namespace(ns_keyword)
    api.add_namespace(ns_data)
    api.add_namespace(ns_health)
    
    # 定义数据模型
    sms_model = api.model('SMS', {
        'id': fields.Integer(description='数据ID'),
        'title': fields.String(description='标题'),
        'url': fields.String(description='链接地址'),
        'time': fields.String(description='发布时间'),
        'source': fields.String(description='来源网站'),
        'keyword': fields.String(description='关键词')
    })
    
    pagination_model = api.model('Pagination', {
        'data': fields.List(fields.Nested(sms_model), description='数据列表'),
        'total_records': fields.Integer(description='总记录数'),
        'last_updated': fields.String(description='最后更新时间'),
        'current_page': fields.Integer(description='当前页码'),
        'per_page': fields.Integer(description='每页数量'),
        'total_pages': fields.Integer(description='总页数')
    })
    
    search_params = api.parser()
    search_params.add_argument('q', type=str, location='query', help='搜索关键词（支持多关键词，空格/逗号分隔）')
    search_params.add_argument('mode', type=str, location='query', choices=['and', 'or'], default='or', help='逻辑模式：and 或 or')
    search_params.add_argument('page', type=int, location='query', default=1, help='页码')
    search_params.add_argument('per_page', type=int, location='query', default=20, help='每页数量')
    search_params.add_argument('start_date', type=str, location='query', help='开始日期（格式：YYYY-MM-DD）')
    search_params.add_argument('end_date', type=str, location='query', help='结束日期（格式：YYYY-MM-DD）')
    search_params.add_argument('source', type=str, location='query', help='网站来源筛选')
    
    # 定义接口文档
    @ns_sms.route('/search')
    class SearchAPI(Resource):
        @ns_sms.doc('search', parser=search_params)
        @ns_sms.marshal_with(pagination_model)
        def get(self):
            """搜索招投标数据"""
            pass
    
    @ns_sms.route('/sms')
    class SMSListAPI(Resource):
        @ns_sms.doc('get_all_sms', parser=search_params)
        @ns_sms.marshal_with(pagination_model)
        def get(self):
            """获取所有招投标数据（支持分页、排序、筛选）"""
            pass
    
    @ns_health.route('/health')
    class HealthAPI(Resource):
        @ns_health.doc('health')
        def get(self):
            """健康检查"""
            pass
    
    @ns_health.route('/metrics')
    class MetricsAPI(Resource):
        @ns_health.doc('metrics')
        def get(self):
            """获取运行指标"""
            pass
    
    @ns_data.route('/import')
    class ImportAPI(Resource):
        @ns_data.doc('import')
        def post(self):
            """导入数据"""
            pass
    
    @ns_data.route('/export')
    class ExportAPI(Resource):
        @ns_data.doc('export', parser=search_params)
        def get(self):
            """导出数据（CSV格式）"""
            pass
    
    @ns_task.route('/status')
    class TaskStatusAPI(Resource):
        @ns_task.doc('task_status')
        def get(self):
            """获取任务状态"""
            pass
    
    @ns_task.route('/run')
    class TaskRunAPI(Resource):
        @ns_task.doc('task_run')
        def post(self):
            """执行任务（需要Token验证）"""
            pass

