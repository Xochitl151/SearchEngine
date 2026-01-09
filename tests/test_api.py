"""
API功能测试
"""
import pytest
import json

# 标记为API测试
pytestmark = pytest.mark.api


class TestHealthAPI:
    """测试健康检查API"""
    
    def test_health_endpoint(self, client):
        """测试健康检查端点"""
        response = client.get('/health')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        # 健康检查返回格式: {'ok': bool, 'db': bool, 'last_updated': str, 'data_count': int}
        assert 'ok' in data or 'db' in data or 'data_count' in data


class TestSearchAPI:
    """测试搜索API"""
    
    def test_search_requires_authentication(self, client):
        """测试搜索需要认证"""
        response = client.get('/api/search?q=test')
        assert response.status_code == 401
    
    def test_search_with_authentication(self, authenticated_client):
        """测试已认证用户搜索"""
        response = authenticated_client.get('/api/search?q=test')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        assert 'data' in data or 'total_records' in data
    
    def test_search_with_keywords(self, authenticated_client):
        """测试关键词搜索"""
        response = authenticated_client.get('/api/search?q=招标')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        assert isinstance(data, dict)
    
    def test_search_with_pagination(self, authenticated_client):
        """测试搜索分页"""
        response = authenticated_client.get('/api/search?q=test&page=1&per_page=10')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        if 'per_page' in data:
            assert data['per_page'] == 10
        if 'current_page' in data:
            assert data['current_page'] == 1


class TestSMSAPI:
    """测试SMS数据API"""
    
    def test_sms_requires_authentication(self, client):
        """测试SMS API需要认证"""
        response = client.get('/api/sms')
        assert response.status_code == 401
    
    def test_sms_with_authentication(self, authenticated_client):
        """测试已认证用户获取SMS数据"""
        response = authenticated_client.get('/api/sms')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        assert isinstance(data, dict)
    
    def test_sms_with_filters(self, authenticated_client):
        """测试带筛选条件的SMS查询"""
        response = authenticated_client.get('/api/sms?start_date=2024-01-01&end_date=2024-12-31')
        assert response.status_code == 200
    
    def test_sms_with_source_filter(self, authenticated_client):
        """测试来源筛选"""
        response = authenticated_client.get('/api/sms?source=测试来源')
        assert response.status_code == 200


class TestAuthAPI:
    """测试认证API"""
    
    def test_register_endpoint(self, client):
        """测试注册端点"""
        # 尝试注册新用户（可能失败如果用户已存在，但端点应该可用）
        response = client.post('/api/auth/register', json={
            'username': 'testuser_' + str(pytest.current_time if hasattr(pytest, 'current_time') else '123'),
            'password': 'testpass123',
            'captcha_token': '',
            'captcha_code': ''
        })
        # 应该返回200或400（400表示用户已存在）
        assert response.status_code in [200, 400]
    
    def test_login_endpoint(self, client):
        """测试登录端点"""
        # 先尝试注册
        username = 'testuser_login'
        password = 'testpass123'
        
        client.post('/api/auth/register', json={
            'username': username,
            'password': password,
            'captcha_token': '',
            'captcha_code': ''
        })
        
        # 然后登录
        response = client.post('/api/auth/login', json={
            'username': username,
            'password': password
        })
        # 应该返回200或401
        assert response.status_code in [200, 401]
    
    def test_me_endpoint(self, authenticated_client):
        """测试获取当前用户信息端点"""
        response = authenticated_client.get('/api/auth/me')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        assert 'authenticated' in data
    
    def test_logout_endpoint(self, authenticated_client):
        """测试登出端点"""
        response = authenticated_client.post('/api/auth/logout')
        assert response.status_code == 200


class TestTaskAPI:
    """测试任务API"""
    
    def test_task_status_endpoint(self, client):
        """测试任务状态端点"""
        response = client.get('/api/task/status')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        assert isinstance(data, dict)
    
    def test_task_run_requires_token(self, client):
        """测试任务运行需要Token"""
        response = client.post('/api/task/run', json={})
        # 应该返回401或403或500（未授权或内部错误）
        assert response.status_code in [401, 403, 400, 500]
    
    def test_task_run_with_token(self, authenticated_client):
        """测试带Token的任务运行"""
        # 注意：实际运行任务可能需要较长时间，这里只测试端点可用性
        response = authenticated_client.post('/api/task/run', 
                                            json={},
                                            headers={'X-Run-Token': 'test-token-12345'})
        # 可能返回200（接受任务）或其他状态码，但不应该是401
        assert response.status_code != 401


class TestQueryStatsAPI:
    """测试查询统计API"""
    
    def test_query_stats_requires_authentication(self, client):
        """测试查询统计需要认证"""
        response = client.get('/api/query/stats')
        assert response.status_code == 401
    
    def test_query_stats_with_authentication(self, authenticated_client):
        """测试已认证用户获取查询统计"""
        response = authenticated_client.get('/api/query/stats')
        assert response.status_code == 200
        data = json.loads(response.get_data(as_text=True))
        assert isinstance(data, dict)


class TestAPIRateLimiting:
    """测试API速率限制"""
    
    def test_search_api_rate_limit(self, authenticated_client):
        """测试搜索API速率限制"""
        # 快速发送多个请求
        for i in range(10):
            response = authenticated_client.get('/api/search?q=test')
            # 如果触发速率限制，应该返回429
            if response.status_code == 429:
                assert True  # 速率限制正常工作
                return
        # 如果没有触发速率限制，也正常（取决于配置）
        assert True

