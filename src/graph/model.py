





from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

NodeKind = Literal["ordinary", "container"]
EdgeType = Literal["calls", "imports", "inherits", "has"]
FlowDirection = Literal["TD", "LR"]
DiagramType = Literal["callgraph", "module_deps", "class_diagram", "agg_callgraph"]


@dataclass(frozen=True)
class GraphNode:
    

    id: str                                                                 
    label: str                                 
    kind: NodeKind                                            
    parent: str | None = None                                  
    category: str | None = None                             
    collapsed: bool = False                                 


@dataclass(frozen=True)
class GraphEdge:
    

    src: str                                  
    dst: str                                  
    type: EdgeType                                                            
    weight: int | None = None                                  


@dataclass(frozen=True)
class RelationGraph:
    

    diagram_type: DiagramType
    flow_direction: FlowDirection
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
