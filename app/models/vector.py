from pydantic import BaseModel, Field


class VectorSearchResult(BaseModel):
    entity_id: str = Field(description="Wikidata entity identifier.")
    label: str = Field(description="Preferred entity label.")
    description: str | None = Field(default=None, description="Entity description.")
    score: float = Field(description="Vector similarity score.")


class VectorQAResult(BaseModel):
    question: str = Field(description="Original user question.")
    answer: str = Field(description="LLM-generated answer.")
    retrieved_entities: list[VectorSearchResult] = Field(
        default_factory=list,
        description="Entities returned by vector retrieval.",
    )
    success: bool = Field(description="Whether the baseline QA pipeline completed successfully.")


class BaselineQueryRequest(BaseModel):
    question: str = Field(min_length=1, description="Natural language question to answer.")
