"""Dijkstra's shortest-path algorithm with a binary heap, implemented manually.

Dijkstra repeatedly settles the unsettled node with the smallest tentative
distance. With non-negative weights, that distance can never improve later,
so when the destination is settled its distance is minimal. It minimises the
total edge weight, NOT the number of stops.

Lazy-deletion variant: when a distance improves we push a new heap entry and
skip outdated ("stale") entries when they are popped.

Complexity (adjacency list + binary heap): O((V + E) log V) time, O(V + E) space.
"""
from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Hashable, Iterable, Mapping

from .result import SearchResult

PSEUDOCODE = """\
DIJKSTRA(G, w, s, t):
    for each v in V: dist[v] = INF;  parent[v] = NIL
    dist[s] = 0
    PQ = min-heap;  PUSH(PQ, (0, s))
    while PQ is not empty:
        (d, u) = POP-MIN(PQ)
        if u already settled: continue      # stale entry
        settle u
        if u == t: return PATH(parent, t), d
        for each (v, w_uv) in Adj[u]:
            if dist[u] + w_uv < dist[v]:     # relaxation
                dist[v] = dist[u] + w_uv
                parent[v] = u
                PUSH(PQ, (dist[v], v))
    return "no path\""""


def dijkstra(
    adj: Mapping[Hashable, Iterable[tuple[Hashable, float]]],
    sources: Hashable | Iterable[Hashable],
    targets: Hashable | Iterable[Hashable],
    record: bool = False,
    max_record_steps: int = 5000,
    pq_preview: int = 10,
    label=lambda n: str(n),
    unit: str = "",
) -> SearchResult:
    """Minimum-total-weight path from any source to any target.

    ``adj`` maps node -> iterable of (neighbour, weight). Raises ValueError on a
    negative weight (Dijkstra's correctness requires non-negative weights).
    """
    srcs = [sources] if not isinstance(sources, (list, tuple, set, frozenset)) else list(sources)
    tgts = {targets} if not isinstance(targets, (list, tuple, set, frozenset)) else set(targets)
    res = SearchResult(algorithm="Dijkstra", found=False)
    if not srcs or not tgts:
        res.message = "Source and destination must both be selected."
        return res
    unknown = [n for n in list(srcs) + list(tgts) if n not in adj]
    if unknown:
        res.message = f"Unknown stop id(s): {', '.join(map(str, unknown[:5]))}"
        return res

    t0 = time.perf_counter()
    dist: dict = {}
    parent: dict = {}
    settled: set = set()
    counter = itertools.count()  # tie-breaker keeps heap ordering deterministic
    heap: list = []
    for s in dict.fromkeys(srcs):
        dist[s] = 0.0
        parent[s] = None
        heapq.heappush(heap, (0.0, next(counter), s))
        res.discovered_at[s] = 0
    res.discovered_count = len(heap)
    res.queue_peak = len(heap)

    def pq_head():
        out = []
        for d, _, n in heapq.nsmallest(pq_preview * 3, heap):
            if n not in settled and d == dist.get(n):
                out.append((n, d))
                if len(out) == pq_preview:
                    break
        return out

    if record:
        res.steps.append({
            "type": "init", "current": None, "dist": 0.0, "pq": pq_head(), "pq_size": len(heap),
            "relaxations": [], "settled_count": 0,
            "explanation": "Start: tentative distance 0 for the source stop(s), infinity for every "
                           "other stop. Push the source(s) into the min-priority queue.",
        })

    hit = next((s for s in srcs if s in tgts), None)
    if hit is not None:
        res.found, res.path, res.cost = True, [hit], 0.0
        res.message = "Source and destination are the same stop."
        res.time_ms = (time.perf_counter() - t0) * 1000
        return res

    step = 0
    stale_since_last = 0
    while heap:
        d, _, u = heapq.heappop(heap)
        if u in settled or d > dist[u]:
            res.stale_pops += 1
            stale_since_last += 1
            continue
        settled.add(u)
        step += 1
        res.visited_count += 1
        res.visited_at[u] = step
        is_target = u in tgts
        relax = []
        if not is_target:
            for v, w in adj.get(u, ()):
                res.edges_explored += 1
                if w < 0:
                    raise ValueError(f"Negative edge weight {w} on {u}->{v}; Dijkstra requires w >= 0.")
                if v in settled:
                    relax.append((v, w, dist[v], dist[v], "settled"))
                    continue
                old = dist.get(v, math.inf)
                new = d + w
                if new < old:
                    dist[v] = new
                    parent[v] = u
                    heapq.heappush(heap, (new, next(counter), v))
                    if v not in res.discovered_at:
                        res.discovered_at[v] = step
                        res.discovered_count += 1
                    relax.append((v, w, old, new, "updated"))
                else:
                    relax.append((v, w, old, new, "kept"))
            res.queue_peak = max(res.queue_peak, len(heap))

        if record and len(res.steps) < max_record_steps:
            if is_target:
                expl = (f"Pop '{label(u)}' with the smallest tentative distance {d:.3f}{unit}. It is the "
                        f"destination. Because all weights are non-negative, no unsettled stop can offer "
                        f"a shorter route, so {d:.3f}{unit} is final and the algorithm stops.")
            else:
                n_up = sum(1 for r in relax if r[4] == "updated")
                expl = (f"Pop '{label(u)}' (distance {d:.3f}{unit}) and settle it. Relax its "
                        f"{len(relax)} outgoing edge(s): for each neighbour v, check whether "
                        f"dist[u] + w(u,v) < dist[v]. {n_up} distance(s) improved and were pushed "
                        f"into the priority queue.")
            if stale_since_last:
                expl += f" ({stale_since_last} outdated heap entr{'y' if stale_since_last == 1 else 'ies'} skipped before this pop.)"
            res.steps.append({
                "type": "found" if is_target else "settle", "current": u, "dist": d,
                "pq": pq_head(), "pq_size": len(heap), "relaxations": relax,
                "settled_count": res.visited_count, "explanation": expl,
            })
        elif record:
            res.steps_truncated = True
        stale_since_last = 0

        if is_target:
            path = [u]
            while parent[path[-1]] is not None:
                path.append(parent[path[-1]])
            path.reverse()
            res.found, res.path, res.cost = True, path, d
            res.message = f"Shortest path found: total weight {d:.3f}{unit}."
            break

    if not res.found:
        res.message = ("No path exists: the destination cannot be reached from the source "
                       "using the directed trip connections in the dataset.")
        if record and len(res.steps) < max_record_steps:
            res.steps.append({"type": "exhausted", "current": None, "dist": None, "pq": [], "pq_size": 0,
                              "relaxations": [], "settled_count": res.visited_count,
                              "explanation": "The priority queue is empty and the destination was "
                                             "never settled, so it is unreachable."})
    res.time_ms = (time.perf_counter() - t0) * 1000
    res.extra["dist_along_path"] = [dist[n] for n in res.path] if res.found else []
    return res
