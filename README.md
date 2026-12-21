# RAG 知识库问答

这一版在上一版（文献锁定、表号/图号结构定位）的基础上，又加了两件事：**聊天页可开关「文献查询」**，以及**本地没有命中片段时，由大模型先判断要不要联网，再决定是否调用千帆**。

关掉文献查询后，不再锁定文献、不做结构定位、不走向量检索和重排，但可以照常聊天；若本地没有片段，仍会走路由判断，需要时联网，否则直接用对话模型回答。打开文献查询时，流程与上一版一致：先判断在问哪篇文献、有没有提到表号图号；提到就直接到 `content_list.json` 里按 caption 定位；没提到就走向量检索，锁定了文献就只在该文件内召回。拿到片段后，命中图片就连原图交给视觉模型，只命中文字就按片段回答；本地一段都没有时，先走 `route_prompt` 输出「是」或「否」，只有「是」才调千帆，否则走 `direct_prompt`，避免打招呼、问模型身份这类问题也被强行搜网页。

资料解析部分仍是 txt、PDF 和 DOCX：PDF 与 Word 由 G 盘上的 MinerU 拆成按阅读顺序排列的内容块，图片、表格和公式再带上周围正文写成说明，然后和正文一起嵌入 Chroma。

嵌入、对话、视觉和重排序都走硅基流动，密钥放在 `RAG案例/.env` 的 `SILICONFLOW_API_KEY` 里。网页搜索的密钥是同一个文件里的 `QIANFAN_ACCESS_TOKEN`。MinerU 装在 `G:\MinerU`，不装进本案例的 Python 环境。

**前后端分离（本仓库新增）**：`backend/` 为 FastAPI，复用本目录下 `rag.py`、`knowledge.py` 等；`frontend/` 为 Vue 3 + Vite。问答与入库进度走 SSE。`app_file_upload.py` 与 `ui_rag_progress.py` **保留**作 Streamlit 对照，仍可用 `streamlit run app_file_upload.py` 启动。接口说明见 `backend/README.md`，前端说明见 `frontend/README.md`。

---

## 一、这一版做了什么

**新增：文献查询开关。** 输入框上方有「文献查询」开关，默认打开，状态保存在 `st.session_state["use_rag"]`，通过 `ask(..., use_rag=...)` 传给 `RagService`。打开时走完整的本地检索链路；关闭时跳过锁定文献、表号/图号定位、向量召回和重排，进度面板会标明「文献查询已关闭」。联网与路由判断不受开关影响——关文献查询后仍可问常识或时效问题，由模型决定是否搜网页。

**新增：联网路由。** 本地 `docs` 为空时（包括文献查询关闭、或打开后重排没留下任何片段），先调用与问答同一个 `chat_model` 的 `route_chain`，按 `route_prompt` 只输出「是」或「否」。`_need_web()` 只看回答是否以「是」开头；否、空、解释性长文或接口失败一律当作不联网，走 `direct_chain`。本地已有片段时不走路由，行为与以前相同。检索进度里会单独显示「正在判断是否需要联网查询」及耗时。

**上一版起已有：锁定是哪篇文献。** 问答历史里每段助手回答末尾都有 `参考资料：文件名` 行，`_history_sources` 从后往前抽出文件名并按「越近越靠前」去重；它和 `_all_sources`（库里全部文件名）一起构成候选池。`_pick_source` 按三条规则挑一篇：精确匹配（取最长 key，避免 `GraphRAG` 抢走 `GraphRAG-R1`）、模糊匹配（救「HippoRAG 漏了个 2」这类漏字错字）、代词与编号继承（问题里有「这篇」「它」，或者只说了「figure3」「table2」时，继承最近引用的一篇）。分数接近时宁可放弃——锁错比不锁更糟，会直接排除正确答案。

**上一版起已有：按表号图号直接定位。** 问题里出现 `table1`、`Fig. 2`、`图3`、`表1` 时，`_figure_ref` 抽出 `(kind, number)`，`_find_ref_block` 到 `content_list.json` 的 caption 里找那一个块，包成 `Document` 后**跳过向量检索和重排**。实测锁定 HippoRAG2 后问「这篇文献的 table1 在对比什么」，10 段候选的重排分全部低于 0.35，正确的 Table 1 被刷掉；而结构匹配稳定排第 1，且整个定位过程只要 2 毫秒。

**上一版起已有：向量检索也限定在单篇文献内。** `similarity_search` 加了 `source` 参数，用 Chroma 的 `where={"source": ...}` 过滤。锁定的文档一条都没召回时退回全库重查——文档都有几百段，正常查询不可能 0 条，0 条就是锁错或没入库的信号。

**上一版起已有：检索进度面板。** `ui_rag_progress.py` 把 `ask_tracked` 上报的状态渲染成步骤条和日志列表，每一阶段显示标题、耗时和徽标（「结构定位」或「重排已执行」），能一眼看出这轮走的是哪条检索线路。

**界面与设置页**：左侧按日期分组展示历史对话；「设置」中集中管理文献库上传、解析入库、已入库列表与密钥状态（检索参数仍写在 `config_data.py`，设置页仅提示）。

**其它（上一版）**：依赖补了 `rapidfuzz`（文件名模糊匹配）；`requirements.txt` 之前缺它，换机器会 `ImportError`。

以下能力自更早版本起沿用，本版未改核心逻辑：

- **解析**：`parsers.py` 接收 txt、pdf、docx。txt 整篇成一块。pdf 和 docx 通过子进程调用 `mineru_export.py`，使用 MinerU basic 的 ONNX 模型，输出 Content List。ONNX 固定在 CPU 上跑，因为本机 RTX 2050 只有 4GB 显存。页眉页脚丢掉，表格转成 Markdown，图片落到 `data/assets/`。
- **上下文说明**：`modalities.py` 给图片、表格、公式写说明。取当前页及前后各一页的正文，最多 2000 字，写进块的 `text`。图片路径仍只记在图片块上，周围正文不带链接。
- **入库**：`knowledge.py` 先说明、再保存 `文件名.content_list.json`，再切块嵌入。正文按 300 字切开，表格、公式、图片整块保留。指纹按 content_list 的 JSON 计算。metadata 增加 `block_type`、`page_idx`、`img_path`。
- **回答**：`rag.py` 检索到仍存在的图片路径时，走 `Qwen3-VL-8B`；否则走 `DeepSeek-V3.2`。网页搜索和多轮改写也用这个对话模型。
- **资料**：`data/` 里除了原来的中文 txt，还有从 `RAG论文` 复制来的 11 份论文 PDF。

还没有做知识图谱，也没有做视频转写。命中图片周围的正文时，不会自动把原图送给视觉模型。

---

## 二、它能做什么

- **文献查询开关**：输入框上方可打开或关闭本地文献检索；关闭后不查库，仍可联网或由模型直答。
- **上传与入库**：在「设置 → 文献库」选 txt、pdf 或 docx，点「解析并入库」，然后在聊天页提问。
- **按表号图号定位**：问「这篇文献的 table1 在对比什么」「Fig. 2 画了什么」时，直接到 `content_list.json` 里按 caption 找到那一个块，不走向量检索，2 毫秒完成。
- **锁定文献后只在该文件内检索**：刚聊完某篇论文，接着问「这篇文献用了哪些数据集」，只在那篇里召回，不会串到别的论文。
- **带来源的回答**：资料里有答案时按资料回答，并在末尾给出 `参考资料：文件名`。
- **看图回答**：检索命中图片块，且图片文件还在时，视觉模型同时看到文字片段和原图。
- **多轮追问**：带「它」「呢」这类省略时，先补全成独立问题再检索。换话题的完整问题保持原句。
- **本地无片段时由模型决定是否联网**：先走路由判断；只有模型输出「是」才调用千帆。搜索无结果或未配置千帆密钥时，走模型自身知识，并按 `【模型回答】` 约定决定是否附来源。
- **多段历史对话**：左侧列表可新开、切换对话，记录存在 SQLite 里。
- **检索过程可见**：等待时有步骤条和日志，能看出这轮走的是结构定位还是向量检索、各自花了多久。
- **浅色 / 暗色**：右上角 Streamlit 菜单里切换，样式在 `.streamlit/config.toml`。
- **索引自动重建**：切块长度、分隔符、嵌入模型、向量维度或距离度量一变，自动清空旧向量重新入库。

---

## 三、数据流向

```mermaid
flowchart TD
    F["data 下的 txt / pdf / docx"] --> P{后缀}
    P -->|txt| T["parsers.parse_txt<br/>整篇一个 text 块"]
    P -->|pdf 或 docx| M["子进程 mineru_export.py<br/>MinerU basic"]
    M --> N["parsers._normalize_blocks<br/>text / table / equation / image"]
    T --> D["modalities.describe_blocks"]
    N --> D
    D --> C["附近正文：当前页 ± 1 页，最多 2000 字"]
    C --> VLM["图片：Qwen3-VL-8B<br/>表格和公式：DeepSeek-V3.2"]
    VLM --> JSON["文件名.content_list.json"]
    JSON --> SPLIT["knowledge.chunks_from_blocks<br/>正文 300 字重叠 40<br/>表格、公式、图片整块"]
    SPLIT --> EMB["Qwen3-Embedding-4B"]
    EMB --> CHROMA[("Chroma<br/>文字 + block_type / page_idx / img_path")]
    EMB --> DB[("SQLite documents<br/>content_list 的 MD5")]

    Q["问题 + 最近对话"] --> RW["rag._rewrite"]
    RW --> RAGON{"文献查询<br/>开启?"}
    RAGON -->|否| HAS
    RAGON -->|是| LOCK["rag._pick_source<br/>锁定是哪篇文献"]
    LOCK --> REF{"提到表号/图号?"}
    REF -->|是| FIND["rag._find_ref_block<br/>读 content_list.json 按 caption 定位"]
    REF -->|否| QEMB["问题向量"]
    FIND --> FOUND{"找到块?"}
    FOUND -->|是| HAS
    FOUND -->|否| QEMB
    QEMB --> TOP["向量召回 10 段<br/>锁定文献时加 source 过滤"]
    CHROMA --> TOP
    TOP --> RERANK["bge-reranker 留下最多 3 段"]
    RERANK --> HAS{有片段?}
    HAS -->|没有| ROUTE["route_chain<br/>是否联网?"]
    ROUTE -->|是| WEB{千帆有结果?}
    ROUTE -->|否| DIRECT["DeepSeek-V3.2 直接回答"]
    WEB -->|有| CHAT["DeepSeek-V3.2 按网页摘要回答"]
    WEB -->|没有| DIRECT
    HAS -->|有| IMG{片段里有图片文件?}
    IMG -->|有| VISION["Qwen3-VL-8B 看文字和原图"]
    IMG -->|没有| TEXTANS["DeepSeek-V3.2 按文字片段回答"]
    VISION --> OUT["回答，并附参考资料文件名"]
    TEXTANS --> OUT
```

对应到代码：

| 环节 | 文件 | 关键函数 / 类 |
|---|---|---|
| 配置集中管理 | `config_data.py` | 模型、prompt、切块参数、检索数量 |
| MinerU 导出 | `mineru_export.py` | `parse`、`render`，只在 MinerU 的 Python 里运行 |
| 解析成内容块 | `parsers.py` | `parse_file`、`parse_with_mineru`、`embed_text` |
| 图片、表格、公式说明 | `modalities.py` | `describe_blocks`、`nearby_text` |
| 切块 + 向量化 + 入库 | `knowledge.py` | `upload_by_file`、`upload_blocks`、`sync_index` |
| 检索 + 重排序 | `vector_stores.py` | `similarity_search`、`rerank` |
| 锁定文献 + 结构定位 | `rag.py` | `_history_sources`、`_pick_source`、`_figure_ref`、`_find_ref_block`、`_block_to_doc` |
| 问答编排 | `rag.py` | `ask`、`ask_tracked`、`_need_web`、`_image_paths`、`_ask_with_images` |
| 检索进度 UI | `ui_rag_progress.py` | 步骤条、日志、错误卡片 |
| 网页界面 | `app_file_upload.py` | 聊天、文献查询开关、设置页、历史对话 |

---

## 四、技术栈

### 依赖组件

| 技术 | 本机版本 | 用途 |
|---|---|---|
| Python | 3.13 | 运行环境（Conda env `langgraph`） |
| Streamlit | 1.66 | 聊天式 Web 界面、文件上传、会话状态、浅色/暗色主题 |
| LangChain Core | 1.6 | `PromptTemplate`、`RunnableLambda`、LCEL 管道 |
| LangChain OpenAI | 1.1 | 用 OpenAI 兼容接口调用硅基流动的对话和嵌入模型 |
| LangChain Text Splitters | 1.1 | `RecursiveCharacterTextSplitter` 递归切块 |
| ChromaDB | 1.5 | 本地持久化向量库（HNSW + cosine） |
| 标准库 urllib | — | 调用硅基流动 `/v1/rerank` 和千帆网页搜索 |
| SQLite | 标准库 | 资料指纹表 + 对话记录（`knowledge.db`） |

> `streamlit` 需要较新版本（本机 1.66）：代码里用了 `width="stretch"`、`st.container(key=...)`、`st.columns(vertical_alignment=...)` 和 `st.html(..., unsafe_allow_javascript=True)` 这些较新的 API，老版本会直接报 `TypeError`。

### 用到的模型

| 角色 | 模型 | 运行方式 | 说明 |
|---|---|---|---|
| 嵌入 | `Qwen/Qwen3-Embedding-4B` | 硅基流动 `/v1/embeddings`，2560 维 | 查询侧加检索指令，文档按原文嵌入；换模型后必须重新入库 |
| 对话 | `deepseek-ai/DeepSeek-V3.2` | 硅基流动，`temperature=0`，上下文约 16 万 | 纯文本回答、多轮改写，以及表格、公式的说明 |
| 视觉 | `Qwen/Qwen3-VL-8B-Instruct` | 硅基流动，同一把密钥 | 给图片写说明；检索命中图片时看图回答 |
| 重排序 | `BAAI/bge-reranker-v2-m3` | 硅基流动 `/v1/rerank` | 返回 0 到 1 的相关性分数，低于 0.15 的片段丢掉 |
| 文档解析 | MinerU 4.2.3 basic / ONNX | `G:\MinerU`，Python 3.12 | 只解析 pdf 和 docx，不负责嵌入 |
| 联网路由 | 同对话模型 `DeepSeek-V3.2` | 硅基流动 | 本地 `docs` 为空时，按 `route_prompt` 输出「是/否」，只认开头「是」 |
| 网页搜索 | 千帆 `baidu_search_v2` | `https://qianfan.baidubce.com/v2/ai_search/web_search` | 仅路由判断为「是」时调用，密钥读 `QIANFAN_ACCESS_TOKEN` |

---

## 五、关键实现细节

### 1. 三种检索方式：结构定位、向量召回、重排

问题里提到表号或图号（`table1`、`Fig. 2`、`图3`、`表1`）时，不走向量检索。先 `_pick_source` 判断在问哪篇文献，再 `_find_ref_block` 直接到 `content_list.json` 的 caption 里按编号找那一个块：

```python
source_filter = _pick_source(question, history, pool=_all_sources())
ref = _figure_ref(question)                       # ("table", 1)
block = _find_ref_block(source_filter, *ref)      # 读 JSON 按 caption 匹配
docs = [_block_to_doc(block, source_filter)]
```

**这一步必须跳过重排。** 实测锁定 HippoRAG2 后问「这篇文献的 table1 在对比什么」，10 段候选的重排分全部低于 0.35，正确的 Table 1 被刷掉——因为 `table1` 只有「身份」没有「内容」，重排器无从判断。结构匹配是精确查找，目标是确定的，不该再让语义模型投一次票。

没提到表号图号，才走向量召回：先取 10 段候选，再调用硅基流动重排序接口打分。

```python
candidates = self.similarity_search(query, config.retrieve_k)   # 10
return self.rerank(query, candidates, config.rerank_k)          # 3
```

重排后还会丢掉分数低于 `rerank_score_min = 0.15` 的片段。**这一步是「查不到就不硬答」的关键**——如果全被过滤掉，`ask()` 不会拿本地资料编答案，而是先尝试网页搜索。

用 24 个问题（16 个库里有答案、8 个库里没有）实测最高重排分，**两类分数是重叠的，没有干净的切分点**：

| 类别 | 最高分范围 | 代表样本 |
|---|---|---|
| 库里有答案 | 0.0448 ～ 0.9685 | 退货运费谁承担 **0.0448**、手冲咖啡水温 **0.1681**、猫咪多久喂一次 **0.2167** |
| 库里没有 | 0.0000 ～ 0.4711 | 比特币多少钱 **0.0000**、明朝灭亡 **0.0002**、珠穆朗玛峰有多高 **0.2105** |

不同阈值下的取舍：

| 阈值 | 本地答对的有答案问句 | 误留的无关问句 |
|---|---|---|
| 0.35 | 12/16 | 1/8 |
| 0.25 | 13/16 | 1/8 |
| **0.15** | **15/16** | 2/8 |
| 0.05 | 15/16 | 3/8 |

所以阈值只能做粗调，不是判据。定 0.15 的取舍是：多留下 3 个本来就有答案的问句（咖啡水温 0.168、猫咪喂养 0.217、红烧肉放盐 0.263），代价是最多放进 1 个明显无关的片段（珠峰 0.2105 命中的是一段讲 Tenerife 国家公园的英文）。

**0.35 的代价更隐蔽也更贵**：「手冲咖啡水温怎么控制」的正确答案向量检索排第 1、片段里就有「浅烘 92℃到 94℃」，却因为 0.168 < 0.35 被刷掉，明明库里有答案却去联网搜网页。这个案例的核心就是让本地资料说话，所以选 0.15。

**两个阈值都救不了的情况**：`退货运费谁承担` 的正确片段排第 1 但只有 0.0448，任何阈值都会把它刷掉。这属于重排器对短疑问句的系统性低分，改阈值解决不了，得靠多路召回（见 `这一版说明.md` 的下一步）。

另外，`similarity_search` 现在支持 `source` 参数，锁定了文献时只在该文件内检索：

```python
candidates = self.similarity_search(query, config.retrieve_k, source_filter)
```

这样「这篇文献用了哪些数据集」不会召回别的论文。**锁定的文档一条都没召回时退回全库**——文档都有几百段，正常查询不可能 0 条，0 条就是锁错或没入库的信号。

### 1.1 怎么判断在问哪篇文献

历史里每段助手回答末尾都有 `参考资料：文件名` 行，`_history_sources` 从后往前抽出文件名并按「越近越靠前」去重。它和 `_all_sources`（库里全部文件名）一起构成候选池。

`_pick_source` 按三条规则挑：

- **精确**：文件名的 key 出现在问题里，取最长的那个。`GraphRAG-R1` 的 key 是 `graphragr1`，比 `GraphRAG` 的 `graphrag` 长，不会被误抢。
- **模糊**：救漏字和错别字，比如「HippoRAG 漏了个 2」。三个门槛——key 不短于 6 个字符、`partial_ratio >= 0.85`、比第二名高 0.10。还要求命中窗口不短于 `len(key) - 1`，否则 `search` 撞 `searchr1` 只对上开头也算命中。
- **代词继承**：问题里有「这篇」「它」时，或者提到表号图号（`figure3`、`table2`），继承候选里最近引用的一篇。**表号图号也算省略**——11 篇论文全都有 Fig 3，光凭编号定位不到文献，必须靠上下文继承。

挑不出来就返回空串走全库检索。**分数接近时宁可放弃**——锁错比不锁更糟，会直接排除正确答案。

key 的算法：去扩展名、剥掉末尾 arXiv 号、转小写、去掉空白和 `_-.`。问题侧用同一口径归一化，否则「GraphRAG R1」的空白会让它匹配不上 `graphragr1`。

### 2. 多轮对话先改写再检索

界面上的历史已经存在当前对话的 `messages` 里。提问时把当前这句话之前的记录传给 `ask(question, history)`。当前问题里有代词或省略（如「它」「呢」）时，`_rewrite()` 才把追问补全；已经完整或换了话题的句子保持原样，再拿去检索和网页搜索。改写结果如果只是上一句的重复，也退回当前问题。prompt 里还会带上最近 6 条消息（约 3 轮），没有历史时写成「无」。

### 3. 本地没有片段时：先路由，再决定是否搜网页

本地 `docs` 为空时（文献查询关闭、或打开后重排未留下片段），不立刻调用千帆。先 `route_chain.invoke({"history": history_text, "question": question})`，由 `_need_web()` 判断输出是否以「是」开头。要联网才 `_web_search(search_question)`；不要联网、路由失败、或未配置 `QIANFAN_ACCESS_TOKEN` 时，直接 `direct_chain`。

搜索结果不写入 Chroma。千帆查询有长度限制，`_search_query()` 会把问题截到大约 72 个长度单位（一个汉字算 2）。搜到网页时走 `web_prompt`，回答依据标题和摘要；搜索为空则仍走 `direct_prompt`。

改完 `rag.py` 或 `config_data.py` 后要重启 Streamlit。`@st.cache_resource` 会把 `RagService` 留在进程里，不重启的话界面仍在用旧链路。

### 4. 靠 prompt 标记区分「来自资料」还是「来自模型」

有资料、有网页、以及纯模型回答，都可能需要决定要不要附来源。做法是约定一个标记：

- 依据资料或网页回答时，prompt 要求**不写**「【模型回答】」，于是 `_own_answer()` 返回 `None`，资料命中时再附上来源；
- 模型决定不用这些材料时，prompt 要求**第一行只能写**「【模型回答】」，`_own_answer()` 剥掉标记后直接返回答案，跳过来源拼接。

### 5. 入库去重与幂等

- 每份文件把 content_list 序列化成 JSON 再算 MD5，与 `documents` 表里记录比对，相同就返回 `[已存在]`，不重复切块。说明一变，指纹也会变。
- 内容变了则先 `collection.delete(where={"source": filename})` 再写入，避免同一文件留下新旧两套片段。

### 6. 索引配置变更自动重建

`index_meta` 表存着当前的切块长度、重叠、分隔符、嵌入模型名、向量维度和距离度量。`sync_index()` 与当前配置比对，不一致就删 collection、清空登记表，再重新入库。**避免「老向量用旧模型生成、新向量用新模型生成」这种混在一起却查不出问题的情况。**

它的调用时机只有两处，都不是页面启动时：

- `python knowledge.py` 跑批量入库前；
- 网页里第一次点「解析并入库」，`get_knowledge_service()` 内部先调一次（`@st.cache_resource` 保证一个进程只跑一次）。

### 7. 会话状态与数据持久化

Streamlit 每次交互都会重跑整个脚本，所以：

- 对话列表放在 `st.session_state`，只在本次会话第一次进入时读库；
- 模型对象（`RagService`、`KnowledgeBaseService`）用 `@st.cache_resource` 缓存，整个进程只初始化一次；
- `rag` 采用函数内延迟导入，让页面先画出来，等第一次提问再加载模型。

对话表设计得很简单：`conversations` 一段对话一行，消息整体存成 JSON 文本；`chat_state` 只记当前选中的 id。这样切对话不需要改动任何消息行。

### 8. 聊天气泡和浅色 / 暗色

用户消息靠右、助手消息靠左。气泡背景画在 `[data-testid="stMarkdownContainer"]` 上，避免外层 flex 把框裁得比文字矮。颜色用 `light-dark()`，不用空的 `var(--primary-color)`。主题色、圆角和字体在 `.streamlit/config.toml` 的 `[theme.light]` / `[theme.dark]`，切换入口是页面右上角菜单。

### 9. 前端滚动控制

聊天页要的是「页面不滚、消息区自己滚、新消息自动贴底」。这靠注入一小段 JS 实现：定时器轮询，把消息容器 `scrollTop` 设为 `scrollHeight`；用户一旦向上滚轮就取消贴底标记，不再把视口强行拽回底部。

---

## 六、目录结构

```
RAG案例/
├── config_data.py          # 本案例的配置中心，密钥、模型、提示词、切块和检索参数都从这里读，其他文件不写死这些值。
├── parsers.py              # 把一个文件解析成按阅读顺序排列的 content_list，不做切块、不写向量、不调用视觉模型。
├── mineru_export.py        # MinerU 侧的导出脚本，只负责把 pdf 或 docx 变成 Content List JSON，不切块、不嵌入。
├── modalities.py           # 给 content_list 里的图片、表格、公式补一段可检索的文字说明，不切块，也不生成向量。
├── knowledge.py            # 知识库入库，把解析和说明之后的 content_list 切成片段、变成向量，写入 Chroma 和 SQLite。
├── vector_stores.py        # 向量检索与重排序，只读 Chroma，不解析文件，也不调用视觉模型。
├── rag.py                  # 问答编排，负责改写问题、锁定文献、按表号图号定位、检索、决定用哪个模型回答，以及在答案末尾附上文件名。
├── ui_rag_progress.py      # 把 ask_tracked 上报的进度状态渲染成步骤条和日志列表，纯 HTML/CSS，不发请求。
├── app_file_upload.py      # Streamlit 聊天页，只负责界面、上传和历史，解析与回答都调用别的模块。
├── boot.bat                # 双击后检查 Python、安装依赖并打开网页。
├── requirements.txt        # boot.bat 安装依赖时使用的版本。
├── .env.example            # 密钥模板，复制成 .env 后填写。
├── .streamlit/config.toml  # 浅色和暗色主题。
├── data/                   # 18 个中文 txt，以及 11 份 RAG 论文 PDF。
├── .gitignore              # 忽略虚拟环境、向量库、密钥、解析图片和 content_list。
│
├── ../rag_chroma/          # 向量库。必须是纯英文路径，中文目录下 HNSW 索引会写坏。
├── .env                    # 硅基流动和千帆密钥，不入库。
└── knowledge.db            # SQLite：资料登记和对话记录，本地生成，不入库。
```

---

## 七、怎么跑起来

### 1. 准备密钥

这个案例不再需要本机 Ollama。在 `RAG案例/.env` 写入：

```bash
SILICONFLOW_API_KEY=sk-你的密钥
QIANFAN_ACCESS_TOKEN=bce-v3/你的千帆密钥
```

`QIANFAN_ACCESS_TOKEN` 可以留空。这时即使路由判断要联网，也无法调用千帆，会退回 `direct_prompt` 由模型直接回答。

默认对话模型是 `deepseek-ai/DeepSeek-V3.2`，要换模型改 `config_data.py` 里的 `chat_model_name`。重排序用硅基流动的 `BAAI/bge-reranker-v2-m3`，和对话、嵌入共用硅基流动密钥。

### 2. 装依赖

```bash
pip install -r requirements.txt
```

### 3. boot.bat

把整个 `RAG案例` 文件夹拷到另一台 Windows 电脑。那台电脑需要已安装 Python 3.11 或更高版本，并勾选 Add python.exe to PATH。`.env` 要一起拷走。已有向量库在上一级的 `rag_chroma`，想保留检索结果就把这个文件夹也拷走；若新位置的路径里有中文，向量库会自动改放到 `C:\rag_case_chroma`，需要把原来的 `rag_chroma` 内容放进去。

双击 `boot.bat`。第一次会在文件夹里创建 `.venv` 并按 `requirements.txt` 安装依赖，然后打开 http://localhost:8501。本机如果已经有 `E:\anaconda\envs\langgraph`，会直接用它，不再装一套。

MinerU 仍在 `G:\MinerU`。没有它时，已经入库的资料可以提问；新的 PDF 和 DOCX 解析会失败。

### 4. 命令行启动

**命令行批量入库**（把 `data/` 下的 txt、pdf、docx 写进向量库。PDF 会调用 MinerU，并请求硅基流动写说明和嵌入）：

```bash
python knowledge.py
```

**启动网页（Streamlit 对照版）**（可上传、可提问、有历史对话）：

```bash
streamlit run app_file_upload.py
```

**启动前后端分离版**：

```bash
# 终端 1：API（工作目录 backend）
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 终端 2：Vue（开发代理 /api → 8000）
cd frontend
npm install
npm run dev
```

浏览器打开 http://localhost:5173。生产环境可先 `npm run build`，再由静态服务器反代 `/api`。

`data/` 里有 18 份中文 txt，以及 11 份 RAG 论文 PDF。**这一版改过解析和说明之后，旧向量对不上新的 content_list。** 需要重新跑 `python knowledge.py`，或在网页里把 PDF 再传一次。索引为空时提问不会报错，只是检索结果为空，接着尝试网页搜索或模型自身知识。

MinerU 依赖 `G:\MinerU\.venv` 和 `G:\MinerU\models`。换机器时改 `parsers.py` 里的 `MINERU_PYTHON`，或设置环境变量 `MINERU_PYTHON`。

### 5. 单独调试检索

```bash
python vector_stores.py   # 内部写死了问题：我的体重180斤，尺码推荐？
```

会打印 Top-3 片段及其来源文件名，用来确认切块和重排是否正常。

---

## 八、可调参数

全部集中在 `config_data.py`：

| 参数 | 当前值 | 作用 |
|---|---|---|
| `chunk_size` | 300 | 单段最大字符数 |
| `chunk_overlap` | 40 | 相邻段重叠字符数，防止答案被切断 |
| `separators` | 段落 → 换行 → 空格 → 句号问号叹号 | 递归切块的优先顺序 |
| `retrieve_k` | 10 | 向量检索召回的候选段数 |
| `rerank_k` | 3 | 重排后送给对话模型的段数 |
| `rerank_score_min` | 0.15 | 重排分数下限，低于此值视为不相关 |
| `chroma_space` | `cosine` | 向量距离度量 |
| `embedding_dimensions` | 2560 | 当前嵌入向量维度，变更会触发重建索引 |
| `vision_model_name` | `Qwen/Qwen3-VL-8B-Instruct` | 图片说明，以及命中图片时的回答 |
| `prompt_template` | 见源码 | 只有文字片段时的提示词，含 `【模型回答】` 约定 |
| `vision_prompt` | 见源码 | 同时有文字和图片时的提示词 |
| `direct_prompt` | 见源码 | 本地和网页都没有材料时的直答提示词 |
| `web_prompt` | 见源码 | 只有网页摘要时的提示词 |
| `rewrite_prompt` | 见源码 | 把带上下文的追问改写成独立问题 |
| `route_prompt` | 见源码 | 本地无片段时判断要不要联网，只输出「是」或「否」 |

**调参直觉**：答案总被切断就加大 `chunk_size`；回答总在编造就提高 `rerank_score_min`；引用资料里混进无关内容就减小 `rerank_k`。

---

## 九、已知限制

- **网页搜索只在本地无片段且路由输出「是」时触发**：资料里能搜到片段时不会联网；本地为空时仍可能因路由判「否」而不搜网页。
- **联网路由只认开头「是」**：模型若输出「需要联网」等长句而非以「是」开头，会被当作不联网；判错时可能该搜未搜或该直答却去搜。
- **追问改写靠关键词门 `_needs_history`，误报漏报并存**：「呢」「其他」会误伤完整问题，「怎么部署？」这类无标记追问又漏掉；漏报只伤召回，但会串联触发上一条的联网兜底。
- **千帆查询很短**：一个问题大约 72 个长度单位，超长会被截断。
- **txt 必须是 UTF-8**：非 UTF-8 编码会提示「不是 UTF-8 文本」，不会入库。pdf 和 docx 由 MinerU 解析。
- **图片路径不写进周围正文**：只有图片块的 metadata 带 `img_path`。上下文放在图片说明里。
- **扫描件取决于 MinerU basic**：没有文字层的页面要靠 OCR。这一版没有下载更大的 VLM 解析档位。
- **`max_split_char_number` 目前未被使用**：配置里保留了，但没有代码引用它。
- **降级链只兜「搜不到」不兜「搜不了」**：`_web_search` 和 `rerank` 只捕获 `HTTPError`，超时、断网抛出的 `URLError`/`TimeoutError` 直接穿透，`ask()` 及界面层都没有 try/except——网络一抖整个问答崩溃，走不到模型直答的兜底。
- **【模型回答】标记只能撤来源、不能验来源**：模型幻觉但忘写标记时，编造的答案会被贴上真实文件名。且 `docs` 非空时把 3 段的来源全部列上，不分辨模型实际用了哪几段。
- **同名文件撞库**：`source` 用 basename 作主键，不同路径的同名文件会在 documents 表和 Chroma 里互相删除、覆盖。
- **MinerU 子进程无超时、说明调用无重试**：解析卡死时网页上传永久转圈；一个图片/表格说明失败，整份文件入库失败。
- **入库先删后写，非事务**：`add` 失败时旧片段已被删除，文件在库里消失但指纹记录还在。改说明相关配置（模型、prompt）也不会让已有的 content_list 失效，旧说明静默沿用。
- **锁定文献会削弱跨文档对比**：刚聊完 HippoRAG2 再问「它和 GraphRAG 有什么区别」，`_pick_source` 继承 HippoRAG2，向量检索只在它内部召回，GraphRAG 那边的内容一段都拿不到，回答会变成单方面描述。目前没有对「对比」「区别」这类词做豁免。
- **结构定位只认单张表/图**：问「Table 1 和 Table 2 的区别」只取 Table 1。也不支持「第二个表」这种序数说法。
- **表号匹配依赖 caption**：如果某份 PDF 的表格 caption 里没有编号（或编号写在页脚），结构定位会失败并退回向量检索，不会报错。
- **`_pick_source` 的模糊匹配有硬门槛**：key 少于 6 个字符的文件（如 `A-RAG` 的 `arag`）不参与模糊匹配，只能靠精确或代词继承。打错字时救不回来。
- **还没有知识图谱和视频转写**。

---

## 十、可以继续做的事

- 删掉 `_needs_history` 关键词门，有历史就改写：prompt 本来就写了「完整就原样输出」，代价是第二轮起每轮多一次改写调用。
- 双路召回报底改写失真：原问题和改写后的问题都检索、去重合并后统一重排，改写带偏时原问题的召回仍在候选池里。
- 给降级链补「失败的失败」：`_web_search`、`rerank` 补捕获 `URLError`/`TimeoutError`，联网失败降级 `direct_chain`，重排失败按召回顺序取前 `rerank_k` 段；`ask()` 加总异常保护，保证任何环节出错都有回答返回。
- 来源标注改成「用哪段标哪段」：让 prompt 要求模型在答案末尾标注用到的资料编号，再映射回文件名。既解决「3 段来源全列」，也给【模型回答】标记加一道验证，幻觉答案不再轻易披上证据外衣。
- `source` 主键换成内容哈希或带相对路径，避免同名文件互相删除。
- MinerU 子进程加 `timeout`；describe 系列调用加重试，说明结果按块增量落盘，避免一张图失败整份文件重来。
- 入库改成「先写新片段、成功后再删旧片段」；把说明配置（模型、prompt 版本）纳入 content_list 指纹，配置变更后自动重新生成说明。
- 建知识图谱：正文块和图片说明互相连接，从文字也能找回原图。
- 命中周围正文时，按 content_list 的顺序把相邻图片一并取出。
- 换对话或视觉模型：改 `config_data.py` 里的 `chat_model_name`、`vision_model_name`。
- 引用定位到页码：metadata 里已有 `page_idx`，回答末尾目前只写文件名。
- 加检索评测：准备一组问题-标准答案，比较不同 `retrieve_k` / `rerank_score_min` 的命中率。
