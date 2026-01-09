# Docker 部署指南

## 快速开始

### 1. 使用 Docker Compose（推荐）

```bash
# 创建环境变量文件
cp .env.example .env
# 编辑 .env 文件，设置密码等配置

# 启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

### 2. 仅运行 MySQL

```bash
# 只启动 MySQL 容器
docker-compose up -d mysql

# 查看 MySQL 日志
docker-compose logs -f mysql

# 连接 MySQL
docker exec -it searchengine-mysql mysql -u root -p
```

### 3. 手动运行 MySQL 容器

```bash
docker run -d \
  --name searchengine-mysql \
  -e MYSQL_ROOT_PASSWORD=your-root-password \
  -e MYSQL_DATABASE=searchengine \
  -e MYSQL_USER=searchengine \
  -e MYSQL_PASSWORD=searchengine-password \
  -p 3306:3306 \
  -v mysql_data:/var/lib/mysql \
  mysql:8.0 \
  --character-set-server=utf8mb4 \
  --collation-server=utf8mb4_unicode_ci
```

## 环境变量说明

### MySQL 相关

- `MYSQL_ROOT_PASSWORD`: MySQL root 用户密码（必需）
- `MYSQL_DATABASE`: 数据库名称（默认：searchengine）
- `MYSQL_USER`: 应用数据库用户（默认：searchengine）
- `MYSQL_PASSWORD`: 应用数据库用户密码（必需）
- `MYSQL_PORT`: MySQL 端口（默认：3306）

### 应用相关

- `RUN_PASSWORD`: 任务执行接口密码（必需）
- `RUN_TOKEN`: 任务执行接口 Token（必需）
- `LOG_LEVEL`: 日志级别（默认：INFO）
- `FLASK_DEBUG`: 调试模式（默认：0）
- `FLASK_PORT`: 应用端口（默认：5000）

## 数据持久化

### MySQL 数据

MySQL 数据存储在 Docker volume `mysql_data` 中，即使删除容器数据也不会丢失。

**查看 volume**：
```bash
docker volume ls
docker volume inspect searchengine_mysql_data
```

**备份数据**：
```bash
docker exec searchengine-mysql mysqldump -u root -p searchengine > backup_$(date +%Y%m%d).sql
```

**恢复数据**：
```bash
docker exec -i searchengine-mysql mysql -u root -p searchengine < backup_20231202.sql
```

### 应用数据

应用数据存储在 `./data` 目录，包括：
- `sms.json`: 数据文件
- `sms.db`: SQLite 数据库（如果使用 SQLite）

## 常见问题

### 1. MySQL 连接失败

检查容器是否运行：
```bash
docker ps | grep mysql
```

检查 MySQL 日志：
```bash
docker-compose logs mysql
```

### 2. 端口冲突

如果 3306 端口被占用，修改 `docker-compose.yml`：
```yaml
ports:
  - "3307:3306"  # 使用 3307 端口
```

然后更新环境变量：
```bash
export MYSQL_PORT=3307
```

### 3. 数据丢失

确保使用 volume 持久化数据：
```yaml
volumes:
  - mysql_data:/var/lib/mysql
```

不要使用 `docker-compose down -v`，这会删除所有数据。

### 4. 性能优化

根据服务器配置调整 MySQL 配置（`docker/mysql/conf.d/custom.cnf`）：
```ini
[mysqld]
innodb_buffer_pool_size=1G  # 根据内存调整
max_connections=200
```

## 生产环境建议

1. **使用强密码**：设置复杂的 `MYSQL_ROOT_PASSWORD` 和 `MYSQL_PASSWORD`
2. **限制网络访问**：使用防火墙限制 MySQL 端口访问
3. **定期备份**：设置定时任务备份数据库
4. **监控日志**：定期检查容器日志
5. **资源限制**：为容器设置 CPU 和内存限制

```yaml
services:
  mysql:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 1G
```

