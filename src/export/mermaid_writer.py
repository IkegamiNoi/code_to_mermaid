







from __future__ import annotations

import re
from pathlib import Path

from src.export._shared import first_appearance_categories
from src.graph.model import GraphEdge, GraphNode, RelationGraph

                                                                   
_CATEGORY_PALETTE: tuple[str, ...] = (
    "#dbeafe",
    "#dcfce7",
    "#fef3c7",
    "#fce7f3",
    "#ede9fe",
    "#fee2e2",
    "#ccfbf1",
    "#ffedd5",
)

_INVALID_ID_CHARS = re.compile(r"[^A-Za-z0-9_]")


def _sanitize_id(node_id: str) -> str:
    



    text = node_id.replace("::", "__").replace(".", "_")
    text = _INVALID_ID_CHARS.sub("_", text)
    if text and text[0].isdigit():
        text = "n_" + text
    return text


def _mermaid_ids(nodes: list[GraphNode]) -> dict[str, str]:
    
    used: set[str] = set()
    mapping: dict[str, str] = {}
    for node in nodes:
        base = _sanitize_id(node.id)
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used.add(candidate)
        mapping[node.id] = candidate
    return mapping


def _escape_label(label: str) -> str:
    
    return label.replace('"', "#quot;")


def _children_by_parent(nodes: list[GraphNode]) -> dict[str | None, list[GraphNode]]:
    
    grouped: dict[str | None, list[GraphNode]] = {}
    for node in nodes:
        grouped.setdefault(node.parent, []).append(node)
    return grouped


def _emit_level(
    parent: str | None,
    depth: int,
    grouped: dict[str | None, list[GraphNode]],
    ids: dict[str, str],
    out: list[str],
) -> None:
    
    indent = "  " * depth
    siblings = grouped.get(parent, [])
    for node in siblings:
        if node.kind == "container":
            out.append(f'{indent}subgraph {ids[node.id]}["{_escape_label(node.label)}"]')
            _emit_level(node.id, depth + 1, grouped, ids, out)
            out.append(f"{indent}end")
    for node in siblings:
        if node.kind != "container":
            out.append(f'{indent}{ids[node.id]}["{_escape_label(node.label)}"]')


def _edge_notation(edge: GraphEdge, src: str, dst: str) -> str:
    
    if edge.type == "has":
        return f"{src} -.->|has| {dst}"
    if edge.type == "inherits":
        return f"{src} -->|inherits| {dst}"
    if edge.type == "calls" and edge.weight is not None:
        return f"{src} -->|{edge.weight}| {dst}"
                                     
    return f"{src} --> {dst}"


def render_mermaid(graph: RelationGraph, *, source: str, wrap_markdown: bool = False) -> str:
    




    ids = _mermaid_ids(graph.nodes)
    lines: list[str] = []

                
    lines.append("%% code_to_mermaid v1")
    lines.append(f"%% diagram: {graph.diagram_type}")
    lines.append(f"%% source: {source}")
    for node in graph.nodes:
        lines.append(f"%% id: {ids[node.id]} = {node.id}")
    for node in graph.nodes:
        if node.kind == "container" and node.collapsed:
            lines.append(f"%% collapsed: {ids[node.id]}")

                                                     
    lines.append(f"flowchart {graph.flow_direction}")
    grouped = _children_by_parent(graph.nodes)
    _emit_level(None, 1, grouped, ids, lines)
    for edge in graph.edges:
        lines.append("  " + _edge_notation(edge, ids[edge.src], ids[edge.dst]))

                                                     
    categories = first_appearance_categories(graph.nodes)
    for index, category in enumerate(categories):
        class_name = f"cat_{_sanitize_id(category)}"
        color = _CATEGORY_PALETTE[index % len(_CATEGORY_PALETTE)]
        lines.append(f"  classDef {class_name} fill:{color}")
        members = [ids[node.id] for node in graph.nodes if node.category == category]
        lines.append(f"  class {','.join(members)} {class_name}")

    body = "\n".join(lines) + "\n"
    if wrap_markdown:
        return "```mermaid\n" + body + "```\n"
    return body


def write_mermaid(
    graph: RelationGraph,
    out_dir: str | Path,
    base: str,
    *,
    source: str,
    wrap_markdown: bool = False,
) -> Path:
    



    extension = ".md" if wrap_markdown else ".mmd"
    path = Path(out_dir) / f"{base}_{graph.diagram_type}{extension}"
    text = render_mermaid(graph, source=source, wrap_markdown=wrap_markdown)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path
