"""
代理池管理模块
功能：管理多个代理，自动切换失效代理，健康检查
"""
import time
import random
from typing import List, Dict, Optional, Callable
from urllib.parse import urlparse
import logging

import requests

logger = logging.getLogger(__name__)

SUPPORTED_PROXY_SCHEMES = ('http://', 'https://', 'socks4://', 'socks5://')


class ProxyPool:
    """
    代理池管理器
    
    功能：
    1. 管理多个代理配置
    2. 自动切换失效代理
    3. 代理健康检查
    4. 代理轮询和随机选择
    """
    
    def __init__(
        self,
        proxies: Optional[List[Dict[str, str]]] = None,
        loader: Optional[Callable[[], List[Dict[str, str]]]] = None,
        refresh_interval: int = 300,
    ):
        """
        初始化代理池
        
        Args:
            proxies: 代理列表，格式：[{'url': 'http://ip:port', 'username': '', 'password': ''}, ...]
            loader: 动态加载代理的回调函数
            refresh_interval: 动态代理刷新间隔（秒）
        """
        self.proxies: List[Dict[str, Dict]] = []
        self.current_index = 0
        self.failed_proxies: set = set()  # 记录失败的代理索引
        self.proxy_stats: Dict[int, Dict] = {}  # 代理统计信息
        self.proxy_urls: set = set()
        self.loader = loader
        self.refresh_interval = max(refresh_interval, 30)
        self.last_loader_at: float = 0.0
        
        if proxies:
            for proxy in proxies:
                self.add_proxy(proxy)
        # 如果没有预置代理但提供了 loader，立即尝试拉取一批
        if not self.proxies and self.loader:
            self._load_from_loader(force=True)
    
    def add_proxy(self, proxy: Dict[str, str]):
        """
        添加代理到池中
        
        Args:
            proxy: 代理配置 {'url': 'http://ip:port', 'username': '', 'password': ''}
        """
        if not proxy or not proxy.get('url'):
            return
        
        proxy_url = proxy['url'].strip()
        if not proxy_url:
            return
        if proxy_url in self.proxy_urls:
            return
        
        proxy_config = {
            'url': proxy_url,
            'username': proxy.get('username', '') or None,
            'password': proxy.get('password', '') or None,
            'last_failed_time': None,
            'failure_count': 0,
            'success_count': 0,
            'last_success_time': None
        }
        
        self.proxies.append(proxy_config)
        self.proxy_urls.add(proxy_url)
        index = len(self.proxies) - 1
        self.proxy_stats[index] = {
            'total_requests': 0,
            'success_requests': 0,
            'failed_requests': 0
        }
        
        logger.info(f"添加代理到池中: {proxy_url}")
    
    def _load_from_loader(self, force: bool = False):
        """通过 loader 动态拉取代理"""
        if not self.loader:
            return
        now = time.time()
        if not force and (now - self.last_loader_at) < self.refresh_interval:
            return
        try:
            fetched = self.loader() or []
        except Exception as e:
            logger.error(f"动态拉取代理失败: {e}")
            self.last_loader_at = now
            return
        added = 0
        for item in fetched:
            if isinstance(item, str):
                proxy_dict = {'url': item.strip()}
            elif isinstance(item, dict):
                proxy_dict = item
            else:
                continue
            normalized = normalize_proxy_url(proxy_dict.get('url'))
            if not normalized:
                continue
            proxy_dict['url'] = normalized
            before_count = len(self.proxies)
            self.add_proxy(proxy_dict)
            if len(self.proxies) > before_count:
                added += 1
        self.last_loader_at = now
        if added > 0:
            logger.info(f"动态拉取代理成功，新增 {added} 个代理")
        else:
            logger.warning("动态拉取代理完成，但没有新增可用代理")
    
    def get_proxy(self, strategy: str = 'round_robin') -> Optional[Dict]:
        """
        获取可用代理
        
        Args:
            strategy: 选择策略 ('round_robin', 'random', 'best')
        
        Returns:
            代理配置字典，如果没有可用代理返回None
        """
        self._load_from_loader(force=False)
        if not self.proxies:
            self._load_from_loader(force=True)
        if not self.proxies:
            return None
        
        # 过滤掉失败的代理（如果失败时间超过5分钟，重新启用）
        available_indices = []
        current_time = time.time()
        
        for i, proxy in enumerate(self.proxies):
            if i in self.failed_proxies:
                # 检查是否可以重新启用（失败超过5分钟）
                if proxy['last_failed_time']:
                    if current_time - proxy['last_failed_time'] > 300:  # 5分钟
                        logger.info(f"重新启用代理 {i}: {proxy['url']}")
                        self.failed_proxies.discard(i)
                        proxy['failure_count'] = 0
                    else:
                        continue  # 仍然标记为失败
            available_indices.append(i)
        
        if not available_indices:
            # 所有代理都失败了，重置失败列表
            logger.warning("所有代理都失败，重置失败列表")
            self.failed_proxies.clear()
            available_indices = list(range(len(self.proxies)))
            if not available_indices:
                # 尝试重新拉取
                self._load_from_loader(force=True)
                available_indices = list(range(len(self.proxies)))
        
        if not available_indices:
            return None
        
        # 根据策略选择代理
        if strategy == 'random':
            index = random.choice(available_indices)
        elif strategy == 'best':
            # 选择成功率最高的代理
            best_index = available_indices[0]
            best_success_rate = 0
            for i in available_indices:
                stats = self.proxy_stats[i]
                if stats['total_requests'] > 0:
                    success_rate = stats['success_requests'] / stats['total_requests']
                    if success_rate > best_success_rate:
                        best_success_rate = success_rate
                        best_index = i
            index = best_index
        else:  # round_robin
            # 从可用代理中选择下一个
            available_proxies = [i for i in available_indices if i >= self.current_index]
            if available_proxies:
                index = min(available_proxies)
            else:
                index = min(available_indices)
            self.current_index = (index + 1) % len(self.proxies)
        
        return {
            'url': self.proxies[index]['url'],
            'username': self.proxies[index]['username'],
            'password': self.proxies[index]['password'],
            '_pool_index': index  # 内部使用，用于记录统计
        }
    
    def mark_success(self, proxy_index: int):
        """
        标记代理成功
        
        Args:
            proxy_index: 代理索引（从get_proxy返回的配置中获取）
        """
        if proxy_index is None or proxy_index >= len(self.proxies):
            return
        
        proxy = self.proxies[proxy_index]
        proxy['success_count'] += 1
        proxy['last_success_time'] = time.time()
        proxy['failure_count'] = 0  # 重置失败计数
        
        if proxy_index in self.failed_proxies:
            self.failed_proxies.discard(proxy_index)
            logger.info(f"代理 {proxy_index} 恢复可用: {proxy['url']}")
        
        if proxy_index in self.proxy_stats:
            self.proxy_stats[proxy_index]['total_requests'] += 1
            self.proxy_stats[proxy_index]['success_requests'] += 1
    
    def mark_failed(self, proxy_index: int, permanent: bool = False):
        """
        标记代理失败
        
        Args:
            proxy_index: 代理索引
            permanent: 是否永久标记为失败（默认False，5分钟后自动恢复）
        """
        if proxy_index is None or proxy_index >= len(self.proxies):
            return
        
        proxy = self.proxies[proxy_index]
        proxy['failure_count'] += 1
        proxy['last_failed_time'] = time.time()
        
        if proxy_index in self.proxy_stats:
            self.proxy_stats[proxy_index]['total_requests'] += 1
            self.proxy_stats[proxy_index]['failed_requests'] += 1
        
        # 如果失败次数超过3次，标记为失败
        if proxy['failure_count'] >= 3 or permanent:
            self.failed_proxies.add(proxy_index)
            logger.warning(f"标记代理 {proxy_index} 为失败: {proxy['url']} (失败次数: {proxy['failure_count']})")
    
    def get_stats(self) -> Dict:
        """
        获取代理池统计信息
        
        Returns:
            统计信息字典
        """
        total_proxies = len(self.proxies)
        available_proxies = total_proxies - len(self.failed_proxies)
        
        stats = {
            'total_proxies': total_proxies,
            'available_proxies': available_proxies,
            'failed_proxies': len(self.failed_proxies),
            'proxy_details': []
        }
        
        for i, proxy in enumerate(self.proxies):
            proxy_stat = self.proxy_stats.get(i, {})
            total_req = proxy_stat.get('total_requests', 0)
            success_req = proxy_stat.get('success_requests', 0)
            success_rate = (success_req / total_req * 100) if total_req > 0 else 0
            
            stats['proxy_details'].append({
                'index': i,
                'url': proxy['url'],
                'status': 'available' if i not in self.failed_proxies else 'failed',
                'success_rate': f"{success_rate:.1f}%",
                'total_requests': total_req,
                'success_requests': success_req,
                'failed_requests': proxy_stat.get('failed_requests', 0),
                'failure_count': proxy['failure_count']
            })
        
        return stats


def normalize_proxy_url(proxy_url: str, default_scheme: str = 'http') -> Optional[str]:
    """确保代理URL包含协议前缀"""
    if not proxy_url:
        return None
    proxy_url = proxy_url.strip()
    if not proxy_url:
        return None
    lower = proxy_url.lower()
    if not lower.startswith(SUPPORTED_PROXY_SCHEMES):
        proxy_url = f"{default_scheme}://{proxy_url}"
    return proxy_url


def fetch_proxies_from_api(
    api_url: str,
    *,
    default_scheme: str = 'http',
    limit: Optional[int] = None,
    timeout: int = 10,
) -> List[Dict[str, str]]:
    """
    从远程API拉取代理列表
    """
    if not api_url:
        return []
    try:
        resp = requests.get(api_url, timeout=timeout)
        resp.raise_for_status()
    except Exception as e:
        logger.error(f"请求代理API失败: {e}")
        return []
    
    entries: List = []
    try:
        payload = resp.json()
    except ValueError:
        payload = None
    
    if isinstance(payload, dict):
        for key in ('data', 'result', 'proxy', 'proxies', 'list'):
            if key in payload:
                value = payload[key]
                if isinstance(value, list):
                    entries = value
                elif isinstance(value, str):
                    entries = [value]
                break
        if not entries:
            candidate = payload.get('proxy') or payload.get('ip') or payload.get('host')
            if candidate:
                port = payload.get('port')
                if port and ':' not in candidate:
                    candidate = f"{candidate}:{port}"
                entries = [candidate]
    elif isinstance(payload, list):
        entries = payload
    
    if not entries:
        text = resp.text.replace('\r', '\n')
        entries = [line.strip() for line in text.split('\n') if line.strip()]
    
    proxies: List[Dict[str, str]] = []
    for item in entries:
        candidate: Optional[str] = None
        username = None
        password = None
        if isinstance(item, dict):
            candidate = item.get('proxy') or item.get('url') or item.get('ip') or item.get('host')
            port = item.get('port')
            if candidate and port and ':' not in str(candidate):
                candidate = f"{candidate}:{port}"
            username = item.get('username')
            password = item.get('password')
        else:
            candidate = str(item).strip()
        
        normalized = normalize_proxy_url(candidate, default_scheme)
        if not normalized:
            continue
        proxy_entry = {'url': normalized}
        if username:
            proxy_entry['username'] = username
        if password:
            proxy_entry['password'] = password
        proxies.append(proxy_entry)
        if limit and len(proxies) >= limit:
            break
    
    if proxies:
        logger.debug(f"成功从代理API获取 {len(proxies)} 条记录")
    else:
        logger.warning("代理API未返回有效的代理数据")
    return proxies


def create_proxy_pool_from_config() -> Optional[ProxyPool]:
    """
    从配置文件创建代理池
    
    Returns:
        ProxyPool实例，如果没有配置代理则返回None
    """
    try:
        from config import (
            PROXY_URL,
            PROXY_USERNAME,
            PROXY_PASSWORD,
            PROXY_API_URL,
            PROXY_API_REFRESH_SECONDS,
            PROXY_API_MAX_COUNT,
            PROXY_API_DEFAULT_SCHEME,
            PROXY_API_TIMEOUT,
        )
        
        # 支持多个代理（用分号或逗号分隔）
        proxies = []
        if PROXY_URL:
            proxy_urls = [url.strip() for url in PROXY_URL.replace(',', ';').split(';') if url.strip()]
            for url in proxy_urls:
                normalized = normalize_proxy_url(url)
                if not normalized:
                    continue
                proxies.append({
                    'url': normalized,
                    'username': PROXY_USERNAME,
                    'password': PROXY_PASSWORD
                })
        
        loader_fn = None
        refresh_seconds = max(PROXY_API_REFRESH_SECONDS, 60)
        if PROXY_API_URL:
            def _loader():
                return fetch_proxies_from_api(
                    PROXY_API_URL,
                    default_scheme=PROXY_API_DEFAULT_SCHEME or 'http',
                    limit=PROXY_API_MAX_COUNT or None,
                    timeout=PROXY_API_TIMEOUT,
                )
            loader_fn = _loader
        
        if proxies or loader_fn:
            pool = ProxyPool(proxies, loader=loader_fn, refresh_interval=refresh_seconds)
            logger.info(f"从配置创建代理池: 预置 {len(proxies)} 个代理，动态加载={'开启' if loader_fn else '关闭'}")
            return pool
        else:
            return None
        
    except Exception as e:
        logger.error(f"创建代理池失败: {e}")
    
    return None

