#!/bin/bash
# 启动脚本 - Linux/CentOS 7 服务器使用
# 使用方法：在终端中执行 ./start.sh 或 bash start.sh

# 设置环境变量
export RUN_PASSWORD='zgl6688Run'
export RUN_TOKEN='zgl6688Run'

# 可选：设置 Flask 密钥（如果不设置会自动生成，但每次重启会变化）
# export FLASK_SECRET_KEY='your-secret-key-here'

# 可选：设置会话过期时间（单位：秒）
# 不设置则使用会话cookie（浏览器关闭时过期）
# 设置后会话会在指定时间后过期，即使浏览器保持打开
# 示例：7天 = 604800秒，1小时 = 3600秒，30分钟 = 1800秒，5分钟 = 300秒
export SESSION_LIFETIME='300'  # 测试用：5分钟后过期
# export SESSION_LIFETIME='604800'  # 生产环境：7天过期

# 检查虚拟环境是否存在
if [ ! -d "venv" ] && [ ! -d ".venv" ]; then
    echo "错误: 虚拟环境不存在，请先创建虚拟环境："
    echo "  python3.8 -m venv venv  或  python3.8 -m venv .venv"
    exit 1
fi

# 激活虚拟环境（优先使用 .venv，如果没有则使用 venv）
if [ -d ".venv" ]; then
    echo "正在激活虚拟环境 (.venv)..."
    source .venv/bin/activate
elif [ -d "venv" ]; then
    echo "正在激活虚拟环境 (venv)..."
    source venv/bin/activate
fi

# 验证环境变量
echo ""
echo "环境变量检查："
echo "RUN_PASSWORD: $(echo $RUN_PASSWORD | sed 's/./*/g')"
echo "RUN_TOKEN: $(echo $RUN_TOKEN | sed 's/./*/g')"

# 启动应用
echo ""
echo "正在启动 Flask 应用..."
python backend/app.py

