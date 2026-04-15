from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any

import faiss
import httpx
import numpy as np
from sentence_transformers import SentenceTransformer

from app.models.vector import VectorQAResult, VectorSearchResult
from app.models.wikidata import EntitySearchResult
from app.services.wikidata import WikidataService, get_wikidata_service
from app.utils.config import Settings, get_settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


class VectorRetrievalServiceError(Exception):
    """Raised when vector retrieval or answer generation fails."""


class VectorRetrievalService:
    def __init__(self, settings: Settings, wikidata_service: WikidataService) -> None:
        self._settings = settings
        self._wikidata_service = wikidata_service
        self._model_name = "all-MiniLM-L6-v2"
        self._embedding_model: SentenceTransformer | None = None
        self._index: faiss.IndexFlatIP | None = None
        self._entities: list[EntitySearchResult] = []
        self._dimension: int | None = None
        self._index_lock = asyncio.Lock()
        self._model_lock = asyncio.Lock()

    async def index_entities(self, entities: list[EntitySearchResult]) -> None:
        indexed_entities = list(entities)
        if not indexed_entities:
            async with self._index_lock:
                self._entities = []
                self._index = None
                self._dimension = None
            return

        embeddings = await self._embed_texts(
            [self._build_entity_text(entity) for entity in indexed_entities]
        )
        dimension = embeddings.shape[1]
        index = faiss.IndexFlatIP(dimension)
        index.add(embeddings)

        async with self._index_lock:
            self._entities = indexed_entities
            self._index = index
            self._dimension = dimension

    async def search(self, query: str, top_k: int = 5) -> list[VectorSearchResult]:
        if not query.strip():
            return []

        async with self._index_lock:
            index = self._index
            entities = list(self._entities)

        if index is None or not entities:
            return []

        query_embedding = await self._embed_texts([query])
        effective_top_k = min(max(1, top_k), len(entities))
        scores, indices = index.search(query_embedding, effective_top_k)

        results: list[VectorSearchResult] = []
        for score, entity_index in zip(scores[0], indices[0], strict=False):
            if entity_index < 0:
                continue
            entity = entities[int(entity_index)]
            results.append(
                VectorSearchResult(
                    entity_id=entity.entity_id,
                    label=entity.label,
                    description=entity.description,
                    score=float(score),
                )
            )
        return results

    async def answer_question(self, question: str) -> VectorQAResult:
        normalized_question = question.strip()
        if not normalized_question:
            return VectorQAResult(
                question=question,
                answer="Question cannot be empty.",
                retrieved_entities=[],
                success=False,
            )

        retrieved_entities: list[VectorSearchResult] = []

        try:
            entities = await self._wikidata_service.entity_search(normalized_question, limit=10)
            await self.index_entities(entities)
            retrieved_entities = await self.search(normalized_question, top_k=5)
            answer = await self._generate_answer(normalized_question, retrieved_entities)
        except VectorRetrievalServiceError as error:
            logger.exception("Vector QA pipeline failed", extra={"question": normalized_question})
            return VectorQAResult(
                question=normalized_question,
                answer=str(error),
                retrieved_entities=retrieved_entities,
                success=False,
            )
        except Exception as error:  # noqa: BLE001
            logger.exception("Unexpected vector QA pipeline failure", extra={"question": normalized_question})
            return VectorQAResult(
                question=normalized_question,
                answer=f"Vector QA pipeline failed: {error}",
                retrieved_entities=retrieved_entities,
                success=False,
            )

        return VectorQAResult(
            question=normalized_question,
            answer=answer,
            retrieved_entities=retrieved_entities,
            success=True,
        )

    async def _generate_answer(
        self,
        question: str,
        retrieved_entities: list[VectorSearchResult],
    ) -> str:
        if not retrieved_entities:
            return "No relevant entities were found for the question."

        if not self._settings.openai_api_base or not self._settings.openai_api_key:
            raise VectorRetrievalServiceError(
                "Missing OPENAI_API_BASE or OPENAI_API_KEY environment variables."
            )

        context_lines = [
            f"- {entity.label} ({entity.entity_id}) | score={entity.score:.4f} | "
            f"description={entity.description or 'N/A'}"
            for entity in retrieved_entities
        ]
        prompt = (
            "You are answering a question using retrieved Wikidata entities.\n"
            f"Question: {question}\n"
            "Retrieved entities:\n"
            + "\n".join(context_lines)
            + "\nProvide a concise answer grounded in the retrieved entities. "
            "If the evidence is insufficient, say so explicitly."
        )

        headers = {
            "Authorization": f"Bearer {self._settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._settings.openai_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You answer questions using only the provided retrieval context."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }

        try:
            async with httpx.AsyncClient(timeout=self._settings.openai_timeout_seconds) as client:
                response = await client.post(
                    self._build_chat_completions_url(),
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
        except httpx.HTTPError as error:
            raise VectorRetrievalServiceError(f"LLM request failed: {error}") from error

        try:
            data = response.json()
        except ValueError as error:
            raise VectorRetrievalServiceError("LLM response was not valid JSON.") from error

        answer = self._extract_answer(data)
        if not answer:
            raise VectorRetrievalServiceError("LLM response did not contain an answer.")
        return answer

    async def _embed_texts(self, texts: list[str]) -> np.ndarray:
        model = await self._get_embedding_model()
        embeddings = await asyncio.to_thread(
            model.encode,
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return np.asarray(embeddings, dtype="float32")

    async def _get_embedding_model(self) -> SentenceTransformer:
        async with self._model_lock:
            if self._embedding_model is None:
                self._embedding_model = await asyncio.to_thread(
                    SentenceTransformer,
                    self._model_name,
                )
            return self._embedding_model

    def _build_chat_completions_url(self) -> str:
        return f"{self._settings.openai_api_base.rstrip('/')}/chat/completions"

    @staticmethod
    def _build_entity_text(entity: EntitySearchResult) -> str:
        description = entity.description or ""
        return f"{entity.label}. {description}".strip()

    @staticmethod
    def _extract_answer(payload: dict[str, Any]) -> str | None:
        choices = payload.get("choices")
        if not choices:
            return None

        message = choices[0].get("message", {})
        content = message.get("content")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            text_fragments = [
                item.get("text", "")
                for item in content
                if isinstance(item, dict) and item.get("type") == "text"
            ]
            return "".join(text_fragments).strip() or None
        return None


@lru_cache
def get_vector_retrieval_service() -> VectorRetrievalService:
    return VectorRetrievalService(get_settings(), get_wikidata_service())
