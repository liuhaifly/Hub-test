"""
Docling引擎解析器
"""

import time
from typing import List, Dict, Any
from pathlib import Path
from .base import BaseParser, ParseResult


class DoclingParser(BaseParser):
    """Docling引擎解析器"""
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.max_chunk_size = self.config.get('max_chunk_size', 8192)
        self.chunk_overlap = self.config.get('chunk_overlap', 200)
        
        # 检查Docling依赖
        try:
            from docling.document_converter import DocumentConverter
            self.converter = DocumentConverter()
        except ImportError:
            raise ImportError("Docling 未安装，请运行: pip install docling")
    
    def can_parse(self, file_path: str) -> bool:
        """检查是否可以解析该文件"""
        # Docling支持多种格式，我们先尝试解析
        return True
    
    async def parse(self, file_path: str) -> ParseResult:
        """使用Docling解析文件"""
        start_time = time.time()
        
        try:
            # 验证文件
            self.validate_file(file_path)
            
            # 使用Docling解析
            content, metadata = await self._parse_with_docling(file_path)
            
            # 清理内容
            content = self.clean_content(content)
            
            # 分块处理
            chunks = self._chunk_text(content)
            
            processing_time = time.time() - start_time
            
            return ParseResult(
                content=content,
                metadata={
                    'file_info': self.get_file_info(file_path),
                    'engine': 'docling',
                    'chunk_count': len(chunks),
                    'total_chars': len(content),
                    **metadata
                },
                chunks=chunks,
                file_path=file_path,
                file_type='docling',
                processing_time=processing_time
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            return ParseResult(
                content="",
                metadata={'error': str(e)},
                chunks=[],
                file_path=file_path,
                file_type='docling',
                processing_time=processing_time,
                error=str(e)
            )
    
    async def _parse_with_docling(self, file_path: str) -> tuple[str, Dict[str, Any]]:
        """使用Docling解析文件"""
        import asyncio
        
        def _parse():
            result = self.converter.convert(file_path)
            content = result.document.export_to_markdown()
            
            # 提取元数据
            metadata = {
                'docling_version': getattr(result, 'version', 'unknown'),
                'document_title': getattr(result.document, 'title', ''),
                'pages': len(getattr(result.document, 'pages', [])),
            }
            
            # 提取文档结构信息
            if hasattr(result.document, 'tables'):
                metadata['tables'] = len(result.document.tables)
            
            if hasattr(result.document, 'images'):
                metadata['images'] = len(result.document.images)
            
            # 添加文件类型特定信息
            ext = Path(file_path).suffix.lower()
            metadata['file_extension'] = ext
            
            return content, metadata
        
        return await asyncio.to_thread(_parse)
    
    def _chunk_text(self, text: str) -> List[str]:
        """文本分块"""
        if not text:
            return []
        
        # 如果文本较短，不需要分块
        if len(text) <= self.max_chunk_size:
            return [text]
        
        chunks = []
        start = 0
        
        while start < len(text):
            # 计算块的结束位置
            end = start + self.max_chunk_size
            
            if end >= len(text):
                chunks.append(text[start:])
                break
            
            # 尝试在Markdown结构边界处分割
            chunk_end = self._find_markdown_boundary(text, start, end)
            if chunk_end == start:
                # 如果没有结构边界，尝试在句子边界处分割
                chunk_end = self._find_sentence_boundary(text, start, end)
            
            chunks.append(text[start:chunk_end])
            
            # 计算下一个块的起始位置（考虑重叠）
            start = max(start + 1, chunk_end - self.chunk_overlap)
        
        return chunks
    
    def _find_markdown_boundary(self, text: str, start: int, end: int) -> int:
        """找到Markdown结构边界"""
        search_text = text[start:end]
        
        # Markdown结构模式
        patterns = [
            r'\n#{1,6}\s+',  # 标题
            r'\n```',  # 代码块
            r'\n---',  # 分割线
            r'\n\n\n+',  # 多个空行
            r'\n- ',  # 无序列表
            r'\n\d+\. ',  # 有序列表
            r'\n\|',  # 表格
        ]
        
        import re
        
        for pattern in patterns:
            matches = list(re.finditer(pattern, search_text))
            if matches:
                # 返回第一个匹配的位置
                return start + matches[0].start() + 1
        
        return start
    
    def _find_sentence_boundary(self, text: str, start: int, end: int) -> int:
        """找到句子边界"""
        search_text = text[start:end]
        
        # 常见的句子结束符
        sentence_endings = ['.', '!', '?', '\n', '。', '！', '？']
        
        for i in range(len(search_text) - 1, -1, -1):
            if search_text[i] in sentence_endings:
                return start + i + 1
        
        return end