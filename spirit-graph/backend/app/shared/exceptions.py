"""
统一异常处理
"""

from typing import Optional, Dict, Any
from fastapi import HTTPException, status


class BaseAPIException(HTTPException):
    """基础API异常"""
    
    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        detail: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            status_code=status_code,
            detail={
                "error_code": error_code,
                "message": message,
                "detail": detail or {}
            }
        )


class ValidationError(BaseAPIException):
    """验证错误"""
    
    def __init__(self, message: str, detail: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message=message,
            detail=detail
        )


class NotFoundError(BaseAPIException):
    """资源未找到错误"""
    
    def __init__(self, message: str, detail: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
            message=message,
            detail=detail
        )


class InternalServerError(BaseAPIException):
    """内部服务器错误"""
    
    def __init__(self, message: str = "Internal server error", detail: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="INTERNAL_ERROR",
            message=message,
            detail=detail
        )


class ServiceUnavailableError(BaseAPIException):
    """服务不可用错误"""
    
    def __init__(self, message: str, detail: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="SERVICE_UNAVAILABLE",
            message=message,
            detail=detail
        )


# 图数据库模块特定异常
class GraphRAGException(Exception):
    """Graph-RAG相关异常"""
    pass


class Neo4jConnectionError(GraphRAGException):
    """Neo4j连接异常"""
    pass


class DocumentProcessingError(GraphRAGException):
    """文档处理异常"""
    pass


class ModelInitializationError(GraphRAGException):
    """模型初始化异常"""
    pass


# Text2SQL模块特定异常
class Text2SQLException(Exception):
    """Text2SQL相关异常"""
    pass


class DatabaseConnectionError(Text2SQLException):
    """数据库连接异常"""
    pass


class SQLGenerationError(Text2SQLException):
    """SQL生成异常"""
    pass


class QueryExecutionError(Text2SQLException):
    """查询执行异常"""
    pass