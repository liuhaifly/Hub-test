"""
Office文档解析器
"""

import time
from typing import List, Dict, Any
from pathlib import Path
from .base import BaseParser, ParseResult


class OfficeParser(BaseParser):
    """Office文档解析器"""
    
    supported_extensions = ['.docx', '.pptx', '.xlsx']
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.engine = self.config.get('office_engine', 'default')  # default or docling
        self.max_chunk_size = self.config.get('max_chunk_size', 8192)
        self.chunk_overlap = self.config.get('chunk_overlap', 200)
        
        # 检查依赖
        if self.engine == 'default':
            try:
                import docx
                import pptx
                import openpyxl
                self.docx = docx
                self.pptx = pptx
                self.openpyxl = openpyxl
            except ImportError as e:
                raise ImportError(f"Office 依赖未安装: {e}")
        
        elif self.engine == 'docling':
            try:
                from docling.document_converter import DocumentConverter
                self.docling_converter = DocumentConverter()
            except ImportError:
                raise ImportError("Docling 未安装，请运行: pip install docling")
    
    def can_parse(self, file_path: str) -> bool:
        """检查是否可以解析该文件"""
        ext = Path(file_path).suffix.lower()
        return ext in self.supported_extensions
    
    async def parse(self, file_path: str) -> ParseResult:
        """解析Office文档"""
        start_time = time.time()
        
        try:
            # 验证文件
            self.validate_file(file_path)
            
            # 获取文件扩展名
            ext = Path(file_path).suffix.lower()
            
            # 根据文件类型选择解析方法
            if self.engine == 'docling':
                content, metadata = await self._parse_with_docling(file_path, ext)
            else:
                if ext == '.docx':
                    content, metadata = await self._parse_docx(file_path)
                elif ext == '.pptx':
                    content, metadata = await self._parse_pptx(file_path)
                elif ext == '.xlsx':
                    content, metadata = await self._parse_xlsx(file_path)
                else:
                    raise ValueError(f"不支持的Office文件格式: {ext}")
            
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
                file_type='office',
                processing_time=processing_time
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            return ParseResult(
                content="",
                metadata={'error': str(e)},
                chunks=[],
                file_path=file_path,
                file_type='office',
                processing_time=processing_time,
                error=str(e)
            )
    
    async def _parse_docx(self, file_path: str) -> tuple[str, Dict[str, Any]]:
        """解析Word文档"""
        import asyncio
        
        def _parse():
            doc = self.docx.Document(file_path)
            
            content = ""
            metadata = {
                'paragraph_count': len(doc.paragraphs),
                'table_count': len(doc.tables),
                'section_count': len(doc.sections)
            }
            
            # 提取段落
            for i, paragraph in enumerate(doc.paragraphs):
                if paragraph.text.strip():
                    content += paragraph.text + "\n"
            
            # 提取表格
            for i, table in enumerate(doc.tables):
                content += f"\n--- 表格 {i+1} ---\n"
                for row in table.rows:
                    row_text = []
                    for cell in row.cells:
                        row_text.append(cell.text.strip())
                    content += "\t".join(row_text) + "\n"
            
            return content, metadata
        
        return await asyncio.to_thread(_parse)
    
    async def _parse_pptx(self, file_path: str) -> tuple[str, Dict[str, Any]]:
        """解析PowerPoint演示文稿"""
        import asyncio
        
        def _parse():
            prs = self.pptx.Presentation(file_path)
            
            content = ""
            metadata = {
                'slide_count': len(prs.slides),
                'slide_width': prs.slide_width,
                'slide_height': prs.slide_height
            }
            
            # 提取每一页的内容
            for i, slide in enumerate(prs.slides):
                content += f"\n--- 幻灯片 {i+1} ---\n"
                
                # 提取标题
                if slide.shapes.title:
                    content += f"标题: {slide.shapes.title.text}\n"
                
                # 提取其他形状的文本
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        if shape != slide.shapes.title:  # 避免重复标题
                            content += shape.text + "\n"
                
                # 提取备注
                if slide.has_notes_slide:
                    notes_text = slide.notes_slide.notes_text_frame.text
                    if notes_text.strip():
                        content += f"备注: {notes_text}\n"
            
            return content, metadata
        
        return await asyncio.to_thread(_parse)
    
    async def _parse_xlsx(self, file_path: str) -> tuple[str, Dict[str, Any]]:
        """解析Excel工作簿"""
        import asyncio
        
        def _parse():
            wb = self.openpyxl.load_workbook(file_path, data_only=True)
            
            content = ""
            metadata = {
                'sheet_count': len(wb.sheetnames),
                'sheet_names': wb.sheetnames
            }
            
            # 提取每个工作表的内容
            for sheet_name in wb.sheetnames:
                sheet = wb[sheet_name]
                content += f"\n--- 工作表: {sheet_name} ---\n"
                
                # 提取数据
                for row in sheet.iter_rows(values_only=True):
                    row_data = []
                    for cell in row:
                        if cell is not None:
                            row_data.append(str(cell))
                        else:
                            row_data.append("")
                    
                    # 跳过空行
                    if any(cell.strip() for cell in row_data):
                        content += "\t".join(row_data) + "\n"
            
            return content, metadata
        
        return await asyncio.to_thread(_parse)
    
    async def _parse_with_docling(self, file_path: str, file_type: str) -> tuple[str, Dict[str, Any]]:
        """使用Docling解析Office文档"""
        import asyncio
        
        def _parse():
            result = self.docling_converter.convert(file_path)
            content = result.document.export_to_markdown()
            
            # 提取元数据
            metadata = {
                'docling_version': getattr(result, 'version', 'unknown'),
                'file_type': file_type
            }
            
            # 根据文件类型添加特定元数据
            if hasattr(result.document, 'pages'):
                metadata['pages'] = len(result.document.pages)
            
            if hasattr(result.document, 'title'):
                metadata['title'] = result.document.title
            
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
            
            # 尝试在文档结构边界处分割
            chunk_end = self._find_structure_boundary(text, start, end)
            if chunk_end == start:
                # 如果没有结构边界，尝试在句子边界处分割
                chunk_end = self._find_sentence_boundary(text, start, end)
            
            chunks.append(text[start:chunk_end])
            
            # 计算下一个块的起始位置（考虑重叠）
            start = max(start + 1, chunk_end - self.chunk_overlap)
        
        return chunks
    
    def _find_structure_boundary(self, text: str, start: int, end: int) -> int:
        """找到文档结构边界"""
        search_text = text[start:end]
        
        # 查找结构分隔符
        structure_patterns = [
            r'\n--- \w+ \d+ ---\n',  # 页面/幻灯片分隔符
            r'\n--- 工作表: .+ ---\n',  # 工作表分隔符
            r'\n--- 表格 \d+ ---\n',  # 表格分隔符
            r'\n\n\n+',  # 多个空行
        ]
        
        import re
        
        for pattern in structure_patterns:
            matches = list(re.finditer(pattern, search_text))
            if matches:
                # 返回最后一个匹配的位置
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