# 直接复制文件到 CentOS7 + Docker 部署指南

本指南适用于：**在 Windows 上开发，直接复制文件到 CentOS7 服务器，使用 Docker 运行**的场景。

## 📦 第一步：在 Windows 上打包文件

### 需要复制的文件清单

**必需文件：**
```
SearchEngine/
├── backend/                    # 后端代码（全部目录）
├── static/                     # 静态资源（全部目录）
├── templates/                  # HTML 模板（全部目录）
├── migrations/                 # 数据库迁移脚本（全部目录）
├── scripts/                    # 脚本文件（全部目录）
├── docker/                     # Docker 配置（全部目录）
│   └── mysql/
│       └── conf.d/
├── requirements.txt            # Python 依赖
├── Dockerfile                  # Docker 构建文件
├── docker-compose.yml          # Docker Compose 配置
├── deploy_docker_centos7.sh    # 部署脚本
└── update_docker_centos7.sh    # 更新脚本
```

**不需要复制的文件/目录：**
- `venv/` - 虚拟环境（Docker 中不需要）
- `__pycache__/` - Python 缓存
- `*.pyc` - Python 编译文件
- `.git/` - Git 仓库
- `data/*.db*` - 数据库文件（保留目录，不复制文件）
- `logs/*.log` - 日志文件（保留目录，不复制文件）
- `outputs/*` - 输出文件（保留目录，不复制文件）
- `.env` - 环境变量文件（在服务器上创建）

### 打包方法

**方法一：使用 PowerShell（推荐）**

```powershell
# 在项目根目录执行
tar -czf SearchEngine.tar.gz `
    --exclude='venv' `
    --exclude='__pycache__' `
    --exclude='*.pyc' `
    --exclude='.git' `
    --exclude='data/*.db*' `
    --exclude='logs/*.log' `
    --exclude='outputs/*' `
    --exclude='.env' `
    backend/ `
    static/ `
    templates/ `
    migrations/ `
    scripts/ `
    docker/ `
    requirements.txt `
    Dockerfile `
    docker-compose.yml `
    deploy_docker_centos7.sh `
    update_docker_centos7.sh `
    README.md `
    DEPLOYMENT.md
```

**方法二：使用 WinRAR 或 7-Zip**

1. 选中需要的文件和目录
2. 右键 → 添加到压缩文件
3. 排除：`venv/`, `__pycache__/`, `.git/`, `data/*.db*`, `logs/*.log`, `outputs/*`, `.env`

**方法三：使用 WinSCP 直接上传**

直接上传整个项目目录，然后在服务器上删除不需要的文件。

## 📤 第二步：上传到 CentOS7 服务器

### 使用 scp 上传

```powershell
# 在 Windows PowerShell 中执行
scp SearchEngine.tar.gz root@服务器IP:/opt/
```

### 使用 WinSCP 上传

1. 打开 WinSCP
2. 连接到服务器
3. 上传 `SearchEngine.tar.gz` 到 `/opt/` 目录

## 🚀 第三步：在 CentOS7 上部署

### 1. SSH 登录服务器

```bash
ssh root@服务器IP
```

### 2. 解压文件

```bash
cd /opt
tar -xzf SearchEngine.tar.gz

# 如果上传的是目录，确保目录名为 SearchEngine
# mv 上传的目录名 SearchEngine

cd SearchEngine
```

### 3. 运行部署脚本

```bash
# 给脚本执行权限
chmod +x deploy_docker_centos7.sh
chmod +x update_docker_centos7.sh

# 运行部署脚本（会自动安装 Docker 和 Docker Compose）
./deploy_docker_centos7.sh
```

脚本会自动：
- ✅ 检查并安装 Docker（如果没有）
- ✅ 检查并安装 Docker Compose（如果没有）
- ✅ 创建必要的目录（data, logs, outputs）
- ✅ 创建 `.env` 配置文件模板
- ✅ 创建 MySQL 配置文件
- ✅ 配置防火墙（开放 5000 端口）
- ✅ 构建 Docker 镜像
- ✅ **自动下载 MySQL 8.0 镜像**（首次运行）
- ✅ **自动创建并启动 MySQL 容器**
- ✅ **自动创建数据库和用户**
- ✅ 启动所有容器（应用 + MySQL）

### 4. 配置环境变量

编辑 `.env` 文件，设置必需的密码和 Token：

```bash
vi .env
```

**必须修改以下配置：**

```bash
MYSQL_ROOT_PASSWORD=你的MySQL root密码
MYSQL_PASSWORD=你的MySQL用户密码
RUN_PASSWORD=你的应用密码
RUN_TOKEN=你的应用Token
```

**重要说明：**
- ✅ **数据库自动创建**：MySQL 数据库会在首次启动时自动创建（通过 Docker）
- ✅ **无需手动安装**：不需要在 CentOS7 上单独安装 MySQL，Docker 会自动下载并运行
- ✅ **数据持久化**：数据库数据存储在 Docker volume 中，即使删除容器也不会丢失
- ✅ **自动初始化**：数据库 `searchengine` 和用户会自动创建

保存后重启服务：

```bash
docker-compose down
docker-compose up -d
```

### 5. 验证部署

```bash
# 查看服务状态
docker-compose ps

# 查看应用日志
docker-compose logs -f app

# 测试健康检查
curl http://localhost:5000/health
```

访问应用：`http://服务器IP:5000`

## 🔄 更新代码（后续更新）

### 方法一：使用更新脚本（推荐）

```bash
cd /opt/SearchEngine

# 1. 在 Windows 上重新打包文件（排除不需要的）
# 2. 上传新文件到服务器（覆盖旧文件）

# 3. 运行更新脚本
./update_docker_centos7.sh
```

### 方法二：手动更新

```bash
cd /opt/SearchEngine

# 1. 停止服务
docker-compose down

# 2. 上传新文件（覆盖旧文件）

# 3. 重新构建并启动
docker-compose up -d --build

# 4. 查看日志
docker-compose logs -f app
```

### 方法三：仅更新代码（不重新构建）

如果只是修改了少量代码或配置文件：

```bash
# 上传新文件后
docker-compose restart app
```

## 📋 常用 Docker 命令

```bash
cd /opt/SearchEngine

# 查看服务状态
docker-compose ps

# 查看应用日志
docker-compose logs -f app

# 查看所有日志
docker-compose logs -f

# 停止服务
docker-compose stop

# 启动服务
docker-compose start

# 重启服务
docker-compose restart

# 停止并删除容器（保留数据）
docker-compose down

# 停止并删除所有（包括数据卷，谨慎使用）
docker-compose down -v

# 进入应用容器
docker-compose exec app bash

# 进入 MySQL 容器
docker-compose exec mysql bash
```

## 💾 数据备份

### 备份 MySQL 数据

```bash
cd /opt/SearchEngine
docker-compose exec mysql mysqldump -u root -p searchengine > backup_$(date +%Y%m%d).sql
```

### 备份应用数据目录

```bash
cd /opt/SearchEngine
tar -czf data_backup_$(date +%Y%m%d).tar.gz data/
```

## 🐛 常见问题

### 1. Docker 安装失败

如果官方源太慢，可以使用阿里云镜像：

```bash
yum install -y yum-utils
yum-config-manager --add-repo \
    https://mirrors.aliyun.com/docker-ce/linux/centos/docker-ce.repo
yum install -y docker-ce docker-ce-cli containerd.io
systemctl start docker
systemctl enable docker
```

### 2. Docker Compose 下载失败

使用国内镜像：

```bash
curl -L "https://ghproxy.com/https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" \
    -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose
```

### 3. 容器启动失败

```bash
# 查看详细错误
docker-compose logs app

# 重新构建（不使用缓存）
docker-compose build --no-cache
docker-compose up -d
```

### 4. 端口被占用

```bash
# 检查端口占用
netstat -tlnp | grep 5000

# 修改端口（在 .env 文件中）
FLASK_PORT=5001

# 重启服务
docker-compose down
docker-compose up -d
```

### 5. 无法访问应用

```bash
# 检查防火墙
firewall-cmd --list-ports

# 开放端口
firewall-cmd --permanent --add-port=5000/tcp
firewall-cmd --reload

# 检查服务状态
docker-compose ps
docker-compose logs app
```

## ✅ 优势

使用 Docker 部署的优势：

1. **无需在宿主机安装 Python**：所有依赖都在 Docker 容器中
2. **无需手动安装 MySQL**：Docker 自动下载并运行 MySQL 容器
3. **环境隔离**：应用和数据库都在独立容器中运行
4. **易于更新**：只需替换文件并重启容器
5. **易于迁移**：可以在任何支持 Docker 的系统上运行
6. **数据持久化**：数据库数据存储在 Docker volume 中，容器删除不影响数据
7. **自动初始化**：数据库、用户、表结构自动创建

## 📝 总结

**完整流程：**

1. Windows 上打包文件 → `SearchEngine.tar.gz`
2. 上传到 CentOS7 → `/opt/`
3. 解压文件 → `/opt/SearchEngine`
4. 运行部署脚本 → `./deploy_docker_centos7.sh`
5. 编辑 `.env` 文件设置密码
6. 重启服务 → `docker-compose up -d`
7. 访问应用 → `http://服务器IP:5000`

**后续更新：**

1. Windows 上重新打包
2. 上传覆盖旧文件
3. 运行更新脚本 → `./update_docker_centos7.sh`

---

就是这么简单！不需要在 CentOS7 上安装 Python、虚拟环境等，一切都在 Docker 容器中运行。

