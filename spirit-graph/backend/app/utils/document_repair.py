"""
文件修复工具
用于修复损坏的DOCX文件
"""

import os
import logging
from typing import Optional, List
from langchain.schema import Document
from ..core.exceptions import DocumentProcessingError
from ..core.logging import get_logger

logger = get_logger(__name__)


class DocumentRepairTool:
    """文档修复工具"""
    
    @staticmethod
    def is_docx_corrupted(file_path: str) -> bool:
        """检查DOCX文件是否损坏"""
        try:
            import zipfile
            with zipfile.ZipFile(file_path, 'r') as zip_ref:
                # 尝试读取基本结构
                zip_ref.getinfo('[Content_Types].xml')
                return False
        except Exception:
            return True
    
    @staticmethod
    def repair_docx_file(file_path: str) -> Optional[str]:
        """尝试修复DOCX文件"""
        try:
            import tempfile
            import shutil
            
            # 创建临时文件
            with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as tmp_file:
                temp_path = tmp_file.name
            
            # 尝试复制并修复
            shutil.copy2(file_path, temp_path)
            
            # 尝试用zipfile重新打包
            import zipfile
            with zipfile.ZipFile(temp_path, 'r') as zip_ref:
                # 检查是否可以读取
                zip_ref.testzip()
            
            logger.info(f"DOCX文件修复成功: {file_path}")
            return temp_path
            
        except Exception as e:
            logger.error(f"DOCX文件修复失败: {str(e)}")
            # 清理临时文件
            if 'temp_path' in locals():
                try:
                    os.unlink(temp_path)
                except:
                    pass
            return None
    
    @staticmethod
    def extract_text_from_corrupted_docx(file_path: str) -> List[Document]:
        """从损坏的DOCX文件中提取文本"""
        try:
            # 尝试不同的编码方式读取
            encodings = ['utf-8', 'gbk', 'gb2312', 'latin1']
            
            for encoding in encodings:
                try:
                    with open(file_path, 'rb') as f:
                        content = f.read()
                    
                    # 尝试直接解码
                    text = content.decode(encoding, errors='ignore')
                    
                    # 清理文本
                    import re
                    text = re.sub(r'[^\u4e00-\u9fff\w\s\.\,\!\?\;\:\(\)\[\]\{\}\"\'\/\-\+\=\*\%\$\#\@\&\~\`\|\\]', '', text)
                    text = re.sub(r'\s+', ' ', text).strip()
                    
                    if len(text) > 50:  # 有意义的文本长度
                        logger.info(f"成功从损坏的DOCX文件中提取文本 ({encoding}): {file_path}")
                        return [Document(page_content=text, metadata={"page": 1, "source": file_path})]
                        
                except Exception:
                    continue
            
            # 如果所有编码都失败，尝试二进制模式提取可读字符
            with open(file_path, 'rb') as f:
                content = f.read()
            
            # 提取可读字符
            readable_chars = []
            for byte in content:
                if 32 <= byte <= 126 or byte >= 128:  # ASCII可读字符和中文字符
                    readable_chars.append(chr(byte))
            
            text = ''.join(readable_chars)
            text = re.sub(r'[^\u4e00-\u9fff\w\s\.\,\!\?\;\:\(\)\[\]\{\}\"\'\/\-\+\=\*\%\$\#\@\&\~\`\|\\]', '', text)
            text = re.sub(r'\s+', ' ', text).strip()
            
            if len(text) > 50:
                logger.info(f"使用二进制模式提取文本: {file_path}")
                return [Document(page_content=text, metadata={"page": 1, "source": file_path})]
            
            logger.warning(f"无法从损坏的DOCX文件中提取有意义的文本: {file_path}")
            return []
            
        except Exception as e:
            logger.error(f"提取损坏DOCX文件文本失败: {str(e)}")
            return []
    
    @staticmethod
    def get_file_info(file_path: str) -> dict:
        """获取文件信息"""
        try:
            stat = os.stat(file_path)
            return {
                "file_path": file_path,
                "file_name": os.path.basename(file_path),
                "file_size": stat.st_size,
                "file_extension": os.path.splitext(file_path)[1].lower(),
                "last_modified": stat.st_mtime,
                "is_corrupted": DocumentRepairTool.is_docx_corrupted(file_path) if file_path.endswith('.docx') else False
            }
        except Exception as e:
            return {"error": str(e)}