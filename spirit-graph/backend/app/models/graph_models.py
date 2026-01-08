"""
图谱数据模型
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class Node:
    """图谱节点"""
    def __init__(self, id, type, properties=None):
        self.id = id
        self.type = type
        self.properties = properties or {}


class Relationship:
    """图谱关系"""
    def __init__(self, source, target, type, properties=None):
        self.source = source
        self.target = target
        self.type = type
        self.properties = properties or {}


class GraphDocument:
    """图谱文档"""
    def __init__(self, nodes, relationships, source, embedding=None):
        self.nodes = nodes
        self.relationships = relationships
        self.source = source
        self.embedding = embedding  # 新增：向量数据


class ExtractionResult(BaseModel):
    """提取结果"""
    nodes: List[Node] = Field(default_factory=list, description="提取的节点")
    relationships: List[Relationship] = Field(default_factory=list, description="提取的关系")
    confidence: float = Field(default=0.0, description="置信度")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    
    class Config:
        arbitrary_types_allowed = True
        extra = "allow"