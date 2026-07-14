







from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.export._shared import first_appearance_categories
from src.graph.model import RelationGraph

                                        
_SEPARATORS = (",", ":")


def _dumps(obj: Any) -> str:
    
    return json.dumps(obj, ensure_ascii=False, separators=_SEPARATORS)


def render_content(graph: RelationGraph) -> str:
    




    categories = first_appearance_categories(graph.nodes)
    category_enabled = bool(categories)

    nodes: dict[str, dict[str, Any]] = {}
    for node in graph.nodes:
        entry: dict[str, Any] = {"text": node.label}
        if node.kind == "container":
            entry["kind"] = "container"
        if category_enabled and node.category:
            entry["category"] = node.category
        nodes[node.id] = entry

    obj: dict[str, Any] = {"nodes": nodes}
    if categories:
        obj["categories"] = categories
    return _dumps(obj)


def render_structure(graph: RelationGraph) -> str:
    





    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for edge in graph.edges:
        if edge.src == edge.dst:
            continue
        key = (edge.src, edge.dst, edge.type)
        if key in seen:
            continue
        seen.add(key)
        entry: dict[str, Any] = {"from": edge.src, "to": edge.dst, "type": edge.type}
        if edge.weight is not None:
            entry["weight"] = edge.weight
        edges.append(entry)

    hierarchy: dict[str, str] = {}
    for node in graph.nodes:
        if node.parent is not None:
            hierarchy[node.id] = node.parent

    return _dumps({"edges": edges, "hierarchy": hierarchy})


def render_layout(graph: RelationGraph) -> str:
    



    collapsed: dict[str, bool] = {}
    for node in graph.nodes:
        if node.kind == "container" and node.collapsed:
            collapsed[node.id] = True

    return _dumps(
        {
            "layout_mode": "auto",
            "flow_direction": graph.flow_direction,
            "view_center_node_id": None,
            "collapsed": collapsed,
        }
    )


def write_json_bundle(graph: RelationGraph, out_dir: str | Path, base: str) -> Path:
    



    bundle_dir = Path(out_dir) / f"{base}_{graph.diagram_type}"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "content.json": render_content(graph),
        "structure.json": render_structure(graph),
        "layout.json": render_layout(graph),
    }
    for name, text in files.items():
        (bundle_dir / name).write_text(text, encoding="utf-8", newline="")
    return bundle_dir
