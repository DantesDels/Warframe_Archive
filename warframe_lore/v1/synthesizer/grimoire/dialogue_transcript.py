"""Mermaid node labels and collapsible transcripts for DialogueConversations."""

from __future__ import annotations

import re
from collections import deque

from ...modalities.dialogue_models import DialogueConversation, DialogueNode

_UNSAFE_CHARS_RE = re.compile(r'["\[\]\{\}\(\)\|<>#`]+')
_UNSAFE_ID_RE = re.compile(r"[^A-Za-z0-9_]")


def safe_mermaid_id(raw_id: str) -> str:
    """Turn an arbitrary dialogue node ID into a valid Mermaid identifier."""
    cleaned = _UNSAFE_ID_RE.sub("_", raw_id).strip("_")
    return f"N_{cleaned or '0'}"


def sanitize_mermaid_text(raw: str, limit: int = 64) -> str:
    """Strip special Mermaid characters and collapse whitespace safely."""
    flat = " ".join(_UNSAFE_CHARS_RE.sub("'", raw).split()).strip()
    if len(flat) <= limit:
        return flat or "..."
    return flat[: limit - 1].rstrip() + "…"


def render_mermaid_block(
    hid: str, seq: list[str], nodes: dict[str, DialogueNode]
) -> str:
    """Format one compressed speech chain or explicit control node for Mermaid."""
    mid = safe_mermaid_id(hid)
    first = nodes[seq[0]]
    if len(seq) > 1:
        last = nodes[seq[-1]]
        speakers = list(
            dict.fromkeys(nodes[s].speaker for s in seq if nodes[s].speaker)
        )
        spk_lbl = " ↔ ".join(speakers[:2]) if speakers else "Dialogue"
        t1 = sanitize_mermaid_text(first.text, 32)
        t2 = sanitize_mermaid_text(last.text, 32)
        label = f"{spk_lbl} ({len(seq)} répliques) : {t1} → {t2}"
        return f'{mid}["{sanitize_mermaid_text(label, 84)}"]'
    kind = first.node_kind
    if kind == "start":
        return f'{mid}(["Début : {sanitize_mermaid_text(first.text or hid, 48)}"])'
    if kind == "condition":
        cond = ", ".join(first.conditions) or first.text or "Condition"
        return f'{mid}{{"Condition : {sanitize_mermaid_text(cond, 52)}"}}'
    if kind == "delta":
        delta = ", ".join(first.state_deltas) or first.text or "Impact"
        return f'{mid}(["Impact : {sanitize_mermaid_text(delta, 52)}"])'
    if kind == "end":
        return f'{mid}(["Fin de branche"])'
    if kind == "choice":
        return f'{mid}["Choix : {sanitize_mermaid_text(first.text, 56)}"]'
    spk = f"{first.speaker} : " if first.speaker else ""
    return f'{mid}["{sanitize_mermaid_text(spk + first.text, 68)}"]'


def render_conversation_transcript(convo: DialogueConversation) -> str:
    """Format the full verbatim conversation inside a collapsible Obsidian callout."""
    header = f"> [!quote]- Transcription complète — {convo.title}"
    if not convo.nodes:
        return f"{header}\n> *(Aucune réplique enregistrée.)*"
    roots = [r for r in convo.root_ids if r in convo.nodes] or [next(iter(convo.nodes))]
    visited: set[str] = set()
    queue: deque[str] = deque(roots)
    lines = [header]
    while queue:
        nid = queue.popleft()
        if nid in visited or nid not in convo.nodes:
            continue
        visited.add(nid)
        node = convo.nodes[nid]
        body = " ".join(node.text.splitlines()).strip()
        if node.node_kind == "condition" and node.conditions:
            lines.append(f"> - *[Condition : {', '.join(node.conditions)}]*")
        elif node.node_kind == "delta" and node.state_deltas:
            lines.append(f"> - **[Impact : {', '.join(node.state_deltas)}]**")
        elif node.node_kind == "choice" and body:
            lines.append(f"> - ↳ **[Choix]** {body}")
        elif node.node_kind == "speech" and body:
            spk = f"**{node.speaker}** : " if node.speaker else ""
            lines.append(f"> - {spk}{body}")
        queue.extend(oid for oid in node.outgoing if oid not in visited)
    if len(lines) == 1:
        lines.append("> *(Aucun texte résolu.)*")
    return "\n".join(lines)
