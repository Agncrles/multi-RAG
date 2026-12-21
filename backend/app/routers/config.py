import config_data as config
from fastapi import APIRouter

from app.schemas.config_schema import KeysStatusResponse, ParamConfigResponse
from app.util.mask_secret import mask_secret

router = APIRouter(prefix="/config", tags=["config"])


@router.get("/params", response_model=ParamConfigResponse)
def get_params():
    return {
        "retrieve_k": config.retrieve_k,
        "rerank_k": config.rerank_k,
        "rerank_score_min": config.rerank_score_min,
        "chunk_size": config.chunk_size,
        "chunk_overlap": config.chunk_overlap,
        "embedding_model_name": config.embedding_model_name,
        "embedding_dimensions": config.embedding_dimensions,
        "chroma_space": config.chroma_space,
        "chat_model_name": config.chat_model_name,
    }


@router.get("/keys", response_model=KeysStatusResponse)
def get_keys_status():
    sf = (config.siliconflow_api_key or "").strip()
    qf = (config.qianfan_api_key or "").strip()
    return {
        "keys": [
            {
                "name": "硅基流动",
                "env": "SILICONFLOW_API_KEY",
                "configured": bool(sf),
                "masked": mask_secret(sf),
                "note": "对话、嵌入和重排都用它。",
            },
            {
                "name": "千帆",
                "env": "QIANFAN_ACCESS_TOKEN",
                "configured": bool(qf),
                "masked": mask_secret(qf),
                "note": "没配的话，判断要联网之后也查不了网页。",
            },
        ]
    }