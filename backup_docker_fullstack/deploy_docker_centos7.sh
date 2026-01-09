#!/bin/bash
# ============================================================================
# CentOS7 Docker 快速部署脚本
# 用于直接复制文件到服务器后的 Docker 快速部署
# ============================================================================

set -e

echo "=========================================="
echo "SearchEngine CentOS7 Docker 快速部署脚本"
echo "=========================================="

# 检查是否为 root 用户
if [ "$EUID" -ne 0 ]; then 
    echo "请使用 root 用户运行此脚本"
    exit 1
fi

# 项目目录（根据实际情况修改）
PROJECT_DIR="/opt/SearchEngine"
cd "$PROJECT_DIR" || exit 1

echo "1. 检查 Docker 环境..."
if ! command -v docker &> /dev/null; then
    echo "安装 Docker..."
    # 安装 Docker
    yum install -y yum-utils
    yum-config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo
    yum install -y docker-ce docker-ce-cli containerd.io
    systemctl start docker
    systemctl enable docker
    echo "Docker 安装完成"
else
    echo "Docker 已安装: $(docker --version)"
    # 确保 Docker 服务运行
    systemctl start docker 2>/dev/null || true
fi

echo "2. 检查 Docker Compose..."
if ! command -v docker-compose &> /dev/null; then
    echo "安装 Docker Compose..."
    # 下载 Docker Compose
    curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" \
        -o /usr/local/bin/docker-compose
    chmod +x /usr/local/bin/docker-compose
    # 创建软链接（如果不存在）
    ln -sf /usr/local/bin/docker-compose /usr/bin/docker-compose 2>/dev/null || true
    echo "Docker Compose 安装完成: $(docker-compose --version)"
else
    echo "Docker Compose 已安装: $(docker-compose --version)"
fi

echo "3. 创建必要的目录..."
mkdir -p data logs outputs docker/mysql/conf.d

echo "4. 检查环境变量配置..."
if [ ! -f ".env" ]; then
    echo "创建 .env 文件..."
    cat > .env << 'EOF'
# MySQL 数据库配置
MYSQL_ROOT_PASSWORD=your-root-password-请修改
MYSQL_DATABASE=searchengine
MYSQL_USER=searchengine
MYSQL_PASSWORD=searchengine-password-请修改

# 应用配置（必需）
RUN_PASSWORD=your-secret-password-请修改
RUN_TOKEN=your-secret-token-请修改

# 应用配置（可选）
LOG_LEVEL=INFO
FLASK_DEBUG=0
FLASK_PORT=5000
MYSQL_PORT=3306
EOF
    echo "⚠️  请编辑 .env 文件，设置以下必需配置："
    echo "   - MYSQL_ROOT_PASSWORD"
    echo "   - MYSQL_PASSWORD"
    echo "   - RUN_PASSWORD"
    echo "   - RUN_TOKEN"
    echo ""
    read -p "是否现在编辑 .env 文件？(y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        ${EDITOR:-vi} .env
    fi
else
    echo ".env 文件已存在，跳过创建"
fi

echo "5. 检查 MySQL 配置文件..."
if [ ! -f "docker/mysql/conf.d/custom.cnf" ]; then
    echo "创建 MySQL 配置文件..."
    mkdir -p docker/mysql/conf.d
    cat > docker/mysql/conf.d/custom.cnf << 'EOF'
[mysqld]
character-set-server=utf8mb4
collation-server=utf8mb4_unicode_ci
default-authentication-plugin=mysql_native_password
max_connections=200
innodb_buffer_pool_size=256M
EOF
fi

echo "6. 配置防火墙..."
if command -v firewall-cmd &> /dev/null; then
    firewall-cmd --permanent --add-port=5000/tcp 2>/dev/null || true
    firewall-cmd --permanent --add-port=3306/tcp 2>/dev/null || true
    firewall-cmd --reload 2>/dev/null || true
    echo "防火墙已配置（开放 5000 和 3306 端口）"
else
    echo "未检测到 firewall-cmd，跳过防火墙配置"
fi

echo "7. 停止旧容器（如果存在）..."
docker-compose down 2>/dev/null || true

echo "8. 构建并启动服务..."
echo "这可能需要几分钟时间，请耐心等待..."
docker-compose up -d --build

echo "9. 等待服务启动..."
sleep 10

echo "10. 检查服务状态..."
docker-compose ps

echo "11. 查看应用日志（最近 50 行）..."
docker-compose logs --tail=50 app

echo "=========================================="
echo "部署完成！"
echo "=========================================="
echo ""
echo "服务信息："
echo "  应用地址: http://$(hostname -I | awk '{print $1}'):5000"
echo "  健康检查: http://$(hostname -I | awk '{print $1}'):5000/health"
echo ""
echo "常用命令："
echo "  查看服务状态: docker-compose ps"
echo "  查看应用日志: docker-compose logs -f app"
echo "  查看所有日志: docker-compose logs -f"
echo "  停止服务: docker-compose stop"
echo "  启动服务: docker-compose start"
echo "  重启服务: docker-compose restart"
echo "  停止并删除: docker-compose down"
echo ""
echo "数据备份："
echo "  备份 MySQL: docker-compose exec mysql mysqldump -u root -p searchengine > backup.sql"
echo "  备份数据目录: tar -czf data_backup.tar.gz data/"
echo ""

