"""
文本文件解析器
"""

import time
from typing import List, Dict, Any
from pathlib import Path
from .base import BaseParser, ParseResult


class TextParser(BaseParser):
    """文本文件解析器"""
    
    supported_extensions = [
        '.txt', '.md', '.html', '.htm', '.tex', '.json', '.xml', 
        '.yaml', '.yml', '.rtf', '.odt', '.epub', '.csv', '.log', 
        '.conf', '.ini', '.properties', '.sql'
    ]
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.encoding = self.config.get('encoding', 'utf-8')
        self.fallback_encodings = self.config.get('fallback_encodings', [
            'gbk', 'gb2312', 'latin-1', 'cp1252'
        ])
        self.max_chunk_size = self.config.get('max_chunk_size', 8192)
        self.chunk_overlap = self.config.get('chunk_overlap', 200)
    
    def can_parse(self, file_path: str) -> bool:
        """检查是否可以解析该文件"""
        ext = Path(file_path).suffix.lower()
        return ext in self.supported_extensions
    
    async def parse(self, file_path: str) -> ParseResult:
        """解析文本文件"""
        start_time = time.time()
        
        try:
            # 验证文件
            self.validate_file(file_path)
            
            # 读取文件内容
            content = await self._read_file(file_path)
            
            # 清理内容
            content = self.clean_content(content)
            
            # 分块处理
            chunks = self._chunk_text(content)
            
            # 获取文件信息
            file_info = self.get_file_info(file_path)
            
            processing_time = time.time() - start_time
            
            return ParseResult(
                content=content,
                metadata={
                    'file_info': file_info,
                    'encoding': self.encoding,
                    'chunk_count': len(chunks),
                    'total_chars': len(content)
                },
                chunks=chunks,
                file_path=file_path,
                file_type='text',
                processing_time=processing_time
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            return ParseResult(
                content="",
                metadata={'error': str(e)},
                chunks=[],
                file_path=file_path,
                file_type='text',
                processing_time=processing_time,
                error=str(e)
            )
    
    async def _read_file(self, file_path: str) -> str:
        """读取文件内容"""
        # 尝试主要编码
        try:
            with open(file_path, 'r', encoding=self.encoding) as f:
                return f.read()
        except UnicodeDecodeError:
            # 尝试备用编码
            for encoding in self.fallback_encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        return f.read()
                except UnicodeDecodeError:
                    continue
            
            # 如果所有编码都失败，尝试错误处理
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                return f.read()
    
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
            
            # 尝试在句子边界处分割
            chunk_end = self._find_sentence_boundary(text, start, end)
            chunks.append(text[start:chunk_end])
            
            # 计算下一个块的起始位置（考虑重叠）
            start = max(start + 1, chunk_end - self.chunk_overlap)
        
        return chunks
    
    def _find_sentence_boundary(self, text: str, start: int, end: int) -> int:
        """找到句子边界"""
        # 从end开始向前查找句子结束符
        search_text = text[start:end]
        
        # 常见的句子结束符
        sentence_endings = ['.', '!', '?', '\n', '。', '！', '？']
        
        for i in range(len(search_text) - 1, -1, -1):
            if search_text[i] in sentence_endings:
                return start + i + 1
        
        # 如果没有找到句子边界，返回end
        return end