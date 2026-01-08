"""
代码文件解析器
"""

import time
from typing import List, Dict, Any
from pathlib import Path
from .base import BaseParser, ParseResult


class CodeParser(BaseParser):
    """代码文件解析器"""
    
    supported_extensions = [
        '.py', '.js', '.ts', '.java', '.c', '.cpp', '.swift', 
        '.go', '.rb', '.php', '.css', '.scss', '.less', '.sh', '.bat'
    ]
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.encoding = self.config.get('encoding', 'utf-8')
        self.fallback_encodings = self.config.get('fallback_encodings', [
            'gbk', 'gb2312', 'latin-1', 'cp1252'
        ])
        self.max_chunk_size = self.config.get('max_chunk_size', 8192)
        self.chunk_overlap = self.config.get('chunk_overlap', 200)
        self.extract_comments = self.config.get('extract_comments', True)
        self.extract_docstrings = self.config.get('extract_docstrings', True)
        
        # 代码语言配置
        self.language_config = {
            '.py': {
                'name': 'Python',
                'line_comment': '#',
                'block_comment_start': '"""',
                'block_comment_end': '"""'
            },
            '.js': {
                'name': 'JavaScript',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.ts': {
                'name': 'TypeScript',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.java': {
                'name': 'Java',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.c': {
                'name': 'C',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.cpp': {
                'name': 'C++',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.go': {
                'name': 'Go',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.rb': {
                'name': 'Ruby',
                'line_comment': '#',
                'block_comment_start': '=begin',
                'block_comment_end': '=end'
            },
            '.php': {
                'name': 'PHP',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.css': {
                'name': 'CSS',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.scss': {
                'name': 'SCSS',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.less': {
                'name': 'Less',
                'line_comment': '//',
                'block_comment_start': '/*',
                'block_comment_end': '*/'
            },
            '.sh': {
                'name': 'Shell',
                'line_comment': '#'
            },
            '.bat': {
                'name': 'Batch',
                'line_comment': 'REM'
            }
        }
    
    def can_parse(self, file_path: str) -> bool:
        """检查是否可以解析该文件"""
        ext = Path(file_path).suffix.lower()
        return ext in self.supported_extensions
    
    async def parse(self, file_path: str) -> ParseResult:
        """解析代码文件"""
        start_time = time.time()
        
        try:
            # 验证文件
            self.validate_file(file_path)
            
            # 读取文件内容
            content = await self._read_file(file_path)
            
            # 获取文件信息
            file_info = self.get_file_info(file_path)
            ext = Path(file_path).suffix.lower()
            
            # 获取语言配置
            lang_config = self.language_config.get(ext, {})
            
            # 提取注释和文档字符串
            comments = []
            if self.extract_comments:
                comments.extend(self._extract_comments(content, lang_config))
            
            # 提取代码结构信息
            structure_info = self._analyze_structure(content, ext)
            
            # 清理内容
            content = self.clean_content(content)
            
            # 分块处理
            chunks = self._chunk_code(content, ext)
            
            processing_time = time.time() - start_time
            
            return ParseResult(
                content=content,
                metadata={
                    'file_info': file_info,
                    'language': lang_config.get('name', 'Unknown'),
                    'encoding': self.encoding,
                    'chunk_count': len(chunks),
                    'total_chars': len(content),
                    'total_lines': len(content.split('\n')),
                    'comments': comments[:10],  # 限制注释数量
                    'structure': structure_info
                },
                chunks=chunks,
                file_path=file_path,
                file_type='code',
                processing_time=processing_time
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            return ParseResult(
                content="",
                metadata={'error': str(e)},
                chunks=[],
                file_path=file_path,
                file_type='code',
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
    
    def _extract_comments(self, content: str, lang_config: Dict[str, Any]) -> List[str]:
        """提取注释"""
        comments = []
        lines = content.split('\n')
        
        line_comment = lang_config.get('line_comment')
        block_start = lang_config.get('block_comment_start')
        block_end = lang_config.get('block_comment_end')
        
        in_block_comment = False
        block_buffer = []
        
        for line_num, line in enumerate(lines, 1):
            stripped = line.strip()
            
            if not stripped:
                continue
            
            # 处理块注释
            if block_start and block_end:
                if in_block_comment:
                    if block_end in stripped:
                        # 结束块注释
                        end_pos = stripped.find(block_end)
                        block_buffer.append(stripped[:end_pos])
                        full_comment = '\n'.join(block_buffer)
                        if full_comment.strip():
                            comments.append(f"Block comment (lines {line_num-len(block_buffer)+1}-{line_num}): {full_comment}")
                        block_buffer = []
                        in_block_comment = False
                    else:
                        block_buffer.append(stripped)
                elif block_start in stripped:
                    # 开始块注释
                    start_pos = stripped.find(block_start)
                    remaining = stripped[start_pos + len(block_start):]
                    
                    if block_end in remaining:
                        # 单行块注释
                        end_pos = remaining.find(block_end)
                        comment = remaining[:end_pos].strip()
                        if comment:
                            comments.append(f"Block comment (line {line_num}): {comment}")
                    else:
                        # 多行块注释开始
                        block_buffer.append(remaining)
                        in_block_comment = True
            
            # 处理行注释（不在块注释中）
            if not in_block_comment and line_comment and stripped.startswith(line_comment):
                comment = stripped[len(line_comment):].strip()
                if comment:
                    comments.append(f"Line comment (line {line_num}): {comment}")
        
        return comments
    
    def _analyze_structure(self, content: str, ext: str) -> Dict[str, Any]:
        """分析代码结构"""
        structure = {
            'functions': [],
            'classes': [],
            'imports': [],
            'total_lines': len(content.split('\n'))
        }
        
        if ext == '.py':
            structure.update(self._analyze_python_structure(content))
        elif ext in ['.js', '.ts']:
            structure.update(self._analyze_javascript_structure(content))
        elif ext == '.java':
            structure.update(self._analyze_java_structure(content))
        
        return structure
    
    def _analyze_python_structure(self, content: str) -> Dict[str, Any]:
        """分析Python代码结构"""
        import re
        
        functions = []
        classes = []
        imports = []
        
        lines = content.split('\n')
        
        for line_num, line in enumerate(lines, 1):
            stripped = line.strip()
            
            # 查找函数定义
            func_match = re.match(r'^def\s+(\w+)\s*\(', stripped)
            if func_match:
                functions.append({
                    'name': func_match.group(1),
                    'line': line_num
                })
            
            # 查找类定义
            class_match = re.match(r'^class\s+(\w+)', stripped)
            if class_match:
                classes.append({
                    'name': class_match.group(1),
                    'line': line_num
                })
            
            # 查找导入
            if stripped.startswith('import '):
                imports.append({
                    'type': 'import',
                    'module': stripped[7:],
                    'line': line_num
                })
            elif stripped.startswith('from '):
                imports.append({
                    'type': 'from',
                    'module': stripped[5:],
                    'line': line_num
                })
        
        return {
            'functions': functions[:20],  # 限制数量
            'classes': classes[:20],
            'imports': imports[:20]
        }
    
    def _analyze_javascript_structure(self, content: str) -> Dict[str, Any]:
        """分析JavaScript/TypeScript代码结构"""
        import re
        
        functions = []
        classes = []
        imports = []
        
        lines = content.split('\n')
        
        for line_num, line in enumerate(lines, 1):
            stripped = line.strip()
            
            # 查找函数定义
            func_match = re.match(r'^function\s+(\w+)\s*\(', stripped)
            if func_match:
                functions.append({
                    'name': func_match.group(1),
                    'line': line_num
                })
            
            # 查找箭头函数
            arrow_match = re.match(r'^(\w+)\s*=\s*\(', stripped)
            if arrow_match:
                functions.append({
                    'name': arrow_match.group(1),
                    'line': line_num,
                    'type': 'arrow'
                })
            
            # 查找类定义
            class_match = re.match(r'^class\s+(\w+)', stripped)
            if class_match:
                classes.append({
                    'name': class_match.group(1),
                    'line': line_num
                })
            
            # 查找导入
            if stripped.startswith('import '):
                imports.append({
                    'type': 'import',
                    'module': stripped[7:],
                    'line': line_num
                })
        
        return {
            'functions': functions[:20],
            'classes': classes[:20],
            'imports': imports[:20]
        }
    
    def _analyze_java_structure(self, content: str) -> Dict[str, Any]:
        """分析Java代码结构"""
        import re
        
        classes = []
        methods = []
        imports = []
        
        lines = content.split('\n')
        
        for line_num, line in enumerate(lines, 1):
            stripped = line.strip()
            
            # 查找类定义
            class_match = re.match(r'^public\s+class\s+(\w+)', stripped)
            if class_match:
                classes.append({
                    'name': class_match.group(1),
                    'line': line_num
                })
            
            # 查找方法定义
            method_match = re.match(r'^public\s+.*?\s+(\w+)\s*\(', stripped)
            if method_match:
                methods.append({
                    'name': method_match.group(1),
                    'line': line_num
                })
            
            # 查找导入
            if stripped.startswith('import '):
                imports.append({
                    'type': 'import',
                    'module': stripped[7:],
                    'line': line_num
                })
        
        return {
            'classes': classes[:20],
            'methods': methods[:20],
            'imports': imports[:20]
        }
    
    def _chunk_code(self, content: str, ext: str) -> List[str]:
        """代码分块"""
        if not content:
            return []
        
        # 如果代码较短，不需要分块
        if len(content) <= self.max_chunk_size:
            return [content]
        
        chunks = []
        start = 0
        
        while start < len(content):
            # 计算块的结束位置
            end = start + self.max_chunk_size
            
            if end >= len(content):
                chunks.append(content[start:])
                break
            
            # 尝试在代码结构边界处分割
            chunk_end = self._find_code_boundary(content, start, end, ext)
            if chunk_end == start:
                # 如果没有结构边界，尝试在空行处分割
                chunk_end = self._find_empty_line_boundary(content, start, end)
            
            chunks.append(content[start:chunk_end])
            
            # 计算下一个块的起始位置（考虑重叠）
            start = max(start + 1, chunk_end - self.chunk_overlap)
        
        return chunks
    
    def _find_code_boundary(self, text: str, start: int, end: int, ext: str) -> int:
        """找到代码结构边界"""
        search_text = text[start:end]
        
        # 根据语言查找结构边界
        if ext == '.py':
            # Python: 函数、类定义
            patterns = [
                r'\ndef\s+\w+\s*\(',
                r'\nclass\s+\w+',
                r'\nif\s+__name__\s*==\s*[\'"]__main__[\'"]'
            ]
        elif ext in ['.js', '.ts']:
            # JavaScript/TypeScript: 函数、类定义
            patterns = [
                r'\nfunction\s+\w+\s*\(',
                r'\nclass\s+\w+',
                r'\nconst\s+\w+\s*=\s*\(',
                r'\nlet\s+\w+\s*=\s*\(',
                r'\nvar\s+\w+\s*=\s*\('
            ]
        elif ext == '.java':
            # Java: 类、方法定义
            patterns = [
                r'\npublic\s+class\s+\w+',
                r'\npublic\s+.*?\s+\w+\s*\(',
                r'\nprivate\s+.*?\s+\w+\s*\(',
                r'\nprotected\s+.*?\s+\w+\s*\('
            ]
        else:
            # 其他语言：通用模式
            patterns = [
                r'\n\n\n+',  # 多个空行
                r'\n\s*#+\s+',  # 注释标题
            ]
        
        import re
        
        for pattern in patterns:
            matches = list(re.finditer(pattern, search_text))
            if matches:
                # 返回第一个匹配的位置
                return start + matches[0].start() + 1
        
        return start
    
    def _find_empty_line_boundary(self, text: str, start: int, end: int) -> int:
        """找到空行边界"""
        search_text = text[start:end]
        
        # 查找双空行
        double_newline_pos = search_text.find('\n\n')
        if double_newline_pos != -1:
            return start + double_newline_pos + 2
        
        # 查找单空行
        single_newline_pos = search_text.find('\n')
        if single_newline_pos != -1:
            return start + single_newline_pos + 1
        
        return end