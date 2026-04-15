from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends

from app.models.reasoning import ReasoningResult
from app.services.reasoning import ReasoningEngine, get_reasoning_engine

router = APIRouter(tags=["query"])


class QueryRequest(BaseModel):
    question: str = Field(description="Natural language multi-hop question.")


class QueryResponse(BaseModel):
    result: ReasoningResult = Field(description="Reasoning engine output.")


@router.post("/query", response_model=QueryResponse)
async def query(
    request: QueryRequest,
    reasoning_engine: ReasoningEngine = Depends(get_reasoning_engine),
) -> QueryResponse:
    result = await reasoning_engine.solve(request.question)
    return QueryResponse(result=result)
