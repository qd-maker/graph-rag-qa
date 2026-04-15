from fastapi import APIRouter, Depends

from app.models.vector import BaselineQueryRequest, VectorQAResult
from app.services.vector_retrieval import (
    VectorRetrievalService,
    get_vector_retrieval_service,
)

router = APIRouter(prefix="/baseline", tags=["baseline"])


@router.post("/query", response_model=VectorQAResult)
async def baseline_query(
    request: BaselineQueryRequest,
    vector_retrieval_service: VectorRetrievalService = Depends(get_vector_retrieval_service),
) -> VectorQAResult:
    return await vector_retrieval_service.answer_question(request.question)
