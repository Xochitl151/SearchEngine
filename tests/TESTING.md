# 测试文档

本文档详细说明了 SearchEngine 项目的测试套件，包括测试结构、运行方法和测试覆盖范围。

## 📊 测试统计

- **测试文件数量**: 5个
- **测试用例总数**: 69个
- **通过率**: 98.5% (68/69通过，1个跳过)
- **测试覆盖模块**: 
  - 爬虫模块 (spiders/)
  - 页面视图 (views/)
  - API端点 (api/)
  - 安全模块 (utils/security.py)
  - 验证服务 (services/validation_service.py)
  - 数据处理 (utils/data_processor.py)

## 📁 测试结构

```
tests/
├── __init__.py                 # 测试包初始化
├── conftest.py                 # pytest配置和共享fixtures
├── test_spiders.py             # 爬虫功能测试 (9个测试)
├── test_pages.py               # 页面功能测试 (13个测试)
├── test_security.py            # 安全功能测试 (21个测试)
├── test_api.py                 # API功能测试 (18个测试)
├── test_integration.py         # 集成测试 (5个测试)
├── README.md                   # 测试详细说明
└── TROUBLESHOOTING.md          # 故障排除指南
```

## 🚀 快速开始

### 环境准备

1. **安装依赖**
   ```bash
   pip install -r requirements.txt
   pip install pymysql  # MySQL测试需要
   ```

2. **配置数据库**

   **方式1：使用MySQL（推荐，与生产环境一致）**
   
   编辑 `tests/conftest.py`，找到MySQL配置部分：
   ```python
   os.environ['DB_TYPE'] = 'mysql'
   os.environ['MYSQL_HOST'] = 'localhost'
   os.environ['MYSQL_PORT'] = '3306'
   os.environ['MYSQL_USER'] = 'root'
   os.environ['MYSQL_PASSWORD'] = 'your-password'  # 修改为你的密码
   os.environ['MYSQL_DATABASE'] = 'searchengine_test'  # 测试数据库
   ```

   **方式2：使用SQLite（快速测试）**
   
   注释掉MySQL配置，使用默认SQLite：
   ```python
   # os.environ['DB_TYPE'] = 'mysql'
   # ... 注释掉MySQL配置
   os.environ['DB_TYPE'] = 'sqlite'
   ```

### 运行测试

**运行所有测试：**
```bash
pytest tests/ -v
```

**运行特定测试文件：**
```bash
# 爬虫测试
pytest tests/test_spiders.py -v

# 页面测试
pytest tests/test_pages.py -v

# 安全测试
pytest tests/test_security.py -v

# API测试
pytest tests/test_api.py -v
```

**运行特定测试类或方法：**
```bash
# 运行特定测试类
pytest tests/test_security.py::TestSecurityHeaders -v

# 运行特定测试方法
pytest tests/test_api.py::TestHealthAPI::test_health_endpoint -v
```

**按标记运行：**
```bash
# 只运行爬虫测试
pytest -m spider -v

# 只运行安全测试
pytest -m security -v

# 排除慢速测试
pytest -m "not slow" -v
```

**查看测试覆盖率：**
```bash
pytest tests/ --cov=backend --cov-report=term-missing --cov-report=html
```

覆盖率报告将生成在 `htmlcov/index.html`。

## 📋 测试详细说明

### 1. 爬虫功能测试 (`test_spiders.py`)

**测试内容：**
- ✅ 爬虫模块导入检查
- ✅ 爬虫数据结构验证
- ✅ 数据格式验证（必需字段检查）
- ✅ 数据处理和清洗功能
- ✅ 数据去重功能
- ✅ 爬虫脚本依赖检查

**示例：**
```python
def test_spider_output_required_fields(self):
    """测试爬虫输出必需的字段"""
    required_fields = ['title', 'url', 'time']
    # ... 验证字段存在
```

### 2. 页面功能测试 (`test_pages.py`)

**测试内容：**
- ✅ 首页路由和模板渲染
- ✅ 搜索页路由和模板渲染
- ✅ 登录页路由和模板渲染
- ✅ 静态文件访问（CSS、JS、favicon）
- ✅ 页面Blueprint注册检查
- ✅ 404错误处理

**示例：**
```python
def test_home_page_route(self, client):
    """测试首页路由"""
    response = client.get('/')
    assert response.status_code == 200
    assert 'text/html' in response.content_type
```

### 3. 安全功能测试 (`test_security.py`)

**测试内容：**

#### 安全响应头
- ✅ X-Frame-Options: DENY
- ✅ X-Content-Type-Options: nosniff
- ✅ X-XSS-Protection
- ✅ Referrer-Policy
- ✅ Content-Security-Policy (CSP)
- ✅ Permissions-Policy

#### CSRF保护
- ✅ CSRF模块导入检查
- ✅ CSRF豁免装饰器

#### 认证和授权
- ✅ 登录保护装饰器
- ✅ 未授权访问阻止
- ✅ 已认证用户访问

#### 输入验证
- ✅ 关键词验证（长度限制、清理）
- ✅ 日期格式验证
- ✅ 来源验证

#### SQL注入防护
- ✅ 关键词SQL注入尝试
- ✅ 来源SQL注入尝试

#### 参数验证
- ✅ 分页参数验证
- ✅ 排序字段验证（白名单）
- ✅ 排序方向验证

#### 会话安全
- ✅ HttpOnly Cookie设置

**示例：**
```python
def test_x_frame_options_header(self, client):
    """测试X-Frame-Options响应头"""
    response = client.get('/')
    assert 'X-Frame-Options' in response.headers
    assert response.headers['X-Frame-Options'] == 'DENY'
```

### 4. API功能测试 (`test_api.py`)

**测试内容：**

#### 健康检查API
- ✅ `/health` 端点可用性
- ✅ 响应格式验证

#### 搜索API
- ✅ 认证要求检查
- ✅ 关键词搜索功能
- ✅ 分页功能
- ✅ 筛选功能

#### SMS数据API
- ✅ 认证要求检查
- ✅ 数据获取功能
- ✅ 日期筛选
- ✅ 来源筛选

#### 认证API
- ✅ 用户注册
- ✅ 用户登录
- ✅ 获取当前用户信息
- ✅ 用户登出

#### 任务管理API
- ✅ 任务状态查询
- ✅ Token验证
- ✅ 任务执行权限

#### 查询统计API
- ✅ 认证要求检查
- ✅ 统计数据获取

**示例：**
```python
def test_search_with_keywords(self, authenticated_client):
    """测试关键词搜索"""
    response = authenticated_client.get('/api/search?q=招标')
    assert response.status_code == 200
    data = json.loads(response.get_data(as_text=True))
    assert isinstance(data, dict)
```

### 5. 集成测试 (`test_integration.py`)

**测试内容：**
- ✅ 端到端工作流（注册→登录→搜索）
- ✅ 页面导航（首页→搜索页）
- ✅ 数据流（插入→检索）
- ✅ 安全功能集成（所有页面的安全头）

**示例：**
```python
def test_register_login_search_workflow(self, client):
    """测试完整的注册-登录-搜索流程"""
    # 1. 注册
    # 2. 登录
    # 3. 搜索
```

## 🔧 测试Fixtures

### `client`
Flask测试客户端，用于发送HTTP请求。

```python
def test_example(client):
    response = client.get('/')
    assert response.status_code == 200
```

### `authenticated_client`
已认证的Flask测试客户端，自动创建测试用户并登录。

```python
def test_protected_endpoint(authenticated_client):
    response = authenticated_client.get('/api/sms')
    assert response.status_code == 200
```

### `app_with_test_db`
使用测试数据库的Flask应用实例。

### `sample_sms_data`
示例SMS数据，用于测试数据操作。

### `populate_test_db`
向测试数据库填充示例数据的fixture。

## ⚙️ 测试配置

### pytest.ini

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = 
    -v
    --strict-markers
    --tb=short
markers =
    spider: 爬虫功能测试
    page: 页面功能测试
    security: 安全功能测试
    api: API功能测试
    integration: 集成测试
    slow: 运行较慢的测试
    unit: 单元测试
```

### 环境变量

测试自动配置以下环境变量（在`conftest.py`中）：

- `FLASK_DEBUG=1` - 调试模式
- `CSRF_ENABLED=false` - 测试时禁用CSRF
- `RUN_TOKEN=test-token-12345` - 测试Token
- `RUN_PASSWORD=test-password-12345` - 测试密码
- `LOG_LEVEL=DEBUG` - 调试日志级别
- `DB_TYPE` - 数据库类型（mysql/sqlite）

## 📈 测试覆盖率

运行测试覆盖率报告：

```bash
pytest tests/ --cov=backend --cov-report=term-missing --cov-report=html
```

**当前覆盖率：**
- 爬虫模块: 基础结构测试
- API模块: 主要端点测试
- 安全模块: 核心安全功能测试
- 页面模块: 路由和渲染测试

## 🐛 常见问题

### 1. 数据库连接失败

**问题**: `ModuleNotFoundError: No module named 'pymysql'`

**解决**: 
```bash
pip install pymysql
```

### 2. 测试数据库文件被锁定

**问题**: `另一个程序正在使用此文件，进程无法访问`

**解决**: 
- 确保之前的测试已完全结束
- 如果使用SQLite，测试会自动使用临时数据库，每个测试使用唯一文件名

### 3. 认证测试失败

**问题**: 返回401未授权

**解决**: 
- 确保使用`authenticated_client` fixture而不是`client`
- 检查测试用户是否正确创建

### 4. MySQL连接失败

**问题**: 无法连接到MySQL

**解决**: 
- 检查MySQL服务是否运行
- 验证`tests/conftest.py`中的MySQL配置
- 确保测试数据库已创建（或确保用户有创建数据库权限）

## 📝 添加新测试

### 测试命名规范

- 测试文件: `test_*.py`
- 测试类: `Test*`
- 测试方法: `test_*`

### 示例

```python
import pytest

@pytest.mark.api
class TestNewAPI:
    """测试新API功能"""
    
    def test_new_endpoint(self, client):
        """测试新的API端点"""
        response = client.get('/api/new-endpoint')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        assert 'expected_field' in data
```

### 使用标记

```python
@pytest.mark.slow
def test_time_consuming_operation():
    """这是一个耗时测试"""
    pass
```

## 🔄 CI/CD集成

### GitHub Actions示例

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    services:
      mysql:
        image: mysql:8.0
        env:
          MYSQL_ROOT_PASSWORD: testpassword
          MYSQL_DATABASE: searchengine_test
        ports:
          - 3306:3306
    
    steps:
      - uses: actions/checkout@v2
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.8'
      
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pymysql
      
      - name: Run tests
        env:
          DB_TYPE: mysql
          MYSQL_HOST: localhost
          MYSQL_PORT: 3306
          MYSQL_USER: root
          MYSQL_PASSWORD: testpassword
          MYSQL_DATABASE: searchengine_test
        run: |
          pytest tests/ -v --cov=backend --cov-report=xml
      
      - name: Upload coverage
        uses: codecov/codecov-action@v2
```

## 📚 相关文档

- [测试详细说明](tests/README.md)
- [故障排除指南](tests/TROUBLESHOOTING.md)
- [MySQL测试配置](tests/README_MySQL.md)
- [项目README](../README.md)
- [部署文档](../DEPLOYMENT.md)

## ✅ 测试检查清单

在提交代码前，确保：

- [ ] 所有测试通过 (`pytest tests/ -v`)
- [ ] 新功能有对应的测试
- [ ] 测试覆盖率达到要求
- [ ] 测试文档已更新
- [ ] 没有破坏性变更（如有，测试已更新）

---

**最后更新**: 2024-12-12
**测试框架**: pytest 9.0+
**Python版本**: 3.8+

