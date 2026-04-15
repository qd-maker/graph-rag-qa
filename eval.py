"""
Module 5: Evaluation script
Compares GraphRAG vs Vector RAG on multi-hop questions.

Usage:
    python eval.py --api http://localhost:8000 --output results.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from dataclasses import asdict, dataclass

import httpx

# ── Test dataset ──────────────────────────────────────────────────────────
TEST_CASES = [
    {
        "question": "Who is the CEO of Tesla and where did they go to university?",
        "expected_keywords": ["musk", "university", "pennsylvania", "pretoria"],
        "hops": 2,
    },
    {
        "question": "What country is the Eiffel Tower in and what is its capital city?",
        "expected_keywords": ["france", "paris"],
        "hops": 2,
    },
    {
        "question": "Who founded Apple and what city were they born in?",
        "expected_keywords": ["jobs", "wozniak", "san francisco"],
        "hops": 2,
    },
    {
        "question": "What is the nationality of the director of Inception?",
        "expected_keywords": ["nolan", "british", "english"],
        "hops": 2,
    },
    {
        "question": "What language is spoken in the country where the Amazon river originates?",
        "expected_keywords": ["spanish", "peru"],
        "hops": 3,
    },
]


# ── Result types ──────────────────────────────────────────────────────────
@dataclass
class CaseResult:
    question: str
    expected_keywords: list[str]
    graph_answer: str
    graph_success: bool
    graph_hops: int
    graph_latency_ms: float
    graph_keyword_hit: bool
    vector_answer: str
    vector_success: bool
    vector_latency_ms: float
    vector_keyword_hit: bool


@dataclass
class EvalSummary:
    total: int
    graph_success_rate: float
    graph_keyword_accuracy: float
    graph_avg_latency_ms: float
    vector_success_rate: float
    vector_keyword_accuracy: float
    vector_avg_latency_ms: float
    graph_wins: int
    vector_wins: int
    ties: int


# ── Helpers ───────────────────────────────────────────────────────────────
def keyword_hit(answer: str, keywords: list[str]) -> bool:
    answer_lower = answer.lower()
    return any(kw.lower() in answer_lower for kw in keywords)


async def call_endpoint(client: httpx.AsyncClient, url: str, question: str) -> tuple[dict, float]:
    start = time.perf_counter()
    try:
        resp = await client.post(url, json={"question": question}, timeout=60.0)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        data = {"success": False, "answer": f"Error: {e}", "steps": [], "hops_count": 0, "retrieved_entities": []}
    latency = (time.perf_counter() - start) * 1000
    return data, latency


async def run_eval(api_base: str) -> tuple[list[CaseResult], EvalSummary]:
    results: list[CaseResult] = []

    async with httpx.AsyncClient(base_url=api_base) as client:
        for case in TEST_CASES:
            print(f"\n[Q] {case['question']}")

            graph_data, graph_ms = await call_endpoint(client, "/api/query", case["question"])
            vector_data, vector_ms = await call_endpoint(client, "/api/baseline/query", case["question"])

            graph_hit = keyword_hit(graph_data.get("answer", ""), case["expected_keywords"])
            vector_hit = keyword_hit(vector_data.get("answer", ""), case["expected_keywords"])

            print(f"  GraphRAG  ({graph_ms:.0f}ms) hit={graph_hit}: {graph_data.get('answer', '')[:80]}")
            print(f"  VectorRAG ({vector_ms:.0f}ms) hit={vector_hit}: {vector_data.get('answer', '')[:80]}")

            results.append(CaseResult(
                question=case["question"],
                expected_keywords=case["expected_keywords"],
                graph_answer=graph_data.get("answer", ""),
                graph_success=graph_data.get("success", False),
                graph_hops=graph_data.get("hops_count", 0),
                graph_latency_ms=round(graph_ms, 1),
                graph_keyword_hit=graph_hit,
                vector_answer=vector_data.get("answer", ""),
                vector_success=vector_data.get("success", False),
                vector_latency_ms=round(vector_ms, 1),
                vector_keyword_hit=vector_hit,
            ))

    n = len(results)
    graph_wins = sum(1 for r in results if r.graph_keyword_hit and not r.vector_keyword_hit)
    vector_wins = sum(1 for r in results if r.vector_keyword_hit and not r.graph_keyword_hit)
    ties = n - graph_wins - vector_wins

    summary = EvalSummary(
        total=n,
        graph_success_rate=sum(r.graph_success for r in results) / n,
        graph_keyword_accuracy=sum(r.graph_keyword_hit for r in results) / n,
        graph_avg_latency_ms=sum(r.graph_latency_ms for r in results) / n,
        vector_success_rate=sum(r.vector_success for r in results) / n,
        vector_keyword_accuracy=sum(r.vector_keyword_hit for r in results) / n,
        vector_avg_latency_ms=sum(r.vector_latency_ms for r in results) / n,
        graph_wins=graph_wins,
        vector_wins=vector_wins,
        ties=ties,
    )

    return results, summary


def print_summary(summary: EvalSummary) -> None:
    print("\n" + "=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)
    print(f"{'Metric':<30} {'GraphRAG':>12} {'VectorRAG':>12}")
    print("-" * 60)
    print(f"{'Success rate':<30} {summary.graph_success_rate:>11.0%} {summary.vector_success_rate:>11.0%}")
    print(f"{'Keyword accuracy':<30} {summary.graph_keyword_accuracy:>11.0%} {summary.vector_keyword_accuracy:>11.0%}")
    print(f"{'Avg latency (ms)':<30} {summary.graph_avg_latency_ms:>11.0f} {summary.vector_avg_latency_ms:>11.0f}")
    print("-" * 60)
    print(f"GraphRAG wins: {summary.graph_wins}  |  VectorRAG wins: {summary.vector_wins}  |  Ties: {summary.ties}")
    print("=" * 60)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000", help="Backend API base URL")
    parser.add_argument("--output", default="eval_results.json", help="Output JSON file")
    args = parser.parse_args()

    print(f"Running evaluation against {args.api} ...")
    results, summary = await run_eval(args.api)
    print_summary(summary)

    output = {"summary": asdict(summary), "cases": [asdict(r) for r in results]}
    with open(args.output, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to {args.output}")


if __name__ == "__main__":
    asyncio.run(main())
