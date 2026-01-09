#!/bin/bash
# 在 Docker 容器中运行 Playwright 爬虫（定时任务入口）
#
# 用法：
#   ./run.sh
#
# 说明：
# - 容器镜像：mcr.microsoft.com/playwright/python:v1.43.0-jammy
# - 自动将当前项目目录挂载到 /app，并在容器内执行爬虫
# - 第一次运行会安装依赖，后续可根据需要移除 pip install 步骤
# - 【重要】为避免“爬虫更新了 sms.json 但 MySQL 没更新”，本脚本默认使用宿主机网络
#   并连接到宿主机暴露的 MySQL 端口（例如 127.0.0.1:3307）。

set -euo pipefail

PROJECT_HOME="${PROJECT_HOME:-$(cd "$(dirname "$0")" && pwd)}"
IMAGE_NAME="mcr.microsoft.com/playwright/python:v1.43.0-jammy"

echo "[INFO] 项目目录: $PROJECT_HOME"
echo "[INFO] 使用镜像: $IMAGE_NAME"
echo "[INFO] 当前用户: $(id -u 2>/dev/null || true):$(id -g 2>/dev/null || true)"
echo "[INFO] 当前工作目录: $(pwd)"

# 确保日志目录存在
mkdir -p "$PROJECT_HOME/logs"

# 按日期生成日志文件名，方便查找和管理
LOG_DATE=$(date '+%Y-%m-%d')
LOG_FILE="$PROJECT_HOME/logs/cron_docker_${LOG_DATE}.log"
echo "[$(date '+%Y-%m-%d %H:%M:%S')] 开始执行定时任务" >> "$LOG_FILE"

# 可选：加载统一环境变量文件，避免 Web/爬虫配置不一致
# 例如：/etc/searchengine.env 或 $PROJECT_HOME/.env
ENV_FILE="${ENV_FILE:-}"
if [ -z "${ENV_FILE}" ]; then
  if [ -f "/etc/searchengine.env" ]; then
    ENV_FILE="/etc/searchengine.env"
  elif [ -f "$PROJECT_HOME/.env" ]; then
    ENV_FILE="$PROJECT_HOME/.env"
  fi
fi
if [ -n "${ENV_FILE}" ] && [ -f "${ENV_FILE}" ]; then
  echo "[INFO] 加载环境变量文件: ${ENV_FILE}" >> "$LOG_FILE"
  # shellcheck disable=SC1090
  set -a
  source "${ENV_FILE}"
  set +a
fi

# 统一数据目录：确保 sms.json 写入到 <repo>/data/sms.json
export DATA_DIR="${DATA_DIR:-$PROJECT_HOME/data}"

# 统一数据库连接：默认连接宿主机映射端口（与 Web 服务一致）
export DB_TYPE="${DB_TYPE:-mysql}"
export MYSQL_HOST="${MYSQL_HOST:-127.0.0.1}"
export MYSQL_PORT="${MYSQL_PORT:-3307}"
export MYSQL_USER="${MYSQL_USER:-searchengine}"
export MYSQL_PASSWORD="${MYSQL_PASSWORD:-123456}"
export MYSQL_DATABASE="${MYSQL_DATABASE:-searchengine}"
export MYSQL_CHARSET="${MYSQL_CHARSET:-utf8mb4}"

# 将关键配置写入日志，便于排障（避免打印明文密码）
echo "[INFO] DB_TYPE=${DB_TYPE}" >> "$LOG_FILE"
echo "[INFO] DATA_DIR=${DATA_DIR}" >> "$LOG_FILE"
echo "[INFO] MYSQL=${MYSQL_HOST}:${MYSQL_PORT}/${MYSQL_DATABASE} user=${MYSQL_USER}" >> "$LOG_FILE"

# 使用 Docker 命名卷持久化 Python 包和 Playwright 浏览器
# 这样即使容器删除，依赖也会保留在卷中
PYTHON_PACKAGES_VOLUME="searchengine-python-packages"
PLAYWRIGHT_BROWSERS_VOLUME="searchengine-playwright-browsers"

# 创建命名卷（如果不存在）
docker volume create "$PYTHON_PACKAGES_VOLUME" 2>/dev/null || true
docker volume create "$PLAYWRIGHT_BROWSERS_VOLUME" 2>/dev/null || true

# 关键：使用宿主机网络，确保容器内可访问宿主机的 127.0.0.1:3307（MySQL 映射端口）
# 如果你的环境不允许 --network host（例如 Docker Desktop/部分平台），可以改成：
# - MYSQL_HOST=host.docker.internal（并去掉 --network host）
# - 或者把容器加入与 mysql 同一个自定义 network
docker run --rm \
  --network host \
  -v "$PROJECT_HOME":/app \
  -v "$PYTHON_PACKAGES_VOLUME":/root/.local \
  -v "$PLAYWRIGHT_BROWSERS_VOLUME":/ms-playwright \
  -e TZ=Asia/Shanghai \
  -e PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
  -e DATA_DIR=/app/data \
  -e DB_TYPE="${DB_TYPE}" \
  -e MYSQL_HOST="${MYSQL_HOST}" \
  -e MYSQL_PORT="${MYSQL_PORT}" \
  -e MYSQL_USER="${MYSQL_USER}" \
  -e MYSQL_PASSWORD="${MYSQL_PASSWORD}" \
  -e MYSQL_DATABASE="${MYSQL_DATABASE}" \
  -e MYSQL_CHARSET="${MYSQL_CHARSET}" \
  -w /app \
  "$IMAGE_NAME" \
  bash -c "
    # 不使用 set -e，手动处理错误，确保爬虫失败也能正确记录
    set -uo pipefail
    # 设置环境变量，确保包安装到用户目录（持久化卷）
    export PIP_USER=true
    export PATH=\"/root/.local/bin:\$PATH\"
    
    # 检查依赖是否已安装（使用更严格的检测）
    MARKER_FILE=\"/root/.local/.deps_installed\"
    BROWSER_CHECK=\$(find /ms-playwright -name 'chromium-*' -type d 2>/dev/null | head -1)
    
    # 检查关键 Python 包是否已安装（检查更多关键包）
    # 注意：必须包含 MySQL 驱动（pymysql），否则爬虫会生成 sms.json 但无法入库 MySQL
    PYTHON_DEPS_OK=false
    if python -c 'import flask, requests, playwright, bs4, ddddocr, pymysql' 2>/dev/null; then
      PYTHON_DEPS_OK=true
    fi
    
    # 检查 pip 缓存目录，避免重复下载
    PIP_CACHE_DIR=\"/root/.cache/pip\"
    export PIP_CACHE_DIR
    
    # 如果标记文件存在、浏览器存在且 Python 包可用，则跳过安装
    if [ -f \"\$MARKER_FILE\" ] && [ -n \"\$BROWSER_CHECK\" ] && [ \"\$PYTHON_DEPS_OK\" = \"true\" ]; then
      echo '[INFO] ✓ 依赖已安装（检测到标记文件、浏览器和 Python 包），跳过安装步骤'
      echo \"[INFO]   标记文件: \$MARKER_FILE\"
      echo \"[INFO]   浏览器路径: \$BROWSER_CHECK\"
      echo '[INFO]   跳过安装可节省内存和磁盘空间'
    else
      echo '[WARN] ⚠️  首次运行或依赖缺失：需要安装依赖与浏览器'
      echo '[WARN]   注意：安装过程会占用较多内存和磁盘空间（约 500MB+）'
      if [ ! -f \"\$MARKER_FILE\" ]; then
        echo '[INFO]   - 未找到标记文件'
      fi
      if [ -z \"\$BROWSER_CHECK\" ]; then
        echo '[INFO]   - 未找到浏览器'
      fi
      if [ \"\$PYTHON_DEPS_OK\" != \"true\" ]; then
        echo '[INFO]   - Python 包缺失（尝试导入 flask, requests, playwright, bs4, ddddocr, pymysql 失败）'
      fi
      
      # 检查可用内存（如果可用内存少于 1GB，给出警告）
      if command -v free >/dev/null 2>&1; then
        AVAIL_MEM=\$(free -m | awk '/^Mem:/{print \$7}')
        if [ \"\$AVAIL_MEM\" -lt 1024 ]; then
          echo '[WARN] ⚠️  可用内存较少（\${AVAIL_MEM}MB），安装过程可能失败'
          echo '[WARN]   建议：等待其他任务完成后再安装，或增加系统内存'
        else
          echo \"[INFO]   当前可用内存: \${AVAIL_MEM}MB（充足）\"
        fi
      fi
      
      # 清理 pip 缓存，释放空间（但保留已下载的包）
      echo '[INFO] 清理旧的 pip 缓存...'
      pip cache purge 2>/dev/null || true
      
      # 升级 pip（安装到用户目录以便持久化）
      echo '[INFO] 升级 pip...'
      if ! pip install --upgrade pip --user -i https://pypi.tuna.tsinghua.edu.cn/simple --no-warn-script-location; then
        echo '[ERROR] pip 升级失败'
        exit 1
      fi
      
      # 安装 Python 依赖（安装到用户目录以便持久化，使用缓存加速）
      echo '[INFO] 安装 Python 依赖（这可能需要几分钟，请耐心等待）...'
      if ! pip install -r requirements.txt --user -i https://pypi.tuna.tsinghua.edu.cn/simple --no-warn-script-location; then
        echo '[ERROR] Python 依赖安装失败'
        exit 1
      fi
      
      # 安装系统依赖（Playwright 镜像通常已包含大部分依赖）
      # playwright install-deps 会检查并只安装缺失的包，所以即使运行也很快
      echo '[INFO] 检查并安装系统依赖（如果缺失）...'
      playwright install-deps chromium 2>&1 | grep -v 'already installed' || true
      
      # 安装 Playwright 浏览器（会保存到持久化卷 /ms-playwright 中）
      echo '[INFO] 安装 Playwright 浏览器到持久化卷（这可能需要几分钟）...'
      if ! playwright install chromium; then
        echo '[ERROR] Playwright 浏览器安装失败'
        exit 1
      fi
      
      # 创建标记文件，表示依赖已安装
      touch \"\$MARKER_FILE\"
      echo '[INFO] ✓ 依赖安装完成，已保存到持久化卷中'
      echo '[INFO]   下次运行将自动跳过安装步骤'
    fi
    echo '[INFO] 开始运行爬虫...'
    echo \"[INFO] 当前时间: \$(date '+%Y-%m-%d %H:%M:%S')\"
    echo \"[INFO] DB_TYPE=\${DB_TYPE} DATA_DIR=\${DATA_DIR}\"
    echo \"[INFO] MYSQL=\${MYSQL_HOST}:\${MYSQL_PORT}/\${MYSQL_DATABASE} user=\${MYSQL_USER}\"

    # 预检：尝试连接 MySQL（不通过则提前失败，避免只更新 sms.json 却不入库）
    echo '[INFO] 预检 MySQL 连接...'
    if python -c \"import os;import pymysql; pymysql.connect(host=os.getenv('MYSQL_HOST'),port=int(os.getenv('MYSQL_PORT','3306')),user=os.getenv('MYSQL_USER'),password=os.getenv('MYSQL_PASSWORD'),database=os.getenv('MYSQL_DATABASE'),connect_timeout=10).close(); print('✓ MySQL connect ok')\" 2>/dev/null; then
      echo '[INFO] ✓ MySQL 连接正常'
    else
      # 明确区分：是网络/账号问题，还是驱动缺失（驱动缺失会导致“误以为网络问题”）
      if python -c \"import pymysql\" 2>/dev/null; then
        echo '[ERROR] ✗ MySQL 连接失败：请检查 MYSQL_HOST/MYSQL_PORT/账号密码，以及 Docker 网络模式'
      else
        echo '[ERROR] ✗ MySQL 驱动 pymysql 未安装：请确保 requirements.txt 已安装（脚本会自动安装；如仍失败请检查持久化卷/marker）'
      fi
      exit 2
    fi

    # 运行爬虫，捕获退出码和输出
    SPIDER_EXIT_CODE=0
    if timeout 3600 python backend/run_spiders.py 2>&1; then
      SPIDER_EXIT_CODE=0
      echo '[INFO] ✓ 爬虫任务执行完成'
    else
      SPIDER_EXIT_CODE=\$?
      if [ \$SPIDER_EXIT_CODE -eq 124 ]; then
        echo '[ERROR] ✗ 爬虫任务执行超时（超过1小时）'
      else
        echo \"[ERROR] ✗ 爬虫任务执行失败，退出码: \$SPIDER_EXIT_CODE\"
      fi
      echo \"[ERROR] 请查看上方日志了解详细错误信息\"
    fi
    echo \"[INFO] 结束时间: \$(date '+%Y-%m-%d %H:%M:%S')\"
    exit \$SPIDER_EXIT_CODE
  " >> "$LOG_FILE" 2>&1

EXIT_CODE=$?
if [ $EXIT_CODE -eq 0 ]; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] ✓ 任务完成，退出码: $EXIT_CODE" >> "$LOG_FILE"
else
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] ✗ 任务失败，退出码: $EXIT_CODE" >> "$LOG_FILE"
  echo "[ERROR] 查看详细日志: $LOG_FILE" >> "$LOG_FILE"
fi
exit $EXIT_CODE

