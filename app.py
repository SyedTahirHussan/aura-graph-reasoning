"""
AURA interactive dashboard (Streamlit).

    streamlit run app.py

Type a natural-language question and see the graph-grounded answer together with
the exact subgraph and provenance it was built from — making the grounding, not
just the answer, visible. A live consistency audit and graph statistics complete
the picture.
"""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

from aura.consistency import run_all_checks
from aura.ingest import build_graph
from aura.llm import default_adapter
from aura.reasoning import ReasoningEngine
from aura.schema import NODE_STYLE, NodeType

st.set_page_config(page_title="AURA — Graph-Grounded Reasoning", layout="wide",
                   page_icon="🔗")


@st.cache_resource
def load_engine():
    g = build_graph()
    return g, ReasoningEngine(g, adapter=default_adapter())


graph, engine = load_engine()

SEV_COLOR = {"high": "#dc2626", "medium": "#f59e0b", "low": "#10b981"}


def _subgraph_html(g, node_ids, edges) -> str:
    """Render just the nodes/edges that grounded an answer, as interactive HTML."""
    from pyvis.network import Network

    nodes = set(node_ids)
    net = Network(height="330px", width="100%", directed=True, bgcolor="#ffffff")
    net.barnes_hut(gravity=-6000, spring_length=90)
    for nid in nodes:
        if not g.has_node(nid):
            continue
        n = g.node(nid)
        style = NODE_STYLE[n.type]
        net.add_node(nid, label=nid, color=style["color"], shape="dot",
                     title=n.label)
    for s, t, label in edges:
        if s in nodes and t in nodes:
            net.add_edge(s, t, label=label, color="#94a3b8", font={"size": 9})
    return net.generate_html(notebook=False)

# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #
st.title("🔗 AURA — Asset-document Unified Reasoning Architecture")
st.caption(
    "Graph-grounded reasoning over a utility asset-document network · "
    "a working demo of the core contribution of the TCD / CKDelta "
    "*Graph-based Reasoning in AI* PhD · built by Syed Tahir Hussan"
)

stats = graph.stats()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Graph nodes", stats["nodes"])
c2.metric("Graph edges", stats["edges"])
c3.metric("Documents", stats["nodes_by_type"].get("Document", 0))
c4.metric("Reasoning via", engine.adapter.name)

tab_ask, tab_graph, tab_audit = st.tabs(
    ["💬 Ask (grounded)", "🕸️ Knowledge graph", "🛡️ Consistency audit"]
)

# --------------------------------------------------------------------------- #
# Ask tab
# --------------------------------------------------------------------------- #
EXAMPLES = [
    "What is the current rated discharge pressure of pump P-101?",
    "What was the rated discharge pressure of P-101 as of 2023-04-30?",
    "What maintenance has been performed on P-101?",
    "Which documents are affected if I change pump P-101?",
    "Is the startup procedure for Pump Station A current?",
    "Are there any inconsistencies for Pump Station A?",
    "Where is P-101 located in the hierarchy?",
]

with tab_ask:
    st.subheader("Ask a question in plain English")
    example = st.selectbox("Example questions", [""] + EXAMPLES)
    question = st.text_input(
        "Your question", value=example or EXAMPLES[0],
        placeholder="e.g. What is the current max pressure of P-101?",
    )
    if st.button("Reason over the graph", type="primary") or question:
        ans = engine.answer(question)
        left, right = st.columns([3, 2])
        with left:
            st.markdown(f"**Intent detected:** `{ans.intent}`")
            st.success(ans.answer)
            if ans.citations:
                st.markdown("**📎 Provenance (grounded sources)**")
                for c in ans.citations:
                    st.markdown(
                        f"- `[{c['id']}]` {c['title']}  \n"
                        f"  <span style='color:#64748b'>valid {c['valid_from']} → "
                        f"{c['valid_to']}</span>",
                        unsafe_allow_html=True,
                    )
            if ans.temporal_notes:
                st.markdown("**⏳ Temporal validity**")
                for t in ans.temporal_notes:
                    st.info(t)
        with right:
            st.markdown("**🔍 Grounded subgraph**")
            if ans.subgraph_nodes:
                _render_subgraph = _subgraph_html(graph, ans.subgraph_nodes,
                                                  ans.subgraph_edges)
                components.html(_render_subgraph, height=360)
                st.caption("The answer above was built ONLY from these nodes.")
            else:
                st.write("—")


# --------------------------------------------------------------------------- #
# Graph tab
# --------------------------------------------------------------------------- #
with tab_graph:
    st.subheader("The full asset-document knowledge graph")
    st.markdown(
        "Assets (blue), documents (green), maintenance events (orange) and "
        "telemetry (cyan) as **one relational network** — the structure plain "
        "RAG discards. Drag nodes; hover for details."
    )
    from aura.visualize import build_interactive_html

    path = build_interactive_html(graph)
    with open(path, "r", encoding="utf-8") as fh:
        components.html(fh.read(), height=760)

# --------------------------------------------------------------------------- #
# Audit tab
# --------------------------------------------------------------------------- #
with tab_audit:
    st.subheader("Automated documentation consistency audit")
    st.markdown(
        "AURA continuously checks whether documentation still reflects reality — "
        "the maintenance ↔ specification disconnection the research targets."
    )
    scope = st.selectbox(
        "Scope", ["(whole network)"] + [a.id for a in graph.nodes(NodeType.ASSET)]
    )
    asset_scope = None if scope == "(whole network)" else scope
    findings = run_all_checks(graph, asset_scope=asset_scope)
    st.metric("Findings", len(findings))
    for f in findings:
        color = SEV_COLOR[f.severity.value]
        st.markdown(
            f"<div style='border-left:5px solid {color};padding:8px 14px;"
            f"margin:8px 0;background:#f8fafc'>"
            f"<b style='color:{color}'>[{f.severity.value.upper()}] {f.kind}</b> — "
            f"{f.summary}<br><span style='color:#475569;font-size:0.9em'>{f.detail}"
            f"</span><br><span style='color:#94a3b8;font-size:0.8em'>nodes: "
            f"{', '.join(f.nodes)}</span></div>",
            unsafe_allow_html=True,
        )
    if not findings:
        st.success("No consistency issues detected in this scope.")
