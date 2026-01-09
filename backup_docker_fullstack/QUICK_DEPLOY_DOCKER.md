# CentOS7 Docker 快速部署 - 快速参考

## 🚀 三步快速部署

### 1. 上传文件到服务器

```powershell
# Windows PowerShell - 打包并上传
tar -czf SearchEngine.tar.gz `
    --exclude='venv' --exclude='__pycache__' --exclude='.git' `
    --exclude='data/*.db*' --exclude='logs/*.log' --exclude='outputs/*' `
    --exclude='.env' `
    backend/ static/ templates/ migrations/ scripts/ docker/ `
    requirements.txt Dockerfile docker-compose.yml `
    deploy_docker_centos7.sh update_docker_centos7.sh

scp SearchEngine.tar.gz root@服务器IP:/opt/
```

### 2. 在服务器上解压并运行脚本

```bash
# SSH 登录服务器
ssh root@服务器IP

# 解压
cd /opt
tar -xzf SearchEngine.tar.gz
cd SearchEngine

# 运行部署脚本
chmod +x deploy_docker_centos7.sh
./deploy_docker_centos7.sh
```

### 3. 编辑 .env 文件并重启

```bash
# 编辑配置文件
vi .env
# 修改：MYSQL_ROOT_PASSWORD, MYSQL_PASSWORD, RUN_PASSWORD, RUN_TOKEN

# 重启服务
docker-compose down
docker-compose up -d
```

## 🔄 更新代码

```bash
cd /opt/SearchEngine

# 上传新文件后，运行更新脚本
./update_docker_centos7.sh

# 或手动更新
docker-compose down
# 上传新文件
docker-compose up -d --build
```

## 📋 常用命令

```bash
# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f app

# 停止服务
docker-compose stop

# 启动服务
docker-compose start

# 重启服务
docker-compose restart

# 完全停止并删除
docker-compose down
```

## 🔍 故障排查

```bash
# 查看应用日志
docker-compose logs app

# 查看 MySQL 日志
docker-compose logs mysql

# 进入应用容器
docker-compose exec app bash

# 检查健康状态
curl http://localhost:5000/health
```

## 📝 需要复制的文件

**必需：**
- `backend/` - 后端代码
- `static/` - 静态资源
- `templates/` - HTML 模板
- `docker/` - Docker 配置
- `requirements.txt` - Python 依赖
- `Dockerfile` - Docker 构建文件
- `docker-compose.yml` - Docker Compose 配置
- `deploy_docker_centos7.sh` - 部署脚本
- `update_docker_centos7.sh` - 更新脚本

**不需要：**
- `venv/`, `__pycache__/`, `.git/`
- `data/*.db*`, `logs/*.log`, `outputs/*`
- `.env` (在服务器上创建)

---

详细文档请参考：`deploy_centos7_guide.md`

