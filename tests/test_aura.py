"""Tests for AURA — verify each core contribution actually holds."""

from datetime import date

import pytest

from aura.consistency import run_all_checks
from aura.ingest import build_graph, extract_fields
from aura.reasoning import ReasoningEngine, classify
from aura.schema import EdgeType, NodeType


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def engine(graph):
    return ReasoningEngine(graph)


# --- ingestion / schema -----------------------------------------------------
def test_graph_builds(graph):
    stats = graph.stats()
    assert stats["nodes"] > 15
    assert stats["edges"] > 15
    assert stats["nodes_by_type"]["Asset"] == 7


def test_field_extraction():
    fields = extract_fields("Rated discharge pressure: 6.0 bar.\nPump model: Grundfos HS-250.")
    assert fields["rated_discharge_pressure"] == (6.0, "bar")
    assert fields["pump_model"][0] == "Grundfos Hs-250"


def test_asset_hierarchy(graph):
    ancestors = graph.ancestors("P-101")
    ids = [a.id for a in ancestors]
    assert ids == ["PS-A", "WTW-001"]  # walks up to the site root


def test_supersession_chain(graph):
    assert graph.is_superseded("SPEC-P101-v1")
    assert graph.current_version("SPEC-P101-v1").id == "SPEC-P101-v2"
    assert not graph.is_superseded("SPEC-P101-v2")


def test_temporal_validity(graph):
    v1 = graph.node("SPEC-P101-v1")
    assert not v1.is_current()                         # retired in 2023
    assert v1.is_current(as_of=date(2020, 1, 1))       # was current in 2020
    assert graph.node("SPEC-P101-v2").is_current()


# --- reasoning: grounding + provenance + temporal validity ------------------
def test_intent_classification():
    assert classify("what is the rated pressure of P-101") == "spec"
    assert classify("what maintenance was performed on P-101") == "maintenance"
    assert classify("what is affected if I replace P-101") == "impact"
    assert classify("are there any inconsistencies") == "consistency"
    assert classify("is the startup procedure current") == "procedure"


def test_spec_answer_uses_current_version(engine):
    ans = engine.answer("What is the current rated discharge pressure of P-101?")
    assert "6.0" in ans.answer            # v2 value, not v1's 5.5
    assert "5.5" not in ans.answer.split("Temporal")[0]
    assert any(c["id"] == "SPEC-P101-v2" for c in ans.citations)  # provenance
    assert ans.temporal_notes                                     # supersession noted


def test_impact_propagation(engine):
    ans = engine.answer("Which documents are affected if I change P-101?")
    ids = {c["id"] for c in ans.citations}
    # direct spec + transitive dependents (procedure & regulatory filing)
    assert "SPEC-P101-v2" in ids or "SPEC-P101-v1" in ids
    assert "PROC-STARTUP-PSA" in ids
    assert "REG-FILING-2022" in ids


def test_procedure_currency_flags_stale(engine):
    ans = engine.answer("Is the startup procedure for Pump Station A current?")
    assert "not current" in ans.answer.lower()
    assert "SPEC-P101-v2" in ans.answer  # tells you the correct version


def test_maintenance_history(engine):
    ans = engine.answer("What maintenance has been performed on P-101?")
    assert "2023" in ans.answer and "2019" in ans.answer


# --- consistency engine -----------------------------------------------------
def test_detects_stale_reference(graph):
    kinds = {f.kind for f in run_all_checks(graph)}
    assert "STALE_REFERENCE" in kinds


def test_detects_value_contradiction(graph):
    findings = run_all_checks(graph)
    assert any(f.kind == "VALUE_CONTRADICTION" for f in findings)


def test_detects_telemetry_drift(graph):
    findings = run_all_checks(graph)
    drift = [f for f in findings if f.kind == "TELEMETRY_DRIFT"]
    assert drift
    assert any("P-101" in f.summary for f in drift)  # 6.3 > 6.0 bar


def test_scoped_consistency(graph):
    findings = run_all_checks(graph, asset_scope="M-301")
    # M-301 is within limits — no drift for it
    assert all(f.asset != "P-101" for f in findings)
