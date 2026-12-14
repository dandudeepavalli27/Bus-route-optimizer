"""Common result object returned by both search algorithms."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Hashable


@dataclass
class SearchResult:
    algorithm: str
    found: bool
    path: list[Hashable] = field(default_factory=list)
    cost: float | None = None          # BFS: number of edges, Dijkstra: total weight
    visited_count: int = 0             # nodes dequeued (BFS) / settled (Dijkstra)
    discovered_count: int = 0          # nodes ever placed in the queue / heap
    edges_explored: int = 0            # adjacency entries examined
    queue_peak: int = 0                # largest queue / heap size seen
    stale_pops: int = 0                # Dijkstra only: outdated heap entries skipped
    time_ms: float = 0.0
    message: str = ""
    steps: list[dict] = field(default_factory=list)
    steps_truncated: bool = False
    discovered_at: dict = field(default_factory=dict)  # node -> step index
    visited_at: dict = field(default_factory=dict)     # node -> step index
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def n_edges(self) -> int | None:
        return len(self.path) - 1 if self.found else None
