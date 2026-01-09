#!/bin/bash
# ============================================================================
# CentOS7 Docker 快速更新脚本
# 用于更新代码后快速重启服务
# ============================================================================

set -e

echo "=========================================="
echo "SearchEngine Docker 快速更新脚本"
echo "=========================================="

# 项目目录
PROJECT_DIR="/opt/SearchEngine"
cd "$PROJECT_DIR" || exit 1

# 加载环境变量（如果存在 .env 文件）
if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

# 检查 Docker Compose
if ! command -v docker-compose &> /dev/null; then
    echo "错误: 未找到 docker-compose"
    exit 1
fi

echo "1. 备份数据（可选）..."
read -p "是否备份 MySQL 数据？(y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    BACKUP_FILE="backup_$(date +%Y%m%d_%H%M%S).sql"
    # 使用环境变量中的密码，如果没有则使用默认值
    MYSQL_PWD="${MYSQL_ROOT_PASSWORD:-your-root-password}"
    docker-compose exec -T mysql mysqldump -u root -p"$MYSQL_PWD" searchengine > "$BACKUP_FILE" 2>/dev/null || {
        echo "⚠️  备份失败，继续更新..."
    }
    if [ -f "$BACKUP_FILE" ] && [ -s "$BACKUP_FILE" ]; then
        echo "✓ 备份完成: $BACKUP_FILE"
    fi
fi

echo "2. 停止旧容器..."
docker-compose down

echo "3. 重新构建并启动（这可能需要几分钟）..."
docker-compose up -d --build

echo "4. 等待服务启动..."
sleep 10

echo "5. 检查服务状态..."
docker-compose ps

echo "6. 查看应用日志..."
docker-compose logs --tail=30 app

echo ""
echo "=========================================="
echo "更新完成！"
echo "=========================================="
echo ""
echo "如果服务异常，请查看日志："
echo "  docker-compose logs -f app"
echo ""

