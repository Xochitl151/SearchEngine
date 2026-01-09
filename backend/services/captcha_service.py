"""
验证码服务
处理验证码的生成和验证
"""
import base64
import hashlib
import os
import random
import secrets
import time
import threading
from typing import Tuple, Optional
from io import BytesIO
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from config import get_app_config


class CaptchaService:
    """验证码服务类"""
    
    def __init__(self):
        self.config = get_app_config()
        self.captcha_store: dict = {}
        self.captcha_lock = threading.Lock()
        self._font_cache: dict = {}  # 按 size 缓存字体
        
        if self.config.captcha.enabled and not PIL_AVAILABLE:
            raise RuntimeError("注册验证码已启用，但 Pillow 未安装。请运行: pip install Pillow")
    
    def _get_captcha_font(self, size: int = 120) -> ImageFont.FreeTypeFont:
        """加载验证码字体，优先使用配置字体，其次回退到系统字体"""
        # 强制清除缓存，每次都重新加载（调试用）
        # if size in self._font_cache:
        #     return self._font_cache[size]
        
        font_candidates = []
        if self.config.captcha.font_path:
            font_candidates.append(self.config.captcha.font_path)
        font_candidates.append(str((Path(__file__).parent.parent / 'static' / 'fonts' / 'captcha.ttf').resolve()))
        
        # 尝试常见的系统字体（Linux 服务器上通常可用）
        system_fonts = [
            '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
            '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
            '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
            '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
            '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
            'arial.ttf',
            'Arial.ttf',
        ]
        font_candidates.extend(system_fonts)
        
        loaded_font = None
        for font_path in font_candidates:
            if not font_path:
                continue
            try:
                # 检查文件是否存在（对于绝对路径）
                if font_path.startswith('/') and not os.path.exists(font_path):
                    continue
                # 尝试加载字体
                font = ImageFont.truetype(font_path, size)
                loaded_font = font
                # 记录日志（调试用）
                import logging
                logger = logging.getLogger('app')
                logger.info(f"✓ 验证码字体加载成功: {font_path}, size={size}")
                break
            except Exception as e:
                continue
        
        if loaded_font:
            self._font_cache[size] = loaded_font
            return loaded_font
        
        # 如果所有字体都加载失败，使用默认字体
        # 注意：ImageFont.load_default() 不支持 size 参数
        import logging
        logger = logging.getLogger('app')
        logger.warning(f"⚠️ 所有字体加载失败，使用默认字体（size={size} 参数无效）")
        logger.warning(f"   尝试过的字体路径: {font_candidates[:3]}...")
        default_font = ImageFont.load_default()
        self._font_cache[size] = default_font
        return default_font
    
    def _random_color(self, start: int = 32, end: int = 200) -> Tuple[int, int, int]:
        """生成随机颜色"""
        return (
            random.randint(start, end),
            random.randint(start, end),
            random.randint(start, end),
        )
    
    def _normalize_captcha_code(self, code: str) -> str:
        """标准化验证码代码"""
        if not code:
            return ''
        return ''.join(ch for ch in code.upper() if ch.isalnum())
    
    def _hash_captcha_code(self, code: str) -> str:
        """哈希验证码代码"""
        if not code:
            return ''
        return hashlib.sha256(code.encode('utf-8')).hexdigest()
    
    def _cleanup_captcha_locked(self, now: Optional[float] = None) -> None:
        """移除过期或超出上限的验证码"""
        now = now or time.time()
        expired_tokens = [
            token for token, meta in self.captcha_store.items()
            if meta.get('expires_at', 0) <= now
        ]
        for token in expired_tokens:
            self.captcha_store.pop(token, None)
        
        if len(self.captcha_store) <= self.config.captcha.store_limit:
            return
        
        # 删除最早创建的验证码
        overflow = len(self.captcha_store) - self.config.captcha.store_limit
        for token, _ in sorted(self.captcha_store.items(), key=lambda item: item[1].get('created_at', 0))[:overflow]:
            self.captcha_store.pop(token, None)
    
    def _generate_captcha_image(self, code: str) -> str:
        """生成验证码图片并返回Base64数据URI"""
        # 与前端展示尺寸一致，避免挤压布局
        # 适度画布，字体下移留白，避免底部被裁切
        width, height = 220, 90
        font_size = 65
        font = self._get_captcha_font(size=font_size)
        
        # 判断是否是默认字体（默认字体不支持 size 参数，需要特殊处理）
        is_default_font = isinstance(font, ImageFont.ImageFont) and not hasattr(font, 'path')
        
        # 如果是默认字体，创建一个更大的临时图片来绘制，然后缩放
        if is_default_font:
            # 使用更大的临时图片（4倍大小）来绘制默认字体，然后缩放回目标尺寸
            temp_width, temp_height = width * 4, height * 4
            temp_image = Image.new('RGB', (temp_width, temp_height), (255, 255, 255))
            temp_draw = ImageDraw.Draw(temp_image)
            draw_scale = 4
        else:
            temp_image = Image.new('RGB', (width, height), (255, 255, 255))
            temp_draw = ImageDraw.Draw(temp_image)
            draw_scale = 1
        
        draw = temp_draw
        draw_width = temp_width if is_default_font else width
        draw_height = temp_height if is_default_font else height
        
        # 绘制噪点和干扰线（减少干扰，让文字更清晰）
        for _ in range(4):
            draw.line(
                (
                    random.randint(0, draw_width),
                    random.randint(0, draw_height),
                    random.randint(0, draw_width),
                    random.randint(0, draw_height)
                ),
                fill=self._random_color(150, 220),
                width=draw_scale
            )
        for _ in range(40):
            draw.point(
                (random.randint(0, draw_width), random.randint(0, draw_height)),
                fill=self._random_color(150, 255)
            )
        
        # 计算字符间距
        char_width = draw_width // (len(code) + 1)
        
        for idx, char in enumerate(code):
            x = (16 * draw_scale) + idx * char_width + random.randint(-4 * draw_scale, 4 * draw_scale)
            y = random.randint(4 * draw_scale, 48 * draw_scale)
            color = self._random_color(20, 100)  # 使用更深的颜色，提高对比度
            
            # 绘制文字
            draw.text((x, y), char, font=font, fill=color)
            
            # 如果是默认字体，绘制粗体效果（通过多次绘制）
            if is_default_font:
                for offset_x, offset_y in [(draw_scale, 0), (0, draw_scale), (draw_scale, draw_scale)]:
                    draw.text((x + offset_x, y + offset_y), char, font=font, fill=color)
        
        # 如果是默认字体，缩放回目标尺寸
        if is_default_font:
            # 兼容不同版本的 Pillow
            try:
                image = temp_image.resize((width, height), Image.Resampling.LANCZOS)
            except AttributeError:
                # 旧版本 Pillow 使用 Image.LANCZOS
                image = temp_image.resize((width, height), Image.LANCZOS)
        else:
            image = temp_image
        
        image = image.filter(ImageFilter.SMOOTH)
        buffer = BytesIO()
        image.save(buffer, format='PNG')
        encoded = base64.b64encode(buffer.getvalue()).decode('ascii')
        return f'data:image/png;base64,{encoded}'
    
    def issue_captcha_challenge(self) -> Tuple[str, str]:
        """
        生成验证码图片与令牌
        
        Returns:
            Tuple[str, str]: (token, image_data_uri)
        """
        if not self.config.captcha.enabled:
            raise RuntimeError("验证码功能未启用")
        
        code = ''.join(secrets.choice(self.config.captcha.charset) for _ in range(self.config.captcha.code_length))
        normalized = self._normalize_captcha_code(code)
        token = secrets.token_urlsafe(16)
        expires_at = time.time() + self.config.captcha.expires_seconds
        captcha_image = self._generate_captcha_image(normalized)
        hashed_code = self._hash_captcha_code(normalized)
        
        with self.captcha_lock:
            self._cleanup_captcha_locked(now=time.time())
            self.captcha_store[token] = {
                'hash': hashed_code,
                'expires_at': expires_at,
                'created_at': time.time(),
                'attempts': 0,
            }
        
        return token, captcha_image
    
    def validate_captcha_submission(self, token: str, code: str) -> Tuple[bool, Optional[str]]:
        """
        校验验证码，返回 (是否通过, 错误消息)
        
        Args:
            token: 验证码令牌
            code: 用户输入的验证码
        
        Returns:
            Tuple[bool, Optional[str]]: (是否通过, 错误消息)
        """
        if not self.config.captcha.enabled:
            return True, None
        
        normalized = self._normalize_captcha_code(code)
        if not token or not normalized:
            return False, '请输入验证码'
        
        hashed_input = self._hash_captcha_code(normalized)
        now = time.time()
        
        with self.captcha_lock:
            captcha_entry = self.captcha_store.get(token)
            if not captcha_entry:
                return False, '验证码已失效，请重新获取'
            
            if captcha_entry.get('expires_at', 0) <= now:
                self.captcha_store.pop(token, None)
                return False, '验证码已过期，请重新获取'
            
            if captcha_entry['hash'] != hashed_input:
                captcha_entry['attempts'] = captcha_entry.get('attempts', 0) + 1
                if captcha_entry['attempts'] >= self.config.captcha.max_attempts:
                    self.captcha_store.pop(token, None)
                return False, '验证码错误'
            
            self.captcha_store.pop(token, None)
            return True, None

