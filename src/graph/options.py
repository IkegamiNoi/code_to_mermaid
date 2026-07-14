





from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .model import FlowDirection

                                                      
CollapsedMode = Literal["auto", "all", "none"]


@dataclass(frozen=True)
class GraphOptions:
    

    flow_direction: FlowDirection = "TD"                                
    category_enabled: bool = True                                           
    collapsed_mode: CollapsedMode = "auto"                          
