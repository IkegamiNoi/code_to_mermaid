







from __future__ import annotations

from src.analyzer.model import CodeModel

from ._ids import (
    category_of,
    cls_id,
    func_id,
    mod_id,
    resolve_collapsed,
    short_label,
    sort_edges,
)
from .model import GraphEdge, GraphNode, RelationGraph
from .options import GraphOptions


def build_callgraph(model: CodeModel, options: GraphOptions | None = None) -> RelationGraph:
    
    opts = options or GraphOptions()

                                          
                                                      
                                     
    class_full_ids: dict[str, tuple[str, str]] = {
        func_id(c.module, c.name): (c.module, c.name) for c in model.classes
    }

    nodes = _build_nodes(model, opts)
    order_index = {node.id: i for i, node in enumerate(nodes)}
    edges = _build_edges(model, class_full_ids, order_index)

    return RelationGraph(
        diagram_type="callgraph",
        flow_direction=opts.flow_direction,
        nodes=nodes,
        edges=edges,
    )


def _build_nodes(model: CodeModel, opts: GraphOptions) -> list[GraphNode]:
    
    classes_by_module: dict[str, list] = {}
    for c in model.classes:
        classes_by_module.setdefault(c.module, []).append(c)
    functions_by_module: dict[str, list] = {}
    for f in model.functions:
        functions_by_module.setdefault(f.module, []).append(f)

    nodes: list[GraphNode] = []
    for module in sorted(model.modules, key=lambda m: m.name):
        mname = module.name
        category = category_of(mname, opts.category_enabled)
        nodes.append(
            GraphNode(
                id=mod_id(mname),
                label=short_label(mname),
                kind="container",
                parent=None,
                category=category,
                collapsed=resolve_collapsed(True, opts.collapsed_mode),                    
            )
        )

                                               
        defs: list[tuple[int, int, str, object]] = []
        for c in classes_by_module.get(mname, []):
            defs.append((c.lineno, 0, c.name, c))
        for f in functions_by_module.get(mname, []):
            defs.append((f.lineno, 1, f.qualname, f))
        defs.sort(key=lambda d: (d[0], d[1], d[2]))

        for _, rank, _, obj in defs:
            if rank == 0:           
                nodes.append(
                    GraphNode(
                        id=cls_id(mname, obj.name),
                        label=obj.name,
                        kind="container",
                        parent=mod_id(mname),
                        category=category,
                        collapsed=resolve_collapsed(False, opts.collapsed_mode),
                    )
                )
            else:             
                parent = cls_id(mname, obj.class_name) if obj.class_name else mod_id(mname)
                nodes.append(
                    GraphNode(
                        id=func_id(mname, obj.qualname),
                        label=short_label(obj.qualname),
                        kind="ordinary",
                        parent=parent,
                        category=category,
                        collapsed=False,
                    )
                )
    return nodes


def _build_edges(
    model: CodeModel,
    class_full_ids: dict[str, tuple[str, str]],
    order_index: dict[str, int],
) -> list[GraphEdge]:
    
    seen: set[tuple[str, str]] = set()
    raw: list[GraphEdge] = []
    for ce in model.calls:
        if ce.caller == ce.callee:                                 
            continue
        dst = ce.callee
        if dst in class_full_ids:                                      
            module, name = class_full_ids[dst]
            dst = cls_id(module, name)
        key = (ce.caller, dst)
        if key in seen:
            continue
        seen.add(key)
        raw.append(GraphEdge(src=ce.caller, dst=dst, type="calls"))
    return sort_edges(raw, order_index)
