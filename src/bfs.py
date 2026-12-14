"""Breadth-First Search, implemented manually.

BFS explores the graph level by level from the source(s) using a FIFO queue.
In an unweighted graph the first time a node is discovered it is reached by a
path with the minimum possible number of edges, so BFS returns a
fewest-edges path. It does NOT consider geographic distance or bus transfers.

Multi-source: all source nodes start in the queue at level 0. This is
equivalent to adding a virtual super-source joined to each of them.

Complexity: O(V + E) time, O(V) extra space.
"""
from __future__ import annotations

import time
from collections import deque
from typing import Hashable, Iterable, Mapping

from .result import SearchResult

PSEUDOCODE = """\
BFS(G, s, t):
    for each v in V: visited[v] = false
    visited[s] = true;  parent[s] = NIL
    Q = empty FIFO queue;  ENQUEUE(Q, s)
    while Q is not empty:
        u = DEQUEUE(Q)
        for each v in Adj[u]:
            if not visited[v]:
                visited[v] = true
                parent[v] = u
                if v == t: return PATH(parent, t)
                ENQUEUE(Q, v)
    return "no path\""""


def _reconstruct(parent: dict, node) -> list:
    path = [node]
    while parent[node] is not None:
        node = parent[node]
        path.append(node)
    path.reverse()
    return path


def bfs(
    adj: Mapping[Hashable, Iterable[Hashable]],
    sources: Hashable | Iterable[Hashable],
    targets: Hashable | Iterable[Hashable],
    record: bool = False,
    max_record_steps: int = 5000,
    queue_preview: int = 12,
    label=lambda n: str(n),
) -> SearchResult:
    """Find a fewest-edges path from any source to any target.

    ``adj`` maps node -> iterable of neighbour nodes (directed).
    When ``record`` is True, one state per dequeue is stored for animation.
    """
    srcs = [sources] if not isinstance(sources, (list, tuple, set, frozenset)) else list(sources)
    tgts = {targets} if not isinstance(targets, (list, tuple, set, frozenset)) else set(targets)
    res = SearchResult(algorithm="BFS", found=False)
    if not srcs or not tgts:
        res.message = "Source and destination must both be selected."
        return res
    unknown = [n for n in list(srcs) + list(tgts) if n not in adj]
    if unknown:
        res.message = f"Unknown stop id(s): {', '.join(map(str, unknown[:5]))}"
        return res

    t0 = time.perf_counter()
    parent: dict = {}
    level: dict = {}
    q: deque = deque()
    for s in dict.fromkeys(srcs):  # de-duplicate, keep order
        parent[s] = None
        level[s] = 0
        q.append(s)
        res.discovered_at[s] = 0
    res.discovered_count = len(q)
    res.queue_peak = len(q)

    if record:
        res.steps.append({
            "type": "init", "current": None, "queue": list(q)[:queue_preview], "queue_size": len(q),
            "neighbors": [], "visited_count": 0,
            "explanation": f"Start: mark the source stop(s) as visited and put them in the queue "
                           f"({len(q)} node(s) at level 0).",
        })

    hit = next((s for s in srcs if s in tgts), None)
    if hit is not None:
        res.found, res.path, res.cost = True, [hit], 0
        res.message = "Source and destination are the same stop."
        res.time_ms = (time.perf_counter() - t0) * 1000
        return res

    step = 0
    while q:
        u = q.popleft()
        step += 1
        res.visited_count += 1
        res.visited_at[u] = step
        examined = []
        found_node = None
        for v in adj.get(u, ()):
            res.edges_explored += 1
            if v in parent:
                examined.append((v, "already visited"))
                continue
            parent[v] = u
            level[v] = level[u] + 1
            res.discovered_count += 1
            res.discovered_at[v] = step
            if v in tgts:
                examined.append((v, "TARGET reached"))
                found_node = v
                break
            q.append(v)
            examined.append((v, "enqueued"))
        res.queue_peak = max(res.queue_peak, len(q))

        if record and len(res.steps) < max_record_steps:
            n_new = sum(1 for _, a in examined if a == "enqueued")
            n_old = sum(1 for _, a in examined if a == "already visited")
            expl = (f"Dequeue '{label(u)}' (level {level[u]}). Examine its {len(examined)} outgoing "
                    f"edge(s): {n_new} new neighbour(s) enqueued at level {level[u] + 1}, "
                    f"{n_old} already visited and skipped.")
            if found_node is not None:
                expl += (f" Neighbour '{label(found_node)}' is the destination, so BFS stops: "
                         f"no path with fewer than {level[found_node]} edges can exist because "
                         f"all shallower levels were fully explored first.")
            res.steps.append({
                "type": "found" if found_node is not None else "dequeue",
                "current": u, "level": level[u],
                "queue": list(q)[:queue_preview], "queue_size": len(q),
                "neighbors": examined, "visited_count": res.visited_count,
                "explanation": expl,
            })
        elif record:
            res.steps_truncated = True

        if found_node is not None:
            res.found = True
            res.path = _reconstruct(parent, found_node)
            res.cost = len(res.path) - 1
            res.message = f"Path found with {res.cost} edge(s)."
            break

    if not res.found:
        res.message = ("No path exists: the destination cannot be reached from the source "
                       "using the directed trip connections in the dataset.")
        if record and len(res.steps) < max_record_steps:
            res.steps.append({"type": "exhausted", "current": None, "queue": [], "queue_size": 0,
                              "neighbors": [], "visited_count": res.visited_count,
                              "explanation": "The queue is empty and the destination was never "
                                             "discovered, so no path exists."})
    res.time_ms = (time.perf_counter() - t0) * 1000
    res.extra["level"] = {n: level[n] for n in res.path} if res.found else {}
    return res
