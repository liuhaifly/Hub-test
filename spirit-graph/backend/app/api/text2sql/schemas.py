"""
Text2SQL API数据模型
"""

from typing import Dict, Any, List, Optional, Tuple
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """SQL查询请求"""
    question: str = Field(..., description="用户问题")
    session_id: Optional[str] = Field(default=None, description="会话ID")
    options: Optional[Dict[str, Any]] = Field(default=None, description="查询选项")


class QueryResponse(BaseModel):
    """SQL查询响应"""
    answer: str = Field(..., description="自然语言回答")
    sql: Optional[str] = Field(default=None, description="生成的SQL")
    result: Optional[List[Dict[str, Any]]] = Field(default=None, description="查询结果")
    error: Optional[str] = Field(default=None, description="错误信息")
    session_id: str = Field(..., description="会话ID")
    match_results: Optional[List[Dict[str, Any]]] = Field(default=None, description="匹配结果")


class QueryResultResponse(BaseModel):
    """查询结果响应 - 直接返回技术信息"""
    question: str = Field(..., description="用户提问")
    sql: str = Field(..., description="执行的SQL语句")
    result: List[Dict[str, Any]] = Field(..., description="SQL查询的结果")
    match_results: List[Tuple[str, int]] = Field(default=[], description="相似度匹配结果")


class ConfigResponse(BaseModel):
    """配置信息响应"""
    has_default_db: bool = Field(..., description="是否有默认数据库")
    db_type: Optional[str] = Field(default=None, description="数据库类型")
    model: str = Field(..., description="模型名称")
    api_base: str = Field(..., description="API地址")
    features: List[str] = Field(default_factory=list, description="功能特性")