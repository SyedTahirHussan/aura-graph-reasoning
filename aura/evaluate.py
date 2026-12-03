"""Run a repeatable, offline acceptance check for a document lookup pilot."""

import argparse
import json
import re
import sys
from pathlib import Path

from .ingest import build_graph
from .llm import TemplateAdapter
from .reasoning import ReasoningEngine


DEFAULT_CASES = Path(__file__).with_name("pilot_cases.json")
WITHHELD = (
    "i could not identify",
    "no current specification field",
    "no matching specification",
    "no grounded evidence",
    "please ask",
    "please give",
    "date-specific lookup",
)


def load_cases(path):
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("Supply a nonempty JSON array of cases.")
    ids = set()
    for case in cases:
        if not isinstance(case, dict) or not {"id", "question", "expected"} <= case.keys():
            raise ValueError("Each case needs id, question and expected.")
        for key in ("id", "question"):
            if not isinstance(case[key], str) or not case[key].strip():
                raise ValueError(f"Case {key} must be a nonempty string.")
        if case["id"] in ids:
            raise ValueError(f"Duplicate case id: {case['id']}")
        ids.add(case["id"])
        expected = case["expected"]
        if expected is not None and (
            not isinstance(expected, dict) or
            any(not isinstance(expected.get(k), str) or not expected[k].strip()
                for k in ("text", "source"))
        ):
            raise ValueError(f"{case['id']}: expected must be null or contain text and source.")
    return cases


def evaluate(cases, engine):
    rows = []
    counts = {"cited_answer": [0, 0], "withhold": [0, 0]}
    for case in cases:
        answer = engine.answer(case["question"])
        sources = sorted({c["id"] for c in answer.citations})
        # The answer body is scored separately from prose about prior revisions.
        body = answer.answer.split("Temporal validity:", 1)[0].strip().casefold()
        expected = case["expected"]
        if expected is None:
            group = "withhold"
            passed = not sources and body.startswith(WITHHELD)
        else:
            group = "cited_answer"
            phrase = r"(?<!\w)" + re.escape(expected["text"].casefold()) + r"(?!\w)"
            passed = sources == [expected["source"]] and re.search(phrase, body) is not None
        counts[group][0] += int(passed)
        counts[group][1] += 1
        rows.append({"id": case["id"], "group": group, "passed": passed,
                     "question": case["question"], "expected": expected,
                     "answer": answer.answer, "sources": sources})
    return {"passed": sum(row["passed"] for row in rows), "total": len(rows),
            "groups": {k: {"passed": value[0], "total": value[1]} for k, value in counts.items()},
            "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--json", action="store_true", help="Print individual answers and evidence as JSON.")
    args = parser.parse_args()
    try:
        cases = load_cases(args.cases)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    report = evaluate(cases, ReasoningEngine(build_graph(), adapter=TemplateAdapter()))
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        for row in report["cases"]:
            print(f"{'PASS' if row['passed'] else 'FAIL'}  {row['id']}")
        for group, totals in report["groups"].items():
            print(f"{group}: {totals['passed']}/{totals['total']}")
        print(f"Total: {report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    sys.exit(main())
