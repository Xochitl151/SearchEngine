# 完整测试流程脚本
Write-Host "="*60 -ForegroundColor Cyan
Write-Host "反爬虫功能完整测试流程" -ForegroundColor Cyan
Write-Host "="*60
Write-Host ""

# 步骤1: 设置环境变量
Write-Host "[步骤1] 设置测试环境变量..." -ForegroundColor Blue
$env:BLOCKED_IPS = "127.0.0.1"
$env:ABNORMAL_REQUEST_THRESHOLD = "10"
$env:ABNORMAL_TIME_WINDOW = "60"

Write-Host "  BLOCKED_IPS = $env:BLOCKED_IPS" -ForegroundColor Green
Write-Host "  ABNORMAL_REQUEST_THRESHOLD = $env:ABNORMAL_REQUEST_THRESHOLD" -ForegroundColor Green
Write-Host "  ABNORMAL_TIME_WINDOW = $env:ABNORMAL_TIME_WINDOW" -ForegroundColor Green
Write-Host ""

# 步骤2: 检查应用是否运行
Write-Host "[步骤2] 检查应用状态..." -ForegroundColor Blue
try {
    $response = Invoke-WebRequest -Uri "http://localhost:5000/health" -TimeoutSec 3 -ErrorAction Stop
    Write-Host "  [OK] 应用正在运行 (状态码: $($response.StatusCode))" -ForegroundColor Green
    $appRunning = $true
} catch {
    Write-Host "  [WARN] 应用未运行或无法访问" -ForegroundColor Yellow
    Write-Host "  请在新终端中启动应用: python backend/app.py" -ForegroundColor Yellow
    $appRunning = $false
}
Write-Host ""

if (-not $appRunning) {
    Write-Host "="*60 -ForegroundColor Yellow
    Write-Host "请先启动应用，然后重新运行此脚本" -ForegroundColor Yellow
    Write-Host "="*60
    exit 1
}

# 步骤3: 运行测试
Write-Host "[步骤3] 运行测试脚本..." -ForegroundColor Blue
Write-Host ""

python test_with_config.py

Write-Host ""
Write-Host "="*60 -ForegroundColor Cyan
Write-Host "测试完成" -ForegroundColor Cyan
Write-Host "="*60
Write-Host ""
Write-Host "注意:" -ForegroundColor Yellow
Write-Host "  如果测试结果显示功能未生效，请确保:" -ForegroundColor Yellow
Write-Host "  1. 应用是在设置了环境变量的终端中启动的" -ForegroundColor Yellow
Write-Host "  2. 应用已加载最新代码" -ForegroundColor Yellow
Write-Host "  3. 检查应用日志确认功能是否正常工作" -ForegroundColor Yellow
Write-Host ""

