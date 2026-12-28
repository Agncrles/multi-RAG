# 知识库助手 Vue 前端

Vue 3 + Vite，通过开发代理访问 `http://127.0.0.1:8000` 上的 FastAPI。

## 启动

```bash
# 终端 1：后端（在仓库根目录的 backend 下）
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 终端 2：前端
cd frontend
npm install
npm run dev
```

浏览器打开 http://localhost:5173

生产构建：`npm run build`，静态资源可交由任意 Web 服务器；需将 `/api` 反向代理到后端。

---

## 前端状态与后端对话记录的同步

SQLite（`knowledge.db`）是对话的**唯一事实来源**。前端不在 `localStorage` 里长期保存消息，只维护当前页的内存状态。

| 场景 | 前端行为 | 后端 API |
|------|----------|----------|
| 进入聊天页 | 拉列表 + 当前 id，再拉当前对话消息 | `GET /conversations` → `GET /conversations/{id}` |
| 切换历史 | 更新 `chat_state`，再拉该 id 消息 | `PUT /chat-state/current` → `GET /conversations/{id}` |
| 新建对话 | 调用创建接口，刷新列表并选中 | `POST /conversations` |
| 删除对话 | 删除后按返回的 `current_id` 刷新 | `DELETE /conversations/{id}` |
| **发送问题** | 先在 UI 乐观追加 user 气泡；SSE 过程中只更新**临时** `liveProgress` | `POST /chat/stream` + `conversation_id` |
| SSE 结束 | **必须** `GET /conversations/{id}` 重新加载 `messages` | 流式接口已在服务端写入 user + assistant（或失败卡片） |
| 列表标题/排序 | SSE 后 `GET /conversations` 刷新侧栏（`updated_time`、标题） | 同上 |

要点：

1. **写库在服务端**：带 `conversation_id` 的 `chat/stream` 会在流开始前保存 user 消息，在 `done` / `error` 后保存 assistant 或 `failed` 记录。前端**不**在成功后再 `PUT` 整段 messages，避免与后端竞争。
2. **乐观 UI**：发送瞬间显示 user 消息；助手侧在 `streaming` 时用 `liveProgress` 画步骤条，结束后以**重拉**的 `messages` 为准（含持久化的 `progress` 折叠数据）。
3. **`use_rag`**：仅存在前端 ref，随每次 `chat/stream` 请求传入，不入库。
4. **设置页**与对话状态独立；入库任务用 ingest SSE，不修改对话表。
5. **后台回答**：`App.vue` 用 `KeepAlive` 保留 `ChatView`；生成过程中可路由到 `/settings` 或其它对话，SSE 继续，结束后 SQLite 仍有完整记录。

各文件一句话说明见仓库根目录 [`FILES.md`](../FILES.md)。

---

## 目录

```text
src/
  api/          REST 与 SSE 封装
  components/   侧栏、消息、进度条、错误卡片
  views/        ChatView、SettingsView
  types/        与后端 JSON 对齐的类型
```

对接接口详见 `../backend/README.md`。