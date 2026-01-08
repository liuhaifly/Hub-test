#!/usr/bin/env python3
"""
简化的地理信息CSV生成器
从数据库读取机构信息并生成CSV文件
"""

import csv
import os
from typing import List, Dict
from sqlalchemy import create_engine, text
from app.config.settings import settings


def generate_geo_csv(db_url: str, output_path: str = None) -> bool:
    """
    从数据库生成地理信息CSV文件
    :param db_url: 数据库连接URL
    :param output_path: 输出文件路径
    :return: 是否成功
    """
    if output_path is None:
        output_path = os.path.join(os.path.dirname(__file__), 'exam_sites_final_correct.csv')
    
    try:
        # 创建数据库连接
        engine = create_engine(db_url)
        
        # 查询机构信息，通过层级关系推导省市区
        query = """
        WITH hierarchy AS (
            SELECT 
                o1.org_name as province,
                o2.org_name as city, 
                o3.org_name as county,
                o4.org_name as school,
                o4.org_code,
                o4.level
            FROM org o4
            LEFT JOIN org o3 ON o4.p_org_code = o3.org_code
            LEFT JOIN org o2 ON o3.p_org_code = o2.org_code  
            LEFT JOIN org o1 ON o2.p_org_code = o1.org_code
            WHERE o4.level = 4
              AND o4.org_name IS NOT NULL 
              AND o4.org_name != ''
        )
        SELECT DISTINCT province, city, county, school
        FROM hierarchy
        WHERE province IS NOT NULL
          AND city IS NOT NULL
          AND county IS NOT NULL
        ORDER BY province, city, county, school
        """
        
        # 执行查询
        with engine.connect() as conn:
            result = conn.execute(text(query))
            schools = result.fetchall()
        
        if not schools:
            print("⚠️  数据库中未找到学校信息")
            return False
        
        # 写入CSV文件（只包含前4列）
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            
            # 写入表头
            writer.writerow(['priname', 'orgname', 'areaname', 'SITENAME'])
            
            # 写入数据
            for school in schools:
                writer.writerow([
                    school.province or '',
                    school.city or '',
                    school.county or '',
                    school.school or ''
                ])
        
        print(f"✅ 成功生成地理信息CSV文件: {output_path}")
        print(f"📊 包含 {len(schools)} 条学校记录")
        return True
        
    except Exception as e:
        print(f"❌ 生成CSV文件失败: {e}")
        return False


def update_geo_csv(db_url: str) -> bool:
    """
    更新地理信息CSV文件的便捷函数
    :param db_url: 数据库连接URL
    :return: 是否成功
    """
    csv_path = os.path.join(os.path.dirname(__file__), 'exam_sites_final_correct.csv')
    return generate_geo_csv(db_url, csv_path)


if __name__ == "__main__":
    # 测试用
    # 使用环境变量中的配置作为测试数据库URL
    test_db_url = settings.DEFAULT_QUERY_DB_URL or "postgresql://username:password@localhost:5432/database"
    generate_geo_csv(test_db_url, "/tmp/test_schools.csv")