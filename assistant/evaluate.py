"""Score the assistant on assistant/questions.yaml.

    python -m assistant.evaluate --reference-only   check the reference SQL (free)
    python -m assistant.evaluate                    ask the model every question (needs Ollama)

A query is right when it returns the same rows as the reference. Column
names and the order of rows and columns do not matter. Numbers may differ by 0.1%.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime
from itertools import permutations
from pathlib import Path

import pandas as pd
import yaml

from assistant import guard
from pipeline.store import connect

HERE = Path(__file__).resolve().parent


def load_questions() -> list[dict]:
    return yaml.safe_load((HERE / "questions.yaml").read_text())


def _same_value(a: object, b: object) -> bool:
    if a is None or b is None:
        return a is b
    if isinstance(a, (datetime, pd.Timestamp)):
        a = a.date()
    if isinstance(b, (datetime, pd.Timestamp)):
        b = b.date()
    if isinstance(a, (str, date)) or isinstance(b, (str, date)):
        return a == b
    return math.isclose(float(a), float(b), rel_tol=1e-3)


def same_answer(expected: pd.DataFrame, actual: pd.DataFrame) -> bool:
    """True when some matching of columns makes the two results the same set of rows."""
    if expected.shape != actual.shape:
        return False

    def rows_match(order: tuple[int, ...]) -> bool:
        left = [tuple(row) for row in expected.itertuples(index=False)]
        right = [tuple(row[i] for i in order) for row in actual.itertuples(index=False)]
        for row in left:
            hit = next(
                (r for r in right if all(_same_value(a, b) for a, b in zip(row, r, strict=True))),
                None,
            )
            if hit is None:
                return False
            right.remove(hit)
        return True

    return any(rows_match(order) for order in permutations(range(expected.shape[1])))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-only", action="store_true")
    args = parser.parse_args()

    con = connect()
    guard.lock(con)
    questions = load_questions()

    if args.reference_only:
        for item in questions:
            if item.get("answerable", True):
                rows = guard.run(con, item["sql"]).rows
                print(f"{len(rows):>3} rows  {item['question']}")
        return

    import ollama

    from assistant.ask import MODEL, AssistantError, ask

    client = ollama.Client()
    report = []
    for item in questions:
        should_answer = item.get("answerable", True)
        try:
            answer = ask(item["question"], con, client)
        except AssistantError as error:
            passed, detail = False, str(error)
        else:
            detail = answer.sql or answer.explanation
            if should_answer:
                expected = guard.run(con, item["sql"]).rows
                passed = answer.rows is not None and same_answer(expected, answer.rows)
            else:
                passed = answer.rows is None
        report.append({"question": item["question"], "passed": passed, "detail": detail})
        print(f"{'pass' if passed else 'FAIL'}  {item['question']}")

    passed = sum(r["passed"] for r in report)
    print(f"\n{passed} of {len(report)} correct with {MODEL}")
    output = {"model": MODEL, "passed": passed, "total": len(report), "questions": report}
    (HERE / "eval_results.json").write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    main()
