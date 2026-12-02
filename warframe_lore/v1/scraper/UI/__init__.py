"""PySide6 desktop UI adapter for the v1 scraping workshop."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .models import UniverseWorkspace, empty_data
from .workspace import WorkshopWorkspace

if TYPE_CHECKING:
    from .app import AtelierApp

MOCK_DATA = empty_data()

__all__ = [
    "MOCK_DATA",
    "AtelierApp",
    "UniverseWorkspace",
    "WorkshopWorkspace",
    "empty_data",
]


def __getattr__(name: str) -> Any:
    if name == "AtelierApp":
        from .app import AtelierApp

        return AtelierApp
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
