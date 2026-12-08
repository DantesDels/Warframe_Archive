"""Single-node parser converting engine/Twine/Ink JSON items into DialogueNode."""

from __future__ import annotations

import re
from typing import Any

from .dialogue_models import DialogueChoice, DialogueNode

_CLEAN_TAG_RE = re.compile(r"<[A-Z0-9_]+>")
_FILE_STEM_RE = re.compile(r"(?:Dialogue|_rom|\.dialogue|\.json)+$", re.IGNORECASE)
_DELTA_KINDS = ("chemistry", "setboolean", "resetboolean", "specialcompletion")


def infer_default_actor(name: str) -> str:
    """Derive a clean default speaker name from a dialogue asset filename."""
    stem = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return _FILE_STEM_RE.sub("", stem).replace("_", " ").strip() or stem


def lookup_node_text(
    item: dict[str, Any], dicts: dict[str, dict[str, str]], langs: tuple[str, ...]
) -> str:
    """Resolve localized or inline text for one dialogue node."""
    resolved = item.get("resolved")
    if isinstance(resolved, dict):
        for lang in (*langs, *resolved.keys()):
            if val := str(resolved.get(lang) or "").strip():
                return _CLEAN_TAG_RE.sub("", val).strip()
    for field in ("text", "line", "body"):
        if val := str(item.get(field) or "").strip():
            return _CLEAN_TAG_RE.sub("", val).strip()
    loc_tag = str(item.get("LocTag") or item.get("loc_tag") or "").strip()
    for lang in (*langs, *dicts.keys()) if loc_tag else ():
        if val := str((dicts.get(lang) or {}).get(loc_tag) or "").strip():
            return _CLEAN_TAG_RE.sub("", val).strip()
    if content := str(item.get("Content") or "").strip():
        return content
    return loc_tag.rsplit("/", 1)[-1].replace("_", " ").strip() if loc_tag else ""


def infer_speaker(item: dict[str, Any], default_actor: str, kind: str) -> str:
    """Infer speaker display name from explicit fields or localization tag prefix."""
    if explicit := str(item.get("speaker") or item.get("Speaker") or "").strip():
        return explicit
    if kind in {"choice", "condition", "delta", "end", "start"}:
        return "Choix" if kind == "choice" else "Système"
    loc = str(item.get("LocTag") or "").rsplit("/", 1)[-1]
    prefix = loc.split("_", 1)[0] if "_" in loc else ""
    if prefix.startswith("Txt") and len(prefix) > 3:
        return prefix[3:]
    return prefix if prefix.isalpha() and prefix.lower() != "choice" else default_actor


def convert_dialogue_node(
    item: dict[str, Any], actor: str,
    dicts: dict[str, dict[str, str]], langs: tuple[str, ...],
) -> tuple[DialogueNode | None, str]:
    """Convert one raw node dictionary into ``(DialogueNode, optional_start_title)``."""
    raw_id = item.get("Id") if "Id" in item else item.get("id", item.get("pid"))
    if raw_id is None:
        return None, ""
    nid = str(raw_id)
    t_low = str(item.get("type") or item.get("kind") or "DialogueNode").lower()
    out = [str(x) for x in (item.get("Outgoing") or item.get("outgoing") or [])]
    choices: list[DialogueChoice] = []
    conds = [str(c) for c in (item.get("conditions") or [])]
    deltas = [str(d) for d in (item.get("state_deltas") or [])]
    start_title, kind = "", "speech"
    if "start" in t_low:
        kind = "start"
        start_title = str(item.get("Content") or item.get("title") or f"Convo-{nid}")
    elif "choice" in t_low:
        kind = "choice"
    elif "check" in t_low or "condition" in t_low:
        kind = "condition"
        _append_condition_branches(item, conds, choices, out)
    elif any(k in t_low for k in _DELTA_KINDS):
        kind = "delta"
        if "ChemistryDelta" in item:
            deltas.append(f"Relation {int(item['ChemistryDelta']):+d}")
        if content := str(item.get("Content") or "").strip():
            deltas.append(f"{'Reset' if 'reset' in t_low else 'Set'}:{content}")
    elif "end" in t_low:
        kind = "end"
    for ch in item.get("choices") or item.get("links") or []:
        if isinstance(ch, dict) and (
            tgt := str(ch.get("target") or ch.get("target_id") or "")
        ):
            lbl = str(ch.get("label") or ch.get("name") or "")
            choices.append(DialogueChoice(tgt, lbl))
            if tgt not in out:
                out.append(tgt)
    node = DialogueNode(
        nid,
        infer_speaker(item, actor, kind),
        lookup_node_text(item, dicts, langs),
        kind,
        list(dict.fromkeys(out)),
        choices,
        conds,
        deltas,
    )
    return node, start_title


def _append_condition_branches(
    item: dict[str, Any], conds: list[str],
    choices: list[DialogueChoice], out: list[str],
) -> None:
    expr = str(item.get("Content") or item.get("condition") or "Condition")
    conds.append(expr)
    for label, prefix, key in (("Oui", "", "TrueNodes"), ("Non", "!", "FalseNodes")):
        for tid in item.get(key) or []:
            choices.append(DialogueChoice(str(tid), label, f"{prefix}{expr}"))
            out.append(str(tid))
    for branch in item.get("Outputs") or []:
        if isinstance(branch, dict):
            b_expr = str(branch.get("Expression") or "cas")
            for bid in branch.get("Outgoing") or []:
                choices.append(DialogueChoice(str(bid), b_expr, b_expr))
                out.append(str(bid))
