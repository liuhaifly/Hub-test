"""
统一FastAPI应用主文件
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from app.api.graph import router as graph_router
from app.api.text2sql import router as text2sql_router
from app.config.settings import settings
from app.shared.logging import setup_logging

# CORS配置常量
CORS_ORIGINS = ["*"]
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_METHODS = ["*"]
CORS_ALLOW_HEADERS = ["*"]

# 设置日志
setup_logging(
    level=settings.log_level,
    logs_dir=settings.logs_dir,
    log_file="unified_api.log"
)

# 启动时自动生成地理信息CSV文件
print("🔄 检查地理信息CSV文件...")
try:
    from app.services.text2sql.geo_csv_generator import update_geo_csv
    if settings.default_query_db_url:
        success = update_geo_csv(settings.default_query_db_url)
        if success:
            print("✅ 地理信息CSV文件更新完成")
        else:
            print("⚠️  地理信息CSV文件更新失败，将使用现有文件")
    else:
        print("⚠️  未配置数据库，跳过CSV文件更新")
except Exception as e:
    print(f"⚠️  地理信息CSV文件更新出错: {str(e)}")
    print("💡 将使用现有CSV文件继续启动")

print()

# 创建FastAPI应用
app = FastAPI(
    title="Unified Graph-RAG & Text2SQL API",
    description="统一图数据库和Text2SQL服务的API接口",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 添加CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=CORS_ALLOW_CREDENTIALS,
    allow_methods=CORS_ALLOW_METHODS,
    allow_headers=CORS_ALLOW_HEADERS,
)

# 注册路由
app.include_router(graph_router, prefix="/api/v1/graph", tags=["Graph-RAG"])
app.include_router(text2sql_router, prefix="/api/v1/sql", tags=["Text2SQL"])

@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "Unified Graph-RAG & Text2SQL API Server",
        "version": "2.0.0",
        "docs": "/docs",
        "graph_endpoints": "/api/v1/graph",
        "sql_endpoints": "/api/v1/sql",
        "status": "running"
    }

@app.get("/health")
async def health():
    """统一健康检查"""
    return {
        "status": "healthy",
        "service": "Unified API",
        "version": "2.0.0",
        "modules": {
            "graph_rag": "active",
            "text2sql": "active"
        },
        "timestamp": "2025-01-01T00:00:00Z"
    }

@app.get("/api/v1/graph/health")
async def graph_health():
    """图数据库模块健康检查"""
    return {
        "status": "healthy",
        "module": "Graph-RAG",
        "version": "1.0.0",
        "database": "Neo4j",
        "features": [
            "document_processing",
            "knowledge_graph", 
            "qa_system",
            "entity_extraction"
        ]
    }

@app.get("/api/v1/sql/health")
async def sql_health():
    """Text2SQL模块健康检查"""
    return {
        "status": "healthy", 
        "module": "Text2SQL",
        "version": "1.0.0",
        "database": "Multi-DB Support",
        "features": [
            "natural_language_to_sql",
            "database_query",
            "chat_interface",
            "schema_analysis"
        ]
    }

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )