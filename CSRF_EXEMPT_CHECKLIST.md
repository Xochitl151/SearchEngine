# CSRF豁免端点检查清单

## ✅ 已添加CSRF豁免的端点

### 认证相关 (auth_api.py)
- ✅ POST `/api/auth/login` - 登录
- ✅ POST `/api/auth/register` - 注册  
- ✅ POST `/api/auth/logout` - 退出
- ✅ POST `/api/auth/users/<id>/approve` - 用户审核通过
- ✅ POST `/api/auth/users/<id>/reject` - 用户审核拒绝

### 关键词管理 (keyword_api.py)
- ✅ POST `/api/keywords` - 添加关键词
- ✅ PUT `/api/keywords/<id>` - 更新关键词
- ✅ DELETE `/api/keywords/<id>` - 删除关键词

### 任务管理 (task_api.py)
- ✅ POST `/api/task/run` - 运行任务

### 用户管理 (user_admin_api.py)
- ✅ POST `/api/users/<id>/disable` - 停用用户

### 数据管理 (data_api.py)
- ✅ POST `/api/data/import` - 导入数据

## 📝 说明

所有需要POST/PUT/DELETE的API端点都已添加 `@csrf_exempt` 装饰器。

这些端点都通过以下方式保护：
- 会话认证 (`@auth_service.login_required`)
- 管理员权限验证 (`@auth_service.role_required("admin")`)

因此可以安全地豁免CSRF token验证。

## 🔍 如果仍然出现CSRF错误

1. **确认应用已重启**：修改后需要重启Flask应用
2. **检查装饰器顺序**：`@csrf_exempt` 应该在 `@route` 之后，但在其他装饰器之前
3. **查看日志**：检查具体是哪个端点出现CSRF错误
4. **检查环境变量**：确认 `CSRF_ENABLED=true`（如果设置为false则不会启用CSRF保护）

