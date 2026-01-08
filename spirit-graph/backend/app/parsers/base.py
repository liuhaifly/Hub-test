"""
基础解析器接口
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ParseResult:
    """解析结果"""
    content: str
    metadata: Dict[str, Any]
    chunks: List[str]
    file_path: str
    file_type: str
    processing_time: float
    error: Optional[str] = None


class BaseParser(ABC):
    """基础解析器接口"""
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        # 如果子类定义了supported_extensions，使用它；否则为空列表
        if not hasattr(self.__class__, 'supported_extensions'):
            self.__class__.supported_extensions = []
        self.max_file_size = self.config.get('max_file_size', 200 * 1024 * 1024)  # 200MB
        
    @abstractmethod
    async def parse(self, file_path: str) -> ParseResult:
        """解析文件"""
        pass
    
    @abstractmethod
    def can_parse(self, file_path: str) -> bool:
        """检查是否可以解析该文件"""
        pass
    
    def validate_file(self, file_path: str) -> bool:
        """验证文件"""
        if not Path(file_path).exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")
        
        file_size = Path(file_path).stat().st_size
        if file_size > self.max_file_size:
            raise ValueError(f"文件过大: {file_size} bytes > {self.max_file_size} bytes")
        
        if file_size == 0:
            raise ValueError(f"文件为空: {file_path}")
        
        return True
    
    def get_file_info(self, file_path: str) -> Dict[str, Any]:
        """获取文件信息"""
        path = Path(file_path)
        stat = path.stat()
        
        return {
            'file_path': file_path,
            'file_name': path.name,
            'file_size': stat.st_size,
            'file_extension': path.suffix.lower(),
            'last_modified': stat.st_mtime,
            'is_supported': self.can_parse(file_path)
        }
    
    def clean_content(self, content: str) -> str:
        """清理内容"""
        if not content:
            return ""
        
        # 移除空字节
        content = content.replace('\x00', '')
        
        # 规范化空白字符
        import re
        content = re.sub(r'\s+', ' ', content.strip())
        
        return content