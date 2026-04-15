from pydantic import BaseModel, Field


class ServiceDependencyStatus(BaseModel):
    status: str = Field(description="Dependency health status.")
    endpoint: str = Field(description="Dependency endpoint URL.")
    detail: str | None = Field(default=None, description="Additional status detail.")


class HealthResponse(BaseModel):
    status: str = Field(description="Application health status.")
    wikidata: ServiceDependencyStatus
