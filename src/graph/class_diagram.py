







from __future__ import annotations

from src.analyzer.model import CodeModel

from ._ids import category_of, cls_id, mod_id, resolve_collapsed, short_label, sort_edges
from .model import GraphEdge, GraphNode, RelationGraph
from .options import GraphOptions


def build_class_diagram(model: CodeModel, options: GraphOptions | None = None) -> RelationGraph:
    
    opts = options or GraphOptions()

    classes_by_module: dict[str, list] = {}
    for c in model.classes:
        classes_by_module.setdefault(c.module, []).append(c)

                                                         
                                                                      
    cls_id_by_name: dict[str, str] = {c.name: cls_id(c.module, c.name) for c in model.classes}

    nodes = _build_nodes(model, classes_by_module, opts)
    order_index = {node.id: i for i, node in enumerate(nodes)}
    edges = _build_edges(model, cls_id_by_name, order_index)

    return RelationGraph(
        diagram_type="class_diagram",
        flow_direction=opts.flow_direction,
        nodes=nodes,
        edges=edges,
    )


def _build_nodes(
    model: CodeModel, classes_by_module: dict[str, list], opts: GraphOptions
) -> list[GraphNode]:
    
    nodes: list[GraphNode] = []
    for module in sorted(model.modules, key=lambda m: m.name):
        mname = module.name
        module_classes = classes_by_module.get(mname)
        if not module_classes:                             
            continue
        category = category_of(mname, opts.category_enabled)
        nodes.append(
            GraphNode(
                id=mod_id(mname),
                label=short_label(mname),
                kind="container",
                parent=None,
                category=category,
                collapsed=resolve_collapsed(False, opts.collapsed_mode),
            )
        )
        for c in sorted(module_classes, key=lambda c: (c.lineno, c.name)):
            nodes.append(
                GraphNode(
                    id=cls_id(mname, c.name),
                    label=c.name,
                    kind="ordinary",
                    parent=mod_id(mname),
                    category=category,
                    collapsed=False,
                )
            )
    return nodes


def _build_edges(
    model: CodeModel, cls_id_by_name: dict[str, str], order_index: dict[str, int]
) -> list[GraphEdge]:
    




                                               
    valid_cls_ids: set[str] = {cls_id(c.module, c.name) for c in model.classes}

    seen: set[tuple[str, str, str]] = set()
    raw: list[GraphEdge] = []

    def add(src: str, dst: str, edge_type: str) -> None:
        key = (src, dst, edge_type)
        if key in seen:
            return
        seen.add(key)
        raw.append(GraphEdge(src=src, dst=dst, type=edge_type))

    def resolve_endpoint(name: str, module: str | None) -> str | None:
        
        if module is not None:
            full_id = cls_id(module, name)
            return full_id if full_id in valid_cls_ids else None
        return cls_id_by_name.get(name)

                                              
    for c in model.classes:
        child_id = cls_id(c.module, c.name)
        for base in c.bases:
            if not base.resolved:
                continue
            base_id = resolve_endpoint(base.name, base.base_module)
            if base_id is None:
                continue
            add(child_id, base_id, "inherits")

                                                        
    for comp in model.compositions:
        holder_id = resolve_endpoint(comp.holder, comp.holder_module)
        held_id = resolve_endpoint(comp.held, comp.held_module)
        if holder_id is None or held_id is None:
            continue
        add(holder_id, held_id, "has")

    return sort_edges(raw, order_index)
