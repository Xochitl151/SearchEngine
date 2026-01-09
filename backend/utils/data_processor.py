"""
统一数据处理工具模块
功能：数据验证、清洗、去重
"""
import re
import hashlib
from typing import List, Dict, Any, Optional, Set
from urllib.parse import urlparse, urlunparse, quote, unquote
from datetime import datetime

from utils.logger import get_logger

logger = get_logger(__name__)


# ==================== 数据验证 ====================

def extract_date_from_title_or_url(item: Dict[str, Any]) -> str:
    """
    从标题或 URL 中尝试提取日期
    
    Args:
        item: 数据项字典
    
    Returns:
        str: 提取到的日期字符串，如果未提取到则返回空字符串
    """
    # 从标题中提取日期（格式：YYYY年MM月DD日、YYYY-MM-DD等）
    title = str(item.get('title', '')).strip()
    url = str(item.get('url', '')).strip()
    
    # 尝试多种日期格式的正则表达式
    date_patterns = [
        r'(\d{4})[年\-/\.](\d{1,2})[月\-/\.](\d{1,2})[日]?',  # 2024年10月11日 或 2024-10-11
        r'(\d{4})(\d{2})(\d{2})',  # 20241011
    ]
    
    for pattern in date_patterns:
        # 先尝试从标题提取
        match = re.search(pattern, title)
        if match:
            try:
                if len(match.groups()) == 3:
                    year, month, day = match.groups()
                    dt = datetime(int(year), int(month), int(day))
                    return dt.strftime('%Y-%m-%d')
            except (ValueError, TypeError):
                continue
        
        # 再尝试从 URL 提取
        match = re.search(pattern, url)
        if match:
            try:
                if len(match.groups()) == 3:
                    year, month, day = match.groups()
                    dt = datetime(int(year), int(month), int(day))
                    return dt.strftime('%Y-%m-%d')
            except (ValueError, TypeError):
                continue
    
    return ""


def extract_date_with_regex(time_str: str) -> Optional[str]:
    """
    使用正则表达式从时间字符串中提取日期
    
    Args:
        time_str: 时间字符串
    
    Returns:
        str: 提取到的日期字符串（YYYY-MM-DD格式），如果未提取到则返回 None
    """
    if not time_str:
        return None
    
    # 尝试多种日期格式的正则表达式
    date_patterns = [
        r'(\d{4})[年\-/\.](\d{1,2})[月\-/\.](\d{1,2})[日]?',  # 2024年10月11日 或 2024-10-11
        r'(\d{4})(\d{2})(\d{2})',  # 20241011
    ]
    
    for pattern in date_patterns:
        match = re.search(pattern, time_str)
        if match:
            try:
                if len(match.groups()) == 3:
                    year, month, day = match.groups()
                    dt = datetime(int(year), int(month), int(day))
                    return dt.strftime('%Y-%m-%d')
            except (ValueError, TypeError):
                continue
    
    return None


def validate_data_item(item: Dict[str, Any]) -> tuple[bool, str]:
    """
    验证单个数据项是否符合要求
    
    Args:
        item: 数据项字典
    
    Returns:
        tuple: (是否有效, 错误信息)
    """
    # 检查必需字段
    required_fields = ['title', 'url', 'time']
    for field in required_fields:
        if field not in item:
            return False, f"缺少必需字段: {field}"
        if not item[field] or not str(item[field]).strip():
            return False, f"字段 {field} 为空"
    
    # 验证标题
    title = str(item['title']).strip()
    if len(title) < 3:
        return False, f"标题过短: {title[:20]}"
    if len(title) > 500:
        return False, f"标题过长: {len(title)} 字符"
    
    # 验证URL
    url = str(item['url']).strip()
    if not url.startswith(('http://', 'https://')):
        return False, f"URL格式无效: {url[:50]}"
    if len(url) > 1000:
        return False, f"URL过长: {len(url)} 字符"
    
    # 验证时间格式
    time_str = str(item['time']).strip()
    
    # 如果日期是"未提取"或无效，尝试从标题或 URL 中提取
    if time_str in ('未提取', '未知', '无', ''):
        extracted_date = extract_date_from_title_or_url(item)
        if extracted_date:
            time_str = extracted_date
            item['time'] = time_str  # 更新 item 中的 time 字段
    
    # 支持多种日期格式
    date_formats = [
        '%Y-%m-%d',
        '%Y/%m/%d',
        '%Y.%m.%d',
        '%Y-%m-%d %H:%M:%S',
        '%Y/%m/%d %H:%M:%S',
    ]
    valid_date = False
    for fmt in date_formats:
        try:
            datetime.strptime(time_str, fmt)
            valid_date = True
            # 如果原始格式不是标准格式，更新为标准格式
            if fmt != '%Y-%m-%d' and not time_str.startswith(datetime.now().strftime('%Y-%m-%d')[:4]):
                item['time'] = datetime.strptime(time_str, fmt).strftime('%Y-%m-%d')
            break
        except ValueError:
            continue
    
    # 如果仍然无效，尝试使用正则表达式提取日期
    if not valid_date:
        extracted_date = extract_date_with_regex(time_str)
        if extracted_date is not None:
            time_str = extracted_date
            item['time'] = extracted_date  # 更新 item 中的 time 字段
            valid_date = True
    
    # 如果仍然无效，使用当前日期作为默认值（避免丢失数据）
    if not valid_date:
        logger.warning(f"日期格式无效或未提取: {time_str}，使用当前日期作为默认值")
        time_str = datetime.now().strftime('%Y-%m-%d')
        # 更新 item 中的 time 字段
        item['time'] = time_str
        valid_date = True
    
    return True, ""


def validate_data_list(data: List[Dict[str, Any]]) -> tuple[List[Dict[str, Any]], int]:
    """
    验证数据列表，返回有效数据和无效数据数量
    
    Args:
        data: 数据列表
    
    Returns:
        tuple: (有效数据列表, 无效数据数量)
    """
    valid_data = []
    invalid_count = 0
    
    for idx, item in enumerate(data):
        is_valid, error_msg = validate_data_item(item)
        if is_valid:
            valid_data.append(item)
        else:
            invalid_count += 1
            logger.warning(f"数据项 {idx+1} 验证失败: {error_msg}")
            if 'title' in item:
                logger.warning(f"  标题: {str(item.get('title', ''))[:50]}")
    
    if invalid_count > 0:
        logger.warning(f"数据验证完成: 有效 {len(valid_data)} 条，无效 {invalid_count} 条")
    
    return valid_data, invalid_count


# ==================== 数据清洗 ====================

def clean_title(title: str) -> str:
    """
    清洗标题：去除无效字符、多余空格、控制字符
    
    Args:
        title: 原始标题
    
    Returns:
        str: 清洗后的标题
    """
    if not title:
        return ""
    
    # 转换为字符串并去除首尾空格
    title = str(title).strip()
    
    # 去除控制字符（保留换行符和制表符，但最终会替换为空格）
    title = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', title)
    
    # 替换多个连续空格为单个空格
    title = re.sub(r'\s+', ' ', title)
    
    # 去除首尾空格
    title = title.strip()
    
    # 限制长度（防止过长）
    if len(title) > 500:
        title = title[:500] + "..."
        logger.warning(f"标题过长，已截断: {len(title)} 字符")
    
    return title


def clean_url(url: str) -> str:
    """
    清洗URL：规范化URL格式，去除无效字符
    
    Args:
        url: 原始URL
    
    Returns:
        str: 清洗后的URL
    """
    if not url:
        return ""
    
    url = str(url).strip()
    
    # 去除控制字符
    url = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', url)
    
    # 确保URL以http://或https://开头
    if not url.startswith(('http://', 'https://')):
        # 尝试修复常见问题
        if url.startswith('//'):
            url = 'https:' + url
        elif url.startswith('/'):
            logger.warning(f"相对URL，无法修复: {url[:50]}")
        else:
            url = 'https://' + url
    
    # 解析并重新构建URL（规范化）
    try:
        parsed = urlparse(url)
        # 重新编码路径和查询参数
        clean_path = quote(unquote(parsed.path), safe='/')
        clean_query = quote(unquote(parsed.query), safe='=&?')
        clean_url = urlunparse((
            parsed.scheme,
            parsed.netloc,
            clean_path,
            parsed.params,
            clean_query,
            parsed.fragment
        ))
        return clean_url
    except Exception as e:
        logger.warning(f"URL解析失败: {url[:50]}, 错误: {e}")
        return url  # 返回原始URL


def clean_time(time_str: str) -> str:
    """
    清洗时间：规范化日期格式为 YYYY-MM-DD
    
    Args:
        time_str: 原始时间字符串
    
    Returns:
        str: 规范化后的时间字符串 (YYYY-MM-DD)
    """
    if not time_str:
        return ""
    
    time_str = str(time_str).strip()
    
    # 尝试解析多种日期格式
    date_formats = [
        '%Y-%m-%d',
        '%Y/%m/%d',
        '%Y.%m.%d',
        '%Y-%m-%d %H:%M:%S',
        '%Y/%m/%d %H:%M:%S',
        '%Y年%m月%d日',
    ]
    
    for fmt in date_formats:
        try:
            dt = datetime.strptime(time_str, fmt)
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            continue
    
    # 如果所有格式都失败，尝试提取日期部分
    match = re.search(r'(\d{4})[-\/\.](\d{1,2})[-\/\.](\d{1,2})', time_str)
    if match:
        year, month, day = match.groups()
        try:
            dt = datetime(int(year), int(month), int(day))
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            pass
    
    logger.warning(f"无法解析日期格式: {time_str}")
    return time_str  # 返回原始值


def clean_data_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """
    清洗单个数据项的所有字段
    
    Args:
        item: 原始数据项
    
    Returns:
        Dict: 清洗后的数据项
    """
    cleaned = {}
    
    # 清洗必需字段
    if 'title' in item:
        cleaned['title'] = clean_title(item['title'])
    if 'url' in item:
        cleaned['url'] = clean_url(item['url'])
    if 'time' in item:
        cleaned['time'] = clean_time(item['time'])
    
    # 清洗可选字段
    if 'source' in item:
        source = str(item['source']).strip()
        # 去除控制字符
        source = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', source)
        cleaned['source'] = source[:100] if len(source) > 100 else source
    
    if 'keyword' in item:
        keyword = str(item['keyword']).strip()
        keyword = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', keyword)
        cleaned['keyword'] = keyword[:50] if len(keyword) > 50 else keyword
    
    return cleaned


def clean_data_list(data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    清洗数据列表中的所有项
    
    Args:
        data: 原始数据列表
    
    Returns:
        List: 清洗后的数据列表
    """
    cleaned_data = []
    for item in data:
        cleaned_item = clean_data_item(item)
        cleaned_data.append(cleaned_item)
    
    return cleaned_data


# ==================== 数据去重 ====================

def generate_url_hash(url: str) -> str:
    """
    生成URL的哈希值（用于去重）
    
    Args:
        url: URL字符串
    
    Returns:
        str: URL的MD5哈希值
    """
    # 规范化URL（去除协议、www、末尾斜杠等）
    normalized = url.lower().strip()
    
    # 去除末尾斜杠
    if normalized.endswith('/'):
        normalized = normalized[:-1]
    
    # 去除协议（统一比较）
    normalized = re.sub(r'^https?://', '', normalized)
    
    # 去除www前缀（统一比较）
    normalized = re.sub(r'^www\.', '', normalized)
    
    # 生成MD5哈希
    return hashlib.md5(normalized.encode('utf-8')).hexdigest()


def deduplicate_by_url(data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    基于URL去重（使用URL哈希）
    
    Args:
        data: 数据列表
    
    Returns:
        List: 去重后的数据列表
    """
    seen_hashes: Set[str] = set()
    unique_data = []
    duplicate_count = 0
    
    for item in data:
        if 'url' not in item:
            continue
        
        url_hash = generate_url_hash(item['url'])
        
        if url_hash not in seen_hashes:
            seen_hashes.add(url_hash)
            unique_data.append(item)
        else:
            duplicate_count += 1
    
    if duplicate_count > 0:
        logger.info(f"去重完成: 原始 {len(data)} 条，去重后 {len(unique_data)} 条，重复 {duplicate_count} 条")
    
    return unique_data


def deduplicate_by_title_url(data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    基于标题+URL去重（更严格）
    
    Args:
        data: 数据列表
    
    Returns:
        List: 去重后的数据列表
    """
    seen_keys: Set[tuple] = set()
    unique_data = []
    duplicate_count = 0
    
    for item in data:
        if 'title' not in item or 'url' not in item:
            continue
        
        # 使用标题和URL的组合作为唯一键
        title = str(item['title']).strip().lower()[:100]  # 限制长度并转小写
        url_hash = generate_url_hash(item['url'])
        key = (title, url_hash)
        
        if key not in seen_keys:
            seen_keys.add(key)
            unique_data.append(item)
        else:
            duplicate_count += 1
    
    if duplicate_count > 0:
        logger.info(f"去重完成（标题+URL）: 原始 {len(data)} 条，去重后 {len(unique_data)} 条，重复 {duplicate_count} 条")
    
    return unique_data


# ==================== 统一处理流程 ====================

def process_data(data: List[Dict[str, Any]], 
                 validate: bool = True,
                 clean: bool = True,
                 deduplicate: bool = True,
                 deduplicate_method: str = 'url') -> List[Dict[str, Any]]:
    """
    统一数据处理流程：验证 -> 清洗 -> 去重
    
    Args:
        data: 原始数据列表
        validate: 是否验证数据
        clean: 是否清洗数据
        deduplicate: 是否去重
        deduplicate_method: 去重方法 ('url' 或 'title_url')
    
    Returns:
        List: 处理后的数据列表
    """
    processed_data = data.copy()
    original_count = len(processed_data)
    
    # 步骤1: 数据验证
    if validate:
        processed_data, invalid_count = validate_data_list(processed_data)
        if invalid_count > 0:
            logger.warning(f"数据验证: 移除了 {invalid_count} 条无效数据")
    
    # 步骤2: 数据清洗
    if clean:
        processed_data = clean_data_list(processed_data)
        logger.info(f"数据清洗完成: {len(processed_data)} 条")
    
    # 步骤3: 数据去重
    if deduplicate:
        if deduplicate_method == 'title_url':
            processed_data = deduplicate_by_title_url(processed_data)
        else:
            processed_data = deduplicate_by_url(processed_data)
    
    final_count = len(processed_data)
    if original_count != final_count:
        logger.info(f"数据处理完成: 原始 {original_count} 条 -> 最终 {final_count} 条")
    
    return processed_data

