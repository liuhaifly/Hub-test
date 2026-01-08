"""
Text2SQL聊天服务 - 完整功能实现
"""

from typing import Dict, Any, List, Optional
import json
from datetime import datetime, date
from sqlalchemy.orm import Session
from app.shared.exceptions import Text2SQLException, DatabaseConnectionError, QueryExecutionError
from app.shared.logging import get_logger
from .llm_service import text2sql_llm_service
from app.services.text2sql.schemas.schemas import ChatMessageCreate, ChatRequest
from .database_service import DatabaseService

logger = get_logger(__name__)

class ChatService:
    """聊天服务，处理用户对话和SQL生成"""
    
    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.db_service = DatabaseService()
    
    def create_session(self, db_connection_id: int, title: str) -> Dict[str, Any]:
        """创建新的聊天会话"""
        try:
            # 这里应该使用数据库操作，暂时返回模拟结果
            return {
                "id": 1,
                "db_connection_id": db_connection_id,
                "title": title,
                "created_at": datetime.now().isoformat(),
                "message_count": 0
            }
        except Exception as e:
            logger.error(f"创建会话失败: {str(e)}")
            raise Text2SQLException(f"创建会话失败: {str(e)}")
    
    def get_session(self, session_id: int) -> Optional[Dict[str, Any]]:
        """获取聊天会话"""
        try:
            # 模拟返回
            if session_id == 1:
                return {
                    "id": session_id,
                    "title": "测试会话",
                    "db_connection_id": 1,
                    "created_at": datetime.now().isoformat()
                }
            return None
        except Exception as e:
            logger.error(f"获取会话失败: {str(e)}")
            return None
    
    def get_session_messages(self, session_id: int) -> List[Dict[str, Any]]:
        """获取会话的所有消息"""
        session = self.get_session(session_id)
        if not session:
            return []
        
        # 模拟返回历史消息
        return [
            {
                "id": 1,
                "session_id": session_id,
                "role": "user",
                "content": "测试问题",
                "message_type": "text",
                "created_at": datetime.now().isoformat()
            }
        ]
    
    def add_message(self, message: ChatMessageCreate) -> Dict[str, Any]:
        """添加消息到会话"""
        try:
            # 模拟添加消息
            return {
                "id": 1,
                "session_id": message.session_id,
                "role": message.role,
                "content": message.content,
                "message_type": message.message_type,
                "created_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"添加消息失败: {str(e)}")
            raise Text2SQLException(f"添加消息失败: {str(e)}")
    
    def process_user_message(self, chat_request: ChatRequest) -> Dict[str, Any]:
        """处理用户消息的主要逻辑"""
        
        # 验证会话
        session = self.get_session(chat_request.session_id)
        if not session:
            return {"error": "会话不存在"}
        
        try:
            from config.settings import settings

            # 从环境变量获取数据库连接信息
            db_url = settings.DEFAULT_QUERY_DB_URL
            if not db_url:
                raise Text2SQLException("未配置数据库连接URL")

            # 解析数据库URL
            from urllib.parse import urlparse
            parsed = urlparse(db_url)

            db_connection = {
                "id": 1,
                "name": f"{parsed.scheme.capitalize()}数据库",
                "db_type": parsed.scheme,
                "host": parsed.hostname,
                "port": parsed.port or (5432 if parsed.scheme == "postgresql" else 3306),
                "database": parsed.path.lstrip('/'),
                "username": parsed.username,
                "password": parsed.password
            }
            
            logger.info(f"使用数据库连接: {db_connection['name']} ({db_connection['host']}:{db_connection['port']}/{db_connection['database']})")
            
            # 添加用户消息
            user_message = ChatMessageCreate(
                session_id=chat_request.session_id,
                role="user",
                content=chat_request.message,
                message_type="text"
            )
            self.add_message(user_message)
            
            # 获取数据库结构信息
            logger.info("正在获取数据库结构信息...")
            schema_info = self.db_service.get_schema_info(db_connection)
            logger.info(f"获取到 {len(schema_info)} 张表的结构信息")
            
            # 生成SQL查询
            logger.info("正在生成SQL查询...")
            sql, match_results = text2sql_llm_service.generate_sql(
                question=chat_request.message,
                schema_info=schema_info,
                db_type=db_connection["db_type"]
            )
            logger.info(f"生成的SQL: {sql}")
            
            # 添加SQL消息
            sql_message = ChatMessageCreate(
                session_id=chat_request.session_id,
                role="assistant",
                content=sql,
                message_type="sql",
                message_metadata={"question": chat_request.message}
            )
            sql_db_message = self.add_message(sql_message)
            
            # 执行SQL查询
            logger.info("正在执行SQL查询...")
            query_result = self.db_service.execute_query(db_connection, sql)
            logger.info(f"查询结果: {query_result}")
            
            # 生成自然语言回答
            natural_response = text2sql_llm_service.generate_natural_response(
                question=chat_request.message,
                sql_result=query_result,
                generated_sql=sql,
                match_results=match_results
            )
            
            # 添加回答消息
            response_message = ChatMessageCreate(
                session_id=chat_request.session_id,
                role="assistant",
                content=natural_response,
                message_type="text",
                message_metadata={
                    "sql_result": query_result,
                    "generated_sql": sql
                }
            )
            response_db_message = self.add_message(response_message)
            
            return {
                "success": True,
                "sql": sql,
                "sql_result": query_result,
                "response": natural_response,
                "messages": [
                    {
                        "id": sql_db_message["id"],
                        "role": sql_db_message["role"],
                        "content": sql_db_message["content"],
                        "message_type": sql_db_message["message_type"],
                        "created_at": sql_db_message["created_at"]
                    },
                    {
                        "id": response_db_message["id"],
                        "role": response_db_message["role"],
                        "content": response_db_message["content"],
                        "message_type": response_db_message["message_type"],
                        "created_at": response_db_message["created_at"]
                    }
                ]
            }
            
        except Exception as e:
            logger.error(f"处理用户消息失败: {str(e)}")
            
            # 添加错误消息
            error_message = ChatMessageCreate(
                session_id=chat_request.session_id,
                role="assistant",
                content=f"处理失败: {str(e)}",
                message_type="error",
                message_metadata={"error": str(e)}
            )
            self.add_message(error_message)
            
            return {
                "success": False,
                "error": str(e)
            }
    
    def get_chat_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """获取聊天历史"""
        try:
            # 模拟返回聊天历史
            return [
                {
                    "session_id": 1,
                    "title": "测试会话",
                    "database_name": "PostgreSQL",
                    "created_at": datetime.now().isoformat(),
                    "message_count": 2,
                    "last_message": "查询所有用户"
                }
            ]
        except Exception as e:
            logger.error(f"获取聊天历史失败: {str(e)}")
            return []
    
    def delete_session(self, session_id: int) -> bool:
        """删除聊天会话"""
        try:
            session = self.get_session(session_id)
            if not session:
                return False
            
            # 模拟删除操作
            logger.info(f"删除会话 {session_id}")
            return True
        except Exception as e:
            logger.error(f"删除会话失败: {str(e)}")
            return False
    
    async def process_message(self, session_id: str, message: str, use_default_db: bool = False) -> Dict[str, Any]:
        """处理消息的简化版本，支持默认数据库，返回技术信息而非自然语言"""
        try:
            from app.config.settings import settings
            
            if use_default_db:
                # 使用默认数据库
                if not settings.default_query_db_url:
                    return {"error": "未配置默认查询数据库"}
                
                # 获取数据库结构信息
                schema_info = self.db_service.get_schema_info_from_url(settings.default_query_db_url)
                
                # 生成SQL查询，获取匹配结果
                sql, match_results = text2sql_llm_service.generate_sql(
                    question=message,
                    schema_info=schema_info,
                    db_type=settings.default_query_db_url.split("://")[0]
                )
                
                # 执行SQL查询
                result = self.db_service.execute_sql_from_url(settings.default_query_db_url, sql)
                
                # 直接返回技术信息，不生成自然语言回答
                return {
                    "question": message,
                    "sql": sql,
                    "result": result,
                    "match_results": match_results
                }
            else:
                # 使用原有的逻辑
                chat_request = ChatRequest(
                    session_id=int(session_id),
                    message=message
                )
                return self.process_user_message(chat_request)
                
        except Exception as e:
            logger.error(f"处理消息失败: {str(e)}")
            return {
                "error": f"处理失败: {str(e)}"
            }

# 全局聊天服务实例
chat_service = ChatService()