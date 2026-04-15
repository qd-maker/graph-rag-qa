from pydantic import BaseModel, Field


class EntitySearchResult(BaseModel):
    entity_id: str = Field(description="Wikidata entity identifier.")
    label: str = Field(description="Preferred entity label.")
    description: str | None = Field(default=None, description="Entity description.")
    url: str = Field(description="Canonical Wikidata entity URL.")


class EntityInfo(BaseModel):
    entity_id: str = Field(description="Wikidata entity identifier.")
    label: str = Field(description="Preferred entity label.")
    description: str | None = Field(default=None, description="Entity description.")
    aliases: list[str] = Field(default_factory=list, description="Known aliases.")
    wikipedia_url: str | None = Field(
        default=None,
        description="English Wikipedia URL when available.",
    )


class EntityRelation(BaseModel):
    property_id: str = Field(description="Property identifier.")
    property_label: str = Field(description="Property label.")
    value_id: str | None = Field(default=None, description="Related entity identifier.")
    value_label: str = Field(description="Related entity or literal label.")
    value_type: str = Field(description="Wikidata value type.")
