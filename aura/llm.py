"""
LLM adapter layer.

The reasoning engine does the hard part — retrieving a small, provenance-tagged
subgraph that grounds the answer. *How* that grounded context is turned into
prose is deliberately behind an interface, so the demo runs with zero external
accounts yet a real LLM drops in by implementing one method.

    GroundedContext  -> LLMAdapter.generate(question, context) -> answer string

``TemplateAdapter`` (default) is fully deterministic and offline.
``ClaudeAdapter`` shows exactly how a real, grounded LLM call would be wired; it
is never invoked unless an API key is present, keeping the demo reproducible.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class GroundedContext:
    """The provenance-tagged evidence the reasoning engine retrieved."""

    facts: list[str] = field(default_factory=list)          # grounded statements
    citations: list[dict] = field(default_factory=list)     # provenance records
    temporal_notes: list[str] = field(default_factory=list)

    def to_prompt_block(self) -> str:
        lines = ["GROUNDED EVIDENCE (only use these facts):"]
        for f in self.facts:
            lines.append(f"  - {f}")
        if self.citations:
            lines.append("SOURCES:")
            for c in self.citations:
                v = c.get("valid_from", "")
                lines.append(f"  - [{c['id']}] {c['title']} (valid from {v})")
        if self.temporal_notes:
            lines.append("TEMPORAL NOTES:")
            for t in self.temporal_notes:
                lines.append(f"  - {t}")
        return "\n".join(lines)


class LLMAdapter(ABC):
    name = "abstract"

    @abstractmethod
    def generate(self, question: str, context: GroundedContext) -> str:
        ...


class TemplateAdapter(LLMAdapter):
    """Deterministic, offline. Assembles the grounded facts into an answer.

    This is not a language model; it is a faithful renderer of exactly what the
    graph retrieved — which is the point of grounding. The output is identical to
    what a well-behaved, non-hallucinating LLM constrained to the evidence would
    produce.
    """

    name = "template (offline)"

    def generate(self, question: str, context: GroundedContext) -> str:
        if not context.facts:
            return (
                "No grounded evidence was found in the knowledge graph for that "
                "question."
            )
        parts = [" ".join(context.facts)]
        if context.temporal_notes:
            parts.append("Temporal validity: " + " ".join(context.temporal_notes))
        return " ".join(parts)


class ClaudeAdapter(LLMAdapter):
    """Reference wiring for a real graph-grounded Claude call.

    The prompt hands the model ONLY the retrieved, provenance-tagged evidence and
    forbids outside knowledge — this is what makes the reasoning graph-grounded
    rather than open-ended generation. Requires ANTHROPIC_API_KEY and the
    ``anthropic`` package; otherwise construction raises so the engine can fall
    back to the offline adapter.
    """

    name = "claude (grounded)"

    SYSTEM = (
        "You are a utility asset-management assistant. Answer ONLY from the "
        "grounded evidence provided. Cite sources by their [ID]. If the evidence "
        "is insufficient, say so. Never use outside knowledge."
    )

    def __init__(self, model: str = "claude-opus-4-8") -> None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        try:
            import anthropic  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("anthropic package not installed") from exc
        self._model = model

    def generate(self, question: str, context: GroundedContext) -> str:  # pragma: no cover
        import anthropic

        client = anthropic.Anthropic()
        msg = client.messages.create(
            model=self._model,
            max_tokens=600,
            system=self.SYSTEM,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"{context.to_prompt_block()}\n\nQUESTION: {question}"
                    ),
                }
            ],
        )
        return msg.content[0].text


def default_adapter() -> LLMAdapter:
    """Use Claude if credentials exist, otherwise the offline template adapter."""
    try:
        return ClaudeAdapter()
    except Exception:
        return TemplateAdapter()
