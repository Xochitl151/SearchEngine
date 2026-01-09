# MySQL 测试配置指南

## 快速配置

### Windows PowerShell

```powershell
# 设置MySQL连接信息
$env:DB_TYPE="mysql"
$env:MYSQL_HOST="localhost"
$env:MYSQL_PORT="3306"
$env:MYSQL_USER="root"
$env:MYSQL_PASSWORD="your-password"
$env:MYSQL_DATABASE="searchengine_test"

# 运行测试
pytest tests/ -v
```

### Linux/CentOS7

```bash
export DB_TYPE=mysql
export MYSQL_HOST=localhost
export MYSQL_PORT=3306
export MYSQL_USER=root
export MYSQL_PASSWORD=your-password
export MYSQL_DATABASE=searchengine_test

pytest tests/ -v
```

## 注意事项

1. **测试数据库**：建议使用独立的测试数据库（如 `searchengine_test`），不要使用生产数据库
2. **数据库权限**：测试用户需要有创建表、插入、删除等权限
3. **数据清理**：测试会自动清理测试数据，但建议使用独立的测试数据库

## 切换回SQLite测试

不设置MySQL环境变量，或者设置：
```powershell
$env:DB_TYPE="sqlite"
```

