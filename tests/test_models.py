

import unittest

from src.analyzer.model import (
    BaseRef,
    CallEdge,
    CallResolution,
    ClassInfo,
    CodeModel,
    CompositionEdge,
    FunctionInfo,
    ImportEdge,
    Module,
)
from src.graph.model import GraphEdge, GraphNode, RelationGraph


class TestCodeModel(unittest.TestCase):
    def test_frozen_items_equality(self) -> None:
        m1 = Module(name="pkg.mod", path="pkg/mod.py")
        m2 = Module(name="pkg.mod", path="pkg/mod.py")
        self.assertEqual(m1, m2)
        self.assertEqual(hash(m1), hash(m2))

        c1 = ClassInfo(
            name="A",
            module="pkg.mod",
            bases=(BaseRef(name="Base", resolved=True), BaseRef(name="Ext", resolved=False)),
            lineno=3,
        )
        c2 = ClassInfo(
            name="A",
            module="pkg.mod",
            bases=(BaseRef(name="Base", resolved=True), BaseRef(name="Ext", resolved=False)),
            lineno=3,
        )
        self.assertEqual(c1, c2)

        f = FunctionInfo(qualname="A.m", module="pkg.mod", class_name="A", lineno=5)
        call = CallEdge(caller="pkg.mod.A.m", callee="pkg.mod.f", resolution=CallResolution.SELF_CLS)
        imp = ImportEdge(from_module="pkg.mod", to_module="pkg.other")
        comp = CompositionEdge(holder="A", held="B")

        model = CodeModel(
            modules=[m1],
            classes=[c1],
            functions=[f],
            calls=[call],
            imports=[imp],
            compositions=[comp],
            skipped_files=["broken.py"],
            unresolved_call_count=2,
            self_recursive_call_count=1,
        )
        self.assertEqual(model.modules, [m2])
        self.assertEqual(model.calls[0].resolution, CallResolution.SELF_CLS)
        self.assertEqual(model.unresolved_call_count, 2)

    def test_codemodel_defaults_empty(self) -> None:
        model = CodeModel()
        self.assertEqual(model.modules, [])
        self.assertEqual(model.skipped_files, [])
        self.assertEqual(model.self_recursive_call_count, 0)
                                              
        model.modules.append(Module(name="x", path="x.py"))
        self.assertEqual(CodeModel().modules, [])


class TestRelationGraph(unittest.TestCase):
    def test_node_edge_equality_and_defaults(self) -> None:
        n1 = GraphNode(id="mod::pkg.mod", label="mod", kind="container")
        n2 = GraphNode(id="mod::pkg.mod", label="mod", kind="container")
        self.assertEqual(n1, n2)
        self.assertIsNone(n1.parent)
        self.assertFalse(n1.collapsed)

        e = GraphEdge(src="a", dst="b", type="calls")
        self.assertIsNone(e.weight)

        g = RelationGraph(
            diagram_type="callgraph",
            flow_direction="TD",
            nodes=[n1],
            edges=[GraphEdge(src="a", dst="b", type="calls", weight=3)],
        )
        self.assertEqual(g.nodes[0], n2)
        self.assertEqual(g.edges[0].weight, 3)

    def test_relationgraph_defaults_empty(self) -> None:
        g = RelationGraph(diagram_type="module_deps", flow_direction="LR")
        self.assertEqual(g.nodes, [])
        self.assertEqual(g.edges, [])


if __name__ == "__main__":
    unittest.main()
