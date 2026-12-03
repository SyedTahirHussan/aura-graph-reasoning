#!/usr/bin/env python3
"""
AURA end-to-end demonstration (command line).

Builds the knowledge graph from the corpus, then runs a scripted set of natural
language questions through the graph-grounded reasoning engine, printing each
answer with its provenance and temporal validity. Finally prints the full
consistency audit.

    python demo.py            # scripted walkthrough
    python demo.py "your question here"   # ask a single question
"""

from __future__ import annotations

import argparse
import textwrap

from aura.consistency import run_all_checks
from aura.ingest import build_graph
from aura.llm import TemplateAdapter, default_adapter
from aura.reasoning import ReasoningEngine

WALKTHROUGH = [
    "What is the current rated discharge pressure of pump P-101?",
    "What was the rated discharge pressure of P-101 as of 2023-04-30?",
    "What maintenance has been performed on P-101?",
    "Which documents are affected if I change pump P-101?",
    "Is the startup procedure for Pump Station A current?",
    "Are there any inconsistencies for Pump Station A?",
    "Where is P-101 located in the hierarchy?",
]

CYAN = "\033[96m"
YELL = "\033[93m"
GREY = "\033[90m"
BOLD = "\033[1m"
RST = "\033[0m"


def _wrap(text: str, indent: str = "     ") -> str:
    return "\n".join(
        textwrap.fill(line, width=92, subsequent_indent=indent,
                      initial_indent=indent)
        for line in text.split("\n")
    )


def show(engine: ReasoningEngine, question: str) -> None:
    ans = engine.answer(question)
    print(f"\n{BOLD}{CYAN}Q ▸ {question}{RST}")
    print(f"{GREY}   intent: {ans.intent}  |  reasoning via: {ans.adapter}{RST}")
    print(f"{BOLD}A ▸{RST}")
    print(_wrap(ans.answer))
    if ans.citations:
        print(f"{YELL}   Provenance:{RST}")
        for c in ans.citations:
            print(f"     • [{c['id']}] {c['title']} "
                  f"(valid {c['valid_from']} → {c['valid_to']})")
    if ans.temporal_notes:
        print(f"{YELL}   Temporal validity:{RST}")
        for t in ans.temporal_notes:
            print(_wrap(f"• {t}", indent="       "))
    if ans.subgraph_nodes:
        print(f"{GREY}   grounded on subgraph: "
              f"{', '.join(ans.subgraph_nodes)}{RST}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use the local template even when an API key is set.")
    parser.add_argument("question", nargs="*", help="An English question; omit it for the walkthrough.")
    args = parser.parse_args()
    graph = build_graph()
    engine = ReasoningEngine(graph, adapter=TemplateAdapter() if args.offline else default_adapter())

    print(f"{BOLD}AURA — Asset-document Unified Reasoning Architecture{RST}")
    print(f"{GREY}Graph-grounded reasoning over a utility asset-document network{RST}")
    stats = graph.stats()
    print(f"{GREY}Knowledge graph: {stats['nodes']} nodes, {stats['edges']} edges "
          f"— {stats['nodes_by_type']}{RST}")
    print(f"{GREY}Reasoning adapter: {engine.adapter.name}{RST}")

    if args.question:
        show(engine, " ".join(args.question))
        return

    for q in WALKTHROUGH:
        show(engine, q)

    print(f"\n{BOLD}{'=' * 70}{RST}")
    print(f"{BOLD}Full consistency audit (all assets){RST}")
    findings = run_all_checks(graph)
    print(f"{GREY}{len(findings)} finding(s) detected{RST}")
    for f in findings:
        tag = {"high": "\033[91m", "medium": "\033[93m", "low": "\033[92m"}[
            f.severity.value
        ]
        print(f"\n{tag}[{f.severity.value.upper()}] {f.kind}{RST}  {BOLD}{f.summary}{RST}")
        print(_wrap(f.detail))
        print(f"{GREY}     nodes: {', '.join(f.nodes)}{RST}")


if __name__ == "__main__":
    main()
