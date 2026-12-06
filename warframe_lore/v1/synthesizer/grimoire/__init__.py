"""Grimoire synthesis extensions: DialogueMermaid, DeepRAG and GrimoireCompiler."""

from __future__ import annotations

from .archive_callouts import render_enrichment_blocks
from .compiler import GrimoireCompiler
from .deep_rag_writer import DeepRagSectionWriter
from .dialogue_mermaid import DialogueMermaidRenderer, sanitize_mermaid_text
from .dialogue_transcript import render_conversation_transcript

__all__ = [
    "DeepRagSectionWriter",
    "DialogueMermaidRenderer",
    "GrimoireCompiler",
    "render_conversation_transcript",
    "render_enrichment_blocks",
    "sanitize_mermaid_text",
]
