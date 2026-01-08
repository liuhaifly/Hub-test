"""
图数据库模型服务
"""

import logging
from typing import Dict, Any, Optional, List
from langchain.schema import Document
from app.shared.exceptions import ModelInitializationError, GraphRAGException
from app.shared.logging import get_logger

logger = get_logger(__name__)


class GraphModelService:
    """图数据库模型服务"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.llm = None
        self.embeddings = None
        self.model_selector = None
        
        # 延迟导入避免循环依赖
        try:
            from .core.model_selector import ModelSelector
            self.model_selector = ModelSelector(config)
        except ImportError as e:
            logger.error(f"模型选择器导入失败: {e}")
            raise ModelInitializationError(f"模型选择器导入失败: {e}")

    async def initialize(self) -> None:
        """初始化模型"""
        try:
            self.llm = self.model_selector.get_llm()
            self.embeddings = self.model_selector.get_embeddings()
            logger.info("图数据库模型初始化成功")
        except Exception as e:
            logger.error(f"图数据库模型初始化失败: {str(e)}")
            raise ModelInitializationError(f"图数据库模型初始化失败: {str(e)}")

    async def get_llm(self):
        """获取LLM模型"""
        if self.llm is None:
            await self.initialize()
        return self.llm

    async def get_embeddings(self):
        """获取嵌入模型"""
        if self.embeddings is None:
            await self.initialize()
        return self.embeddings

    async def generate_text(self, prompt: str, **kwargs) -> str:
        """生成文本"""
        try:
            llm = await self.get_llm()
            return await self._run_in_thread(llm.invoke, prompt, **kwargs)
        except Exception as e:
            logger.error(f"文本生成失败: {str(e)}")
            raise GraphRAGException(f"文本生成失败: {str(e)}")

    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """生成嵌入向量"""
        try:
            embeddings = await self.get_embeddings()
            return await self._run_in_thread(embeddings.embed_documents, texts)
        except Exception as e:
            logger.error(f"嵌入生成失败: {str(e)}")
            raise GraphRAGException(f"嵌入生成失败: {str(e)}")

    async def generate_embedding(self, text: str) -> List[float]:
        """生成单个文本的嵌入向量"""
        try:
            embeddings = await self.get_embeddings()
            return await self._run_in_thread(embeddings.embed_query, text)
        except Exception as e:
            logger.error(f"嵌入生成失败: {str(e)}")
            raise GraphRAGException(f"嵌入生成失败: {str(e)}")

    async def extract_entities(self, text: str) -> Dict[str, Any]:
        """提取实体和关系"""
        try:
            from ..extractors.graph_extractor import ChineseGraphExtractor
            
            llm = await self.get_llm()
            extractor = ChineseGraphExtractor(
                llm,
                allowed_nodes=self.config.get('allowed_nodes', []),
                allowed_relationships=self.config.get('allowed_relationships', [])
            )
            
            return await self._run_in_thread(extractor.extract, text)
        except Exception as e:
            logger.error(f"实体提取失败: {str(e)}")
            raise GraphRAGException(f"实体提取失败: {str(e)}")

    async def extract_entities_from_documents(self, documents: List[Document]) -> List[Dict[str, Any]]:
        """从文档中提取实体和关系"""
        try:
            from ..extractors.graph_extractor import ChineseGraphExtractor
            
            llm = await self.get_llm()
            extractor = ChineseGraphExtractor(
                llm,
                allowed_nodes=self.config.get('allowed_nodes', []),
                allowed_relationships=self.config.get('allowed_relationships', [])
            )
            
            return await self._run_in_thread(extractor.convert_to_graph_documents, documents)
        except Exception as e:
            logger.error(f"文档实体提取失败: {str(e)}")
            raise GraphRAGException(f"文档实体提取失败: {str(e)}")

    async def check_api_availability(self) -> bool:
        """检查API可用性"""
        try:
            return self.model_selector.detect_api_available()
        except Exception as e:
            logger.error(f"API可用性检查失败: {str(e)}")
            return False

    def get_model_info(self) -> Dict[str, Any]:
        """获取模型信息"""
        return {
            "llm_model": self.config.get('llm_model_name', 'unknown'),
            "embed_model": self.config.get('embed_model', 'unknown'),
            "local_llm_url": self.config.get('local_llm_url', 'unknown'),
            "local_embedding_url": self.config.get('local_embedding_url', 'unknown'),
            "local_llm_model": self.config.get('local_llm_model', 'unknown'),
            "local_embedding_model": self.config.get('local_embedding_model', 'unknown'),
            "has_api_key": bool(self.config.get('api_key'))
        }

    async def _run_in_thread(self, func, *args, **kwargs):
        """在线程中运行函数"""
        import asyncio
        return await asyncio.to_thread(func, *args, **kwargs)