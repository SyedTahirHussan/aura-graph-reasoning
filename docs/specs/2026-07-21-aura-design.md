# AURA — Design Specification

**Asset-document Unified Reasoning Architecture**
A working demonstration of the core contribution of the Trinity College Dublin /
CKDelta *AI Research In Action* PhD: **Graph-based Reasoning in Artificial
Intelligence** for utility asset–document networks.

Author: Syed Tahir Hussan · Date: 2026-07-21

---

## 1. Problem (from the ARIA brief)

Utility organisations hold large, heterogeneous corpora of technical
documentation — specifications, maintenance records, inspection reports,
procedures, regulatory filings — tightly coupled to physical asset networks.
Retrieval is keyword/metadata driven and documentation sits **in isolation** from
the asset hierarchies, operational states and maintenance histories it describes.

LLMs and Retrieval-Augmented Generation (RAG) treat documents as *independent,
semantically similar artefacts*, not as **nodes in a structured relational
network**. That is a fundamental mismatch with utility asset management, where the
relationships between documents — and between documents and assets — matter as
much as the content.

## 2. Core contribution demonstrated (1:1 with the brief)

| # | Brief contribution | AURA component |
|---|---|---|
| 1 | Domain-specific graph **schema** for asset-document networks | `aura/schema.py`, `aura/graph.py` |
| 2 | Parse semi-structured docs → knowledge graph (hierarchies, maintenance chains, provenance, cross-doc deps) | `aura/ingest.py`, `aura/data/corpus.py` |
| 3 | **Graph-grounded LLM reasoning** with provenance + temporal validity | `aura/reasoning.py`, `aura/llm.py` |
| 4 | Detect maintenance↔spec disconnection & document↔asset-state drift (digital-twin extension) | `aura/consistency.py` |

## 3. Architecture

```
corpus (semi-structured docs, maintenance, telemetry)
        │  ingest.py  (parse + extract typed facts)
        ▼
KnowledgeGraph  (schema.py types · temporal validity on nodes & edges)
        │
   ┌────┴───────────────┬─────────────────────┐
   ▼                    ▼                     ▼
reasoning.py       consistency.py         visualize.py
(NL → grounded     (4 automated           (figures + interactive
 answer + prov.)    integrity checks)      graph HTML)
   │                    │                     │
   └──── llm.py adapter ┘                     │
   (offline template / pluggable Claude)      │
        │                                     │
        ▼                                     ▼
   demo.py (CLI)                        app.py (Streamlit GUI)
```

## 4. Schema

**Node types:** `Asset`, `Document`, `MaintenanceEvent`, `Procedure` (a Document
kind), `Telemetry`.
**Edge types:** `PART_OF` (hierarchy), `DESCRIBES` (doc→asset), `SUPERSEDES`
(provenance), `DEPENDS_ON` (cross-doc), `PERFORMED_ON` / `DOCUMENTED_BY`
(maintenance chain), `MEASURES` (digital twin).
Every node and edge carries `valid_from` / `valid_to` — the basis for temporal
reasoning. The vocabulary maps directly onto a Neo4j property graph for scale-out.

## 5. Reasoning contract

`question → classify(intent) + resolve(entities) → retrieve subgraph →
GroundedContext(facts, citations, temporal_notes) → LLMAdapter.generate → Answer`.

The **graph performs retrieval and supplies provenance**; the language layer only
sees grounded, citation-tagged evidence. That separation is what gives every
answer explicit provenance and temporal validity — the properties plain RAG lacks.
Offline `TemplateAdapter` guarantees reproducibility; `ClaudeAdapter` shows the
real wiring.

## 6. Consistency checks

1. `STALE_REFERENCE` — live document depends on a superseded version.
2. `VALUE_CONTRADICTION` — a document quotes a value contradicting the current
   version of the spec it depends on (maintenance↔spec disconnection).
3. `TELEMETRY_DRIFT` — live asset telemetry exceeds the documented limit
   (document state vs. asset state; digital-twin extension).
4. `EXPIRED_REFERENCE` — dependency's validity window has closed.

## 7. Scenario

*Riverside Water Treatment Works.* A 2023 pump upgrade (P-101: HS-200→HS-250)
raised the rated pressure 5.5→6.0 bar and issued `SPEC-P101-v2`, superseding v1.
The cold-start procedure and a 2022 regulatory filing still reference v1 / quote
5.5 bar, and live telemetry reads 6.3 bar. AURA surfaces all of these.

## 8. Validation

`pytest tests/` — 14 tests covering ingestion, temporal validity, supersession,
each reasoning intent, and each consistency check.

## 9. Non-goals (YAGNI)

Real PDF/OCR ingestion, a production Neo4j deployment, authentication, and a
trained extraction model are out of scope for the demo — each is called out as
the natural production substitution for a demo component.
