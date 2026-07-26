





from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class CallResolution(Enum):
    

    SAME_MODULE = "same_module"                    
    IMPORTED_NAME = "imported_name"                 
    SELF_CLS = "self_cls"                            
    INSTANTIATION = "instantiation"                            
    LOCAL_VAR = "local_var"                        
                                                                    
    THIS_MEMBER = "this_member"                                     
    QUALIFIED = "qualified"                                      
    MEMBER_TYPE = "member_type"                                     
                                                                         
    QT_CONNECT = "qt_connect"                                     
    QT_EMIT = "qt_emit"                                   
                                                                    
    QML_HANDLER = "qml_handler"                                                
    QML_ID_REF = "qml_id_ref"                                                        


@dataclass(frozen=True)
class BaseRef:
    

    name: str                                      
    resolved: bool                                        
    base_module: str | None = None                                  


@dataclass(frozen=True)
class Module:
    

    name: str                        
    path: str                     


@dataclass(frozen=True)
class ClassInfo:
    

    name: str                             
    module: str                                       
    bases: tuple[BaseRef, ...]                    
    lineno: int                          


@dataclass(frozen=True)
class FunctionInfo:
    

    qualname: str                                                     
    module: str                                       
    class_name: str | None                                   
    lineno: int                          


@dataclass(frozen=True)
class CallEdge:
    

    caller: str                                    
    callee: str                                    
    resolution: CallResolution              


@dataclass(frozen=True)
class ImportEdge:
    

    from_module: str
    to_module: str


@dataclass(frozen=True)
class CompositionEdge:
    

    holder: str                              
    held: str                                 
    holder_module: str | None = None                             
    held_module: str | None = None                                      


@dataclass
class CodeModel:
    

    modules: list[Module] = field(default_factory=list)
    classes: list[ClassInfo] = field(default_factory=list)
    functions: list[FunctionInfo] = field(default_factory=list)
    calls: list[CallEdge] = field(default_factory=list)
    imports: list[ImportEdge] = field(default_factory=list)
    compositions: list[CompositionEdge] = field(default_factory=list)

                                      
    skipped_files: list[str] = field(default_factory=list)                      
    unresolved_call_count: int = 0                                           
    self_recursive_call_count: int = 0                                          
