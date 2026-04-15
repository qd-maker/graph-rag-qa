from pydantic import BaseModel, Field


class ReasoningStep(BaseModel):
    entity_id: str = Field(description="Current entity identifier.")
    entity_label: str = Field(description="Current entity label.")
    relation: str = Field(description="Relation followed to the next entity.")
    next_entity_id: str = Field(description="Next entity identifier.")
    next_entity_label: str = Field(description="Next entity label.")


class ReasoningResult(BaseModel):
    question: str = Field(description="Original user question.")
    answer: str | None = Field(default=None, description="Final extracted answer.")
    steps: list[ReasoningStep] = Field(default_factory=list, description="Resolved reasoning path.")
    success: bool = Field(description="Whether reasoning succeeded.")
    error_message: str | None = Field(default=None, description="Failure reason when reasoning fails.")
    hops_count: int = Field(default=0, description="Total hops executed.")
