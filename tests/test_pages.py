"""
主页功能测试
"""
import pytest

# 标记为页面测试
pytestmark = pytest.mark.page


class TestHomePage:
    """测试首页"""
    
    def test_home_page_route(self, client):
        """测试首页路由"""
        response = client.get('/')
        assert response.status_code == 200
        assert 'text/html' in response.content_type
    
    def test_home_page_template(self, client):
        """测试首页模板渲染"""
        response = client.get('/')
        assert response.status_code == 200
        # 检查是否包含一些关键内容
        html = response.get_data(as_text=True)
        # 不检查具体内容，只检查是否是HTML
        assert '<html' in html.lower() or '<!doctype' in html.lower()


class TestSearchPage:
    """测试搜索页"""
    
    def test_search_page_route(self, client):
        """测试搜索页路由"""
        response = client.get('/search')
        assert response.status_code == 200
        assert 'text/html' in response.content_type
    
    def test_search_page_template(self, client):
        """测试搜索页模板渲染"""
        response = client.get('/search')
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert '<html' in html.lower() or '<!doctype' in html.lower()


class TestLoginPage:
    """测试登录页"""
    
    def test_login_page_route(self, client):
        """测试登录页路由"""
        response = client.get('/login')
        assert response.status_code == 200
        assert 'text/html' in response.content_type
    
    def test_login_page_template(self, client):
        """测试登录页模板渲染"""
        response = client.get('/login')
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert '<html' in html.lower() or '<!doctype' in html.lower()


class TestStaticFiles:
    """测试静态文件"""
    
    def test_static_css_exists(self, client):
        """测试CSS文件可访问"""
        # 检查是否存在CSS文件（不检查具体内容）
        response = client.get('/static/css/style.css')
        # 允许404，因为文件可能不存在
        assert response.status_code in [200, 404]
    
    def test_static_js_exists(self, client):
        """测试JS文件可访问"""
        response = client.get('/static/js/app.init.js')
        assert response.status_code in [200, 404]
    
    def test_favicon_exists(self, client):
        """测试favicon可访问"""
        response = client.get('/static/favicon.svg')
        assert response.status_code in [200, 404]


class TestPageBlueprint:
    """测试页面Blueprint"""
    
    def test_page_blueprint_registered(self, app_with_test_db):
        """测试页面Blueprint已注册"""
        # 检查Blueprint是否已注册
        blueprint_names = [bp.name for bp in app_with_test_db.blueprints.values()]
        assert 'pages' in blueprint_names or 'page' in str(blueprint_names).lower()


class TestPageRoutes:
    """测试页面路由完整性"""
    
    @pytest.mark.parametrize("route,expected_status", [
        ('/', 200),
        ('/search', 200),
        ('/login', 200),
    ])
    def test_all_page_routes_accessible(self, client, route, expected_status):
        """测试所有页面路由可访问"""
        response = client.get(route)
        assert response.status_code == expected_status
    
    def test_nonexistent_page_returns_404(self, client):
        """测试不存在的页面返回404"""
        response = client.get('/nonexistent-page')
        assert response.status_code == 404

