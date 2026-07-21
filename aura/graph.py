"""
KnowledgeGraph — the in-memory property graph that holds the asset-document network.

Wraps ``networkx.MultiDiGraph`` (a directed graph that allows multiple typed edges
between the same pair of nodes) and adds:

    * schema-typed add/query helpers
    * temporal-aware neighbour lookups (only follow edges valid `as_of` a date)
    * the traversal primitives the reasoning and consistency engines build on

Keeping traversal in one small, well-bounded module means the reasoning engine
never touches networkx directly — it asks the graph questions in domain terms
("what documents describe this asset, as of today?").
"""

from __future__ import annotations

from datetime import date
from typing import Iterable, Optional

import networkx as nx

from .schema import Edge, EdgeType, Node, NodeType


class KnowledgeGraph:
    def __init__(self) -> None:
        self._g = nx.MultiDiGraph()

    # ---------------------------------------------------------------- build --
    def add_node(self, node: Node) -> None:
        self._g.add_node(node.id, data=node)

    def add_edge(self, edge: Edge) -> None:
        self._g.add_edge(edge.source, edge.target, key=edge.type.value, data=edge)

    # --------------------------------------------------------------- access --
    def node(self, node_id: str) -> Node:
        return self._g.nodes[node_id]["data"]

    def has_node(self, node_id: str) -> bool:
        return self._g.has_node(node_id)

    def nodes(self, node_type: Optional[NodeType] = None) -> list[Node]:
        out = [d["data"] for _, d in self._g.nodes(data=True)]
        if node_type is not None:
            out = [n for n in out if n.type == node_type]
        return out

    def edges(self, edge_type: Optional[EdgeType] = None) -> list[Edge]:
        out = [d["data"] for _, _, d in self._g.edges(data=True)]
        if edge_type is not None:
            out = [e for e in out if e.type == edge_type]
        return out

    # ------------------------------------------------------------ traversal --
    def out_edges(
        self,
        node_id: str,
        edge_type: Optional[EdgeType] = None,
        as_of: Optional[date] = None,
    ) -> list[Edge]:
        """Outgoing edges from ``node_id``, optionally filtered by type/time."""
        result = []
        for _, _, d in self._g.out_edges(node_id, data=True):
            edge: Edge = d["data"]
            if edge_type is not None and edge.type != edge_type:
                continue
            if as_of is not None and not edge.is_current(as_of):
                continue
            result.append(edge)
        return result

    def in_edges(
        self,
        node_id: str,
        edge_type: Optional[EdgeType] = None,
        as_of: Optional[date] = None,
    ) -> list[Edge]:
        """Incoming edges to ``node_id``, optionally filtered by type/time."""
        result = []
        for _, _, d in self._g.in_edges(node_id, data=True):
            edge: Edge = d["data"]
            if edge_type is not None and edge.type != edge_type:
                continue
            if as_of is not None and not edge.is_current(as_of):
                continue
            result.append(edge)
        return result

    def neighbours(
        self,
        node_id: str,
        edge_type: EdgeType,
        direction: str = "out",
        as_of: Optional[date] = None,
    ) -> list[Node]:
        """Nodes reachable from ``node_id`` over one ``edge_type`` hop."""
        edges = (
            self.out_edges(node_id, edge_type, as_of)
            if direction == "out"
            else self.in_edges(node_id, edge_type, as_of)
        )
        ids = [e.target if direction == "out" else e.source for e in edges]
        return [self.node(i) for i in ids]

    # ------------------------------------------------- higher-level queries --
    def ancestors(self, asset_id: str) -> list[Node]:
        """Walk PART_OF edges up to the site root (asset hierarchy)."""
        chain: list[Node] = []
        current = asset_id
        seen = set()
        while True:
            parents = self.neighbours(current, EdgeType.PART_OF, direction="out")
            if not parents or parents[0].id in seen:
                break
            seen.add(parents[0].id)
            chain.append(parents[0])
            current = parents[0].id
        return chain

    def descendants(self, asset_id: str) -> list[Node]:
        """All assets below ``asset_id`` in the hierarchy (BFS over PART_OF)."""
        out: list[Node] = []
        frontier = [asset_id]
        seen = set()
        while frontier:
            nxt = []
            for aid in frontier:
                for child in self.neighbours(aid, EdgeType.PART_OF, direction="in"):
                    if child.id not in seen:
                        seen.add(child.id)
                        out.append(child)
                        nxt.append(child.id)
            frontier = nxt
        return out

    def documents_for_asset(
        self, asset_id: str, as_of: Optional[date] = None
    ) -> list[Node]:
        """Documents whose DESCRIBES edge points at this asset."""
        return self.neighbours(
            asset_id, EdgeType.DESCRIBES, direction="in", as_of=as_of
        )

    def maintenance_for_asset(self, asset_id: str) -> list[Node]:
        events = self.neighbours(asset_id, EdgeType.PERFORMED_ON, direction="in")
        return sorted(events, key=lambda n: n.valid_from)

    def superseding_chain(self, doc_id: str) -> list[Node]:
        """Follow SUPERSEDES to find the most current version of a document."""
        chain: list[Node] = []
        current = doc_id
        seen = set()
        while True:
            newer = self.neighbours(current, EdgeType.SUPERSEDES, direction="in")
            if not newer or newer[0].id in seen:
                break
            seen.add(newer[0].id)
            chain.append(newer[0])
            current = newer[0].id
        return chain

    def current_version(self, doc_id: str) -> Node:
        """Return the newest version in a document's provenance chain."""
        chain = self.superseding_chain(doc_id)
        return chain[-1] if chain else self.node(doc_id)

    def is_superseded(self, doc_id: str) -> bool:
        return len(self.superseding_chain(doc_id)) > 0

    def impact_set(self, asset_id: str) -> list[Node]:
        """
        Everything that would need review if this asset changed:
        documents that DESCRIBE it, plus documents that DEPEND_ON those,
        transitively. This answers the paper's question of how a change in one
        part of the network 'propagates through its associated knowledge base'.
        """
        impacted: dict[str, Node] = {}
        # direct documentation
        seeds = self.documents_for_asset(asset_id)
        frontier = []
        for d in seeds:
            impacted[d.id] = d
            frontier.append(d.id)
        # transitive dependents (documents that depend on an impacted document)
        while frontier:
            nxt = []
            for did in frontier:
                for dependent in self.neighbours(
                    did, EdgeType.DEPENDS_ON, direction="in"
                ):
                    if dependent.id not in impacted:
                        impacted[dependent.id] = dependent
                        nxt.append(dependent.id)
            frontier = nxt
        return list(impacted.values())

    # ----------------------------------------------------------- introspect --
    def stats(self) -> dict:
        by_type: dict[str, int] = {}
        for n in self.nodes():
            by_type[n.type.value] = by_type.get(n.type.value, 0) + 1
        edge_by_type: dict[str, int] = {}
        for e in self.edges():
            edge_by_type[e.type.value] = edge_by_type.get(e.type.value, 0) + 1
        return {
            "nodes": self._g.number_of_nodes(),
            "edges": self._g.number_of_edges(),
            "nodes_by_type": by_type,
            "edges_by_type": edge_by_type,
        }

    def as_networkx(self) -> nx.MultiDiGraph:
        return self._g

    def all_node_ids(self) -> Iterable[str]:
        return list(self._g.nodes())
