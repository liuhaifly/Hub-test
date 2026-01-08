"""
Text2SQL API路由 - 完整功能实现
"""

from fastapi import APIRouter, HTTPException
from app.api.text2sql.schemas import QueryRequest, QueryResultResponse, ConfigResponse
from app.services.text2sql.chat_service import chat_service
from app.shared.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()

@router.post("/query", response_model=QueryResultResponse)
async def query_database(request: QueryRequest):
    """
    智能查询接口 - 接收用户问题，生成SQL并执行，返回技术信息
    """
    try:
        from app.config.settings import settings
        
        # 检查是否配置了默认查询数据库
        if not settings.default_query_db_url:
            raise HTTPException(
                status_code=400, 
                detail="未配置默认查询数据库，请在.env文件中设置DEFAULT_QUERY_DB_URL"
            )
        
        # 使用聊天服务处理查询
        result = await chat_service.process_message(
            session_id=request.session_id or "default",
            message=request.question,
            use_default_db=True
        )
        
        if "error" in result:
            raise HTTPException(status_code=500, detail=result["error"])
        
        return QueryResultResponse(
            question=result["question"],
            sql=result["sql"],
            result=result["result"],
            match_results=result["match_results"]
        )
        
    except Exception as e:
        logger.error(f"查询处理失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询处理失败: {str(e)}")

@router.get("/config", response_model=ConfigResponse)
async def get_config():
    """
    获取系统配置信息
    """
    try:
        from app.config.settings import settings
        
        return ConfigResponse(
            has_default_db=bool(settings.default_query_db_url),
            db_type=settings.default_query_db_url.split("://")[0] if settings.default_query_db_url else None,
            model=settings.qwen_model,
            api_base=settings.qwen_api_base,
            features=[
                "natural_language_to_sql",
                "database_query", 
                "sql_explanation",
                "schema_analysis"
            ]
        )
    except Exception as e:
        logger.error(f"获取配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取配置失败: {str(e)}")