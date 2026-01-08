"""
异常定义
"""


class GraphRAGException(Exception):
    """Graph-RAG 基础异常"""
    pass


class ConfigurationError(GraphRAGException):
    """配置错误"""
    pass


class Neo4jConnectionError(GraphRAGException):
    """Neo4j 连接错误"""
    pass


class DocumentProcessingError(GraphRAGException):
    """文档处理错误"""
    pass


class ModelError(GraphRAGException):
    """模型错误"""
    pass


class ExtractionError(GraphRAGException):
    """提取错误"""
    pass


class QSError(GraphRAGException):
    """问答系统错误"""
    pass