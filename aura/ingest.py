"""
Ingestion — parse the semi-structured corpus into the knowledge graph.

This realises the SECOND core contribution: turning unstructured / semi-structured
technical documentation into a knowledge graph that explicitly represents

    * asset hierarchies       (PART_OF edges)
    * maintenance event chains (PERFORMED_ON, DOCUMENTED_BY edges)
    * document provenance      (SUPERSEDES edges)
    * cross-document deps      (DEPENDS_ON edges)

Field extraction (``extract_fields``) pulls typed facts out of free-text document
bodies. In production this stage would be an LLM / NER extractor over real PDFs;
the downstream graph does not care how the facts were obtained, only that they
arrive as ``{field: (value, unit)}``.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Optional

from .data import corpus
from .graph import KnowledgeGraph
from .schema import Edge, EdgeType, Node, NodeType

# Patterns for the numeric facts we care about in this domain.
_FIELD_PATTERNS = {
    "rated_discharge_pressure": r"rated discharge pressure:\s*([\d.]+)\s*(bar)",
    "maximum_operating_pressure": r"maximum operating pressure:\s*([\d.]+)\s*(bar)",
    "relief_set_pressure": r"relief set pressure:\s*([\d.]+)\s*(bar)",
    "transmembrane_pressure_limit": r"transmembrane pressure limit:\s*([\d.]+)\s*(bar)",
    "rated_flow": r"rated flow:\s*([\d.]+)\s*(m3/h)",
    "bearing_vibration": r"bearing vibration:\s*([\d.]+)\s*(mm/s)",
}
_MODEL_PATTERN = r"pump model:\s*([A-Za-z0-9 \-]+)"


def extract_fields(body: str) -> dict[str, tuple]:
    """Parse a semi-structured document body into typed facts.

    Returns a mapping ``field -> (value, unit)`` for numeric fields, plus a
    ``pump_model -> (model, None)`` entry when a model is declared.
    """
    text = body.lower()
    fields: dict[str, tuple] = {}
    for name, pattern in _FIELD_PATTERNS.items():
        m = re.search(pattern, text)
        if m:
            fields[name] = (float(m.group(1)), m.group(2))
    m = re.search(_MODEL_PATTERN, text)
    if m:
        fields["pump_model"] = (m.group(1).strip().title(), None)
    return fields


def build_graph() -> KnowledgeGraph:
    """Construct the full asset-document knowledge graph from the corpus."""
    g = KnowledgeGraph()

    # 1. Assets + PART_OF hierarchy -------------------------------------------
    for aid, label, parent, commissioned, attrs in corpus.ASSETS:
        g.add_node(
            Node(
                id=aid,
                type=NodeType.ASSET,
                label=label,
                valid_from=commissioned,
                attrs=dict(attrs),
            )
        )
    for aid, label, parent, commissioned, attrs in corpus.ASSETS:
        if parent:
            g.add_edge(
                Edge(
                    source=aid,
                    target=parent,
                    type=EdgeType.PART_OF,
                    valid_from=commissioned,
                )
            )

    # 2. Documents + DESCRIBES, and extracted fields --------------------------
    for doc in corpus.DOCUMENTS:
        fields = extract_fields(doc["body"])
        g.add_node(
            Node(
                id=doc["id"],
                type=NodeType.DOCUMENT,
                label=doc["title"],
                valid_from=doc["valid_from"],
                valid_to=doc["valid_to"],
                attrs={
                    "kind": doc["kind"],
                    "body": doc["body"],
                    "fields": fields,
                },
            )
        )
    # DESCRIBES / SUPERSEDES / DEPENDS_ON edges (after all doc nodes exist)
    for doc in corpus.DOCUMENTS:
        if doc.get("describes"):
            g.add_edge(
                Edge(
                    source=doc["id"],
                    target=doc["describes"],
                    type=EdgeType.DESCRIBES,
                    valid_from=doc["valid_from"],
                    valid_to=doc["valid_to"],
                )
            )
        if doc.get("supersedes"):
            g.add_edge(
                Edge(
                    source=doc["id"],
                    target=doc["supersedes"],
                    type=EdgeType.SUPERSEDES,
                    valid_from=doc["valid_from"],
                )
            )
        for dep in doc.get("depends_on", []):
            g.add_edge(
                Edge(
                    source=doc["id"],
                    target=dep,
                    type=EdgeType.DEPENDS_ON,
                    valid_from=doc["valid_from"],
                )
            )

    # 3. Maintenance events + PERFORMED_ON / DOCUMENTED_BY --------------------
    for ev in corpus.MAINTENANCE:
        g.add_node(
            Node(
                id=ev["id"],
                type=NodeType.MAINTENANCE_EVENT,
                label=ev["title"],
                valid_from=ev["date"],
                attrs={"body": ev["body"]},
            )
        )
        g.add_edge(
            Edge(
                source=ev["id"],
                target=ev["asset"],
                type=EdgeType.PERFORMED_ON,
                valid_from=ev["date"],
            )
        )
        if ev.get("documented_by"):
            g.add_edge(
                Edge(
                    source=ev["id"],
                    target=ev["documented_by"],
                    type=EdgeType.DOCUMENTED_BY,
                    valid_from=ev["date"],
                )
            )

    # 4. Telemetry (digital-twin extension) + MEASURES -----------------------
    for t in corpus.TELEMETRY:
        g.add_node(
            Node(
                id=t["id"],
                type=NodeType.TELEMETRY,
                label=f"{t['metric']} = {t['value']} {t['unit']}",
                valid_from=t["reading_date"],
                attrs={
                    "metric": t["metric"],
                    "value": t["value"],
                    "unit": t["unit"],
                },
            )
        )
        g.add_edge(
            Edge(
                source=t["id"],
                target=t["asset"],
                type=EdgeType.MEASURES,
                valid_from=t["reading_date"],
            )
        )

    return g


# Convenience for tagging procedure-type documents.
def is_procedure(node: Node) -> bool:
    return node.type == NodeType.DOCUMENT and node.attrs.get("kind") == "procedure"
