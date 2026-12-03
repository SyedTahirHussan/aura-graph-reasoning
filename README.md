<h1 align="center">🔗 AURA</h1>
<h3 align="center">Asset-document Unified Reasoning Architecture</h3>
<p align="center">
  <em>Graph-grounded reasoning over a utility asset–document network</em><br>
  A working demonstration of the core contribution of the<br>
  <strong>Trinity College Dublin × CKDelta — "AI Research In Action" (ARIA)</strong> PhD:<br>
  <strong>Graph-based Reasoning in Artificial Intelligence</strong>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-blue">
  <img alt="Tests" src="https://img.shields.io/badge/tests-pytest-blue">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Runs offline" src="https://img.shields.io/badge/runs-offline%20(no%20API%20key)-success">
</p>

---

## Why this exists

Utility organisations hold huge corpora of technical documentation — specifications,
maintenance records, inspection reports, procedures, regulatory filings — all tightly
coupled to physical assets. Today that documentation sits **in isolation** from the
asset hierarchies, operational states and maintenance histories it describes.

> Large Language Models and Retrieval-Augmented Generation (RAG) treat documents as
> **independent, semantically similar artefacts** — not as **nodes in a structured
> relational network**. That is a fundamental mismatch with utility asset management,
> where the *relationships* between documents, and between documents and assets, matter
> as much as the content.  — *paraphrasing the ARIA research brief*

**AURA** shows the alternative the research proposes: model the whole thing as **one
knowledge graph**, then reason over it — with **explicit provenance and temporal
validity** on every answer, and **automatic detection** of the moment documentation
stops reflecting reality.

> Built by **Syed Tahir Hussan** as a concrete demonstrator for the ARIA PhD programme
> (Prof. Gregory O'Hare, School of Computer Science & Statistics, TCD).

---

## The core contribution — mapped 1:1 to code

| # | ARIA "core contribution" | Where it lives | What it does |
|---|--------------------------|----------------|--------------|
| 1 | Domain-specific graph **schema** for asset-document networks | [`aura/schema.py`](aura/schema.py), [`aura/graph.py`](aura/graph.py) | Typed nodes & edges, **temporal validity** on both |
| 2 | Parse semi-structured docs → **knowledge graph** | [`aura/ingest.py`](aura/ingest.py) | Extracts typed facts; builds hierarchies, maintenance chains, provenance, cross-doc deps |
| 3 | **Graph-grounded LLM reasoning** w/ provenance + temporal validity | [`aura/reasoning.py`](aura/reasoning.py), [`aura/llm.py`](aura/llm.py) | NL question → grounded subgraph → cited, time-stamped answer |
| 4 | Detect maintenance ↔ spec disconnection & **document↔asset-state drift** (digital-twin extension) | [`aura/consistency.py`](aura/consistency.py) | 4 automated integrity checks over the graph |

---

## The knowledge graph

Assets (blue), documents (green), maintenance events (orange) and live telemetry (cyan)
as **one relational network** — the structure plain RAG discards.

![Knowledge graph](figures/knowledge_graph.png)

An **interactive** version is generated at [`figures/knowledge_graph.html`](figures/knowledge_graph.html)
(open in any browser — drag nodes, hover for details).

---

## The story AURA reasons about

In 2023, pump **P-101** was upgraded (Grundfos HS-200 → HS-250), raising its rated
pressure **5.5 → 6.0 bar**. A new spec, **`SPEC-P101-v2`**, was issued and *superseded*
the old one. But two documents were never reconciled, and the live asset has since
drifted past its own documentation:

![Provenance & drift](figures/provenance_chain.png)

AURA detects **all** of this automatically — every red element above is a finding.

---

## What a grounded answer looks like

```text
Q ▸ What is the current rated discharge pressure of pump P-101?
A ▸ The current rated discharge pressure of High-Lift Pump P-101 is 6.0 bar.
    Temporal validity: SPEC-P101-v2 superseded SPEC-P101-v1 on 2023-05-01;
    values from SPEC-P101-v1 are historical.
   Provenance:
     • [SPEC-P101-v2] Technical Specification — P-101 (Rev 2) (valid 2023-05-01 → current)
   grounded on subgraph: P-101, SPEC-P101-v2, SPEC-P101-v1
```

```text
Q ▸ Which documents are affected if I change pump P-101?
A ▸ Changing High-Lift Pump P-101 would require reviewing 5 document(s):
    SPEC-P101-v1, SPEC-P101-v2, INSPECT-P101-2024, PROC-STARTUP-PSA, REG-FILING-2022.
    This is the set that describes the asset plus everything that transitively
    depends on it.
```

Notice: the answer picks the **current** spec (6.0, not 5.5), **cites its source**,
**flags the superseded version**, and shows the **exact subgraph** it was built from.
That is graph-grounded reasoning, not similarity search.

---

## Automated consistency audit

AURA continuously checks whether the documentation still reflects reality — the
maintenance ↔ specification disconnection the research targets.

![Consistency dashboard](figures/consistency_dashboard.png)

```text
[HIGH] STALE_REFERENCE   : PROC-STARTUP-PSA references superseded SPEC-P101-v1
[HIGH] STALE_REFERENCE   : REG-FILING-2022 references superseded SPEC-P101-v1
[HIGH] VALUE_CONTRADICTION: PROC-STARTUP-PSA quotes 5.5 bar; current SPEC-P101-v2 states 6.0 bar
[HIGH] VALUE_CONTRADICTION: REG-FILING-2022 quotes 5.5 bar; current SPEC-P101-v2 states 6.0 bar
[HIGH] TELEMETRY_DRIFT   : P-101 live discharge_pressure 6.3 bar exceeds documented 6.0 bar
```

| Asset hierarchy | Maintenance event chain |
|---|---|
| ![hierarchy](figures/asset_hierarchy.png) | ![timeline](figures/maintenance_timeline.png) |

---

## Quick start

For a reproducible utility pilot, see the [document lookup and acceptance guide](docs/pilot.md).
It includes dated questions, reference answers, an offline evaluation command and a handover checklist for another organization.

```bash
git clone https://github.com/SyedTahirHussan/aura-graph-reasoning.git
cd aura-graph-reasoning
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1) End-to-end walkthrough on the command line (no API key needed)
python demo.py

# ask your own question
python demo.py "is the startup procedure for Pump Station A current?"

# look up the revision in effect on an earlier date, entirely on this machine
python demo.py --offline "What was the rated discharge pressure of P-101 as of 2023-04-30?"
python -m aura.evaluate

# 2) Interactive dashboard (ask questions, see the grounded subgraph live)
streamlit run app.py

# 3) Regenerate all figures
python -m aura.visualize

# 4) Run the test suite
pytest -q
```

Everything runs **offline** — the reasoning engine is deterministic and needs no
external account, so it works the moment you clone it.

---

## The interactive dashboard (`streamlit run app.py`)

Three tabs: **Ask** (type a question, see the grounded answer + the subgraph + the
provenance it used), **Knowledge graph** (explore the full network), and
**Consistency audit** (live findings, scoped to any asset).

---

## Architecture

```
corpus (semi-structured docs · maintenance · telemetry)
        │  ingest.py   parse + extract typed facts
        ▼
   KnowledgeGraph      schema.py types · temporal validity on nodes & edges
        │
   ┌────┴───────────────┬──────────────────────┐
   ▼                    ▼                       ▼
 reasoning.py       consistency.py           visualize.py
 NL → grounded       4 automated             figures + interactive
 answer + prov.      integrity checks        graph HTML
   │                                            │
   └── llm.py adapter                           │
   offline template  ⇄  pluggable Claude        │
        │                                       ▼
        ▼                                   app.py (Streamlit GUI)
   demo.py (CLI)
```

### Design principles

- **The graph is the source of truth.** Retrieval and provenance come from the graph;
  the language layer only ever sees grounded, citation-tagged evidence.
- **Temporal validity everywhere.** Nodes and edges are time-bounded, so "current",
  "superseded" and "drift" are first-class, not afterthoughts.
- **Small, single-purpose modules.** Each layer can be read, tested and swapped
  independently — swap the offline reasoner for an LLM, or the in-memory graph for
  Neo4j, without touching the others.

---

## From demo to production

Each demo component names its production substitution, so the path to scale is explicit:

| Demo | Production |
|------|-----------|
| In-memory `networkx` graph | Neo4j property graph (same schema/vocabulary) |
| Regex field extraction | LLM / NER extraction over real PDFs |
| `TemplateAdapter` (offline) | `ClaudeAdapter` — grounded LLM, evidence-only prompt |
| Synthetic telemetry | Live SCADA / IoT feed (the digital-twin extension) |

---

## Repository layout

```
aura/
  schema.py        typed nodes/edges + temporal validity          (contribution 1)
  graph.py         temporal-aware graph + traversal primitives     (contribution 1)
  ingest.py        parse semi-structured docs → graph              (contribution 2)
  data/corpus.py   synthetic Riverside Water Treatment Works corpus
  reasoning.py     NL → graph-grounded, cited, time-stamped answer (contribution 3)
  llm.py           offline + pluggable-LLM adapter layer           (contribution 3)
  consistency.py   4 automated integrity checks                    (contribution 4)
  visualize.py     figures + interactive graph HTML
app.py             Streamlit dashboard
demo.py            command-line walkthrough
tests/             reasoning and pilot regression tests
docs/specs/        design specification
figures/           generated visuals
```

---

## Author

**Syed Tahir Hussan** — AI/ML/DL researcher · MSc Software Engineering (Riphah
International University, CGPA 3.85), graduate coursework in *Generative AI & LLMs*,
*Machine Learning*, and *Research Issues in AI*.

Prepared as a research demonstrator for the ARIA *Graph-based Reasoning in AI* PhD
programme.
[Programme brief](https://www.tcd.ie/media/tcd/scss/pdfs/Graph-PhD-ARIA-AI-Research-In-Action-Revised.pdf)

## License

MIT — see [LICENSE](LICENSE).
