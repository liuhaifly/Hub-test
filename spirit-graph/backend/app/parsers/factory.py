"""
解析器工厂
"""

from typing import Dict, Any, Optional
from .base import BaseParser
from .text_parser import TextParser
from .pdf_parser import PDFParser
from .office_parser import OfficeParser
from .code_parser import CodeParser
from .docling_parser import DoclingParser


class ParserFactory:
    """解析器工厂"""
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self._parsers: Dict[str, BaseParser] = {}
        self._initialize_parsers()
    
    def _initialize_parsers(self):
        """初始化解析器"""
        # 文本解析器
        self._parsers['text'] = TextParser(self.config)
        
        # PDF解析器
        self._parsers['pdf'] = PDFParser(self.config)
        
        # Office解析器
        self._parsers['office'] = OfficeParser(self.config)
        
        # 代码解析器
        self._parsers['code'] = CodeParser(self.config)
        
        # Docling解析器（如果可用）
        try:
            self._parsers['docling'] = DoclingParser(self.config)
        except ImportError:
            # Docling未安装，跳过
            pass
    
    def get_parser(self, file_path: str, force_engine: Optional[str] = None) -> BaseParser:
        """获取适合的解析器"""
        from .utils import get_file_extension
        
        ext = get_file_extension(file_path)
        
        # 如果指定了强制引擎
        if force_engine == 'docling' and 'docling' in self._parsers:
            return self._parsers['docling']
        
        # 根据文件扩展名选择解析器
        if ext in TextParser.supported_extensions:
            return self._parsers['text']
        elif ext in PDFParser.supported_extensions:
            return self._parsers['pdf']
        elif ext in OfficeParser.supported_extensions:
            return self._parsers['office']
        elif ext in CodeParser.supported_extensions:
            return self._parsers['code']
        else:
            # 尝试使用Docling解析器
            if 'docling' in self._parsers:
                return self._parsers['docling']
            else:
                raise ValueError(f"不支持的文件格式: {ext}")
    
    def get_supported_extensions(self) -> Dict[str, list]:
        """获取支持的文件扩展名"""
        extensions = {}
        
        for name, parser in self._parsers.items():
            if hasattr(parser, 'supported_extensions'):
                extensions[name] = parser.supported_extensions
        
        return extensions
    
    def is_supported(self, file_path: str) -> bool:
        """检查文件是否支持"""
        try:
            self.get_parser(file_path)
            return True
        except ValueError:
            return False