"""AURA — Asset-document Unified Reasoning Architecture.

A working demonstration of graph-grounded reasoning over a utility
asset-document network, implementing the core contribution of the
Trinity College Dublin / CKDelta "AI Research In Action" PhD programme:
"Graph-based Reasoning in Artificial Intelligence".

Author: Syed Tahir Hussan
"""

from .graph import KnowledgeGraph
from .ingest import build_graph
from .reasoning import ReasoningEngine
from .consistency import run_all_checks

__all__ = ["KnowledgeGraph", "build_graph", "ReasoningEngine", "run_all_checks"]
__version__ = "1.0.0"
