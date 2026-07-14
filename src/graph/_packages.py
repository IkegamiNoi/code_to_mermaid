





from __future__ import annotations

from collections.abc import Sequence

from src.analyzer.model import Module

from ._ids import category_of, mod_id, pkg_id, resolve_collapsed, short_label
from .model import GraphNode
from .options import GraphOptions


def _parent_pkg_id(dotted: str) -> str | None:
    
    if "." not in dotted:
        return None
    return pkg_id(dotted.rsplit(".", 1)[0])


def build_package_and_module_nodes(
    modules: Sequence[Module], options: GraphOptions
) -> list[GraphNode]:
    




    package_names: set[str] = set()
    for module in modules:
        segments = module.name.split(".")
        for i in range(1, len(segments)):
            package_names.add(".".join(segments[:i]))

                                                          
    entries: list[tuple[str, int, GraphNode]] = []

    for name in package_names:
        entries.append(
            (
                name,
                0,
                GraphNode(
                    id=pkg_id(name),
                    label=short_label(name),
                    kind="container",
                    parent=_parent_pkg_id(name),
                    category=category_of(name, options.category_enabled),
                    collapsed=resolve_collapsed(False, options.collapsed_mode),
                ),
            )
        )

    for module in modules:
        entries.append(
            (
                module.name,
                1,
                GraphNode(
                    id=mod_id(module.name),
                    label=short_label(module.name),
                    kind="ordinary",
                    parent=_parent_pkg_id(module.name),
                    category=category_of(module.name, options.category_enabled),
                    collapsed=False,
                ),
            )
        )

    entries.sort(key=lambda entry: (entry[0], entry[1]))
    return [node for _, _, node in entries]
