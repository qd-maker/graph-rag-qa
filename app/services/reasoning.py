from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx

try:
    import networkx as nx
except ModuleNotFoundError:  # pragma: no cover - fallback for environments without installed extras
    class _FallbackDiGraph:
        def __init__(self) -> None:
            self._nodes: set[str] = set()
            self._edges: set[tuple[str, str]] = set()

        def add_edge(self, source: str, target: str, **_: Any) -> None:
            self._nodes.add(source)
            self._nodes.add(target)
            self._edges.add((source, target))

        def number_of_nodes(self) -> int:
            return len(self._nodes)

        def number_of_edges(self) -> int:
            return len(self._edges)

    class _FallbackNxModule:
        DiGraph = _FallbackDiGraph

    nx = _FallbackNxModule()

from app.models.reasoning import ReasoningResult, ReasoningStep
from app.models.wikidata import EntityRelation, EntitySearchResult
from app.services.wikidata import WikidataService, WikidataServiceError, get_wikidata_service
from app.utils.config import Settings, get_settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


class ReasoningEngineError(Exception):
    """Raised when the reasoning engine cannot complete a request."""


@dataclass(slots=True)
class ReasoningPlan:
    start_entity: str
    reasoning_chain: list[str]


@dataclass(slots=True)
class CandidateState:
    entity_id: str
    entity_label: str
    steps: list[ReasoningStep]
    depth: int


class ReasoningEngine:
    def __init__(
        self,
        settings: Settings,
        wikidata_service: WikidataService,
        *,
        max_hops: int = 3,
        relation_fetch_limit: int = 50,
        branch_factor: int = 3,
    ) -> None:
        self._settings = settings
        self._wikidata_service = wikidata_service
        self._max_hops = max_hops
        self._relation_fetch_limit = relation_fetch_limit
        self._branch_factor = branch_factor

    async def solve(self, question: str) -> ReasoningResult:
        normalized_question = question.strip()
        if not normalized_question:
            return self._failure_result(question=question, error_message="Question must not be empty.")

        try:
            plan = await self._parse_question(normalized_question)
            start_entity = await self._resolve_start_entity(plan.start_entity, normalized_question)
            result = await self._run_bfs(question=normalized_question, plan=plan, start_entity=start_entity)
            return result
        except (ReasoningEngineError, WikidataServiceError, httpx.HTTPError) as error:
            logger.warning("Reasoning failed", extra={"question": normalized_question, "error": str(error)})
            return self._failure_result(question=normalized_question, error_message=str(error))
        except Exception as error:  # noqa: BLE001
            logger.exception("Unexpected reasoning failure", extra={"question": normalized_question})
            return self._failure_result(
                question=normalized_question,
                error_message="Unexpected reasoning error.",
            )

    async def _run_bfs(
        self,
        *,
        question: str,
        plan: ReasoningPlan,
        start_entity: EntitySearchResult,
    ) -> ReasoningResult:
        graph = nx.DiGraph()
        queue = deque(
            [
                CandidateState(
                    entity_id=start_entity.entity_id,
                    entity_label=start_entity.label,
                    steps=[],
                    depth=0,
                )
            ]
        )
        visited: set[tuple[str, int]] = {(start_entity.entity_id, 0)}
        best_terminal_steps: list[ReasoningStep] | None = None

        while queue:
            state = queue.popleft()
            logger.info(
                "Evaluating reasoning state",
                extra={
                    "entity_id": state.entity_id,
                    "depth": state.depth,
                    "target_hops": min(len(plan.reasoning_chain), self._max_hops),
                },
            )

            if state.depth >= min(len(plan.reasoning_chain), self._max_hops):
                candidate_result = await self._extract_answer(question=question, entity_id=state.entity_id, steps=state.steps)
                if candidate_result.success:
                    return candidate_result
                if best_terminal_steps is None:
                    best_terminal_steps = state.steps
                continue

            relation_hint = plan.reasoning_chain[state.depth]
            relations = await self._wikidata_service.get_relations(
                state.entity_id,
                limit=self._relation_fetch_limit,
            )
            if not relations:
                continue

            selected_relations = await self._select_relation_candidates(
                question=question,
                current_entity_label=state.entity_label,
                relation_hint=relation_hint,
                relations=relations,
            )
            for relation in selected_relations:
                if not relation.value_id:
                    continue

                next_depth = state.depth + 1
                node_key = (relation.value_id, next_depth)
                if node_key in visited:
                    continue

                visited.add(node_key)
                graph.add_edge(
                    state.entity_id,
                    relation.value_id,
                    relation=relation.property_label,
                    property_id=relation.property_id,
                )
                next_step = ReasoningStep(
                    entity_id=state.entity_id,
                    entity_label=state.entity_label,
                    relation=relation.property_label,
                    next_entity_id=relation.value_id,
                    next_entity_label=relation.value_label,
                )
                queue.append(
                    CandidateState(
                        entity_id=relation.value_id,
                        entity_label=relation.value_label,
                        steps=[*state.steps, next_step],
                        depth=next_depth,
                    )
                )

        logger.info(
            "No reasoning path resolved",
            extra={
                "question": question,
                "explored_nodes": graph.number_of_nodes(),
                "explored_edges": graph.number_of_edges(),
            },
        )
        return self._failure_result(
            question=question,
            error_message="Unable to find a reasoning path for the question.",
            steps=best_terminal_steps or [],
        )

    async def _parse_question(self, question: str) -> ReasoningPlan:
        prompt = (
            "You decompose multi-hop questions for a Wikidata reasoning engine.\n"
            "Return JSON with keys `start_entity` and `reasoning_chain`.\n"
            "`start_entity` must be the best textual entity search query.\n"
            "`reasoning_chain` must be a concise array of relation descriptions in order.\n"
            "Use at most 3 hops and never return empty strings.\n"
            f"Question: {question}"
        )
        payload = await self._call_llm_json(
            prompt=prompt,
            temperature=0.1,
            schema_hint='{"start_entity":"", "reasoning_chain":[""]}',
        )

        start_entity = str(payload.get("start_entity", "")).strip()
        raw_chain = payload.get("reasoning_chain", [])
        reasoning_chain = [str(item).strip() for item in raw_chain if str(item).strip()][: self._max_hops]

        if not start_entity or not reasoning_chain:
            raise ReasoningEngineError("Failed to parse a valid reasoning plan from the question.")

        logger.info(
            "Reasoning plan created",
            extra={"start_entity": start_entity, "reasoning_chain": reasoning_chain},
        )
        return ReasoningPlan(start_entity=start_entity, reasoning_chain=reasoning_chain)

    async def _resolve_start_entity(self, query: str, question: str) -> EntitySearchResult:
        candidates = await self._wikidata_service.entity_search(query, limit=5)
        if not candidates:
            raise ReasoningEngineError(f"Unable to resolve start entity for query: {query}")

        if len(candidates) == 1:
            return candidates[0]

        candidate_lines = [
            f"{index + 1}. {candidate.label} ({candidate.entity_id}) - {candidate.description or 'No description'}"
            for index, candidate in enumerate(candidates)
        ]
        payload = await self._call_llm_json(
            prompt=(
                "Choose the best Wikidata entity candidate for the question.\n"
                "Return JSON with key `selected_index` using 1-based indexing.\n"
                f"Question: {question}\n"
                f"Entity query: {query}\n"
                "Candidates:\n"
                + "\n".join(candidate_lines)
            ),
            temperature=0,
            schema_hint='{"selected_index":1}',
        )
        selected_index = payload.get("selected_index", 1)
        try:
            selected_candidate = candidates[max(1, int(selected_index)) - 1]
        except (TypeError, ValueError, IndexError) as error:
            raise ReasoningEngineError("Failed to select a valid start entity candidate.") from error

        logger.info(
            "Start entity resolved",
            extra={"entity_id": selected_candidate.entity_id, "entity_label": selected_candidate.label},
        )
        return selected_candidate

    async def _select_relation_candidates(
        self,
        *,
        question: str,
        current_entity_label: str,
        relation_hint: str,
        relations: list[EntityRelation],
    ) -> list[EntityRelation]:
        entity_relations = [relation for relation in relations if relation.value_id]
        if not entity_relations:
            return []

        relation_lines = [
            f"{index + 1}. {relation.property_label} ({relation.property_id}) -> "
            f"{relation.value_label} ({relation.value_id})"
            for index, relation in enumerate(entity_relations)
        ]
        payload = await self._call_llm_json(
            prompt=(
                "Select the best candidate relations for the next reasoning hop.\n"
                "Return JSON with key `selected_indices` containing 1-based indexes ordered by relevance.\n"
                f"Question: {question}\n"
                f"Current entity: {current_entity_label}\n"
                f"Target relation step: {relation_hint}\n"
                f"Choose up to {self._branch_factor} options.\n"
                "Candidate relations:\n"
                + "\n".join(relation_lines)
            ),
            temperature=0,
            schema_hint='{"selected_indices":[1,2,3]}',
        )
        selected_indices = payload.get("selected_indices", [])
        resolved: list[EntityRelation] = []
        for raw_index in selected_indices:
            try:
                candidate = entity_relations[int(raw_index) - 1]
            except (TypeError, ValueError, IndexError):
                continue
            if candidate not in resolved:
                resolved.append(candidate)

        if resolved:
            return resolved[: self._branch_factor]

        return entity_relations[: self._branch_factor]

    async def _extract_answer(
        self,
        *,
        question: str,
        entity_id: str,
        steps: list[ReasoningStep],
    ) -> ReasoningResult:
        entity_info = await self._wikidata_service.get_entity_info(entity_id)
        steps_text = "\n".join(
            f"{index + 1}. {step.entity_label} --{step.relation}--> {step.next_entity_label}"
            for index, step in enumerate(steps)
        )
        prompt = (
            "Answer the question using the final entity information.\n"
            "Return JSON with keys `answer` and `success`.\n"
            "Set `success` to false when the entity information is insufficient.\n"
            f"Question: {question}\n"
            f"Reasoning path:\n{steps_text or 'No hops executed.'}\n"
            "Final entity:\n"
            f"Label: {entity_info.label}\n"
            f"Description: {entity_info.description or 'Unknown'}\n"
            f"Aliases: {', '.join(entity_info.aliases) if entity_info.aliases else 'None'}\n"
            f"Wikipedia: {entity_info.wikipedia_url or 'None'}"
        )
        payload = await self._call_llm_json(
            prompt=prompt,
            temperature=0.1,
            schema_hint='{"answer":"", "success":true}',
        )
        answer = str(payload.get("answer", "")).strip()
        success = self._coerce_bool(payload.get("success")) and bool(answer)
        if not success:
            return self._failure_result(
                question=question,
                error_message="Final entity did not contain a usable answer.",
                steps=steps,
            )

        return ReasoningResult(
            question=question,
            answer=answer,
            steps=steps,
            success=True,
            error_message=None,
            hops_count=len(steps),
        )

    async def _call_llm_json(
        self,
        *,
        prompt: str,
        temperature: float,
        schema_hint: str,
    ) -> dict[str, Any]:
        if not self._settings.openai_api_key:
            raise ReasoningEngineError("OPENAI_API_KEY is not configured.")

        url = f"{self._settings.openai_api_base.rstrip('/')}/chat/completions"
        payload = {
            "model": self._settings.reasoning_model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a precise reasoning assistant. "
                        f"Always return valid JSON matching this shape: {schema_hint}"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {self._settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ReasoningEngineError("LLM returned an invalid response payload.") from error

        if isinstance(content, list):
            content = "".join(
                item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text"
            )

        if not isinstance(content, str) or not content.strip():
            raise ReasoningEngineError("LLM returned empty content.")

        try:
            return json.loads(content)
        except json.JSONDecodeError as error:
            raise ReasoningEngineError("LLM did not return valid JSON.") from error

    @staticmethod
    def _failure_result(
        *,
        question: str,
        error_message: str,
        steps: list[ReasoningStep] | None = None,
    ) -> ReasoningResult:
        return ReasoningResult(
            question=question,
            answer=None,
            steps=steps or [],
            success=False,
            error_message=error_message,
            hops_count=len(steps or []),
        )

    @staticmethod
    def _coerce_bool(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"true", "yes", "1"}
        if isinstance(value, (int, float)):
            return value != 0
        return False


@lru_cache
def get_reasoning_engine() -> ReasoningEngine:
    return ReasoningEngine(
        settings=get_settings(),
        wikidata_service=get_wikidata_service(),
    )
