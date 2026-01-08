"""
模型选择器
"""

import os
import logging
import requests
from typing import Dict, Any
from langchain_community.llms import Tongyi
from langchain_community.embeddings import DashScopeEmbeddings
from ..models.local_models import LocalQwenLLM, LocalBCEEmbeddings
from .exceptions import ModelError

logger = logging.getLogger(__name__)


class ModelSelector:
    """模型选择器 - 优先使用API，失败时回退到本地模型"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        # 添加调试日志
        logger.info("🔧 ModelSelector初始化配置:")
        logger.info(f"API_KEY: {config.get('api_key', 'NOT_SET')}")
        logger.info(f"LOCAL_LLM_URL: {config.get('local_llm_url', 'NOT_SET')}")
        logger.info(f"LOCAL_EMBEDDING_URL: {config.get('local_embedding_url', 'NOT_SET')}")
        logger.info(f"LOCAL_LLM_MODEL: {config.get('local_llm_model', 'NOT_SET')}")
        logger.info(f"LLM_MODEL_NAME: {config.get('llm_model_name', 'NOT_SET')}")

    def detect_api_available(self) -> bool:
        """检测阿里云 DashScope API 是否可用"""
        api_key = self.config.get('api_key')
        if not api_key or api_key == "your-api-key-here":
            return False

        try:
            headers = {"Authorization": f"Bearer {api_key}"}
            response = requests.get(
                "https://dashscope.aliyuncs.com/compatible-mode/v1/models",
                headers=headers,
                timeout=5
            )
            return response.status_code == 200
        except Exception:
            return False

    def get_llm(self):
        """获取LLM模型"""
        try:
            logger.info("🤖 开始获取LLM模型...")
            api_available = self.detect_api_available()
            logger.info(f"🔍 API可用性检测结果: {api_available}")
            
            if api_available:
                logger.info("✅ 检测到阿里云 DashScope API，使用 Qwen API 模型")
                logger.info(f"📋 使用模型: {self.config['llm_model_name']}")
                return Tongyi(
                    model_name=self.config['llm_model_name'],
                    temperature=0,
                    dashscope_api_key=self.config['api_key']
                )
            else:
                logger.info("🔄 未检测到 API，回退到本地 Qwen3 模型")
                base_url = self.config.get("local_llm_url", "http://localhost:8000")
                model_name = self.config.get("local_llm_model", "qwen3")
                logger.info(f"📋 使用本地模型: {model_name}")
                logger.info(f"🌐 本地服务URL: {base_url}")
                
                # 测试本地服务连接
                import requests
                try:
                    test_url = f"{base_url}/v1/models"
                    logger.info(f"🔧 测试本地服务连接: {test_url}")
                    response = requests.get(test_url, timeout=5)
                    logger.info(f"📡 本地服务响应状态: {response.status_code}")
                    if response.status_code == 200:
                        logger.info("✅ 本地服务连接成功")
                    else:
                        logger.warning(f"⚠️ 本地服务响应异常: {response.status_code}")
                except Exception as conn_error:
                    logger.error(f"❌ 本地服务连接失败: {str(conn_error)}")
                
                return LocalQwenLLM(
                    base_url=base_url,
                    model_name=model_name
                )
        except Exception as e:
            logger.error(f"❌ 获取LLM模型失败: {str(e)}")
            raise ModelError(f"获取LLM模型失败: {str(e)}")

    def get_embeddings(self):
        """获取嵌入模型"""
        try:
            logger.info("🔢 开始获取嵌入模型...")
            api_available = self.detect_api_available()
            logger.info(f"🔍 嵌入模型API可用性检测结果: {api_available}")
            
            if api_available:
                logger.info("✅ 检测到阿里云 DashScope API，使用 BCE 嵌入 API")
                return DashScopeEmbeddings(dashscope_api_key=self.config['api_key'])
            else:
                logger.info("🔄 未检测到 API，回退到本地 BCE 嵌入模型")
                base_url = self.config.get("local_embedding_url", "http://localhost:9997")
                model_name = self.config.get("local_embedding_model", "bce-embedding-base_v1")
                logger.info(f"📋 使用本地嵌入模型: {model_name}")
                logger.info(f"🌐 本地嵌入服务URL: {base_url}")
                
                # 测试本地嵌入服务连接
                import requests
                try:
                    test_url = f"{base_url}/v1/models"
                    logger.info(f"🔧 测试本地嵌入服务连接: {test_url}")
                    response = requests.get(test_url, timeout=5)
                    logger.info(f"📡 本地嵌入服务响应状态: {response.status_code}")
                    if response.status_code == 200:
                        logger.info("✅ 本地嵌入服务连接成功")
                    else:
                        logger.warning(f"⚠️ 本地嵌入服务响应异常: {response.status_code}")
                except Exception as conn_error:
                    logger.error(f"❌ 本地嵌入服务连接失败: {str(conn_error)}")
                
                return LocalBCEEmbeddings(
                    base_url=base_url,
                    model_name=model_name
                )
        except Exception as e:
            logger.error(f"❌ 获取嵌入模型失败: {str(e)}")
            raise ModelError(f"获取嵌入模型失败: {str(e)}")