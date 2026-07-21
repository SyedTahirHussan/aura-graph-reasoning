"""
Consistency engine — detect where the documentation no longer reflects reality.

This addresses the part of the ARIA brief about "addressing the disconnection
between maintenance history and asset specifications, while preserving document
currency and consistency", and the digital-twin extension about surfacing
"temporal inconsistencies between document state and asset state".

Four checks, each returning structured Findings with the exact nodes involved so
the UI can highlight the offending subgraph:

  1. STALE_REFERENCE  — a live document DEPENDS_ON a superseded version.
  2. VALUE_CONTRADICTION — a document quotes a maximum operating pressure that
     contradicts the current specification for the same asset
     (the maintenance <-> specification disconnection).
  3. TELEMETRY_DRIFT  — live asset telemetry exceeds the value documented in the
     current specification (document state vs. asset state).
  4. EXPIRED_REFERENCE — a live document depends on a document whose validity
     window has closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional

from .graph import KnowledgeGraph
from .schema import EdgeType, NodeType


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class Finding:
    kind: str
    severity: Severity
    summary: str
    detail: str
    nodes: list[str] = field(default_factory=list)   # node ids involved
    asset: Optional[str] = None

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "severity": self.severity.value,
            "summary": self.summary,
            "detail": self.detail,
            "nodes": self.nodes,
            "asset": self.asset,
        }


def _current_max_pressure(g: KnowledgeGraph, asset_id: str) -> Optional[tuple]:
    """Return (value, doc_id) for the current documented max operating pressure.

    Only *specification* documents define an asset's authoritative value — a
    procedure or regulatory filing merely quotes it, so those are excluded here.
    """
    for doc in g.documents_for_asset(asset_id, as_of=date.today()):
        if g.is_superseded(doc.id) or doc.attrs.get("kind") != "specification":
            continue
        fields = doc.attrs.get("fields", {})
        for key in ("maximum_operating_pressure", "rated_discharge_pressure"):
            if key in fields:
                return (fields[key][0], doc.id)
    return None


def check_stale_references(g: KnowledgeGraph) -> list[Finding]:
    findings = []
    for doc in g.nodes(NodeType.DOCUMENT):
        if not doc.is_current():
            continue
        for dep in g.neighbours(doc.id, EdgeType.DEPENDS_ON, direction="out"):
            chain = g.superseding_chain(dep.id)
            if chain:
                newest = chain[-1]
                findings.append(
                    Finding(
                        kind="STALE_REFERENCE",
                        severity=Severity.HIGH,
                        summary=f"{doc.id} references superseded {dep.id}",
                        detail=(
                            f"'{doc.label}' depends on '{dep.label}' ({dep.id}), "
                            f"which was superseded by {newest.id} on "
                            f"{newest.valid_from}. The reference should be updated."
                        ),
                        nodes=[doc.id, dep.id, newest.id],
                    )
                )
    return findings


def check_value_contradictions(g: KnowledgeGraph) -> list[Finding]:
    """Maintenance <-> specification disconnection.

    A live document that DEPENDS_ON a spec which has since been superseded, and
    which quotes a maximum operating pressure differing from the *current*
    version of that spec, is a genuine contradiction: a maintenance event
    updated the spec but the dependent document was never reconciled. Anchoring
    on the provenance chain avoids flagging unrelated specs.
    """
    findings = []
    for doc in g.nodes(NodeType.DOCUMENT):
        if not doc.is_current():
            continue
        quoted = doc.attrs.get("fields", {}).get("maximum_operating_pressure")
        if not quoted:
            continue
        for dep in g.neighbours(doc.id, EdgeType.DEPENDS_ON, "out"):
            chain = g.superseding_chain(dep.id)
            if not chain:
                continue                      # dependency is still current
            current_spec = chain[-1]
            cur = current_spec.attrs.get("fields", {}).get(
                "maximum_operating_pressure"
            ) or current_spec.attrs.get("fields", {}).get("rated_discharge_pressure")
            if cur and abs(quoted[0] - cur[0]) > 1e-9:
                asset = None
                describes = g.out_edges(doc.id, EdgeType.DESCRIBES)
                if describes:
                    asset = describes[0].target
                findings.append(
                    Finding(
                        kind="VALUE_CONTRADICTION",
                        severity=Severity.HIGH,
                        summary=(
                            f"{doc.id} quotes {quoted[0]} bar; current "
                            f"{current_spec.id} states {cur[0]} bar"
                        ),
                        detail=(
                            f"'{doc.label}' quotes a maximum operating pressure of "
                            f"{quoted[0]} bar via {dep.id}, but {dep.id} was "
                            f"superseded by {current_spec.id} ({cur[0]} bar) after "
                            f"a maintenance event. Maintenance <-> specification "
                            f"disconnection: the dependent document was never "
                            f"reconciled."
                        ),
                        nodes=[doc.id, dep.id, current_spec.id],
                        asset=asset,
                    )
                )
    return findings


def check_telemetry_drift(g: KnowledgeGraph) -> list[Finding]:
    findings = []
    for tele in g.nodes(NodeType.TELEMETRY):
        if tele.attrs.get("metric") not in (
            "discharge_pressure",
            "transmembrane_pressure",
        ):
            continue
        measured = tele.attrs["value"]
        assets = g.neighbours(tele.id, EdgeType.MEASURES, direction="out")
        if not assets:
            continue
        asset = assets[0]
        current = _current_max_pressure(g, asset.id)
        # membrane uses transmembrane limit field
        if not current:
            for doc in g.documents_for_asset(asset.id):
                f = doc.attrs.get("fields", {})
                if "transmembrane_pressure_limit" in f:
                    current = (f["transmembrane_pressure_limit"][0], doc.id)
                    break
        if not current:
            continue
        limit, doc_id = current
        if measured > limit:
            findings.append(
                Finding(
                    kind="TELEMETRY_DRIFT",
                    severity=Severity.HIGH,
                    summary=(
                        f"{asset.id} live {tele.attrs['metric']} "
                        f"{measured} {tele.attrs['unit']} exceeds documented "
                        f"{limit} bar"
                    ),
                    detail=(
                        f"Live telemetry ({tele.id}, read {tele.valid_from}) for "
                        f"{asset.label} reads {measured} {tele.attrs['unit']}, above "
                        f"the {limit} bar limit documented in {doc_id}. The asset "
                        f"state has drifted from the current documentation."
                    ),
                    nodes=[tele.id, asset.id, doc_id],
                    asset=asset.id,
                )
            )
    return findings


def check_expired_references(g: KnowledgeGraph) -> list[Finding]:
    findings = []
    for doc in g.nodes(NodeType.DOCUMENT):
        if not doc.is_current():
            continue
        for dep in g.neighbours(doc.id, EdgeType.DEPENDS_ON, direction="out"):
            if dep.valid_to is not None and dep.valid_to < date.today():
                # only report if not already covered by supersession
                if not g.is_superseded(dep.id):
                    findings.append(
                        Finding(
                            kind="EXPIRED_REFERENCE",
                            severity=Severity.MEDIUM,
                            summary=f"{doc.id} references expired {dep.id}",
                            detail=(
                                f"'{doc.label}' depends on '{dep.label}', whose "
                                f"validity ended {dep.valid_to}."
                            ),
                            nodes=[doc.id, dep.id],
                        )
                    )
    return findings


def run_all_checks(
    g: KnowledgeGraph, asset_scope: Optional[str] = None
) -> list[Finding]:
    """Run every consistency check. If ``asset_scope`` is given, keep only
    findings that touch that asset or its descendants."""
    findings: list[Finding] = []
    findings += check_stale_references(g)
    findings += check_value_contradictions(g)
    findings += check_telemetry_drift(g)
    findings += check_expired_references(g)

    if asset_scope and g.has_node(asset_scope):
        scope = {asset_scope} | {a.id for a in g.descendants(asset_scope)}
        # also include documents describing those assets
        for aid in list(scope):
            for d in g.documents_for_asset(aid):
                scope.add(d.id)
        findings = [f for f in findings if set(f.nodes) & scope or f.asset in scope]

    order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
    findings.sort(key=lambda f: order[f.severity])
    return findings
