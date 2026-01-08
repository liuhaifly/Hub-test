"""
工具函数
"""

import os
import re
from pathlib import Path
from typing import List, Dict, Any


def get_file_extension(file_path: str) -> str:
    """获取文件扩展名"""
    return Path(file_path).suffix.lower()


def is_supported_file(file_path: str, supported_extensions: List[str]) -> bool:
    """检查文件是否支持"""
    ext = get_file_extension(file_path)
    return ext in supported_extensions


def clean_text(text: str) -> str:
    """清理文本"""
    if not text:
        return ""
    
    # 移除空字节
    text = text.replace('\x00', '')
    
    # 规范化空白字符
    text = re.sub(r'\s+', ' ', text.strip())
    
    # 移除多余的空行
    text = re.sub(r'\n\s*\n', '\n\n', text)
    
    return text


def sanitize_filename(filename: str) -> str:
    """清理文件名，防止路径遍历攻击"""
    # 移除路径分隔符
    filename = filename.replace('/', '_').replace('\\', '_')
    
    # 移除其他危险字符
    filename = re.sub(r'[<>:"|?*]', '_', filename)
    
    # 限制长度
    if len(filename) > 255:
        name, ext = os.path.splitext(filename)
        filename = name[:255-len(ext)] + ext
    
    return filename


def get_file_info(file_path: str) -> Dict[str, Any]:
    """获取文件信息"""
    path = Path(file_path)
    
    if not path.exists():
        return {"error": "文件不存在"}
    
    try:
        stat = path.stat()
        return {
            "file_path": file_path,
            "file_name": path.name,
            "file_size": stat.st_size,
            "file_extension": path.suffix.lower(),
            "last_modified": stat.st_mtime,
            "is_readable": os.access(file_path, os.R_OK)
        }
    except Exception as e:
        return {"error": str(e)}


def format_file_size(size_bytes: int) -> str:
    """格式化文件大小"""
    if size_bytes == 0:
        return "0B"
    
    size_names = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    
    return f"{size_bytes:.1f}{size_names[i]}"


def validate_file_path(file_path: str, base_dir: str = None) -> bool:
    """验证文件路径安全性"""
    try:
        path = Path(file_path).resolve()
        
        # 如果指定了基础目录，确保文件在该目录下
        if base_dir:
            base_path = Path(base_dir).resolve()
            try:
                path.relative_to(base_path)
            except ValueError:
                return False
        
        # 检查文件是否存在
        return path.exists() and path.is_file()
    
    except Exception:
        return False


def get_supported_extensions() -> Dict[str, List[str]]:
    """获取所有支持的文件扩展名"""
    return {
        'text': [
            '.txt', '.md', '.html', '.htm', '.tex', '.json', '.xml', 
            '.yaml', '.yml', '.rtf', '.odt', '.epub', '.csv', '.log', 
            '.conf', '.ini', '.properties', '.sql'
        ],
        'office': ['.pdf', '.docx', '.pptx', '.xlsx'],
        'code': [
            '.py', '.js', '.ts', '.java', '.c', '.cpp', '.swift', 
            '.go', '.rb', '.php', '.css', '.scss', '.less', '.sh', '.bat'
        ]
    }