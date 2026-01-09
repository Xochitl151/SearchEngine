"""
公共工具函数
提供项目中重复使用的工具函数
"""
from typing import Any, Optional, Dict
from datetime import datetime, timezone, timedelta


def safe_row_to_dict(row: Any, cursor: Any = None) -> Optional[Dict[str, Any]]:
    """
    将数据库行转换为字典，兼容不同游标类型
    
    Args:
        row: 数据库查询结果行（可能是元组、字典、Row对象等）
        cursor: 数据库游标对象（可选，用于获取列名）
    
    Returns:
        字典格式的行数据，如果row为None则返回None
    """
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    try:
        return dict(row)
    except Exception:
        pass
    
    columns = []
    if cursor and getattr(cursor, 'description', None):
        columns = [desc[0] for desc in cursor.description]
    if not columns and hasattr(row, '__len__'):
        columns = [f'col_{idx}' for idx in range(len(row))]
    
    return {str(columns[idx] if idx < len(columns) else idx): row[idx] for idx in range(len(row))}


def extract_first_value(result: Any, default: Any = None) -> Any:
    """
    提取查询结果中的第一个值
    
    用于处理 COUNT(*) 等单值查询结果，兼容不同的返回格式
    
    Args:
        result: 查询结果（可能是元组、字典、Row对象等）
        default: 默认值（当result为None或无法提取时返回）
    
    Returns:
        提取的第一个值，如果无法提取则返回default
    """
    if result is None:
        return default
    if isinstance(result, dict):
        try:
            return next(iter(result.values()))
        except StopIteration:
            return default
    try:
        return result[0]
    except (IndexError, TypeError):
        return default


def get_china_time() -> datetime:
    """
    获取中国时区（UTC+8）的当前时间
    
    用于统一时区处理，避免系统时区与数据库时区不一致的问题
    
    Returns:
        datetime: 中国时区的当前时间对象
    """
    china_tz = timezone(timedelta(hours=8))
    return datetime.now(china_tz)


def get_china_time_str(format_str: str = '%Y-%m-%d %H:%M:%S') -> str:
    """
    获取中国时区（UTC+8）的当前时间字符串
    
    用于统一时区处理，避免系统时区与数据库时区不一致的问题
    
    Args:
        format_str: 时间格式字符串，默认为 '%Y-%m-%d %H:%M:%S'
    
    Returns:
        str: 格式化后的时间字符串
    """
    return get_china_time().strftime(format_str)

