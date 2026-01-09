"""
配置验证模块
提供输入验证和清理功能（作为 ValidationService 的包装器，保持向后兼容）
"""
from services.validation_service import ValidationService

# 创建全局验证服务实例
_validation_service = ValidationService()


def validate_and_sanitize_sort_field(sort_by: str) -> str:
    """
    验证和清理排序字段（使用白名单防止SQL注入）
    
    Args:
        sort_by: 用户输入的排序字段
    
    Returns:
        str: 验证后的安全排序字段
    """
    return _validation_service.validate_and_sanitize_sort_field(sort_by)


def validate_and_sanitize_sort_order(order: str) -> str:
    """
    验证和清理排序方向（使用白名单防止SQL注入）
    
    Args:
        order: 用户输入的排序方向
    
    Returns:
        str: 验证后的安全排序方向
    """
    return _validation_service.validate_and_sanitize_sort_order(order)


def validate_and_sanitize_keyword(keyword: str) -> str:
    """
    验证和清理搜索关键词
    
    注意：此函数仅用于输入验证和长度限制，不进行SQL注入防护。
    SQL注入防护完全依赖参数化查询，不依赖字符串清理。
    
    Args:
        keyword: 用户输入的关键词
    
    Returns:
        str: 验证后的关键词（仅限制长度，不修改内容）
    """
    return _validation_service.validate_and_sanitize_keyword(keyword)


def validate_and_sanitize_source(source: str) -> str:
    """
    验证和清理来源名称
    
    Args:
        source: 用户输入的来源名称
    
    Returns:
        str: 清理后的安全来源名称
    """
    return _validation_service.validate_and_sanitize_source(source)


def validate_pagination_params(page: int, per_page: int) -> tuple:
    """
    验证分页参数
    
    Args:
        page: 页码
        per_page: 每页数量
    
    Returns:
        tuple: (验证后的页码, 验证后的每页数量)
    """
    return _validation_service.validate_pagination_params(page, per_page)


def validate_date_format(date_str: str) -> str:
    """
    验证日期格式（YYYY-MM-DD）
    
    Args:
        date_str: 日期字符串
    
    Returns:
        str: 验证后的日期字符串，如果无效返回空字符串
    """
    return _validation_service.validate_date_format(date_str)

