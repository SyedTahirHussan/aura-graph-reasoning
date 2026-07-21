"""
Graph-grounded reasoning engine — the THIRD core contribution.

Natural-language question
        -> intent classification + entity resolution
        -> structured retrieval over the knowledge graph
        -> GroundedContext (facts + provenance + temporal validity)
        -> LLMAdapter renders the answer

The graph does the retrieval and supplies provenance; the language layer only
ever sees grounded, citation-tagged evidence. That separation is what gives every
answer explicit provenance and temporal validity — the properties plain RAG lacks.

The engine is intentionally small and rule-based for transparency; each intent is
one method you can read end to end. Swapping the intent classifier for an LLM
router would not change the retrieval or grounding contract.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from .consistency import run_all_checks
from .graph import KnowledgeGraph
from .llm import GroundedContext, LLMAdapter, TemplateAdapter
from .schema import EdgeType, NodeType


@dataclass
class Answer:
    question: str
    intent: str
    answer: str
    citations: list[dict] = field(default_factory=list)
    temporal_notes: list[str] = field(default_factory=list)
    subgraph_nodes: list[str] = field(default_factory=list)  # for visualisation
    subgraph_edges: list[tuple] = field(default_factory=list)
    adapter: str = ""

    def as_dict(self) -> dict:
        return {
            "question": self.question,
            "intent": self.intent,
            "answer": self.answer,
            "citations": self.citations,
            "temporal_notes": self.temporal_notes,
            "subgraph_nodes": self.subgraph_nodes,
        }


# --------------------------------------------------------------------------- #
# Intent detection — small, transparent keyword rules
# --------------------------------------------------------------------------- #
_INTENTS = [
    ("consistency", r"\b(inconsist\w*|conflict\w*|contradict\w*|stale|out ?of ?date|drift\w*|wrong|problem\w*)"),
    ("impact", r"\b(impact\w*|affect\w*|depend\w*|propagat\w*|change\w*|replace\w*|if i|knock-on)"),
    ("maintenance", r"\b(maintenance|repair\w*|serviced|history|work done|performed)"),
    ("procedure", r"\b(procedure|sop|start-?up|startup|backwash|how do i operate)"),
    ("hierarchy", r"\b(part of|belongs?|contains?|where is|located|children|hierarchy)"),
    ("spec", r"\b(pressure|model|flow|rated|spec|specification|maximum|vibration|value)"),
]


def classify(question: str) -> str:
    q = question.lower()
    for intent, pat in _INTENTS:
        if re.search(pat, q):
            return intent
    return "spec"  # sensible default: look something up


class ReasoningEngine:
    def __init__(
        self, graph: KnowledgeGraph, adapter: Optional[LLMAdapter] = None
    ) -> None:
        self.g = graph
        self.adapter = adapter or TemplateAdapter()
        self._alias = self._build_alias_index()

    # -------------------------------------------------- entity resolution --
    def _build_alias_index(self) -> dict[str, str]:
        idx: dict[str, str] = {}
        for n in self.g.nodes():
            idx[n.id.lower()] = n.id
            idx[n.label.lower()] = n.id
            # e.g. "P-101", "p101", "pump p-101"
            bare = n.id.replace("-", "").lower()
            idx[bare] = n.id
        return idx

    def resolve_entities(self, question: str) -> list[str]:
        q = question.lower()
        hits: list[str] = []
        # match longest labels first to prefer "pump station a" over "pump"
        for key in sorted(self._alias, key=len, reverse=True):
            if len(key) < 3:
                continue
            if key in q and self._alias[key] not in hits:
                # avoid substring collisions like matching "p-101" inside id
                hits.append(self._alias[key])
        # keep only assets for most intents; documents matched by explicit id
        return hits

    def _first_asset(self, entities: list[str]) -> Optional[str]:
        for e in entities:
            if self.g.has_node(e) and self.g.node(e).type == NodeType.ASSET:
                return e
        return None

    # ----------------------------------------------------------- dispatch --
    def answer(self, question: str) -> Answer:
        intent = classify(question)
        entities = self.resolve_entities(question)
        handler = {
            "spec": self._answer_spec,
            "maintenance": self._answer_maintenance,
            "impact": self._answer_impact,
            "consistency": self._answer_consistency,
            "procedure": self._answer_procedure,
            "hierarchy": self._answer_hierarchy,
        }[intent]
        return handler(question, entities, intent)

    def _render(
        self,
        question: str,
        intent: str,
        ctx: GroundedContext,
        nodes: list[str],
        edges: list[tuple],
    ) -> Answer:
        text = self.adapter.generate(question, ctx)
        return Answer(
            question=question,
            intent=intent,
            answer=text,
            citations=ctx.citations,
            temporal_notes=ctx.temporal_notes,
            subgraph_nodes=list(dict.fromkeys(nodes)),
            subgraph_edges=edges,
            adapter=self.adapter.name,
        )

    def _cite(self, doc_id: str) -> dict:
        n = self.g.node(doc_id)
        return {
            "id": doc_id,
            "title": n.label,
            "valid_from": str(n.valid_from),
            "valid_to": str(n.valid_to) if n.valid_to else "current",
        }

    # ------------------------------------------------------------- spec Q --
    def _answer_spec(self, question, entities, intent) -> Answer:
        asset = self._first_asset(entities)
        ctx = GroundedContext()
        nodes: list[str] = []
        edges: list[tuple] = []
        if not asset:
            ctx.facts.append("I could not identify which asset you mean.")
            return self._render(question, intent, ctx, nodes, edges)

        nodes.append(asset)
        asset_node = self.g.node(asset)
        # find the current (non-superseded) spec describing this asset
        docs = self.g.documents_for_asset(asset, as_of=date.today())
        current_specs = [
            d for d in docs
            if d.attrs.get("kind") == "specification" and not self.g.is_superseded(d.id)
        ]
        q = question.lower()
        wanted = None
        for field_name, keyword in [
            ("pump_model", "model"),
            ("rated_discharge_pressure", "pressure"),
            ("maximum_operating_pressure", "maximum"),
            ("rated_flow", "flow"),
            ("bearing_vibration", "vibration"),
        ]:
            if keyword in q:
                wanted = field_name
                break

        answered = False
        for spec in current_specs:
            nodes.append(spec.id)
            edges.append((spec.id, asset, EdgeType.DESCRIBES.value))
            fields = spec.attrs.get("fields", {})
            if wanted and wanted in fields:
                val, unit = fields[wanted]
                unit = f" {unit}" if unit else ""
                ctx.facts.append(
                    f"The current {wanted.replace('_', ' ')} of "
                    f"{asset_node.label} is {val}{unit}."
                )
                ctx.citations.append(self._cite(spec.id))
                answered = True
            elif not wanted:
                # summarise all fields
                summary = ", ".join(
                    f"{k.replace('_',' ')} = {v[0]}{(' '+v[1]) if v[1] else ''}"
                    for k, v in fields.items()
                )
                ctx.facts.append(
                    f"Current specification for {asset_node.label} ({spec.id}): "
                    f"{summary}."
                )
                ctx.citations.append(self._cite(spec.id))
                answered = True

        # provenance / temporal validity: note superseded predecessors.
        # We follow SUPERSEDES edges directly from the current spec, because a
        # retired predecessor's own DESCRIBES edge is already expired and would
        # otherwise be filtered out of `docs`.
        for spec in current_specs:
            for old in self.g.neighbours(spec.id, EdgeType.SUPERSEDES, "out"):
                nodes.append(old.id)
                edges.append((spec.id, old.id, EdgeType.SUPERSEDES.value))
                ctx.temporal_notes.append(
                    f"{spec.id} superseded {old.id} on {spec.valid_from}; "
                    f"values from {old.id} are historical."
                )

        # vibration lives in inspection reports, not specs
        if wanted == "bearing_vibration" and not answered:
            for d in docs:
                f = d.attrs.get("fields", {})
                if "bearing_vibration" in f:
                    nodes.append(d.id)
                    edges.append((d.id, asset, EdgeType.DESCRIBES.value))
                    val, unit = f["bearing_vibration"]
                    ctx.facts.append(
                        f"Latest inspection of {asset_node.label} recorded bearing "
                        f"vibration of {val} {unit}."
                    )
                    ctx.citations.append(self._cite(d.id))
                    answered = True

        if not answered:
            ctx.facts.append(
                f"No current specification field matched your question for "
                f"{asset_node.label}."
            )
        return self._render(question, intent, ctx, nodes, edges)

    # ------------------------------------------------------ maintenance Q --
    def _answer_maintenance(self, question, entities, intent) -> Answer:
        asset = self._first_asset(entities)
        ctx = GroundedContext()
        nodes: list[str] = []
        edges: list[tuple] = []
        if not asset:
            ctx.facts.append("I could not identify which asset you mean.")
            return self._render(question, intent, ctx, nodes, edges)
        nodes.append(asset)
        events = self.g.maintenance_for_asset(asset)
        if not events:
            ctx.facts.append(
                f"No maintenance events are recorded for {self.g.node(asset).label}."
            )
            return self._render(question, intent, ctx, nodes, edges)
        lines = []
        for ev in events:
            nodes.append(ev.id)
            edges.append((ev.id, asset, EdgeType.PERFORMED_ON.value))
            lines.append(f"{ev.valid_from}: {ev.label}")
            for d in self.g.neighbours(ev.id, EdgeType.DOCUMENTED_BY, "out"):
                nodes.append(d.id)
                edges.append((ev.id, d.id, EdgeType.DOCUMENTED_BY.value))
                ctx.citations.append(self._cite(d.id))
        ctx.facts.append(
            f"{self.g.node(asset).label} has {len(events)} recorded maintenance "
            f"event(s): " + "; ".join(lines) + "."
        )
        return self._render(question, intent, ctx, nodes, edges)

    # ----------------------------------------------------------- impact Q --
    def _answer_impact(self, question, entities, intent) -> Answer:
        asset = self._first_asset(entities)
        ctx = GroundedContext()
        nodes: list[str] = []
        edges: list[tuple] = []
        if not asset:
            ctx.facts.append("I could not identify which asset you mean.")
            return self._render(question, intent, ctx, nodes, edges)
        nodes.append(asset)
        impacted = self.g.impact_set(asset)
        if not impacted:
            ctx.facts.append(
                f"No documents are linked to {self.g.node(asset).label}."
            )
            return self._render(question, intent, ctx, nodes, edges)
        ids = []
        for d in impacted:
            nodes.append(d.id)
            ids.append(d.id)
            ctx.citations.append(self._cite(d.id))
            # draw the edge that made it impacted
            for e in self.g.out_edges(d.id, EdgeType.DESCRIBES):
                if e.target == asset:
                    edges.append((d.id, asset, EdgeType.DESCRIBES.value))
            for e in self.g.out_edges(d.id, EdgeType.DEPENDS_ON):
                edges.append((d.id, e.target, EdgeType.DEPENDS_ON.value))
        ctx.facts.append(
            f"Changing {self.g.node(asset).label} would require reviewing "
            f"{len(impacted)} document(s): {', '.join(ids)}. This is the set that "
            f"describes the asset plus everything that transitively depends on it."
        )
        return self._render(question, intent, ctx, nodes, edges)

    # ------------------------------------------------------ consistency Q --
    def _answer_consistency(self, question, entities, intent) -> Answer:
        asset = self._first_asset(entities)
        ctx = GroundedContext()
        nodes: list[str] = []
        edges: list[tuple] = []
        findings = run_all_checks(self.g, asset_scope=asset)
        if not findings:
            scope = self.g.node(asset).label if asset else "the network"
            ctx.facts.append(f"No consistency issues were detected for {scope}.")
            return self._render(question, intent, ctx, nodes, edges)
        lines = []
        for f in findings:
            lines.append(f"[{f.severity.value.upper()}] {f.summary}")
            nodes.extend(f.nodes)
            ctx.temporal_notes.append(f.detail)
        scope = self.g.node(asset).label if asset else "the network"
        ctx.facts.append(
            f"Found {len(findings)} consistency issue(s) affecting {scope}: "
            + "; ".join(lines) + "."
        )
        return self._render(question, intent, ctx, nodes, edges)

    # -------------------------------------------------------- procedure Q --
    def _answer_procedure(self, question, entities, intent) -> Answer:
        asset = self._first_asset(entities)
        ctx = GroundedContext()
        nodes: list[str] = []
        edges: list[tuple] = []
        procs = [
            d for d in self.g.nodes(NodeType.DOCUMENT)
            if d.attrs.get("kind") == "procedure"
        ]
        if asset:
            procs = [
                d for d in procs
                if any(
                    e.target == asset or e.target in
                    {a.id for a in self.g.ancestors(asset)}
                    for e in self.g.out_edges(d.id, EdgeType.DESCRIBES)
                )
                or any(
                    e.target == asset for e in self.g.out_edges(d.id, EdgeType.DESCRIBES)
                )
            ]
        if not procs:
            ctx.facts.append("No matching procedure was found.")
            return self._render(question, intent, ctx, nodes, edges)
        for p in procs:
            nodes.append(p.id)
            ctx.citations.append(self._cite(p.id))
            # currency check: does it depend on a superseded document?
            stale = [
                dep for dep in self.g.neighbours(p.id, EdgeType.DEPENDS_ON, "out")
                if self.g.is_superseded(dep.id)
            ]
            if stale:
                for dep in stale:
                    nodes.append(dep.id)
                    edges.append((p.id, dep.id, EdgeType.DEPENDS_ON.value))
                    newest = self.g.current_version(dep.id)
                    nodes.append(newest.id)
                    ctx.facts.append(
                        f"Procedure '{p.label}' ({p.id}) is NOT current: it "
                        f"depends on {dep.id}, superseded by {newest.id} on "
                        f"{newest.valid_from}."
                    )
                    ctx.temporal_notes.append(
                        f"Update {p.id} to reference {newest.id}."
                    )
            else:
                ctx.facts.append(
                    f"Procedure '{p.label}' ({p.id}) is current; all referenced "
                    f"documents are the latest versions."
                )
        return self._render(question, intent, ctx, nodes, edges)

    # -------------------------------------------------------- hierarchy Q --
    def _answer_hierarchy(self, question, entities, intent) -> Answer:
        asset = self._first_asset(entities)
        ctx = GroundedContext()
        nodes: list[str] = []
        edges: list[tuple] = []
        if not asset:
            ctx.facts.append("I could not identify which asset you mean.")
            return self._render(question, intent, ctx, nodes, edges)
        nodes.append(asset)
        parents = self.g.ancestors(asset)
        children = self.g.descendants(asset)
        node = self.g.node(asset)
        if parents:
            chain = " -> ".join(p.label for p in reversed(parents))
            ctx.facts.append(f"{node.label} sits within: {chain} -> {node.label}.")
            prev = asset
            for p in parents:
                nodes.append(p.id)
                edges.append((prev, p.id, EdgeType.PART_OF.value))
                prev = p.id
        if children:
            ctx.facts.append(
                f"{node.label} contains: "
                + ", ".join(c.label for c in children) + "."
            )
            for c in children:
                nodes.append(c.id)
        if not parents and not children:
            ctx.facts.append(f"{node.label} has no recorded hierarchy links.")
        return self._render(question, intent, ctx, nodes, edges)
