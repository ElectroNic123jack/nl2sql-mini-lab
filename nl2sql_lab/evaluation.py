"""Compare executed results, without a model grading its own answer."""

import json
from collections import Counter
from datetime import datetime, timezone

from .database import DATA_DIR, QueryError, query


def load_cases() -> list[dict]:
    return json.loads((DATA_DIR / "cases.json").read_text(encoding="utf-8"))


def compare_rows(actual: list, expected: list, *, ordered: bool = False) -> bool:
    """Ignore column aliases and (by default) row order, while retaining duplicates."""
    left = [tuple(row) for row in actual]
    right = [tuple(row) for row in expected]
    return left == right if ordered else Counter(left) == Counter(right)


def evaluate(database, predictions: dict, *, source: str, cases=None, generation_errors=None) -> dict:
    cases = load_cases() if cases is None else cases
    generation_errors = generation_errors or {}
    results = []
    for case in cases:
        sql = predictions.get(case["id"])
        item = {"id": case["id"], "question": case["question"], "sql": sql, "expected": case["expected"]}
        if case["id"] in generation_errors:
            item.update(status="generation_error", error=generation_errors[case["id"]])
        elif not sql:
            item["status"] = "missing"
        else:
            try:
                actual = query(database, sql).values.tolist()
                correct = compare_rows(actual, case["expected"], ordered=case.get("ordered", False))
                item.update(status="correct" if correct else "wrong_result", actual=actual)
            except (QueryError, ValueError) as error:
                item.update(status="sql_error", error=str(error))
        results.append(item)
    total = len(results)
    correct = sum(row["status"] == "correct" for row in results)
    return {
        "dataset": "synthetic-phone-orders-v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "metric": "executed-result match on this fixed synthetic dataset; not general SQL equivalence",
        "total": total,
        "correct": correct,
        "accuracy": correct / total if total else 0.0,
        "status_counts": dict(Counter(row["status"] for row in results)),
        "results": results,
    }
