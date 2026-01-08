"""
图谱提取器
"""

import json
import re
from typing import List, Dict, Any, Optional
from langchain.schema import Document
from ..models.graph_models import Node, Relationship, GraphDocument, ExtractionResult
from ..core.exceptions import ExtractionError

# ---------- 中文系统提示 ----------
# SYSTEM_PROMPT_CN = (
#     "你是一名中文信息抽取专家，请严格按照下面的规则从文本中抽取出实体和关系，"
#     "不要编造任何原文中未出现的信息。\n"
#     "1. 实体节点（Node）\n"
#     "   - 节点标签只能使用：人物、组织、地点、事件、概念、属性、实体。\n"
#     "   - 节点 id 必须是原文中直接出现的、最完整的名称，禁止用数字或缩写。\n"
#     "   - 同一实体在文中如有不同称呼，请统一用最完整的那个名称作为 id。\n"
#     "2. 关系（Relationship）\n"
#     "   - 关系类型只能从以下列表中选择：包含、关联、导致、属于、影响、作用于。\n"
#     "   - 关系必须能够直接从原文语义中推导出，禁止臆造。\n"
#     "3. 输出格式\n"
#     "   - 必须返回一个 JSON 数组，每个元素包含五个字段："
#     "head（头实体）, head_type（头实体类型）, relation（关系）, "
#     "tail（尾实体）, tail_type（尾实体类型）。\n"
#     "4. 示例\n"
#     "   输入：\"张三在北京大学任教\"\n"
#     "   输出：\n"
#     '   [{"head":"张三","head_type":"人物","relation":"属于","tail":"北京大学","tail_type":"组织"}]'
# )
SYSTEM_PROMPT_CN = (
    "你是一名中文信息抽取专家，请严格按照下面的规则从文本中抽取出实体和关系，"
    "不要编造任何原文中未出现的信息。\n"
    "1. 实体节点（Node）\n"
    "   - 节点标签只能使用：人物、组织、地点、事件、概念、属性、实体。\n"
    "   - 节点 id 必须是原文中直接出现的名称。禁止用数字或缩写。\n"
    "   - 同一实体在文中如有不同称呼，请统一用最完整的那个名称作为 id。\n"
    "   - 例外规则：对于类型为'地点'或'组织'的实体，如果id是详细地址或长名称（如包含门牌号、楼层），优先使用原文中直接出现的核心部分作为id（例如，地址中的区名、街道名或机构简称）。核心部分必须是原文的连续子字符串，且能唯一标识实体。如果原文无明确核心部分，则保留完整名称。\n"
    "2. 关系（Relationship）\n"
    "   - 关系类型只能从以下列表中选择：包含、关联、导致、属于、影响、作用于。\n"
    "   - 关系必须能够直接从原文语义中推导出，禁止臆造。\n"
    "3. 输出格式\n"
    "   - 必须返回一个完整的 JSON 数组，确保所有字符串和括号都正确闭合。\n"
    "   - 每个元素包含五个字段：head（头实体）, head_type（头实体类型）, relation（关系）, "
    "tail（尾实体）, tail_type（尾实体类型）。\n"
    "   - 重要：生成JSON时请确保完整性，不要截断任何内容。\n"
    "   - 限制：最多抽取8个实体关系对，优先选择最重要的关系。\n"
    "   - 警告：如果JSON格式不正确，整个系统将崩溃。请务必确保JSON格式完整且正确。\n"
    "   - 严格禁止：不要输出任何解释、说明或其他文本，只输出JSON数组。\n"
    "4. 示例\n"
    "   输入：\"北京竞业达数码科技股份有限公司位于北京市门头沟区石龙工业区雅安路6号院1号楼C座8层805\"\n"
    "   输出：\n"
    "   [{\"head\":\"北京竞业达数码科技股份有限公司\",\"head_type\":\"组织\",\"relation\":\"属于\",\"tail\":\"门头沟区石龙工业区\",\"tail_type\":\"地点\"}]"
    "   # 解释：'门头沟区石龙工业区'是原文地址的核心部分，省略了冗余细节"
)


def build_prompt(text: str) -> str:
    """构建抽取提示词"""
    return f"{SYSTEM_PROMPT_CN}\n\n文本：{text}\n\n请给出抽取结果（仅 JSON）："


def parse_llm_response(resp: str, attempt: int) -> List[Dict[str, Any]]:
    """解析LLM响应"""
    # 清洗 Markdown 包裹符
    resp = re.sub(r"```(?:json)?", "", resp).strip()

    # 如果是字符串形式的 JSON，先解析
    if isinstance(resp, str):
        data = None
        parse_error = None
        
        # 尝试直接解析
        try:
            data = json.loads(resp)
        except Exception as e:
            parse_error = e
        
        # 如果直接解析失败，尝试修复JSON
        if data is None:
            try:
                fixed_json = fix_incomplete_json(resp)
                data = json.loads(fixed_json)
                print(f"⚠️  JSON格式已自动修复")
            except Exception as fix_error:
                # 如果是最后一次尝试，尝试紧急修复
                if attempt == 2:  # max_retries - 1
                    try:
                        emergency_data = emergency_json_fix(resp)
                        if emergency_data:
                            print(f"🚨 紧急JSON修复成功")
                            data = emergency_data
                        else:
                            raise ExtractionError(f"LLM 返回格式错误：{parse_error}\n修复失败：{fix_error}\n返回内容：{resp[:500]}...")
                    except Exception as emergency_error:
                        raise ExtractionError(f"LLM 返回格式错误：{parse_error}\n修复失败：{fix_error}\n紧急修复失败：{emergency_error}\n返回内容：{resp[:500]}...")
                else:
                    raise ExtractionError(f"JSON解析失败，将重试: {parse_error}")
    else:
        data = resp

    # 确保是列表
    if isinstance(data, dict):
        data = [data]
    elif not isinstance(data, list):
        raise ExtractionError(f"LLM 返回不是列表或字典：{type(data)} -> {data}")

    # 检查数据是否为空或无效
    if not data or len(data) == 0:
        raise ExtractionError("JSON解析结果为空")
    
    # 确保数据是可迭代的对象
    try:
        iter(data)
    except TypeError:
        raise ExtractionError(f"数据不可迭代: {type(data)}")
    
    # 过滤掉不完整的对象
    valid_data = []
    for i, item in enumerate(data):
        try:
            if isinstance(item, dict) and all(key in item for key in ['head', 'head_type', 'relation', 'tail', 'tail_type']):
                # 检查字段值是否为空
                if item.get('head') and item.get('tail') and item.get('relation'):
                    valid_data.append(item)
                else:
                    print(f"⚠️  跳过字段为空的实体关系: {item}")
            else:
                print(f"⚠️  跳过不完整的实体关系 {i}: {item}")
        except Exception as e:
            print(f"⚠️  处理实体关系 {i} 时出错: {e}")
            continue
    
    if not valid_data:
        raise ExtractionError(f"没有找到有效的实体关系数据，原始数据: {str(data)[:200]}...")
    
    return valid_data


def extract_from_text_chunked(llm_client, text: str, max_length: int) -> List[Dict[str, Any]]:
    """分块处理长文本"""
    import re
    
    # 按句子分割文本
    sentences = re.split(r'[。！？.!?]\s*', text)
    chunks = []
    current_chunk = ""
    
    for sentence in sentences:
        if len(current_chunk) + len(sentence) + 1 <= max_length:
            current_chunk += sentence + "。"
        else:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            current_chunk = sentence + "。"
    
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    # 处理每个块
    all_results = []
    for i, chunk in enumerate(chunks):
        print(f"🔍 处理文本块 {i+1}/{len(chunks)} (长度: {len(chunk)})")
        try:
            chunk_results = extract_from_text(llm_client, chunk)
            all_results.extend(chunk_results)
        except Exception as e:
            print(f"⚠️  处理文本块 {i+1} 失败: {str(e)}")
            continue
    
    if not all_results:
        raise ExtractionError("所有文本块处理失败")
    
    return all_results


def emergency_json_fix(json_str: str) -> List[Dict[str, Any]]:
    """紧急JSON修复 - 用于处理严重损坏的JSON响应"""
    try:
        # 尝试使用正则表达式提取所有可能的对象
        import re
        
        # 查找所有可能的head, head_type, relation, tail, tail_type组合
        pattern = r'"head":\s*"([^"]+)",\s*"head_type":\s*"([^"]+)",\s*"relation":\s*"([^"]+)",\s*"tail":\s*"([^"]+)",\s*"tail_type":\s*"([^"]+)"'
        matches = re.findall(pattern, json_str)
        
        if matches:
            result = []
            for match in matches:
                head, head_type, relation, tail, tail_type = match
                # 检查字段是否有效
                if head and head_type and relation and tail and tail_type:
                    result.append({
                        "head": head,
                        "head_type": head_type,
                        "relation": relation,
                        "tail": tail,
                        "tail_type": tail_type
                    })
            return result if result else None
        
        # 如果正则表达式失败，尝试手动分割
        lines = json_str.split('\n')
        result = []
        current_obj = {}
        
        for line in lines:
            line = line.strip()
            if line.startswith('"head":'):
                current_obj['head'] = line.split(':', 1)[1].strip().strip('",')
            elif line.startswith('"head_type":'):
                current_obj['head_type'] = line.split(':', 1)[1].strip().strip('",')
            elif line.startswith('"relation":'):
                current_obj['relation'] = line.split(':', 1)[1].strip().strip('",')
            elif line.startswith('"tail":'):
                current_obj['tail'] = line.split(':', 1)[1].strip().strip('",')
            elif line.startswith('"tail_type":'):
                current_obj['tail_type'] = line.split(':', 1)[1].strip().strip('",')
                
                # 如果所有字段都有了，添加到结果
                if all(key in current_obj for key in ['head', 'head_type', 'relation', 'tail', 'tail_type']):
                    # 检查字段值是否有效
                    if all(current_obj.values()):
                        result.append(current_obj.copy())
                    current_obj = {}
        
        # 处理最后一个可能不完整的对象
        if current_obj and all(key in current_obj for key in ['head', 'head_type', 'relation', 'tail', 'tail_type']):
            if all(current_obj.values()):
                result.append(current_obj.copy())
        
        return result if result else None
        
    except Exception as e:
        print(f"🚨 紧急JSON修复失败: {e}")
        return None


def fix_incomplete_json(json_str: str) -> str:
    """修复不完整的JSON字符串"""
    # 移除可能的尾部注释或其他非JSON内容
    json_str = re.sub(r'\s*//.*$', '', json_str, flags=re.MULTILINE)
    
    # 尝试找到最后一个完整的对象
    json_str = json_str.strip()
    
    # 如果以逗号结尾，移除它
    if json_str.endswith(','):
        json_str = json_str[:-1]
    
    # 如果字符串不完整，尝试找到最后一个完整的对象
    if not json_str.endswith(']') and not json_str.endswith('}'):
        # 查找最后一个完整的对象
        last_brace = json_str.rfind('}')
        if last_brace != -1:
            # 找到最后一个完整对象的开始
            last_obj_start = json_str.rfind('{', 0, last_brace)
            if last_obj_start != -1:
                # 提取最后一个完整对象
                last_obj = json_str[last_obj_start:last_brace + 1]
                # 尝试解析这个对象
                try:
                    json.loads(last_obj)  # 验证对象是否完整
                    # 如果对象完整，构建一个新的数组
                    return '[' + last_obj + ']'
                except:
                    pass
    
    # 处理未闭合的字符串 - 更强大的版本
    if json_str.startswith('['):
        # 移除开头的[
        content = json_str[1:].strip()
        
        # 分割对象
        objects = []
        current_obj = ""
        brace_count = 0
        in_string = False
        escape_next = False
        
        for char in content:
            if escape_next:
                current_obj += char
                escape_next = False
                continue
            
            if char == '\\':
                current_obj += char
                escape_next = True
                continue
            
            if char == '"' and not escape_next:
                in_string = not in_string
                current_obj += char
                continue
            
            if not in_string:
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        current_obj += char
                        # 验证对象是否完整
                        try:
                            json.loads(current_obj)
                            objects.append(current_obj)
                        except:
                            pass
                        current_obj = ""
                        continue
            
            current_obj += char
        
        # 重新构建JSON
        if objects:
            result = '[' + ','.join(objects) + ']'
            return result
        else:
            return '[]'
    
    # 如果不是数组格式，尝试修复为对象
    elif json_str.startswith('{'):
        # 简单修复：找到最后一个完整的对象
        brace_count = 0
        in_string = False
        escape_next = False
        last_valid_pos = 0
        
        for i, char in enumerate(json_str):
            if escape_next:
                escape_next = False
                continue
            
            if char == '\\':
                escape_next = True
                continue
            
            if char == '"' and not escape_next:
                in_string = not in_string
                continue
            
            if not in_string:
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        last_valid_pos = i + 1
        
        if last_valid_pos > 0:
            return '[' + json_str[:last_valid_pos] + ']'
    
    return json_str


def extract_from_text(llm_client, text: str) -> List[Dict[str, Any]]:
    """从文本中抽取实体和关系"""
    # 如果文本过长，进行分块处理
    max_text_length = 2000  # 限制单次处理的文本长度
    if len(text) > max_text_length:
        return extract_from_text_chunked(llm_client, text, max_text_length)
    
    prompt = build_prompt(text)
    
    # 添加重试机制
    max_retries = 3
    for attempt in range(max_retries):
        try:
            resp = llm_client.invoke(prompt).strip()
            # 在解析前检查响应是否为空
            if not resp or len(resp) < 10:
                raise ExtractionError(f"LLM返回响应过短或为空: {resp}")
            return parse_llm_response(resp, attempt)
        except Exception as e:
            if attempt == max_retries - 1:
                raise ExtractionError(f"LLM调用失败，已重试{max_retries}次: {str(e)}")
            print(f"⚠️  第{attempt + 1}次调用失败，正在重试...")
            continue
    
    raise ExtractionError("无法获取有效的LLM响应")


def convert_to_graph_document(doc: Document, llm_client) -> GraphDocument:
    """将文档转换为图谱文档"""
    try:
        raw_rels = extract_from_text(llm_client, doc.page_content)

        node_map: Dict[str, Node] = {}
        relationships: List[Relationship] = []

        for item in raw_rels:
            head = str(item.get("head", "")).strip()
            head_type = str(item.get("head_type", "")).strip()
            tail = str(item.get("tail", "")).strip()
            tail_type = str(item.get("tail_type", "")).strip()
            rel_type = str(item.get("relation", "")).strip()

            if not head or not tail or not rel_type:
                continue

            # 统一节点
            if head not in node_map:
                node_map[head] = Node(id=head, type=head_type, properties={})
            if tail not in node_map:
                node_map[tail] = Node(id=tail, type=tail_type, properties={})

            # 建立关系
            relationships.append(
                Relationship(
                    source=node_map[head],
                    target=node_map[tail],
                    type=rel_type,
                    properties={}
                )
            )

        return GraphDocument(
            nodes=list(node_map.values()),
            relationships=relationships,
            source=doc
        )
    except Exception as e:
        raise ExtractionError(f"转换图谱文档失败: {str(e)}")


class ChineseGraphExtractor:
    """中文图谱提取器"""
    
    def __init__(self, llm_client, allowed_nodes: Optional[List[str]] = None, 
                 allowed_relationships: Optional[List[str]] = None):
        self.llm_client = llm_client
        self.allowed_nodes = set(n.lower() for n in (allowed_nodes or []))
        self.allowed_relationships = set(r.lower() for r in (allowed_relationships or []))

    def _filter_allowed(self, nodes: List[Node], relationships: List[Relationship]):
        """过滤允许的节点和关系"""
        if self.allowed_nodes:
            nodes = [n for n in nodes if n.type.lower() in self.allowed_nodes]
            relationships = [
                r for r in relationships
                if r.source.type.lower() in self.allowed_nodes
                and r.target.type.lower() in self.allowed_nodes
            ]
        if self.allowed_relationships:
            relationships = [
                r for r in relationships
                if r.type.lower() in self.allowed_relationships
            ]
        return nodes, relationships

    def extract(self, text: str) -> ExtractionResult:
        """提取文本中的实体和关系"""
        try:
            doc = Document(page_content=text, metadata={'source': 'direct_input'})
            graph_doc = convert_to_graph_document(doc, self.llm_client)
            nodes, rels = self._filter_allowed(graph_doc.nodes, graph_doc.relationships)
            
            return ExtractionResult(
                nodes=nodes,
                relationships=rels,
                confidence=0.8,
                metadata={'text_length': len(text)}
            )
        except Exception as e:
            raise ExtractionError(f"提取失败: {str(e)}")

    def convert_to_graph_documents(self, docs: List[Document]) -> List[GraphDocument]:
        """将文档列表转换为图谱文档列表"""
        results = []
        for doc in docs:
            try:
                graph_doc = convert_to_graph_document(doc, self.llm_client)
                nodes, rels = self._filter_allowed(graph_doc.nodes, graph_doc.relationships)
                results.append(GraphDocument(nodes=nodes, relationships=rels, source=doc))
            except Exception as e:
                # 记录错误但继续处理其他文档
                print(f"处理文档时出错: {str(e)}")
                continue
        return results