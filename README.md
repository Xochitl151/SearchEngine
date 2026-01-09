# SearchEngine - 招投标信息搜索引擎

基于 Flask 的招投标信息搜索引擎，支持多网站数据爬取、搜索、筛选和导出。

## 📋 项目简介

SearchEngine 是一个功能完整的招投标信息搜索引擎，支持从多个政府网站爬取招标信息，提供强大的搜索、筛选和导出功能。

### 核心功能

- 🔍 **多关键词搜索**：支持 AND/OR 逻辑，最多 5 个关键词
- 📅 **时间范围和来源筛选**：灵活的数据筛选能力
- 📊 **数据导出**：支持 CSV 格式导出（最多 5000 行）
- 🔐 **安全保护**：CSRF 保护、输入验证、SQL 注入防护、安全响应头
- 💾 **搜索历史**：自动保存最近搜索记录（3 天有效期）
- 🗄️ **多数据库支持**：支持 SQLite 和 MySQL

## 🛠️ 技术栈

- **后端框架**：Flask 3.1.2
- **数据库**：SQLite / MySQL 8.0
- **爬虫框架**：Playwright、BeautifulSoup4、Requests
- **前端**：Bootstrap、jQuery
- **容器化**：Docker、Docker Compose
- **安全**：Flask-WTF（CSRF 保护）、输入验证、参数化查询
- **其他**：Flask-RESTX、Flask-Limiter、ddddocr（验证码识别）

## 🚀 快速开始（开发环境）

### 环境要求

- Python 3.8+
- 至少 2GB 可用内存
- Node.js（可选，用于前端构建）

### 本地开发

1. **克隆项目**：

   ```bash
   git clone <repository-url>
   cd SearchEngine
   ```

2. **创建虚拟环境**：

   ```bash
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   ```

3. **安装依赖**：

   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

4. **配置环境变量**：

   ```bash
   # Windows PowerShell
   $env:RUN_PASSWORD = "dev-password"
   $env:RUN_TOKEN = "dev-token"
   
   # Linux/macOS
   export RUN_PASSWORD="dev-password"
   export RUN_TOKEN="dev-token"
   ```

5. **启动应用**：

   ```bash
   python backend/app.py
   ```

6. **访问应用**：
   - 前端：`http://localhost:5000`
   - API 文档：`http://localhost:5000/api/docs/`（如果启用）

## 📁 项目结构（简要）

```text
SearchEngine/
├── backend/                    # 后端代码
│   ├── app.py                  # Flask 主应用入口
│   ├── api/                    # API 路由模块
│   │   ├── sms_api.py         # 搜索相关 API
│   │   ├── task_api.py        # 任务管理 API
│   │   ├── auth_api.py        # 认证相关 API
│   │   ├── data_api.py        # 数据导入导出 API
│   │   └── health_api.py      # 健康检查 API
│   ├── services/               # 业务逻辑层
│   │   ├── task_service.py    # 任务服务
│   │   ├── data_service.py    # 数据服务
│   │   └── search_service.py   # 搜索服务
│   ├── utils/                  # 工具模块
│   │   ├── db.py              # 数据库抽象层
│   │   ├── logger.py          # 日志配置
│   │   ├── data_processor.py  # 数据处理
│   │   └── security.py        # 安全相关
│   ├── spiders/                # 爬虫脚本
│   │   ├── 1_china_gov.py     # 中国政府采购网
│   │   ├── 2_guangdong_gov.py # 广东政府采购网
│   │   └── ...
│   ├── config/                 # 配置文件
│   └── views/                  # 页面视图
├── static/                     # 静态资源
│   ├── css/                    # 样式文件
│   ├── js/                     # JavaScript 文件
│   └── img/                    # 图片资源
├── templates/                  # HTML 模板
│   ├── home.html              # 首页
│   ├── search.html            # 搜索页
│   └── login.html             # 登录页
├── data/                       # 数据目录（运行时生成）
│   ├── sms.db                 # SQLite 数据库
│   └── ...                    # 其他运行时数据
├── logs/                       # 日志目录（运行时生成）
├── outputs/                    # 爬虫原始输出
├── migrations/                 # 数据库迁移脚本
├── backup_docker_fullstack/    # 一键 Docker 部署脚本与配置
│   ├── docker-compose.yml      # 全栈 Docker Compose
│   ├── Dockerfile              # 后端镜像构建文件
│   ├── QUICK_DEPLOY_DOCKER.md  # 快速部署指南
│   └── COPY_AND_DOCKER_DEPLOY.md # 拷贝到服务器后的部署说明
├── requirements.txt            # Python 依赖
└── README.md                   # 项目文档
```

## ⚙️ 配置说明

### 必需环境变量

| 变量名 | 说明 | 示例 |
|--------|------|------|
| `RUN_PASSWORD` | 任务执行接口密码 | `StrongPassword123` |
| `RUN_TOKEN` | 任务执行接口 Token | `RunTaskToken2024` |

### 可选环境变量

| 变量名 | 说明 | 默认值 | 示例 |
|--------|------|--------|------|
| `LOG_LEVEL` | 日志级别 (DEBUG/INFO/WARNING/ERROR) | INFO | `DEBUG` |
| `FLASK_DEBUG` | Flask 调试模式 | 0 | `1` |
| `FLASK_PORT` | 服务端口 | 5000 | `8080` |
| `FLASK_HOST` | 服务监听地址 | 0.0.0.0 | `127.0.0.1` |
| `DB_TYPE` | 数据库类型 (sqlite/mysql) | sqlite | `mysql` |
| `DATABASE_PATH` | SQLite 数据库路径 | `data/sms.db` | `/data/sms.db` |
| `SMS_JSON_PATH` | JSON 数据文件路径 | `data/sms.json` | `/data/sms.json` |
| `CSRF_ENABLED` | 启用 CSRF 保护 | true | `false`（仅开发环境） |
| `CSRF_TIME_LIMIT` | CSRF Token 有效期（秒） | 3600 | `7200` |
| `CSP_POLICY` | 内容安全策略（CSP） | 默认策略 | 自定义 CSP 字符串 |
| `FORCE_HSTS` | 强制启用 HSTS（即使非 HTTPS） | false | `true` |
| `HSTS_MAX_AGE` | HSTS 最大有效期（秒） | 31536000 | `63072000` |
| `SESSION_LIFETIME` | 会话过期时间（秒） | 会话cookie（浏览器关闭时过期） | `604800`（7天） |
| `FLASK_SECRET_KEY` | Flask 会话加密密钥 | 自动生成（每次重启变化） | `your-secret-key` |

### 数据库配置

#### SQLite（默认）

无需额外配置，项目会自动使用 `data/sms.db`。

#### MySQL

设置以下环境变量：

```bash
export DB_TYPE="mysql"
export MYSQL_HOST="localhost"
export MYSQL_PORT="3306"
export MYSQL_USER="root"
export MYSQL_PASSWORD="your-password"
export MYSQL_DATABASE="searchengine"
export MYSQL_CHARSET="utf8mb4"
```

### 其他配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `SENTRY_DSN` | Sentry 错误监控 DSN | 无 |
| `REDIS_URL` | Redis 连接 URL（用于缓存） | 无 |
| `KEEPALIVE_ENABLED` | 启用保活机制 | false |
| `MAX_CONTENT_LENGTH` | 请求体最大大小（字节） | 16777216 (16MB) |

## 🔌 API 接口文档

### 搜索接口

**GET** `/api/search`

搜索招标信息，支持多关键词、时间范围、来源筛选。

**参数**：

- `q` (string): 搜索关键词，多个用空格或逗号分隔
- `mode` (string): 逻辑模式，`and` 或 `or`（默认 `or`）
- `page` (int): 页码，默认 1
- `per_page` (int): 每页数量，默认 20，最大 100
- `start_date` (string): 开始日期，格式 `YYYY-MM-DD`
- `end_date` (string): 结束日期，格式 `YYYY-MM-DD`
- `source` (string): 网站来源

**示例**：

```bash
curl "http://localhost:5000/api/search?q=云服务&mode=and&page=1&per_page=20"
```

### 任务管理

**POST** `/api/task/run`

执行爬虫任务（需要 Token 验证）。

**Headers**：

- `X-Run-Token: your-secret-token`

**示例**：

```bash
curl -X POST http://localhost:5000/api/task/run \
  -H "X-Run-Token: your-secret-token"
```

**GET** `/api/task/status`

获取任务执行状态。

### 数据统计

**GET** `/api/stats`

获取数据统计信息（总数据量、来源统计等）。

### 数据导出

**GET** `/api/export`

导出数据为 CSV 格式（最多 5000 行）。

**参数**：与搜索接口相同

### 健康检查

**GET** `/health`

检查服务健康状态，返回应用状态、数据库连接状态等。

更多 API 文档请访问：`http://localhost:5000/api/docs/`（如果启用）

## 🧪 开发指南

### 添加新爬虫

1. 在 `backend/spiders/` 目录创建新的爬虫脚本（如 `6_new_spider.py`）
2. 在 `backend/run_spiders.py` 中添加脚本路径
3. 确保输出格式符合 `utils/data_processor.py` 的要求

### 数据库迁移

项目使用数据库迁移系统管理表结构变更：

```bash
# 查看迁移状态
python scripts/manage_migrations.py status

# 执行迁移
python scripts/manage_migrations.py up

# 回滚迁移
python scripts/manage_migrations.py down
```

### 代码规范

项目使用以下工具保证代码质量：

- **类型检查**：mypy
- **代码格式化**：建议使用 black 或 autopep8
- **Linting**：建议使用 flake8 或 pylint

## 🐳 部署

### Docker 部署（全栈快速方案）

完整的 Docker 化部署（包括 MySQL + 后端）脚本位于 `backup_docker_fullstack/` 目录，详细说明见：

- `backup_docker_fullstack/QUICK_DEPLOY_DOCKER.md`
- `backup_docker_fullstack/COPY_AND_DOCKER_DEPLOY.md`

下面是一个在服务器上使用全栈 Docker Compose 的简化示例：

```bash
# 1. 进入部署目录
cd backup_docker_fullstack

# 2. 创建 .env 文件
cat > .env << EOF
MYSQL_ROOT_PASSWORD=your-root-password
MYSQL_DATABASE=searchengine
MYSQL_USER=searchengine
MYSQL_PASSWORD=searchengine-password
RUN_PASSWORD=your-secret-password
RUN_TOKEN=your-secret-token
EOF

# 3. 启动服务
docker-compose up -d

# 4. 查看日志
docker-compose logs -f
```

> **提示**：生产环境部署前请务必修改数据库密码、`RUN_PASSWORD` 和 `RUN_TOKEN` 等敏感配置。

## 🔒 安全特性

### 1. CSRF 保护

- 使用 Flask-WTF 提供 CSRF 保护
- 默认对所有 POST/PUT/DELETE/PATCH 请求启用
- 通过 `CSRF_ENABLED` 环境变量控制

### 2. SQL 注入防护

- 参数化查询：所有数据库操作使用参数化查询
- 输入验证：排序字段、方向等使用白名单验证
- 输入清理：清理用户输入并限制长度

### 3. 输入验证

- 关键词：长度限制（最大 100 字符）
- 来源：清理危险字符
- 分页：参数范围验证
- 日期：格式验证（YYYY-MM-DD）

### 4. 安全响应头

- `X-Frame-Options: DENY` - 防点击劫持
- `X-Content-Type-Options: nosniff` - 防 MIME 嗅探
- `X-XSS-Protection: 1; mode=block` - XSS 保护
- `Content-Security-Policy` - CSP（可配置）
- `Strict-Transport-Security` - HSTS（HTTPS 时启用）

### 5. 认证和授权

- 密码哈希：使用 Werkzeug 安全哈希
- Token 认证：任务接口 Token 保护
- 会话管理：安全会话机制
- 角色控制：RBAC 权限控制

### 用户角色

项目支持以下用户角色：
- `user`: 普通用户，具有基本搜索和查看权限。
- `admin`: 管理员，具有用户管理、系统配置等高级权限。
- `superuser`: 超级用户，权限与管理员类似。

**如何设置超级用户：**

目前没有前端界面直接设置超级用户。您可以通过以下 SQL 命令在数据库中手动修改现有用户的角色：

```sql
UPDATE users SET role = 'superuser' WHERE username = 'desired_username';
```

请谨慎操作，并确保您了解所做的更改。

### 6. 速率限制

- 使用 Flask-Limiter 限制 API 请求频率
- 防止暴力破解和 DDoS

### 配置建议

**生产环境**：

```bash
export CSRF_ENABLED=true
export FORCE_HSTS=true
export RUN_PASSWORD="your-strong-password"
export RUN_TOKEN="your-strong-token"
```

**开发环境**：

```bash
export CSRF_ENABLED=false
```

## 🐛 常见问题

### 环境变量未配置

启动前必须设置 `RUN_PASSWORD` 和 `RUN_TOKEN`，否则应用无法启动。

### Playwright 安装失败

使用国内镜像：

```bash
export PLAYWRIGHT_DOWNLOAD_HOST=https://npmmirror.com/mirrors/playwright
playwright install chromium
```

### 数据库连接失败

- **SQLite**：检查 `data/` 目录权限
- **MySQL**：检查连接参数和环境变量是否正确

### 端口被占用

修改端口：

```bash
export FLASK_PORT=5001
python backend/app.py
```

### 数据库迁移失败

```bash
# 检查迁移状态
python scripts/manage_migrations.py status

# 手动执行迁移
python scripts/manage_migrations.py up
```

### CSRF 保护导致 API 请求失败

1. **生产环境**：确保前端正确获取和发送 CSRF Token
2. **开发环境**：可临时禁用 `export CSRF_ENABLED=false`
3. **API 测试**：健康检查等端点已自动排除 CSRF 保护

## 📝 开发规范

### 代码提交

- 提交前运行测试：`pytest`
- 确保代码通过类型检查：`mypy backend/`
- 提交信息使用清晰的描述

### 分支管理

- `main`：主分支，稳定版本
- `develop`：开发分支
- `feature/*`：功能分支
- `fix/*`：修复分支

## 📄 许可证

本项目仅供学习和研究使用。

## 👥 贡献

欢迎提交 Issue 和 Pull Request！

---

## ⚠️ 免责声明

**本项目仅用于开发学习目的，请遵守相关网站的使用条款和 robots.txt 协议。**

1. **侵权免责**：如因使用本项目进行商业活动、侵犯他人权益（包括但不限于知识产权、隐私权等）而产生的任何法律后果、经济损失或纠纷，均与开发者无关，开发者不承担任何责任。

2. **使用风险**：使用者需自行承担使用本项目的一切风险和责任，包括但不限于数据安全、系统稳定性、合规性等问题。

3. **无担保**：本项目按"现状"提供，不提供任何明示或暗示的担保，包括但不限于对适销性、特定用途适用性的担保。

4. **遵守法律法规**：使用者应确保其使用行为符合所在国家/地区的法律法规，遵守相关网站的服务条款和使用协议。

**请在使用本项目前仔细阅读并理解本免责声明。使用本项目即表示您已充分理解并同意承担所有相关风险和责任。**
