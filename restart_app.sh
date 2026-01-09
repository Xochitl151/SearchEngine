#!/bin/bash
# 重启应用脚本

cd /home/spider/SearchEngine

echo "正在停止旧进程..."
# 查找并停止 app.py 进程
PID=$(ps -ef | grep "python.*backend/app.py" | grep -v grep | awk '{print $2}')
if [ -n "$PID" ]; then
    echo "找到进程 PID: $PID"
    kill $PID
    sleep 2
    # 检查是否还在运行
    if ps -p $PID > /dev/null 2>&1; then
        echo "进程仍在运行，强制停止..."
        kill -9 $PID
        sleep 1
    fi
    echo "✓ 旧进程已停止"
else
    echo "未找到运行中的进程"
fi

echo ""
echo "正在启动应用..."

# 设置环境变量
export PYTHONPATH=/home/spider/SearchEngine
export DB_TYPE=mysql
export MYSQL_HOST=127.0.0.1
export MYSQL_PORT=3307
export MYSQL_USER=searchengine
export MYSQL_PASSWORD=123456
export MYSQL_DATABASE=searchengine
export MYSQL_CHARSET=utf8mb4
export RUN_PASSWORD=123456
export RUN_TOKEN=123456
# 启用 CSRF 保护（重启时自动生效）
export CSRF_ENABLED=true
# 验证码字体路径（使用 Akasha-Regular）
export CAPTCHA_FONT_PATH=/home/spider/SearchEngine/static/fonts/Akasha-Regular.otf

# 使用 nohup 在后台启动应用
nohup python backend/app.py >/tmp/searchengine_app.log 2>&1 &

# 等待一下让进程启动
sleep 2

# 检查是否启动成功
NEW_PID=$(ps -ef | grep "python.*backend/app.py" | grep -v grep | awk '{print $2}')
if [ -n "$NEW_PID" ]; then
    echo "✓ 应用已启动，PID: $NEW_PID"
    echo "日志文件: /tmp/searchengine_app.log"
    echo ""
    echo "查看日志: tail -f /tmp/searchengine_app.log"
    echo "检查进程: ps -ef | grep app.py | grep -v grep"
else
    echo "⚠️  应用可能启动失败，请检查日志: tail -n 50 /tmp/searchengine_app.log"
    exit 1
fi

