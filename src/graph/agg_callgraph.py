








from __future__ import annotations

from src.analyzer.model import CodeModel

from ._ids import func_id, mod_id, sort_edges
from ._packages import build_package_and_module_nodes
from .model import GraphEdge, RelationGraph
from .options import GraphOptions


def build_agg_callgraph(model: CodeModel, options: GraphOptions | None = None) -> RelationGraph:
    
    opts = options or GraphOptions()

    nodes = build_package_and_module_nodes(model.modules, opts)
    order_index = {node.id: i for i, node in enumerate(nodes)}
    edges = _build_edges(model, order_index)

    return RelationGraph(
        diagram_type="agg_callgraph",
        flow_direction=opts.flow_direction,
        nodes=nodes,
        edges=edges,
    )


def _module_of(model: CodeModel) -> dict[str, str]:
    
    mapping: dict[str, str] = {}
    for f in model.functions:
        mapping[func_id(f.module, f.qualname)] = f.module
    for c in model.classes:                                      
        mapping[func_id(c.module, c.name)] = c.module
    return mapping


def _build_edges(model: CodeModel, order_index: dict[str, int]) -> list[GraphEdge]:
    
    module_of = _module_of(model)

                                                      
    seen_fn: set[tuple[str, str]] = set()
    counts: dict[tuple[str, str], int] = {}
    for ce in model.calls:
        if ce.caller == ce.callee:
            continue
        fn_key = (ce.caller, ce.callee)
        if fn_key in seen_fn:
            continue
        seen_fn.add(fn_key)

        caller_mod = module_of[ce.caller]
        callee_mod = module_of[ce.callee]
        if caller_mod == callee_mod:                   
            continue
        pair = (caller_mod, callee_mod)
        counts[pair] = counts.get(pair, 0) + 1                     

    raw = [
        GraphEdge(src=mod_id(caller_mod), dst=mod_id(callee_mod), type="calls", weight=weight)
        for (caller_mod, callee_mod), weight in counts.items()
    ]
    return sort_edges(raw, order_index)
