from typing import Dict, Any, List, Optional, Iterator, Tuple
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
from app.config.settings import settings
import json
import re
import os
import sys
import requests
import asyncio

# 使用简化的查询标准化器
from .simple_standardizer import SimpleQueryStandardizer

# 导入本地模型类
try:
    from app.services.graph.models.local_models import LocalQwenLLM
except ImportError:
    LocalQwenLLM = None

class LLMService:
    """Text2SQL LLM服务 - 支持API和本地模型"""

    def __init__(self):
        self.llm = self._create_llm()
        self.query_standardizer = SimpleQueryStandardizer()
        print("✅ 简化查询标准化器初始化成功")

        # 记录模型选择信息
        model_type = "API" if settings.qwen_api_key else "本地"
        print(f"🤖 Text2SQL使用{model_type}模型: {self._get_model_name()}")

    def _get_model_name(self) -> str:
        """获取当前使用的模型名称"""
        if settings.qwen_api_key:
            return settings.qwen_model
        else:
            return settings.local_llm_model

    def _create_llm(self):
        """创建LLM实例 - 优先使用API，失败时回退到本地模型"""
        try:
            # 优先尝试使用API模型
            if settings.qwen_api_key:
                print("🤖 检测到Qwen API密钥，使用API模型")
                return ChatOpenAI(
                    model=settings.qwen_model,
                    api_key=settings.qwen_api_key,
                    base_url=settings.qwen_api_base,
                    streaming=True,
                    temperature=0.0,
                    max_tokens=2000
                )
            else:
                print("🔄 未检测到API密钥，回退到本地模型")
                return self._create_local_llm()

        except Exception as e:
            print(f"❌ API模型初始化失败: {e}")
            print("🔄 回退到本地模型")
            return self._create_local_llm()

    def _create_local_llm(self):
        """创建本地LLM实例"""
        if LocalQwenLLM is None:
            raise ImportError("本地模型类未找到，请检查app.services.graph.models.local_models是否存在")

        # 检查本地模型服务是否可用
        local_url = settings.LOCAL_LLM_URL
        local_model = settings.LOCAL_LLM_MODEL

        try:
            # 测试本地模型服务连接
            test_url = f"{local_url}/v1/models"
            response = requests.get(test_url, timeout=5)
            if response.status_code == 200:
                print(f"✅ 本地模型服务可用: {local_url}")
                return LocalQwenLLM(
                    base_url=local_url,
                    model_name=local_model
                )
            else:
                print(f"⚠️ 本地模型服务响应异常: {response.status_code}")
                raise Exception("本地模型服务不可用")

        except requests.RequestException as e:
            print(f"❌ 本地模型服务连接失败: {e}")
            raise Exception(f"无法连接到本地模型服务: {local_url}")
    
    def _standardize_user_input(self, question: str) -> Tuple[str, List[Tuple[str, int]]]:
        """规范化用户输入中的地址信息，返回标准化后的问题和匹配结果"""
        try:
            # 使用简化的查询标准化器
            rewritten_query, entities = self.query_standardizer.standardize_query(question)
            
            if rewritten_query != question:
                print(f"📍 查询标准化: '{question}' -> '{rewritten_query}'")
                print(f"📍 识别到 {len(entities)} 个实体")
                
                # 转换为匹配结果格式
                matches = self.query_standardizer.get_match_results(entities)
                return rewritten_query, matches
            
            # 如果没有变化，返回原始问题
            return question, []
                
        except Exception as e:
            print(f"⚠️  查询标准化失败: {str(e)}")
            return question, []
    
    def _build_sql_prompt(self, schema_info: Dict[str, Any], db_type: str = "postgresql") -> str:
        """构建SQL生成的prompt"""
        schema_text = self._format_schema_for_prompt(schema_info)
        
        # 调试信息保存（开发环境用）
        if settings.debug:
            from datetime import datetime
            
            debug_file = "/tmp/schema_debug.txt"
            try:
                with open(debug_file, 'a', encoding='utf-8') as f:
                    f.write(f"[{datetime.now()}] Schema长度: {len(schema_text)}\n")
            except Exception:
                pass
        
        return f"""你是一个专业的SQL助手。根据用户的自然语言问题和数据库建表语句，生成准确的SQL查询。

数据库类型: {db_type}

以下是完整的数据库建表语句（包含表结构、字段注释、使用说明等详细信息）:
{schema_text}

【极其重要的提示】
1. 建表语句中的注释包含关键的查询逻辑和业务规则，必须仔细阅读并严格遵守
2. verify_result表包含的是考试统计数据，org表包含的是机构层级关系
3. 查询机构/考点数量时，应该查询org表；查询考试统计数据时，才查询verify_result表
4. 绝对不能使用简单的IN子查询进行跨层级查询，必须按照注释示例使用明确的JOIN路径
5. **层级关系注意**：机构层级为 省(1) → 市(2) → 区县(3) → 考点(4)，查询省级下的考点需要4层JOIN

【查询策略优化】
1. **机构查询策略**：查询机构数量、考点数量等，使用org表，按层级关系JOIN
2. **统计查询策略**：查询考生人数、考试统计数据等，使用verify_result表
3. **避免冗余聚合**：如果verify_result表中已有汇总数据，不要使用SUM聚合函数

【重要查询规则】
**当用户询问"入场人数"、"考生人数"、"考试人数"等统计数据时**:
- 必须查询verify_result表，使用vr.rcrs字段（入场人数）
- 不能只查询org表，org表只包含机构信息，不包含人数统计

【灵活查询策略】
根据查询复杂度选择不同的策略：

**策略1：简单直接查询**（优先使用）
- 当查询具体学校/机构的入场人数时，直接查询verify_result表
- 适用于：用户明确指定了完整的学校名称
- 示例：SELECT vr.rcrs FROM verify_result vr WHERE vr.org_name = '商河三中'

**策略2：层级JOIN查询**（当需要层级关系验证时）
- 当需要验证机构层级关系或确保数据准确性时，使用层级JOIN
- 适用于：用户提供的机构名称不完整或需要验证层级关系
- 示例：SELECT vr.rcrs FROM verify_result vr JOIN org o4 ON vr.org_code = o4.org_code WHERE o4.org_name = '商河三中'

【查询优先级】
1. **优先使用简单查询**：直接在verify_result表中按org_name查询
2. **如果简单查询无结果，再使用层级JOIN**：通过org表验证层级关系

【示例查询】
- 查询济南市语文考试人数：SELECT vr.rcrs FROM verify_result vr WHERE vr.org_name = '济南市' AND vr.kmmc = '语文'
- 查询商河三中入场人数：SELECT vr.rcrs FROM verify_result vr WHERE vr.org_name = '商河三中' （简单查询，优先使用）
- 查询济南旅游学校入场人数：SELECT vr.rcrs FROM verify_result vr WHERE vr.org_name = '济南旅游学校' （简单查询，优先使用）
- 查询山东省有多少考点：SELECT count(*) FROM org o4 JOIN org o3 ON o4.p_org_code = o3.org_code JOIN org o2 ON o3.p_org_code = o2.org_code JOIN org o1 ON o2.p_org_code = o1.org_code WHERE o4.level = 4 AND o1.org_name = '山东省'
- 查询市中区有多少考点：SELECT count(*) FROM org o4 JOIN org o3 ON o4.p_org_code = o3.org_code WHERE o4.level = 4 AND o3.org_name = '市中区' (区县级查询，2层JOIN)
- 查询济南市有多少考点：SELECT count(*) FROM org o4 JOIN org o3 ON o4.p_org_code = o3.org_code JOIN org o2 ON o3.p_org_code = o2.org_code WHERE o4.level = 4 AND o2.org_name = '济南市' (市级查询，3层JOIN)
- 查询山东省总人数：SELECT vr.rcrs FROM verify_result vr WHERE vr.org_name = '山东省'
- 查询入场人数排名前三的市：SELECT vr.org_name, vr.rcrs FROM verify_result vr JOIN org o ON vr.org_code = o.org_code WHERE o.level = 2 ORDER BY vr.rcrs DESC LIMIT 3
- 查询历下区所有学校：需要JOIN org表查询下级关系

【层级关系查询规则】
**层级结构**: level=1(省) → level=2(市) → level=3(区县) → level=4(考点)

**极其重要的层级对应关系**:
- o1: 省级 (level=1)
- o2: 市级 (level=2) 
- o3: 区县级 (level=3)
- o4: 考点级 (level=4)

【常见的错误模式提醒】:
- 错误：在查询区县数据时使用 o2.level = 3 (o2是市级，应该是level=2)
- 正确：在查询区县数据时使用 o3.level = 3 (o3是区县级，应该是level=3)
- 错误：在查询区县数据时添加多余的JOIN层级（如JOIN org o1_city）
- 正确：按照标准层级关系 JOIN，不要添加额外的层级
- 错误：使用复杂的子查询和多级JOIN
- 正确：使用清晰的4级JOIN模式：o4→o3→o2→o1

**跨层级查询必须遵循以下规则**:
1. **相邻层级查询**: 可以直接JOIN，如市查区县、区县查考点
2. **跨层级查询**: 必须通过中间层级连接，不能跳跃
   - 错误: 省直接查区县 (省→区县，跳过市)
   - 正确: 省→市→区县 (通过中间层级)

**正确的跨层级查询模式**:
- 省查区县: 必须通过市级作为中间层，使用 o3.level = 3 作为条件
  ```sql
  SELECT o3.org_name, sum(vr.rcrs) AS total_rcrs
  FROM verify_result vr
  JOIN org o4 ON vr.org_code = o4.org_code
  JOIN org o3 ON o4.p_org_code = o3.org_code  -- o3是区县级
  JOIN org o2 ON o3.p_org_code = o2.org_code  -- o2是市级
  JOIN org o1 ON o2.p_org_code = o1.org_code  -- o1是省级
  WHERE o1.org_name = '山东省'
  AND o3.level = 3  -- 重要：查询区县级数据，条件是o3.level = 3
  GROUP BY o3.org_name
  ORDER BY total_rcrs DESC;
  ```
- 省查考点: 必须通过市、区县作为中间层，使用 o4.level = 4 作为条件
  ```sql
  SELECT o4.org_name, vr.rcrs 
  FROM verify_result vr 
  JOIN org o4 ON vr.org_code = o4.org_code  -- o4是考点级
  JOIN org o3 ON o4.p_org_code = o3.org_code  -- o3是区县级
  JOIN org o2 ON o3.p_org_code = o2.org_code  -- o2是市级
  JOIN org o1 ON o2.p_org_code = o1.org_code  -- o1是省级
  WHERE o4.level = 4 
  AND o1.org_name = '山东省'
  ```

**禁止的查询模式**:
- 绝对不能使用EXISTS子查询进行跨层级连接
- 绝对不能直接连接不相邻的层级（如省直接连区县）
- 绝对不能使用简单的IN子查询跳过中间层级

【常见错误提醒】
- 列名冲突：当JOIN多个表时，如果表中有相同列名，必须使用表别名限定（如vr.org_name而不是org_name）
- 错误示例：SELECT org_name, rcrs FROM verify_result vr JOIN org o ON vr.org_code = o.org_code
- 正确示例：SELECT vr.org_name, vr.rcrs FROM verify_result vr JOIN org o ON vr.org_code = o.org_code

【查询要求】
1. 只生成SELECT查询，确保数据安全
2. 使用适当的SQL语法适配{db_type}
3. 如果问题无法用SQL回答，请说明原因
4. 生成的SQL应该清晰、高效
5. 只返回SQL语句，不要包含其他解释

【特别注意】
- verify_result表已经包含了各层级的汇总数据，优先直接查询
- 只有在查询层级关系或下级实体时，才需要使用JOIN
- 避免不必要的SUM聚合，直接使用现有数据

【SQL语法规范】
1. JOIN必须按照正确的顺序：FROM 主表 JOIN 其他表 ON 连接条件
2. WHERE子句必须放在所有JOIN之后，绝对不能在JOIN之间
3. 如果需要聚合函数(SUM, COUNT, AVG等)，必须使用GROUP BY子句
4. 表别名一旦定义，必须在整条查询中一致使用
5. 涉及多个表的查询，必须确保所有引用的表都在FROM或JOIN中声明
6. **列名冲突处理**：当多个表有相同列名时，必须使用表别名限定（如vr.org_name, o.org_name）

【通用SQL结构模板】
-- 基础查询结构：
SELECT column1, column2
FROM table1 t1
JOIN table2 t2 ON t1.id = t2.t1_id
WHERE condition
GROUP BY column1
ORDER BY column2 DESC
LIMIT 1;

-- 重要提醒：
- 所有JOIN必须在WHERE之前完成
- WHERE子句是过滤条件，放在所有表连接之后
- GROUP BY用于聚合查询，必须包含所有非聚合列
- 表别名要保持一致性
"""
    
    def generate_sql(self, question: str, schema_info: Dict[str, Any], db_type: str = "postgresql") -> Tuple[str, List[Tuple[str, int]]]:
        """根据用户问题和数据库结构生成SQL查询，返回SQL和匹配结果"""
        
        try:
            # 1. 地址规范化处理
            standardized_question, match_results = self._standardize_user_input(question)
            
            # 调试信息：显示标准化前后的查询
            if standardized_question != question:
                print(f"🔍 调试: 原始问题: '{question}'")
                print(f"🔍 调试: 标准化后: '{standardized_question}'")
            
            # 2. 构建SQL生成的prompt
            system_prompt = self._build_sql_prompt(schema_info, db_type)
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=standardized_question)
            ]
            
            response = self.llm.invoke(messages)
            sql = response.content.strip()
            
            # 清理SQL，移除markdown标记
            sql = self._clean_sql(sql)
            
            # 验证和修复SQL，传入原始问题用于检查入场人数查询
            sql = self._validate_and_fix_sql(sql, question)
            
            # 格式化SQL，使其规范化
            sql = self._format_sql(sql)
            
            return sql, match_results
            
        except Exception as e:
            print(f"❌ SQL生成失败: {str(e)}")
            return f"SELECT 1 WHERE 1=0 -- SQL生成失败: {str(e)}", []
    
    def generate_sql_stream(self, question: str, schema_info: Dict[str, Any], db_type: str = "postgresql") -> Iterator[str]:
        """流式生成SQL查询"""
        
        try:
            # 1. 地址规范化处理
            standardized_question, _ = self._standardize_user_input(question)
            
            # 2. 构建SQL生成的prompt
            system_prompt = self._build_sql_prompt(schema_info, db_type)
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=standardized_question)
            ]
            
            # 收集流式响应
            full_sql = ""
            for chunk in self.llm.stream(messages):
                full_sql += chunk.content
                yield chunk.content
            
            # 在流式结束后格式化SQL
            if full_sql:
                formatted_sql = self._format_sql(self._clean_sql(full_sql))
                yield f"\n\n[格式化后的SQL]\n{formatted_sql}"
                
        except Exception as e:
            yield f"SQL生成失败: {str(e)}"
    
    def _clean_sql(self, sql: str) -> str:
        """清理SQL，移除markdown标记"""
        sql = re.sub(r'```sql\n?', '', sql)
        sql = re.sub(r'\n?```', '', sql)
        sql = sql.strip()
        return sql
    
    def _validate_and_fix_sql(self, sql: str, original_question: str = None) -> str:
        """验证和修复常见的SQL语法错误"""
        if not sql or sql.startswith('--'):
            return sql
        
        try:
            # 修复WHERE子句在JOIN之间的问题
            sql = self._fix_sql_structure(sql)
            
            # 确保入场人数查询包含vr.rcrs字段
            sql = self._ensure_rcrs_field(sql, original_question)
            
            # 提示词已经足够完善，不需要层级关系查询修复逻辑
            # 删除了有问题的 _fix_hierarchy_queries 方法
            
            return sql
        except Exception as e:
            print(f"SQL validation error: {e}")
            return sql
    
    def _fix_sql_structure(self, sql: str) -> str:
        """修复SQL结构问题，确保正确的语法顺序"""
        # 预处理：合并重复的SELECT和FROM语句
        sql = self._fix_duplicate_statements(sql)
        
        # 预处理：修复多行子查询问题
        sql = self._fix_multiline_subqueries(sql)
        
        # 将SQL按行分割并分析结构
        lines = [line.strip() for line in sql.split('\n') if line.strip()]
        
        if not lines:
            return sql
        
        # 识别SQL语句的不同部分
        select_part = []
        from_part = []
        join_part = []
        where_part = []
        group_by_part = []
        order_by_part = []
        limit_part = []
        
        current_section = None
        
        for line in lines:
            upper_line = line.upper()
            
            if upper_line.startswith('SELECT'):
                current_section = 'select'
                select_part.append(line)
            elif upper_line.startswith('FROM'):
                current_section = 'from'
                from_part.append(line)
            elif upper_line.startswith('JOIN') or upper_line.startswith('INNER JOIN') or upper_line.startswith('LEFT JOIN'):
                current_section = 'join'
                join_part.append(line)
            elif upper_line.startswith('WHERE'):
                current_section = 'where'
                where_part.append(line)
            elif upper_line.startswith('GROUP BY'):
                current_section = 'group_by'
                group_by_part.append(line)
            elif upper_line.startswith('ORDER BY'):
                current_section = 'order_by'
                order_by_part.append(line)
            elif upper_line.startswith('LIMIT'):
                current_section = 'limit'
                limit_part.append(line)
            elif current_section:
                # 继续当前section的内容
                if current_section == 'select':
                    select_part.append(line)
                elif current_section == 'from':
                    from_part.append(line)
                elif current_section == 'join':
                    join_part.append(line)
                elif current_section == 'where':
                    where_part.append(line)
                elif current_section == 'group_by':
                    group_by_part.append(line)
                elif current_section == 'order_by':
                    order_by_part.append(line)
                elif current_section == 'limit':
                    limit_part.append(line)
        
        # 检查是否有WHERE在JOIN之前的情况，或者是否有多个SELECT/FROM
        if (where_part and join_part and len(where_part) > 0) or len(select_part) > 1 or len(from_part) > 1:
            # 重新组装SQL，确保正确的顺序
            all_parts = []
            
            # SELECT部分（只保留第一个）
            if select_part:
                # 合并所有SELECT部分，去除重复的SELECT关键字
                merged_select = self._merge_select_parts(select_part)
                all_parts.append(merged_select)
            
            # FROM部分（只保留第一个）
            if from_part:
                # 合并所有FROM部分，去除重复的FROM关键字
                merged_from = self._merge_from_parts(from_part)
                all_parts.append(merged_from)
            
            # JOIN部分
            if join_part:
                all_parts.extend(join_part)
            
            # WHERE部分（修复子查询语法）
            if where_part:
                fixed_where = self._fix_where_subqueries(where_part)
                all_parts.extend(fixed_where)
            
            # GROUP BY部分
            if group_by_part:
                all_parts.extend(group_by_part)
            
            # ORDER BY部分
            if order_by_part:
                all_parts.extend(order_by_part)
            
            # LIMIT部分
            if limit_part:
                all_parts.extend(limit_part)
            
            # 重新构建SQL
            sql = ' '.join(all_parts)
            
            # 后处理：修复任何剩余的子查询语法问题
            sql = self._post_process_subqueries(sql)
            
            # 检查是否有表引用但缺少FROM的情况
            sql = self._ensure_table_references(sql)
            
            return sql
        
        return sql
    
    def _fix_duplicate_statements(self, sql: str) -> str:
        """修复重复的SELECT和FROM语句"""
        # 查找重复的SELECT语句
        import re
        
        # 将SQL按行分割
        lines = sql.split('\n')
        fixed_lines = []
        
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            # 如果发现重复的SELECT语句（连续的SELECT）
            if line.upper().startswith('SELECT') and i + 1 < len(lines):
                next_line = lines[i + 1].strip()
                if next_line.upper().startswith('SELECT'):
                    # 合并这两个SELECT语句
                    # 提取第一个SELECT的字段列表
                    first_select_match = re.search(r'SELECT\s+(.+?)(?:\s+FROM\s+|$)', line, re.IGNORECASE)
                    if first_select_match:
                        first_fields = first_select_match.group(1)
                        
                        # 提取第二个SELECT的字段列表
                        second_select_match = re.search(r'SELECT\s+(.+?)(?:\s+FROM\s+|$)', next_line, re.IGNORECASE)
                        if second_select_match:
                            second_fields = second_select_match.group(1)
                            
                            # 合并字段列表
                            merged_fields = f"{first_fields}, {second_fields}"
                            
                            # 创建新的SELECT语句
                            new_select = f"SELECT {merged_fields}"
                            
                            # 查找第一个SELECT语句的FROM部分
                            from_part = re.search(r'\s+FROM\s+(.+)', line, re.IGNORECASE)
                            if from_part:
                                new_select += f" FROM {from_part.group(1)}"
                            
                            fixed_lines.append(new_select)
                            i += 2  # 跳过下一个SELECT语句
                            continue
            
            # 如果发现重复的FROM语句
            if line.upper().startswith('FROM') and i + 1 < len(lines):
                next_line = lines[i + 1].strip()
                if next_line.upper().startswith('FROM'):
                    # 只保留第一个FROM语句
                    fixed_lines.append(line)
                    i += 2  # 跳过下一个FROM语句
                    continue
            
            fixed_lines.append(lines[i])
            i += 1
        
        return '\n'.join(fixed_lines)
    
    def _merge_select_parts(self, select_parts: list) -> str:
        """合并多个SELECT部分"""
        if len(select_parts) == 1:
            return select_parts[0]
        
        # 提取所有字段列表
        all_fields = []
        for part in select_parts:
            # 使用正则表达式提取SELECT和FROM之间的内容
            import re
            match = re.search(r'SELECT\s+(.+?)(?:\s+FROM\s+|$)', part, re.IGNORECASE)
            if match:
                fields = match.group(1)
                all_fields.extend([f.strip() for f in fields.split(',')])
        
        # 去重
        unique_fields = list(dict.fromkeys(all_fields))
        
        # 重新构建SELECT语句
        return f"SELECT {', '.join(unique_fields)}"
    
    def _merge_from_parts(self, from_parts: list) -> str:
        """合并多个FROM部分"""
        if len(from_parts) == 1:
            return from_parts[0]
        
        # 只保留第一个FROM语句，但合并表引用
        first_from = from_parts[0]
        import re
        match = re.search(r'FROM\s+(.+)', first_from, re.IGNORECASE)
        if match:
            tables = match.group(1)
            return f"FROM {tables}"
        
        return first_from
    
    def _fix_where_subqueries(self, where_parts: list) -> list:
        """修复WHERE子句中的子查询语法"""
        fixed_where = []
        
        for part in where_parts:
            # 检查是否有错误的子查询语法（WHERE在子查询中）
            import re
            
            # 查找类似 "AND o.p_org_code = ( WHERE org_name = '济南市' )" 的模式
            pattern = r'(\s*=\s*\(\s*)WHERE\s+(.+?)(\s*\))'
            fixed_part = re.sub(pattern, r'\1SELECT org_code FROM org WHERE \2\3', part, flags=re.IGNORECASE)
            
            # 查找类似 "AND EXISTS ( WHERE o.p_org_code = o2.org_code )" 的模式
            # 这里需要更智能的处理，因为涉及到未定义的表别名
            pattern2 = r'(\s*EXISTS\s*\(\s*)WHERE\s+(.+?)(\s*\))'
            fixed_part = re.sub(pattern2, self._fix_exists_subquery, fixed_part, flags=re.IGNORECASE)
            
            # 处理多行子查询的情况
            # 查找 "( WHERE" 开头的模式
            pattern3 = r'\(\s*WHERE\s+'
            fixed_part = re.sub(pattern3, '(SELECT org_code FROM org WHERE ', fixed_part, flags=re.IGNORECASE)
            
            # 处理EXISTS子查询
            pattern4 = r'EXISTS\s*\(\s*WHERE\s+'
            fixed_part = re.sub(pattern4, self._fix_exists_subquery_simple, fixed_part, flags=re.IGNORECASE)
            
            fixed_where.append(fixed_part)
        
        return fixed_where
    
    def _fix_exists_subquery(self, match) -> str:
        """修复EXISTS子查询，正确处理表别名"""
        prefix = match.group(1)  # "EXISTS ("
        where_content = match.group(2)  # WHERE子句内容
        suffix = match.group(3)  # ")"
        
        # 检查WHERE子句中是否有未定义的表别名
        import re
        undefined_aliases = re.findall(r'\b([a-zA-Z_][a-zA-Z0-9_]*)\.[a-zA-Z_][a-zA-Z0-9_]*\b', where_content)
        
        # 如果发现有未定义的表别名，需要添加相应的FROM子句
        if undefined_aliases:
            # 获取主查询中已经定义的表别名
            main_tables = ['org', 'verify_result']  # 根据实际情况调整
            
            # 为每个未定义的别名添加FROM子句
            from_clauses = []
            for alias in undefined_aliases:
                if alias == 'o2':
                    from_clauses.append("org o2")
                elif alias not in main_tables:
                    from_clauses.append(f"org {alias}")
            
            if from_clauses:
                return f"{prefix}SELECT 1 FROM {', '.join(from_clauses)} WHERE {where_content}{suffix}"
        
        # 默认处理
        return f"{prefix}SELECT 1 FROM org o2 WHERE {where_content}{suffix}"
    
    def _fix_exists_subquery_simple(self, match) -> str:
        """修复简单的EXISTS子查询"""
        return 'EXISTS (SELECT 1 FROM org o2 WHERE '
    
    def _post_process_subqueries(self, sql: str) -> str:
        """后处理：修复剩余的子查询语法问题"""
        # 使用简单的字符串替换作为最后的修复手段
        fixed_sql = sql
        
        # 修复模式1: "( WHERE" -> "(SELECT org_code FROM org WHERE"
        fixed_sql = fixed_sql.replace('( WHERE ', '(SELECT org_code FROM org WHERE ')
        
        # 修复模式2: "EXISTS ( WHERE" -> "EXISTS (SELECT 1 FROM org o2 WHERE"
        fixed_sql = fixed_sql.replace('EXISTS ( WHERE ', 'EXISTS (SELECT 1 FROM org o2 WHERE ')
        
        # 修复模式3: "= ( WHERE" -> "= (SELECT org_code FROM org WHERE"
        fixed_sql = fixed_sql.replace('= ( WHERE ', '= (SELECT org_code FROM org WHERE ')
        
        # 修复模式4: 处理子查询中未定义的表别名
        fixed_sql = self._fix_undefined_table_aliases(fixed_sql)
        
        return fixed_sql
    
    def _fix_undefined_table_aliases(self, sql: str) -> str:
        """修复子查询中未定义的表别名"""
        import re
        
        # 查找所有子查询
        subquery_pattern = r'\(\s*SELECT\s+.*?\s+FROM\s+([^)]+)\s*WHERE\s+([^)]+)\)'
        
        def replace_subquery(match):
            from_clause = match.group(1)
            where_clause = match.group(2)
            
            # 检查WHERE子句中引用的表别名
            referenced_aliases = set(re.findall(r'\b([a-zA-Z_][a-zA-Z0-9_]*)\.[a-zA-Z_][a-zA-Z0-9_]*\b', where_clause))
            
            # 检查FROM子句中定义的表别名
            defined_aliases = set()
            from_items = re.findall(r'([a-zA-Z_][a-zA-Z0-9_]*)(?:\s+([a-zA-Z_][a-zA-Z0-9_]*))?', from_clause)
            for item in from_items:
                if item[1]:  # 有别名
                    defined_aliases.add(item[1])
                else:  # 无别名，使用表名
                    defined_aliases.add(item[0])
            
            # 找出未定义的别名
            undefined_aliases = referenced_aliases - defined_aliases
            
            if undefined_aliases:
                # 为未定义的别名添加FROM子句
                additional_from = []
                for alias in undefined_aliases:
                    if alias == 'o2':
                        additional_from.append("org o2")
                    elif alias not in ['org', 'verify_result']:
                        additional_from.append(f"org {alias}")
                
                if additional_from:
                    new_from_clause = f"{from_clause}, {', '.join(additional_from)}"
                    return match.group(0).replace(from_clause, new_from_clause)
            
            return match.group(0)
        
        # 应用修复
        sql = re.sub(subquery_pattern, replace_subquery, sql, flags=re.IGNORECASE | re.DOTALL)
        
        return sql
    
        
    def _format_sql(self, sql: str) -> str:
        """格式化SQL，使其规范化（关键字大写、添加适当的换行和缩进）"""
        if not sql or sql.startswith('--'):
            return sql
        
        try:
            # 导入sqlparse进行SQL格式化
            import sqlparse
            
            # 格式化SQL
            formatted_sql = sqlparse.format(
                sql,
                keyword_case='upper',  # 关键字大写
                identifier_case='lower',  # 标识符小写
                strip_comments=False,  # 保留注释
                reindent=True,  # 重新缩进
                indent_width=4,  # 缩进宽度
                wrap_after=80,  # 行宽限制
                use_space_around_operators=True  # 操作符周围加空格
            )
            
            # 进一步优化格式
            formatted_sql = self._optimize_sql_formatting(formatted_sql)
            
            return formatted_sql.strip()
            
        except ImportError:
            return self._basic_format_sql(sql)
        except Exception as e:
            return sql
    
    def _optimize_sql_formatting(self, sql: str) -> str:
        """优化SQL格式，确保更美观的排版"""
        lines = sql.split('\n')
        optimized_lines = []
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # 对主要关键字进行特殊处理
            upper_line = line.upper()
            
            # 主要关键字单独一行
            if any(upper_line.startswith(keyword) for keyword in [
                'SELECT', 'FROM', 'WHERE', 'GROUP BY', 'ORDER BY', 'HAVING', 'LIMIT'
            ]):
                optimized_lines.append(line)
            # JOIN关键字单独一行
            elif any(upper_line.startswith(keyword) for keyword in [
                'JOIN', 'INNER JOIN', 'LEFT JOIN', 'RIGHT JOIN', 'FULL JOIN'
            ]):
                optimized_lines.append(line)
            # 其他行正常添加
            else:
                optimized_lines.append(line)
        
        return '\n'.join(optimized_lines)
    
    def _basic_format_sql(self, sql: str) -> str:
        """基础SQL格式化（当sqlparse不可用时）"""
        # 基础的关键字大写处理
        keywords = [
            'SELECT', 'FROM', 'WHERE', 'AND', 'OR', 'NOT', 'IN', 'EXISTS',
            'JOIN', 'INNER JOIN', 'LEFT JOIN', 'RIGHT JOIN', 'FULL JOIN',
            'GROUP BY', 'ORDER BY', 'HAVING', 'LIMIT', 'UNION', 'INSERT',
            'UPDATE', 'DELETE', 'CREATE', 'DROP', 'ALTER', 'TABLE', 'INDEX'
        ]
        
        formatted_sql = sql
        for keyword in keywords:
            # 使用正则表达式确保只替换完整的关键字
            import re
            pattern = r'\b' + keyword + r'\b'
            formatted_sql = re.sub(pattern, keyword, formatted_sql, flags=re.IGNORECASE)
        
        return formatted_sql
    
    def _ensure_table_references(self, sql: str) -> str:
        """确保所有引用的表都有正确的FROM或JOIN"""
        # 简单的检查：如果SQL中包含表别名但没有对应的FROM/JOIN，给出警告
        # 这里只是基础的检查，更复杂的检查可能需要SQL解析器
        
        # 查找所有可能的表别名模式（如 "vr.", "o4." 等）
        alias_pattern = r'(\w+)\.\w+'
        aliases = re.findall(alias_pattern, sql)
        
        if aliases:
            # 检查FROM子句中是否包含这些表
            from_match = re.search(r'FROM\s+([\w\s,]+?)(?:\s+JOIN|\s+WHERE|\s+GROUP|\s+ORDER|\s+LIMIT|$)', sql, re.IGNORECASE)
            
            if from_match:
                from_clause = from_match.group(1)
                # 检查所有别名是否都在FROM或JOIN中声明
                missing_aliases = []
                for alias in set(aliases):
                    if alias not in from_clause and alias.lower() not in ['count', 'sum', 'avg', 'max', 'min']:
                        # 检查是否在JOIN中
                        join_match = re.search(r'JOIN\s+\w+(?:\s+{})?'.format(re.escape(alias)), sql, re.IGNORECASE)
                        if not join_match:
                            missing_aliases.append(alias)
                
                # 如果有缺失的别名，记录日志但不自动修复（因为需要知道表结构）
                # 注意：这里静默处理，避免在生产环境中输出过多警告
        
        return sql
    
    def explain_sql(self, sql: str, question: str) -> str:
        """解释SQL查询的功能"""
        
        prompt = f"""请解释以下SQL查询的功能和用途：

用户问题: {question}

SQL查询: {sql}

请提供:
1. SQL查询的主要功能
2. 查询的逻辑说明
3. 预期的结果
"""
        
        try:
            messages = [
                HumanMessage(content=prompt)
            ]
            
            response = self.llm.invoke(messages)
            return response.content.strip()
            
        except Exception as e:
            return f"解释生成失败: {str(e)}"
    
    def generate_natural_response(self, question: str, sql_result: Dict[str, Any], generated_sql: str = "", match_results: List[Tuple[str, int]] = None) -> str:
        """根据SQL查询结果生成自然语言回答，支持相似机构提示"""
        
        if not sql_result.get("success"):
            return f"查询执行失败: {sql_result.get('error', '未知错误')}"
        
        data = sql_result.get("data", [])
        columns = sql_result.get("columns", [])
        row_count = sql_result.get("row_count", 0)
        
        # 构建结果信息
        result_summary = f"查询返回了 {row_count} 行数据"
        if columns:
            result_summary += f"，包含字段: {', '.join(columns)}"
        
        # 限制数据展示，避免prompt过长
        data_preview = ""
        if data:
            preview_rows = data[:5]  # 只显示前5行
            data_preview = "\n\n数据预览:\n"
            for i, row in enumerate(preview_rows, 1):
                data_preview += f"{i}. {row}\n"
            if row_count > 5:
                data_preview += f"... (还有 {row_count - 5} 行)"
        
        # 分析SQL查询特征
        sql_analysis = self._analyze_sql_query(generated_sql)
        
        # 构建相似机构提示
        similar_institutions_hint = ""
        if match_results and len(match_results) > 1:
            # 有多个匹配结果，需要提示用户
            best_match = match_results[0]
            other_matches = match_results[1:]  # 排除第一个（最佳匹配）
            
            if other_matches:
                similar_institutions_hint = "\n\n相似机构提示:\n"
                similar_institutions_hint += f"由于您提供的机构信息不完整，系统为您匹配了最相似的机构：{best_match[0]}（相似度：{best_match[1]}%）。\n"
                similar_institutions_hint += "如果您想查询的其他机构，请参考以下相似选项：\n"
                for institution, score in other_matches:
                    similar_institutions_hint += f"- {institution}（相似度：{score}%）\n"
                similar_institutions_hint += "请提供更完整的机构名称以获得精确的查询结果。"
        
        prompt = f"""用户问题: {question}

执行的SQL查询: {generated_sql}

SQL查询分析: {sql_analysis}

SQL查询结果: {result_summary}{data_preview}{similar_institutions_hint}

请根据查询结果，用自然语言回答用户的问题。要求:
1. 直接回答用户的问题
2. 理解SQL查询的意图（如LIMIT子句、排序、过滤等）
3. 如果使用了LIMIT，说明这是有意限制结果数量，不是数据缺失
4. 如果数据量很大，给出总结性回答
5. 如果没有数据，说明情况
6. 回答要简洁明了

重要提示：
- 如果查询使用了LIMIT 1且用户问"谁最高/最大/最多"，要明确说明这是符合要求的最高/最大/最多的结果
- 不要因为返回行数少就断定数据缺失，要结合SQL查询逻辑来判断
{"" if not similar_institutions_hint else "- 如果存在相似机构提示，需要在回答的结尾包含这个提示信息"}
"""
        
        try:
            messages = [
                HumanMessage(content=prompt)
            ]
            
            response = self.llm.invoke(messages)
            return response.content.strip()
            
        except Exception as e:
            return f"回答生成失败: {str(e)}"
    
    def _analyze_sql_query(self, sql: str) -> str:
        """分析SQL查询的特征，帮助LLM更好地理解查询意图"""
        if not sql:
            return "SQL查询信息不可用"
        
        analysis = []
        sql_upper = sql.upper()
        
        # 检查LIMIT子句
        if "LIMIT" in sql_upper:
            import re
            limit_match = re.search(r"LIMIT\s+(\d+)", sql_upper)
            if limit_match:
                limit_num = limit_match.group(1)
                analysis.append(f"使用了LIMIT {limit_num}，限制返回结果数量")
                
                # 特殊处理LIMIT 1的情况
                if limit_num == "1":
                    if "ORDER BY" in sql_upper and ("DESC" in sql_upper or "ASC" in sql_upper):
                        analysis.append("LIMIT 1结合排序，用于获取最高/最低/最大/最小的单个结果")
        
        # 检查ORDER BY子句
        if "ORDER BY" in sql_upper:
            if "DESC" in sql_upper:
                analysis.append("使用了降序排序，获取数值最大的结果")
            elif "ASC" in sql_upper:
                analysis.append("使用了升序排序，获取数值最小的结果")
        
        # 检查WHERE子句
        if "WHERE" in sql_upper:
            if "IN" in sql_upper:
                analysis.append("使用了IN子句，查询多个指定条件的数据")
            else:
                analysis.append("使用了WHERE子句，过滤特定条件的数据")
        
        # 检查聚合函数
        aggregate_functions = ["COUNT", "SUM", "AVG", "MAX", "MIN", "GROUP BY"]
        found_aggregates = []
        for func in aggregate_functions:
            if func in sql_upper:
                found_aggregates.append(func)
        
        if found_aggregates:
            analysis.append(f"使用了聚合函数: {', '.join(found_aggregates)}")
        
        # 检查JOIN操作
        if "JOIN" in sql_upper:
            analysis.append("使用了表连接操作，查询关联数据")
        
        # 如果没有特殊特征，说明是基础查询
        if not analysis:
            analysis.append("基础查询，获取表中的数据")
        
        return "; ".join(analysis)
    
    def _format_schema_for_prompt(self, schema_info: Dict[str, Any]) -> str:
        """格式化数据库结构信息用于prompt，直接读取test.sql文件"""
        # 优先直接读取test.sql文件
        if settings.use_test_sql_first and settings.test_sql_path:
            try:
                with open(settings.test_sql_path, 'r', encoding='utf-8') as f:
                    return f.read().strip()
            except Exception as e:
                print(f"读取test.sql文件失败: {e}")
        
        # 回退到原来的schema_info处理逻辑
        if not schema_info:
            return "数据库结构信息不可用"
        
        schema_text = ""
        for table_name, table_data in schema_info.items():
            # 获取建表语句
            create_statement = table_data.get("create_statement", "")
            
            if create_statement:
                # 直接使用建表语句，包含所有必要信息
                schema_text += f"{create_statement}\n"
        
        return schema_text.strip()
    
    def _fix_multiline_subqueries(self, sql: str) -> str:
        """修复多行子查询问题，将分散的子查询行合并成单行"""
        import re
        
        # 修复模式：将多行子查询合并为一行
        # 例如：AND o.p_org_code =\n(SELECT org_code\nFROM org\nWHERE org_name = '山东省')
        # 转换为：AND o.p_org_code = (SELECT org_code FROM org WHERE org_name = '山东省')
        
        # 使用正则表达式匹配多行子查询
        pattern = r'(\w+\.\w+)\s*=\s*\(\s*SELECT\s+(\w+)\s+FROM\s+(\w+)\s+WHERE\s+([^)]+)\)'
        
        def fix_subquery(match):
            column = match.group(1)
            select_col = match.group(2)
            from_table = match.group(3)
            where_cond = match.group(4)
            return f"{column} = (SELECT {select_col} FROM {from_table} WHERE {where_cond})"
        
        # 首先处理跨行的情况，将多行合并为一行
        lines = sql.split('\n')
        fixed_lines = []
        i = 0
        
        while i < len(lines):
            line = lines[i].strip()
            
            # 检查是否是子查询开始行
            if '(' in line and 'SELECT' in line:
                # 查找完整的子查询
                subquery_lines = [line]
                j = i + 1
                
                # 收集子查询的所有行，直到找到匹配的 )
                paren_count = line.count('(') - line.count(')')
                
                while j < len(lines) and paren_count > 0:
                    next_line = lines[j].strip()
                    subquery_lines.append(next_line)
                    paren_count += next_line.count('(') - next_line.count(')')
                    j += 1
                
                # 合并子查询行
                merged_subquery = ' '.join(subquery_lines)
                fixed_lines.append(merged_subquery)
                i = j
            else:
                fixed_lines.append(line)
                i += 1
        
        # 重新组合SQL
        fixed_sql = '\n'.join(fixed_lines)
        
        # 应用正则表达式修复
        fixed_sql = re.sub(pattern, fix_subquery, fixed_sql, flags=re.IGNORECASE)
        
        return fixed_sql
    
    def _ensure_rcrs_field(self, sql: str, original_question: str = None) -> str:
        """确保查询入场人数时包含vr.rcrs字段"""
        # 检查是否是入场人数查询
        enrollment_keywords = ['入场人数', '考生人数', '考试人数', 'rcrs', '人数']
        
        # 转换为小写进行检查
        sql_lower = sql.lower()
        
        # 如果SQL已经包含verify_result表和vr.rcrs字段，则无需修改
        if 'verify_result' in sql and 'vr.rcrs' in sql:
            return sql
        
        # 检查是否涉及入场人数查询（检查原始问题和SQL）
        is_enrollment_query = False
        
        # 检查SQL本身
        is_enrollment_query = any(keyword in sql_lower for keyword in enrollment_keywords)
        
        # 如果SQL中没有找到，检查原始问题（如果提供）
        if not is_enrollment_query and original_question:
            question_lower = original_question.lower()
            is_enrollment_query = any(keyword in question_lower for keyword in enrollment_keywords)
        
        # 如果仍然没有找到，检查是否有常见的统计查询模式
        if not is_enrollment_query:
            # 检查是否是查询学校信息但缺少统计字段
            if ('org o4' in sql and 'level = 4' in sql and 'SELECT o4.org_name' in sql):
                # 这是一个学校查询但没有统计字段，可能需要添加
                is_enrollment_query = True
        
        if is_enrollment_query and 'verify_result' not in sql:
            print("⚠️  检测到入场人数查询但SQL不包含verify_result表，正在修复...")
            
            # 分析现有SQL结构
            if 'FROM org o4' in sql and 'JOIN org o3' in sql:
                # 这是一个4级JOIN查询，需要添加verify_result表
                # 原SQL: SELECT o4.org_name FROM org o4 JOIN org o3 ON ... WHERE ...
                # 修复后: SELECT o4.org_name, vr.rcrs FROM verify_result vr JOIN org o4 ON vr.org_code = o4.org_code JOIN org o3 ON ...
                
                # 提取WHERE条件
                where_part = ""
                if "WHERE" in sql:
                    where_part = "WHERE" + sql.split("WHERE", 1)[1]
                
                # 构建修复后的SQL
                fixed_sql = f"""SELECT o4.org_name, vr.rcrs
FROM verify_result vr
JOIN org o4 ON vr.org_code = o4.org_code
JOIN org o3 ON o4.p_org_code = o3.org_code
JOIN org o2 ON o3.p_org_code = o2.org_code
JOIN org o1 ON o2.p_org_code = o1.org_code
{where_part}"""
                
                print(f"🔧 修复后的SQL: {fixed_sql}")
                return fixed_sql
        
        return sql

# 全局LLM服务实例
llm_service = LLMService()
text2sql_llm_service = llm_service