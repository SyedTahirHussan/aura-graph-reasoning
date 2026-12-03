import json
import subprocess
import sys

import pytest

from aura.evaluate import DEFAULT_CASES, evaluate, load_cases
from aura.ingest import build_graph
from aura.reasoning import ReasoningEngine


@pytest.fixture(scope="module")
def engine():
    return ReasoningEngine(build_graph())


def test_acceptance_suite(engine):
    report = evaluate(load_cases(DEFAULT_CASES), engine)
    assert report["groups"] == {
        "cited_answer": {"passed": 7, "total": 7},
        "withhold": {"passed": 5, "total": 5},
    }


def test_previous_revision_has_no_future_provenance(engine):
    answer = engine.answer("What was the pressure for P-101 as of 2023-04-30?")
    assert [c["id"] for c in answer.citations] == ["SPEC-P101-v1"]
    assert "SPEC-P101-v2" not in answer.subgraph_nodes
    assert "6.0 bar" not in answer.answer


@pytest.mark.parametrize("suffix", ["as of tomorrow", "as of", "as of 2023-05-01 as of 2024-01-01"])
def test_malformed_date_requests_need_clarification(engine, suffix):
    answer = engine.answer(f"What is the pressure for P-101 {suffix}?")
    assert not answer.citations
    assert "YYYY-MM-DD" in answer.answer


def test_date_does_not_silently_apply_to_other_intents(engine):
    answer = engine.answer("What maintenance was performed on P-101 as of 2020-01-01?")
    assert not answer.citations
    assert "specifications only" in answer.answer


def test_missing_inspection_as_of_date(engine):
    answer = engine.answer("What was the vibration of P-101 as of 2023-05-01?")
    assert not answer.citations
    assert "4.2" not in answer.answer


def test_compact_id_alias_and_longer_unknown_id(engine):
    assert engine.resolve_entities("Compare P101 and P1011.") == ["P-101"]
    assert engine.resolve_entities("Refer to SPEC-P101-v2.") == ["SPEC-P101-v2"]


@pytest.mark.parametrize("bad_cases", [[], [{}], [{"id": "x", "question": "q", "expected": {}}]])
def test_rejects_invalid_case_files(tmp_path, bad_cases):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(bad_cases))
    with pytest.raises(ValueError):
        load_cases(path)


def test_cli_failure_exposes_wrong_source(tmp_path):
    cases = load_cases(DEFAULT_CASES)[:1]
    cases[0]["expected"]["source"] = "SPEC-P101-v1"
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases))
    result = subprocess.run(
        [sys.executable, "-m", "aura.evaluate", "--cases", str(path), "--json"],
        capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["cases"][0]["sources"] == ["SPEC-P101-v2"]
