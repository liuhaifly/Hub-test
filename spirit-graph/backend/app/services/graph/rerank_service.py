"""
重排序服务 - 用于Graph模块
提供基于BCE-Reranker的文档重排序功能
"""

import logging
import asyncio
import aiohttp
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from app.shared.exceptions import GraphRAGException
from app.shared.logging import get_logger

logger = get_logger(__name__)


@dataclass
class RerankResult:
    """重排序结果"""
    document: str
    score: float
    index: int


class RerankService:
    """重排序服务"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.api_url = config.get('rerank_api_url', 'http://localhost:9997').rstrip('/')
        self.model = config.get('rerank_model', 'bce-reranker-base_v1')
        self.timeout = config.get('rerank_timeout', 30)
        self.enabled = config.get('rerank_enabled', True)
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        """异步上下文管理器入口"""
        await self._ensure_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口"""
        await self.close()

    async def _ensure_session(self):
        """确保会话存在"""
        if self.session is None:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self.session = aiohttp.ClientSession(timeout=timeout)

    async def close(self):
        """关闭会话"""
        if self.session:
            await self.session.close()
            self.session = None

    async def rerank(
        self,
        query: str,
        documents: List[str],
        top_k: int = None,
        threshold: float = None
    ) -> List[RerankResult]:
        """
        重排序文档

        Args:
            query: 查询文本
            documents: 文档列表
            top_k: 返回前K个结果
            threshold: 分数阈值，低于此值的结果将被过滤

        Returns:
            重排序结果列表
        """
        if not documents:
            return []

        # 使用配置的默认值
        if top_k is None:
            top_k = self.config.get('rerank_top_k', 10)
        if threshold is None:
            threshold = self.config.get('rerank_threshold', 0.1)

        if not query.strip():
            # 如果查询为空，返回原始顺序
            return [
                RerankResult(document=doc, score=1.0, index=i)
                for i, doc in enumerate(documents)
            ]

        try:
            await self._ensure_session()

            # 准备请求数据 - 使用Xinference API格式
            payload = {
                "model": self.model,
                "query": query,
                "documents": documents
            }

            # 发送重排序请求 - 使用Xinference API路径
            async with self.session.post(
                f"{self.api_url}/v1/rerank",
                json=payload,
                headers={"Content-Type": "application/json"}
            ) as response:

                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"重排序请求失败: {response.status} - {error_text}")
                    raise GraphRAGException(f"重排序服务错误: {response.status}")

                result = await response.json()

                # 解析重排序结果 - 适配Xinference响应格式
                reranked_results = []
                for item in result.get("results", []):
                    index = int(item.get("index", 0))
                    score = float(item.get("relevance_score", 0.0))

                    # Xinference可能不返回完整文档，需要从原始列表中获取
                    if index < len(documents):
                        doc = documents[index]
                    else:
                        doc = item.get("document", "")

                    # 应用阈值过滤
                    if score >= threshold:
                        reranked_results.append(RerankResult(
                            document=doc,
                            score=score,
                            index=index
                        ))

                # 按分数排序并取前top_k个
                reranked_results.sort(key=lambda x: x.score, reverse=True)
                reranked_results = reranked_results[:top_k]

                logger.info(f"重排序完成: {len(documents)} -> {len(reranked_results)}")
                return reranked_results

        except asyncio.TimeoutError:
            logger.error(f"重排序请求超时: {self.timeout}s")
            raise GraphRAGException("重排序服务超时")
        except aiohttp.ClientError as e:
            logger.error(f"重排序服务连接失败: {e}")
            raise GraphRAGException(f"重排序服务连接失败: {e}")
        except Exception as e:
            logger.error(f"重排序处理失败: {e}")
            raise GraphRAGException(f"重排序处理失败: {e}")

    async def is_available(self) -> bool:
        """检查重排序服务是否可用"""
        if not self.enabled:
            return False

        try:
            await self._ensure_session()
            # 使用Xinference的模型列表接口来检查服务可用性
            async with self.session.get(f"{self.api_url}/v1/models") as response:
                if response.status == 200:
                    models = await response.json()
                    # 检查是否有rerank模型
                    return any(model.get("model_type") == "rerank"
                             for model in models.get("data", []))
                return False
        except:
            return False

    async def get_service_info(self) -> Dict[str, Any]:
        """获取重排序服务信息"""
        try:
            await self._ensure_session()
            async with self.session.get(f"{self.api_url}/v1/models") as response:
                if response.status == 200:
                    models = await response.json()
                    rerank_models = [model for model in models.get("data", [])
                                   if model.get("model_type") == "rerank"]
                    return {
                        "service": "Xinference",
                        "rerank_models": rerank_models,
                        "total_models": len(models.get("data", []))
                    }
                return {}
        except:
            return {}

    def validate_documents(self, documents: List[str]) -> List[str]:
        """验证并清理文档列表"""
        valid_docs = []
        for i, doc in enumerate(documents):
            if isinstance(doc, str) and doc.strip():
                valid_docs.append(doc.strip())
            else:
                logger.warning(f"跳过无效文档 {i}: {type(doc)} - {doc}")
        return valid_docs