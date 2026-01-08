#!/usr/bin/env python3
"""
简化的查询标准化处理器
基于真实CSV数据进行实体识别和标准化
"""

import json
import os
import csv
from typing import Dict, List, Tuple, Optional
from langchain_openai import ChatOpenAI
from app.config.settings import settings
from fuzzywuzzy import fuzz


class SimpleQueryStandardizer:
    """简化的查询标准化处理器 - 支持API和本地模型"""

    def __init__(self):
        from langchain_openai import ChatOpenAI

        self.llm = ChatOpenAI(
            model=settings.qwen_model,
            api_key=settings.qwen_api_key,
            base_url=settings.qwen_api_base,
            temperature=0.1,
            max_tokens=1000
        )

        # 加载CSV数据
        self.school_data = self._load_csv_data()

        # 实体识别提示词（只识别，不标准化）
        self.entity_prompt = """
你是一个教育机构实体识别专家。请从用户查询中识别出教育机构实体名称。

查询: {query}

要求：
1. 识别查询中的学校、教育机构等实体
2. 不要标准化，只提取原始名称
3. 保留查询的其他部分（如"入场率"、"人数"等）

请按以下JSON格式返回：
{{
    "entities": [
        {{
            "original_text": "原始实体文本",
            "type": "实体类型"
        }}
    ]
}}

示例：
输入: "青岛第六十六中学的入场率"
输出:
{{
    "entities": [
        {{
            "original_text": "青岛第六十六中学",
            "type": "school"
        }}
    ]
}}
"""

    def _load_csv_data(self) -> List[Dict]:
        """加载CSV数据"""
        csv_path = os.path.join(os.path.dirname(__file__), 'exam_sites_final_correct.csv')
        schools = []
        
        try:
            if not os.path.exists(csv_path):
                print(f"⚠️  CSV文件不存在: {csv_path}")
                return []
                
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row.get('SITENAME'):  # 有学校名称的记录
                        schools.append({
                            'province': row.get('priname', ''),
                            'city': row.get('orgname', ''),
                            'county': row.get('areaname', ''),
                            'school': row.get('SITENAME', '')
                        })
            
            print(f"✅ 加载了 {len(schools)} 条学校数据")
            return schools
            
        except Exception as e:
            print(f"⚠️  CSV数据加载失败: {e}")
            return []
    
    def standardize_query(self, query: str) -> Tuple[str, List[Dict]]:
        """
        标准化查询：识别实体，基于CSV数据标准化，改写查询
        :param query: 用户查询
        :return: (标准化后的查询, 实体列表)
        """
        try:
            # 第一步：用大模型识别实体
            prompt = self.entity_prompt.format(query=query)
            response = self.llm.invoke([{"role": "user", "content": prompt}])
            result_text = response.content

            # 清理markdown格式
            if result_text.startswith('```json'):
                result_text = result_text[7:]
            if result_text.endswith('```'):
                result_text = result_text[:-3]

            result_text = result_text.strip()
            result = json.loads(result_text)
            
            recognized_entities = result.get('entities', [])
            
            # 第二步：基于CSV数据标准化实体
            rewritten_query = query
            standardized_entities = []
            
            for entity in recognized_entities:
                original_text = entity.get('original_text', '')
                if original_text:
                    # 在CSV数据中查找最佳匹配
                    best_match, alternatives = self._find_best_match(original_text)
                    
                    if best_match:
                        # 替换查询中的实体
                        rewritten_query = rewritten_query.replace(original_text, best_match['full_name'])
                        
                        standardized_entity = {
                            'original_text': original_text,
                            'standardized_text': best_match['full_name'],
                            'type': entity.get('type', 'school'),
                            'alternatives': alternatives,
                            'best_match_info': best_match['school_info']
                        }
                        standardized_entities.append(standardized_entity)
            
            return rewritten_query, standardized_entities
            
        except json.JSONDecodeError as e:
            print(f"⚠️  JSON解析失败: {e}")
            print(f"原始响应: {result_text}")
            return query, []
        except Exception as e:
            print(f"⚠️  查询标准化失败: {e}")
            return query, []
    
    def _find_best_match(self, school_name: str) -> Tuple[Optional[Dict], List[Dict]]:
        """
        在CSV数据中查找最佳匹配的学校
        :param school_name: 要匹配的学校名称
        :return: (最佳匹配, 备选列表)
        """
        if not self.school_data:
            return None, []
        
        best_match = None
        best_score = 0
        alternatives = []
        
        for school_info in self.school_data:
            school = school_info['school']
            
            # 计算相似度
            score = fuzz.token_set_ratio(school_name, school)
            
            if score > 70:  # 相似度阈值
                full_name = f"{school_info['province']}{school_info['city']}{school_info['county']}{school}"
                
                if score > best_score:
                    best_match = {
                        'full_name': full_name,
                        'school_info': school_info
                    }
                    best_score = score
                
                alternatives.append({
                    'name': full_name,
                    'similarity': score,
                    'school_info': school_info
                })
        
        # 按相似度排序备选项
        alternatives.sort(key=lambda x: x['similarity'], reverse=True)
        
        # 只返回前3个备选项
        top_alternatives = alternatives[:3] if len(alternatives) > 3 else alternatives
        
        return best_match, top_alternatives
    
    def get_match_results(self, entities: List[Dict]) -> List[Tuple[str, int]]:
        """
        将实体列表转换为匹配结果格式
        :param entities: 实体列表
        :return: 匹配结果列表 [(学校名称, 相似度), ...]
        """
        matches = []
        for entity in entities:
            if entity.get('standardized_text'):
                # 直接使用备选项列表，第一个就是最佳匹配（已按相似度排序）
                alternatives = entity.get('alternatives', [])
                for alt in alternatives:
                    # 直接使用CSV中的原始学校名称
                    school_info = alt.get('school_info', {})
                    school_name = school_info.get('school', alt['name'])
                    matches.append((school_name, alt['similarity']))
        
        return matches

    