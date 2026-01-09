# ============================================================================
# 多阶段构建 Dockerfile
# 阶段1：构建阶段（安装依赖和浏览器）
# ============================================================================
FROM python:3.8-slim AS builder

# 设置工作目录
WORKDIR /build

# 安装构建依赖（仅在此阶段需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# 先复制依赖文件（利用Docker层缓存）
COPY requirements.txt .

# 安装 Python 依赖到临时目录（减小最终镜像体积）
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --user -r requirements.txt

# 安装 Playwright 浏览器（如果需要爬虫 2 和 5）
RUN pip install --no-cache-dir playwright && \
    playwright install-deps chromium || true && \
    playwright install chromium || true

# ============================================================================
# 阶段2：运行时阶段（最终镜像）
# ============================================================================
FROM python:3.8-slim

# 设置工作目录
WORKDIR /app

# 安装运行时依赖（最小化）
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Playwright 运行所需的基础库
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    && rm -rf /var/lib/apt/lists/*

# 从构建阶段复制已安装的 Python 包
COPY --from=builder /root/.local /root/.local

# 从构建阶段复制 Playwright 浏览器
COPY --from=builder /root/.cache/ms-playwright /root/.cache/ms-playwright

# 确保本地安装的包在 PATH 中
ENV PATH=/root/.local/bin:$PATH

# 复制应用代码（最后复制，利用层缓存）
COPY . .

# 创建必要的目录
RUN mkdir -p data logs outputs static/css static/js templates

# 暴露端口
EXPOSE 5000

# 健康检查（使用 curl 或 wget，如果没有则使用 Python）
# 优先尝试使用 curl，如果没有则使用 Python urllib
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/health', timeout=5).read()" || exit 1

# 启动应用
CMD ["python", "backend/app.py"]
