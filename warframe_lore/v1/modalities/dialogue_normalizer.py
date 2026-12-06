"""Universal normalizer turning structured dialogue JSON into DialogueGraph."""

from __future__ import annotations

from collections import deque
from typing import Any

from ..scraper.slugs import slugify
from .dialogue_models import (
    DialogueChoice,
    DialogueConversation,
    DialogueGraph,
    DialogueNode,
)
from .dialogue_node_parser import convert_dialogue_node, infer_default_actor


def normalize_dialogue_payload(
    payload: Any,
    *,
    name: str = "dialogue",
    source_id: str = "",
    source_url: str = "",
    dictionaries: dict[str, dict[str, str]] | None = None,
    preferred_langs: tuple[str, ...] = ("fr", "en"),
) -> DialogueGraph | None:
    """Normalize an array/dict of dialogue nodes (engine, Twine or generic) into IR."""
    raw_nodes = _extract_raw_node_list(payload)
    if not raw_nodes:
        return None
    actor = infer_default_actor(name)
    all_nodes: dict[str, DialogueNode] = {}
    starts: list[tuple[str, str]] = []
    for item in raw_nodes:
        node, start_title = convert_dialogue_node(
            item, actor, dictionaries or {}, preferred_langs
        )
        if node is not None:
            all_nodes[node.node_id] = node
            if start_title:
                starts.append((node.node_id, start_title))
    if not all_nodes:
        return None
    _wire_player_choices(all_nodes)
    convos = _split_conversations(all_nodes, starts, name, actor, source_id, source_url)
    participants = sorted(
        {
            p
            for c in convos
            for p in c.participants
            if p and p not in {"Choix", "Système"}
        }
    )
    return DialogueGraph(
        graph_id=slugify(name) or "dialogue",
        title=actor or name,
        participants=participants or ([actor] if actor else []),
        conversations=convos,
        source_id=source_id,
        source_url=source_url,
    )


def _extract_raw_node_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("nodes", "passages", "items", "dialogue"):
            val = payload.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    return []


def _wire_player_choices(nodes: dict[str, DialogueNode]) -> None:
    for node in nodes.values():
        if node.choices or len(node.outgoing) < 2:
            continue
        is_choice_set = all(
            nodes.get(oid) and nodes[oid].node_kind == "choice"
            for oid in node.outgoing
        )
        if is_choice_set:
            node.choices = [
                DialogueChoice(target_id=oid, label=nodes[oid].text[:90])
                for oid in node.outgoing
            ]


def _split_conversations(
    all_nodes: dict[str, DialogueNode],
    starts: list[tuple[str, str]],
    fallback_name: str,
    actor: str,
    source_id: str,
    source_url: str,
) -> list[DialogueConversation]:
    if not starts:
        incoming = {oid for n in all_nodes.values() for oid in n.outgoing}
        roots = [n for n in all_nodes if n not in incoming] or [next(iter(all_nodes))]
        starts = [(roots[0], fallback_name)]
    convos: list[DialogueConversation] = []
    for root_id, title in starts:
        sub: dict[str, DialogueNode] = {}
        queue: deque[str] = deque([root_id])
        while queue and len(sub) < 600:
            cur = queue.popleft()
            if cur in sub or cur not in all_nodes:
                continue
            sub[cur] = all_nodes[cur]
            queue.extend(oid for oid in all_nodes[cur].outgoing if oid not in sub)
        sys_spk = {"", "Choix", "Système"}
        speakers = sorted({n.speaker for n in sub.values() if n.speaker not in sys_spk})
        if actor and actor not in speakers:
            speakers.insert(0, actor)
        convos.append(
            DialogueConversation(
                conversation_id=slugify(f"{actor}-{title}") or f"convo-{root_id}",
                title=title, participants=speakers, root_ids=[root_id],
                nodes=sub, source_id=source_id, source_url=source_url,
            )
        )
    return convos
