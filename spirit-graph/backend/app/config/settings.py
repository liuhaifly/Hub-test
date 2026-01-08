"""
应用配置管理
"""

from typing import List
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """应用配置类"""
    
    # 数据路径配置
    folder_path: str = Field(default="./data/input", description="输入文件路径")
    cache_dir: str = Field(default="./data/cache", description="缓存目录")
    logs_dir: str = Field(default="./data/logs", description="日志目录")
    
    # API 配置
    api_key: str = Field(default="", description="API密钥，留空则使用本地模型")
    llm_model_name: str = Field(default="qwen-plus", description="LLM模型名称")
    embed_model: str = Field(default="bce-embedding-base_v1", description="嵌入模型名称")
    
    # Neo4j 配置
    neo4j_url: str = Field(default="bolt://localhost:7687", description="Neo4j连接URL", alias="NEO4J_URL")
    neo4j_username: str = Field(default="neo4j", description="Neo4j用户名", alias="NEO4J_USERNAME")
    neo4j_password: str = Field(default="", description="Neo4j密码", alias="NEO4J_PASSWORD")
    
    # 文档处理配置
    chunk_size: int = Field(default=600, description="文本块大小")
    chunk_overlap: int = Field(default=80, description="文本块重叠大小")
    supported_extensions: List[str] = Field(default=[".pdf", ".docx"], description="支持的文件扩展名")
    batch_size: int = Field(default=10, description="批处理大小")
    normalize_whitespace: bool = Field(default=True, description="是否规范化空白字符")
    
    # 知识图谱配置
    allowed_nodes: List[str] = Field(
        default=["实体", "概念", "事件", "属性", "人物", "组织", "地点"],
        description="允许的节点类型"
    )
    allowed_relationships: List[str] = Field(
        default=["包含", "关联", "导致", "属于", "影响", "作用于"],
        description="允许的关系类型"
    )
    
    # 大语言模型配置
    local_llm_url: str = Field(default="http://localhost:8800", description="本地LLM服务URL")
    local_llm_model: str = Field(default="qwen3", description="本地LLM模型名称")

    # 嵌入模型配置
    local_embedding_url: str = Field(default="http://localhost:9997", description="本地嵌入模型URL")
    local_embedding_model: str = Field(default="bce-embedding-base_v1", description="本地嵌入模型名称")
    
    # 重排序配置
    rerank_api_url: str = Field(default="http://localhost:9997", description="重排序服务URL")
    rerank_model: str = Field(default="bce-reranker-base_v1", description="重排序模型名称")
    rerank_enabled: bool = Field(default=True, description="是否启用重排序")
    rerank_timeout: int = Field(default=30, description="重排序服务超时时间(秒)")
    rerank_top_k: int = Field(default=10, description="重排序返回结果数量")
    rerank_threshold: float = Field(default=0.1, description="重排序分数阈值")
    
    # Text2SQL 配置
    debug: bool = Field(default=False, description="是否开启调试模式", alias="DEBUG")
    database_url: str = Field(default="sqlite:///./data/my_sql.db", description="默认数据库URL")
    default_query_db_url: str = Field(default="", description="默认查询数据库URL", alias="DEFAULT_QUERY_DB_URL")
    qwen_api_key: str = Field(default="", description="Qwen API密钥", alias="QWEN_API_KEY")
    qwen_api_base: str = Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1", description="Qwen API基础URL", alias="QWEN_API_BASE")
    qwen_model: str = Field(default="qwen-plus", description="Qwen模型名称", alias="QWEN_MODEL")
    use_test_sql_first: bool = Field(default=True, description="是否优先使用测试SQL", alias="USE_TEST_SQL_FIRST")
    test_sql_path: str = Field(default="./data/cache/test.sql", description="测试SQL文件路径", alias="TEST_SQL_PATH")
    
    # CORS 配置
    cors_origins: List[str] = Field(default=["*"], description="CORS允许的源")
    cors_allow_credentials: bool = Field(default=True, description="CORS是否允许凭证")
    cors_allow_methods: List[str] = Field(default=["*"], description="CORS允许的方法")
    cors_allow_headers: List[str] = Field(default=["*"], description="CORS允许的头部")
    
    # API 配置
    api_host: str = Field(default="0.0.0.0", description="API服务主机", alias="API_HOST")
    api_port: int = Field(default=8010, description="API服务端口", alias="API_PORT")
    
    # 日志配置
    log_level: str = Field(default="INFO", description="日志级别", alias="LOG_LEVEL")
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# 创建默认配置实例
settings = Settings()