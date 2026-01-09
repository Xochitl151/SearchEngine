# 测试故障排除指南

## 常见问题

### 1. 数据库文件被锁定错误

**错误信息：**
```
另一个程序正在使用此文件，进程无法访问。: 'C:\\Users\\...\\test_sms.db'
```

**原因：**
在Windows系统上，SQLite使用文件锁机制。如果数据库连接没有正确关闭，文件会被锁定，导致后续测试无法访问。

**解决方案：**
已在 `conftest.py` 中修复：
1. 每个测试使用唯一的数据库文件名（避免并发冲突）
2. 测试后自动关闭数据库连接
3. 使用 `DatabaseContext` 确保连接正确管理
4. 删除文件前等待一小段时间确保连接关闭

**如果仍然出现：**
- 检查是否有其他进程正在访问数据库文件
- 确保测试在单线程模式下运行（pytest默认）
- 如果是并发测试，确保每个测试使用独立的数据库文件

### 2. 导入错误

**错误信息：**
```
ImportError: cannot import name 'xxx' from 'backend.xxx'
```

**解决方案：**
- 确保在项目根目录运行测试
- 检查 Python 路径配置
- 确保所有依赖已安装：`pip install -r requirements.txt`

### 3. 认证失败

**错误信息：**
```
401 Unauthorized
```

**解决方案：**
- 检查测试环境变量是否正确设置
- 使用 `authenticated_client` fixture 而不是 `client`
- 确保测试用户已正确注册/登录

### 4. 测试超时

**错误信息：**
```
pytest timeout
```

**解决方案：**
- 检查网络连接（某些测试可能需要网络）
- 使用 `-m "not slow"` 跳过慢速测试
- 增加超时时间：`pytest --timeout=300`

### 5. 测试数据库权限错误

**错误信息：**
```
PermissionError: [Errno 13] Permission denied
```

**解决方案：**
- 确保测试目录有写入权限
- 检查临时目录是否可访问
- 在Windows上，确保文件未被其他程序占用

## 最佳实践

1. **运行测试前：**
   - 确保没有其他进程占用数据库文件
   - 清理旧的测试数据库文件
   - 确保所有依赖已安装

2. **如果测试失败：**
   - 查看完整的错误堆栈
   - 检查测试日志
   - 尝试单独运行失败的测试

3. **调试测试：**
   ```bash
   # 运行单个测试并显示详细输出
   pytest tests/test_security.py::TestSecurityHeaders::test_x_frame_options_header -v -s
   
   # 使用pdb调试
   pytest tests/test_security.py::TestSecurityHeaders::test_x_frame_options_header --pdb
   ```

## 报告问题

如果遇到其他问题，请提供：
1. 错误信息
2. 测试命令
3. Python版本
4. 操作系统版本
5. 相关日志

