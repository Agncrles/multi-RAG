from pydantic import BaseModel


class ParamConfigResponse(BaseModel):
    retrieve_k: int
    rerank_k: int
    rerank_score_min: float
    chunk_size: int
    chunk_overlap: int
    embedding_model_name: str
    embedding_dimensions: int
    chroma_space: str
    chat_model_name: str
    read_only: bool = True
    note: str = "参数来自 config_data.py，暂不支持通过 API 写回。"


class KeyStatusItem(BaseModel):
    name: str
    env: str
    configured: bool
    masked: str
    note: str


class KeysStatusResponse(BaseModel):
    keys: list[KeyStatusItem]