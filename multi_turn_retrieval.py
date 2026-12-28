from __future__ import annotations
import os,re
from typing import Any
from langchain_core.documents import Document
from rapidfuzz import fuzz

_SWITCH_PHRASES=("换个话题","另一个文件","算了","从头问","换一篇","别的论文")

# 泛化概念问法：换话题后常见，不应继续限定在上一轮参考资料对应的文献
_GENERAL_TOPIC = re.compile(
    r"(什么是|什么叫|何为|是什么|是什么意思|是啥|定义|使用场景|应用场景|"
    r"介绍一下|如何理解|讲讲|说说)",
    re.I,
)
# 明显在接着上一轮文献追问（才继承焦点文献）
_ANAPHORA = re.compile(
    r"(这篇|此文|该文|文中|该文献|这份|上文|刚才|这篇论文|上一条|"
    r"^那[^什]|^这(个|篇|张|里)|它[^们]|上面|同上)",
)

FUZZY_MIN_KEY=6
FUZZY_CUTOFF=0.85
FUZZY_MARGIN=0.10

# 表/图编号：阿拉伯数字或中文数字（图二、表十、图十五 等）
_REF_NUM = r"(?:[0-9]{1,2}|[一二两三四五六七八九十]{1,3})"
_TABLE_REF = re.compile(rf"(?:table|表格|表)\s*({_REF_NUM})", re.IGNORECASE)
_FIGURE_REF = re.compile(
    rf"(?:figure|fig\.?|图)\s*\.?\s*({_REF_NUM})", re.IGNORECASE
)

_CN_DIGITS: dict[str, int] = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


def parse_ref_number(raw: str) -> int | None:
    """把「2」「二」「十五」「二十一」等转为 1–99 的图/表序号；无法解析返回 None。"""
    token = (raw or "").strip()
    if not token:
        return None
    if token.isdigit():
        n = int(token)
        return n if 1 <= n <= 99 else None
    if token == "十":
        return 10
    if token.startswith("十") and len(token) == 2 and token[1] in _CN_DIGITS:
        return 10 + _CN_DIGITS[token[1]]
    if "十" in token:
        left, right = token.split("十", 1)
        tens = _CN_DIGITS.get(left) if left else 1
        if tens is None:
            return None
        ones = _CN_DIGITS.get(right, 0) if right else 0
        if right and right not in _CN_DIGITS:
            return None
        n = tens * 10 + ones
        return n if 1 <= n <= 99 else None
    if len(token) == 1 and token in _CN_DIGITS:
        n = _CN_DIGITS[token]
        return n if 1 <= n <= 99 else None
    return None


def extract_figure_table_refs(question: str) -> list[tuple[str, int]]:
    """按出现顺序抽出 (kind, number)。kind 为 table 或 image（与 content_list 一致）。"""
    text = question or ""
    hits: list[tuple[int, str, int]] = []
    for match in _TABLE_REF.finditer(text):
        num = parse_ref_number(match.group(1))
        if num is not None:
            hits.append((match.start(), "table", num))
    for match in _FIGURE_REF.finditer(text):
        num = parse_ref_number(match.group(1))
        if num is not None:
            hits.append((match.start(), "image", num))
    hits.sort(key=lambda x: x[0])
    refs: list[tuple[str, int]] = []
    seen: set[tuple[str, int]] = set()
    for _, kind, number in hits:
        key = (kind, number)
        if key not in seen:
            seen.add(key)
            refs.append(key)
    return refs

#提取文档名称中的关键词
def source_key(filename:str)->str:
    stem = os.path.splitext(filename)[0]
    stem = re.sub(r"_\d{4}\.\d{4,5}$", "", stem)
    return re.sub(r"[\s_\-.]+", "", stem.lower())

#将文本中的空格、下划线、连字符和句点替换为空字符串
def norm_text(text:str)->str:
    return re.sub(r"[\s_\-.]+", "", (text or "").lower())

#提取历史ai message里面的参考文献
def history_sources(history:list[dict[str,Any]])->list[str]:
    sources:list[str]=[]
    for message in reversed(history):
        #逆序排列文献列表并取出ai message中的参考资料
        if message.get("role")!="assistant":
            continue
        content=message.get("content") or ""
        m=re.search(r"参考资料：(.*)", content)
        if not m:#如果m为空开始下一个循环
            continue
        for name in m.group(1).split("、"):
            name=name.strip()
            if name and name not in sources:#如果name不为空且不在sources列表中，则将name添加到sources列表中
                sources.append(name)
    return sources

#判断用户提问的问题是否包含表格或图号
def figure_ref(question: str) -> bool:
    return bool(extract_figure_table_refs(question))

#根据用户提问的问题，提取出可能的文档名称
def match_named_docs(question: str, doc_names: list[str]) -> list[str]:
    q = norm_text(question)
    exact: list[tuple[int, str]] = []
    for name in doc_names:
        key = source_key(name)
        if len(key) >= 2 and key in q:
            exact.append((len(key), name))
    if exact:
        exact.sort(key=lambda x: x[0], reverse=True)
        seen: set[str] = set()
        out: list[str] = []
        for _, name in exact:
            if name not in seen:
                seen.add(name)
                out.append(name)
        return out
    scored: list[tuple[float, str]] = []
    for name in doc_names:
        key = source_key(name)
        if len(key) < FUZZY_MIN_KEY:
            continue
        align = fuzz.partial_ratio_alignment(key, q)
        if align is None:
            continue
        window = align.dest_end - align.dest_start
        if window < len(key) - 1:
            continue
        scored.append((align.score / 100, name))
    scored.sort(reverse=True)
    if not scored:
        return []
    top_score, top_name = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if top_score >= FUZZY_CUTOFF and top_score - second >= FUZZY_MARGIN:
        return [top_name]
    return []


def should_inherit_focus(question: str, doc_names: list[str] | None = None) -> bool:
    """上一轮助理引用了某文献时，是否仍把本轮检索限定在该文献。

    默认不继承：避免咖啡文档答完后问「什么是 RAG」仍只搜 coffee.txt。
    仅在省略指代、短追问、表图追问等明显接续同一文献时继承。
    """
    q = (question or "").strip()
    if not q:
        return False
    pool = doc_names or []
    if _GENERAL_TOPIC.search(q):
        return False
    if re.match(r"^关于", q) and not match_named_docs(q, pool):
        return False
    if figure_ref(q) or _ANAPHORA.search(q):
        return True
    if (
        len(q) <= 16
        and q.endswith(("呢", "吗"))
        and "什么" not in q
        and not _GENERAL_TOPIC.search(q)
    ):
        return True
    return False


#根据历史记录，提取出最近一次的文档名称、主题和回合数
def focus_from_history(history: list[dict[str, Any]]) -> dict[str, Any] | None:
    recent = history_sources(history)
    if not recent:
        return None
    return {"doc": recent[0], "topic": "", "since_turn": len(history)}

#根据用户提问的问题，更新聚焦点
def update_focus(
    question: str,
    focus: dict[str, Any] | None,
    doc_names: list[str],
) -> dict[str, Any] | None:
    #如果用户的提问命中切换换话题的词汇库，就清空聚焦点
    if any(p in (question or "") for p in _SWITCH_PHRASES):
        return None
    #如果用户的提问命中文档名称，就更新聚焦点
    named = match_named_docs(question, doc_names)
    if named:
        cur = (focus or {}).get("doc")
        if not cur or named[0] != cur:
            return {"doc": named[0], "topic": "", "since_turn": -1}
    if focus and should_inherit_focus(question, doc_names):
        return focus
    return None

def resolve_source_filter(
    question:str,
    history:list[dict[str,Any]],
    pool:list[str]
)->str:
    '''
    决定向量检索的过滤：多点名在全库内检索，单点名在单个文献，
    问表、图且有历史引用，返回最近一篇；仅当本轮像接续同一文献时才继承焦点；
    都不符合返回空，搜索全库。
    '''
    named=match_named_docs(question,pool)
    if len(named)>=2:
        return ""
    if len(named)==1:
        return named[0]
    
    recent=history_sources(history)
    if figure_ref(question) and recent:
        return recent[0]
    
    focus=update_focus(question,focus_from_history(history),pool)
    if focus and focus.get("doc"):
        return focus["doc"]
    
    return ""

#获取用户最近的提问
def last_user_question(history: list[dict[str, Any]]) -> str:
    for message in reversed(history):
        if message.get("role") == "user":
            return (message.get("content") or "").strip()
    return ""

# 取最近的 n 条用户历史消息，顺序是从旧到新
def last_n_user(history: list[dict[str, Any]], n: int) -> list[str]:
    texts: list[str] = []
    for message in reversed(history):
        if message.get("role") != "user":
            continue
        text = (message.get("content") or "").strip()
        if text:
            texts.append(text)
        if len(texts) >= n:
            break
    texts.reverse()
    return texts

def build_queries(
    question:str,
    focus:dict[str,Any]|None,
    history:list[dict[str,Any]],
)->list[str]:
    '''
    构建多路检索，当前问句，文献焦点+当前问句,
    上一问用户问句、最近n条用户问句。
    四路检索
    '''
    #第一路，本轮问句
    qs=[question.strip()]
    seen={qs[0]}#记录已经添加过的问句，方便去重

    if focus and focus.get("doc"):#第二路，文献焦点+当前问句
        anchor=f"{focus['doc']}{question}".strip()
        if anchor not in seen:
            qs.append(anchor)
            seen.add(anchor)

    prev=last_user_question(history)
    if prev and prev not in seen:#第三路，上一问用户问句
        qs.append(prev)
        seen.add(prev)
    
    if len(history)>=4:
        joined = " ".join(last_n_user(history, 3))  # 第四路：近 3 轮用户话拼接
        if joined and joined not in seen:
            qs.append(joined)
            seen.add(joined)
    
    return qs

def doc_fusion_key(doc:Document)->tuple[str,str]:
    '''
    RRF去重键：(source文件名，正文前64字)，同一块在多路榜单只记一次
    '''
    meta=doc.metadata or {}
    return meta.get("source") or "",(doc.page_content or "")[:64]

def rrf(
    ranked_lists: list[list[Document]],
    top: int = 15,
    k: int = 60,
) -> list[Document]:
    """Reciprocal Rank Fusion：多榜按 1/(k+rank) 累加得分，取总分最高的 top 条文档。"""
    scores: dict[tuple[str, str], float] = {}
    doc_map: dict[tuple[str, str], Document] = {}
    for docs in ranked_lists:  # 每一列 = 某条 query 的相似度榜
        for rank, doc in enumerate(docs, start=1):  # rank 从 1 起算
            key = doc_fusion_key(doc)
            doc_map.setdefault(key, doc)  # 同一 chunk 只保留一个 Document 实例
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)  # RRF 加分
    ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    return [doc_map[key] for key, _ in ordered[:top]]  # 截断到 rrf_top

def widen_retry_query(history: list[dict[str, Any]], question: str, n_user: int = 4) -> str:
    """重排过低时：最近 n 条用户话 + 当前问，拼成一句作为加宽检索 query。"""
    # 用户句列表 + 当前问，空格拼接成一条长 query
    return " ".join(last_n_user(history, n_user) + [question.strip()]).strip()  