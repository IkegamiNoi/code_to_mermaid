






from __future__ import annotations

from collections.abc import Sequence

from src.graph.model import GraphNode


def first_appearance_categories(nodes: Sequence[GraphNode]) -> list[str]:
    



    seen: set[str] = set()
    ordered: list[str] = []
    for node in nodes:
        category = node.category
        if category and category not in seen:
            seen.add(category)
            ordered.append(category)
    return ordered
