"""Compare a lexical baseline with local mock-vector retrieval on a small golden set."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

from app.services.mock_vectors import embed_mock_text

TOP_K = 3
VECTOR_DIMENSIONS = 1536
_WORD_RE = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True)
class Passage:
    id: str
    text: str
    relevant: bool


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    question: str
    passages: list[Passage]


def load_cases(path: Path) -> list[EvalCase]:
    cases: list[EvalCase] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        case = EvalCase(
            case_id=raw["case_id"],
            question=raw["question"],
            passages=[Passage(**passage) for passage in raw["passages"]],
        )
        if not case.case_id or not case.question or not case.passages:
            raise ValueError("Evaluation cases need an id, a question, and passages.")
        if not any(passage.relevant for passage in case.passages):
            raise ValueError(f"Evaluation case {case.case_id} has no relevant passage.")
        cases.append(case)
    if not cases:
        raise ValueError("The evaluation set is empty.")
    return cases


def lexical_rank(case: EvalCase) -> list[str]:
    question_terms = {term.casefold() for term in _WORD_RE.findall(case.question)}
    ranked = sorted(
        case.passages,
        key=lambda passage: (
            -len(question_terms & {term.casefold() for term in _WORD_RE.findall(passage.text)}),
            passage.id,
        ),
    )
    return [passage.id for passage in ranked]


def vector_rank(case: EvalCase) -> list[str]:
    query = embed_mock_text(case.question, VECTOR_DIMENSIONS)
    scored = [
        (
            passage,
            sum(
                left * right
                for left, right in zip(
                    query, embed_mock_text(passage.text, VECTOR_DIMENSIONS), strict=True
                )
            ),
        )
        for passage in case.passages
    ]
    scored.sort(key=lambda item: (-item[1], item[0].id))
    return [passage.id for passage, _ in scored]


def metrics(cases: list[EvalCase], rankings: dict[str, list[str]]) -> dict[str, float | int]:
    hits = 0
    reciprocal_ranks: list[float] = []
    for case in cases:
        relevant_ids = {passage.id for passage in case.passages if passage.relevant}
        top_results = rankings[case.case_id][:TOP_K]
        hits += int(bool(relevant_ids.intersection(top_results)))
        first_rank = next(
            (
                rank
                for rank, passage_id in enumerate(rankings[case.case_id], 1)
                if passage_id in relevant_ids
            ),
            None,
        )
        reciprocal_ranks.append(0.0 if first_rank is None else 1.0 / first_rank)
    return {
        "cases": len(cases),
        "recall_at_3": hits / len(cases),
        "mrr": sum(reciprocal_ranks) / len(reciprocal_ranks),
    }


def evaluate(cases: list[EvalCase]) -> dict[str, object]:
    lexical_rankings = {case.case_id: lexical_rank(case) for case in cases}
    vector_rankings = {case.case_id: vector_rank(case) for case in cases}
    return {
        "dataset": "golden_dev.jsonl",
        "top_k": TOP_K,
        "embedding_provider": "mock",
        "metrics": {
            "lexical_baseline": metrics(cases, lexical_rankings),
            "mock_vector": metrics(cases, vector_rankings),
        },
        "rankings": {
            case.case_id: {
                "lexical": lexical_rankings[case.case_id],
                "vector": vector_rankings[case.case_id],
            }
            for case in cases
        },
        "scope": "Synthetic sample only; no production quality or generation claim.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", type=Path, default=Path("evals/golden_dev.jsonl"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = evaluate(load_cases(args.set))
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
