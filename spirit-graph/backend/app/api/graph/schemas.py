"""
图数据库API数据模型
"""

from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from datetime import datetime


class DocumentRequest(BaseModel):
    """文档处理请求"""
    file_path: str = Field(..., description="文件路径")
    processing_options: Optional[Dict[str, Any]] = Field(default=None, description="处理选项")


class DocumentResponse(BaseModel):
    """文档处理响应"""
    success: bool = Field(..., description="是否成功")
    message: str = Field(..., description="响应消息")
    document_id: str = Field(..., description="文档ID")
    processing_time: float = Field(..., description="处理时间(秒)")
    chunks_count: Optional[int] = Field(default=None, description="文档块数量")


class QARequest(BaseModel):
    """问答请求"""
    question: str = Field(..., description="问题")
    context: Optional[str] = Field(default=None, description="上下文")
    options: Optional[Dict[str, Any]] = Field(default=None, description="选项")


class QAResponse(BaseModel):
    """问答响应"""
    success: bool = Field(..., description="是否成功")
    answer: str = Field(..., description="答案")
    sources: List[Dict[str, Any]] = Field(default=[], description="来源")
    processing_time: float = Field(..., description="处理时间(秒)")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="元数据")


class GraphRequest(BaseModel):
    """图谱构建请求"""
    clear_existing: bool = Field(default=False, description="是否清空现有数据")
    options: Optional[Dict[str, Any]] = Field(default=None, description="构建选项")


class GraphResponse(BaseModel):
    """图谱构建响应"""
    success: bool = Field(..., description="是否成功")
    message: str = Field(..., description="响应消息")
    nodes_count: int = Field(..., description="节点数量")
    relationships_count: int = Field(..., description="关系数量")
    processing_time: float = Field(..., description="处理时间(秒)")


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str = Field(..., description="状态")
    version: str = Field(..., description="版本")
    components: Dict[str, str] = Field(..., description="组件状态")
    timestamp: str = Field(..., description="时间戳")


class EntityExtractionRequest(BaseModel):
    """实体提取请求"""
    text: str = Field(..., description="待提取文本")
    options: Optional[Dict[str, Any]] = Field(default=None, description="提取选项")


class EntityExtractionResponse(BaseModel):
    """实体提取响应"""
    success: bool = Field(..., description="是否成功")
    nodes: List[Dict[str, Any]] = Field(..., description="节点列表")
    relationships: List[Dict[str, Any]] = Field(..., description="关系列表")
    confidence: float = Field(..., description="置信度")
    processing_time: float = Field(..., description="处理时间(秒)")


class GraphSummaryResponse(BaseModel):
    """图谱摘要响应"""
    nodes: Dict[str, int] = Field(..., description="节点统计")
    relationships: Dict[str, int] = Field(..., description="关系统计")
    total_nodes: int = Field(..., description="总节点数")
    total_relationships: int = Field(..., description="总关系数")
    last_updated: Optional[datetime] = Field(default=None, description="最后更新时间")


class ModelInfoResponse(BaseModel):
    """模型信息响应"""
    llm_model: str = Field(..., description="LLM模型")
    embed_model: str = Field(..., description="嵌入模型")
    local_llm_url: Optional[str] = Field(default=None, description="本地LLM URL")
    local_embedding_url: Optional[str] = Field(default=None, description="本地嵌入URL")
    local_llm_model: Optional[str] = Field(default=None, description="本地LLM模型")
    local_embedding_model: Optional[str] = Field(default=None, description="本地嵌入模型")
    has_api_key: bool = Field(..., description="是否有API密钥")
    api_available: bool = Field(..., description="API是否可用")


class DocumentInfoResponse(BaseModel):
    """文档信息响应"""
    file_path: str = Field(..., description="文件路径")
    file_size: int = Field(..., description="文件大小")
    file_type: str = Field(..., description="文件类型")
    exists: bool = Field(..., description="文件是否存在")
    last_modified: Optional[datetime] = Field(default=None, description="最后修改时间")
    processing_history: Optional[List[Dict[str, Any]]] = Field(default=None, description="处理历史")