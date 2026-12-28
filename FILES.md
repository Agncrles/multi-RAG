# 文件说明（一句话）

> 仓库 <https://github.com/Agncrles/multi-RAG>。下列为纳入版本管理的源码与配置；本地生成物见 `.gitignore`。

## 根目录 · Python 核心

| 文件 | 说明 |
|------|------|
| `config_data.py` | 集中配置模型名、提示词、切块与检索阈值，以及 Chroma 路径策略。 |
| `parsers.py` | 将 txt/pdf/docx 解析为 MinerU content_list，并提供嵌入用 `embed_text`。 |
| `mineru_export.py` | 在 MinerU 环境中运行，把 pdf/docx 导出为 Content List 并落盘图片资源。 |
| `modalities.py` | 为图片、表格、公式块生成可检索的中文说明（不调向量库）。 |
| `knowledge.py` | 切块、嵌入、写入 Chroma 与 SQLite，并做 content_list 指纹去重与索引同步。 |
| `vector_stores.py` | 封装 Chroma 相似检索与硅基流动重排序。 |
| `multi_turn_retrieval.py` | 多路 query、RRF 融合、文献焦点与 `source` 过滤、换话题解锁规则。 |
| `rag.py` | 问答主编排：结构定位、多路检索、联网路由、视觉问答与进度上报。 |
| `requirements.txt` | RAG 栈与 LangChain/Chroma 等 Python 依赖清单。 |
| `.env.example` | API 密钥环境变量模板，复制为 `.env` 后填写。 |
| `.gitignore` | 忽略密钥、向量库、node_modules、解析产物与本地数据库。 |
| `README.md` | 项目总览、架构、参数与运行方式。 |
| `FILES.md` | 本文件：各路径一句话职责说明。 |

## `backend/` · FastAPI

| 文件 | 说明 |
|------|------|
| `backend/requirements.txt` | API 服务额外依赖（FastAPI、uvicorn 等）。 |
| `backend/README.md` | REST/SSE 接口清单与请求响应说明。 |
| `backend/app/main.py` | FastAPI 入口，挂载路由与 CORS。 |
| `backend/app/paths.py` | 将仓库根加入 `sys.path`，供 `import rag` 等。 |
| `backend/app/deps.py` | 单例缓存 `RagService` / `KnowledgeBaseService`。 |
| `backend/app/routers/chat.py` | SSE 流式问答 `POST /chat/stream`。 |
| `backend/app/routers/conversations.py` | 对话 CRUD 与消息读取。 |
| `backend/app/routers/chat_state.py` | 当前选中对话 id 的读写。 |
| `backend/app/routers/documents.py` | 文献列表、上传入库与 ingest 事件流。 |
| `backend/app/routers/config.py` | 只读暴露 `config_data` 参数与脱敏密钥状态。 |
| `backend/app/services/rag_stream.py` | 在线程中调用 `ask_tracked` 并转成 SSE 事件。 |
| `backend/app/services/chat_store.py` | SQLite 对话表读写。 |
| `backend/app/services/conversation_ops.py` | 列表分组、标题与给 RAG 用的 history 裁剪。 |
| `backend/app/services/document_ops.py` | 文献删除等文档侧操作。 |
| `backend/app/services/ingest_jobs.py` | 后台解析入库任务状态与 SSE 推送。 |
| `backend/app/schemas/chat.py` | 对话与消息的请求/响应模型。 |
| `backend/app/schemas/documents.py` | 文献与入库任务的数据模型。 |
| `backend/app/schemas/config_schema.py` | 配置与密钥状态的响应模型。 |
| `backend/app/util/sse.py` | 将事件格式化为 `text/event-stream` 文本。 |
| `backend/app/util/progress.py` | 将检索进度裁剪为可持久化的 `progress` 字段。 |
| `backend/app/util/error_record.py` | 将异常映射为前端错误卡片结构。 |
| `backend/app/util/mask_secret.py` | 密钥脱敏展示。 |
| `backend/app/__init__.py` | 包标记。 |
| `backend/app/routers/__init__.py` | 路由包。 |
| `backend/app/services/__init__.py` | 服务包。 |
| `backend/app/schemas/__init__.py` | 模型包。 |
| `backend/app/util/__init__.py` | 工具包。 |

## `frontend/` · Vue 3

| 文件 | 说明 |
|------|------|
| `frontend/package.json` | 前端依赖与 npm 脚本。 |
| `frontend/vite.config.ts` | Vite 构建配置与 `/api` 开发代理。 |
| `frontend/tsconfig.json` | TypeScript 编译选项与 `@` 路径别名。 |
| `frontend/tsconfig.schema.json` | `tsconfig` JSON Schema 引用。 |
| `frontend/index.html` | SPA 入口 HTML。 |
| `frontend/README.md` | 前端启动方式与和后端同步约定。 |
| `frontend/src/main.ts` | 创建 Vue 应用并挂载路由与全局样式。 |
| `frontend/src/App.vue` | 根组件，`KeepAlive` 缓存聊天页以支持后台 SSE。 |
| `frontend/src/router/index.ts` | `/` 聊天与 `/settings` 设置路由。 |
| `frontend/src/state/chatSession.ts` | 跨页面共享「是否正在后台回答」状态。 |
| `frontend/src/views/ChatView.vue` | 聊天主界面：侧栏、发送、SSE 与多对话切换。 |
| `frontend/src/views/SettingsView.vue` | 文献库、参数只读、密钥状态与入库上传。 |
| `frontend/src/components/HistorySidebar.vue` | 按日期分组的历史对话列表与删除菜单。 |
| `frontend/src/components/MessageList.vue` | 用户/助手消息列表与流式进度占位。 |
| `frontend/src/components/RagProgressPanel.vue` | 检索步骤条、日志与耗时展示。 |
| `frontend/src/components/AssistantAnswer.vue` | 助手正文、可折叠进度与参考资料区。 |
| `frontend/src/components/ErrorCard.vue` | 失败问答的结构化错误卡片。 |
| `frontend/src/api/http.ts` | 封装 `fetch` 请求 JSON API。 |
| `frontend/src/api/sse.ts` | 解析 POST/GET 的 SSE 流。 |
| `frontend/src/api/conversations.ts` | 对话列表与 CRUD 接口。 |
| `frontend/src/api/documents.ts` | 文献与入库任务接口。 |
| `frontend/src/api/config.ts` | 参数与密钥状态接口。 |
| `frontend/src/types/api.ts` | 与后端对齐的 TypeScript 类型。 |
| `frontend/src/utils/citation.ts` | 从回答正文拆分「参考资料」行。 |
| `frontend/src/utils/renderMath.ts` | KaTeX 渲染回答中的公式。 |
| `frontend/src/styles/global.css` | 全局玻璃拟态主题与组件基础样式。 |
| `frontend/src/vite-env.d.ts` | Vite 类型声明。 |

## `data/` · 样例资料

`data/` 下为演示用 txt/pdf（及同名 `.content_list.json` 若已解析）；**不含**运行时向量库与 `assets/` 图片缓存（见 `.gitignore`）。每个文件即一份可入库的独立资料，文件名即对话中的 `参考资料` 来源名。