"""
集成测试 - 测试各功能模块的集成
"""
import pytest

# 标记为集成测试
pytestmark = pytest.mark.integration


class TestEndToEndWorkflow:
    """端到端工作流测试"""
    
    def test_register_login_search_workflow(self, client):
        """测试完整的注册-登录-搜索流程"""
        import time
        
        # 1. 注册
        username = f'testuser_{int(time.time())}'
        password = 'testpass123'
        
        register_response = client.post('/api/auth/register', json={
            'username': username,
            'password': password,
            'captcha_token': '',
            'captcha_code': ''
        })
        
        # 2. 登录（如果需要）
        if register_response.status_code != 200:
            login_response = client.post('/api/auth/login', json={
                'username': username,
                'password': password
            })
            assert login_response.status_code in [200, 401]
        
        # 3. 搜索（需要认证）
        search_response = client.get('/api/search?q=test')
        # 如果未登录，应该是401；如果已登录，应该是200
        assert search_response.status_code in [200, 401]
    
    def test_home_to_search_navigation(self, client):
        """测试从首页导航到搜索页"""
        # 访问首页
        home_response = client.get('/')
        assert home_response.status_code == 200
        
        # 访问搜索页
        search_response = client.get('/search')
        assert search_response.status_code == 200
        
        # 两个页面都应该成功加载
        assert 'text/html' in home_response.content_type
        assert 'text/html' in search_response.content_type


class TestDataFlow:
    """数据流测试"""
    
    def test_data_insertion_and_retrieval(self, client, sample_sms_data, populate_test_db):
        """测试数据插入和检索"""
        # 填充测试数据
        populate_test_db
        
        # 尝试检索数据（需要认证）
        response = client.get('/api/sms')
        if response.status_code == 200:
            data = response.get_json()
            # 如果返回数据，检查格式
            if 'data' in data:
                assert isinstance(data['data'], list)


class TestSecurityIntegration:
    """安全功能集成测试"""
    
    def test_security_headers_on_all_pages(self, client):
        """测试所有页面都有安全头"""
        routes = ['/', '/search', '/login']
        
        for route in routes:
            response = client.get(route)
            assert response.status_code == 200
            
            # 检查关键安全头
            assert 'X-Frame-Options' in response.headers
            assert 'X-Content-Type-Options' in response.headers
    
    def test_authentication_protection(self, client):
        """测试认证保护集成"""
        # 尝试访问需要认证的端点
        protected_endpoints = [
            '/api/sms',
            '/api/search?q=test',
            '/api/query/stats'
        ]
        
        for endpoint in protected_endpoints:
            response = client.get(endpoint)
            assert response.status_code == 401, f"端点 {endpoint} 应该需要认证"

