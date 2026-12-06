"""Universal typed models for normalized branching dialogue graphs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class DialogueChoice:
    """One outgoing branch or labeled edge from a dialogue node."""

    target_id: str
    label: str = ""
    condition: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class DialogueNode:
    """Universal normalized node inside a conversation tree."""

    node_id: str
    speaker: str = ""
    text: str = ""
    node_kind: str = "speech"
    outgoing: list[str] = field(default_factory=list)
    choices: list[DialogueChoice] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    state_deltas: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DialogueNode:
        choices = [
            DialogueChoice(
                str(c.get("target_id") or ""),
                str(c.get("label") or ""),
                str(c.get("condition") or ""),
            )
            for c in (raw.get("choices") or [])
            if isinstance(c, dict)
        ]
        return cls(
            node_id=str(raw.get("node_id") or ""),
            speaker=str(raw.get("speaker") or ""),
            text=str(raw.get("text") or ""),
            node_kind=str(raw.get("node_kind") or "speech"),
            outgoing=[str(x) for x in (raw.get("outgoing") or [])],
            choices=choices,
            conditions=[str(x) for x in (raw.get("conditions") or [])],
            state_deltas=[str(x) for x in (raw.get("state_deltas") or [])],
        )


@dataclass(slots=True)
class DialogueConversation:
    """One self-contained conversation or sub-arc extracted from a dialogue file."""

    conversation_id: str
    title: str
    participants: list[str] = field(default_factory=list)
    root_ids: list[str] = field(default_factory=list)
    nodes: dict[str, DialogueNode] = field(default_factory=dict)
    source_id: str = ""
    source_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DialogueConversation:
        raw_nodes = raw.get("nodes") or {}
        nodes = {
            str(k): DialogueNode.from_dict(v)
            for k, v in raw_nodes.items()
            if isinstance(v, dict)
        }
        return cls(
            conversation_id=str(raw.get("conversation_id") or ""),
            title=str(raw.get("title") or ""),
            participants=[str(p) for p in (raw.get("participants") or [])],
            root_ids=[str(r) for r in (raw.get("root_ids") or [])],
            nodes=nodes,
            source_id=str(raw.get("source_id") or ""),
            source_url=str(raw.get("source_url") or ""),
        )


@dataclass(slots=True)
class DialogueGraph:
    """Collection of normalized conversations belonging to one source asset."""

    graph_id: str
    title: str
    participants: list[str] = field(default_factory=list)
    conversations: list[DialogueConversation] = field(default_factory=list)
    source_id: str = ""
    source_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DialogueGraph:
        convos = [
            DialogueConversation.from_dict(c)
            for c in (raw.get("conversations") or [])
            if isinstance(c, dict)
        ]
        return cls(
            graph_id=str(raw.get("graph_id") or ""),
            title=str(raw.get("title") or ""),
            participants=[str(p) for p in (raw.get("participants") or [])],
            conversations=convos,
            source_id=str(raw.get("source_id") or ""),
            source_url=str(raw.get("source_url") or ""),
        )
