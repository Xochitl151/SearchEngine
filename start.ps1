# 启动脚本 - Windows 本地开发使用（PowerShell）
# 服务器上请使用 start.sh（Linux/CentOS 7）
# 使用方法：在 PowerShell 中执行 .\start.ps1

# 避免中文输出乱码
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# 设置环境变量
$env:RUN_PASSWORD = "zgl6688Run"
$env:RUN_TOKEN    = "zgl6688Run"

# 使用 MySQL 而不是 SQLite
$env:DB_TYPE = "mysql"

# MySQL 连接参数（按需修改）
$env:MYSQL_HOST     = "127.0.0.1"
$env:MYSQL_PORT     = "3306"
$env:MYSQL_USER     = "root"
$env:MYSQL_PASSWORD = "123456"
$env:MYSQL_DATABASE = "searchengine"
$env:MYSQL_CHARSET  = "utf8mb4"

# 可选：设置 Flask 密钥（如果不设置会自动生成，但每次重启会变化）
# $env:FLASK_SECRET_KEY="your-secret-key-here"

# 可选：设置会话过期时间（单位：秒）
# 不设置则使用会话cookie（浏览器关闭时过期）
# 设置后会话会在指定时间后过期，即使浏览器保持打开
# 示例：7天 = 604800秒，1小时 = 3600秒，30分钟 = 1800秒，5分钟 = 300秒
$env:SESSION_LIFETIME = "300"  # 测试用：5分钟后过期
# $env:SESSION_LIFETIME = "604800"  # 生产环境：7天过期

# 检查虚拟环境是否存在
if (-not (Test-Path ".venv") -and -not (Test-Path "venv")) {
    Write-Host "错误: 虚拟环境不存在，请先创建虚拟环境：" -ForegroundColor Red
    Write-Host "  python -m venv venv  或  python -m venv .venv" -ForegroundColor Yellow
    exit 1
}

# 激活虚拟环境（优先使用 .venv，如果没有则使用 venv）
if (Test-Path ".venv") {
    Write-Host "正在激活虚拟环境 (.venv)..." -ForegroundColor Green
    .\.venv\Scripts\Activate.ps1
} elseif (Test-Path "venv") {
    Write-Host "正在激活虚拟环境 (venv)..." -ForegroundColor Green
    .\venv\Scripts\Activate.ps1
} else {
    Write-Host "未找到虚拟环境" -ForegroundColor Red
    exit 1
}

# 验证环境变量
Write-Host ""  # 空行
Write-Host "环境变量检查：" -ForegroundColor Yellow
Write-Host ("RUN_PASSWORD: {0}" -f ($env:RUN_PASSWORD -replace ".", "*")) -ForegroundColor Cyan
Write-Host ("RUN_TOKEN: {0}"    -f ($env:RUN_TOKEN -replace ".", "*"))    -ForegroundColor Cyan
if ($env:DB_TYPE -eq "mysql") {
    Write-Host "DB_TYPE: mysql" -ForegroundColor Cyan
    Write-Host "MYSQL_HOST: $($env:MYSQL_HOST)" -ForegroundColor Cyan
    Write-Host "MYSQL_DATABASE: $($env:MYSQL_DATABASE)" -ForegroundColor Cyan
}

# 启动应用
Write-Host ""  # 空行
Write-Host "正在启动 Flask 应用..." -ForegroundColor Green
python backend/app.py

