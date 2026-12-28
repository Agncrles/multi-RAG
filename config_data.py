'''
本案例的配置中心。密钥、模型、提示词、切块和检索参数都从这里读，其他文件不写死这些值。

从 RAG案例/.env 读取 SILICONFLOW_API_KEY 和 QIANFAN_ACCESS_TOKEN。
硅基流动上准备四类调用：对话模型 DeepSeek-V3.2、视觉模型 Qwen3-VL-8B、
嵌入模型 Qwen3-Embedding-4B，以及重排序模型名。视觉模型只看图片，不参与向量化。
DeepSeek-V3.2 上下文约 16 万 token，用来扛多轮追问；7B 在几轮之后容易把历史和资料缠在一起。
embedding_function 给文档用原文嵌入，给问题额外加上检索指令。

prompt_template 用于纯文本命中，vision_prompt 用于命中图片，
direct_prompt 用于本地和网页都没有材料，web_prompt 用于千帆摘要，
rewrite_prompt 用于把多轮追问改写成独立问题，
route_prompt 用于本地没有片段时判断要不要联网（只输出「是」或「否」）。
chunk_size、chunk_overlap、retrieve_k、rerank_k、rerank_score_min 和 chroma_space
决定切块、召回和距离。这些索引相关项一变，knowledge.sync_index() 会清空旧向量。
'''
import os

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

_base_dir = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv(path):
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(os.path.join(_base_dir, ".env"))

sqlite_path = os.path.join(_base_dir, "knowledge.db")

# 硅基流动兼容 OpenAI 接口。模型名可换成控制台里已开通的其他模型。
siliconflow_base_url = "https://api.siliconflow.cn/v1"
siliconflow_api_key = os.environ.get("SILICONFLOW_API_KEY", "")
qianfan_api_key = os.environ.get("QIANFAN_ACCESS_TOKEN", "")
qianfan_search_url = "https://qianfan.baidubce.com/v2/ai_search/web_search"
chat_model_name = "deepseek-ai/DeepSeek-V3.2"
vision_model_name = "Qwen/Qwen3-VL-8B-Instruct"
embedding_model_name = "Qwen/Qwen3-Embedding-4B"
embedding_dimensions = 2560
if not siliconflow_api_key:
    raise RuntimeError("未找到 SILICONFLOW_API_KEY，请写在 RAG案例/.env 里")
chat_model = ChatOpenAI(
    model=chat_model_name,
    api_key=siliconflow_api_key,
    base_url=siliconflow_base_url,
    temperature=0,
)
vision_model = ChatOpenAI(
    model=vision_model_name,
    api_key=siliconflow_api_key,
    base_url=siliconflow_base_url,
    temperature=0,
)

# Qwen3-Embedding 的文档按原文嵌入；查询要加检索指令，否则召回会变差。
_QUERY_TASK = "Given a web search query, retrieve relevant passages that answer the query"
_embeddings = OpenAIEmbeddings(
    model=embedding_model_name,
    api_key=siliconflow_api_key,
    base_url=siliconflow_base_url,
    dimensions=embedding_dimensions,
    check_embedding_ctx_length=False,
    tiktoken_enabled=False,
    chunk_size=32,
)


class _QueryInstructEmbeddings:
    def embed_documents(self, texts):
        return _embeddings.embed_documents(texts)

    def embed_query(self, text):
        instructed = f"Instruct: {_QUERY_TASK}\nQuery:{text}"
        return _embeddings.embed_query(instructed)


embedding_function = _QueryInstructEmbeddings()

prompt_template = """你是通用知识库助手。
下面的对话只用来理解代词和追问。事实优先根据参考资料回答。
资料里有多条相关内容时，逐条回答，不要漏掉。
参考资料里没有答案时，用你自己的知识回答。这时第一行只能写“【模型回答】”，从第二行开始写答案。
根据资料回答时，不要写“【模型回答】”，也不要写参考资料编号或文件名。

对话：
{history}

参考资料：
{context}

问题：{question}
"""

vision_prompt = """你是通用知识库助手。
下面的对话只用来理解代词和追问。事实优先根据参考资料和附带的图片回答。
资料里有多条相关内容时，逐条回答，不要漏掉。
参考资料和图片里都没有答案时，用你自己的知识回答。这时第一行只能写“【模型回答】”，从第二行开始写答案。
根据资料或图片回答时，不要写“【模型回答】”，也不要写参考资料编号或文件名。

对话：
{history}

参考资料：
{context}

问题：{question}
"""

direct_prompt = """直接回答下面的问题,对话只用来理解代词和追问。

对话：{history}

问题：{question}
"""

rewrite_prompt = """用对话把当前问题改写成可单独用于检索的完整问句。只输出一行问句，不要引号、前缀、回答或解释。
不要复述上一轮用户问题。

何时必须改写（不得原样输出当前问题）：
- 含指代或省略：这个、那个、它、上述、这张、这篇等。
- 只问表的局部：表注、表题、表头、脚注、图注、caption，或「在第几页」。
- 换了话题且与上文无关时，才原样输出当前问题。

编号（检索依赖，必须写进问句）：
- 上下文已出现 Table N、Figure N、表 N、图 N 时，改写后保留其一：Table N、Figure N、表 N、图 N（N 为数字）。
- 「这个图/这张图/这个表/这个表的表注/表注是什么」等：从对话推断指向哪张表或哪幅图，补全编号；表用 Table/表，图用 Figure/图，勿混用。
- 勿用「这张图片」「上述表格」「这个表注」等不带数字的说法收尾。

文献名：上一轮出现过文件名或文献简称时可写入问句；否则不写。

示例（仅说明格式）：
- 上文聊 MegaRAG 的表 1，当前「这个表的表注是什么」→ MegaRAG 文献中表 1 的表注是什么意思
- 上文聊 Figure 2，当前「这个图片在第几页」→ 文献中图 2 在 PDF 第几页

对话：
{history}

当前问题：{question}
"""

route_prompt="""判断回答下面的问题要不要查询网页。只输出「是」或「否」，不要输出任何其他内容。

输出「是」：问题依赖最新、库外、你没有把握的具体事实，例如新闻、价格、天气、某人近况、网页上的具体条目。
输出「否」：打招呼、问你是谁、翻译、解释概念、闲聊、顺着上句往下讲、用已有知识就能解答的问题。
拿不准时输出「否」。

对话：
{history}

问题：
{question}
"""

web_prompt = """你是通用知识库助手。
下面的对话只用来理解代词和追问。事实只根据网络结果的摘要回答，不要编造摘要里没有的内容。
不要把网页标题、相关搜索词、用逗号隔开的关键词写进答案。
不要写「来源：」，也不要附网页标题或链接。
网络结果也没有答案时，用你自己的知识回答。这时第一行只能写“【模型回答】”，从第二行开始写答案。

对话：
{history}

网络结果：
{web}

问题：{question}
"""

chunk_size = 300
chunk_overlap = 40
separators = ["\n\n", "\n", " ","。","！","？","\n\n\n"]
max_split_char_number = 10000


def _chroma_dir():
    """向量库必须落在纯英文路径上。中文路径会让 Windows 写不出 HNSW 索引。"""
    chosen = os.environ.get("RAG_CHROMA_PATH", "").strip()
    if not chosen:
        chosen = os.path.join(os.path.dirname(_base_dir), "rag_chroma")
    try:
        chosen.encode("ascii")
    except UnicodeEncodeError:
        chosen = r"C:\rag_case_chroma"
    return chosen


chroma_path = _chroma_dir()
chroma_collection = "knowledge"
chroma_space = "cosine" #用余弦相似度计算向量距离

rrf_top=15
rrf_k=60
retrieve_low_score_retry = 0.45

retrieve_k = 10          # 向量检索先拿 10 段
rerank_k = 3             # 重排后只留 3 段给对话模型
# 硅基流动返回 0 到 1 的相关性分数，低于此值视为不相关。
# 24 个问题实测：库里有答案的问句最高分 0.04～0.97，
# 库里没有的 0.00～0.47，两类重叠，没有干净切分点。所以这个值只能做粗调。
# 0.15 的取舍：能多留下「咖啡水温 0.168」「猫咪喂养 0.217」这类本来就有答案的
# 问句，代价是最多放进 1 个明显无关的片段。原来 0.35 会让这些问句明明本地
# 有答案却去联网。
rerank_score_min = 0.15
rerank_model_name = "BAAI/bge-reranker-v2-m3"