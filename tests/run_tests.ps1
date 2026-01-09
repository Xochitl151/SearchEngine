# PowerShell测试运行脚本
# 运行所有测试

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "运行 SearchEngine 测试套件" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host ""

# 检查是否在虚拟环境中
if (-not $env:VIRTUAL_ENV) {
    Write-Host "警告: 建议在虚拟环境中运行测试" -ForegroundColor Yellow
    Write-Host ""
}

# 检查pytest是否安装
try {
    $pytestVersion = pytest --version 2>&1
    Write-Host "✓ pytest 已安装: $pytestVersion" -ForegroundColor Green
} catch {
    Write-Host "✗ pytest 未安装，请运行: pip install pytest pytest-cov" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "运行所有测试..." -ForegroundColor Cyan
Write-Host ""

# 运行所有测试
pytest tests/ -v --tb=short

# 如果用户想要查看覆盖率
$showCoverage = Read-Host "是否查看测试覆盖率? (y/n)"
if ($showCoverage -eq 'y' -or $showCoverage -eq 'Y') {
    Write-Host ""
    Write-Host "运行测试覆盖率..." -ForegroundColor Cyan
    pytest tests/ --cov=backend --cov-report=term-missing --cov-report=html
    Write-Host ""
    Write-Host "覆盖率报告已生成: htmlcov/index.html" -ForegroundColor Green
}

Write-Host ""
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "测试完成" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

