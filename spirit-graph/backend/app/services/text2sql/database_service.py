import importlib
from typing import Dict, Any, List, Optional
import sqlalchemy
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
import pandas as pd
from app.config.settings import settings
from app.services.text2sql.schemas.schemas import DatabaseConnection
from .schema_cache import schema_cache_service

class DatabaseService:
    """数据库连接和查询服务"""
    
    def __init__(self):
        self.connections: Dict[int, sqlalchemy.engine.Engine] = {}
    
    def get_engine(self, db_connection) -> sqlalchemy.engine.Engine:
        """创建数据库引擎"""
        # 处理不同类型的输入
        if hasattr(db_connection, 'id'):
            # DatabaseConnection 对象
            conn_id = db_connection.id
            db_type = db_connection.db_type
            host = db_connection.host
            port = db_connection.port
            database = db_connection.database
            username = db_connection.username
            password = db_connection.password
        else:
            # 字典类型
            conn_id = id(db_connection)  # 使用对象id作为缓存键
            db_type = db_connection.get('db_type', 'postgresql')
            host = db_connection.get('host', 'localhost')
            port = db_connection.get('port', 5432)
            database = db_connection.get('database', 'postgres')
            username = db_connection.get('username', 'postgres')
            password = db_connection.get('password', '')
        
        # 清除旧的连接缓存，确保使用最新的连接信息
        if conn_id in self.connections:
            del self.connections[conn_id]
        
        # 构建数据库连接URL
        if db_type == "mysql":
            url = f"mysql+pymysql://{username}:{password}@{host}:{port}/{database}"
        elif db_type == "postgresql":
            url = f"postgresql://{username}:{password}@{host}:{port}/{database}"
        elif db_type == "sqlite":
            url = f"sqlite:///{database}"
        else:
            raise ValueError(f"Unsupported database type: {db_type}")
        
        engine = create_engine(url, echo=settings.debug)
        self.connections[conn_id] = engine
        return engine
    
    def test_connection(self, db_connection) -> bool:
        """测试数据库连接"""
        try:
            engine = self.get_engine(db_connection)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception as e:
            print(f"Database connection failed: {e}")
            # 打印更详细的错误信息
            import traceback
            traceback.print_exc()
            return False
    
    def get_schema_info(self, db_connection) -> Dict[str, Any]:
        """获取数据库表结构信息（使用缓存）"""
        try:
            # 使用缓存管理器获取schema信息
            cached_schema = schema_cache_service.get_schema_info(db_connection)
            
            if cached_schema:
                return cached_schema
            
            # 回退到原始方法
            basic_schema = self._get_basic_schema_info(db_connection)
            # 转换为新格式
            return self._convert_to_new_format(basic_schema)
            
        except Exception as e:
            print(f"Failed to get schema info: {e}")
            # 回退到原始方法
            basic_schema = self._get_basic_schema_info(db_connection)
            return self._convert_to_new_format(basic_schema)
    
    def get_schema_info_legacy(self, db_connection) -> Dict[str, Any]:
        """获取数据库表结构信息（旧格式，用于兼容性）"""
        try:
            # 获取新格式schema
            new_schema = self.get_schema_info(db_connection)
            
            # 转换为旧格式，保持兼容性
            schema_info = {}
            for table_name, table_data in new_schema.items():
                schema_info[table_name] = table_data.get("columns", [])
            
            return schema_info
            
        except Exception as e:
            print(f"Failed to get schema info legacy: {e}")
            return self._get_basic_schema_info(db_connection)
    
    def refresh_schema_info(self, db_connection) -> Dict[str, Any]:
        """刷新数据库结构缓存"""
        try:
            # 直接使用基本方法获取最新schema
            basic_schema = self._get_basic_schema_info(db_connection)
            return self._convert_to_new_format(basic_schema)
            
        except Exception as e:
            print(f"Failed to refresh schema info: {e}")
            return {}
    
    def _convert_to_new_format(self, basic_schema: Dict[str, List]) -> Dict[str, Any]:
        """将旧格式schema转换为新格式"""
        new_schema = {}
        for table_name, columns in basic_schema.items():
            new_schema[table_name] = {
                "columns": columns,
                "indexes": [],
                "comment": "",
                "table_type": "table"
            }
        return new_schema
    
    def get_cache_info(self, db_connection) -> Dict[str, Any]:
        """获取缓存信息"""
        return schema_cache_service.get_cache_stats()
    
    def _get_basic_schema_info(self, db_connection) -> Dict[str, Any]:
        """获取基本的数据库表结构信息（回退方法）"""
        try:
            # 处理不同类型的输入
            if hasattr(db_connection, 'db_type'):
                db_type = db_connection.db_type
            else:
                db_type = db_connection.get('db_type', 'postgresql')
            
            engine = self.get_engine(db_connection)
            schema_info = {}
            
            if db_type == "sqlite":
                # SQLite获取表结构
                with engine.connect() as conn:
                    result = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
                    tables = [row[0] for row in result]
                    
                    for table in tables:
                        columns_result = conn.execute(text(f"PRAGMA table_info({table})"))
                        columns = []
                        for col in columns_result:
                            columns.append({
                                "name": col[1],
                                "type": col[2],
                                "nullable": not col[3],
                                "default": col[4],
                                "primary_key": col[5]
                            })
                        schema_info[table] = columns
                        
            elif db_type in ["mysql", "postgresql"]:
                # MySQL/PostgreSQL获取表结构
                with engine.connect() as conn:
                    if db_type == "mysql":
                        result = conn.execute(text("SHOW TABLES"))
                        tables = [row[0] for row in result]
                    else:  # postgresql
                        result = conn.execute(text("""
                            SELECT tablename 
                            FROM pg_tables 
                            WHERE schemaname = 'public'
                        """))
                        tables = [row[0] for row in result]
                    
                    for table in tables:
                        if db_type == "mysql":
                            # 处理MySQL保留关键字表名
                            if table.lower() in ['using', 'order', 'group', 'limit', 'having', 'where', 'select']:
                                columns_result = conn.execute(text(f"DESCRIBE `{table}`"))
                            else:
                                columns_result = conn.execute(text(f"DESCRIBE {table}"))
                        else:  # postgresql
                            columns_result = conn.execute(text(f"""
                                SELECT column_name, data_type, is_nullable, column_default
                                FROM information_schema.columns 
                                WHERE table_name = '{table}' AND table_schema = 'public'
                            """))
                        
                        columns = []
                        for col in columns_result:
                            if db_type == "mysql":
                                columns.append({
                                    "name": col[0],
                                    "type": col[1],
                                    "nullable": col[2] == "YES",
                                    "default": col[3],
                                    "primary_key": col[4] == "PRI"
                                })
                            else:  # postgresql
                                columns.append({
                                    "name": col[0],
                                    "type": col[1],
                                    "nullable": col[2] == "YES",
                                    "default": col[3],
                                    "primary_key": False
                                })
                        schema_info[table] = columns
            
            return schema_info
            
        except Exception as e:
            print(f"Failed to get basic schema info: {e}")
            return {}
    
    def execute_query(self, db_connection, sql: str) -> Dict[str, Any]:
        """执行SQL查询"""
        try:
            engine = self.get_engine(db_connection)
            
            # 安全检查：只允许SELECT查询
            sql_clean = sql.strip().upper()
            if not sql_clean.startswith("SELECT") and not sql_clean.startswith("WITH"):
                raise ValueError("Only SELECT queries are allowed for security reasons")
            
            with engine.connect() as conn:
                # 执行查询
                result = conn.execute(text(sql))
                
                # 获取列名
                columns = [column[0] for column in result.cursor.description]
                
                # 获取数据
                data = []
                for row in result:
                    row_dict = dict(zip(columns, row))
                    # 处理日期对象序列化
                    for key, value in row_dict.items():
                        if isinstance(value, (datetime, date)):
                            row_dict[key] = value.isoformat()
                    data.append(row_dict)
                
                # 对于SELECT查询，我们不需要显式提交，但可以确保事务完成
                conn.commit()
                
                return {
                    "success": True,
                    
                    "columns": columns,
                    "data": data,
                    "row_count": len(data)
                }
                
        except SQLAlchemyError as e:
            return {
                "success": False,
                "error": str(e)
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def execute_query_to_df(self, db_connection, sql: str) -> pd.DataFrame:
        """执行SQL查询并返回DataFrame"""
        try:
            engine = self.get_engine(db_connection)
            
            # 安全检查
            sql_clean = sql.strip().upper()
            if not sql_clean.startswith("SELECT") and not sql_clean.startswith("WITH"):
                raise ValueError("Only SELECT queries are allowed for security reasons")
            
            df = pd.read_sql_query(text(sql), engine)
            return df
            
        except Exception as e:
            raise Exception(f"Query execution failed: {e}")
    
    def get_schema_info_from_url(self, db_url: str) -> Dict[str, Any]:
        """从数据库URL直接获取结构信息"""
        try:
            engine = create_engine(db_url, echo=settings.debug)
            schema_info = {}
            
            # 判断数据库类型
            if db_url.startswith("sqlite"):
                # SQLite获取表结构
                with engine.connect() as conn:
                    result = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
                    tables = [row[0] for row in result]
                    
                    for table in tables:
                        columns_result = conn.execute(text(f"PRAGMA table_info({table})"))
                        columns = []
                        for col in columns_result:
                            columns.append({
                                "name": col[1],
                                "type": col[2],
                                "nullable": not col[3],
                                "default": col[4],
                                "primary_key": col[5]
                            })
                        schema_info[table] = columns
                        
            elif db_url.startswith("postgresql"):
                # PostgreSQL获取表结构
                with engine.connect() as conn:
                    result = conn.execute(text("""
                        SELECT tablename 
                        FROM pg_tables 
                        WHERE schemaname = 'public'
                        ORDER BY tablename
                    """))
                    tables = [row[0] for row in result]
                    
                    for table in tables:
                        columns_result = conn.execute(text("""
                            SELECT column_name, data_type, is_nullable, column_default
                            FROM information_schema.columns 
                            WHERE table_name = :table_name AND table_schema = 'public'
                            ORDER BY ordinal_position
                        """), {"table_name": table})
                        columns = []
                        for col in columns_result:
                            columns.append({
                                "name": col[0],
                                "type": col[1],
                                "nullable": col[2] == "YES",
                                "default": col[3]
                            })
                        schema_info[table] = columns
                    
                    # 提交事务
                    conn.commit()
                        
            elif db_url.startswith("mysql"):
                # MySQL获取表结构
                with engine.connect() as conn:
                    result = conn.execute(text("SHOW TABLES"))
                    tables = [row[0] for row in result]
                    
                    for table in tables:
                        columns_result = conn.execute(text(f"DESCRIBE {table}"))
                        columns = []
                        for col in columns_result:
                            columns.append({
                                "name": col[0],
                                "type": col[1],
                                "nullable": col[2] == "YES",
                                "default": col[4],
                                "primary_key": col[3] == "PRI"
                            })
                        schema_info[table] = columns
            
            return self._convert_to_new_format(schema_info)
            
        except Exception as e:
            print(f"获取数据库结构失败: {e}")
            return {}
    
    def execute_sql_from_url(self, db_url: str, sql: str) -> List[Dict[str, Any]]:
        """从数据库URL直接执行SQL查询"""
        try:
            engine = create_engine(db_url, echo=settings.debug)
            
            # 安全检查
            sql_clean = sql.strip().upper()
            if not sql_clean.startswith("SELECT") and not sql_clean.startswith("WITH"):
                raise ValueError("Only SELECT queries are allowed for security reasons")
            
            with engine.connect() as conn:
                result = conn.execute(text(sql))
                columns = [desc[0] for desc in result.cursor.description]
                rows = result.fetchall()
                
                # 转换为字典列表
                data = []
                for row in rows:
                    data.append(dict(zip(columns, row)))
                
                # 对于SELECT查询，我们不需要显式提交，但可以确保事务完成
                conn.commit()
                
                return data
                
        except Exception as e:
            print(f"SQL执行失败: {e}")
            return []
    
    
# 全局数据库服务实例
db_service = DatabaseService()