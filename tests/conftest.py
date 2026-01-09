"""
pytest配置和共享fixtures
"""
import os
import sys
import tempfile
import shutil
import time
import random
from pathlib import Path
import pytest
from flask import Flask

# 将backend目录添加到Python路径
BACKEND_DIR = Path(__file__).parent.parent / 'backend'
sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(BACKEND_DIR))

# 设置测试环境变量
os.environ['FLASK_DEBUG'] = '1'
os.environ['CSRF_ENABLED'] = 'false'  # 测试时禁用CSRF
os.environ['RUN_TOKEN'] = 'test-token-12345'
os.environ['RUN_PASSWORD'] = 'test-password-12345'
os.environ['LOG_LEVEL'] = 'DEBUG'

# ==================== MySQL测试配置（测试用，可以写死）====================
# 如果要用MySQL测试，取消下面的注释并修改配置
# 如果要换回SQLite，注释掉下面这5行即可
os.environ['DB_TYPE'] = 'mysql'
os.environ['MYSQL_HOST'] = 'localhost'
os.environ['MYSQL_PORT'] = '3306'
os.environ['MYSQL_USER'] = 'root'
os.environ['MYSQL_PASSWORD'] = '123456'  # 改成你的MySQL密码
os.environ['MYSQL_DATABASE'] = 'searchengine_test'  # 测试数据库名
os.environ['MYSQL_CHARSET'] = 'utf8mb4'

# 使用SQLite（如果要切换回SQLite，注释掉上面的MySQL配置，取消下面的注释）
# os.environ['DB_TYPE'] = 'sqlite'


@pytest.fixture(scope='session')
def test_db_dir():
    """创建临时测试数据库目录"""
    temp_dir = tempfile.mkdtemp(prefix='searchengine_test_')
    yield Path(temp_dir)
    # 清理临时目录（忽略错误，因为文件可能已被删除）
    try:
        time.sleep(0.1)  # 等待一小段时间确保所有连接关闭
        shutil.rmtree(temp_dir, ignore_errors=True)
    except Exception:
        pass


@pytest.fixture(scope='function')
def test_db_path(test_db_dir):
    """返回测试数据库路径（每个测试使用唯一的数据库文件）"""
    # 为每个测试生成唯一的数据库文件名，避免并发测试冲突
    unique_id = f"{int(time.time() * 1000000)}_{random.randint(1000, 9999)}"
    db_path = test_db_dir / f'test_sms_{unique_id}.db'
    
    # 确保文件不存在
    if db_path.exists():
        try:
            db_path.unlink()
        except Exception:
            pass
    
    yield str(db_path)
    
    # 测试后清理：确保连接关闭后再删除文件
    if db_path.exists():
        try:
            # 等待一小段时间，确保所有连接都已关闭
            time.sleep(0.1)
            db_path.unlink()
        except Exception as e:
            # 如果删除失败（可能文件仍被锁定），记录但不抛出异常
            print(f"警告: 无法删除测试数据库文件 {db_path}: {e}")


@pytest.fixture(scope='function')
def app_with_test_db(test_db_path, monkeypatch):
    """创建使用测试数据库的Flask应用"""
    # 数据库配置：如果环境变量中设置了MySQL，使用MySQL；否则使用SQLite
    db_type = os.environ.get('DB_TYPE', 'sqlite')
    
    if db_type.lower() == 'mysql':
        # MySQL模式：使用环境变量中的MySQL配置
        # 确保设置了必要的MySQL环境变量
        mysql_configs = ['MYSQL_HOST', 'MYSQL_USER', 'MYSQL_PASSWORD', 'MYSQL_DATABASE']
        for config in mysql_configs:
            if not os.environ.get(config):
                pytest.skip(f"MySQL测试需要设置环境变量: {config}")
        monkeypatch.setenv('DB_TYPE', 'mysql')
    else:
        # SQLite模式：使用临时文件
        monkeypatch.setenv('DATABASE_PATH', test_db_path)
        monkeypatch.setenv('DB_TYPE', 'sqlite')
    
    # 导入并创建应用
    from backend.app import app as flask_app
    
    # 初始化数据库
    from backend.utils.db_init import init_db
    from backend.utils.db import close_db_connection
    
    with flask_app.app_context():
        init_db()
    
    # 创建测试客户端
    flask_app.config['TESTING'] = True
    flask_app.config['WTF_CSRF_ENABLED'] = False  # 测试时禁用CSRF
    
    yield flask_app
    
    # 测试后清理：确保所有数据库连接都已关闭
    with flask_app.app_context():
        try:
            close_db_connection()
        except Exception:
            pass


@pytest.fixture
def client(app_with_test_db):
    """Flask测试客户端"""
    client_instance = app_with_test_db.test_client()
    yield client_instance
    # 测试后确保连接关闭
    try:
        with app_with_test_db.app_context():
            from backend.utils.db import close_db_connection
            close_db_connection()
    except Exception:
        pass


@pytest.fixture
def runner(app_with_test_db):
    """Flask CLI运行器"""
    return app_with_test_db.test_cli_runner()


@pytest.fixture
def authenticated_client(client, app_with_test_db):
    """已认证的测试客户端"""
    import time
    from backend.utils.db import DatabaseContext, get_param_placeholder
    from werkzeug.security import generate_password_hash
    
    # 创建唯一的测试用户
    username = f'testuser_{int(time.time() * 1000000)}'
    password = 'testpass123'
    
    # 直接在测试数据库中创建一个已激活用户，并设置会话为已登录状态
    with app_with_test_db.app_context():
        with DatabaseContext() as (conn, cursor):
            placeholder = get_param_placeholder()
            password_hash = generate_password_hash(password)
            cursor.execute(
                f'INSERT INTO users (username, password_hash, role, is_active) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder})',
                (username, password_hash, 'user', 1)
            )
            conn.commit()
            user_id = cursor.lastrowid

    # 使用session_transaction设置session，模拟登录态
    with client.session_transaction() as sess:
        sess['user_id'] = user_id
        sess['username'] = username
        sess['role'] = 'user'
    
    return client


@pytest.fixture
def sample_sms_data():
    """示例SMS数据"""
    return [
        {
            'title': '测试招标公告1',
            'url': 'https://example.com/tender1',
            'time': '2024-01-01',
            'source': '测试来源',
            'keyword': '测试'
        },
        {
            'title': '测试招标公告2',
            'url': 'https://example.com/tender2',
            'time': '2024-01-02',
            'source': '测试来源',
            'keyword': '测试'
        }
    ]


@pytest.fixture
def populate_test_db(client, sample_sms_data):
    """向测试数据库填充示例数据"""
    from backend.utils.db import DatabaseContext, get_param_placeholder, is_mysql
    from backend.app import app
    
    with app.app_context():
        placeholder = get_param_placeholder()
        
        for item in sample_sms_data:
            if is_mysql():
                sql = f'INSERT IGNORE INTO sms (title, url, time, source, keyword) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})'
            else:
                sql = f'INSERT OR IGNORE INTO sms (title, url, time, source, keyword) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})'
            
            # 使用DatabaseContext确保连接正确关闭
            with DatabaseContext() as (conn, cursor):
                cursor.execute(sql, (
                    item['title'],
                    item['url'],
                    item['time'],
                    item['source'],
                    item['keyword']
                ))
                conn.commit()
