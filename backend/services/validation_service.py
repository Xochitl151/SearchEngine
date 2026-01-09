"""
输入验证服务
提供统一的输入验证和清理功能
"""
from typing import Tuple
from datetime import datetime
from config import get_app_config


class ValidationService:
    """输入验证服务类"""
    
    def __init__(self):
        self.config = get_app_config()
    
    def validate_and_sanitize_sort_field(self, sort_by: str) -> str:
        """
        验证和清理排序字段（使用白名单防止SQL注入）
        
        Args:
            sort_by: 用户输入的排序字段
        
        Returns:
            str: 验证后的安全排序字段
        """
        return self.config.security.allowed_sort_fields.get(sort_by, 'time')
    
    def validate_and_sanitize_sort_order(self, order: str) -> str:
        """
        验证和清理排序方向（使用白名单防止SQL注入）
        
        Args:
            order: 用户输入的排序方向
        
        Returns:
            str: 验证后的安全排序方向
        """
        order_lower = order.lower()
        return order_lower if order_lower in self.config.security.allowed_sort_orders else 'desc'
    
    def validate_and_sanitize_keyword(self, keyword: str) -> str:
        """
        验证和清理搜索关键词
        
        注意：此函数仅用于输入验证和长度限制，不进行SQL注入防护。
        SQL注入防护完全依赖参数化查询，不依赖字符串清理。
        
        Args:
            keyword: 用户输入的关键词
        
        Returns:
            str: 验证后的关键词（仅限制长度，不修改内容）
        """
        if not keyword:
            return ''
        
        keyword = keyword.strip()
        
        # 限制长度（防止过长的输入导致性能问题）
        if len(keyword) > self.config.security.max_keyword_length:
            keyword = keyword[:self.config.security.max_keyword_length]
        
        return keyword
    
    def validate_and_sanitize_source(self, source: str) -> str:
        """
        验证和清理来源名称
        
        Args:
            source: 用户输入的来源名称
        
        Returns:
            str: 清理后的安全来源名称
        """
        if not source:
            return ''
        
        source = source.strip()
        
        # 限制长度
        if len(source) > self.config.security.max_source_length:
            source = source[:self.config.security.max_source_length]
        
        # 移除危险字符
        dangerous_chars = [';', '--', '/*', '*/']
        for char in dangerous_chars:
            source = source.replace(char, '')
        
        return source
    
    def validate_pagination_params(self, page: int, per_page: int) -> Tuple[int, int]:
        """
        验证分页参数
        
        Args:
            page: 页码
            per_page: 每页数量
        
        Returns:
            Tuple[int, int]: (验证后的页码, 验证后的每页数量)
        """
        # 确保页码为正整数
        try:
            page = int(page)
            if page < 1:
                page = 1
        except (ValueError, TypeError):
            page = 1
        
        # 确保每页数量在合理范围内
        try:
            per_page = int(per_page)
            if per_page < self.config.security.min_page_size:
                per_page = self.config.security.default_page_size
            elif per_page > self.config.security.max_page_size:
                per_page = self.config.security.max_page_size
        except (ValueError, TypeError):
            per_page = self.config.security.default_page_size
        
        return page, per_page
    
    def validate_date_format(self, date_str: str) -> str:
        """
        验证日期格式（YYYY-MM-DD）
        
        Args:
            date_str: 日期字符串
        
        Returns:
            str: 验证后的日期字符串，如果无效返回空字符串
        """
        if not date_str:
            return ''
        
        date_str = date_str.strip()
        
        # 验证日期格式
        try:
            datetime.strptime(date_str, '%Y-%m-%d')
            return date_str
        except ValueError:
            return ''

