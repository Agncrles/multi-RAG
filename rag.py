'''
问答编排。负责改写问题、检索、决定用哪个模型回答，以及在答案末尾附上文件名。

本地文献检索用用户原句 + 多路向量召回；仅在需要联网时用 _rewrite 把多轮追问改成独立搜索句。
use_rag 为假时（界面上关掉了「文献查询」）不查本地文献，仍可联网；联网没有结果再由模型直接回答。
再用 VectorStores 取出最多 3 段 Document。
一段都没有时，先用router_chain判断是否需要网络调用，输出是_web_search 调用千帆；输出否则走 direct_prompt。
有片段时，_image_paths 从 metadata 里收集仍然存在的 img_path。
有图片就走 _ask_with_images，把文字片段和图片一起交给 vision_model；
没有图片就走原来的对话模型。两条路都认「【模型回答】」：模型自己写了这个标记就不附来源，
否则在答案末尾加上「参考资料：文件名」。

这里不生成说明，也不写入向量库。图片和周围正文的关系已经在 modalities 的说明里。
命中周围正文但没有命中图片块时，看不到 img_path，因此不会把原图送给视觉模型。
'''
import base64
import json
import mimetypes
import os
import time
import urllib.error
import urllib.request
import re

from rapidfuzz import fuzz
from langchain_core.messages import HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_core.documents import Document
from knowledge import connect_db
from parsers import content_list_path, embed_text, load_content_list

from multi_turn_retrieval import (
    build_queries,
    extract_figure_table_refs,
    focus_from_history,
    resolve_source_filter,
    rrf,
    update_focus,
    widen_retry_query,
)

import config_data as config
import vector_stores as vs
_MODEL_MARK = "【模型回答】"


def _own_answer(answer):#如果答案以【模型回答】开头，则返回答案，否则返回None   
    text = answer.lstrip()
    if not text.startswith(_MODEL_MARK):
        return None
    return text[len(_MODEL_MARK):].lstrip(" ：:\n")


def _image_paths(docs):#docs为命中片段的列表，由rerank函数返回，类型是list[Document]
    """取出命中片段里真实存在的图片路径，按出现顺序去重。"""
    paths = []
    for doc in docs:    #metadata里有img_path字段，类型是str，表示图片路径
        path = (doc.metadata or {}).get("img_path") or ""
        if path and os.path.isfile(path) and path not in paths:
            paths.append(path)
    return paths


def _message_text(message):
    content = message.content
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(item.get("text") or "")
        return "".join(parts).strip()
    return str(content).strip()


def _format_docs(docs):
    """把检索到的 Document 格式化成参考资料；带上解析时的页码与块类型供模型定位。"""
    parts = []
    for doc in docs:
        meta = doc.metadata or {}
        source = meta.get("source") or "未知来源"
        header = f"来源：{source}"
        page_idx = meta.get("page_idx")
        if page_idx is not None and page_idx != "":
            try:
                header += f"，第 {int(page_idx) + 1} 页"
            except (TypeError, ValueError):
                pass
        block_type = meta.get("block_type") or ""
        if block_type and block_type != "text":
            type_label = {"table": "表格", "image": "图片", "figure": "图"}.get(
                block_type, block_type
            )
            header += f"，{type_label}块"
        parts.append(f"{header}\n{doc.page_content}")
    return "\n\n".join(parts)

def _compact(text):#通用字符串去空格
    return "".join((text or "").split()) 


def _previous_user_text(history):
    for message in reversed(history):
        if message.get("role") == "user":
            return message.get("content") or ""
    return ""


def _format_history(history,max_messages=6):
    lines=[]
    for message in history[-max_messages:]:
        speaker="用户" if message["role"]=="user" else "助手"
        lines.append(f"{speaker}：{message['content']}")
    return "\n".join(lines)

def _history_sources(history):#从历史对话里提取参考文献
    sources=[]
    for message in reversed(history):
        if message["role"]!="assistant":
            continue
        content=message.get("content") or ""
        source=re.search(r"参考资料：(.*)",content)
        if not source:
            continue
        for name in source.group(1).split("、"):
            name=name.strip()
            if name and name not in sources:
                sources.append(name)
    return sources

def _source_key(filename):
    """把文件名压成便于在问题里比对的紧凑形式。

    HippoRAG2_2502.14802.pdf -> hipporag2
    GraphRAG-R1_2507.23581.pdf -> graphragr1
    """
    stem = os.path.splitext(filename)[0]           # 去掉任意扩展名，不依赖 re.split 的结果个数
    stem = re.sub(r"_\d{4}\.\d{4,5}$", "", stem)   # 只剥末尾的 arXiv 号，不误伤中间的
    return re.sub(r"[\s_\-.]+", "", stem.lower())  # 统一小写并去掉分隔符

# 模糊匹配的三个门槛。短 key 不做模糊，否则 arag(4) 会被 "rag" 凑出高分。
FUZZY_MIN_KEY = 6
FUZZY_CUTOFF = 0.85
FUZZY_MARGIN = 0.10


def _norm_text(text):
    """和 _source_key 同一口径：去空白、分隔符，转小写。

    空白必须去掉，否则「GraphRAG R1」的 "graphragr1" 匹配不上。
    """
    return re.sub(r"[\s_\-.]+", "", (text or "").lower())


def _pick_source(question, history,pool=None):
    '''为本轮RAG选择文献范围'''
    candidates=pool if pool is not None else _all_sources()
    return resolve_source_filter(question,history,candidates)


def _all_sources():#从数据库中获取所有文件名
    """库里已入库的全部文件名，供「问题直接点名文献」时当候选池。"""
    conn = connect_db()
    try:
        rows = conn.execute("SELECT source FROM documents").fetchall()
    finally:
        conn.close()
    return [row["source"] for row in rows]

_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

def _figure_refs(question):
    """按出现顺序抽出全部 (kind, number)；支持阿拉伯数字与中文数字（图二、表五）。"""
    return extract_figure_table_refs(question)


def _figure_ref(question):
    """从问题里抽出第一个 (kind, number)。没提表号图号返回 None。"""
    refs = _figure_refs(question)
    return refs[0] if refs else None


def _find_ref_block(source, kind, number):
    """在 source 的 content_list.json 里按表号或图号定位块，找不到返回 None。

    只比 caption，不比 text。text 是describe 生成的说明，措辞随文档而变，
    拿它匹配表号会在别的文档上漏掉或抓错块。
    """
    file_path = os.path.join(_DATA_DIR, source)
    if not os.path.isfile(content_list_path(file_path)):
        return None

    if kind == "table":
        pattern = re.compile(rf"^\s*table\s+{number}(?!\d)", re.IGNORECASE)
        caption_key = "table_caption"
    else:
        pattern = re.compile(rf"^\s*fig(?:ure)?\.?\s*{number}(?!\d)", re.IGNORECASE)
        caption_key = "image_caption"

    for block in load_content_list(file_path):
        if block.get("type") != kind:       # 必须按类型过滤，否则正文里提到 Table 1 也会被抓
            continue
        for caption in block.get(caption_key) or []:
            if pattern.search(caption):
                return block
    return None


def _block_to_doc(block, source):
    """把 content_list 里的一个块包成 Document，metadata 键名和向量库里的保持一致。"""
    return Document(
        page_content=embed_text(block),
        metadata={
            "source": source,
            "block_type": block.get("type"),
            "page_idx": block.get("page_idx"),
            "img_path": block.get("img_path") or "",
        },
    )

def _search_query(text):
    # 千帆按「一个汉字算两个字符」截断，超长只取前面一段
    units = 0
    kept = []
    for char in text.strip():
        units += 2 if ord(char) > 127 else 1
        if units > 72:
            break
        kept.append(char)
    return "".join(kept)


def _readable_title(title):
    """百度天气页的标题经常是「武汉天气预报,武汉7天天气预报,...」这种搜索词。

    三个以上逗号短句就只留第一句，避免模型把整串词抄进答案。
    """
    parts = [part.strip() for part in re.split(r"[,，]", title or "") if part.strip()]
    if len(parts) >= 3:
        return parts[0]
    return title or "无标题"


def _web_search(query):
    if not config.qianfan_api_key:
        return ""
    short_query = _search_query(query)
    if not short_query:
        return ""
    payload = {
        "messages": [{"role": "user", "content": short_query}],
        "search_source": "baidu_search_v2",
        "edition": "standard",
        "resource_type_filter": [{"type": "web", "top_k": 5}],
    }
    request = urllib.request.Request(
        config.qianfan_search_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + config.qianfan_api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"千帆搜索失败：HTTP {exc.code} {detail}") from exc
    parts = []
    for item in data.get("references") or []:
        if item.get("type") not in (None, "web"):
            continue
        title = _readable_title(item.get("title") or "")
        snippet = (item.get("snippet") or "").strip()
        url = item.get("url") or ""
        if not snippet:
            continue
        parts.append(f"标题：{title}\n摘要：{snippet}\n链接：{url}")
    return "\n\n".join(parts)

class RagService(object):           # 定义RAG服务
    def __init__(self):
        self.vector_service = vs.VectorStores(config.embedding_function)
        self.prompt_template = PromptTemplate.from_template(config.prompt_template)
        self.direct_template = PromptTemplate.from_template(config.direct_prompt)
        self.route_template=PromptTemplate.from_template(config.route_prompt)
        self.chat_model = config.chat_model
        self.chain = self.prompt_template | self.chat_model | StrOutputParser()
        self.direct_chain = self.direct_template | self.chat_model | StrOutputParser()
        self.rewrite_template = PromptTemplate.from_template(config.rewrite_prompt)
        self.rewrite_chain = self.rewrite_template | self.chat_model | StrOutputParser()
        self.web_template = PromptTemplate.from_template(config.web_prompt)
        self.web_chain = self.web_template | self.chat_model | StrOutputParser()
        self.route_chain=self.route_template|self.chat_model|StrOutputParser()  # 判断联不联网，和问答用同一个云端模型
        
    def _rewrite(self, question, history):
        """联网专用：有对话历史就允许 LLM 改写问句（prompt 约定完整问句可原样返回）。"""
        if not history:
            return question
        rewritten = self.rewrite_chain.invoke({
            "history": _format_history(history),
            "question": question,
        }).strip()#调用改写链，返回模型改写后的问题
        if not rewritten:#兜底，如果模型改写后问题为空就返回原问题
            return question
        # 模型有时会把上一句原样交回来，当前问题里的词一个都没留下
        previous = _compact(_previous_user_text(history))
        rewritten_n = _compact(rewritten)
        if previous and previous in rewritten_n and _compact(question) not in rewritten_n:
            #这三个条件是：1.有上一句 2.上一句在改写后的问题中 3.当前问题不在改写后的问题中
            #为了防止模型直接复述上一个问题，第三个条件是防止误判，如果当前问题不在改写后的问题中，则返回原问题
            return question
        return rewritten

    def _multi_path_retrieve(self, question, history, source_filter):
        """
        多轮向量检索主流程：更新焦点 → 多路 similarity_search → RRF → 重排；
        限定文献无结果时自动放宽到全库；重排最高分过低则用加宽 query 再检索一次。
        返回：(最终文档列表, RRF 候选数, 最高重排分, 是否做过低分重试, 实际用的 source_filter)
        """
        pool = _all_sources()  # 文献名列表，供焦点/点名逻辑使用
        focus = update_focus(question, focus_from_history(history), pool)
        queries = build_queries(question, focus, history)  # 通常 2~4 条 query
        # 每条 query 各召回 retrieve_k 段，再 RRF 融合
        lists = []
        for q in queries:
            lists.append(
                self.vector_service.similarity_search(
                    q, config.retrieve_k, source_filter
                )
            )
        candidates = rrf(lists, top=config.rrf_top, k=config.rrf_k)
        # 限定某篇 PDF 却招不到块时，去掉 source 限制再搜一遍
        if source_filter and not candidates:
            lists = []
            for q in queries:
                lists.append(
                    self.vector_service.similarity_search(q, config.retrieve_k, "")
                )
            candidates = rrf(lists, top=config.rrf_top, k=config.rrf_k)
            source_filter = ""
        # 用「当前原句 question」对融合候选做交叉编码器重排（不用改写句）
        scored = self.vector_service.rerank_scored(
            question, candidates, config.rerank_k, apply_min=True
        )
        max_score = scored[0][1] if scored else 0.0  # 用于判断是否触发 B4 低分重试
        retried = False
        # 限定文献时能召回到块但与本问无关（如换话题后仍锁在咖啡.txt）→ 放宽到全库
        if source_filter and (
            not scored or max_score < config.rerank_score_min
        ):
            lists = []
            for q in queries:
                lists.append(
                    self.vector_service.similarity_search(
                        q, config.retrieve_k, ""
                    )
                )
            candidates = rrf(lists, top=config.rrf_top, k=config.rrf_k)
            scored = self.vector_service.rerank_scored(
                question, candidates, config.rerank_k, apply_min=True
            )
            max_score = scored[0][1] if scored else 0.0
            source_filter = ""
            retried = True
        # B4：置信度低时用更长上下文 query 再召回，仅当新结果最高分更好才替换
        if max_score < config.retrieve_low_score_retry:
            wider = widen_retry_query(history, question)
            if wider.strip():
                retry_lists = [
                    self.vector_service.similarity_search(
                        wider, config.retrieve_k, source_filter
                    )
                ]
                if source_filter and not retry_lists[0]:
                    retry_lists = [
                        self.vector_service.similarity_search(
                            wider, config.retrieve_k, ""
                        )
                    ]
                retry_candidates = rrf(
                    retry_lists, top=config.rrf_top, k=config.rrf_k
                )
                retry_scored = self.vector_service.rerank_scored(
                    question, retry_candidates, config.rerank_k, apply_min=True
                )
                if retry_scored and retry_scored[0][1] > max_score:
                    scored = retry_scored  # 仅当加宽检索确实更好才替换
                    max_score = scored[0][1]
                    retried = True
        docs = [doc for doc, _ in scored]  # 去掉分数，交给生成链
        return docs, len(candidates), max_score, retried, source_filter

    def _need_web(self,question,history_text):
        """本地没有片段时，问一次模型要不要联网，只认输出开头的「是」。

        返回 (要不要搜, 模型原文)。否、空、一整段解释、调用失败，都当不联网：
        判成「否」只是少查一次网页；判成「是」才会把无关网页塞进回答。
        模型原文留给进度日志，方便看它为什么这么判。
        """
        try:
            raw=self.route_chain.invoke({
                "history":history_text or "无",
                "question":question
            }).strip()
        except Exception as exc:
            # 接口不通或超时。不联网，避免整轮问答因此失败。
            return False,f"路由模型调用失败：{exc}"
        # 「是。」「是，需要联网」都算要搜，所以只看第一个字。
        head=raw.lstrip()[:1]
        return head=="是",raw

    def _ask_with_images(self, question, docs, history_text, image_paths):
        """把文字片段和图片一起交给视觉模型。"""
        prompt = config.vision_prompt.format(
            history=history_text,
            context=_format_docs(docs),
            question=question,
        )
        content = [{"type": "text", "text": prompt}]
        for path in image_paths:
            mime = mimetypes.guess_type(path)[0] or "image/png"
            with open(path, "rb") as image_file:
                encoded = base64.b64encode(image_file.read()).decode("ascii")
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{encoded}"},
            })
        answer = config.vision_model.invoke([HumanMessage(content=content)])
        return _message_text(answer)

    def ask(self, question, history=None, on_progress=None, use_rag=True):
        # use_rag 原样传下去。默认 True，旧的调用方式仍然先检索。
        answer, _state = self.ask_tracked(
            question, history, on_progress=on_progress, use_rag=use_rag
        )
        return answer

    def ask_tracked(self, question, history=None, on_progress=None, use_rag=True):
        """包一层异常处理，让失败也能上报成一份完整状态。

        真正的流程在 _ask_tracked_impl 里。这里只用 box 把里面的 fail()
        取出来，异常时先把「失败状态」推给界面，再把异常原样抛出——
        界面靠这份状态停掉秒表和转圈的齿轮，调用方靠异常决定怎么提示。
        """
        box = {}
        try:
            return self._ask_tracked_impl(
                question, history, on_progress, box, use_rag=use_rag
            )
        except Exception as exc:
            fail = box.get("fail")
            if fail is not None:
                fail(exc)
            raise

    def _ask_tracked_impl(self, question, history=None, on_progress=None, box=None, use_rag=True):
        """分步执行问答，并通过 on_progress 上报界面用的进度状态。

        use_rag 对应界面上的「文献查询」开关。关掉后不查本地文献：
        不锁定文献、不按表号图号定位、不向量检索、不重排。联网查询仍然保留。
        """
        history = history or []
        # 关开关时这里是 False。后面用它跳过本地文献，不跳过联网。
        use_rag = bool(use_rag)
        started = time.perf_counter()
        started_ms = int(time.time() * 1000)
        logs = []
        # 记住最近一次上报的百分比，失败时沿用它，不硬写成 100%
        progress = {"pct": 8}

        def elapsed():
            return time.perf_counter() - started

        def emit(macro_step, progress_pct, **extra):
            progress["pct"] = progress_pct
            progress["step"] = macro_step
            state = {
                "macro_step": macro_step,#当前步骤编号
                "progress_pct": progress_pct,#当前进度百分比
                "started_ms": started_ms,#问题开始时间
                "logs": logs,#到目前为止的步骤日志列表
                "done": False,#是否完成
                **extra,#额外状态信息
            }
            if on_progress:
                on_progress(state)
            return state

        def fail(exc):
            """把异常变成一份终点状态：停表、标记失败、保留已走过的步骤。

            界面的秒表原本只在收到 done 时停。失败时没人上报状态，
            前端就继续按秒累加，于是 0.1 秒的 401 会显示成「已用时 110 秒」。
            """
            # 常见异常给一句人话，原始报错交给下面的错误卡片，不在这里重复贴
            brief = {
                "AuthenticationError": "密钥被拒绝，检索无法开始。",
                "RateLimitError": "请求太频繁，稍后重试。",
                "APIConnectionError": "连不上接口，检查网络。",
                "APITimeoutError": "上游响应超时。",
            }.get(type(exc).__name__, "这一步没有走完。")
            # 还在「进行中」的那一行改成失败，避免留下一个永远转圈的齿轮
            for entry in logs:
                if entry.get("status") == "active":
                    entry["status"] = "failed"
                    entry.pop("elapsed_sec", None)
            logs.append(
                {
                    "title": "本轮中断",
                    "detail": brief,
                    "status": "failed",
                    "elapsed_sec": elapsed(),
                }
            )
            state = {
                "macro_step": progress.get("step", 1),
                "progress_pct": progress.get("pct", 8),
                "started_ms": started_ms,
                "logs": logs,
                "done": False,
                "failed": True,
                "total_sec": elapsed(),
            }
            if on_progress:
                on_progress(state)

        # 交给 ask_tracked 的包装层：异常时它负责调用 fail
        if box is not None:
            box["fail"] = fail

        def mark_done(title):
            if not logs:
                return
            if logs[-1].get("title") == title:
                logs[-1]["status"] = "done"
                logs[-1]["elapsed_sec"] = elapsed()

        logs.append(
            {
                "title": "正在接收问题...",
                "detail": "准备连接并处理当前问题。",
                "status": "done",
                "elapsed_sec": elapsed(),
            }
        )
        emit(1, 8)

        # 本地向量检索始终用用户原句；不在检索前调用 _rewrite（多路 query 已承担指代/省略）
        search_question = question  # 仅在联网分支内按需 _rewrite 后覆盖

        history_text = _format_history(history) or "无"
        missing = []

        if not use_rag:
            # 用户关掉了输入框上方的「文献查询」。
            # 只跳过本地：不锁定文献、不按表号图号定位、不向量检索、不重排。
            # docs 留空，后面会先判断要不要联网：要查才走千帆，不查就直接回答。
            docs = []
            logs.append(
                {
                    "title": "文献查询已关闭",
                    "detail": "不查本地文献。要不要联网，下面会先判断。",
                    "status": "done",
                    "elapsed_sec": elapsed(),
                }
            )
            emit(2, 45)
        else:
            logs.append(
                {
                    "title": "正在检索向量索引...",
                    "detail": "在知识库中召回候选片段。",
                    "status": "active",
                }
            )
            emit(1, 18)

            # 先看能不能按表号或图号直接定位。命中就跳过检索和重排，
            # 因为重排器看不懂「table1」这种只有身份没有内容的词，会把正确的表刷掉。
            # 候选池用全库文件名，这样新对话第一句直接点名文献也能锁定；
            # 传 history 是为了「这篇/它」这类代词能继承上一轮引用过的文件。
            source_filter = _pick_source(question, history, pool=_all_sources())
            refs = []
            if source_filter:#锁定不到文献就不抽编号，不知道是哪篇时表号没意义
                # 表/图定位只解析用户本轮原句，不依赖检索前改写
                refs = _figure_refs(question)
            # 问题里点了多张图或表时，能定位到的都留下，不再只取第一张。
            found = []
            missing = []
            for kind, number in refs:
                block = _find_ref_block(source_filter, kind, number)
                if block:
                    found.append((kind, number, block))
                else:
                    missing.append((kind, number))

            if found:#结构定位命中：这些块直接用，不查向量库也不重排
                docs = [_block_to_doc(block, source_filter) for _, _, block in found]
                candidates = docs#赋给 candidates，让下游的 if candidates 和 len(candidates) 照常工作
                retrieve_sec = rerank_sec = 0.0#这两步都没发生，耗时记 0
                image_count = len(_image_paths(docs))
                rerank_badge = "结构定位"#和另一条路的「重排已执行」区分开，一眼看出走的哪条
                labels = []
                for kind, number, block in found:
                    kind_label = "表" if kind == "table" else "图"
                    page_label = int(block.get("page_idx") or 0) + 1
                    labels.append(f"{kind_label} {number}（第 {page_label} 页）")
                missing_label = ""
                if missing:
                    missing_names = [
                        f"{'表' if kind == 'table' else '图'} {number}"
                        for kind, number in missing
                    ]
                    missing_label = "未找到" + "、".join(missing_names) + "。"
                retrieve_detail = (
                    f"按{'、'.join(labels)} 直接定位到 {source_filter}"
                    f"{f'，关联图片 {image_count} 张' if image_count else ''}，跳过向量检索。"
                    f"{missing_label}"
                )
            else:
                # 非联网、非表图专支：走多路检索 + RRF + 重排（取代单次 similarity_search + rerank）
                retrieve_start = time.perf_counter()
                docs, candidate_count, max_score, retried, source_filter = (
                    self._multi_path_retrieve(question, history, source_filter)
                )
                retrieve_sec = time.perf_counter() - retrieve_start
                rerank_sec = 0.0  # 重排耗时已合在 _multi_path_retrieve 内，此处不再单独计时

                image_count = len(_image_paths(docs))
                rerank_badge = "多路RRF+重排" if candidate_count else ""
                scope = f"（限定 {source_filter}）" if source_filter else ""
                retry_note = "，低分已加宽重试" if retried else ""
                retrieve_detail = (
                    f"多路融合候选 {candidate_count} 段{scope}，保留 {len(docs)} 段"
                    f"（重排最高 {max_score:.2f}{retry_note}）"
                    f"{f'，关联图片 {image_count} 张' if image_count else ''}"
                    f"；检索 {retrieve_sec:.2f} 秒。"
                )
            logs[-1].update(
                {
                    "detail": retrieve_detail,
                    "badge": rerank_badge,
                    "status": "done",
                    "elapsed_sec": elapsed(),
                }
            )
            emit(2, 45)

        gen_title = "正在依据检索证据生成回答..."
        gen_detail = "结合召回的文本与图片证据生成答复。"
        if not use_rag:
            gen_title = "正在生成回答..."
            gen_detail = "文献查询已关闭，不查本地文献。"
        elif not docs:
            gen_title = "正在生成回答..."
            gen_detail = "本地未命中资料，判断是否需要联网查询。"
        logs.append(
            {
                "title": gen_title,
                "detail": gen_detail,
                "status": "active",
            }
        )
        emit(2, 55)

        if not docs:
            # 本地一条片段都没有（开关关掉了，或者开了但没召回）。
            # 以前这里直接调 _web_search，闲聊也会去搜网页。
            # 问「你叫什么」时网页返回词典释义和同名歌曲，回答就被带偏，
            # 所以先让模型判断要不要联网，再由代码决定走哪条路。
            route_start = time.perf_counter()   # 这里要调用，取到的是起点时刻，下面再相减得到判断耗时
            need_web, route_raw = self._need_web(question, history_text)
            route_sec = time.perf_counter() - route_start

            # 判断结果两支都要记日志，否则进度条上只有一支能看到「判断过」。
            if need_web:
                route_detail = f"路由模型判断需要联网查询（{route_sec:.2f} 秒）。"
            else:
                # 把模型原始输出截一段放进日志，方便看出它为什么判不联网。
                shown = route_raw.replace("\n", " ")
                if len(shown) > 80:
                    shown = shown[:80] + "..."
                route_detail = (
                    f"路由模型判断不需要联网，直接回答（{route_sec:.2f} 秒）。"
                    f"原始输出：{shown}"
                )
            logs.insert(
                -1,
                {
                    "title": "正在判断是否需要联网查询...",
                    "detail": route_detail,
                    "status": "done",
                    "elapsed_sec": elapsed(),
                },
            )

            if need_web:
                # 联网检索无法做多路向量 query，仍用 LLM 把多轮省略/指代改写成独立搜索句
                rewrite_start = time.perf_counter()
                search_question = self._rewrite(question, history)
                rewrite_sec = time.perf_counter() - rewrite_start
                if search_question.strip() != question.strip():
                    logs.insert(
                        -1,
                        {
                            "title": "正在理解多轮追问（联网）...",
                            "detail": f"已改写联网检索问句（{rewrite_sec:.2f} 秒）。",
                            "status": "done",
                            "elapsed_sec": elapsed(),
                        },
                    )
                web_start = time.perf_counter()
                web = _web_search(search_question)
                web_sec = time.perf_counter() - web_start
                if web:
                    logs.insert(
                        -1,
                        {
                            "title": "正在联网检索补充资料...",
                            "detail": f"千帆网页摘要已返回（{web_sec:.2f} 秒）。",
                            "status": "done",
                            "elapsed_sec": elapsed(),
                        },
                    )
                    answer = self.web_chain.invoke({
                        "history": history_text,
                        "web": web,
                        "question": question,
                    })
                else:
                    # 模型说要查，但千帆没返回摘要，退回直接回答。
                    # 有 key 才记这条日志：没配 key 时本来就不会联网，不算异常。
                    if config.qianfan_api_key:
                        logs.insert(
                            -1,
                            {
                                "title": "联网检索无结果",
                                "detail": "改由模型在通用知识范围内直接回答。",
                                "status": "done",
                                "elapsed_sec": elapsed(),
                            },
                        )
                    answer = self.direct_chain.invoke({
                        "question": question,
                        "history": history_text,
                    })
            else:
                # 模型判断不需要联网：打招呼、问它是谁、翻译、解释概念这类。
                # 只用原问题和历史回答，不把网页内容混进来。
                answer = self.direct_chain.invoke({
                    "question": question,
                    "history": history_text,
                })
        else:
            image_paths = _image_paths(docs)
            ask_question = question
            if missing:
                missed = "、".join(
                    f"{'表' if kind == 'table' else '图'} {number}"
                    for kind, number in missing
                )
                ask_question = (
                    question
                    + f"\n只根据已经定位到的图表回答。没有定位到的{missed}不要描述。"
                )
            if image_paths:#如果有图片则调用视觉模型
                gen_detail = f"向视觉模型提交 {len(image_paths)} 张图片与文本片段。"
                logs[-1]["detail"] = gen_detail
                emit(2, 60)
                answer = self._ask_with_images(
                    ask_question, docs, history_text, image_paths
                )
            else:#如果没有图片则调用普通模型
                answer = self.chain.invoke(
                    {
                        "context": _format_docs(docs),
                        "question": ask_question,
                        "history": history_text,
                    }
                )

        mark_done(gen_title)
        emit(3, 88)

        logs.append(
            {
                "title": "正在整理参考资料...",
                "detail": "核对回答末尾的资料来源标注。",
                "status": "active",
            }
        )
        emit(3, 92)

        own_answer = _own_answer(answer)
        if own_answer is not None:
            final = own_answer
            cite_detail = "模型已标明为通用知识回答，不附加参考资料。"
        else:
            sources = []
            for doc in docs:
                source = doc.metadata.get("source", "未知来源")
                if source not in sources:
                    sources.append(source)
            if not sources:
                final = answer
                # 关掉文献查询时 docs 是空的，这里不会写「参考资料：文件名」。
                # 避免下一轮重新打开开关后，把没查过的文件名当成锁定依据。
                cite_detail = (
                    "未查本地文献，不附加参考资料。"
                    if not use_rag
                    else "本轮未命中本地资料，无需附加文件来源。"
                )
            else:
                final = answer.rstrip() + "\n参考资料：" + "、".join(sources)
                cite_detail = f"已附上 {len(sources)} 个文件来源。"

        logs[-1].update(
            {
                "detail": cite_detail,
                "status": "done",
                "elapsed_sec": elapsed(),
            }
        )
        final_state = emit(3, 100, done=True, total_sec=elapsed())
        final_state["answer"] = final
        return final, final_state
