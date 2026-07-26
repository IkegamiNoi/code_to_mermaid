
















from __future__ import annotations

import unittest
from pathlib import Path

from src.analyzer import analyze
from src.export.json_writer import render_content, render_layout, render_structure
from src.export.mermaid_writer import render_mermaid
from src.graph.agg_callgraph import build_agg_callgraph
from src.graph.callgraph import build_callgraph
from src.graph.class_diagram import build_class_diagram
from src.graph.module_deps import build_module_deps
from src.graph.options import GraphOptions

_FIXTURES = Path(__file__).parent / "fixtures"

_BUILDERS = {
    "callgraph": build_callgraph,
    "module_deps": build_module_deps,
    "class_diagram": build_class_diagram,
    "agg_callgraph": build_agg_callgraph,
}


class _CollisionGoldenBase(unittest.TestCase):
    

    language: str = ""
    sample_name: str = ""
    golden_name: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        if cls is _CollisionGoldenBase:
            raise unittest.SkipTest("base class")

    def _paths(self) -> tuple[Path, Path, str]:
        return (
            _FIXTURES / self.sample_name,
            _FIXTURES / self.golden_name,
            self.sample_name,                      
        )

    def _assert_bytes(self, produced: str, golden_path: Path) -> None:
        expected = golden_path.read_text(encoding="utf-8")
        self.assertEqual(produced, expected, f"golden mismatch: {golden_path.name}")

    def test_all_diagrams_match_golden(self) -> None:
        sample, golden, source = self._paths()
        model = analyze(sample, language=self.language)
        opts = GraphOptions()
        for name, build in _BUILDERS.items():
            graph = build(model, opts)
            with self.subTest(diagram=name):
                self._assert_bytes(render_mermaid(graph, source=source), golden / f"{name}.mmd")
                self._assert_bytes(render_content(graph), golden / f"{name}.content.json")
                self._assert_bytes(render_structure(graph), golden / f"{name}.structure.json")
                self._assert_bytes(render_layout(graph), golden / f"{name}.layout.json")

    def test_determinism_two_runs(self) -> None:
        sample, _, source = self._paths()
        m1 = analyze(sample, language=self.language)
        m2 = analyze(sample, language=self.language)
        opts = GraphOptions()
        for name, build in _BUILDERS.items():
            with self.subTest(diagram=name):
                self.assertEqual(
                    render_mermaid(build(m1, opts), source=source),
                    render_mermaid(build(m2, opts), source=source),
                )


def _class_edges(sample: Path, language: str) -> set[tuple[str, str, str]]:
    model = analyze(sample, language=language)
    graph = build_class_diagram(model, GraphOptions())
    return {(e.src, e.dst, e.type) for e in graph.edges}


class PyCollisionTest(_CollisionGoldenBase):
    language = "python"
    sample_name = "py_collision_sample"
    golden_name = "py_collision_golden"

    def setUp(self) -> None:
        self.edges = _class_edges(_FIXTURES / self.sample_name, self.language)

    def test_inherits_resolves_to_correct_module(self) -> None:
                                                             
        self.assertIn(("cls::a.Widget", "cls::a.Handler", "inherits"), self.edges)
        self.assertNotIn(("cls::a.Widget", "cls::b.Handler", "inherits"), self.edges)

    def test_composition_resolves_to_correct_module(self) -> None:
                                                     
        self.assertIn(("cls::a.Widget", "cls::a.Handler", "has"), self.edges)
        self.assertNotIn(("cls::a.Widget", "cls::b.Handler", "has"), self.edges)


class CppCollisionTest(_CollisionGoldenBase):
    language = "cpp"
    sample_name = "cpp_collision_sample"
    golden_name = "cpp_collision_golden"

    def setUp(self) -> None:
        self.edges = _class_edges(_FIXTURES / self.sample_name, self.language)

    def test_inherits_resolves_to_correct_module(self) -> None:
                                                                            
        self.assertIn(
            ("cls::core.app.Widget", "cls::core.app.Handler", "inherits"), self.edges
        )
        self.assertNotIn(
            ("cls::core.app.Widget", "cls::plugin.app.Handler", "inherits"), self.edges
        )

    def test_composition_resolves_to_correct_module(self) -> None:
        self.assertIn(
            ("cls::core.app.Widget", "cls::core.app.Handler", "has"), self.edges
        )
        self.assertNotIn(
            ("cls::core.app.Widget", "cls::plugin.app.Handler", "has"), self.edges
        )


class CppQmlCollisionTest(_CollisionGoldenBase):
    language = "cpp_qml"
    sample_name = "cpp_qml_collision_sample"
    golden_name = "cpp_qml_collision_golden"

    def setUp(self) -> None:
        self.edges = _class_edges(_FIXTURES / self.sample_name, self.language)

    def test_linkage_resolves_to_definition_module(self) -> None:
                                                                           
                                                                          
        self.assertIn(
            ("cls::Panel.Panel", "cls::core_backend.app.Backend", "inherits"), self.edges
        )
        self.assertNotIn(
            ("cls::Panel.Panel", "cls::plugin_backend.app.Backend", "inherits"),
            self.edges,
        )
        self.assertNotIn(
            ("cls::Panel.Panel", "cls::register.app.Backend", "inherits"), self.edges
        )


if __name__ == "__main__":
    unittest.main()
