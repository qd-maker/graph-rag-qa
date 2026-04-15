# graph-rag-qa

基于 FastAPI 和 Wikidata SPARQL 的多跳推理问答系统骨架，当前模块完成了服务入口、Wikidata 查询封装和健康检查能力，便于后续扩展图检索、推理链生成与问答编排。

## 技术栈

- FastAPI
- SPARQLWrapper
- Pydantic v2
- Uvicorn
- Docker / Docker Compose

## 项目结构

```text
app/
├── api/
├── models/
├── services/
├── utils/
└── main.py
```

## 快速开始

### 1. 安装依赖

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 2. 启动服务

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Docker 启动

```bash
cp .env.example .env
docker compose up --build
```

## API 文档

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### 健康检查

`GET /api/health`

示例响应：

```json
{
  "status": "ok",
  "wikidata": {
    "status": "ok",
    "endpoint": "https://query.wikidata.org/sparql",
    "detail": "Wikidata SPARQL endpoint reachable."
  }
}
```

## Wikidata 服务能力

`app/services/wikidata.py` 提供以下异步方法：

- `entity_search(query, limit=5)`：实体搜索
- `get_entity_info(entity_id)`：查询实体详情
- `get_relations(entity_id, limit=20)`：获取实体直接关系

实现特性：

- `SPARQLWrapper` 封装
- 类型注解与 Pydantic 模型输出
- 超时控制
- 重试机制
- 结构化日志
- 错误统一封装
