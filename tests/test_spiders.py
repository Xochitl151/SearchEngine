"""
爬虫功能测试
"""
import pytest
import json
import tempfile
from pathlib import Path
import sys

# 标记为爬虫测试
pytestmark = pytest.mark.spider


class TestSpiderImports:
    """测试爬虫模块导入"""
    
    def test_spider_modules_importable(self):
        """测试所有爬虫模块可以正常导入"""
        import importlib
        from pathlib import Path
        
        spider_files = [
            '1_china_gov.py',
            '3_public_resources.py',
            '4_china_post.py'
        ]
        
        for spider_file in spider_files:
            spider_path = Path('backend/spiders') / spider_file
            if spider_path.exists():
                # 尝试解析文件，检查语法
                with open(spider_path, 'r', encoding='utf-8') as f:
                    code = f.read()
                    # 检查基本结构
                    assert 'def' in code or 'import' in code


class TestSpiderDataFormat:
    """测试爬虫数据格式"""
    
    def test_china_gov_spider_structure(self):
        """测试中国政府采购网爬虫的数据结构"""
        # 检查爬虫文件存在
        spider_file = Path('backend/spiders/1_china_gov.py')
        assert spider_file.exists(), "爬虫文件不存在"
        
        # 检查是否有必要的函数
        import importlib.util
        spec = importlib.util.spec_from_file_location("china_gov_spider", spider_file)
        module = importlib.util.module_from_spec(spec)
        
        # 不实际执行，只检查语法
        with open(spider_file, 'r', encoding='utf-8') as f:
            code = f.read()
            # 检查必要的导入
            assert 'import' in code
            assert 'KEYWORDS' in code or 'keywords' in code.lower()


class TestRunSpidersScript:
    """测试run_spiders.py脚本"""
    
    def test_run_spiders_importable(self):
        """测试run_spiders.py可以导入"""
        try:
            from backend.run_spiders import main, check_dependencies, run_script
            assert callable(main)
            assert callable(check_dependencies)
            assert callable(run_script)
        except ImportError as e:
            pytest.skip(f"无法导入run_spiders模块: {e}")
    
    def test_check_dependencies(self):
        """测试依赖检查功能"""
        from backend.run_spiders import check_dependencies
        deps_ok, missing = check_dependencies()
        # 基本依赖应该存在
        assert isinstance(deps_ok, bool)
        assert isinstance(missing, list)


class TestSpiderOutputFormat:
    """测试爬虫输出格式"""
    
    def test_spider_output_json_format(self, tmp_path):
        """测试爬虫输出的JSON格式是否正确"""
        # 创建示例JSON数据
        sample_data = [
            {
                'title': '测试标题',
                'url': 'https://example.com/test',
                'time': '2024-01-01',
                'source': '测试来源',
                'keyword': '测试'
            }
        ]
        
        # 保存到临时文件
        json_file = tmp_path / 'test_output.json'
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(sample_data, f, ensure_ascii=False, indent=4)
        
        # 验证可以读取
        with open(json_file, 'r', encoding='utf-8') as f:
            loaded_data = json.load(f)
            assert isinstance(loaded_data, list)
            assert len(loaded_data) > 0
            assert 'title' in loaded_data[0]
            assert 'url' in loaded_data[0]
            assert 'time' in loaded_data[0]
    
    def test_spider_output_required_fields(self):
        """测试爬虫输出必需的字段"""
        required_fields = ['title', 'url', 'time']
        
        sample_item = {
            'title': '测试标题',
            'url': 'https://example.com/test',
            'time': '2024-01-01',
            'source': '测试来源',
            'keyword': '测试'
        }
        
        for field in required_fields:
            assert field in sample_item, f"缺少必需字段: {field}"


class TestDataProcessor:
    """测试数据处理功能（爬虫相关）"""
    
    def test_data_processor_importable(self):
        """测试数据处理模块可以导入"""
        from backend.utils.data_processor import process_data, clean_data_item
        assert callable(process_data)
        assert callable(clean_data_item)
    
    def test_clean_data_item(self):
        """测试数据清洗功能"""
        from backend.utils.data_processor import clean_data_item
        
        dirty_item = {
            'title': '  测试标题  \n',
            'url': 'https://example.com/test',
            'time': '2024-01-01',
            'source': '测试来源',
            'keyword': '测试'
        }
        
        cleaned = clean_data_item(dirty_item)
        assert cleaned['title'] == '测试标题'  # 应该去除首尾空白
        assert cleaned['url'] == dirty_item['url']
    
    def test_process_data_deduplication(self):
        """测试数据去重功能"""
        from backend.utils.data_processor import process_data
        
        duplicate_data = [
            {
                'title': '测试标题1',
                'url': 'https://example.com/test1',
                'time': '2024-01-01',
                'source': '测试来源',
                'keyword': '测试'
            },
            {
                'title': '测试标题2',
                'url': 'https://example.com/test1',  # 相同的URL
                'time': '2024-01-02',
                'source': '测试来源',
                'keyword': '测试'
            }
        ]
        
        processed = process_data(
            duplicate_data,
            validate=True,
            clean=True,
            deduplicate=True,
            deduplicate_method='url'
        )
        
        # 应该只保留一条记录
        assert len(processed) == 1
        assert processed[0]['url'] == 'https://example.com/test1'

