from functools import lru_cache


@lru_cache
def get_rag_service():
    from rag import RagService

    return RagService()


@lru_cache
def get_knowledge_service():
    from knowledge import KnowledgeBaseService, sync_index

    sync_index()
    return KnowledgeBaseService()