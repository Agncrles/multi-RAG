'''
向量检索与重排序。只读 Chroma，不解析文件，也不调用视觉模型。

similarity_search 用 embedding_function.embed_query 把问题变成向量，
按 cosine 从 Chroma 取 retrieve_k 段。返回的是 LangChain Document：
page_content 是当时嵌入的文字，metadata 原样带上 source、block_type、page_idx、img_path。
库为空时返回空列表。

rerank 把这些候选的 page_content 交给硅基流动 bge-reranker-v2-m3。
分数低于 rerank_score_min 的丢掉，其余按分数留下 rerank_k 段。
get_retriever 把「先召回、再重排」包成一个可调用对象，供 rag.RagService.ask 使用。
'''
import json
import urllib.error
import urllib.request

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
import config_data as config
from knowledge import connect_db, get_collection

class VectorStores(object):#定义向量存储服务
    def __init__(self, embedding):
        self.embedding = embedding
        conn = connect_db()
        conn.close()
        get_collection()

    def _rerank_request(self, query, docs):
        """调用硅基流动 /rerank API：把 query 与候选段落列表发给重排模型，返回 JSON。"""
        payload = {
            "model": config.rerank_model_name,
            "query": query,  # 重排始终以「用户当前问句」为 query（本地检索不用改写句）
            "documents": [doc.page_content for doc in docs],
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            config.siliconflow_base_url.rstrip("/") + "/rerank",
            data=body,
            headers={
                "Authorization": "Bearer " + config.siliconflow_api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"硅基流动重排序失败：HTTP {exc.code} {detail}") from exc

    def rerank_scored(self, query, docs, k, apply_min=True):
        """
        重排并返回 (Document, relevance_score) 列表，按分数降序取前 k 条。
        apply_min=True 时丢弃低于 config.rerank_score_min 的段落（多轮低分重试需要看 max_score 时仍用 True）。
        """
        if not docs:
            return []
        data = self._rerank_request(query, docs)
        ranked = []
        for item in data.get("results", []):
            score = float(item["relevance_score"])
            if apply_min and score < config.rerank_score_min:
                continue  # 过滤明显不相关的段，减轻幻觉
            ranked.append((docs[item["index"]], score))  # index 对应传入 docs 下标
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked[:k]  # 只保留 top-k 给下游 LLM
    def rerank(self, query, docs, k):
        """兼容旧接口：只返回重排后的 Document 列表，不暴露分数。"""
        return [doc for doc, _ in self.rerank_scored(query, docs, k, apply_min=True)]

    def similarity_search(self, query, k, source=""):
        """按语义召回片段。source 非空时只在该文件内检索，用于锁定当前对话的文献。"""
        query_vector = self.embedding.embed_query(query)#把用户问题转换为向量
        collection = get_collection()#获取向量库
        count = collection.count()
        if count == 0:
            return []

        # 用 kwargs 而不是写两个分支：只有一个 query 调用点，以后加别的过滤条件不用复制代码。
        # 不能写成 where={"source": source or None}——Chroma 对 None 不是「不过滤」，
        # 而是报错或返回空，只有整个 where 键不出现才是全库检索。
        kwargs = {"query_embeddings": [query_vector], "n_results": min(k, count)}
        if source:
            kwargs["where"] = {"source": source}
        result = collection.query(**kwargs)

        documents = result["documents"][0] or []#获取查询结果的文档内容
        metadatas = result["metadatas"][0] or []#获取查询结果的相关数据
        return [        #把文档内容和相关数据打包成Document对象返回
            Document(page_content=content, metadata=meta or {})
            for content, meta in zip(documents, metadatas)  #把文档内容和相关数据打包成Document对象返回
        ]

    def get_retriever(self):
        def retrieve(query):
            candidates=self.similarity_search(query,config.retrieve_k)#相似度检索
            return self.rerank(query,candidates,config.rerank_k)#重排序
        return RunnableLambda(retrieve)