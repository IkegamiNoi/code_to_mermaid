






import tempfile
import unittest
from pathlib import Path

from src.analyzer import UnknownLanguageError, analyze
from src.analyzer.collect import collect_files
from src.analyzer.lang.python import PYTHON_ADAPTER
from src.analyzer.lang.python.module_parser import (
    derive_module_name,
    is_package_file,
    parse_module,
)
from src.analyzer.lang.python.resolver import build_code_model, common_strip_segments
from src.analyzer.model import CallResolution

_PY_SPEC = PYTHON_ADAPTER.collection


def _parse(name: str, source: str, *, is_package: bool = False):
    return parse_module(source, module_name=name, path=f"{name}.py", is_package=is_package)


def _callset(model):
    return {(e.caller, e.callee, e.resolution) for e in model.calls}


class TestModuleName(unittest.TestCase):
    def test_derive_regular_module(self) -> None:
        root = Path("/proj")
        self.assertEqual(
            derive_module_name(root, Path("/proj/src/domain/models.py")),
            "src.domain.models",
        )

    def test_derive_package_init(self) -> None:
        root = Path("/proj")
        self.assertEqual(
            derive_module_name(root, Path("/proj/src/domain/__init__.py")),
            "src.domain",
        )
        self.assertTrue(is_package_file(Path("/proj/src/domain/__init__.py")))
        self.assertFalse(is_package_file(Path("/proj/src/domain/models.py")))

    def test_common_strip_segments(self) -> None:
        self.assertEqual(
            common_strip_segments(["src.a.b", "src.a.c", "src.d"]),
            ["src"],
        )
                       
        self.assertEqual(common_strip_segments(["src.a", "app.b"]), [])
                           
        self.assertEqual(common_strip_segments(["src", "src.a"]), [])


class TestCollector(unittest.TestCase):
    def _make_tree(self, base: Path) -> None:
        (base / "pkg").mkdir(parents=True)
        (base / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (base / "pkg" / "mod.py").write_text("x = 1\n", encoding="utf-8")
        (base / "pkg" / "test_mod.py").write_text("x = 1\n", encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "test_it.py").write_text("x = 1\n", encoding="utf-8")
        (base / "__pycache__").mkdir()
        (base / "__pycache__" / "cached.py").write_text("x = 1\n", encoding="utf-8")
        (base / ".hidden").mkdir()
        (base / ".hidden" / "h.py").write_text("x = 1\n", encoding="utf-8")

    def test_default_excludes_and_test_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self._make_tree(base)

            files = collect_files(base, _PY_SPEC)
            rels = sorted(p.relative_to(base).as_posix() for p in files)
            self.assertEqual(rels, ["pkg/__init__.py", "pkg/mod.py"])

                                                       
            files_with_tests = collect_files(base, _PY_SPEC, exclude_tests=False)
            rels2 = sorted(p.relative_to(base).as_posix() for p in files_with_tests)
            self.assertIn("pkg/test_mod.py", rels2)
            self.assertIn("tests/test_it.py", rels2)
                                      
            self.assertNotIn("__pycache__/cached.py", rels2)
            self.assertNotIn(".hidden/h.py", rels2)

    def test_extra_glob_exclude(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self._make_tree(base)
            files = collect_files(base, _PY_SPEC, extra_excludes=["pkg/mod.py"])
            rels = sorted(p.relative_to(base).as_posix() for p in files)
            self.assertEqual(rels, ["pkg/__init__.py"])

    def test_sorted_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "b.py").write_text("", encoding="utf-8")
            (base / "a.py").write_text("", encoding="utf-8")
            files = collect_files(base, _PY_SPEC)
            self.assertEqual([p.name for p in files], ["a.py", "b.py"])


class TestCallRules(unittest.TestCase):
    def test_rule1_same_module(self) -> None:
        src = "def f():\n    pass\n\ndef g():\n    f()\n"
        model = build_code_model([_parse("m", src)])
        self.assertIn(("m.g", "m.f", CallResolution.SAME_MODULE), _callset(model))

    def test_rule2_from_import_and_alias(self) -> None:
        a = "def f():\n    pass\n"
        b = "from a import f\n\ndef g():\n    f()\n"
        model = build_code_model([_parse("a", a), _parse("b", b)])
        self.assertIn(("b.g", "a.f", CallResolution.IMPORTED_NAME), _callset(model))

        b2 = "import a.b as ab\n\ndef g():\n    ab.f()\n"
        ab = "def f():\n    pass\n"
        model2 = build_code_model([_parse("a.b", ab), _parse("b2", b2)])
        self.assertIn(("b2.g", "a.b.f", CallResolution.IMPORTED_NAME), _callset(model2))

    def test_rule2_import_dotted(self) -> None:
        ab = "def f():\n    pass\n"
        caller = "import a.b\n\ndef g():\n    a.b.f()\n"
        model = build_code_model([_parse("a.b", ab), _parse("c", caller)])
        self.assertIn(("c.g", "a.b.f", CallResolution.IMPORTED_NAME), _callset(model))

    def test_rule2_from_import_module(self) -> None:
                                                 
        ab = "def f():\n    pass\n"
        caller = "from a import b\n\ndef g():\n    b.f()\n"
        model = build_code_model([_parse("a.b", ab), _parse("c", caller)])
        self.assertIn(("c.g", "a.b.f", CallResolution.IMPORTED_NAME), _callset(model))

    def test_rule3_self_and_base_mro(self) -> None:
        src = (
            "class Base:\n"
            "    def helper(self):\n"
            "        pass\n\n"
            "class Child(Base):\n"
            "    def run(self):\n"
            "        self.helper()\n"
        )
        model = build_code_model([_parse("m", src)])
        self.assertIn(
            ("m.Child.run", "m.Base.helper", CallResolution.SELF_CLS), _callset(model)
        )

    def test_rule3_self_same_class(self) -> None:
        src = (
            "class C:\n"
            "    def a(self):\n"
            "        self.b()\n"
            "    def b(self):\n"
            "        pass\n"
        )
        model = build_code_model([_parse("m", src)])
        self.assertIn(("m.C.a", "m.C.b", CallResolution.SELF_CLS), _callset(model))

    def test_rule4_instantiation_init(self) -> None:
        src = (
            "class C:\n"
            "    def __init__(self):\n"
            "        pass\n\n"
            "def make():\n"
            "    C()\n"
        )
        model = build_code_model([_parse("m", src)])
        self.assertIn(
            ("m.make", "m.C.__init__", CallResolution.INSTANTIATION), _callset(model)
        )

    def test_rule4_instantiation_no_init(self) -> None:
        src = "class C:\n    pass\n\ndef make():\n    C()\n"
        model = build_code_model([_parse("m", src)])
        self.assertIn(("m.make", "m.C", CallResolution.INSTANTIATION), _callset(model))

    def test_rule5_local_var(self) -> None:
        src = (
            "class C:\n"
            "    def run(self):\n"
            "        pass\n\n"
            "def use():\n"
            "    x = C()\n"
            "    x.run()\n"
        )
        model = build_code_model([_parse("m", src)])
        calls = _callset(model)
        self.assertIn(("m.use", "m.C.run", CallResolution.LOCAL_VAR), calls)

    def test_unresolved_counted(self) -> None:
        src = "def g(obj):\n    obj.unknown()\n    external()\n"
        model = build_code_model([_parse("m", src)])
        self.assertEqual(model.calls, [])
        self.assertEqual(model.unresolved_call_count, 2)

    def test_self_recursive_counted(self) -> None:
        src = "def f():\n    f()\n"
        model = build_code_model([_parse("m", src)])
        self.assertEqual(model.self_recursive_call_count, 1)

    def test_module_level_call_ignored(self) -> None:
        src = "def f():\n    pass\n\nf()\n"
        model = build_code_model([_parse("m", src)])
        self.assertEqual(model.calls, [])
        self.assertEqual(model.unresolved_call_count, 0)


class TestInheritanceComposition(unittest.TestCase):
    def test_inherits_resolved_flag(self) -> None:
        a = "class Base:\n    pass\n"
        b = "from a import Base\n\nclass Child(Base, object):\n    pass\n"
        model = build_code_model([_parse("a", a), _parse("b", b)])
        child = next(c for c in model.classes if c.name == "Child")
        self.assertEqual(
            child.bases[0],
            child.bases[0].__class__(name="Base", resolved=True, base_module="a"),
        )
                                       
        self.assertEqual(child.bases[0].base_module, "a")
                                           
        self.assertFalse(child.bases[1].resolved)
        self.assertEqual(child.bases[1].name, "object")
        self.assertIsNone(child.bases[1].base_module)

    def test_composition_self_assign(self) -> None:
        src = (
            "class B:\n    pass\n\n"
            "class A:\n"
            "    def __init__(self):\n"
            "        self.b = B()\n"
        )
        model = build_code_model([_parse("m", src)])
        self.assertIn(("A", "B"), {(c.holder, c.held) for c in model.compositions})

    def test_composition_annotation_field(self) -> None:
        src = "class B:\n    pass\n\nclass A:\n    b: B\n"
        model = build_code_model([_parse("m", src)])
        self.assertIn(("A", "B"), {(c.holder, c.held) for c in model.compositions})

    def test_composition_module_propagated(self) -> None:
                                                             
        a = "class B:\n    pass\n"
        b = "from a import B\n\nclass A:\n    b: B\n"
        model = build_code_model([_parse("a", a), _parse("b", b)])
        edge = next(e for e in model.compositions if (e.holder, e.held) == ("A", "B"))
        self.assertEqual(edge.holder_module, "b")
        self.assertEqual(edge.held_module, "a")

    def test_composition_dedup(self) -> None:
        src = (
            "class B:\n    pass\n\n"
            "class A:\n"
            "    b: B\n"
            "    def __init__(self):\n"
            "        self.b = B()\n"
        )
        model = build_code_model([_parse("m", src)])
        pairs = [(c.holder, c.held) for c in model.compositions]
        self.assertEqual(pairs.count(("A", "B")), 1)


class TestModuleDeps(unittest.TestCase):
    def test_import_edges_target_and_dedup(self) -> None:
        a = "x = 1\n"
        b = "from a import x\nimport a\n\ndef g():\n    pass\n"
        model = build_code_model([_parse("a", a), _parse("b", b)])
        edges = {(e.from_module, e.to_module) for e in model.imports}
        self.assertEqual(edges, {("b", "a")})

    def test_external_import_ignored(self) -> None:
        b = "import os\nfrom collections import OrderedDict\n"
        model = build_code_model([_parse("b", b)])
        self.assertEqual(model.imports, [])

    def test_no_self_dependency(self) -> None:
                            
        b = "import b\n"
        model = build_code_model([_parse("b", b)])
        self.assertEqual(model.imports, [])


class TestRelativeImport(unittest.TestCase):
    def test_relative_from_import_resolved(self) -> None:
                                                       
        target = "def f():\n    pass\n"
        caller = "from . import other\n\ndef g():\n    other.f()\n"
        model = build_code_model(
            [
                _parse("pkg.other", target),
                _parse("pkg.sub", caller),
            ]
        )
        self.assertIn(
            ("pkg.sub.g", "pkg.other.f", CallResolution.IMPORTED_NAME), _callset(model)
        )
        self.assertIn(("pkg.sub", "pkg.other"), {(e.from_module, e.to_module) for e in model.imports})

    def test_relative_parent_package(self) -> None:
                                                             
        target = "def f():\n    pass\n"
        caller = "from ..util import f\n\ndef g():\n    f()\n"
        model = build_code_model(
            [
                _parse("pkg.util", target),
                _parse("pkg.sub.mod", caller),
            ]
        )
        self.assertIn(
            ("pkg.sub.mod.g", "pkg.util.f", CallResolution.IMPORTED_NAME), _callset(model)
        )

    def test_relative_from_package_init(self) -> None:
                                                                    
        target = "def f():\n    pass\n"
        caller = "from .sub import f\n\ndef g():\n    f()\n"
        model = build_code_model(
            [
                _parse("pkg.sub", target),
                _parse("pkg", caller, is_package=True),
            ]
        )
        self.assertIn(
            ("pkg.g", "pkg.sub.f", CallResolution.IMPORTED_NAME), _callset(model)
        )


class TestNestedAndAsync(unittest.TestCase):
    def test_nested_function_qualname(self) -> None:
        src = "def f():\n    def inner():\n        pass\n    inner()\n"
        model = build_code_model([_parse("m", src)])
        quals = {fn.qualname for fn in model.functions}
        self.assertIn("f.inner", quals)
                                                      
        self.assertNotIn(("m.f", "m.f.inner", CallResolution.SAME_MODULE), _callset(model))
        self.assertEqual(model.unresolved_call_count, 1)

    def test_async_function_extracted(self) -> None:
        src = "async def af():\n    pass\n"
        model = build_code_model([_parse("m", src)])
        self.assertIn("af", {fn.qualname for fn in model.functions})


class TestEdgeOrdering(unittest.TestCase):
    def test_calls_ordered_by_src_lineno_not_alpha(self) -> None:
                                           
                                                     
                                                    
        src = (
            "def target():\n"
            "    pass\n\n"
            "def zeta():\n"                           
            "    target()\n\n"
            "def alpha():\n"                          
            "    target()\n"
        )
        model = build_code_model([_parse("m", src)])
        callers = [e.caller for e in model.calls]
        self.assertEqual(callers, ["m.zeta", "m.alpha"])


class TestAnalyzeIntegration(unittest.TestCase):
    def test_syntax_error_skipped_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "ok.py").write_text("def f():\n    pass\n", encoding="utf-8")
            (base / "broken.py").write_text("def f(:\n    pass\n", encoding="utf-8")
            model = analyze(base)
            self.assertEqual(len(model.skipped_files), 1)
            self.assertTrue(model.skipped_files[0].endswith("broken.py"))
            self.assertIn("ok", {m.name for m in model.modules})

    def test_strip_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "src").mkdir()
            (base / "src" / "a.py").write_text("def f():\n    pass\n", encoding="utf-8")
            (base / "src" / "b.py").write_text(
                "from src.a import f\n\ndef g():\n    f()\n", encoding="utf-8"
            )
            model = analyze(base, strip_prefix=True)
            names = {m.name for m in model.modules}
            self.assertEqual(names, {"a", "b"})
            self.assertIn(
                ("b.g", "a.f", CallResolution.IMPORTED_NAME), _callset(model)
            )


class TestLanguageDispatch(unittest.TestCase):
    def test_unknown_language_lists_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with self.assertRaises(UnknownLanguageError) as ctx:
                analyze(base, language="ruby")
            msg = str(ctx.exception)
                                           
            self.assertIn("ruby", msg)
            self.assertIn("python", msg)


class TestEncodingOption(unittest.TestCase):
    def test_cp932_source_requires_matching_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
                                                            
            src = '# あいう\ndef f():\n    pass\n'
            (base / "m.py").write_bytes(src.encode("cp932"))

                                         
            model_cp932 = analyze(base, encoding="cp932")
            self.assertIn("m", {m.name for m in model_cp932.modules})
            self.assertEqual(model_cp932.skipped_files, [])

                                                 
            model_utf8 = analyze(base)
            self.assertEqual(len(model_utf8.skipped_files), 1)
            self.assertTrue(model_utf8.skipped_files[0].endswith("m.py"))
            self.assertEqual(model_utf8.modules, [])


if __name__ == "__main__":
    unittest.main()
