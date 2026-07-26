






from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.analyzer import UnknownLanguageError, analyze, available_languages
from src.analyzer.collect import collect_files
from src.analyzer.lang.cpp import CPP_ADAPTER
from src.analyzer.lang.cpp.lexer import (
    extract_includes,
    strip_comments_and_literals,
    strip_preprocessor_lines,
    tokenize,
)
from src.analyzer.lang.cpp.parser import parse_module_tokens
from src.analyzer.lang.cpp.resolver import derive_module_name
from src.analyzer.model import CallResolution
from src.export.json_writer import render_content, render_layout, render_structure
from src.export.mermaid_writer import render_mermaid
from src.graph.agg_callgraph import build_agg_callgraph
from src.graph.callgraph import build_callgraph
from src.graph.class_diagram import build_class_diagram
from src.graph.module_deps import build_module_deps
from src.graph.options import GraphOptions

_FIXTURES = Path(__file__).parent / "fixtures"
_SAMPLE = _FIXTURES / "cpp_sample"
_GOLDEN = _FIXTURES / "cpp_golden"
_SOURCE = "cpp_sample"

_BUILDERS = {
    "callgraph": build_callgraph,
    "module_deps": build_module_deps,
    "class_diagram": build_class_diagram,
    "agg_callgraph": build_agg_callgraph,
}


def _write_project(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _callset(model) -> set[tuple[str, str, CallResolution]]:
    return {(e.caller, e.callee, e.resolution) for e in model.calls}


class IntegrationGoldenTest(unittest.TestCase):
    

    def test_all_diagrams_match_golden(self) -> None:
        model = analyze(_SAMPLE, language="cpp")
        opts = GraphOptions()
        for name, build in _BUILDERS.items():
            graph = build(model, opts)
            with self.subTest(diagram=name):
                self._assert_bytes(
                    render_mermaid(graph, source=_SOURCE), _GOLDEN / f"{name}.mmd"
                )
                self._assert_bytes(render_content(graph), _GOLDEN / f"{name}.content.json")
                self._assert_bytes(
                    render_structure(graph), _GOLDEN / f"{name}.structure.json"
                )
                self._assert_bytes(render_layout(graph), _GOLDEN / f"{name}.layout.json")

    def test_determinism_two_runs(self) -> None:
        m1 = analyze(_SAMPLE, language="cpp")
        m2 = analyze(_SAMPLE, language="cpp")
        opts = GraphOptions()
        for name, build in _BUILDERS.items():
            with self.subTest(diagram=name):
                self.assertEqual(
                    render_mermaid(build(m1, opts), source=_SOURCE),
                    render_mermaid(build(m2, opts), source=_SOURCE),
                )

    def _assert_bytes(self, produced: str, golden_path: Path) -> None:
        expected = golden_path.read_text(encoding="utf-8")
        self.assertEqual(produced, expected, f"golden mismatch: {golden_path.name}")


class RegistrationTest(unittest.TestCase):
    def test_cpp_registered(self) -> None:
        self.assertIn("cpp", available_languages())
        self.assertEqual(CPP_ADAPTER.language_id, "cpp")

    def test_unknown_language(self) -> None:
        with self.assertRaises(UnknownLanguageError):
            analyze(_SAMPLE, language="rust")


class ModuleNameTest(unittest.TestCase):
    def test_derive_nested(self) -> None:
        self.assertEqual(
            derive_module_name("widgets/main_window.cpp"), "widgets.main_window"
        )
        self.assertEqual(derive_module_name("foo.h"), "foo")
        self.assertEqual(derive_module_name("a/b/c.hpp"), "a.b.c")

    def test_header_impl_merge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_project(
                root,
                {
                    "foo.h": "class Foo { public: void a(); };\n",
                    "foo.cpp": "#include \"foo.h\"\nvoid Foo::a() {}\n",
                },
            )
            model = analyze(root, language="cpp")
            self.assertEqual([m.name for m in model.modules], ["foo"])
                                              
            self.assertEqual(model.imports, [])

    def test_distinct_dir_same_stem_not_merged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_project(
                root,
                {"a/foo.h": "class A {};\n", "b/foo.h": "class B {};\n"},
            )
            model = analyze(root, language="cpp")
            self.assertEqual([m.name for m in model.modules], ["a.foo", "b.foo"])


class IncludeResolutionTest(unittest.TestCase):
    def test_two_step_and_system(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_project(
                root,
                {
                    "core/base.h": "class Base {};\n",
                    "app/main.cpp": (
                        '#include "../core/base.h"\n'              
                        '#include "core/base.h"\n'                    
                        '#include <vector>\n'                           
                        "void run() {}\n"
                    ),
                },
            )
            model = analyze(root, language="cpp")
            self.assertEqual(
                model.imports and [(e.from_module, e.to_module) for e in model.imports],
                [("app.main", "core.base")],
            )


class SymbolTest(unittest.TestCase):
    def test_forward_decl_excluded(self) -> None:
        classes, _ = parse_module_tokens(
            tokenize("class Fwd;\nclass Real { public: void m(); };\n")
        )
        self.assertEqual([c.qualname for c in classes], ["Real"])

    def test_overload_folded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_project(
                root,
                {
                    "m.cpp": (
                        "int f(int x) { return x; }\n"
                        "int f(double x) { return 1; }\n"
                    )
                },
            )
            model = analyze(root, language="cpp")
            names = [f.qualname for f in model.functions]
            self.assertEqual(names.count("f"), 1)

    def test_if_all_branches_dedup(self) -> None:
        src = (
            "#if defined(X)\n"
            "class C { public: void a(); };\n"
            "#else\n"
            "class C { public: void a(); };\n"
            "#endif\n"
        )
        cleaned = strip_preprocessor_lines(strip_comments_and_literals(src))
        classes, funcs = parse_module_tokens(tokenize(cleaned))
        self.assertEqual([c.qualname for c in classes], ["C"])


class LexerTest(unittest.TestCase):
    def test_strip_comments_and_strings(self) -> None:
        src = 'int x = 1; // note\n/* block */ const char* s = "class Fake {};";\n'
        cleaned = strip_comments_and_literals(src)
        self.assertNotIn("note", cleaned)
        self.assertNotIn("Fake", cleaned)
        self.assertIn("int x", cleaned)
                      
        self.assertEqual(cleaned.count("\n"), src.count("\n"))

    def test_extract_includes(self) -> None:
        incs = extract_includes('#include "a.h"\n#  include <vector>\n')
        self.assertEqual([(i.target, i.quoted) for i in incs], [("a.h", True), ("vector", False)])


class InheritanceCompositionTest(unittest.TestCase):
    def test_inheritance_and_composition(self) -> None:
        model = analyze(_SAMPLE, language="cpp")
        circle = next(c for c in model.classes if c.name == "geo.Circle")
        self.assertEqual([(b.name, b.resolved) for b in circle.bases], [("geo.Shape", True)])
        self.assertIn(("ui.Canvas", "geo.Circle"), {(e.holder, e.held) for e in model.compositions})
                                                                
        by_qual = {c.name: c.module for c in model.classes}
        self.assertEqual(circle.bases[0].base_module, by_qual["geo.Shape"])
        edge = next(
            e for e in model.compositions if (e.holder, e.held) == ("ui.Canvas", "geo.Circle")
        )
        self.assertEqual(edge.holder_module, by_qual["ui.Canvas"])
        self.assertEqual(edge.held_module, by_qual["geo.Circle"])


class CallResolutionTest(unittest.TestCase):
    def test_each_rule(self) -> None:
        model = analyze(_SAMPLE, language="cpp")
        calls = _callset(model)
                         
        self.assertIn(("app.demo.run", "app.demo.compute", CallResolution.SAME_MODULE), calls)
                               
        self.assertIn(
            ("app.demo.run", "geo.shape.geo.Shape.area", CallResolution.QUALIFIED), calls
        )
                          
        self.assertIn(
            ("app.demo.run", "geo.shape.geo.Circle.Circle", CallResolution.INSTANTIATION),
            calls,
        )
                                            
        self.assertIn(
            ("geo.shape.geo.Shape.describe", "geo.shape.geo.Shape.area", CallResolution.THIS_MEMBER),
            calls,
        )
        self.assertIn(
            (
                "geo.shape.geo.Circle.area",
                "geo.shape.geo.Shape.describe",
                CallResolution.THIS_MEMBER,
            ),
            calls,
        )
                           
        self.assertIn(
            (
                "widgets.canvas.ui.Canvas.render",
                "geo.shape.geo.Circle.area",
                CallResolution.MEMBER_TYPE,
            ),
            calls,
        )
                                       
        self.assertEqual(model.unresolved_call_count, 1)


class CollectionTest(unittest.TestCase):
    def test_qt_generated_and_tests_excluded(self) -> None:
        collected = collect_files(_SAMPLE, CPP_ADAPTER.collection)
        names = {p.name for p in collected}
        self.assertNotIn("moc_canvas.cpp", names)                
        self.assertIn("canvas.cpp", names)

    def test_moc_artifact_absent_from_model(self) -> None:
        model = analyze(_SAMPLE, language="cpp")
        self.assertNotIn("ui.MocArtifact", {c.name for c in model.classes})


if __name__ == "__main__":
    unittest.main()
