





from __future__ import annotations

from collections.abc import Mapping, Sequence

from .model import GraphEdge
from .options import CollapsedMode


def pkg_id(dotted: str) -> str:
    
    return f"pkg::{dotted}"


def mod_id(dotted: str) -> str:
    
    return f"mod::{dotted}"


def cls_id(module: str, class_name: str) -> str:
    
    return f"cls::{module}.{class_name}"


def func_id(module: str, qualname: str) -> str:
    
    return f"{module}.{qualname}"


def short_label(dotted: str) -> str:
    
    return dotted.rsplit(".", 1)[-1] if dotted else dotted


def category_of(module_dotted: str, enabled: bool) -> str | None:
    
    if not enabled or not module_dotted:
        return None
    return module_dotted.split(".", 1)[0]


def resolve_collapsed(default: bool, mode: CollapsedMode) -> bool:
    
    if mode == "all":
        return True
    if mode == "none":
        return False
    return default               


def sort_edges(edges: Sequence[GraphEdge], order_index: Mapping[str, int]) -> list[GraphEdge]:
    




    fallback = len(order_index) + 1
    return sorted(
        edges,
        key=lambda e: (
            order_index.get(e.src, fallback),
            order_index.get(e.dst, fallback),
            e.type,
        ),
    )
