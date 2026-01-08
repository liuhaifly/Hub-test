"""
问答系统服务
"""

import logging
import asyncio
from typing import List, Dict, Any, Optional
from langchain_community.graphs import Neo4jGraph
from app.shared.exceptions import GraphRAGException
from app.shared.logging import get_logger
from app.services.graph.core.keyword_extractor import get_keyword_extractor
from .rerank_service import RerankService, RerankResult

logger = get_logger(__name__)


class QASystem:
    """问答系统服务"""
    
    def __init__(self, graph: Neo4jGraph, embeddings, llm, config: Dict[str, Any]):
        self.graph = graph
        self.embeddings = embeddings
        self.llm = llm
        self.config = config
        self.keyword_extractor = get_keyword_extractor(llm)

        # 初始化重排序服务
        self.rerank_service = RerankService(config)
        self.rerank_enabled = config.get('rerank_enabled', True)

    async def get_key_info_json(self, prompt: str) -> Dict[str, Any]:
        """获取关键信息的JSON格式结果"""
        try:
            # 使用大模型提取关键词
            key_terms = await self.keyword_extractor.extract_keywords(prompt)
            logger.info(f"🔑 提取关键词: {key_terms}")
            results = []

            # 关键词搜索
            for term in key_terms:
                term_results = await self._run_graph_query("""
                    MATCH (n) WHERE n.text IS NOT NULL
                    AND toLower(n.text) CONTAINS toLower($term)
                    RETURN n.text as content, 1.0 as score LIMIT 10
                """, {"term": term})
                logger.info(f"🔑 关键词 '{term}' 找到 {len(term_results)} 个结果")
                results.extend(term_results)

            # 向量搜索
            try:
                # 首先检查向量索引是否存在
                index_check = await self._run_graph_query("""
                    SHOW INDEXES YIELD name WHERE name = 'document_chunks'
                """)

                if not index_check:
                    logger.warning("向量索引 'document_chunks' 不存在，跳过向量搜索")
                else:
                    logger.info("🔍 开始向量搜索...")
                    embedding = await self._run_embedding_query(prompt)
                    vector_results = await self._run_graph_query("""
                        CALL db.index.vector.queryNodes('document_chunks', 10, $embedding)
                        YIELD node, score WHERE node.text IS NOT NULL AND score > 0.1
                        RETURN node.text as content, score ORDER BY score DESC
                    """, {"embedding": embedding})
                    logger.info(f"🔍 向量搜索找到 {len(vector_results)} 个结果")
                    results.extend(vector_results)
            except Exception as e:
                logger.warning(f"向量搜索失败: {e}")

            # 关系搜索
            relation_keywords = ["关系", "联系", "导致", "属于", "影响", "作用于"]
            if any(k in prompt for k in relation_keywords):
                terms_str = "|".join(key_terms)
                relation_results = await self._run_graph_query("""
                    MATCH (n)-[r]-(m) WHERE n.text IS NOT NULL AND m.text IS NOT NULL
                    AND ANY(term IN split($terms, '|') WHERE 
                        toLower(n.text) CONTAINS toLower(term)
                        OR toLower(m.text) CONTAINS toLower(term))
                    RETURN n.text as source, type(r) as relation, m.text as target LIMIT 10
                """, {"terms": terms_str})
                results.extend(relation_results)

            # 整理原始结果
            original_context = []
            seen = set()
            for r in results:
                if 'content' in r and r['content']:
                    content = r['content'].strip()
                    if content and content not in seen:
                        original_context.append(content)
                        seen.add(content)
                elif all(k in r for k in ['source', 'relation', 'target']):
                    rel_text = f"{r['source']} --[{r['relation']}]--> {r['target']}"
                    if rel_text not in seen:
                        original_context.append(rel_text)
                        seen.add(rel_text)

            # 应用重排序
            context = original_context
            rerank_info = {}

            if self.rerank_enabled and len(original_context) > 1:
                try:
                    logger.info(f"开始重排序 {len(original_context)} 个文档...")
                    async with self.rerank_service as reranker:
                        reranked_results = await reranker.rerank(
                            query=prompt,
                            documents=original_context,
                            top_k=self.config.get('rerank_top_k', 10),
                            threshold=self.config.get('rerank_threshold', 0.1)
                        )

                    # 提取重排序后的文档
                    context = [result.document for result in reranked_results]

                    # 收集重排序信息
                    rerank_info = {
                        "enabled": True,
                        "original_count": len(original_context),
                        "reranked_count": len(reranked_results),
                        "filtered_count": len(original_context) - len(reranked_results),
                        "top_scores": [result.score for result in reranked_results[:5]]
                    }

                    logger.info(f"重排序完成: {len(original_context)} -> {len(context)}")

                except Exception as e:
                    logger.warning(f"重排序失败，使用原始排序: {e}")
                    rerank_info = {
                        "enabled": False,
                        "error": str(e)
                    }
            else:
                rerank_info = {
                    "enabled": False,
                    "reason": "disabled" if not self.rerank_enabled else "insufficient_documents"
                }

            return {
                "prompt": prompt,
                "key_terms": key_terms,
                "context": context,
                "rerank_info": rerank_info,
                "status": "success"
            }
        except Exception as e:
            logger.error(f"问答处理失败: {str(e)}")
            raise GraphRAGException(f"问答处理失败: {str(e)}")

    async def answer_question(self, question: str) -> Dict[str, Any]:
        """检索相关文本源（不生成答案）"""
        try:
            # 获取相关上下文（包含关键词提取、检索和重排序）
            context_info = await self.get_key_info_json(question)
            context = context_info.get("context", [])
            rerank_info = context_info.get("rerank_info", {})
            key_terms = context_info.get("key_terms", [])

            if not context:
                return {
                    "question": question,
                    "sources": [],
                    "confidence": 0.0,
                    "rerank_info": rerank_info,
                    "key_terms": key_terms,
                    "message": "未找到相关信息"
                }

            # 计算置信度（基于检索结果数量和重排序分数）
            confidence = min(len(context) / 10.0, 1.0)
            if rerank_info.get("top_scores"):
                # 基于重排序的最高分调整置信度
                max_score = max(rerank_info["top_scores"])
                confidence = confidence * max_score

            return {
                "question": question,
                "sources": context,  # 检索排序后的文本源
                "confidence": confidence,
                "rerank_info": rerank_info,  # 重排序详细信息
                "key_terms": key_terms,  # 提取的关键词
                "metadata": {
                    "retrieval_count": len(context),
                    "has_rerank": rerank_info.get("enabled", False),
                    "original_count": rerank_info.get("original_count", len(context))
                }
            }
        except Exception as e:
            logger.error(f"文本检索失败: {str(e)}")
            raise GraphRAGException(f"文本检索失败: {str(e)}")

    async def get_graph_summary(self) -> Dict[str, Any]:
        """获取图谱摘要信息"""
        try:
            # 获取节点统计
            node_stats = await self._run_graph_query("""
                MATCH (n)
                RETURN labels(n)[0] as label, count(n) as count
                ORDER BY count DESC
            """)
            
            # 获取关系统计
            relationship_stats = await self._run_graph_query("""
                MATCH ()-[r]->()
                RETURN type(r) as type, count(r) as count
                ORDER BY count DESC
            """)
            
            # 获取文档统计
            doc_stats = await self._run_graph_query("""
                MATCH (d:Document)
                RETURN count(d) as total_docs
            """)
            
            return {
                "nodes": {stat['label']: stat['count'] for stat in node_stats},
                "relationships": {stat['type']: stat['count'] for stat in relationship_stats},
                "documents": doc_stats[0]['total_docs'] if doc_stats else 0,
                "status": "success"
            }
        except Exception as e:
            logger.error(f"获取图谱摘要失败: {str(e)}")
            raise GraphRAGException(f"获取图谱摘要失败: {str(e)}")

    async def _run_graph_query(self, query: str, params: Optional[Dict] = None) -> Any:
        """运行图谱查询"""
        return await asyncio.to_thread(self.graph.query, query, params or {})

    async def _run_embedding_query(self, text: str) -> List[float]:
        """运行嵌入查询"""
        return await asyncio.to_thread(self.embeddings.embed_query, text)

    async def _run_llm_query(self, prompt: str) -> str:
        """运行LLM查询"""
        return await asyncio.to_thread(self.llm.invoke, prompt)