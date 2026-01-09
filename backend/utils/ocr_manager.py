"""
OCR管理器模块
功能：管理多个OCR服务，自动切换失效服务，提升识别成功率
"""
import logging
from typing import List, Optional, Tuple
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class OCRService(ABC):
    """OCR服务抽象基类"""
    
    @abstractmethod
    def recognize(self, image_bytes: bytes) -> Optional[str]:
        """
        识别验证码
        
        Args:
            image_bytes: 图片字节数据
        
        Returns:
            识别结果字符串，失败返回None
        """
        pass
    
    @abstractmethod
    def get_name(self) -> str:
        """获取服务名称"""
        pass


class DdddOCRService(OCRService):
    """ddddocr OCR服务"""
    
    def __init__(self):
        self.name = "ddddocr"
        self._client = None
        self._initialized = False
    
    def _init_client(self):
        """延迟初始化OCR客户端"""
        if self._initialized:
            return
        
        try:
            from ddddocr import DdddOcr
            self._client = DdddOcr()
            self._initialized = True
            logger.info("ddddocr OCR服务初始化成功")
        except Exception as e:
            logger.error(f"ddddocr OCR服务初始化失败: {e}")
            raise
    
    def recognize(self, image_bytes: bytes) -> Optional[str]:
        """识别验证码"""
        try:
            self._init_client()
            if not self._client:
                return None
            
            result = self._client.classification(image_bytes)
            if result and isinstance(result, str) and len(result) > 0:
                return result
            return None
        except Exception as e:
            logger.warning(f"ddddocr识别失败: {e}")
            return None
    
    def get_name(self) -> str:
        return self.name


class EasyOCRService(OCRService):
    """EasyOCR服务（可选，需要安装easyocr）"""
    
    def __init__(self):
        self.name = "easyocr"
        self._reader = None
        self._initialized = False
        self._available = False
    
    def _init_reader(self):
        """延迟初始化EasyOCR"""
        if self._initialized:
            return self._available
        
        try:
            import easyocr
            self._reader = easyocr.Reader(['en', 'ch_sim'], gpu=False)
            self._initialized = True
            self._available = True
            logger.info("EasyOCR服务初始化成功")
            return True
        except ImportError:
            logger.debug("EasyOCR未安装，跳过")
            self._initialized = True
            self._available = False
            return False
        except Exception as e:
            logger.warning(f"EasyOCR初始化失败: {e}")
            self._initialized = True
            self._available = False
            return False
    
    def recognize(self, image_bytes: bytes) -> Optional[str]:
        """识别验证码"""
        if not self._init_reader() or not self._reader:
            return None
        
        try:
            from PIL import Image
            import io
            
            image = Image.open(io.BytesIO(image_bytes))
            results = self._reader.readtext(image)
            
            # 提取所有识别的文本
            text = ''.join([result[1] for result in results])
            if text and len(text) > 0:
                return text
            return None
        except Exception as e:
            logger.warning(f"EasyOCR识别失败: {e}")
            return None
    
    def get_name(self) -> str:
        return self.name


class OCRManager:
    """
    OCR管理器
    
    功能：
    1. 管理多个OCR服务
    2. 自动切换失效服务
    3. 多服务投票机制
    4. 服务健康检查
    """
    
    def __init__(self, services: List[OCRService] = None):
        """
        初始化OCR管理器
        
        Args:
            services: OCR服务列表，如果为None则使用默认服务
        """
        self.services: List[OCRService] = []
        self.failed_services: set = set()  # 记录失败的服务索引
        self.service_stats: dict = {}  # 服务统计信息
        
        if services:
            for service in services:
                self.add_service(service)
        else:
            # 使用默认服务
            self._init_default_services()
    
    def _init_default_services(self):
        """初始化默认OCR服务"""
        # 1. ddddocr（主要服务）
        try:
            ddddocr_service = DdddOCRService()
            self.add_service(ddddocr_service)
        except Exception as e:
            logger.warning(f"无法初始化ddddocr服务: {e}")
        
        # 2. EasyOCR（可选，如果安装了）
        try:
            easyocr_service = EasyOCRService()
            if easyocr_service._init_reader():
                self.add_service(easyocr_service)
        except Exception as e:
            logger.debug(f"EasyOCR服务不可用: {e}")
    
    def add_service(self, service: OCRService):
        """添加OCR服务"""
        if service:
            self.services.append(service)
            index = len(self.services) - 1
            self.service_stats[index] = {
                'total_attempts': 0,
                'success_count': 0,
                'failed_count': 0
            }
            logger.info(f"添加OCR服务: {service.get_name()}")
    
    def recognize_with_voting(self, image_bytes: bytes, min_votes: int = 2) -> Optional[str]:
        """
        使用多服务投票机制识别验证码
        
        Args:
            image_bytes: 图片字节数据
            min_votes: 最少投票数（默认2，即至少2个服务返回相同结果）
        
        Returns:
            识别结果字符串，失败返回None
        """
        if not self.services:
            logger.error("没有可用的OCR服务")
            return None
        
        # 获取所有可用服务的结果
        results = []
        available_indices = [i for i in range(len(self.services)) if i not in self.failed_services]
        
        if not available_indices:
            # 所有服务都失败，重置失败列表
            logger.warning("所有OCR服务都失败，重置失败列表")
            self.failed_services.clear()
            available_indices = list(range(len(self.services)))
        
        for i in available_indices:
            service = self.services[i]
            try:
                result = service.recognize(image_bytes)
                if result:
                    results.append((result, i))
                    # 标记成功
                    self.service_stats[i]['total_attempts'] += 1
                    self.service_stats[i]['success_count'] += 1
                    if i in self.failed_services:
                        self.failed_services.discard(i)
                        logger.info(f"OCR服务 {i} ({service.get_name()}) 恢复可用")
            except Exception as e:
                logger.warning(f"OCR服务 {i} ({service.get_name()}) 识别异常: {e}")
                # 标记失败
                self.service_stats[i]['total_attempts'] += 1
                self.service_stats[i]['failed_count'] += 1
                if self.service_stats[i]['failed_count'] >= 3:
                    self.failed_services.add(i)
                    logger.warning(f"标记OCR服务 {i} ({service.get_name()}) 为失败")
        
        if not results:
            return None
        
        # 投票机制：统计每个结果的出现次数
        from collections import Counter
        result_counts = Counter([r[0] for r in results])
        
        # 找到出现次数最多的结果
        most_common = result_counts.most_common(1)
        if most_common and most_common[0][1] >= min_votes:
            return most_common[0][0]
        
        # 如果没有达到最少投票数，返回第一个结果
        if results:
            return results[0][0]
        
        return None
    
    def recognize(self, image_bytes: bytes, use_voting: bool = True) -> Optional[str]:
        """
        识别验证码
        
        Args:
            image_bytes: 图片字节数据
            use_voting: 是否使用投票机制（默认True）
        
        Returns:
            识别结果字符串，失败返回None
        """
        if use_voting and len(self.services) > 1:
            return self.recognize_with_voting(image_bytes)
        
        # 单个服务或禁用投票时，使用第一个可用服务
        available_indices = [i for i in range(len(self.services)) if i not in self.failed_services]
        
        if not available_indices:
            self.failed_services.clear()
            available_indices = list(range(len(self.services)))
        
        if not available_indices:
            return None
        
        for i in available_indices:
            service = self.services[i]
            try:
                result = service.recognize(image_bytes)
                if result:
                    self.service_stats[i]['total_attempts'] += 1
                    self.service_stats[i]['success_count'] += 1
                    return result
                else:
                    self.service_stats[i]['total_attempts'] += 1
                    self.service_stats[i]['failed_count'] += 1
            except Exception as e:
                logger.warning(f"OCR服务 {i} ({service.get_name()}) 识别异常: {e}")
                self.service_stats[i]['total_attempts'] += 1
                self.service_stats[i]['failed_count'] += 1
                if self.service_stats[i]['failed_count'] >= 3:
                    self.failed_services.add(i)
                    logger.warning(f"标记OCR服务 {i} ({service.get_name()}) 为失败")
        
        return None
    
    def get_stats(self) -> dict:
        """获取OCR服务统计信息"""
        stats = {
            'total_services': len(self.services),
            'available_services': len(self.services) - len(self.failed_services),
            'failed_services': len(self.failed_services),
            'service_details': []
        }
        
        for i, service in enumerate(self.services):
            service_stat = self.service_stats.get(i, {})
            total = service_stat.get('total_attempts', 0)
            success = service_stat.get('success_count', 0)
            success_rate = (success / total * 100) if total > 0 else 0
            
            stats['service_details'].append({
                'index': i,
                'name': service.get_name(),
                'status': 'available' if i not in self.failed_services else 'failed',
                'success_rate': f"{success_rate:.1f}%",
                'total_attempts': total,
                'success_count': success,
                'failed_count': service_stat.get('failed_count', 0)
            })
        
        return stats


# 全局OCR管理器实例
_global_ocr_manager: Optional[OCRManager] = None


def get_ocr_manager() -> OCRManager:
    """获取全局OCR管理器实例"""
    global _global_ocr_manager
    if _global_ocr_manager is None:
        _global_ocr_manager = OCRManager()
    return _global_ocr_manager

