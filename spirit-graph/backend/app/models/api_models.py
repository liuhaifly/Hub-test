"""
API数据模型
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class DocumentRequest(BaseModel):
    """文档处理请求"""
    file_path: str = Field(description="文件路径")
    options: Dict[str, Any] = Field(default_factory=dict, description="处理选项")


class DocumentResponse(BaseModel):
    """文档处理响应"""
    success: bool = Field(description="是否成功")
    message: str = Field(description="响应消息")
    document_id: Optional[str] = Field(None, description="文档ID")
    processing_time: Optional[float] = Field(None, description="处理时间")


class QARequest(BaseModel):
    """问答请求"""
    question: str = Field(description="问题")
    context: Optional[str] = Field(None, description="上下文")
    options: Dict[str, Any] = Field(default_factory=dict, description="处理选项")


class QAResponse(BaseModel):
    """问答响应"""
    success: bool = Field(description="是否成功")
    answer: str = Field(description="答案")
    sources: List[str] = Field(default_factory=list, description="来源文档")
    processing_time: float = Field(description="处理时间")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")


class GraphRequest(BaseModel):
    """图谱构建请求"""
    options: Dict[str, Any] = Field(default_factory=dict, description="构建选项")


class GraphResponse(BaseModel):
    """图谱构建响应"""
    success: bool = Field(description="是否成功")
    message: str = Field(description="响应消息")
    nodes_count: int = Field(default=0, description="节点数量")
    relationships_count: int = Field(default=0, description="关系数量")
    processing_time: float = Field(description="处理时间")


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str = Field(description="状态")
    version: str = Field(description="版本")
    components: Dict[str, str] = Field(default_factory=dict, description="组件状态")
    timestamp: str = Field(description="时间戳")