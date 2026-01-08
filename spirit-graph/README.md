# Spirit Graph - 知识图谱构建与智能问答系统

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com/)
[![Neo4j](https://img.shields.io/badge/Neo4j-2025.06.2-orange.svg)](https://neo4j.com/)

Spirit Graph 是一个基于知识图谱的智能问答系统，结合了图数据库（Neo4j）和大语言模型（LLM）技术，能够从文档中自动构建知识图谱，并提供智能问答服务。

## 🌟 核心特性

- 📄 **多格式文档支持**: 支持 PDF、DOCX、PPTX、Excel 等多种文档格式
- 🕸️ **智能图谱构建**: 基于 LLM 的实体和关系自动提取
- 🧠 **智能问答**: 基于知识图谱的上下文感知问答
- 🔄 **模型灵活切换**: 支持 API 模型和本地模型的自动切换
- 📊 **高效缓存机制**: 文档处理结果缓存，避免重复计算
- 🔍 **多模态搜索**: 支持语义搜索和关键词搜索
- 🌐 **RESTful API**: 完整的 REST API 接口
- 🐳 **Docker 部署**: 一键容器化部署

## 🏗️ 系统架构

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   前端界面      │    │   后端服务      │    │   Neo4j数据库   │
│   (Frontend)    │◄──►│   (Backend)     │◄──►│   (Graph DB)    │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                              │
                              ▼
                       ┌─────────────────┐
                       │   LLM服务       │
                       │ (API/Local)     │
                       └─────────────────┘
```

## 📁 项目结构

```
spirit-graph/
├── backend/                 # 后端服务
│   ├── app/                # 主应用目录
│   │   ├── api/           # API接口层
│   │   ├── config/        # 配置管理
│   │   ├── core/          # 核心功能
│   │   ├── extractors/    # 数据提取器
│   │   ├── models/        # 数据模型
│   │   └── services/      # 业务服务层
│   ├── input/             # 输入文档目录
│   ├── cache/             # 缓存目录
│   ├── logs/              # 日志目录
│   ├── main.py           # 主程序入口
│   ├── requirements.txt  # Python依赖
│   └── Dockerfile        # Docker配置
├── frontend/              # 前端界面（待开发）
├── plugins/               # Neo4j插件
│   └── apoc.jar          # APOC插件
├── docker-compose.yml    # Docker编排配置
└── README.md            # 项目文档
```

## 🚀 快速开始

### 环境要求

- Docker & Docker Compose
- Python 3.8+ (本地开发)
- 8GB+ RAM
- 10GB+ 磁盘空间

### 1. 克隆项目

```bash
git clone <repository-url>
cd spirit-graph
```

### 2. 使用 Docker 启动（推荐）

```bash
# 启动所有服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f
```

### 3. 本地开发环境

```bash
# 进入后端目录
cd backend

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp env.example .env
# 编辑 .env 文件，配置必要的环境变量

# 启动后端服务
python main.py
```

## 🔧 配置说明

### 环境变量配置

创建 `backend/.env` 文件：

```env
# Neo4j 配置
NEO4J_URL=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=jydADMIN@123

# API 服务配置
API_HOST=0.0.0.0
API_PORT=8010

# LLM API 配置
DASHSCOPE_API_KEY=your_dashscope_api_key
OPENAI_API_KEY=your_openai_api_key

# 模型配置
DEFAULT_LLM_MODEL=qwen-max
DEFAULT_EMBEDDING_MODEL=text-embedding-v1
```

### Docker 服务端口

- **Neo4j Browser**: http://localhost:7474
- **Neo4j Bolt**: localhost:7687
- **Backend API**: http://localhost:8010
- **API 文档**: http://localhost:8010/docs

## 📚 API 文档

### 核心接口

#### 1. 健康检查
```bash
GET /health
```

#### 2. 文档处理
```bash
POST /api/v1/documents/process
Content-Type: multipart/form-data

{
  "file": "document.pdf",
  "chunk_size": 1000,
  "chunk_overlap": 200
}
```

#### 3. 知识图谱构建
```bash
POST /api/v1/graph/build
{
  "document_id": "doc_123",
  "extraction_config": {
    "entity_types": ["Person", "Organization", "Location"],
    "relation_types": ["WORKS_FOR", "LOCATED_IN", "FOUNDED"]
  }
}
```

#### 4. 智能问答
```bash
POST /api/v1/qa/ask
{
  "question": "什么是知识图谱？",
  "use_graph": true,
  "max_results": 5
}
```

### 完整的 API 文档

访问 http://localhost:8010/docs 查看交互式 API 文档。

## 🛠️ 开发指南

### 技术栈

**后端技术栈**：
- **FastAPI**: 现代、快速的 Web 框架
- **Neo4j**: 图数据库
- **LangChain**: LLM 应用框架
- **Pydantic**: 数据验证
- **Uvicorn**: ASGI 服务器

**AI/ML 组件**：
- **DashScope**: 阿里云 LLM API
- **OpenAI**: OpenAI API
- **Transformers**: Hugging Face 模型
- **SentencePiece**: 文本分词

**文档处理**：
- **PyPDF2**: PDF 处理
- **python-docx**: Word 文档处理
- **openpyxl**: Excel 处理

### 开发流程

1. **添加新功能**：
   - 在 `app/services/` 中添加业务逻辑
   - 在 `app/api/routes.py` 中添加 API 路由
   - 在 `app/models/` 中定义数据模型

2. **测试**：
   ```bash
   # 运行测试
   pytest tests/
   
   # 代码格式化
   black app/
   
   # 类型检查
   mypy app/
   ```

3. **部署**：
   ```bash
   # 构建镜像
   docker-compose build
   
   # 部署
   docker-compose up -d
   ```

## 📊 性能优化

### 缓存策略
- 文档处理结果缓存
- 图谱查询结果缓存
- 模型响应缓存

### 批处理优化
- 文档分块批处理
- 实体关系批量提取
- 并发处理支持

## 🔒 安全考虑

- API 密钥安全存储
- 输入数据验证
- CORS 配置
- 日志脱敏

## 🤝 贡献指南

1. Fork 项目
2. 创建功能分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 打开 Pull Request

## 📄 许可证

本项目采用 MIT 许可证 - 查看 [LICENSE](LICENSE) 文件了解详情。

## 🙏 致谢

- [Neo4j](https://neo4j.com/) - 图数据库
- [FastAPI](https://fastapi.tiangolo.com/) - Web 框架
- [LangChain](https://langchain.com/) - LLM 应用框架
- [DashScope](https://dashscope.aliyun.com/) - 阿里云 AI 服务

## 📞 联系方式

- 项目维护者: [Your Name]
- 邮箱: [your.email@example.com]
- 项目地址: [GitHub Repository URL]

---

**注意**: 这是一个活跃开发中的项目，API 可能会发生变化。请查看最新的文档获取最新信息。 