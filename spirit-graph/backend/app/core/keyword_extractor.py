"""
基于大模型的关键词提取器
替代jieba分词，提供语义理解能力
"""

import asyncio
import json
import logging
from typing import List, Dict, Any
from ..core.exceptions import ModelError

logger = logging.getLogger(__name__)

class KeywordExtractor:
    """基于大模型的关键词提取器"""
    
    def __init__(self, llm):
        self.llm = llm
        self.extraction_prompt = """
请从用户问题中提取最重要的关键词和概念。

要求：
1. 提取真正重要的名词、动词、形容词等实义词
2. 过滤掉"什么"、"如何"、"为什么"等疑问词
3. 过滤掉"的"、"了"、"是"等虚词
4. 每个关键词长度至少2个字符
5. 按重要性排序，最多返回10个关键词

用户问题：{question}

请直接返回关键词列表，用逗号分隔：
关键词：
"""
    
    async def extract_keywords(self, question: str) -> List[str]:
        """提取关键词"""
        try:
            prompt = self.extraction_prompt.format(question=question)
            response = await self._run_llm_query(prompt)
            
            # 清理响应文本
            response = response.strip()
            if response.startswith("关键词："):
                response = response[4:]
            if response.startswith("关键词:"):
                response = response[3:]
            
            # 分割关键词（支持中英文逗号）
            keywords = []
            for keyword in response.replace(",", "，").split("，"):
                keyword = keyword.strip()
                if len(keyword) >= 2:
                    keywords.append(keyword)
            
            # 限制数量
            keywords = keywords[:10]
            
            logger.info(f"从问题 '{question}' 中提取关键词: {keywords}")
            return keywords
            
        except Exception as e:
            logger.error(f"关键词提取失败: {e}")
            # 备用方案：使用简单分词
            return self._fallback_extraction(question)
    
    def _fallback_extraction(self, question: str) -> List[str]:
        """备用关键词提取方案"""
        # 简单的过滤规则
        stop_words = {
            "什么", "如何", "为什么", "怎么", "哪些", "哪里", "何时", "谁",
            "的", "了", "是", "在", "有", "和", "与", "或", "但", "如果",
            "这", "那", "这个", "那个", "这些", "那些", "一个", "一些"
        }
        
        # 按字符分割
        words = []
        current_word = ""
        
        for char in question:
            if char.strip():  # 非空白字符
                current_word += char
                if len(current_word) >= 2:
                    words.append(current_word)
                    current_word = ""
        
        # 过滤停用词
        keywords = [word for word in words if word not in stop_words]
        
        logger.info(f"备用提取关键词: {keywords}")
        return keywords[:10]  # 最多10个
    
    async def _run_llm_query(self, prompt: str) -> str:
        """运行LLM查询"""
        if self.llm is None:
            raise ModelError("LLM模型未初始化")
        try:
            return await asyncio.to_thread(self.llm.invoke, prompt)
        except Exception as e:
            raise ModelError(f"LLM查询失败: {str(e)}")


# 全局实例
_keyword_extractor = None

def get_keyword_extractor(llm) -> KeywordExtractor:
    """获取关键词提取器实例"""
    global _keyword_extractor
    # 如果LLM变化或未初始化，重新创建
    if _keyword_extractor is None or _keyword_extractor.llm != llm:
        _keyword_extractor = KeywordExtractor(llm)
    return _keyword_extractor