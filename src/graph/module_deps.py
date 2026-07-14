







from __future__ import annotations

from src.analyzer.model import CodeModel

from ._ids import mod_id, sort_edges
from ._packages import build_package_and_module_nodes
from .model import GraphEdge, RelationGraph
from .options import GraphOptions


def build_module_deps(model: CodeModel, options: GraphOptions | None = None) -> RelationGraph:
    
    opts = options or GraphOptions()

    nodes = build_package_and_module_nodes(model.modules, opts)
    order_index = {node.id: i for i, node in enumerate(nodes)}

                                                        
    raw = [
        GraphEdge(src=mod_id(imp.from_module), dst=mod_id(imp.to_module), type="imports")
        for imp in model.imports
    ]
    edges = sort_edges(raw, order_index)

    return RelationGraph(
        diagram_type="module_deps",
        flow_direction=opts.flow_direction,
        nodes=nodes,
        edges=edges,
    )
