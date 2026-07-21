"""
Visualisation — turn the graph and its findings into figures a supervisor can read.

Produces:
  * figures/knowledge_graph.png       — the whole asset-document network, coloured by type
  * figures/provenance_chain.png      — the P-101 spec supersession + drift story
  * figures/consistency_dashboard.png — findings by type and severity
  * figures/maintenance_timeline.png  — maintenance events over time
  * figures/asset_hierarchy.png       — the PART_OF tree
  * figures/knowledge_graph.html      — interactive (pyvis) explorer

Matplotlib is used with a clean, consistent style so every figure reads as one
system. Colours follow the schema's NODE_STYLE so a node's type is identifiable
across every figure.
"""

from __future__ import annotations

import os
from datetime import date

import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt
import networkx as nx

from .consistency import run_all_checks
from .graph import KnowledgeGraph
from .schema import NODE_STYLE, EdgeType, NodeType

FIG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "figures")

# consistent palette
PALETTE = {t.value: NODE_STYLE[t]["color"] for t in NodeType}
EDGE_COLOR = "#94a3b8"
BG = "#ffffff"
plt.rcParams.update(
    {
        "figure.facecolor": BG,
        "axes.facecolor": BG,
        "font.size": 10,
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#cbd5e1",
        "axes.titleweight": "bold",
    }
)


def _ensure_dir() -> None:
    os.makedirs(FIG_DIR, exist_ok=True)


def _layout(g: KnowledgeGraph) -> dict:
    return nx.spring_layout(g.as_networkx(), seed=7, k=2.6, iterations=500)


def draw_knowledge_graph(g: KnowledgeGraph, highlight: list[str] | None = None) -> str:
    _ensure_dir()
    nxg = g.as_networkx()
    pos = _layout(g)
    highlight = set(highlight or [])

    fig, ax = plt.subplots(figsize=(19, 12))
    # edges
    for u, v, d in nxg.edges(data=True):
        etype = d["data"].type.value
        ax.annotate(
            "",
            xy=pos[v],
            xytext=pos[u],
            arrowprops=dict(
                arrowstyle="-|>",
                color=EDGE_COLOR,
                lw=1.2,
                alpha=0.55,
                shrinkA=26,
                shrinkB=26,
                connectionstyle="arc3,rad=0.06",
            ),
        )
        mx, my = (pos[u][0] + pos[v][0]) / 2, (pos[u][1] + pos[v][1]) / 2
        ax.text(mx, my, etype, fontsize=6.5, color="#64748b", ha="center",
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.75))
    # nodes
    for ntype in NodeType:
        ids = [n.id for n in g.nodes(ntype)]
        if not ids:
            continue
        xs = [pos[i][0] for i in ids]
        ys = [pos[i][1] for i in ids]
        edgecolors = ["#dc2626" if i in highlight else "white" for i in ids]
        lws = [3.5 if i in highlight else 1.4 for i in ids]
        ax.scatter(
            xs, ys, s=2600, c=PALETTE[ntype.value], edgecolors=edgecolors,
            linewidths=lws, zorder=3, label=ntype.value,
        )
    import matplotlib.patheffects as pe

    # place the (long) id labels below each node in dark text with a white halo,
    # so no part of a label is lost against the background
    for i, (x, y) in pos.items():
        ax.text(
            x, y - 0.11, i, fontsize=8.5, ha="center", va="top", zorder=5,
            color="#0f172a", fontweight="bold",
            path_effects=[pe.withStroke(linewidth=3, foreground="white")],
        )
    ax.margins(0.16)
    ax.legend(loc="upper left", scatterpoints=1, frameon=True, fontsize=11,
              markerscale=0.6)
    ax.set_title(
        "AURA Knowledge Graph — Riverside Water Treatment Works\n"
        "Assets, documents, maintenance events & telemetry as one relational network",
        fontsize=14,
    )
    ax.axis("off")
    fig.tight_layout()
    out = os.path.join(FIG_DIR, "knowledge_graph.png")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return out


def draw_provenance_chain(g: KnowledgeGraph) -> str:
    """The P-101 story: v1 -> v2 supersession, stale referrers, telemetry drift."""
    _ensure_dir()
    fig, ax = plt.subplots(figsize=(13, 7))

    boxes = {
        "SPEC-P101-v1": (1, 4, "SPEC-P101-v1\n5.5 bar\n(superseded)", "#fca5a5"),
        "SPEC-P101-v2": (5, 4, "SPEC-P101-v2\n6.0 bar\n(current)", "#86efac"),
        "P-101": (5, 1.3, "P-101\nHigh-Lift Pump", "#93c5fd"),
        "MAINT-P101-2023": (3, 6, "MAINT-P101-2023\nHS-200 -> HS-250", "#fdba74"),
        "PROC-STARTUP-PSA": (1, 1.3, "PROC-STARTUP-PSA\ncites 5.5 bar\n(STALE)", "#fca5a5"),
        "REG-FILING-2022": (1, 6, "REG-FILING-2022\ncites 5.5 bar\n(STALE)", "#fca5a5"),
        "TELE-P101-PRESS": (9, 4, "TELEMETRY\n6.3 bar live\n(DRIFT > 6.0)", "#fca5a5"),
    }
    for key, (x, y, label, color) in boxes.items():
        ax.add_patch(
            plt.Rectangle((x - 0.9, y - 0.5), 1.8, 1.0, fc=color, ec="#334155",
                          lw=1.5, zorder=2)
        )
        ax.text(x, y, label, ha="center", va="center", fontsize=8,
                fontweight="bold", zorder=3)

    def arrow(a, b, text, color="#334155", style="-|>"):
        ax_, ay = boxes[a][0], boxes[a][1]
        bx, by = boxes[b][0], boxes[b][1]
        ax.annotate("", xy=(bx, by), xytext=(ax_, ay),
                    arrowprops=dict(arrowstyle=style, color=color, lw=1.6,
                                    shrinkA=28, shrinkB=28))
        mx, my = (ax_ + bx) / 2, (ay + by) / 2
        ax.text(mx, my, text, fontsize=7, color=color, ha="center",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=color))

    arrow("SPEC-P101-v2", "SPEC-P101-v1", "SUPERSEDES", "#16a34a")
    arrow("MAINT-P101-2023", "SPEC-P101-v2", "DOCUMENTED_BY", "#ea580c")
    arrow("SPEC-P101-v2", "P-101", "DESCRIBES", "#2563eb")
    arrow("PROC-STARTUP-PSA", "SPEC-P101-v1", "DEPENDS_ON", "#dc2626")
    arrow("REG-FILING-2022", "SPEC-P101-v1", "DEPENDS_ON", "#dc2626")
    arrow("TELE-P101-PRESS", "P-101", "MEASURES", "#0891b2")

    ax.set_xlim(-0.5, 10.5)
    ax.set_ylim(0, 7)
    ax.axis("off")
    ax.set_title(
        "Provenance, temporal validity & drift for Pump P-101\n"
        "Red = the maintenance <-> specification disconnection AURA detects",
        fontsize=13,
    )
    fig.tight_layout()
    out = os.path.join(FIG_DIR, "provenance_chain.png")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return out


def draw_consistency_dashboard(g: KnowledgeGraph) -> str:
    _ensure_dir()
    findings = run_all_checks(g)
    by_kind: dict[str, int] = {}
    by_sev: dict[str, int] = {}
    for f in findings:
        by_kind[f.kind] = by_kind.get(f.kind, 0) + 1
        by_sev[f.severity.value] = by_sev.get(f.severity.value, 0) + 1

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
    kinds = list(by_kind.keys())
    vals = [by_kind[k] for k in kinds]
    ax1.barh(kinds, vals, color="#2563eb")
    ax1.set_title(f"Consistency findings by type  (n={len(findings)})")
    ax1.set_xlabel("count")
    for i, v in enumerate(vals):
        ax1.text(v + 0.02, i, str(v), va="center", fontweight="bold")

    sev_order = ["high", "medium", "low"]
    sev_colors = {"high": "#dc2626", "medium": "#f59e0b", "low": "#10b981"}
    svals = [by_sev.get(s, 0) for s in sev_order]
    ax2.bar(sev_order, svals, color=[sev_colors[s] for s in sev_order])
    ax2.set_title("Findings by severity")
    ax2.set_ylabel("count")
    for i, v in enumerate(svals):
        if v:
            ax2.text(i, v + 0.02, str(v), ha="center", fontweight="bold")

    fig.suptitle("AURA — Automated Documentation Consistency Audit", fontsize=14,
                 fontweight="bold")
    fig.tight_layout()
    out = os.path.join(FIG_DIR, "consistency_dashboard.png")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return out


def draw_maintenance_timeline(g: KnowledgeGraph) -> str:
    _ensure_dir()
    events = g.nodes(NodeType.MAINTENANCE_EVENT)
    events = sorted(events, key=lambda n: n.valid_from)
    fig, ax = plt.subplots(figsize=(13, 4.5))
    ys = range(len(events))
    dates = [e.valid_from for e in events]
    ax.scatter(dates, ys, s=200, color="#ea580c", zorder=3)
    for y, e in zip(ys, events):
        asset = g.neighbours(e.id, EdgeType.PERFORMED_ON, "out")
        aname = asset[0].label if asset else "?"
        ax.text(e.valid_from, y + 0.12, f"  {e.label}  ({aname})",
                va="bottom", fontsize=9)
    ax.set_yticks(list(ys))
    ax.set_yticklabels([e.id for e in events])
    ax.set_title("Maintenance event chain over time")
    ax.grid(axis="x", linestyle=":", alpha=0.5)
    fig.autofmt_xdate()
    fig.tight_layout()
    out = os.path.join(FIG_DIR, "maintenance_timeline.png")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return out


def draw_asset_hierarchy(g: KnowledgeGraph) -> str:
    _ensure_dir()
    # build a tree of PART_OF (child -> parent); draw top-down
    tree = nx.DiGraph()
    for a in g.nodes(NodeType.ASSET):
        tree.add_node(a.id, label=a.label)
    for e in g.edges(EdgeType.PART_OF):
        tree.add_edge(e.target, e.source)  # parent -> child

    try:
        pos = nx.nx_agraph.graphviz_layout(tree, prog="dot")
    except Exception:
        pos = _hierarchy_pos(tree)

    fig, ax = plt.subplots(figsize=(12, 7))
    nx.draw_networkx_edges(tree, pos, ax=ax, edge_color=EDGE_COLOR,
                           arrows=True, arrowsize=15)
    nx.draw_networkx_nodes(tree, pos, ax=ax, node_color="#2563eb",
                           node_size=2600)
    labels = {n: g.node(n).label.replace(" ", "\n", 1) for n in tree.nodes}
    nx.draw_networkx_labels(tree, pos, labels=labels, ax=ax, font_size=7,
                            font_color="white", font_weight="bold")
    ax.set_title("Asset hierarchy (PART_OF) — Riverside Water Treatment Works",
                 fontsize=13)
    ax.axis("off")
    fig.tight_layout()
    out = os.path.join(FIG_DIR, "asset_hierarchy.png")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return out


def _hierarchy_pos(tree: nx.DiGraph) -> dict:
    """Simple top-down layout fallback when graphviz is unavailable."""
    roots = [n for n, d in tree.in_degree() if d == 0]
    pos: dict = {}
    levels: dict[int, list] = {}

    def walk(node, depth):
        levels.setdefault(depth, [])
        if node not in levels[depth]:
            levels[depth].append(node)
        for child in tree.successors(node):
            walk(child, depth + 1)

    for r in roots:
        walk(r, 0)
    for depth, nodes in levels.items():
        n = len(nodes)
        for i, node in enumerate(nodes):
            pos[node] = ((i - (n - 1) / 2) * 2.2, -depth)
    return pos


def build_interactive_html(g: KnowledgeGraph, highlight: list[str] | None = None) -> str:
    """Standalone interactive graph via pyvis (opens in any browser)."""
    _ensure_dir()
    from pyvis.network import Network

    highlight = set(highlight or [])
    net = Network(height="750px", width="100%", directed=True,
                  bgcolor="#ffffff", font_color="#1e293b")
    net.barnes_hut(gravity=-8000, central_gravity=0.3, spring_length=120)

    for n in g.nodes():
        style = NODE_STYLE[n.type]
        title = f"{n.label}\nType: {n.type.value}\nValid from: {n.valid_from}"
        if n.valid_to:
            title += f"\nValid to: {n.valid_to}"
        if n.attrs.get("fields"):
            title += "\n" + "; ".join(
                f"{k}={v[0]}" for k, v in n.attrs["fields"].items()
            )
        border = "#dc2626" if n.id in highlight else style["color"]
        net.add_node(
            n.id, label=n.id, title=title, color={"background": style["color"],
            "border": border}, shape="dot", size=22 if n.id in highlight else 16,
        )
    for e in g.edges():
        net.add_edge(e.source, e.target, label=e.type.value, color=EDGE_COLOR,
                     font={"size": 9})

    out = os.path.join(FIG_DIR, "knowledge_graph.html")
    net.write_html(out, notebook=False, open_browser=False)
    return out


def generate_all(g: KnowledgeGraph) -> list[str]:
    outs = [
        draw_knowledge_graph(g),
        draw_provenance_chain(g),
        draw_consistency_dashboard(g),
        draw_maintenance_timeline(g),
        draw_asset_hierarchy(g),
        build_interactive_html(g),
    ]
    return outs


if __name__ == "__main__":
    from .ingest import build_graph

    graph = build_graph()
    for path in generate_all(graph):
        print("wrote", path)
