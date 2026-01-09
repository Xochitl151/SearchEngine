#!/bin/bash
# 检查 Docker 卷中的依赖是否正确安装
# 用于排查为什么依赖检测失败

set -euo pipefail

PROJECT_HOME="${PROJECT_HOME:-$(cd "$(dirname "$0")" && pwd)}"
PYTHON_PACKAGES_VOLUME="searchengine-python-packages"
PLAYWRIGHT_BROWSERS_VOLUME="searchengine-playwright-browsers"
IMAGE_NAME="mcr.microsoft.com/playwright/python:v1.43.0-jammy"

echo "=========================================="
echo "检查依赖安装状态"
echo "=========================================="
echo ""

# 检查 Docker 卷是否存在
echo "[1] 检查 Docker 卷..."
if docker volume inspect "$PYTHON_PACKAGES_VOLUME" >/dev/null 2>&1; then
    echo "  ✓ Python 包卷存在: $PYTHON_PACKAGES_VOLUME"
    VOLUME_SIZE=$(docker volume inspect "$PYTHON_PACKAGES_VOLUME" --format '{{.Mountpoint}}' | xargs du -sh 2>/dev/null | awk '{print $1}' || echo "未知")
    echo "    大小: $VOLUME_SIZE"
else
    echo "  ✗ Python 包卷不存在: $PYTHON_PACKAGES_VOLUME"
fi

if docker volume inspect "$PLAYWRIGHT_BROWSERS_VOLUME" >/dev/null 2>&1; then
    echo "  ✓ 浏览器卷存在: $PLAYWRIGHT_BROWSERS_VOLUME"
    VOLUME_SIZE=$(docker volume inspect "$PLAYWRIGHT_BROWSERS_VOLUME" --format '{{.Mountpoint}}' | xargs du -sh 2>/dev/null | awk '{print $1}' || echo "未知")
    echo "    大小: $VOLUME_SIZE"
else
    echo "  ✗ 浏览器卷不存在: $PLAYWRIGHT_BROWSERS_VOLUME"
fi

echo ""
echo "[2] 检查容器内的依赖状态..."
docker run --rm \
  -v "$PYTHON_PACKAGES_VOLUME":/root/.local \
  -v "$PLAYWRIGHT_BROWSERS_VOLUME":/ms-playwright \
  -e PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
  "$IMAGE_NAME" \
  bash -c "
    export PIP_USER=true
    export PATH=\"/root/.local/bin:\$PATH\"
    
    echo '  检查标记文件...'
    if [ -f /root/.local/.deps_installed ]; then
      echo '    ✓ 标记文件存在: /root/.local/.deps_installed'
    else
      echo '    ✗ 标记文件不存在'
    fi
    
    echo '  检查浏览器...'
    BROWSER=\$(find /ms-playwright -name 'chromium-*' -type d 2>/dev/null | head -1)
    if [ -n \"\$BROWSER\" ]; then
      echo \"    ✓ 浏览器存在: \$BROWSER\"
    else
      echo '    ✗ 浏览器不存在'
    fi
    
    echo '  检查 Python 包...'
    if python -c 'import flask, requests, playwright, bs4, ddddocr' 2>/dev/null; then
      echo '    ✓ 所有关键 Python 包可导入'
      python -c 'import flask; print(f\"      Flask: {flask.__version__}\")' 2>/dev/null || true
      python -c 'import requests; print(f\"      Requests: {requests.__version__}\")' 2>/dev/null || true
      python -c 'import playwright; print(f\"      Playwright: {playwright.__version__}\")' 2>/dev/null || true
    else
      echo '    ✗ Python 包缺失或无法导入'
      echo '    尝试单独检查...'
      for pkg in flask requests playwright bs4 ddddocr; do
        if python -c \"import \$pkg\" 2>/dev/null; then
          echo \"      ✓ \$pkg 可用\"
        else
          echo \"      ✗ \$pkg 不可用\"
        fi
      done
    fi
    
    echo '  检查 pip 包安装位置...'
    if [ -d /root/.local/lib/python3.10/site-packages ]; then
      PKG_COUNT=\$(ls /root/.local/lib/python3.10/site-packages | wc -l)
      echo \"    已安装包数量: \$PKG_COUNT\"
    else
      echo '    ✗ Python 包目录不存在'
    fi
  "

echo ""
echo "=========================================="
echo "检查完成"
echo "=========================================="
echo ""
echo "如果依赖未正确安装，可以手动运行安装："
echo "  /bin/bash $PROJECT_HOME/run.sh"
echo ""

