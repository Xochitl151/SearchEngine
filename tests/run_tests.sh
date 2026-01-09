#!/bin/bash
# Linux/macOS测试运行脚本

echo "========================================="
echo "运行 SearchEngine 测试套件"
echo "========================================="
echo ""

# 检查是否在虚拟环境中
if [ -z "$VIRTUAL_ENV" ]; then
    echo "警告: 建议在虚拟环境中运行测试"
    echo ""
fi

# 检查pytest是否安装
if ! command -v pytest &> /dev/null; then
    echo "✗ pytest 未安装，请运行: pip install pytest pytest-cov"
    exit 1
fi

echo "✓ pytest 已安装: $(pytest --version)"
echo ""
echo "运行所有测试..."
echo ""

# 运行所有测试
pytest tests/ -v --tb=short

# 询问是否查看覆盖率
read -p "是否查看测试覆盖率? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo ""
    echo "运行测试覆盖率..."
    pytest tests/ --cov=backend --cov-report=term-missing --cov-report=html
    echo ""
    echo "覆盖率报告已生成: htmlcov/index.html"
fi

echo ""
echo "========================================="
echo "测试完成"
echo "========================================="

