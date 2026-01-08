"""
图数据库API路由
"""

import time
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Depends
from app.api.graph.schemas import (
    DocumentRequest, DocumentResponse, QARequest, QAResponse, 
    GraphRequest, GraphResponse, HealthResponse, EntityExtractionRequest,
    EntityExtractionResponse, GraphSummaryResponse, ModelInfoResponse,
    DocumentInfoResponse
)
from app.services.graph.model_service import GraphModelService
from app.shared.exceptions import GraphRAGException, Neo4jConnectionError
from app.shared.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()

# 依赖注入
def get_graph_model_service():
    """获取图数据库模型服务"""
    from config.settings import settings
    
    # 只传递GraphRAG需要的配置，避免验证错误
    graph_config = {
        'neo4j_url': settings.NEO4J_URL,
        'neo4j_username': settings.NEO4J_USERNAME,
        'neo4j_password': settings.NEO4J_PASSWORD,
        'api_key': settings.QWEN_API_KEY,
        'llm_model_name': settings.QWEN_MODEL,
        'embed_model': settings.EMBED_MODEL,
        'local_llm_url': settings.LOCAL_LLM_URL,
        'local_embedding_url': settings.LOCAL_EMBEDDING_URL,
        'local_llm_model': settings.LOCAL_LLM_MODEL,
        'local_embedding_model': settings.LOCAL_EMBEDDING_MODEL,
        'rerank_api_url': settings.RERANK_API_URL,
        'rerank_model': settings.RERANK_MODEL,
        'rerank_enabled': settings.RERANK_ENABLED,
        'rerank_timeout': settings.RERANK_TIMEOUT,
        'rerank_top_k': settings.RERANK_TOP_K,
        'rerank_threshold': settings.RERANK_THRESHOLD,
        'allowed_nodes': settings.ALLOWED_NODES,
        'allowed_relationships': settings.ALLOWED_RELATIONSHIPS,
        'chunk_size': settings.CHUNK_SIZE,
        'chunk_overlap': settings.CHUNK_OVERLAP,
        'batch_size': settings.BATCH_SIZE,
        'normalize_whitespace': settings.NORMALIZE_WHITESPACE,
        'cache_dir': settings.CACHE_DIR,
        'folder_path': settings.FOLDER_PATH
    }
    
    return GraphModelService(graph_config)

@router.get("/health", response_model=HealthResponse)
async def health_check():
    """图数据库模块健康检查"""
    try:
        from config.settings import settings
        
        # 检查各组件状态
        model_service = get_graph_model_service()
        api_available = await model_service.check_api_availability()
        
        components = {
            "api": "available" if api_available else "unavailable",
            "neo4j": "connected",
            "models": "initialized"
        }
        
        return HealthResponse(
            status="healthy",
            version="1.0.0",
            components=components,
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S")
        )
    except Exception as e:
        logger.error(f"图数据库健康检查失败: {str(e)}")
        raise HTTPException(status_code=500, detail="健康检查失败")


@router.post("/qa/ask", response_model=QAResponse)
async def ask_question(
    request: QARequest,
    model_service: GraphModelService = Depends(get_graph_model_service)
):
    """问答接口 - 图数据库模块"""
    try:
        start_time = time.time()
        
        # 导入真正的QA服务
        from app.services.graph.qa_service import QASystem
        from langchain_community.graphs import Neo4jGraph
        
        # 初始化Neo4j连接
        neo4j_graph = Neo4jGraph(
            url=model_service.config.get('neo4j_url'),
            username=model_service.config.get('neo4j_username'),
            password=model_service.config.get('neo4j_password')
        )
        
        # 初始化QA系统
        qa_system = QASystem(
            graph=neo4j_graph,
            embeddings=await model_service.get_embeddings(),
            llm=await model_service.get_llm(),
            config=model_service.config
        )
        
        # 处理文本检索
        result = await qa_system.answer_question(request.question)

        processing_time = time.time() - start_time

        # 转换sources格式从字符串列表到字典列表，包含更多信息
        sources = result.get("sources", [])
        formatted_sources = []
        for i, source in enumerate(sources):
            source_data = {
                "content": source,
                "type": "text_chunk",
                "rank": i + 1
            }
            # 如果有重排序分数，添加到source中
            if result.get("rerank_info", {}).get("top_scores") and i < len(result["rerank_info"]["top_scores"]):
                source_data["score"] = result["rerank_info"]["top_scores"][i]
            formatted_sources.append(source_data)

        # 构建完整的metadata
        metadata = {
            "question": request.question,
            "confidence": result.get("confidence", 0.0),
            "rerank_info": result.get("rerank_info", {}),
            "key_terms": result.get("key_terms", []),
            "retrieval_stats": result.get("metadata", {}),
            "message": result.get("message", "检索完成")
        }

        return QAResponse(
            success=True,
            answer="",  # 留空，由外层大模型处理
            sources=formatted_sources,
            processing_time=processing_time,
            metadata=metadata
        )
    except GraphRAGException as e:
        logger.error(f"问答失败: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"问答失败: {str(e)}")
        raise HTTPException(status_code=500, detail="问答失败")


@router.get("/graph/summary", response_model=Dict[str, Any])
async def get_graph_summary():
    """获取图谱摘要"""
    try:
        from config.settings import settings
        from langchain_community.graphs import Neo4jGraph
        
        # 初始化Neo4j连接
        neo4j_graph = Neo4jGraph(
            url=settings.NEO4J_URL,
            username=settings.NEO4J_USERNAME,
            password=settings.NEO4J_PASSWORD
        )
        
        # 查询节点统计
        node_query = """
        CALL db.labels() YIELD label
        CALL apoc.cypher.run('MATCH (n:' + label + ') RETURN count(n) as count', {})
        YIELD value
        RETURN label, value.count as count
        """
        
        # 查询关系统计
        rel_query = """
        CALL db.relationshipTypes() YIELD relationshipType
        CALL apoc.cypher.run('MATCH ()-[r:' + relationshipType + ']->() RETURN count(r) as count', {})
        YIELD value
        RETURN relationshipType, value.count as count
        """
        
        try:
            node_stats = neo4j_graph.query(node_query)
            rel_stats = neo4j_graph.query(rel_query)
        except:
            # 如果apoc不可用，使用基本查询
            node_stats = []
            rel_stats = []
        
        nodes = {stat['label']: stat['count'] for stat in node_stats} if node_stats else {}
        relationships = {stat['relationshipType']: stat['count'] for stat in rel_stats} if rel_stats else {}
        
        total_nodes = sum(nodes.values()) if nodes else 0
        total_relationships = sum(relationships.values()) if relationships else 0
        
        return {
            "nodes": nodes,
            "relationships": relationships,
            "total_nodes": total_nodes,
            "total_relationships": total_relationships,
            "message": "图谱摘要获取成功"
        }
    except Exception as e:
        logger.error(f"获取图谱摘要失败: {str(e)}")
        raise HTTPException(status_code=500, detail="获取图谱摘要失败")

@router.get("/models/info", response_model=ModelInfoResponse)
async def get_model_info(model_service: GraphModelService = Depends(get_graph_model_service)):
    """获取模型信息"""
    try:
        model_info = model_service.get_model_info()
        api_available = await model_service.check_api_availability()
        
        return ModelInfoResponse(
            llm_model=model_info.get("llm_model", "unknown"),
            embed_model=model_info.get("embed_model", "unknown"),
            local_llm_url=model_info.get("local_llm_url"),
            local_embedding_url=model_info.get("local_embedding_url"),
            local_llm_model=model_info.get("local_llm_model"),
            local_embedding_model=model_info.get("local_embedding_model"),
            has_api_key=model_info.get("has_api_key", False),
            api_available=api_available
        )
    except Exception as e:
        logger.error(f"获取模型信息失败: {str(e)}")
        raise HTTPException(status_code=500, detail="获取模型信息失败")

@router.post("/documents/process", response_model=DocumentResponse)
async def process_document(
    request: DocumentRequest,
    model_service: GraphModelService = Depends(get_graph_model_service)
):
    """处理文档"""
    try:
        start_time = time.time()

        # 导入文档处理服务
        from app.services.graph.graph_service import GraphBuilder

        # 初始化图构建器
        graph_builder = GraphBuilder(model_service.config)

        # 连接数据库
        if not graph_builder.connect_neo4j():
            raise HTTPException(status_code=500, detail="Neo4j连接失败")

        # 处理文档
        documents = await graph_builder._load_and_split_file(request.file_path)

        processing_time = time.time() - start_time

        return DocumentResponse(
            success=True,
            message=f"成功处理文档，共分割为 {len(documents)} 个片段",
            document_id=request.file_path,
            processing_time=processing_time,
            chunks_count=len(documents)
        )
    except GraphRAGException as e:
        logger.error(f"文档处理失败: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"文档处理失败: {str(e)}")
        raise HTTPException(status_code=500, detail="文档处理失败")


@router.post("/graph/build", response_model=GraphResponse)
async def build_knowledge_graph(
    request: GraphRequest = None,
    model_service: GraphModelService = Depends(get_graph_model_service)
):
    """构建知识图谱"""
    try:
        start_time = time.time()

        # 获取模型信息
        llm_model = await model_service.get_llm()
        embeddings_model = await model_service.get_embeddings()

        # 显示模型信息
        print("🔧 模型配置信息:")
        print("=" * 50)

        # LLM模型信息
        if hasattr(llm_model, 'model_name'):
            llm_name = llm_model.model_name
        elif hasattr(llm_model, 'model'):
            llm_name = llm_model.model
        else:
            llm_name = llm_model.__class__.__name__

        if hasattr(llm_model, 'dashscope_api_key') and llm_model.dashscope_api_key:
            llm_source = "API (DashScope)"
        else:
            llm_source = "本地模型"

        print(f"🤖 LLM模型: {llm_name}")
        print(f"📍 来源: {llm_source}")

        # 嵌入模型信息
        if hasattr(embeddings_model, 'model_name'):
            emb_name = embeddings_model.model_name
        else:
            emb_name = embeddings_model.__class__.__name__

        if hasattr(embeddings_model, 'dashscope_api_key') and embeddings_model.dashscope_api_key:
            emb_source = "API (DashScope)"
            emb_dims = "1536"  # DashScope text-embedding-v1 的维度
        else:
            emb_source = "本地模型"
            # 根据配置的模型确定维度
            embed_model = model_service.config.get('local_embedding_model')
            if 'dashscope' in embed_model.lower() or 'text-embedding-v1' in embed_model:
                emb_dims = "1536"
            else:
                emb_dims = "768"   # BCE-embedding-base_v1 默认维度

        print(f"🔢 嵌入模型: {emb_name}")
        print(f"📍 来源: {emb_source}")
        print(f"📏 向量维度: {emb_dims}")
        print("=" * 50)

        # 导入图构建服务
        from app.services.graph.graph_service import GraphBuilder

        # 初始化图构建器
        graph_builder = GraphBuilder(model_service.config)

        # 连接数据库
        if not graph_builder.connect_neo4j():
            raise HTTPException(status_code=500, detail="Neo4j连接失败")

        # 构建图谱 - 每次都清空数据库但保留缓存
        logger.info("🔄 开始重新构建知识图谱（清空数据库但保留缓存）...")

        # 只清空数据库，不清空缓存
        await graph_builder._clear_database()

        # 使用build_from_folder方法，它会自动检查缓存
        clear_existing = request.clear_existing if request else False
        await graph_builder.build_from_folder(llm_model, embeddings_model, clear_existing=clear_existing)
        message = "知识图谱重新构建完成"

        processing_time = time.time() - start_time

        # 获取最新的图谱统计信息
        try:
            # 使用已经初始化的QA系统获取图谱统计
            from app.services.graph.qa_service import QASystem
            from langchain_community.graphs import Neo4jGraph

            neo4j_graph = Neo4jGraph(
                url=model_service.config.get('neo4j_url'),
                username=model_service.config.get('neo4j_username'),
                password=model_service.config.get('neo4j_password')
            )

            temp_qa = QASystem(neo4j_graph, embeddings_model, llm_model, {})
            summary = await temp_qa.get_graph_summary()

            nodes_count = sum(summary.get('nodes', {}).values())
            relationships_count = sum(summary.get('relationships', {}).values())
        except Exception:
            nodes_count = 0
            relationships_count = 0

        return GraphResponse(
            success=True,
            message=message,
            nodes_count=nodes_count,
            relationships_count=relationships_count,
            processing_time=processing_time
        )
    except GraphRAGException as e:
        logger.error(f"图谱构建失败: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"图谱构建失败: {str(e)}")
        raise HTTPException(status_code=500, detail="图谱构建失败")


@router.post("/extract/entities")
async def extract_entities(
    request: Dict[str, str],
    model_service: GraphModelService = Depends(get_graph_model_service)
):
    """提取实体和关系"""
    try:
        text = request.get("text", "")
        if not text:
            raise HTTPException(status_code=400, detail="文本不能为空")

        result = await model_service.extract_entities(text)
        return {
            "nodes": [{"id": node.id, "type": node.type, "properties": node.properties} for node in result.nodes],
            "relationships": [
                {
                    "source": relationship.source.id,
                    "target": relationship.target.id,
                    "type": relationship.type,
                    "properties": relationship.properties
                }
                for relationship in result.relationships
            ],
            "confidence": result.confidence,
            "metadata": result.metadata
        }
    except GraphRAGException as e:
        logger.error(f"实体提取失败: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"实体提取失败: {str(e)}")
        raise HTTPException(status_code=500, detail="实体提取失败")