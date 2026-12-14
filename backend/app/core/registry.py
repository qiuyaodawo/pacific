from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class PluginRegistry(Generic[T]):
    """Generic registry for pluggable Retrievers, Runtimes, ASRs, and Exporters."""

    def __init__(self) -> None:
        self._items: dict[str, T] = {}

    def register(self, key: str, item: T) -> None:
        self._items[key] = item

    def get(self, key: str) -> T:
        if key not in self._items:
            available = ", ".join(sorted(self._items.keys()))
            raise KeyError(f"Plugin '{key}' not registered. Available: [{available}]")
        return self._items[key]

    def list_keys(self) -> list[str]:
        return sorted(self._items.keys())

    def items(self) -> list[tuple[str, T]]:
        return list(self._items.items())
