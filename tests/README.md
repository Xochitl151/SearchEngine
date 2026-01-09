# 测试文档

本目录包含 SearchEngine 项目的完整测试套件。

## 测试结构

- `test_spiders.py` - 爬虫功能测试
- `test_pages.py` - 页面功能测试（首页、搜索页、登录页）
- `test_security.py` - 安全功能测试（CSRF、安全头、认证、输入验证、SQL注入防护）
- `test_api.py` - API功能测试（搜索、任务管理、认证等）
- `test_integration.py` - 集成测试（端到端工作流）
- `conftest.py` - pytest配置和共享fixtures

## 运行测试

### 运行所有测试

**Windows (PowerShell):**
```powershell
.\run_tests.ps1
```

**Linux/macOS:**
```bash
chmod +x run_tests.sh
./run_tests.sh
```

**或直接使用pytest:**
```bash
pytest tests/ -v
```

### 运行特定测试

```bash
# 只运行爬虫测试
pytest tests/test_spiders.py -v -m spider

# 只运行安全测试
pytest tests/test_security.py -v -m security

# 只运行页面测试
pytest tests/test_pages.py -v -m page

# 只运行API测试
pytest tests/test_api.py -v -m api

# 只运行集成测试
pytest tests/test_integration.py -v -m integration
```

### 查看测试覆盖率

```bash
pytest tests/ --cov=backend --cov-report=term-missing --cov-report=html
```

覆盖率报告将生成在 `htmlcov/index.html`。

## 测试标记

使用pytest标记来分类测试：

- `@pytest.mark.spider` - 爬虫功能测试
- `@pytest.mark.page` - 页面功能测试
- `@pytest.mark.security` - 安全功能测试
- `@pytest.mark.api` - API功能测试
- `@pytest.mark.integration` - 集成测试
- `@pytest.mark.slow` - 运行较慢的测试
- `@pytest.mark.unit` - 单元测试

## 测试环境

测试会自动配置以下环境变量：

- `FLASK_DEBUG=1` - 启用调试模式
- `CSRF_ENABLED=false` - 测试时禁用CSRF
- `RUN_TOKEN=test-token-12345` - 测试Token
- `RUN_PASSWORD=test-password-12345` - 测试密码
- `DB_TYPE=sqlite` - 使用SQLite测试数据库
- `LOG_LEVEL=DEBUG` - 调试日志级别

测试使用临时SQLite数据库，不会影响开发或生产数据库。

## Fixtures

### client
Flask测试客户端，用于发送HTTP请求。

### authenticated_client
已认证的Flask测试客户端，自动注册和登录测试用户。

### app_with_test_db
使用测试数据库的Flask应用实例。

### sample_sms_data
示例SMS数据，用于测试数据操作。

### populate_test_db
向测试数据库填充示例数据的fixture。

## 测试覆盖的功能

### 爬虫功能
- ✅ 爬虫模块导入
- ✅ 爬虫数据格式验证
- ✅ 数据处理和清洗
- ✅ 数据去重

### 页面功能
- ✅ 首页路由和渲染
- ✅ 搜索页路由和渲染
- ✅ 登录页路由和渲染
- ✅ 静态文件访问

### 安全功能
- ✅ 安全响应头（X-Frame-Options、CSP等）
- ✅ CSRF保护
- ✅ 认证和授权
- ✅ 输入验证（关键词、日期、来源等）
- ✅ SQL注入防护
- ✅ 参数验证（分页、排序等）
- ✅ 会话安全

### API功能
- ✅ 健康检查API
- ✅ 搜索API（关键词搜索、分页、筛选）
- ✅ SMS数据API
- ✅ 认证API（注册、登录、登出）
- ✅ 任务管理API
- ✅ 查询统计API

### 集成测试
- ✅ 端到端工作流（注册-登录-搜索）
- ✅ 数据流（插入和检索）
- ✅ 安全功能集成

## 注意事项

1. **测试数据库**: 测试使用临时SQLite数据库，每个测试后会自动清理。

2. **认证**: 某些测试需要认证，使用 `authenticated_client` fixture可以自动处理。

3. **网络请求**: 爬虫测试不会实际发送网络请求，只测试代码结构和数据格式。

4. **环境变量**: 测试会自动设置必要的环境变量，不需要手动配置。

5. **依赖**: 确保已安装所有测试依赖：
   ```bash
   pip install -r requirements.txt
   ```

## 故障排除

### 测试失败：无法导入模块
确保在项目根目录运行测试，并且 `backend` 目录在Python路径中。

### 测试失败：数据库错误
检查是否有文件权限问题，测试需要创建临时文件。

### 测试失败：认证错误
确保测试环境变量正确设置，特别是 `RUN_TOKEN` 和 `RUN_PASSWORD`。

## 贡献

添加新测试时，请遵循以下规范：

1. 使用描述性的测试函数名称
2. 添加适当的pytest标记
3. 使用fixtures而不是硬编码数据
4. 保持测试独立（不依赖其他测试的执行顺序）
5. 添加适当的文档字符串

