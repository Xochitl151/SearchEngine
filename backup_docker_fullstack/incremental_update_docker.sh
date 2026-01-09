#!/bin/bash
# ============================================================================
# CentOS7 Docker 增量更新脚本
# 用于逐个文件复制覆盖后的智能更新
# 自动检测依赖变化并重新构建 Docker 镜像
# ============================================================================

set -e

echo "=========================================="
echo "SearchEngine Docker 增量更新脚本"
echo "=========================================="

# 项目目录
PROJECT_DIR="/opt/SearchEngine"
cd "$PROJECT_DIR" || exit 1

# 检查 Docker Compose
if ! command -v docker-compose &> /dev/null; then
    echo "错误: 未找到 docker-compose"
    exit 1
fi

# 检查是否需要重新构建
NEED_REBUILD=false

echo "1. 检查文件变化..."

# 检查 requirements.txt 是否变化
if [ -f "requirements.txt" ]; then
    if [ -f ".requirements.txt.backup" ]; then
        if ! diff -q requirements.txt .requirements.txt.backup > /dev/null 2>&1; then
            echo "  ✓ 检测到 requirements.txt 变化，需要重新构建"
            NEED_REBUILD=true
        fi
    else
        echo "  ✓ 首次检测，需要构建"
        NEED_REBUILD=true
    fi
    # 备份当前 requirements.txt
    cp requirements.txt .requirements.txt.backup
fi

# 检查 Dockerfile 是否变化
if [ -f "Dockerfile" ]; then
    if [ -f ".Dockerfile.backup" ]; then
        if ! diff -q Dockerfile .Dockerfile.backup > /dev/null 2>&1; then
            echo "  ✓ 检测到 Dockerfile 变化，需要重新构建"
            NEED_REBUILD=true
        fi
    else
        NEED_REBUILD=true
    fi
    # 备份当前 Dockerfile
    cp Dockerfile .Dockerfile.backup
fi

# 检查 docker-compose.yml 是否变化
if [ -f "docker-compose.yml" ]; then
    if [ -f ".docker-compose.yml.backup" ]; then
        if ! diff -q docker-compose.yml .docker-compose.yml.backup > /dev/null 2>&1; then
            echo "  ✓ 检测到 docker-compose.yml 变化，需要重新构建"
            NEED_REBUILD=true
        fi
    else
        NEED_REBUILD=true
    fi
    # 备份当前 docker-compose.yml
    cp docker-compose.yml .docker-compose.yml.backup
fi

# 检查 backend/ 目录是否有 Python 文件变化
if [ -d "backend" ]; then
    if [ -f ".last_update" ]; then
        PYTHON_FILES_CHANGED=$(find backend -name "*.py" -newer .last_update 2>/dev/null | wc -l)
        if [ "$PYTHON_FILES_CHANGED" -gt 0 ] 2>/dev/null; then
            echo "  ✓ 检测到 Python 代码文件变化（$PYTHON_FILES_CHANGED 个文件）"
            # 如果代码变化，也需要重新构建（确保新代码在镜像中）
            NEED_REBUILD=true
        fi
    else
        # 首次运行，标记需要构建
        echo "  ✓ 首次运行，需要构建"
        NEED_REBUILD=true
    fi
fi

# 检查是否有新的依赖包需要安装（仅在容器运行时检查）
if [ -f "requirements.txt" ] && [ "$NEED_REBUILD" = false ]; then
    # 检查容器是否在运行
    if docker-compose ps app | grep -q "Up" 2>/dev/null; then
        echo "  - 检查容器内已安装的依赖包..."
        INSTALLED_PACKAGES=$(docker-compose exec -T app pip list 2>/dev/null | grep -v "^Package" | awk '{print $1}' | sort || echo "")
        if [ -n "$INSTALLED_PACKAGES" ]; then
            # 检查 requirements.txt 中的新包
            while IFS= read -r line; do
                # 跳过注释和空行
                [[ "$line" =~ ^[[:space:]]*# ]] && continue
                [[ -z "$line" ]] && continue
                
                PACKAGE_NAME=$(echo "$line" | cut -d'=' -f1 | cut -d'[' -f1 | cut -d';' -f1 | tr -d ' ' | tr -d '>' | tr -d '<')
                if [ -n "$PACKAGE_NAME" ]; then
                    if ! echo "$INSTALLED_PACKAGES" | grep -q "^${PACKAGE_NAME}$"; then
                        echo "  ✓ 检测到新依赖包: $PACKAGE_NAME，需要重新构建"
                        NEED_REBUILD=true
                        break
                    fi
                fi
            done < requirements.txt
        fi
    else
        echo "  - 容器未运行，跳过依赖包检查"
    fi
fi

echo ""
echo "2. 备份数据（可选）..."
read -p "是否备份 MySQL 数据？(y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    BACKUP_FILE="backup_$(date +%Y%m%d_%H%M%S).sql"
    # 从 .env 读取 MySQL root 密码
    if [ -f ".env" ]; then
        source .env
    fi
    docker-compose exec -T mysql mysqldump -u root -p${MYSQL_ROOT_PASSWORD:-your-root-password} searchengine > "$BACKUP_FILE" 2>/dev/null || {
        echo "⚠️  备份失败，继续更新..."
    }
    if [ -f "$BACKUP_FILE" ] && [ -s "$BACKUP_FILE" ]; then
        echo "✓ 备份完成: $BACKUP_FILE"
    fi
fi

echo ""
echo "3. 停止旧容器..."
docker-compose down

if [ "$NEED_REBUILD" = true ]; then
    echo ""
    echo "4. 检测到依赖或配置变化，重新构建 Docker 镜像..."
    echo "   这可能需要几分钟时间，请耐心等待..."
    docker-compose build --no-cache
else
    echo ""
    echo "4. 未检测到依赖变化，跳过镜像重建..."
fi

echo ""
echo "5. 启动服务..."
docker-compose up -d

echo ""
echo "6. 等待服务启动..."
sleep 10

echo ""
echo "7. 检查服务状态..."
docker-compose ps

echo ""
echo "8. 查看应用日志（最近 30 行）..."
docker-compose logs --tail=30 app

# 更新最后修改时间标记
touch .last_update

echo ""
echo "=========================================="
echo "更新完成！"
echo "=========================================="
echo ""
if [ "$NEED_REBUILD" = true ]; then
    echo "✓ 已重新构建 Docker 镜像（包含新的依赖）"
else
    echo "✓ 使用现有镜像（仅重启容器）"
fi
echo ""
echo "如果服务异常，请查看日志："
echo "  docker-compose logs -f app"
echo ""

