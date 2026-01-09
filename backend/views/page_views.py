"""
页面路由 Blueprint
提供前端页面渲染
"""
from flask import Blueprint, render_template

# 创建Blueprint
page_bp = Blueprint('pages', __name__)


@page_bp.route('/')
def home_page():
    """
    首页路由：展示营销型首页
    """
    return render_template('home.html')


@page_bp.route('/search')
def search_page():
    """
    搜索页路由：渲染原有的搜索功能页面
    """
    return render_template('search.html')


@page_bp.route('/login')
def login_page():
    """
    登录/注册页面
    """
    return render_template('login.html')

