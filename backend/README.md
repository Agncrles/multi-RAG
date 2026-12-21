# RAG 知识库 FastAPI 后端

复用 `RAG案例/` 下的 `RagService`、`KnowledgeBaseService` 与现有 SQLite（`knowledge.db`），不修改 `rag.py` / `knowledge.py` / `parsers.py` 内部逻辑。

## 启动

```bash
cd RAG案例/backend
# 依赖：RAG案例/.env、RAG案例/requirements.txt 及本目录 requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

交互文档：http://127.0.0.1:8000/docs

健康检查：`GET /health`

所有业务接口前缀：**`/api/v1`**

---

## 接口清单与请求/响应结构

### 1. 对话

#### `GET /api/v1/conversations`

列表、当前选中 id、侧栏时间分组。

**响应 200**

```json
{
  "current_id": "a1b2c3d4e5f6...",
  "conversations": [
    {
      "id": "a1b2c3d4e5f6...",
      "title": "咖啡水温多少",
      "updated_time": "2026-12-21 09:00:00"
    }
  ],
  "groups": [
    { "label": "今天", "conversation_ids": ["a1b2c3d4e5f6..."] }
  ]
}
```

分组标签固定为：`今天` | `昨天` | `七天内` | `更早`（空组不出现）。

---

#### `GET /api/v1/conversations/{conversation_id}`

**响应 200**

```json
{
  "id": "...",
  "title": "...",
  "updated_time": "2026-12-21 09:00:00",
  "messages": [
    { "role": "user", "content": "..." },
    {
      "role": "assistant",
      "content": "正文\n参考资料：foo.pdf",
      "progress": {
        "macro_step": 3,
        "progress_pct": 100,
        "done": true,
        "failed": false,
        "logs": [],
        "total_sec": 8.5
      }
    },
    {
      "role": "assistant",
      "failed": true,
      "title": "...",
      "detail": "...",
      "content": "...",
      "stage": "正在检索向量索引...",
      "exc_name": "AuthenticationError",
      "raw": "..."
    }
  ]
}
```

**404** `{ "detail": "conversation_not_found" }`

---

#### `POST /api/v1/conversations`

新建对话。若**当前对话尚无消息**，不重复创建，直接返回当前对话（与 Streamlit「新对话」一致）。

**请求体**：无

**响应 200**：同 `ConversationDetail`。

---

#### `PUT /api/v1/conversations/{conversation_id}`

整段保存标题和/或消息（前端自行维护时可用）。

**请求体**

```json
{
  "title": "可选",
  "messages": [ { "role": "user", "content": "..." } ]
}
```

**响应 200**：更新后的 `ConversationDetail`。

---

#### `DELETE /api/v1/conversations/{conversation_id}`

**响应 200**

```json
{ "ok": true, "current_id": "新的当前对话id" }
```

---

#### `PUT /api/v1/chat-state/current`

切换当前对话。

**请求体**

```json
{ "conversation_id": "..." }
```

**响应 200**

```json
{ "ok": true, "current_id": "..." }
```

---

### 2. 文档与入库

#### `GET /api/v1/documents`

**响应 200**

```json
{
  "documents": [
    {
      "source": "CRAG_2401.15884.pdf",
      "chunk_count": 120,
      "create_time": "2026-12-20 12:00:00"
    }
  ]
}
```

---

#### `DELETE /api/v1/documents/{source}`

`source` 为文件名（含扩展名，URL 编码）。行为与 Streamlit 一致：仅删除 `documents` 表登记。

**响应 200** `{ "ok": true, "source": "..." }`  
**404** `{ "detail": "document_not_found" }`

---

#### `POST /api/v1/documents/ingest`

`multipart/form-data`，字段名 **`files`**（可多文件）。类型：`.txt` / `.pdf` / `.docx`。

文件先写入 `RAG案例/data/`，再后台线程依次 `KnowledgeBaseService.upload_by_file`（Mineru 等逻辑不变）。

**响应 200**

```json
{ "job_id": "uuid" }
```

**400** `no_files` / `unsupported_type:<filename>`

---

#### `GET /api/v1/documents/ingest/{job_id}`

轮询入库任务。

**响应 200**

```json
{
  "job_id": "...",
  "running": true,
  "total": 2,
  "done": 1,
  "current": "paper.pdf",
  "results": [
    { "name": "a.txt", "ok": true, "result": "[成功] 42段" },
    { "name": "b.pdf", "ok": false, "result": "解析失败：..." }
  ]
}
```

`result` 成功时还可能是 `"[已存在]"`。

---

#### `GET /api/v1/documents/ingest/{job_id}/events`

**SSE**（`text/event-stream`），约每秒推送直至结束。

| event | data |
|--------|------|
| `status` | 同上一轮询 JSON |
| `done` | 任务结束时的最终 status |
| `error` | `{ "code": "job_not_found" }` |

---

### 3. 问答（SSE 进度）

#### `POST /api/v1/chat/stream`

**请求体**

```json
{
  "question": "用户本轮问题",
  "use_rag": true,
  "conversation_id": "可选，提供则服务端自动写入 SQLite",
  "history": "可选；未提供 conversation_id 时作为 ask_tracked 的历史"
}
```

持久化规则（提供 `conversation_id` 时）：

1. 写入 user 消息；首条 user 时更新 `title`  
2. `history` 取自库中消息，排除 `failed` 与本轮 user  
3. 成功后写入 assistant（`content` + `progress`）；失败写入 `error_record` 结构  

**响应**：`text/event-stream`

| event | data 说明 |
|--------|-----------|
| `progress` | `rag.ask_tracked` 中途状态：`macro_step`, `progress_pct`, `started_ms`, `logs`, `done`, `failed` 等 |
| `done` | `{ "answer": "完整回答（含参考资料行）", "progress": { ... }, "conversation_id": "..." }` |
| `error` | `{ "error": { ...error_record 字段 }, "progress": { ... }, "conversation_id": "..." }` |

**progress 单条 log**

```json
{
  "title": "正在检索向量索引...",
  "detail": "...",
  "status": "active | done | failed",
  "elapsed_sec": 1.2,
  "badge": "可选，如 重排已执行"
}
```

**curl 示例**

```bash
curl -N -X POST http://127.0.0.1:8000/api/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d "{\"question\":\"什么是 RAG？\",\"use_rag\":true,\"conversation_id\":\"你的id\"}"
```

---

### 4. 配置与密钥状态（只读）

#### `GET /api/v1/config/params`

**响应 200**

```json
{
  "retrieve_k": 10,
  "rerank_k": 3,
  "rerank_score_min": 0.15,
  "chunk_size": 300,
  "chunk_overlap": 40,
  "embedding_model_name": "Qwen/Qwen3-Embedding-4B",
  "embedding_dimensions": 2560,
  "chroma_space": "cosine",
  "chat_model_name": "deepseek-ai/DeepSeek-V3.2",
  "read_only": true,
  "note": "参数来自 config_data.py，暂不支持通过 API 写回。"
}
```

---

#### `GET /api/v1/config/keys`

不回传完整密钥。

**响应 200**

```json
{
  "keys": [
    {
      "name": "硅基流动",
      "env": "SILICONFLOW_API_KEY",
      "configured": true,
      "masked": "sk-a****yz12",
      "note": "对话、嵌入和重排都用它。"
    },
    {
      "name": "千帆",
      "env": "QIANFAN_ACCESS_TOKEN",
      "configured": false,
      "masked": "",
      "note": "没配的话，判断要联网之后也查不了网页。"
    }
  ]
}
```

---

## 环境变量

与 Streamlit 相同，见 `RAG案例/.env`：

- `SILICONFLOW_API_KEY`（必填，由 `config_data` 加载）
- `QIANFAN_ACCESS_TOKEN`（可选）
- `RAG_CHROMA_PATH`（可选）
- `MINERU_PYTHON`（见 `parsers.py`）