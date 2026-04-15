from fastapi import APIRouter, Depends

from app.models.health import HealthResponse
from app.services.wikidata import WikidataService, get_wikidata_service

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    wikidata_service: WikidataService = Depends(get_wikidata_service),
) -> HealthResponse:
    dependency_status = await wikidata_service.check_connectivity()
    service_status = "ok" if dependency_status.status == "ok" else "degraded"

    return HealthResponse(
        status=service_status,
        wikidata=dependency_status,
    )
