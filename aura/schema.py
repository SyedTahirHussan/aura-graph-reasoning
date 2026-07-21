"""
AURA schema — the domain-specific graph schema for utility asset-document networks.

This module encodes the FIRST core contribution of the ARIA / CKDelta research:
a domain-specific graph database schema that explicitly represents

    * asset hierarchies          (Site -> Station -> Pump -> Valve ...)
    * maintenance event chains    (who did what, to which asset, when)
    * document provenance         (which spec supersedes which)
    * cross-document dependencies (a procedure depends on a spec)

Every node and every edge carries *temporal validity* (`valid_from` / `valid_to`).
Temporal validity is what makes it possible, later, to detect when a document no
longer reflects the current state of the asset it describes.

The schema is deliberately backend-agnostic. Here it is realised on top of an
in-memory graph (see ``aura/graph.py``), but the same node/edge vocabulary maps
directly onto a property graph in Neo4j / Cypher, which is how it would be
deployed at utility scale.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional


# --------------------------------------------------------------------------- #
# Node and edge vocabulary
# --------------------------------------------------------------------------- #
class NodeType(str, Enum):
    """The kinds of things that exist in a utility asset-document network."""

    ASSET = "Asset"                      # a physical asset (pump, valve, membrane)
    DOCUMENT = "Document"                # a piece of technical documentation
    MAINTENANCE_EVENT = "MaintenanceEvent"  # a discrete maintenance / repair action
    PROCEDURE = "Procedure"              # an operational / standard procedure
    TELEMETRY = "Telemetry"             # a digital-twin state reading (extension)


class EdgeType(str, Enum):
    """Typed relationships. The relationship IS the contribution — see module doc."""

    PART_OF = "PART_OF"          # asset  -> parent asset     (asset hierarchy)
    DESCRIBES = "DESCRIBES"      # document -> asset          (documentation link)
    SUPERSEDES = "SUPERSEDES"    # document -> document       (provenance chain)
    DEPENDS_ON = "DEPENDS_ON"    # document -> document       (cross-doc dependency)
    PERFORMED_ON = "PERFORMED_ON"  # maintenance event -> asset (maintenance chain)
    DOCUMENTED_BY = "DOCUMENTED_BY"  # maintenance event -> document
    MEASURES = "MEASURES"        # telemetry -> asset         (digital twin)


# A relationship type that, when it holds, ties a document to an asset state.
# Used by the consistency engine to know which documents to re-check when an
# asset changes.
IMPACT_EDGES = (EdgeType.DESCRIBES, EdgeType.DEPENDS_ON, EdgeType.DOCUMENTED_BY)


# --------------------------------------------------------------------------- #
# Node payloads
# --------------------------------------------------------------------------- #
@dataclass
class Node:
    """Base node. All nodes are temporally bounded."""

    id: str
    type: NodeType
    label: str
    valid_from: date
    valid_to: Optional[date] = None       # None == still current
    attrs: dict = field(default_factory=dict)

    def is_current(self, as_of: Optional[date] = None) -> bool:
        """True if the node is valid at ``as_of`` (defaults to today)."""
        as_of = as_of or date.today()
        if as_of < self.valid_from:
            return False
        if self.valid_to is not None and as_of > self.valid_to:
            return False
        return True


@dataclass
class Edge:
    """A typed, temporally-bounded relationship between two nodes."""

    source: str
    target: str
    type: EdgeType
    valid_from: date
    valid_to: Optional[date] = None
    attrs: dict = field(default_factory=dict)

    def is_current(self, as_of: Optional[date] = None) -> bool:
        as_of = as_of or date.today()
        if as_of < self.valid_from:
            return False
        if self.valid_to is not None and as_of > self.valid_to:
            return False
        return True


# --------------------------------------------------------------------------- #
# Colour / styling hints for visualisation (keeps viz code declarative)
# --------------------------------------------------------------------------- #
NODE_STYLE = {
    NodeType.ASSET: {"color": "#2563eb", "shape": "box"},        # blue
    NodeType.DOCUMENT: {"color": "#16a34a", "shape": "dot"},     # green
    NodeType.MAINTENANCE_EVENT: {"color": "#ea580c", "shape": "diamond"},  # orange
    NodeType.PROCEDURE: {"color": "#7c3aed", "shape": "triangle"},  # purple
    NodeType.TELEMETRY: {"color": "#0891b2", "shape": "star"},   # cyan
}
