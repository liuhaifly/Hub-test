"""
文件解析模块 - 提供多种文件格式的解析能力
"""

from .base import BaseParser, ParseResult
from .factory import ParserFactory
from .text_parser import TextParser
from .pdf_parser import PDFParser
from .office_parser import OfficeParser
from .code_parser import CodeParser
from .docling_parser import DoclingParser
from .utils import clean_text, get_file_extension, is_supported_file

__all__ = [
    'BaseParser',
    'ParseResult',
    'ParserFactory',
    'TextParser',
    'PDFParser',
    'OfficeParser',
    'CodeParser',
    'DoclingParser',
    'clean_text',
    'get_file_extension',
    'is_supported_file'
]