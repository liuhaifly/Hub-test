"""
PDF文件解析器
"""

import time
import logging
from typing import List, Dict, Any
from pathlib import Path
from .base import BaseParser, ParseResult

logger = logging.getLogger(__name__)


class PDFParser(BaseParser):
    """PDF文件解析器"""
    
    supported_extensions = ['.pdf']
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.engine = self.config.get('pdf_engine', 'docling')  # pypdf2 or docling - default to docling
        self.max_chunk_size = self.config.get('max_chunk_size', 8192)
        self.chunk_overlap = self.config.get('chunk_overlap', 200)
        self.extract_images = self.config.get('extract_images', False)
        
        # 检查依赖
        if self.engine == 'pypdf2':
            try:
                import PyPDF2
                self.pypdf2 = PyPDF2
            except ImportError:
                raise ImportError("PyPDF2 未安装，请运行: pip install PyPDF2")
        
        elif self.engine == 'docling':
            try:
                from docling.document_converter import DocumentConverter
                self.docling_converter = DocumentConverter()
            except ImportError:
                logger.warning("Docling 未安装，回退到 PyPDF2")
                self.engine = 'pypdf2'
                try:
                    import PyPDF2
                    self.pypdf2 = PyPDF2
                except ImportError:
                    raise ImportError("Neither Docling nor PyPDF2 is available")
    
    def can_parse(self, file_path: str) -> bool:
        """检查是否可以解析该文件"""
        ext = Path(file_path).suffix.lower()
        return ext in self.supported_extensions
    
    async def parse(self, file_path: str) -> ParseResult:
        """解析PDF文件"""
        start_time = time.time()
        
        try:
            # 验证文件
            self.validate_file(file_path)
            
            # 根据引擎选择解析方法
            if self.engine == 'docling':
                content, metadata = await self._parse_with_docling(file_path)
            else:
                content, metadata = await self._parse_with_pypdf2(file_path)
            
            # 清理内容
            content = self.clean_content(content)
            
            # 分块处理
            chunks = self._chunk_text(content)
            
            processing_time = time.time() - start_time
            
            return ParseResult(
                content=content,
                metadata={
                    'file_info': self.get_file_info(file_path),
                    'engine': self.engine,
                    'chunk_count': len(chunks),
                    'total_chars': len(content),
                    **metadata
                },
                chunks=chunks,
                file_path=file_path,
                file_type='pdf',
                processing_time=processing_time
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            return ParseResult(
                content="",
                metadata={'error': str(e)},
                chunks=[],
                file_path=file_path,
                file_type='pdf',
                processing_time=processing_time,
                error=str(e)
            )
    
    async def _parse_with_pypdf2(self, file_path: str) -> tuple[str, Dict[str, Any]]:
        """使用PyPDF2解析PDF"""
        import asyncio
        
        def _parse():
            with open(file_path, 'rb') as file:
                reader = self.pypdf2.PdfReader(file)
                
                content = ""
                metadata = {
                    'page_count': len(reader.pages),
                    'title': reader.metadata.get('/Title', '') if reader.metadata else '',
                    'author': reader.metadata.get('/Author', '') if reader.metadata else '',
                    'creator': reader.metadata.get('/Creator', '') if reader.metadata else '',
                    'extraction_method': 'pypdf2'
                }
                
                # 提取每一页的文本
                extracted_pages = 0
                empty_pages = 0
                
                for i, page in enumerate(reader.pages):
                    try:
                        page_text = page.extract_text()
                        if page_text.strip():
                            content += f"\n--- 第 {i+1} 页 ---\n"
                            content += page_text + "\n"
                            extracted_pages += 1
                        else:
                            empty_pages += 1
                            metadata[f'page_{i}_empty'] = True
                    except Exception as e:
                        metadata[f'page_{i}_error'] = str(e)
                        continue
                
                metadata['extracted_pages'] = extracted_pages
                metadata['empty_pages'] = empty_pages
                
                # 如果没有提取到文本，提供详细的错误信息
                if not content.strip():
                    if empty_pages > 0:
                        metadata['extraction_warning'] = f'PDF contains {empty_pages} empty pages - likely scanned document or image-based PDF'
                        metadata['recommendation'] = 'Consider using OCR (Optical Character Recognition) or Docling with OCR capabilities'
                    else:
                        metadata['extraction_warning'] = 'No text extracted with PyPDF2 - PDF may be encrypted or corrupted'
                
                return content, metadata
        
        return await asyncio.to_thread(_parse)
    
    async def _parse_with_docling(self, file_path: str) -> tuple[str, Dict[str, Any]]:
        """使用Docling解析PDF"""
        import asyncio
        
        def _parse():
            result = self.docling_converter.convert(file_path)
            content = result.document.export_to_markdown()
            
            # 提取元数据
            metadata = {
                'pages': len(result.document.pages) if hasattr(result.document, 'pages') else 0,
                'title': result.document.title if hasattr(result.document, 'title') else '',
                'docling_version': getattr(result, 'version', 'unknown')
            }
            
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
            
            # 尝试在页面边界处分割
            chunk_end = self._find_page_boundary(text, start, end)
            if chunk_end == start:
                # 如果没有页面边界，尝试在句子边界处分割
                chunk_end = self._find_sentence_boundary(text, start, end)
            
            chunks.append(text[start:chunk_end])
            
            # 计算下一个块的起始位置（考虑重叠）
            start = max(start + 1, chunk_end - self.chunk_overlap)
        
        return chunks
    
    def _find_page_boundary(self, text: str, start: int, end: int) -> int:
        """找到页面边界"""
        search_text = text[start:end]
        
        # 查找页面分隔符
        page_pattern = r'\n--- 第 \d+ 页 ---\n'
        import re
        
        matches = list(re.finditer(page_pattern, search_text))
        if matches:
            # 返回最后一个页面分隔符的位置
            return start + matches[-1].end()
        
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