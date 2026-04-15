from __future__ import annotations

import asyncio
import time
from functools import lru_cache
from typing import Any

from SPARQLWrapper import JSON, SPARQLWrapper

from app.models.health import ServiceDependencyStatus
from app.models.wikidata import EntityInfo, EntityRelation, EntitySearchResult
from app.utils.config import Settings, get_settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


class WikidataServiceError(Exception):
    """Raised when the Wikidata service request fails."""


class WikidataService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def entity_search(self, query: str, limit: int = 5) -> list[EntitySearchResult]:
        if not query.strip():
            return []

        sparql_query = f"""
        SELECT DISTINCT ?item ?itemLabel ?itemDescription WHERE {{
          SERVICE wikibase:mwapi {{
            bd:serviceParam wikibase:endpoint "www.wikidata.org" .
            bd:serviceParam wikibase:api "EntitySearch" .
            bd:serviceParam mwapi:search "{self._escape_string(query)}" .
            bd:serviceParam mwapi:language "{self._settings.wikidata_language}" .
            ?item wikibase:apiOutputItem mwapi:item .
          }}
          SERVICE wikibase:label {{
            bd:serviceParam wikibase:language "{self._settings.wikidata_language},en" .
          }}
        }}
        LIMIT {max(1, limit)}
        """

        payload = await self._execute_query(sparql_query)
        return [self._parse_search_binding(binding) for binding in payload["results"]["bindings"]]

    async def get_entity_info(self, entity_id: str) -> EntityInfo:
        normalized_entity_id = self._normalize_entity_id(entity_id)
        sparql_query = f"""
        SELECT ?item ?itemLabel ?itemDescription
               (GROUP_CONCAT(DISTINCT ?alias; separator="|") AS ?aliases)
               ?article WHERE {{
          VALUES ?item {{ wd:{normalized_entity_id} }}
          OPTIONAL {{
            ?article schema:about ?item ;
                     schema:isPartOf <https://en.wikipedia.org/> .
          }}
          OPTIONAL {{
            ?item skos:altLabel ?alias .
            FILTER(LANG(?alias) = "{self._settings.wikidata_language}")
          }}
          SERVICE wikibase:label {{
            bd:serviceParam wikibase:language "{self._settings.wikidata_language},en" .
          }}
        }}
        GROUP BY ?item ?itemLabel ?itemDescription ?article
        LIMIT 1
        """

        payload = await self._execute_query(sparql_query)
        bindings = payload["results"]["bindings"]
        if not bindings:
            raise WikidataServiceError(f"Entity not found: {normalized_entity_id}")

        binding = bindings[0]
        aliases = binding.get("aliases", {}).get("value", "")
        alias_values = [alias for alias in aliases.split("|") if alias]
        return EntityInfo(
            entity_id=normalized_entity_id,
            label=binding["itemLabel"]["value"],
            description=binding.get("itemDescription", {}).get("value"),
            aliases=alias_values,
            wikipedia_url=binding.get("article", {}).get("value"),
        )

    async def get_relations(self, entity_id: str, limit: int = 20) -> list[EntityRelation]:
        normalized_entity_id = self._normalize_entity_id(entity_id)
        sparql_query = f"""
        SELECT DISTINCT ?prop ?propLabel ?value ?valueLabel WHERE {{
          VALUES ?item {{ wd:{normalized_entity_id} }}
          ?item ?predicate ?value .
          ?prop wikibase:directClaim ?predicate .
          FILTER(STRSTARTS(STR(?predicate), STR(wdt:)))
          SERVICE wikibase:label {{
            bd:serviceParam wikibase:language "{self._settings.wikidata_language},en" .
          }}
        }}
        LIMIT {max(1, limit)}
        """

        payload = await self._execute_query(sparql_query)
        return [self._parse_relation_binding(binding) for binding in payload["results"]["bindings"]]

    async def check_connectivity(self) -> ServiceDependencyStatus:
        try:
            await self.entity_search("Albert Einstein", limit=1)
        except WikidataServiceError as error:
            return ServiceDependencyStatus(
                status="error",
                endpoint=self._settings.wikidata_endpoint,
                detail=str(error),
            )

        return ServiceDependencyStatus(
            status="ok",
            endpoint=self._settings.wikidata_endpoint,
            detail="Wikidata SPARQL endpoint reachable.",
        )

    async def _execute_query(self, query: str) -> dict[str, Any]:
        last_error: Exception | None = None

        for attempt in range(1, self._settings.wikidata_retry_count + 1):
            try:
                return await asyncio.to_thread(self._run_query, query)
            except Exception as error:  # noqa: BLE001
                last_error = error
                logger.warning(
                    "Wikidata query failed",
                    extra={"attempt": attempt, "error": str(error)},
                )
                if attempt == self._settings.wikidata_retry_count:
                    break
                await asyncio.sleep(self._settings.wikidata_retry_backoff_seconds * attempt)

        raise WikidataServiceError(f"Wikidata query failed after retries: {last_error}") from last_error

    def _run_query(self, query: str) -> dict[str, Any]:
        client = SPARQLWrapper(self._settings.wikidata_endpoint)
        client.setQuery(query)
        client.setReturnFormat(JSON)
        client.setOnlyConneg(True)
        client.setTimeout(self._settings.wikidata_timeout_seconds)
        client.addCustomHttpHeader("User-Agent", self._settings.wikidata_user_agent)

        started_at = time.perf_counter()
        payload = client.queryAndConvert()
        elapsed = time.perf_counter() - started_at
        logger.info("Wikidata query completed", extra={"duration_seconds": round(elapsed, 3)})
        return payload

    @staticmethod
    def _escape_string(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"')

    @staticmethod
    def _normalize_entity_id(entity_id: str) -> str:
        normalized = entity_id.strip().upper()
        if not normalized.startswith("Q"):
            raise WikidataServiceError(f"Invalid entity id: {entity_id}")
        return normalized

    @staticmethod
    def _parse_search_binding(binding: dict[str, Any]) -> EntitySearchResult:
        entity_url = binding["item"]["value"]
        return EntitySearchResult(
            entity_id=entity_url.rsplit("/", maxsplit=1)[-1],
            label=binding["itemLabel"]["value"],
            description=binding.get("itemDescription", {}).get("value"),
            url=entity_url,
        )

    @staticmethod
    def _parse_relation_binding(binding: dict[str, Any]) -> EntityRelation:
        property_url = binding["prop"]["value"]
        value_node = binding["value"]
        value_url = value_node["value"]
        value_id = value_url.rsplit("/", maxsplit=1)[-1] if value_node["type"] == "uri" else None

        return EntityRelation(
            property_id=property_url.rsplit("/", maxsplit=1)[-1],
            property_label=binding["propLabel"]["value"],
            value_id=value_id,
            value_label=binding.get("valueLabel", {}).get("value", value_url),
            value_type=value_node["type"],
        )


@lru_cache
def get_wikidata_service() -> WikidataService:
    return WikidataService(get_settings())
