"""
统一应用配置管理
"""

from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """应用配置类"""
    
    
    # 服务器配置
    API_HOST: str = Field(default="0.0.0.0", description="API服务主机")
    API_PORT: int = Field(default=8010, description="API服务端口")
    DEBUG: bool = Field(default=True, description="调试模式")
    
    # 数据路径配置
    FOLDER_PATH: str = Field(default="./data/input", description="输入文件路径")
    CACHE_DIR: str = Field(default="./data/cache", description="缓存目录")
    LOGS_DIR: str = Field(default="./data/logs", description="日志目录")
    
    # 图数据库模块配置
    # Neo4j 配置
    NEO4J_URL: str = Field(default="bolt://localhost:7687", description="Neo4j连接URL")
    NEO4J_USERNAME: str = Field(default="neo4j", description="Neo4j用户名")
    NEO4J_PASSWORD: str = Field(default="jydADMIN@123", description="Neo4j密码")
    
    # 文档处理配置
    CHUNK_SIZE: int = Field(default=1000, description="文本块大小")
    CHUNK_OVERLAP: int = Field(default=150, description="文本块重叠大小")
    BATCH_SIZE: int = Field(default=10, description="批处理大小")
    NORMALIZE_WHITESPACE: bool = Field(default=True, description="是否规范化空白字符")
    
    # 知识图谱配置
    ALLOWED_NODES: List[str] = Field(
        default=["实体", "概念", "事件", "属性", "人物", "组织", "地点"],
        description="允许的节点类型"
    )
    ALLOWED_RELATIONSHIPS: List[str] = Field(
        default=["包含", "关联", "导致", "属于", "影响", "作用于"],
        description="允许的关系类型"
    )
    
    # Text2SQL模块配置
    # 数据库配置
    DATABASE_URL: str = Field(default="sqlite:///./data/my_sql.db", description="SQLite数据库URL")
    DEFAULT_QUERY_DB_URL: Optional[str] = Field(default=None, description="默认查询数据库URL")
    
    # Schema配置
    USE_TEST_SQL_FIRST: bool = Field(default=True, description="优先使用test.sql中的建表语句")
    TEST_SQL_PATH: str = Field(default="./data/test.sql", description="test.sql文件路径")
    
    # 本地模型配置（两个模块共享）
    LOCAL_LLM_URL: str = Field(default="http://localhost:8800", description="本地LLM服务URL")
    LOCAL_LLM_MODEL: str = Field(default="qwen3", description="本地LLM模型名称")
    LOCAL_EMBEDDING_URL: str = Field(default="http://localhost:9997", description="本地嵌入模型URL")
    LOCAL_EMBEDDING_MODEL: str = Field(default="bce-embedding-base_v1", description="本地嵌入模型名称")
    
    # 重排序配置（图数据库模块）
    RERANK_API_URL: str = Field(default="http://localhost:9997", description="重排序服务URL")
    RERANK_MODEL: str = Field(default="bce-reranker-base_v1", description="重排序模型名称")
    RERANK_ENABLED: bool = Field(default=True, description="是否启用重排序")
    RERANK_TIMEOUT: int = Field(default=30, description="重排序服务超时时间(秒)")
    RERANK_TOP_K: int = Field(default=10, description="重排序返回结果数量")
    RERANK_THRESHOLD: float = Field(default=0.1, description="重排序分数阈值")
    
    
    # 日志配置
    LOG_LEVEL: str = Field(default="INFO", description="日志级别")
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "allow"


# 创建默认配置实例
settings = Settings()