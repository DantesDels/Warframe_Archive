"""Command handlers for the Atelier PySide6 window."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

from PySide6.QtWidgets import QMessageBox

from ..dialogs import prompt_universe_name
from ..dialogs.preflight_dialog import open_preflight
from ..dialogs.settings_io import open_settings
from .discovery_actions import (
    apply_discovery,
    discover_selected,
    sync_all,
    sync_selected,
)

__all__ = [
    "apply_discovery",
    "create_universe",
    "delete_selected",
    "discover_selected",
    "open_app_settings",
    "prepare_launch",
    "rename_universe",
    "sync_all",
    "sync_selected",
]


def open_app_settings(app: Any) -> None:
    open_settings(app, app.settings_store)


def create_universe(app: Any) -> None:
    name = prompt_universe_name(
        app,
        title="Nouvel Univers",
        used_names=set(cast(list[str], app.workspace.names())),
    )
    if name:
        universe = cast(dict[str, Any], app.workspace.create(name))
        apply_discovery(app, universe)
        app.refresh(str(universe["id"]))


def rename_universe(app: Any) -> None:
    universe = cast(dict[str, Any] | None, app.workspace.get(app.selected_id() or ""))
    if universe is None:
        QMessageBox.information(
            app, "Renommer", "Sélectionnez d'abord un Univers."
        )
        return
    name = prompt_universe_name(
        app,
        title="Renommer l'Univers",
        used_names=set(
            cast(list[str], app.workspace.names(exclude=str(universe["id"])))
        ),
        initial=str(universe.get("name", "")),
    )
    if name:
        app.workspace.rename(str(universe["id"]), name)
        apply_discovery(app, universe)
        app.refresh(str(universe["id"]))


def delete_selected(app: Any) -> None:
    uid = cast(str | None, app.selected_id())
    universe = cast(dict[str, Any] | None, app.workspace.get(uid or ""))
    if universe is None:
        QMessageBox.information(
            app, "Suppression", "Sélectionnez d'abord un Univers."
        )
        return
    question = f"Supprimer l'Univers « {universe['name']} » et toutes ses données ?"
    if (
        QMessageBox.question(app, "Suppression", question)
        == QMessageBox.StandardButton.Yes
    ):
        app.workspace.delete_universe(uid)
        app.refresh()


def prepare_launch(app: Any) -> None:
    uid = cast(str | None, app.selected_id())
    universe = cast(dict[str, Any] | None, app.workspace.get(uid or ""))
    if universe is None:
        QMessageBox.information(
            app, "Pré-exécution", "Sélectionnez d'abord un Univers."
        )
        return
    u_id = str(universe["id"])
    candidates = cast(list[dict[str, Any]], app.workspace.candidates_for(u_id))
    active = [item for item in candidates if item.get("status") == "active"]
    base = app.settings_store.load()
    caps = dict(app.workspace.capabilities_for(u_id) or {})
    crawl = dict(caps.get("crawl") or {})
    seeded = replace(
        base,
        max_pages_per_source=int(crawl.get("max_pages", base.max_pages_per_source)),
        max_depth=int(crawl.get("max_depth", base.max_depth)),
        same_host_only=bool(crawl.get("same_host_only", base.same_host_only)),
        allowed_languages=tuple(
            caps.get("allowed_languages") or base.allowed_languages
        ),
    )
    plan = open_preflight(app, seeded, (u_id,), len(active))
    if plan:
        s = plan.settings
        crawl.update(
            {
                "max_pages": s.max_pages_per_source,
                "max_depth": s.max_depth,
                "same_host_only": s.same_host_only,
            }
        )
        caps["crawl"] = crawl
        caps["allowed_languages"] = list(s.allowed_languages)
        app.workspace.set_capabilities(u_id, caps)
        app.last_plan = plan
        app.start_execution(plan)
