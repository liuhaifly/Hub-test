"""
Text2SQL API模块 - 导出路由
"""

from fastapi import APIRouter
from .routes import router

# 导出路由供主应用使用
__all__ = ["router"]