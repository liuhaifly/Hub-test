#!/bin/bash

# 设置环境变量
export PYTHONPATH=/app
export PYTHONUNBUFFERED=1

# 等待Neo4j服务启动
echo "等待Neo4j服务启动..."
until nc -z neo4j 7687; do
    echo "Neo4j服务未就绪，等待5秒..."
    sleep 5
done
echo "Neo4j服务已就绪！"

# 启动FastAPI应用
echo "启动Graph-RAG API服务..."
python main.py 