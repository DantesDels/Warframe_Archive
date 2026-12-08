"""GrimoireCompiler: deterministic assembler turning a Vault into a Mega-Grimoire."""

from __future__ import annotations

from pathlib import Path

from ...blueprint import Blueprint, load_default_blueprint
from ...scraper.slugs import slugify
from ..frontmatter import parse_frontmatter
from .compiler_markdown import (
    chapter_sort_key,
    extract_h1,
    render_cover,
    render_toc,
    transform_chapter,
)

_BOOK_ORDER: tuple[tuple[str, str, str], ...] = (
    ("chronology_folder", "Livre I", "Frise Chronologique des Événements"),
    ("arcs_folder", "Livre II", "Histoire Globale et Arcs Narratifs"),
    ("characters_folder", "Livre III", "Encyclopédie Complète des Personnages"),
    ("factions_folder", "Livre IV", "Factions et Organisations"),
    ("politics_folder", "Livre V", "Système Politique et Évolution"),
    ("concepts_folder", "Livre VI", "Concepts Réels et Fictifs"),
    ("lexicon_folder", "Livre VII", "Lexique Complet de l'Univers"),
    ("locations_folder", "Livre VIII", "Atlas des Lieux et Mondes"),
)


class GrimoireCompiler:
    """Deterministically compile an Obsidian Vault into one self-contained Grimoire."""

    def __init__(self, blueprint: Blueprint | None = None) -> None:
        self.blueprint = blueprint or load_default_blueprint()

    def compile_vault(
        self,
        vault_dir: Path | str,
        output_path: Path | str,
        *,
        universe_name: str = "Univers",
        narrator_persona: str = "",
    ) -> Path:
        """Assemble ``vault_dir`` into ``output_path`` with cover, TOC and anchors."""
        v_root = Path(vault_dir)
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        books, anchor_map = self._collect_books(v_root)
        total_chapters = sum(len(chaps) for _k, _t, _a, chaps in books)
        cover = render_cover(
            universe_name, narrator_persona, len(books), total_chapters
        )
        toc = render_toc(books)
        rendered_books: list[str] = []
        for roman, book_title, book_anchor, chapters in books:
            sec = [f'<a id="{book_anchor}"></a>', f"## {roman} — {book_title}", ""]
            for _chap_title, chap_anchor, raw_body in chapters:
                sec.append(transform_chapter(raw_body, chap_anchor, anchor_map))
                sec.append("\n---\n")
            rendered_books.append("\n".join(sec))
        full_doc = "\n\n".join([cover, toc, *rendered_books]).rstrip() + "\n"
        out_file.write_text(full_doc, encoding="utf-8")
        return out_file

    def _collect_books(
        self, vault_root: Path
    ) -> tuple[list[tuple[str, str, str, list[tuple[str, str, str]]]], dict[str, str]]:
        books: list[tuple[str, str, str, list[tuple[str, str, str]]]] = []
        anchor_map: dict[str, str] = {}
        used_anchors: set[str] = set()
        for vault_key, roman, default_title in _BOOK_ORDER:
            folder_name = self.blueprint.vault.get(vault_key, "")
            folder = vault_root / folder_name if folder_name else None
            if folder is None or not folder.is_dir():
                continue
            md_files = sorted(folder.glob("*.md"), key=chapter_sort_key)
            if not md_files:
                continue
            chapters: list[tuple[str, str, str]] = []
            for md in md_files:
                fields, body = parse_frontmatter(md.read_text(encoding="utf-8"))
                title = extract_h1(body) or md.stem.replace("-", " ").title()
                if md.name == "_Index.md" and title == folder_name:
                    continue
                base_anchor = f"chapitre-{slugify(title) or md.stem}"
                anchor, idx = base_anchor, 2
                while anchor in used_anchors:
                    anchor = f"{base_anchor}-{idx}"
                    idx += 1
                used_anchors.add(anchor)
                anchor_map[title.casefold()] = anchor
                anchor_map[md.stem.casefold()] = anchor
                for alias in fields.get("aliases") or []:
                    clean_a = str(alias).strip()
                    if (
                        clean_a
                        and clean_a.casefold() not in self.blueprint.linker_stopwords
                    ):
                        anchor_map.setdefault(clean_a.casefold(), anchor)
                chapters.append((title, anchor, body))
            book_anchor = slugify(f"{roman}-{default_title}") or roman.lower()
            books.append((roman, default_title, book_anchor, chapters))
        return books, anchor_map
