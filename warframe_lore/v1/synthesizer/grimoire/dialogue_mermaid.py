"""Deterministic DialogueGraph -> Mermaid compiler (0 LLM calls, chain-compressed)."""

from __future__ import annotations

from collections import Counter

from ...modalities.dialogue_models import DialogueConversation, DialogueNode
from .dialogue_transcript import (
    render_conversation_transcript,
    render_mermaid_block,
    safe_mermaid_id,
    sanitize_mermaid_text,
)


def _is_linear_speech(node: DialogueNode) -> bool:
    return (
        node.node_kind == "speech"
        and len(node.outgoing) == 1
        and not node.choices
        and not node.conditions
        and not node.state_deltas
    )


class DialogueMermaidRenderer:
    """Compile normalized DialogueConversations into compressed Mermaid + callouts."""

    def __init__(self, *, max_nodes: int = 48) -> None:
        self.max_nodes = max(8, max_nodes)

    def render_conversation_mermaid(self, convo: DialogueConversation) -> str:
        """Compile one conversation into a chain-compressed ``flowchart TD``."""
        nodes = convo.nodes
        if not nodes:
            return 'flowchart TD\n    empty["Conversation vide"]'
        in_deg: Counter[str] = Counter()
        for n in nodes.values():
            for oid in n.outgoing:
                if oid in nodes:
                    in_deg[oid] += 1

        chain_head: dict[str, str] = {}
        chains: dict[str, list[str]] = {}
        visited: set[str] = set()
        roots = [r for r in convo.root_ids if r in nodes] or [next(iter(nodes))]
        for nid in [*roots, *(k for k in nodes if k not in roots)]:
            if nid in visited:
                continue
            visited.add(nid)
            seq = [nid]
            while _is_linear_speech(nodes[seq[-1]]):
                nxt = nodes[seq[-1]].outgoing[0]
                if nxt not in nodes or nxt in visited or in_deg[nxt] != 1:
                    break
                if not _is_linear_speech(nodes[nxt]):
                    break
                seq.append(nxt)
                visited.add(nxt)
            for member in seq:
                chain_head[member] = nid
            chains[nid] = seq

        lines = ["flowchart TD"]
        kept_heads = list(chains.keys())[: self.max_nodes]
        kept_set = set(kept_heads)
        for hid in kept_heads:
            lines.append(f"    {render_mermaid_block(hid, chains[hid], nodes)}")

        seen_edges: set[tuple[str, str, str]] = set()
        for hid in kept_heads:
            tail = nodes[chains[hid][-1]]
            edges = (
                [
                    (ch.target_id, sanitize_mermaid_text(ch.label or ch.condition, 38))
                    for ch in tail.choices
                ]
                if tail.choices
                else [(oid, "") for oid in tail.outgoing]
            )
            for raw_tgt, lbl in edges:
                tgt = chain_head.get(raw_tgt, raw_tgt)
                key = (hid, tgt, lbl)
                if tgt in kept_set and tgt != hid and key not in seen_edges:
                    seen_edges.add(key)
                    arrow = f'-->|"{lbl}"|' if lbl else "-->"
                    lines.append(
                        f"    {safe_mermaid_id(hid)} {arrow} {safe_mermaid_id(tgt)}"
                    )
        return "\n".join(lines)

    def render_conversation_section(self, convo: DialogueConversation) -> str:
        """Render both the Mermaid branch diagram and the collapsible transcript."""
        actors = ", ".join(convo.participants) or "Inconnu"
        return "\n".join(
            [
                f"### Arbre de dialogue — {convo.title}",
                "",
                f"- **Interlocuteurs** : {actors}",
                "",
                "```mermaid",
                self.render_conversation_mermaid(convo),
                "```",
                "",
                render_conversation_transcript(convo),
            ]
        )
