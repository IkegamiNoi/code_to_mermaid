





import unittest

from src.analyzer.model import (
    BaseRef,
    ClassInfo,
    CodeModel,
    CompositionEdge,
    FunctionInfo,
    ImportEdge,
    Module,
)
from src.analyzer.lang.python.module_parser import parse_module
from src.analyzer.lang.python.resolver import build_code_model
from src.graph.agg_callgraph import build_agg_callgraph
from src.graph.callgraph import build_callgraph
from src.graph.class_diagram import build_class_diagram
from src.graph.module_deps import build_module_deps
from src.graph.options import GraphOptions


def _parse(name, source, *, is_package=False):
    return parse_module(source, module_name=name, path=f"{name}.py", is_package=is_package)


def _by_id(graph):
    return {n.id: n for n in graph.nodes}


def _edge_set(graph):
    return {(e.src, e.dst, e.type) for e in graph.edges}


class TestCallgraph(unittest.TestCase):
    def _model(self):
        src = (
            "class Base:\n"
            "    def helper(self):\n"
            "        pass\n\n"
            "class Child(Base):\n"
            "    def run(self):\n"
            "        self.helper()\n\n"
            "def top():\n"
            "    pass\n"
        )
        return build_code_model([_parse("m", src)])

    def test_nodes_ids_kinds_parents(self):
        g = build_callgraph(self._model())
        nodes = _by_id(g)
                                                                      
        self.assertEqual(nodes["mod::m"].kind, "container")
        self.assertIsNone(nodes["mod::m"].parent)
        self.assertEqual(nodes["cls::m.Base"].kind, "container")
        self.assertEqual(nodes["cls::m.Base"].parent, "mod::m")
        self.assertEqual(nodes["m.Base.helper"].kind, "ordinary")
        self.assertEqual(nodes["m.Base.helper"].parent, "cls::m.Base")
        self.assertEqual(nodes["m.Base.helper"].label, "helper")
        self.assertEqual(nodes["m.Child.run"].parent, "cls::m.Child")
                       
        self.assertIn("m.top", nodes)
        self.assertEqual(nodes["m.top"].parent, "mod::m")

    def test_collapsed_default_mod_true_cls_false(self):
        g = build_callgraph(self._model())
        nodes = _by_id(g)
        self.assertTrue(nodes["mod::m"].collapsed)                     
        self.assertFalse(nodes["cls::m.Base"].collapsed)
        self.assertFalse(nodes["m.top"].collapsed)                       

    def test_edges_and_self_recursion_excluded(self):
        g = build_callgraph(self._model())
        self.assertIn(("m.Child.run", "m.Base.helper", "calls"), _edge_set(g))
                    
        recursive = build_code_model([_parse("r", "def f():\n    f()\n")])
        gr = build_callgraph(recursive)
        self.assertEqual(gr.edges, [])
        self.assertIn("r.f", _by_id(gr))              

    def test_instantiation_without_init_maps_to_cls_container(self):
        src = "class C:\n    pass\n\ndef make():\n    C()\n"
        g = build_callgraph(build_code_model([_parse("m", src)]))
        nodes = _by_id(g)
                                                         
        self.assertIn(("m.make", "cls::m.C", "calls"), _edge_set(g))
        self.assertIn("cls::m.C", nodes)

    def test_edge_dedup_multiple_resolutions(self):
                                                
        src = (
            "class C:\n"
            "    def run(self):\n"
            "        pass\n\n"
            "def use():\n"
            "    x = C()\n"
            "    x.run()\n"
            "    x.run()\n"
        )
        g = build_callgraph(build_code_model([_parse("m", src)]))
        calls = [(e.src, e.dst) for e in g.edges]
        self.assertEqual(calls.count(("m.use", "m.C.run")), 1)

    def test_deterministic_edge_order_by_node_order(self):
                                     
        src = (
            "def target():\n"
            "    pass\n\n"
            "def zeta():\n"
            "    target()\n\n"
            "def alpha():\n"
            "    target()\n"
        )
        g = build_callgraph(build_code_model([_parse("m", src)]))
        self.assertEqual([e.src for e in g.edges], ["m.zeta", "m.alpha"])


class TestModuleDeps(unittest.TestCase):
    def test_package_hierarchy_and_mod_nodes(self):
        model = CodeModel(
            modules=[
                Module(name="pkg.a", path="pkg/a.py"),
                Module(name="pkg.b.c", path="pkg/b/c.py"),
            ],
            imports=[ImportEdge(from_module="pkg.b.c", to_module="pkg.a")],
        )
        g = build_module_deps(model)
        nodes = _by_id(g)
        self.assertEqual(nodes["pkg::pkg"].kind, "container")
        self.assertIsNone(nodes["pkg::pkg"].parent)
        self.assertEqual(nodes["pkg::pkg.b"].parent, "pkg::pkg")
        self.assertEqual(nodes["mod::pkg.a"].kind, "ordinary")
        self.assertEqual(nodes["mod::pkg.a"].parent, "pkg::pkg")
        self.assertEqual(nodes["mod::pkg.b.c"].parent, "pkg::pkg.b")
                      
        self.assertIn(("mod::pkg.b.c", "mod::pkg.a", "imports"), _edge_set(g))

    def test_collapsed_default_none_and_category(self):
        model = CodeModel(modules=[Module(name="app.svc", path="app/svc.py")])
        g = build_module_deps(model)
        nodes = _by_id(g)
        self.assertFalse(nodes["pkg::app"].collapsed)                                
        self.assertEqual(nodes["pkg::app"].category, "app")
        self.assertEqual(nodes["mod::app.svc"].category, "app")

    def test_node_order_dotted_ascending(self):
        model = CodeModel(
            modules=[
                Module(name="pkg.b", path="pkg/b.py"),
                Module(name="pkg.a", path="pkg/a.py"),
            ]
        )
        g = build_module_deps(model)
        ids = [n.id for n in g.nodes]
                                
        self.assertEqual(ids, ["pkg::pkg", "mod::pkg.a", "mod::pkg.b"])


class TestClassDiagram(unittest.TestCase):
    def test_nodes_edges_and_module_without_class_omitted(self):
        model = CodeModel(
            modules=[
                Module(name="m", path="m.py"),
                Module(name="empty", path="empty.py"),                 
            ],
            classes=[
                ClassInfo(name="Base", module="m", bases=(), lineno=1),
                ClassInfo(
                    name="Child",
                    module="m",
                    bases=(BaseRef(name="Base", resolved=True),),
                    lineno=5,
                ),
                ClassInfo(name="Field", module="m", bases=(), lineno=9),
            ],
            compositions=[CompositionEdge(holder="Child", held="Field")],
        )
        g = build_class_diagram(model)
        nodes = _by_id(g)
        self.assertNotIn("mod::empty", nodes)               
        self.assertEqual(nodes["mod::m"].kind, "container")
        self.assertFalse(nodes["mod::m"].collapsed)                  
        self.assertEqual(nodes["cls::m.Child"].kind, "ordinary")
        self.assertEqual(nodes["cls::m.Child"].parent, "mod::m")
        edges = _edge_set(g)
        self.assertIn(("cls::m.Child", "cls::m.Base", "inherits"), edges)
        self.assertIn(("cls::m.Child", "cls::m.Field", "has"), edges)

    def test_both_inherits_and_has_on_same_pair(self):
        model = CodeModel(
            modules=[Module(name="m", path="m.py")],
            classes=[
                ClassInfo(name="A", module="m", bases=(), lineno=1),
                ClassInfo(
                    name="B",
                    module="m",
                    bases=(BaseRef(name="A", resolved=True),),
                    lineno=5,
                ),
            ],
            compositions=[CompositionEdge(holder="B", held="A")],
        )
        g = build_class_diagram(model)
        edges = _edge_set(g)
        self.assertIn(("cls::m.B", "cls::m.A", "inherits"), edges)
        self.assertIn(("cls::m.B", "cls::m.A", "has"), edges)

    def test_unresolved_base_not_edged(self):
        model = CodeModel(
            modules=[Module(name="m", path="m.py")],
            classes=[
                ClassInfo(
                    name="C",
                    module="m",
                    bases=(BaseRef(name="object", resolved=False),),
                    lineno=1,
                )
            ],
        )
        g = build_class_diagram(model)
        self.assertEqual(g.edges, [])

    def _collision_model(self):
                                                                      
        return CodeModel(
            modules=[
                Module(name="a", path="a.py"),
                Module(name="b", path="b.py"),
            ],
            classes=[
                ClassInfo(name="Handler", module="a", bases=(), lineno=1),
                ClassInfo(
                    name="Child",
                    module="a",
                    bases=(BaseRef(name="Handler", resolved=True, base_module="a"),),
                    lineno=5,
                ),
                ClassInfo(name="Owner", module="a", bases=(), lineno=9),
                ClassInfo(name="Handler", module="b", bases=(), lineno=1),
            ],
            compositions=[
                CompositionEdge(
                    holder="Owner", held="Handler", holder_module="a", held_module="a"
                )
            ],
        )

    def test_full_id_endpoint_resolves_to_correct_module(self):
        g = build_class_diagram(self._collision_model())
        edges = _edge_set(g)
                                                          
        self.assertIn(("cls::a.Child", "cls::a.Handler", "inherits"), edges)
        self.assertNotIn(("cls::a.Child", "cls::b.Handler", "inherits"), edges)
        self.assertIn(("cls::a.Owner", "cls::a.Handler", "has"), edges)
        self.assertNotIn(("cls::a.Owner", "cls::b.Handler", "has"), edges)

    def test_module_none_falls_back_to_name_match(self):
                                                                    
        model = CodeModel(
            modules=[Module(name="m", path="m.py")],
            classes=[
                ClassInfo(name="Base", module="m", bases=(), lineno=1),
                ClassInfo(
                    name="Child",
                    module="m",
                    bases=(BaseRef(name="Base", resolved=True, base_module=None),),
                    lineno=5,
                ),
                ClassInfo(name="Field", module="m", bases=(), lineno=9),
            ],
            compositions=[
                CompositionEdge(
                    holder="Child", held="Field", holder_module=None, held_module=None
                )
            ],
        )
        edges = _edge_set(build_class_diagram(model))
        self.assertIn(("cls::m.Child", "cls::m.Base", "inherits"), edges)
        self.assertIn(("cls::m.Child", "cls::m.Field", "has"), edges)

    def test_full_id_missing_endpoint_not_edged(self):
                                                          
        model = CodeModel(
            modules=[Module(name="m", path="m.py")],
            classes=[
                ClassInfo(
                    name="Child",
                    module="m",
                    bases=(BaseRef(name="Ghost", resolved=True, base_module="other"),),
                    lineno=1,
                ),
                ClassInfo(name="Owner", module="m", bases=(), lineno=5),
            ],
            compositions=[
                CompositionEdge(
                    holder="Owner", held="Ghost", holder_module="m", held_module="other"
                )
            ],
        )
        self.assertEqual(build_class_diagram(model).edges, [])

    def test_edges_are_deterministic(self):
        model = self._collision_model()
        first = [(e.src, e.dst, e.type) for e in build_class_diagram(model).edges]
        second = [(e.src, e.dst, e.type) for e in build_class_diagram(model).edges]
        self.assertEqual(first, second)


class TestAggCallgraph(unittest.TestCase):
    def _model(self):
        a = "def f():\n    pass\n\ndef g():\n    f()\n"
        b = "from a import f\n\ndef h():\n    f()\n\ndef i():\n    f()\n"
        return build_code_model([_parse("a", a), _parse("b", b)])

    def test_projection_weight_and_self_loop_excluded(self):
        g = build_agg_callgraph(self._model())
        edges = {(e.src, e.dst): e.weight for e in g.edges}
                                                           
        self.assertEqual(edges, {("mod::b", "mod::a"): 2})
                                      
        self.assertNotIn(("mod::a", "mod::a"), edges)

    def test_nodes_are_modules_with_collapsed_none(self):
        g = build_agg_callgraph(self._model())
        nodes = _by_id(g)
        self.assertEqual(nodes["mod::a"].kind, "ordinary")
        self.assertEqual(nodes["mod::b"].kind, "ordinary")

    def test_instantiation_class_target_projected(self):
                                                     
        a = "class C:\n    pass\n"
        b = "from a import C\n\ndef make():\n    C()\n"
        g = build_agg_callgraph(build_code_model([_parse("a", a), _parse("b", b)]))
        edges = {(e.src, e.dst): e.weight for e in g.edges}
        self.assertEqual(edges, {("mod::b", "mod::a"): 1})


class TestOptions(unittest.TestCase):
    def _model(self):
        return build_code_model([_parse("app.m", "class C:\n    pass\n\ndef f():\n    pass\n")])

    def test_collapsed_mode_all_and_none(self):
        model = self._model()
        g_all = build_callgraph(model, GraphOptions(collapsed_mode="all"))
        nodes_all = _by_id(g_all)
        self.assertTrue(nodes_all["mod::app.m"].collapsed)
        self.assertTrue(nodes_all["cls::app.m.C"].collapsed)                 

        g_none = build_callgraph(model, GraphOptions(collapsed_mode="none"))
        self.assertFalse(_by_id(g_none)["mod::app.m"].collapsed)

    def test_category_off(self):
        g = build_callgraph(self._model(), GraphOptions(category_enabled=False))
        for node in g.nodes:
            self.assertIsNone(node.category)

    def test_flow_direction_passthrough(self):
        g = build_module_deps(
            CodeModel(modules=[Module(name="m", path="m.py")]),
            GraphOptions(flow_direction="LR"),
        )
        self.assertEqual(g.flow_direction, "LR")

    def test_category_default_top_segment(self):
        g = build_callgraph(self._model())
        nodes = _by_id(g)
        self.assertEqual(nodes["mod::app.m"].category, "app")
        self.assertEqual(nodes["cls::app.m.C"].category, "app")
        self.assertEqual(nodes["app.m.f"].category, "app")


if __name__ == "__main__":
    unittest.main()
