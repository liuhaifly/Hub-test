"""
图谱构建服务
"""

import os
import json
import logging
import asyncio
from datetime import datetime
from typing import List, Dict, Any, Optional
from langchain_community.document_loaders import PyPDFLoader, Docx2txtLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.schema import Document
from langchain_neo4j import Neo4jGraph
from ..extractors.graph_extractor import ChineseGraphExtractor
from ..models.graph_models import GraphDocument, Node, Relationship
from ..core.exceptions import Neo4jConnectionError, DocumentProcessingError
from ..core.logging import get_logger
from ..utils.document_repair import DocumentRepairTool

logger = get_logger(__name__)


class GraphBuilder:
    """图谱构建服务"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.cache_dir = config.get('cache_dir', './cache')
        self.segments_dir = os.path.join(self.cache_dir, 'segments')
        self.complete_dir = os.path.join(self.cache_dir, 'complete')
        self.vectors_cache_dir = os.path.join(self.cache_dir, 'vectors')  # 新增：向量缓存目录
        self.vector_config_file = os.path.join(self.cache_dir, 'vector_model_config.json')
        self.graph = None
        
        # 创建缓存目录
        os.makedirs(self.segments_dir, exist_ok=True)
        os.makedirs(self.complete_dir, exist_ok=True)
        os.makedirs(self.vectors_cache_dir, exist_ok=True)  # 新增：创建向量缓存目录
        
        # 初始化时检查向量模型变化
        self._check_and_handle_vector_model_change()

    def _check_and_handle_vector_model_change(self) -> None:
        """检查并处理向量模型变化"""
        current_config = self._get_current_vector_model_config()
        saved_config = self._load_saved_vector_model_config()
        
        if saved_config is None:
            # 首次运行，保存配置
            self._save_vector_model_config(current_config)
            return
        
        # 检查模型是否变化
        if self._has_vector_model_changed(current_config, saved_config):
            logger.info("🔄 检测到embedding模型变化:")
            logger.info(f"   旧模型: {saved_config.get('api_model')}")
            logger.info(f"   新模型: {current_config.get('api_model')}")
            
            # 清空旧缓存
            self._clear_vector_cache()
            
            # 保存新配置
            self._save_vector_model_config(current_config)
    
    def _get_current_vector_model_config(self) -> Dict[str, Any]:
        """获取当前向量模型配置"""
        return {
            'model_name': self.config.get('local_embedding_model', 'unknown'),
            'model_url': self.config.get('local_embedding_url', 'unknown'),
            'api_model': self.config.get('embed_model', 'unknown'),
            'dimension': self._get_default_dimension(),  # 添加默认维度信息
            'timestamp': datetime.now().isoformat()
        }
    
    def _get_default_dimension(self) -> int:
        """获取默认向量维度"""
        # 根据配置的模型返回默认维度
        api_model = self.config.get('embed_model', '')
        local_model = self.config.get('local_embedding_model', 'bce-embedding-base_v1')
        
        # 检查API模型
        if 'dashscope' in api_model.lower() or 'text-embedding-v1' in api_model:
            return 1536  # DashScope text-embedding-v1
        # 检查本地模型
        elif 'dashscope' in local_model.lower() or 'text-embedding-v1' in local_model:
            return 1536  # DashScope text-embedding-v1
        else:
            return 768   # BCE-embedding-base_v1 默认维度
    
    def _load_saved_vector_model_config(self) -> Optional[Dict[str, Any]]:
        """加载保存的向量模型配置"""
        if not os.path.exists(self.vector_config_file):
            return None
        
        try:
            with open(self.vector_config_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"加载向量模型配置失败: {e}")
            return None
    
    def _save_vector_model_config(self, config: Dict[str, Any]) -> None:
        """保存向量模型配置"""
        try:
            with open(self.vector_config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            logger.info(f"💾 保存向量模型配置: {config['api_model']}")
        except Exception as e:
            logger.error(f"保存向量模型配置失败: {e}")
    
    def _has_vector_model_changed(self, current: Dict[str, Any], saved: Dict[str, Any]) -> bool:
        """检查向量模型是否变化"""
        return (
            current.get('model_name') != saved.get('model_name') or
            current.get('model_url') != saved.get('model_url') or
            current.get('api_model') != saved.get('api_model') or
            current.get('dimension') != saved.get('dimension')
        )
    
    def _clear_vector_cache(self) -> None:
        """清空向量缓存"""
        try:
            if os.path.exists(self.vectors_cache_dir):
                # 删除所有向量缓存文件
                for file_name in os.listdir(self.vectors_cache_dir):
                    if file_name.endswith('_vectors.json'):
                        file_path = os.path.join(self.vectors_cache_dir, file_name)
                        os.remove(file_path)
                        logger.info(f"🗑️ 删除旧向量缓存: {file_name}")
                
                logger.info("✅ 向量缓存清理完成")
        except Exception as e:
            logger.error(f"清空向量缓存失败: {e}")
    
    async def force_reprocess_all_files(self) -> None:
        """强制重新处理所有文件"""
        logger.info("🔄 强制重新处理所有文件...")
        
        # 清空所有缓存
        self._clear_all_caches()
        
        # 清理数据库中的所有文档节点和相关的文档块
        try:
            await self._run_graph_query("""
                MATCH (d:Document) 
                DETACH DELETE d
            """)
            logger.info("✅ 已清理数据库中的所有文档节点")
        except Exception as e:
            logger.error(f"清理数据库文档节点失败: {e}")
    
    def _clear_all_caches(self) -> None:
        """清空所有缓存"""
        try:
            # 清空向量缓存
            self._clear_vector_cache()
            
            # 清空完整图谱缓存
            if os.path.exists(self.complete_dir):
                for file_name in os.listdir(self.complete_dir):
                    if file_name.endswith('_full_graph.json'):
                        file_path = os.path.join(self.complete_dir, file_name)
                        os.remove(file_path)
                        logger.info(f"🗑️ 删除完整图谱缓存: {file_name}")
            
            # 清空阶段缓存
            if os.path.exists(self.segments_dir):
                for file_name in os.listdir(self.segments_dir):
                    if file_name.endswith('.json'):
                        file_path = os.path.join(self.segments_dir, file_name)
                        os.remove(file_path)
                        logger.info(f"🗑️ 删除阶段缓存: {file_name}")
            
            logger.info("✅ 所有缓存清理完成")
        except Exception as e:
            logger.error(f"清空缓存失败: {e}")

    async def _generate_or_load_vectors(self, file_hash: str, chunks: List[Document], embeddings) -> List[List[float]]:
        """生成或加载向量，优先使用缓存"""
        
        # 尝试从缓存加载
        cache_file = os.path.join(self.vectors_cache_dir, f"{file_hash}_vectors.json")
        
        if os.path.exists(cache_file):
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    cached_data = json.load(f)
                
                # 检查缓存是否有效
                if self._is_vector_cache_valid(cached_data):
                    logger.info(f"📦 使用缓存的向量: {file_hash}")
                    return [chunk["embedding"] for chunk in cached_data["chunks"]]
            except Exception as e:
                logger.warning(f"加载向量缓存失败: {e}")
        
        # 生成新向量
        logger.info(f"🔄 生成新向量: {file_hash}")
        texts = [chunk.page_content for chunk in chunks]
        vectors = await asyncio.to_thread(embeddings.embed_documents, texts)
        
        # 保存到缓存
        await self._save_vectors_to_cache(file_hash, chunks, vectors)
        
        return vectors
    
    def _is_vector_cache_valid(self, cached_data: Dict) -> bool:
        """检查向量缓存是否有效"""
        cached_model = cached_data.get("model_info", {}).get("api_model")
        current_model = self.config.get('embed_model')
        return cached_model == current_model
    
    async def _save_vectors_to_cache(self, file_hash: str, chunks: List[Document], vectors: List[List[float]]) -> None:
        """保存向量到缓存"""
        try:
            chunks_data = []
            for i, (chunk, vector) in enumerate(zip(chunks, vectors)):
                chunks_data.append({
                    "chunk_id": f"chunk_{i}",
                    "text": chunk.page_content,
                    "embedding": vector,
                    "metadata": chunk.metadata
                })
            
            cache_data = {
                "file_hash": file_hash,
                "model_info": {
                    "model_name": self.config.get('local_embedding_model'),
                    "model_url": self.config.get('local_embedding_url'),
                    "api_model": self.config.get('embed_model'),
                    "dimension": len(vectors[0]) if vectors else 0
                },
                "created_at": datetime.now().isoformat(),
                "chunks": chunks_data
            }
            
            cache_file = os.path.join(self.vectors_cache_dir, f"{file_hash}_vectors.json")
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 保存向量缓存: {file_hash}")
            
        except Exception as e:
            logger.error(f"保存向量缓存失败: {e}")

    def connect_neo4j(self) -> bool:
        """连接Neo4j数据库"""
        try:
            self.graph = Neo4jGraph(
                url=self.config['neo4j_url'],
                username=self.config['neo4j_username'],
                password=self.config['neo4j_password']
            )
            logger.info("Neo4j连接成功")
            return True
        except Exception as e:
            logger.error(f"Neo4j连接失败: {str(e)}")
            raise Neo4jConnectionError(f"Neo4j连接失败: {str(e)}")

  
    async def _get_current_embedding_dimension(self, embeddings) -> int:
        """获取当前嵌入模型的维度"""
        try:
            # 使用一个测试文本获取嵌入向量
            test_text = "测试文本"
            embedding = await asyncio.to_thread(embeddings.embed_query, test_text)
            return len(embedding)
        except Exception as e:
            logger.error(f"获取嵌入维度失败: {e}")
            return 0

    async def _get_database_embedding_dimension(self) -> Optional[int]:
        """获取数据库中已有的向量维度"""
        try:
            # 尝试获取一个样本向量
            result = await self._run_graph_query("""
                MATCH (n) WHERE n.embedding IS NOT NULL 
                RETURN n.embedding as sample_embedding
                LIMIT 1
            """)
            
            if result and result[0].get('sample_embedding'):
                return len(result[0]['sample_embedding'])
            return None
        except Exception as e:
            logger.warning(f"获取数据库向量维度失败: {e}")
            return None

    async def _ensure_vector_index_exists(self, embeddings) -> None:
        """确保向量索引存在"""
        try:
            # 检查向量索引是否存在
            result = await self._run_graph_query("""
                SHOW INDEXES YIELD name, type, labelsOrTypes, properties 
                WHERE name = 'document_chunks' AND type = 'VECTOR'
            """)
            
            if not result:
                logger.info("向量索引 'document_chunks' 不存在，正在创建...")
                # 获取向量维度
                dimension = await self._get_current_embedding_dimension(embeddings)
                if dimension > 0:
                    await self._recreate_vector_index(embeddings, dimension)
                else:
                    logger.error("无法获取向量维度，跳过索引创建")
            else:
                logger.info("向量索引 'document_chunks' 已存在")
                
        except Exception as e:
            logger.error(f"检查/创建向量索引失败: {e}")

    async def _recreate_vector_index(self, embeddings, dimension: int) -> bool:
        """重新创建向量索引"""
        try:
            logger.info(f"开始重新创建向量索引，维度: {dimension}")
            
            # 删除旧的向量索引
            await self._run_graph_query("DROP INDEX document_chunks IF EXISTS")
            logger.info("已删除旧的向量索引")
            
            # 创建新的向量索引
            await self._run_graph_query(f"""
                CREATE VECTOR INDEX document_chunks IF NOT EXISTS
                FOR (n:Document) ON (n.embedding)
                OPTIONS {{ indexConfig: {{
                    `vector.dimensions`: {dimension},
                    `vector.similarity_function`: 'cosine'
                }}}}
            """)
            logger.info(f"已创建新的向量索引，维度: {dimension}")
            
            # 验证索引是否创建成功
            result = await self._run_graph_query("SHOW INDEXES YIELD name, type, labelsOrTypes, properties, options WHERE name = 'document_chunks'")
            if result:
                logger.info(f"向量索引创建成功: {result[0]}")
            else:
                logger.warning("向量索引创建后未找到，可能存在问题")
            
            return True
        except Exception as e:
            logger.error(f"重新创建向量索引失败: {e}")
            return False

    async def _regenerate_all_embeddings(self, embeddings, dimension: int) -> bool:
        """为所有文档块重新生成嵌入向量"""
        try:
            logger.info("开始为所有文档块重新生成嵌入向量...")
            
            # 获取所有有文本但没有向量或向量维度不匹配的文档块
            chunks_to_update = await self._run_graph_query("""
                MATCH (n:Document) 
                WHERE n.text IS NOT NULL AND (n.embedding IS NULL OR size(n.embedding) <> $dimension)
                RETURN n.text as text, n
                LIMIT 1000
            """, {"dimension": dimension})
            
            if not chunks_to_update:
                logger.info("没有需要更新向量的文档块")
                return True
            
            logger.info(f"找到 {len(chunks_to_update)} 个需要更新向量的文档块")
            
            # 批量处理
            batch_size = self.config.get('batch_size', 10)
            total_updated = 0
            
            for i in range(0, len(chunks_to_update), batch_size):
                batch = chunks_to_update[i:i + batch_size]
                texts = [chunk['text'] for chunk in batch]
                
                # 批量生成嵌入向量
                batch_embeddings = await asyncio.to_thread(embeddings.embed_documents, texts)
                
                # 更新数据库
                for j, (chunk, embedding) in enumerate(zip(batch, batch_embeddings)):
                    chunk_node = chunk['n']
                    await self._run_graph_query("""
                        MATCH (n) WHERE elementId(n) = $node_id
                        SET n.embedding = $embedding
                    """, {"node_id": chunk_node.get('id'), "embedding": embedding})
                
                total_updated += len(batch)
                logger.info(f"已更新 {total_updated}/{len(chunks_to_update)} 个文档块的向量")
            
            logger.info(f"向量重新生成完成，共更新 {total_updated} 个文档块")
            return True
            
        except Exception as e:
            logger.error(f"重新生成嵌入向量失败: {e}")
            return False

    async def _handle_vector_model_change(self, embeddings) -> None:
        """处理向量模型变化"""
        try:
            # 获取当前嵌入模型的维度
            current_dimension = await self._get_current_embedding_dimension(embeddings)
            if current_dimension == 0:
                logger.error("无法获取当前嵌入模型的维度")
                return
            
            # 获取数据库中已有的向量维度
            db_dimension = await self._get_database_embedding_dimension()
            
            if db_dimension is None:
                logger.info("数据库中没有现有的向量，跳过重新向量化")
                return
            
            if current_dimension != db_dimension:
                logger.info(f"向量维度不匹配: 当前={current_dimension}, 数据库={db_dimension}")
                logger.info("开始重新向量化流程...")
                
                # 1. 重新创建向量索引
                if not await self._recreate_vector_index(embeddings, current_dimension):
                    logger.error("重新创建向量索引失败")
                    return
                
                # 2. 重新生成所有嵌入向量
                if not await self._regenerate_all_embeddings(embeddings, current_dimension):
                    logger.error("重新生成嵌入向量失败")
                    return
                
                logger.info("重新向量化完成")
            else:
                logger.info("向量维度匹配，无需重新向量化")
                
        except Exception as e:
            logger.error(f"处理向量模型变化失败: {e}")

    async def rebuild_from_folder(self, llm, embeddings) -> None:
        """重新构建知识图谱（先清空数据库）"""
        logger.info("🔄 开始重新构建知识图谱（清空数据库模式）...")
        
        if not self.graph:
            raise Neo4jConnectionError("未连接数据库")
        
        # 清空数据库
        logger.info("🗑️ 清空现有数据库...")
        await self._clear_database()
        logger.info("✅ 数据库已清空")
        
        # 清空所有缓存
        logger.info("🗑️ 清空所有缓存...")
        self._clear_all_caches()
        logger.info("✅ 所有缓存已清空")
        
        # 重新构建
        logger.info("🏗️ 开始重新构建知识图谱...")
        await self._build_from_folder_internal(llm, embeddings)
        
        logger.info("🎉 知识图谱重新构建完成！")

    async def build_from_folder(self, llm, embeddings, clear_existing: bool = False) -> None:
        """从文件夹构建知识图谱"""
        if not self.graph:
            raise Neo4jConnectionError("未连接数据库")
        
        # 检查向量模型是否发生变化（启动时已检查，这里可以再次检查）
        if self._should_regenerate_all_vectors(embeddings):
            logger.info("🔄 检测到向量模型变化，强制重新处理所有文件")
            await self.force_reprocess_all_files()
            # 不要return，继续处理所有文件
        
        # 确保向量索引存在
        await self._ensure_vector_index_exists(embeddings)
        
        # 如果需要清空现有数据
        if clear_existing:
            logger.info("🗑️ 清空现有数据库...")
            await self._clear_database()
            logger.info("✅ 数据库已清空")
        else:
            # 自动清理已删除文件的数据库记录
            logger.info("🧹 清理已删除文件的数据库记录...")
            await self.cleanup_deleted_files()
        
        # 增量构建模式：只处理新增或修改的文件
        await self._build_from_folder_internal(llm, embeddings)

    async def _build_from_folder_internal(self, llm, embeddings) -> None:
        """内部构建方法（增量模式）"""
        folder_path = self.config['folder_path']
        if not os.path.exists(folder_path):
            raise DocumentProcessingError(f"文件夹不存在: {folder_path}")

        supported_files = self._get_supported_files(folder_path)
        if not supported_files:
            logger.warning("未找到支持的文件")
            return

        transformer = ChineseGraphExtractor(
            llm,
            allowed_nodes=self.config['allowed_nodes'],
            allowed_relationships=self.config['allowed_relationships']
        )

        # 统计信息
        total_files = len(supported_files)
        cached_files = 0
        processed_files = 0

        for idx, file_path in enumerate(supported_files, 1):
            logger.info(f"【文件进度】{idx}/{total_files}  正在处理：{os.path.basename(file_path)}")
            
            # 检查文件是否已处理
            file_hash = self._generate_file_hash_from_path(file_path)
            if await self.is_file_fully_processed(file_hash, file_path):
                logger.info(f"⏭️ 文件已存在，跳过: {os.path.basename(file_path)}")
                cached_files += 1
                continue
            
            # 处理单个文件
            success = await self.process_single_file(file_path, llm, transformer, embeddings)
            if success:
                processed_files += 1
                logger.info(f"✅ 文件 {os.path.basename(file_path)} 处理完成")
            else:
                logger.error(f"❌ 文件 {os.path.basename(file_path)} 处理失败")
        
        logger.info(f"🎉 所有文件处理完成！总计: {total_files}, 跳过: {cached_files}, 新增: {processed_files}")

    async def _clear_database(self) -> None:
        """清空数据库"""
        try:
            # 删除所有节点和关系
            await self._run_graph_query("MATCH (n) DETACH DELETE n")
            logger.info("✅ 数据库已清空")
        except Exception as e:
            logger.error(f"清空数据库失败: {e}")
            raise

    async def cleanup_deleted_files(self) -> None:
        """清理已删除文件的数据库记录"""
        try:
            # 获取所有数据库中的文件记录
            result = await self._run_graph_query("""
                MATCH (d:Document) 
                WHERE d.hash IS NOT NULL AND d.path IS NOT NULL
                RETURN d.hash as hash, d.path as path, d.name as name
            """)
            
            deleted_files = []
            for record in result:
                file_path = record.get('path')
                if file_path and not os.path.exists(file_path):
                    deleted_files.append({
                        'hash': record['hash'],
                        'path': file_path,
                        'name': record['name']
                    })
            
            if deleted_files:
                logger.info(f"🗑️ 发现 {len(deleted_files)} 个已删除的文件记录，开始清理...")
                
                for file_info in deleted_files:
                    logger.info(f"清理已删除文件: {file_info['name']}")
                    await self.cleanup_file_data(file_info['hash'])
                
                logger.info(f"✅ 已清理 {len(deleted_files)} 个已删除文件的数据库记录")
            else:
                logger.info("✅ 没有发现已删除的文件记录")
            
            # 清理孤立的块节点（没有关联到任何文件节点的块）
            await self._cleanup_orphan_chunks()
            
        except Exception as e:
            logger.error(f"清理已删除文件失败: {e}")
            raise
    
    async def _cleanup_orphan_chunks(self) -> None:
        """清理孤立的块节点"""
        try:
            # 查找没有关联到任何文件节点的块节点
            # 这些块节点的特征是：没有hash属性，且没有关联到有hash的文件节点
            result = await self._run_graph_query("""
                MATCH (chunk:Document)
                WHERE chunk.hash IS NULL
                AND NOT EXISTS {
                    MATCH (chunk)-[]->(file_doc:Document)
                    WHERE file_doc.hash IS NOT NULL
                }
                RETURN count(chunk) as orphan_count
            """)
            
            orphan_count = result[0]['orphan_count'] if result else 0
            
            if orphan_count > 0:
                logger.info(f"🗑️ 发现 {orphan_count} 个孤立的块节点，开始清理...")
                
                # 删除这些孤立的块节点
                await self._run_graph_query("""
                    MATCH (chunk:Document)
                    WHERE chunk.hash IS NULL
                    AND NOT EXISTS {
                        MATCH (chunk)-[]->(file_doc:Document)
                        WHERE file_doc.hash IS NOT NULL
                    }
                    DETACH DELETE chunk
                """)
                
                logger.info(f"✅ 已清理 {orphan_count} 个孤立的块节点")
            else:
                logger.info("✅ 没有发现孤立的块节点")
                
        except Exception as e:
            logger.error(f"清理孤立块节点失败: {e}")
            # 不抛出异常，避免影响主要功能
    
    def _should_regenerate_all_vectors(self, embeddings) -> bool:
        """检查是否需要重新生成所有向量"""
        # 检查向量模型配置是否变化
        current_config = self._get_current_vector_model_config()
        saved_config = self._load_saved_vector_model_config()
        
        if saved_config and self._has_vector_model_changed(current_config, saved_config):
            return True
        
        # 检查向量维度是否变化
        if embeddings and saved_config:
            try:
                current_dimension = len(embeddings.embed_query("test"))
                saved_dimension = saved_config.get('dimension')
                if saved_dimension and current_dimension != saved_dimension:
                    return True
            except:
                pass
        
        return False
    
    def _generate_file_hash_from_path(self, file_path: str) -> str:
        """从文件路径生成文件哈希"""
        try:
            with open(file_path, 'rb') as f:
                content = f.read()
            import hashlib
            return hashlib.sha256(content).hexdigest()
        except Exception as e:
            logger.error(f"生成文件哈希失败: {e}")
            return ""

    
    def _get_supported_files(self, folder_path: str) -> List[str]:
        """获取支持的文件列表"""
        supported_files = []
        
        # 首先尝试使用增强文档服务的支持格式
        try:
            from ..services.enhanced_document_service import EnhancedDocumentService
            doc_service = EnhancedDocumentService({})
            supported_extensions = doc_service.supported_extensions
            
            # 检查supported_extensions的类型并正确处理
            all_extensions = []
            if isinstance(supported_extensions, dict):
                for parser_extensions in supported_extensions.values():
                    if isinstance(parser_extensions, list):
                        all_extensions.extend(parser_extensions)
            elif isinstance(supported_extensions, list):
                all_extensions = supported_extensions
            else:
                logger.warning(f"不支持的扩展名类型: {type(supported_extensions)}")
                all_extensions = self.config.get('supported_extensions', ['.pdf', '.docx'])
            
            logger.info(f"使用增强文档服务，支持 {len(all_extensions)} 种文件格式")
            
        except Exception as e:
            logger.warning(f"无法获取增强文档服务的支持格式，使用默认格式: {e}")
            # 回退到默认格式
            all_extensions = self.config.get('supported_extensions', ['.pdf', '.docx'])
        
        for root, dirs, files in os.walk(folder_path):
            for file in files:
                if any(file.lower().endswith(ext) for ext in all_extensions):
                    supported_files.append(os.path.join(root, file))
        
        return supported_files

    async def process_single_file(self, file_path: str, llm, transformer, embeddings=None) -> bool:
        """处理单个文件，返回是否使用了缓存"""
        file_name = os.path.basename(file_path)
        logger.info(f"📁 开始处理文件: {file_name}")

        # 文件哈希
        try:
            with open(file_path, 'rb') as f:
                file_hash = self._generate_file_hash(f.read())
            logger.info(f"🔑 文件哈希: {file_hash}")
        except Exception as e:
            logger.error(f"❌ 计算哈希失败: {e}")
            return False

        # 核心逻辑：先检查是否有完整缓存
        final_cache = self._load_graph_documents(file_hash)
        if final_cache:
            logger.info(f"📦 发现完整缓存，检查向量模型一致性...")
            
            # 检查缓存中的向量是否与当前模型一致
            cache_valid = True
            if embeddings:
                # 检查第一个缓存的GraphDocument是否有向量数据
                first_doc = final_cache[0]
                if first_doc.embedding:
                    # 获取当前模型的向量维度
                    current_dimension = await self._get_current_embedding_dimension(embeddings)
                    cache_dimension = len(first_doc.embedding)
                    
                    if current_dimension != cache_dimension:
                        logger.warning(f"⚠️ 向量维度不匹配: 当前{current_dimension} vs 缓存{cache_dimension}")
                        logger.info("🔄 重新生成向量...")
                        cache_valid = False
                    else:
                        # 进一步检查模型配置
                        saved_config = self._load_saved_vector_model_config()
                        current_model = self.config.get('embed_model')
                        cached_model = saved_config.get('api_model') if saved_config else None
                        
                        if cached_model and current_model != cached_model:
                            logger.warning(f"⚠️ 向量模型不匹配: 当前{current_model} vs 缓存{cached_model}")
                            logger.info("🔄 重新生成向量...")
                            cache_valid = False
                else:
                    logger.info("📝 缓存中没有向量数据，使用当前模型生成...")
                    cache_valid = False
            
            if cache_valid:
                logger.info("✅ 向量模型一致，使用完整缓存...")
                if await self.import_graph_documents(final_cache):
                    await self._create_document_node(file_name, file_hash, file_path, len(final_cache))
                    logger.info(f"✅ 完整缓存导入成功: {file_name}")
                    return True  # 返回True表示使用了缓存
                else:
                    logger.warning("⚠️ 完整缓存导入失败，尝试重新处理...")
            else:
                logger.info("🔄 向量模型不一致，仅重新生成向量...")
                
                # 情况1：有complete缓存但向量模型不匹配 - 仅重新生成向量
                # 加载文本分块
                split_cache = self._load_stage_cache(file_hash, "split")
                if split_cache:
                    docs = [Document(page_content=doc["page_content"], metadata=doc.get("metadata", {})) 
                           for doc in split_cache]
                    logger.info(f"📦 使用缓存的文本分块: {len(docs)} 段")
                else:
                    # 重新分割文本
                    docs = await self._load_and_split_file(file_path)
                    if not docs:
                        logger.warning(f"文件 {file_name} 加载后没有内容")
                        return False
                    
                    # 保存分块缓存
                    self._save_stage_cache(
                        [{"page_content": d.page_content, "metadata": d.metadata} for d in docs],
                        file_hash, "split"
                    )
                    logger.info(f"✂️ 文本分割完成: {len(docs)} 段")
                
                # 生成新向量
                vectors = None
                if embeddings:
                    vectors = await self._generate_or_load_vectors(file_hash, docs, embeddings)
                
                # 重构GraphDocument，使用新的向量但保持原有的节点和关系
                all_graph_docs = []
                for i, (doc, original_graph_doc) in enumerate(zip(docs, final_cache)):
                    # 使用原有的节点和关系，仅更新向量和源文档
                    new_graph_doc = GraphDocument(
                        nodes=original_graph_doc.nodes,
                        relationships=original_graph_doc.relationships,
                        source=doc,  # 使用新的Document对象
                        embedding=vectors[i] if vectors and i < len(vectors) else None
                    )
                    all_graph_docs.append(new_graph_doc)
                
                logger.info(f"🔄 向量更新完成，重新导入图谱...")
                
                # 统一入库
                self._save_graph_documents(all_graph_docs, file_hash)
                if await self.import_graph_documents(all_graph_docs, embeddings, vectors):
                    await self._create_document_node(file_name, file_hash, file_path, len(all_graph_docs))
                    self._clean_segments_cache(file_hash, len(docs))
                    logger.info(f"✅ 向量更新完成: {file_name}")
                    return True  # 返回True表示处理成功
                else:
                    logger.error(f"❌ 向量更新失败: {file_name}")
                    return False
        else:
            logger.info(f"🔧 未发现完整缓存，开始处理文件: {file_name}")

        # 情况2：完全没有缓存 - 需要完整处理
        # 加载或分块文本
        docs = await self._load_and_split_file(file_path)
        if not docs:
            logger.warning(f"文件 {file_name} 加载后没有内容")
            return False

        # 保存分块缓存
        self._save_stage_cache(
            [{"page_content": d.page_content, "metadata": d.metadata} for d in docs],
            file_hash, "split"
        )
        logger.info(f"✂️ 文本分割完成: {len(docs)} 段")

        # 生成向量（使用智能缓存）
        vectors = None
        if embeddings:
            vectors = await self._generate_or_load_vectors(file_hash, docs, embeddings)

        # 处理文档片段
        all_graph_docs = []
        try:
            for i, doc in enumerate(docs):
                self._progress_bar(i + 1, len(docs), "🔍 处理中")
                # 为每个文档片段传递对应的向量
                doc_vector = vectors[i] if vectors and i < len(vectors) else None
                graph_doc = await self._process_single_segment(transformer, doc, file_hash, i, embeddings, doc_vector)
                all_graph_docs.append(graph_doc)
        finally:
            self._clear_progress_bar()  # 清理进度条

        # 统一入库
        self._save_graph_documents(all_graph_docs, file_hash)
        if await self.import_graph_documents(all_graph_docs, embeddings, vectors):
            await self._create_document_node(file_name, file_hash, file_path, len(all_graph_docs))
            self._clean_segments_cache(file_hash, len(docs))
            logger.info(f"✅ 文件处理完成: {file_name}")
            return True  # 返回True表示处理成功
        else:
            logger.error(f"❌ 文件导入失败: {file_name}")
            return False

    async def _load_and_split_file(self, file_path: str) -> List[Document]:
        """加载并分割文件 - 使用增强的文档服务"""
        # 文件验证
        if not os.path.exists(file_path):
            logger.error(f"文件不存在: {file_path}")
            return []
        
        if os.path.getsize(file_path) == 0:
            logger.error(f"文件为空: {file_path}")
            return []
        
        try:
            # 使用增强的文档服务
            from ..services.enhanced_document_service import EnhancedDocumentService
            
            # 创建配置
            doc_config = {
                'chunk_size': self.config['chunk_size'],
                'chunk_overlap': self.config['chunk_overlap'],
                'normalize_whitespace': self.config.get("normalize_whitespace", True)
            }
            
            # 创建文档服务实例
            doc_service = EnhancedDocumentService(doc_config)
            
            # 加载并分割文档
            documents = await doc_service.load_and_split_document(file_path)
            
            if not documents:
                logger.warning(f"文件 {os.path.basename(file_path)} 加载后没有内容")
                # 尝试获取原始解析结果以提供更详细的错误信息
                try:
                    raw_result = await doc_service.parse_document_raw(file_path)
                    if raw_result.metadata.get('extraction_warning'):
                        logger.warning(f"PDF解析警告: {raw_result.metadata['extraction_warning']}")
                        logger.warning(f"建议: {raw_result.metadata.get('recommendation', '请检查文档是否为扫描件')}")
                    elif raw_result.error:
                        logger.error(f"PDF解析错误: {raw_result.error}")
                except Exception as inner_e:
                    logger.debug(f"无法获取详细错误信息: {inner_e}")
                return []
            
            # 转换为LangChain Document格式
            pages = []
            for i, doc in enumerate(documents):
                # 使用解析器的chunks作为分页
                if hasattr(doc, 'metadata') and 'chunk_index' in doc.metadata:
                    page_num = doc.metadata.get('chunk_index', i) + 1
                else:
                    page_num = i + 1
                
                # 添加文件路径到metadata
                metadata = doc.metadata.copy() if hasattr(doc, 'metadata') else {}
                metadata.update({
                    'source': file_path,
                    'page': page_num
                })
                
                pages.append(Document(page_content=doc.page_content, metadata=metadata))
            
            logger.info(f"✅ 使用增强文档服务成功加载文件: {len(pages)} 个片段")
            return pages
            
        except Exception as e:
            logger.error(f"使用增强文档服务加载文件失败: {str(e)}")
            # 回退到原始方法
            return await self._load_and_split_file_fallback(file_path)
    
    async def _load_and_split_file_fallback(self, file_path: str) -> List[Document]:
        """回退的文件加载方法"""
        file_ext = os.path.splitext(file_path)[1].lower()
        
        try:
            if file_ext == '.pdf':
                loader = PyPDFLoader(file_path)
                pages = await asyncio.to_thread(loader.load)
            elif file_ext == '.docx':
                # DOCX文件特殊处理
                try:
                    # 首先检查文件是否损坏
                    if DocumentRepairTool.is_docx_corrupted(file_path):
                        logger.warning(f"检测到损坏的DOCX文件，尝试修复: {file_path}")
                        pages = DocumentRepairTool.extract_text_from_corrupted_docx(file_path)
                        if not pages:
                            logger.error(f"无法修复损坏的DOCX文件: {file_path}")
                            return []
                    else:
                        loader = Docx2txtLoader(file_path)
                        pages = await asyncio.to_thread(loader.load)
                        pages = [Document(page_content=p.page_content, metadata={"page": i + 1})
                                 for i, p in enumerate(pages)]
                except Exception as docx_error:
                    logger.error(f"DOCX文件加载失败，尝试修复: {str(docx_error)}")
                    # 尝试从损坏的文件中提取文本
                    pages = DocumentRepairTool.extract_text_from_corrupted_docx(file_path)
                    if not pages:
                        logger.error(f"无法从损坏的DOCX文件中提取文本: {file_path}")
                        return []
                    # 确保所有页面都是Document对象
                    pages = [page if isinstance(page, Document) else Document(page_content=str(page), metadata={"page": 1}) 
                             for page in pages]
            else:
                logger.error(f"不支持的文件格式: {file_ext}")
                return []
        except Exception as e:
            logger.error(f"文件加载失败: {str(e)}")
            return []

        # 规范化空白字符
        normalized_pages = []
        for page in pages:
            # 确保page是Document对象
            if not isinstance(page, Document):
                if isinstance(page, str):
                    page = Document(page_content=page, metadata={"page": 1})
                else:
                    logger.warning(f"跳过非Document对象: {type(page)}")
                    continue
            
            if self.config.get("normalize_whitespace", True):
                content = self._normalize_whitespace(page.page_content)
                normalized_pages.append(Document(page_content=content, metadata=page.metadata))
            else:
                normalized_pages.append(page)

        # 文本分割
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.config['chunk_size'],
            chunk_overlap=self.config['chunk_overlap']
        )
        return splitter.split_documents(normalized_pages)

    async def _process_single_segment(self, transformer, doc: Document, file_hash: str, segment_index: int, embeddings=None, doc_vector=None):
        """处理单个文档片段"""
        cache = self._load_stage_cache(file_hash, f"graph_{segment_index}")
        if cache:
            graph_doc = self._rebuild_graph_doc(cache)
            # 如果有向量，添加到graph_doc中
            if doc_vector:
                graph_doc.embedding = doc_vector
            return graph_doc

        graph_docs = await asyncio.to_thread(transformer.convert_to_graph_documents, [doc])
        graph_doc = graph_docs[0]
        
        # 如果有向量，添加到graph_doc中
        if doc_vector:
            graph_doc.embedding = doc_vector

        self._save_stage_cache({
            "nodes": [{"id": n.id, "type": n.type, "properties": n.properties} for n in graph_doc.nodes],
            "relationships": [{"source": r.source.id, "target": r.target.id,
                               "type": r.type, "properties": r.properties} for r in graph_doc.relationships],
            "source": {"page_content": doc.page_content, "metadata": doc.metadata},
            "embedding": doc_vector  # 保存向量到缓存
        }, file_hash, f"graph_{segment_index}")
        
        return graph_doc

    async def _run_graph_query(self, query: str, params: Optional[Dict] = None) -> Any:
        """运行图谱查询"""
        return await asyncio.to_thread(self.graph.query, query, params or {})

    async def import_graph_documents(self, graph_docs: List[GraphDocument], embeddings=None, vectors=None) -> bool:
        """导入图谱文档到数据库"""
        try:
            # 首先使用 langchain 的 add_graph_documents 方法导入基本图谱结构
            # 但先清理metadata，避免复杂的Map类型导致错误
            cleaned_graph_docs = []
            for doc in graph_docs:
                # 创建一个新的GraphDocument，但清理metadata
                cleaned_source = Document(
                    page_content=doc.source.page_content,
                    metadata={}  # 清空metadata，避免复杂Map类型
                )
                cleaned_graph_docs.append(GraphDocument(
                    nodes=doc.nodes,
                    relationships=doc.relationships,
                    source=cleaned_source
                ))
            
            await asyncio.to_thread(self.graph.add_graph_documents, cleaned_graph_docs, include_source=True)
            
            # 为文档块添加向量，优先使用GraphDocument中的向量
            await self._add_embeddings_to_chunks_with_cache(graph_docs, embeddings, vectors)
            
            return True
        except Exception as e:
            logger.error(f"图谱导入失败: {str(e)}")
            return False

    async def _add_embeddings_to_chunks_with_cache(self, graph_docs: List[GraphDocument], embeddings=None, vectors=None) -> None:
        """为文档块添加嵌入向量，优先使用缓存的向量"""
        try:
            # 收集所有文档块的文本和向量
            chunks_to_process = []
            
            for i, graph_doc in enumerate(graph_docs):
                # 获取源文档的内容作为文档块
                if hasattr(graph_doc.source, 'page_content'):
                    # 优先使用GraphDocument中的向量
                    if hasattr(graph_doc, 'embedding') and graph_doc.embedding:
                        chunks_to_process.append({
                            'text': graph_doc.source.page_content,
                            'embedding': graph_doc.embedding,
                            'metadata': graph_doc.source.metadata,
                            'has_cached_vector': True
                        })
                    # 其次使用传入的向量
                    elif vectors and i < len(vectors):
                        chunks_to_process.append({
                            'text': graph_doc.source.page_content,
                            'embedding': vectors[i],
                            'metadata': graph_doc.source.metadata,
                            'has_cached_vector': True
                        })
                    else:
                        chunks_to_process.append({
                            'text': graph_doc.source.page_content,
                            'embedding': None,
                            'metadata': graph_doc.source.metadata,
                            'has_cached_vector': False
                        })
            
            if not chunks_to_process:
                return
            
            # 为没有缓存向量的文档块生成向量
            if embeddings:
                chunks_without_vectors = [chunk for chunk in chunks_to_process if not chunk['has_cached_vector']]
                if chunks_without_vectors:
                    texts = [chunk['text'] for chunk in chunks_without_vectors]
                    new_embeddings = await asyncio.to_thread(embeddings.embed_documents, texts)
                    
                    # 将新生成的向量添加到对应的chunk中
                    for i, chunk in enumerate(chunks_without_vectors):
                        chunk['embedding'] = new_embeddings[i]
            
            # 更新数据库中的文档块
            for i, chunk in enumerate(chunks_to_process):
                # 将metadata转换为JSON字符串，避免Neo4j的Map类型限制
                metadata_json = json.dumps(chunk['metadata'], ensure_ascii=False) if chunk['metadata'] else None
                
                # 始终存储文本内容，即使没有向量
                if chunk['embedding']:
                    # 有向量时存储所有信息
                    await self._run_graph_query("""
                        MATCH (d:Document) 
                        WHERE d.text = $text OR (d.text IS NULL AND d.id CONTAINS $chunk_id)
                        SET d.text = $text, 
                            d.embedding = $embedding,
                            d.metadata = $metadata,
                            d.vector_model = $model_name,
                            d.vector_dimension = $dimension,
                            d.vector_updated = datetime()
                    """, {
                        "text": chunk['text'],
                        "chunk_id": f"chunk_{i}",
                        "embedding": chunk['embedding'],
                        "metadata": metadata_json,
                        "model_name": self.config.get('embed_model'),
                        "dimension": len(chunk['embedding'])
                    })
                else:
                    # 没有向量时只存储文本内容和元数据
                    await self._run_graph_query("""
                        MATCH (d:Document) 
                        WHERE d.text = $text OR (d.text IS NULL AND d.id CONTAINS $chunk_id)
                        SET d.text = $text, 
                            d.metadata = $metadata
                    """, {
                        "text": chunk['text'],
                        "chunk_id": f"chunk_{i}",
                        "metadata": metadata_json
                    })
            
            logger.info(f"已为 {len(chunks_to_process)} 个文档块添加嵌入向量")
            
        except Exception as e:
            logger.error(f"添加嵌入向量失败: {e}")

    async def _add_embeddings_to_chunks(self, graph_docs: List[GraphDocument], embeddings) -> None:
        """为文档块添加嵌入向量（保持向后兼容）"""
        return await self._add_embeddings_to_chunks_with_cache(graph_docs, embeddings)

    async def is_file_fully_processed(self, file_hash: str, file_path: str = None) -> bool:
        """检查文件是否已完全处理，包括向量模型兼容性和文件是否存在"""
        # 首先检查文件是否在文件系统中存在
        if file_path and not os.path.exists(file_path):
            logger.info(f"文件 {file_path} 已被删除，需要清理数据库")
            # 清理该文件的数据库记录
            await self.cleanup_file_data(file_hash)
            return False
        
        # 检查数据库中是否存在该文件记录
        query = "MATCH (d:Document {hash: $hash}) RETURN count(d) > 0 as exists"
        try:
            result = await asyncio.to_thread(self.graph.query, query, {"hash": file_hash})
            file_exists = result[0]["exists"] if result else False
            
            if not file_exists:
                return False
            
            # 检查向量模型兼容性
            current_config = self._get_current_vector_model_config()
            saved_config = self._load_saved_vector_model_config()
            
            # 如果没有保存的配置，视为需要重新处理
            if not saved_config:
                logger.info(f"文件 {file_hash} 存在但没有向量模型配置，需要重新处理")
                return False
            
            # 检查模型是否变化
            if self._has_vector_model_changed(current_config, saved_config):
                logger.info(f"文件 {file_hash} 存在但向量模型已变化，需要重新处理")
                return False
            
            # 检查数据库中的向量维度是否匹配当前模型
            try:
                vector_check_query = """
                    MATCH (d:Document {hash: $hash})-[]-(chunk:Document) 
                    WHERE chunk.embedding IS NOT NULL 
                    RETURN chunk.embedding as embedding LIMIT 1
                """
                vector_result = await asyncio.to_thread(self.graph.query, vector_check_query, {"hash": file_hash})
                
                if vector_result and vector_result[0].get("embedding"):
                    db_dimension = len(vector_result[0]["embedding"])
                    current_dimension = current_config.get('dimension', 0)
                    
                    if current_dimension > 0 and db_dimension != current_dimension:
                        logger.info(f"文件 {file_hash} 向量维度不匹配 (数据库: {db_dimension}, 当前: {current_dimension})，需要重新处理")
                        return False
            except Exception as e:
                logger.warning(f"检查向量维度失败: {e}")
                # 如果检查失败，安全起见返回False让文件重新处理
                return False
            
            return True
            
        except Exception as e:
            logger.warning(f"检查文件处理状态失败: {e}")
            return False

    async def cleanup_file_data(self, file_hash: str) -> None:
        """清理特定文件的旧数据"""
        # 删除文档节点及其相关的所有文档块节点
        await self._run_graph_query("""
            MATCH (d:Document {hash: $hash})
            OPTIONAL MATCH (d)-[]-(chunk:Document)
            DETACH DELETE d, chunk
        """, {"hash": file_hash})
        logger.info(f"已清理文件 {file_hash} 的旧数据")

    async def _create_document_node(self, name: str, hash_value: str, path: str, count: int) -> None:
        """创建文档节点"""
        await self._run_graph_query("""
        CREATE (d:Document {
            name: $name, hash: $hash, path: $path,
            processed: true, segment_count: $count, timestamp: datetime()
        })
        """, {
            "name": name,
            "hash": hash_value,
            "path": path,
            "count": count
        })

    
    def _generate_file_hash(self, content: bytes) -> str:
        """生成文件哈希"""
        import hashlib
        return hashlib.sha256(content).hexdigest()

    def _normalize_whitespace(self, text: str) -> str:
        """规范化空白字符"""
        import re
        return re.sub(r'\s+', ' ', text.strip())

    def _progress_bar(self, current: int, total: int, desc: str = "片段") -> None:
        """显示进度条"""
        if total <= 1:
            return  # 单个片段不显示进度条
        percent = int(100 * current / total)
        bar = "█" * (percent // 2) + "-" * (50 - percent // 2)
        print(f"\r{desc} [{bar}] {percent:3d}%  ({current}/{total})", end="", flush=True)
    
    def _clear_progress_bar(self) -> None:
        """清理进度条"""
        print("\r" + " " * 80 + "\r", end="", flush=True)

    def _save_stage_cache(self, data: Any, file_hash: str, stage: str) -> None:
        """保存阶段缓存"""
        cache_file = os.path.join(self.segments_dir, f"{file_hash}_{stage}.json")
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load_stage_cache(self, file_hash: str, stage: str) -> Any:
        """加载阶段缓存"""
        cache_file = os.path.join(self.segments_dir, f"{file_hash}_{stage}.json")
        if not os.path.exists(cache_file):
            return None
        
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return None

    def _save_graph_documents(self, all_graph_documents: List[GraphDocument], file_hash: str) -> None:
        """保存图谱文档缓存"""
        serializable_docs = []
        for doc in all_graph_documents:
            nodes = [{"id": n.id, "type": n.type, "properties": dict(n.properties)} for n in doc.nodes]
            relationships = [{"source": r.source.id, "target": r.target.id,
                              "type": r.type, "properties": dict(r.properties)}
                             for r in doc.relationships]
            source_doc = {"page_content": doc.source.page_content, 
                          "metadata": dict(doc.source.metadata)}
            serializable_docs.append({
                "nodes": nodes, "relationships": relationships, "source": source_doc, "embedding": doc.embedding
            })

        cache_file = os.path.join(self.complete_dir, f"{file_hash}_full_graph.json")
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(serializable_docs, f, ensure_ascii=False, indent=2)
        logger.info(f"Complete cache saved to: {cache_file}")

    def _load_graph_documents(self, file_hash: str) -> Optional[List[GraphDocument]]:
        """加载图谱文档缓存"""
        cache_file = os.path.join(self.complete_dir, f"{file_hash}_full_graph.json")
        if not os.path.exists(cache_file):
            return None

        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                serializable_docs = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load cache file: {e}")
            return None

        graph_documents = []
        for doc_data in serializable_docs:
            try:
                nodes = [Node(**node_data) for node_data in doc_data["nodes"]]
                node_map = {n.id: n for n in nodes}
                relationships = [Relationship(
                    source=node_map[r["source"]],
                    target=node_map[r["target"]],
                    type=r["type"],
                    properties=r["properties"]
                ) for r in doc_data["relationships"]]
                
                source_data = doc_data["source"]
                
                # 处理不同格式的source数据
                if isinstance(source_data, str):
                    # 如果source是字符串，创建一个简单的Document对象
                    source = Document(page_content=source_data, metadata={})
                elif isinstance(source_data, dict):
                    # 如果source是字典，检查是否有必要的字段
                    if "page_content" in source_data:
                        metadata = source_data.get("metadata", {})
                        source = Document(page_content=source_data["page_content"], metadata=metadata)
                    else:
                        # 如果没有page_content字段，把整个dict作为metadata
                        source = Document(page_content=str(source_data), metadata=source_data)
                else:
                    # 其他情况，转换为字符串
                    source = Document(page_content=str(source_data), metadata={})
                
                # 获取向量数据
                embedding = doc_data.get("embedding")
                
                graph_documents.append(GraphDocument(
                    nodes=nodes, relationships=relationships, source=source, embedding=embedding
                ))
            except Exception as e:
                logger.error(f"Failed to rebuild graph document: {e}")
                continue
        return graph_documents if graph_documents else None

    def _rebuild_graph_doc(self, cache_data: Dict) -> GraphDocument:
        """重建图谱文档"""
        try:
            nodes = [Node(**n) for n in cache_data["nodes"]]
            node_map = {n.id: n for n in nodes}
            relationships = [Relationship(
                source=node_map[r["source"]],
                target=node_map[r["target"]],
                type=r["type"],
                properties=r["properties"]
            ) for r in cache_data["relationships"]]
            
            source_data = cache_data["source"]
            
            # 处理不同格式的source数据
            if isinstance(source_data, str):
                # 如果source是字符串，创建一个简单的Document对象
                source = Document(page_content=source_data, metadata={})
            elif isinstance(source_data, dict):
                # 如果source是字典，检查是否有必要的字段
                if "page_content" in source_data:
                    metadata = source_data.get("metadata", {})
                    source = Document(page_content=source_data["page_content"], metadata=metadata)
                else:
                    # 如果没有page_content字段，把整个dict作为metadata
                    source = Document(page_content=str(source_data), metadata=source_data)
            else:
                # 其他情况，转换为字符串
                source = Document(page_content=str(source_data), metadata={})
            
            # 获取向量数据
            embedding = cache_data.get("embedding")
            
            return GraphDocument(nodes=nodes, relationships=relationships, source=source, embedding=embedding)
        except Exception as e:
            logger.error(f"重建图谱文档失败: {e}")
            raise

    def _clean_segments_cache(self, file_hash: str, total_segments: int) -> None:
        """清理片段缓存"""
        for i in range(total_segments):
            cache_file = os.path.join(self.segments_dir, f"{file_hash}_graph_{i}.json")
            if os.path.exists(cache_file):
                os.remove(cache_file)
        
        progress_file = os.path.join(self.segments_dir, f"{file_hash}_progress.json")
        if os.path.exists(progress_file):
            os.remove(progress_file)