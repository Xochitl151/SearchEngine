"""
统一日志模块
支持文件和控制台输出，日志轮转
包含日志脱敏、性能监控和日志级别规范

日志级别使用规范：
- DEBUG: 详细的调试信息，通常只在开发时使用
- INFO: 一般信息，记录程序正常运行的关键步骤
- WARNING: 警告信息，程序可以继续运行但可能存在潜在问题
- ERROR: 错误信息，程序遇到错误但可以继续运行
- CRITICAL: 严重错误，程序可能无法继续运行
"""
import json
import logging
import os
import glob
import re
import time
from datetime import datetime, timezone, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Dict, Optional
from collections import defaultdict

STANDARD_LOG_RECORD_FIELDS = {
    'name',
    'msg',
    'args',
    'levelname',
    'levelno',
    'pathname',
    'filename',
    'module',
    'exc_info',
    'exc_text',
    'stack_info',
    'lineno',
    'funcName',
    'created',
    'msecs',
    'relativeCreated',
    'thread',
    'threadName',
    'processName',
    'process',
}

# 敏感信息模式（用于日志脱敏）
SENSITIVE_PATTERNS = [
    (re.compile(r'password["\s:=]+([^\s"\'<>]+)', re.IGNORECASE), r'password="***"'),
    (re.compile(r'pwd["\s:=]+([^\s"\'<>]+)', re.IGNORECASE), r'pwd="***"'),
    (re.compile(r'token["\s:=]+([^\s"\'<>]+)', re.IGNORECASE), r'token="***"'),
    (re.compile(r'secret["\s:=]+([^\s"\'<>]+)', re.IGNORECASE), r'secret="***"'),
    (re.compile(r'api[_-]?key["\s:=]+([^\s"\'<>]+)', re.IGNORECASE), r'api_key="***"'),
    (re.compile(r'authorization["\s:=]+([^\s"\'<>]+)', re.IGNORECASE), r'authorization="***"'),
    (re.compile(r'bearer\s+([a-zA-Z0-9._-]+)', re.IGNORECASE), r'bearer ***'),
    (re.compile(r'([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})'), r'***@***.***'),  # 邮箱脱敏
    (re.compile(r'(\d{3}-\d{4}-\d{4})'), r'***-****-****'),  # 手机号脱敏
    (re.compile(r'(\d{4}\s?\d{4}\s?\d{4}\s?\d{4})'), r'**** **** **** ****'),  # 银行卡号脱敏
]

# 日志性能监控
_log_performance_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
    'count': 0,
    'total_time': 0.0,
    'max_time': 0.0,
    'min_time': float('inf'),
    'last_log_time': None,
})
_performance_lock = None


def _init_performance_lock():
    """初始化性能监控锁"""
    global _performance_lock
    if _performance_lock is None:
        import threading
        _performance_lock = threading.Lock()


def sanitize_log_message(message: str) -> str:
    """
    脱敏日志消息中的敏感信息
    
    Args:
        message: 原始日志消息
        
    Returns:
        str: 脱敏后的日志消息
    """
    if not message:
        return message
    
    sanitized = message
    for pattern, replacement in SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    
    return sanitized


class SanitizedFormatter(logging.Formatter):
    """带脱敏功能的日志格式化器基类"""
    
    def format(self, record: logging.LogRecord) -> str:
        # 对消息进行脱敏处理
        original_msg = record.getMessage()
        sanitized_msg = sanitize_log_message(original_msg)
        
        # 如果消息被修改，更新record
        if sanitized_msg != original_msg:
            record.msg = sanitized_msg
            record.args = ()
        
        return super().format(record)


class StructuredJsonFormatter(SanitizedFormatter):
    """
    将日志记录序列化为 JSON，方便集中式日志平台采集。
    自动脱敏敏感信息。
    """

    def format(self, record: logging.LogRecord) -> str:
        # 先进行脱敏处理
        original_msg = record.getMessage()
        sanitized_msg = sanitize_log_message(original_msg)
        
        log_record = {
            'timestamp': datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': sanitized_msg,
            'pid': record.process,
            'thread': record.threadName,
            'file': record.pathname,
            'line': record.lineno,
        }

        # 附加通过 logger.extra 传入的字段
        for key, value in record.__dict__.items():
            if key in STANDARD_LOG_RECORD_FIELDS or key.startswith('_'):
                continue
            try:
                # 对值也进行脱敏处理
                if isinstance(value, str):
                    value = sanitize_log_message(value)
                json.dumps(value)
                log_record[key] = value
            except TypeError:
                # fallback：无法直接序列化的对象转为字符串
                str_value = repr(value)
                log_record[key] = sanitize_log_message(str_value)

        if record.exc_info:
            exc_text = self.formatException(record.exc_info)
            log_record['exc_info'] = sanitize_log_message(exc_text)

        if record.stack_info:
            stack_text = self.formatStack(record.stack_info)
            log_record['stack'] = sanitize_log_message(stack_text)

        return json.dumps(log_record, ensure_ascii=False)


def cleanup_old_logs(log_dir='logs', retention_days=30):
    """
    清理过旧的日志文件
    
    Args:
        log_dir: 日志目录
        retention_days: 保留天数，默认30天
    """
    deleted_count = 0
    try:
        log_path = Path(log_dir)
        if not log_path.exists():
            return deleted_count
        
        # 计算截止日期
        cutoff_date = datetime.now() - timedelta(days=retention_days)
        cutoff_timestamp = cutoff_date.timestamp()
        
        # 查找所有日志文件
        log_patterns = [
            str(log_path / "spider_*.log"),
            str(log_path / "spider_*.log.*"),  # 轮转的日志文件
            str(log_path / "app_*.log"),
            str(log_path / "app_*.log.*"),
        ]
        
        for pattern in log_patterns:
            for log_file in glob.glob(pattern):
                try:
                    file_path = Path(log_file)
                    # 检查文件修改时间
                    if file_path.stat().st_mtime < cutoff_timestamp:
                        file_path.unlink()
                        deleted_count += 1
                except (OSError, ValueError):
                    # 文件可能已被删除或无法访问，忽略错误
                    pass
    except Exception:
        # 清理失败不应影响应用启动，静默忽略
        pass
    
    return deleted_count


def setup_logging(
    log_dir='logs',
    log_level=None,
    max_bytes=10 * 1024 * 1024,
    backup_count=5,
    structured=None,
    cleanup_retention_days=None
):
    """
    设置日志配置

    Args:
        log_dir: 日志目录
        log_level: 基础日志等级
        max_bytes: 单文件最大体积
        backup_count: 轮转文件数量
        structured: 是否输出结构化(JSON)日志，None 表示跟随环境变量
        cleanup_retention_days: 日志保留天数，None 表示从环境变量读取或使用默认值30天
    """
    # 从环境变量获取日志级别，如果没有指定
    if log_level is None:
        log_level_str = os.getenv('LOG_LEVEL', 'INFO').upper()
        log_level = getattr(logging, log_level_str, logging.INFO)
    elif isinstance(log_level, str):
        # 如果传入的是字符串，转换为logging常量
        log_level = getattr(logging, log_level.upper(), logging.INFO)
    if structured is None:
        # 默认使用普通格式（易读），如需JSON格式可设置 LOG_STRUCTURED=true
        structured = os.getenv('LOG_STRUCTURED', 'false').lower() == 'true'

    # 确保日志目录存在
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    
    # 清理过旧的日志文件（在创建logger之前先清理）
    if cleanup_retention_days is None:
        cleanup_retention_days = int(os.getenv('LOG_RETENTION_DAYS', '30'))
    
    deleted_count = 0
    if cleanup_retention_days > 0:
        deleted_count = cleanup_old_logs(log_dir, cleanup_retention_days)
    
    # 日志文件名：按日期命名
    log_filename = log_path / f"spider_{datetime.now().strftime('%Y%m%d')}.log"
    # 创建格式化器（带脱敏功能）
    if structured:
        formatter = StructuredJsonFormatter()
    else:
        # 普通格式也使用脱敏格式化器
        class SanitizedTextFormatter(SanitizedFormatter):
            def __init__(self):
                super().__init__(
                    '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                    datefmt='%Y-%m-%d %H:%M:%S'
                )
        formatter = SanitizedTextFormatter()
    
    # 创建根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    
    # 清除已有的处理器
    root_logger.handlers.clear()
    
    # 文件处理器（带轮转）
    file_handler = RotatingFileHandler(
        log_filename,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)
    
    # 控制台处理器（使用 stdout 而不是 stderr，避免与 onnxruntime 输出冲突）
    import sys
    
    # 安全的控制台处理器，自动处理编码错误
    class SafeConsoleHandler(logging.StreamHandler):
        """安全的控制台处理器，处理编码错误"""
        def emit(self, record):
            try:
                super().emit(record)
            except UnicodeEncodeError:
                # 如果编码失败，尝试移除或替换无法编码的字符
                try:
                    msg = self.format(record)
                    # 使用 errors='replace' 替换无法编码的字符，但保留原始内容
                    safe_msg = msg.encode('utf-8', errors='replace').decode('utf-8', errors='replace')
                    stream = self.stream
                    stream.write(safe_msg + self.terminator)
                    self.flush()
                except Exception:
                    # 如果还是失败，静默忽略（文件日志已经记录了）
                    pass
    
    console_handler = SafeConsoleHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    
    # 添加处理器
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    
    # 添加性能监控处理器（如果启用）
    enable_performance_monitoring = os.getenv('LOG_PERFORMANCE_MONITORING', 'false').lower() == 'true'
    if enable_performance_monitoring:
        performance_handler = PerformanceMonitoringHandler(
            warning_threshold_ms=float(os.getenv('LOG_PERFORMANCE_THRESHOLD_MS', '1000.0')),
            max_logs_per_second=int(os.getenv('LOG_MAX_LOGS_PER_SECOND', '100'))
        )
        performance_handler.setLevel(logging.DEBUG)  # 监控所有级别的日志
        root_logger.addHandler(performance_handler)
    
    # 记录清理结果（如果清理了文件）
    if deleted_count > 0:
        root_logger.info(f"已清理 {deleted_count} 个超过 {cleanup_retention_days} 天的旧日志文件")
    
    return root_logger


def get_logger(name=None):
    """
    获取日志记录器
    
    Args:
        name: 日志记录器名称，默认为调用模块名
        
    Returns:
        Logger实例
    """
    if name is None:
        import inspect
        frame = inspect.currentframe().f_back
        name = frame.f_globals.get('__name__', 'root')
    
    logger = logging.getLogger(name)
    return logger


def get_log_performance_stats() -> Dict[str, Dict[str, Any]]:
    """
    获取日志性能统计信息
    
    Returns:
        Dict: 日志性能统计字典
    """
    _init_performance_lock()
    with _performance_lock:
        return dict(_log_performance_stats)


def reset_log_performance_stats():
    """重置日志性能统计"""
    _init_performance_lock()
    with _performance_lock:
        _log_performance_stats.clear()


class PerformanceMonitoringHandler(logging.Handler):
    """日志性能监控处理器"""
    
    def __init__(self, warning_threshold_ms: float = 1000.0, max_logs_per_second: int = 100):
        """
        初始化性能监控处理器
        
        Args:
            warning_threshold_ms: 日志记录警告阈值（毫秒），超过此值会记录警告
            max_logs_per_second: 每秒最大日志数，超过会记录警告
        """
        super().__init__()
        self.warning_threshold_ms = warning_threshold_ms
        self.max_logs_per_second = max_logs_per_second
        self.log_timestamps: list = []
        _init_performance_lock()
    
    def emit(self, record: logging.LogRecord):
        """记录日志性能"""
        try:
            current_time = time.time()
            
            # 清理过旧的记录（只保留最近1秒的记录）
            with _performance_lock:
                self.log_timestamps = [ts for ts in self.log_timestamps if current_time - ts < 1.0]
                self.log_timestamps.append(current_time)
                
                # 检查日志频率
                if len(self.log_timestamps) > self.max_logs_per_second:
                    logger = logging.getLogger('performance')
                    logger.warning(
                        f"日志频率过高: {len(self.log_timestamps)} 条/秒 "
                        f"(阈值: {self.max_logs_per_second} 条/秒)"
                    )
                
                # 更新统计信息
                logger_name = record.name
                stats = _log_performance_stats[logger_name]
                stats['count'] += 1
                stats['last_log_time'] = datetime.fromtimestamp(current_time).isoformat()
        except Exception:
            # 性能监控不应影响正常日志记录
            pass

