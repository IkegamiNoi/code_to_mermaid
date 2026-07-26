









from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.analyzer import UnknownLanguageError, analyze, available_languages
from src.analyzer.lang.cpp_qml import registration
from src.analyzer.lang.qml.resolver import derive_module_name
from src.analyzer.model import CallResolution, CodeModel


def _write_project(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _class(model: CodeModel, name: str):
    matches = [c for c in model.classes if c.name == name]
    assert len(matches) == 1, f"class {name!r} not unique: {matches}"
    return matches[0]


def _comp_pairs(model: CodeModel) -> set[tuple[str, str]]:
    return {(e.holder, e.held) for e in model.compositions}


def _import_pairs(model: CodeModel) -> set[tuple[str, str]]:
    return {(e.from_module, e.to_module) for e in model.imports}


def _func_qualnames(model: CodeModel) -> set[str]:
    return {f.qualname for f in model.functions}


def _call_triples(model: CodeModel) -> set[tuple[str, str, str]]:
    return {(e.caller, e.callee, e.resolution.value) for e in model.calls}


                                                
_QML_FILES: dict[str, str] = {
    "App.qml": (
        "import QtQuick 2.15\n"
        "\n"
        "Rectangle {\n"
        "    id: root\n"
        "    MyButton { }\n"
        "    Column {\n"
        "        Panel { }\n"                                    
        "        Label { }\n"                 
        "    }\n"
        "    MyButton { }\n"                           
        "}\n"
    ),
    "MyButton.qml": (
        "import QtQuick 2.15\n"
        "\n"
        "Item {\n"
        "    property int count: 0\n"
        "}\n"
    ),
    "Panel.qml": (
        "import QtQuick 2.15\n"
        "\n"
        "Rectangle {\n"
        "}\n"
    ),
    "Fancy.qml": (
        "import QtQuick 2.15\n"
        "\n"
        "MyButton {\n"                                               
        "}\n"
    ),
    "views/Home.qml": (
        'import QtQuick 2.15\n'
        'import "../MyButton.qml"\n'                    
        'import "../common"\n'                               
        'import QtQuick.Controls\n'                         
        "\n"
        "Item {\n"
        "    MyButton { }\n"
        "}\n"
    ),
}


class DeriveModuleNameTest(unittest.TestCase):
    

    def test_nested(self) -> None:
        self.assertEqual(derive_module_name("views/MainView.qml"), "views.MainView")

    def test_ui_qml_keeps_middle_dot(self) -> None:
        self.assertEqual(derive_module_name("Foo.ui.qml"), "Foo.ui")

    def test_root_level(self) -> None:
        self.assertEqual(derive_module_name("App.qml"), "App")


class QmlAnalysisTest(unittest.TestCase):
    

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _write_project(self.root, _QML_FILES)
        self.model = analyze(self.root, language="cpp_qml")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_one_class_per_qml(self) -> None:
        names = sorted(c.name for c in self.model.classes)
        self.assertEqual(names, ["App", "Fancy", "Home", "MyButton", "Panel"])

    def test_module_names(self) -> None:
        mods = {m.name for m in self.model.modules}
        self.assertIn("App", mods)
        self.assertIn("views.Home", mods)

    def test_root_type_resolved_flag(self) -> None:
                                 
        app = _class(self.model, "App")
        self.assertEqual(len(app.bases), 1)
        self.assertEqual(app.bases[0].name, "Rectangle")
        self.assertFalse(app.bases[0].resolved)
                             
        fancy = _class(self.model, "Fancy")
        self.assertEqual(fancy.bases[0].name, "MyButton")
        self.assertTrue(fancy.bases[0].resolved)

    def test_direct_child_composition_only(self) -> None:
        pairs = _comp_pairs(self.model)
                                  
        self.assertIn(("App", "MyButton"), pairs)
        self.assertIn(("Home", "MyButton"), pairs)
                                   
        self.assertNotIn(("App", "Panel"), pairs)
                                                    
        self.assertFalse(any(h == "App" and held != "MyButton" for h, held in pairs))
                                      
        app_mybutton = [e for e in self.model.compositions
                        if e.holder == "App" and e.held == "MyButton"]
        self.assertEqual(len(app_mybutton), 1)

    def test_qml_to_qml_module_propagated(self) -> None:
                                                       
        fancy = _class(self.model, "Fancy")
        self.assertEqual(fancy.bases[0].base_module, "MyButton")                  
        edge = next(
            e for e in self.model.compositions if (e.holder, e.held) == ("App", "MyButton")
        )
        self.assertEqual(edge.holder_module, "App")                        
        self.assertEqual(edge.held_module, "MyButton")                     
                                                      
        app = _class(self.model, "App")
        self.assertIsNone(app.bases[0].base_module)

    def test_relative_file_import_and_type_ref_imports(self) -> None:
        pairs = _import_pairs(self.model)
                                                 
        self.assertIn(("views.Home", "MyButton"), pairs)
                                                          
        self.assertIn(("App", "MyButton"), pairs)
        self.assertIn(("Fancy", "MyButton"), pairs)

    def test_dir_and_uri_imports_are_not_edges(self) -> None:
        pairs = _import_pairs(self.model)
                                            
        self.assertNotIn(("views.Home", "common"), pairs)
        self.assertNotIn(("views.Home", "views.common"), pairs)
        self.assertFalse(any("QtQuick" in dst for _, dst in pairs))

    def test_no_self_import(self) -> None:
        self.assertFalse(any(a == b for a, b in _import_pairs(self.model)))


class CppQmlIntegrationTest(unittest.TestCase):
    

    def _analyze(self, files: dict[str, str]) -> CodeModel:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        _write_project(root, files)
        return analyze(root, language="cpp_qml")

    def test_language_registered(self) -> None:
        self.assertIn("cpp_qml", available_languages())

    def test_unknown_language_not_raised(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        _write_project(root, {"App.qml": "import QtQuick 2.15\nItem {}\n"})
        try:
            analyze(root, language="cpp_qml")
        except UnknownLanguageError:                    
            self.fail("cpp_qml が未知言語として扱われた")

    def test_mixed_files_merged(self) -> None:
        model = self._analyze(
            {
                "Screen.h": "class Screen {\npublic:\n    void show();\n};\n",
                "Screen.cpp": "#include \"Screen.h\"\nvoid Screen::show() {}\n",
                "Widget.qml": "import QtQuick 2.15\nItem {}\n",
            }
        )
        class_names = {c.name for c in model.classes}
        module_names = {m.name for m in model.modules}
                                             
        self.assertIn("Screen", class_names)
        self.assertIn("Widget", class_names)
        self.assertIn("Screen", module_names)
        self.assertIn("Widget", module_names)

    def test_no_collision_keeps_names(self) -> None:
        model = self._analyze(
            {
                "Screen.h": "class Screen {};\n",
                "Panel.qml": "import QtQuick 2.15\nItem {}\n",
            }
        )
        module_names = {m.name for m in model.modules}
        self.assertIn("Panel", module_names)
        self.assertNotIn("Panel__qml", module_names)

    def test_name_collision_suffixes_qml_side(self) -> None:
        model = self._analyze(
            {
                "Widget.h": "class Widget {};\n",
                "Widget.cpp": "#include \"Widget.h\"\n",
                "Widget.qml": "import QtQuick 2.15\nItem {}\n",
                "Screen.qml": "import QtQuick 2.15\nItem {}\n",
            }
        )
        module_names = {m.name for m in model.modules}
                                            
        self.assertIn("Widget", module_names)               
        self.assertIn("Widget__qml", module_names)                
        self.assertIn("Screen", module_names)                       
                                                   
        qml_widget = [c for c in model.classes
                      if c.name == "Widget" and c.module == "Widget__qml"]
        self.assertEqual(len(qml_widget), 1)

    def test_collision_renames_module_fields_and_external_unchanged(self) -> None:
                                                                              
                                                          
        model = self._analyze(
            {
                                                          
                "Widget.h": "class Widget {};\n",
                "Backend.h": "class Backend {\n    QML_ELEMENT\n};\n",
                "Widget.qml": "import QtQuick 2.15\nItem {}\n",
                                                                    
                "Screen.qml": (
                    "import QtQuick 2.15\n"
                    "Widget {\n"
                    "    Backend { }\n"
                    "}\n"
                ),
            }
        )
        screen = _class(model, "Screen")
                                         
        self.assertEqual(screen.bases[0].name, "Widget")
        self.assertEqual(screen.bases[0].base_module, "Widget__qml")
        edge = next(
            e for e in model.compositions if (e.holder, e.held) == ("Screen", "Backend")
        )
                                                                      
        self.assertEqual(edge.holder_module, "Screen")
        self.assertEqual(edge.held_module, "Backend")

    def test_aggregate_counts_summed(self) -> None:
                                                
        model = self._analyze(
            {
                "Screen.h": "class Screen {};\n",
                "Widget.qml": "import QtQuick 2.15\nItem {}\n",
            }
        )
        self.assertEqual(model.skipped_files, [])
        self.assertIsInstance(model.unresolved_call_count, int)
        self.assertGreaterEqual(model.unresolved_call_count, 0)


def _analyze_dict(tc: unittest.TestCase, files: dict[str, str]) -> CodeModel:
    tmp = tempfile.TemporaryDirectory()
    tc.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    _write_project(root, files)
    return analyze(root, language="cpp_qml")


class QmlFunctionExtractionTest(unittest.TestCase):
    

    def test_js_function_signal_and_block_handler(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Rectangle {\n"
                    "    signal clicked(int x)\n"
                    "    function foo() { }\n"
                    "    onClicked: { foo() }\n"
                    "}\n"
                ),
            },
        )
        quals = _func_qualnames(model)
        self.assertIn("Comp.foo", quals)                 
        self.assertIn("Comp.clicked", quals)                  
        self.assertIn("Comp.onClicked", quals)               
        foo = [f for f in model.functions if f.qualname == "Comp.foo"][0]
        self.assertEqual(foo.class_name, "Comp")
        self.assertEqual(foo.module, "Comp")

    def test_signal_overload_folded_to_one(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    signal clicked(int x)\n"
                    "    signal clicked(string s)\n"
                    "}\n"
                ),
            },
        )
        clicked = [f for f in model.functions if f.qualname == "Comp.clicked"]
        self.assertEqual(len(clicked), 1)

    def test_arrow_and_single_expr_handlers_not_functions(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function foo() { }\n"
                    "    onClicked: (mouse) => { foo() }\n"                 
                    "    onWidthChanged: foo()\n"                           
                    "}\n"
                ),
            },
        )
        quals = _func_qualnames(model)
        self.assertIn("Comp.foo", quals)
        self.assertNotIn("Comp.onClicked", quals)
        self.assertNotIn("Comp.onWidthChanged", quals)


class QmlCallResolutionTest(unittest.TestCase):
    

    def test_rule1_same_module(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function foo() { bar() }\n"
                    "    function bar() { }\n"
                    "}\n"
                ),
            },
        )
        self.assertIn(
            ("Comp.Comp.foo", "Comp.Comp.bar", CallResolution.SAME_MODULE.value),
            _call_triples(model),
        )

    def test_rule3_qt_emit_signal_firing(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    signal pinged()\n"
                    "    function foo() { pinged() }\n"
                    "}\n"
                ),
            },
        )
        self.assertIn(
            ("Comp.Comp.foo", "Comp.Comp.pinged", CallResolution.QT_EMIT.value),
            _call_triples(model),
        )

    def test_rule2_qml_handler_wiring(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    signal clicked()\n"
                    "    onClicked: { }\n"
                    "}\n"
                ),
            },
        )
        self.assertIn(
            ("Comp.Comp.clicked", "Comp.Comp.onClicked", CallResolution.QML_HANDLER.value),
            _call_triples(model),
        )

    def test_rule2_unmatched_handler_no_edge_no_unresolved(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    onSomethingWeird: { }\n"                 
                    "}\n"
                ),
            },
        )
        self.assertEqual(model.calls, [])
                                             
        self.assertEqual(model.unresolved_call_count, 0)

    def test_rule4_qml_id_ref(self) -> None:
        model = _analyze_dict(
            self,
            {
                "App.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function go() { btn.press() }\n"
                    "    MyButton { id: btn }\n"
                    "}\n"
                ),
                "MyButton.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function press() { }\n"
                    "}\n"
                ),
            },
        )
        self.assertIn(
            ("App.App.go", "MyButton.MyButton.press", CallResolution.QML_ID_REF.value),
            _call_triples(model),
        )

    def test_rule5_unresolved_counted_no_edge(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function foo() { nope() }\n"
                    "}\n"
                ),
            },
        )
        self.assertEqual(model.calls, [])
        self.assertEqual(model.unresolved_call_count, 1)

    def test_self_recursive_counted(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Comp.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function loop() { loop() }\n"
                    "}\n"
                ),
            },
        )
        self.assertEqual(model.self_recursive_call_count, 1)
        self.assertIn(
            ("Comp.Comp.loop", "Comp.Comp.loop", CallResolution.SAME_MODULE.value),
            _call_triples(model),
        )

    def test_determinism_same_input_same_order(self) -> None:
        files = {
            "Comp.qml": (
                "import QtQuick 2.15\n"
                "Item {\n"
                "    signal clicked()\n"
                "    function a() { b(); clicked() }\n"
                "    function b() { a() }\n"
                "    onClicked: { a() }\n"
                "}\n"
            ),
        }
        first = [
            (e.caller, e.callee, e.resolution.value)
            for e in _analyze_dict(self, files).calls
        ]
        second = [
            (e.caller, e.callee, e.resolution.value)
            for e in _analyze_dict(self, files).calls
        ]
        self.assertEqual(first, second)


class CppQmlCallRenameTest(unittest.TestCase):
    

    def test_collision_renames_call_ids(self) -> None:
        model = _analyze_dict(
            self,
            {
                                           
                "Widget.h": "class Widget {};\n",
                "Widget.cpp": "#include \"Widget.h\"\n",
                "Widget.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function foo() { bar() }\n"
                    "    function bar() { }\n"
                    "}\n"
                ),
            },
        )
        triples = _call_triples(model)
                                                                   
        self.assertIn(
            (
                "Widget__qml.Widget.foo",
                "Widget__qml.Widget.bar",
                CallResolution.SAME_MODULE.value,
            ),
            triples,
        )
                                  
        self.assertFalse(any(c.startswith("Widget.Widget.") for c, _, _ in triples))

    def test_no_collision_keeps_call_ids(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Screen.h": "class Screen {};\n",
                "Panel.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    function foo() { bar() }\n"
                    "    function bar() { }\n"
                    "}\n"
                ),
            },
        )
        triples = _call_triples(model)
        self.assertIn(
            ("Panel.Panel.foo", "Panel.Panel.bar", CallResolution.SAME_MODULE.value),
            triples,
        )
                                           
        self.assertFalse(any("__qml" in c or "__qml" in d for c, d, _ in triples))


def _bases_names(model: CodeModel, class_name: str) -> list[tuple[str, bool]]:
    ci = _class(model, class_name)
    return [(b.name, b.resolved) for b in ci.bases]


class RegisteredModuleMapTest(unittest.TestCase):
    

    def test_same_qualname_multi_module_ascending_wins(self) -> None:
                                                      
        from src.analyzer.lang.cpp_qml import _registered_module_map
        from src.analyzer.model import ClassInfo, CodeModel

        cpp = CodeModel(
            classes=[
                ClassInfo(name="ns.Foo", module="zeta", bases=(), lineno=1),
                ClassInfo(name="ns.Foo", module="alpha", bases=(), lineno=1),
            ]
        )
        result = _registered_module_map(cpp, {"Foo": "ns.Foo"})
        self.assertEqual(result, {"Foo": ("alpha", "ns.Foo")})

    def test_absent_qualname_omitted(self) -> None:
                                                              
        from src.analyzer.lang.cpp_qml import _registered_module_map
        from src.analyzer.model import ClassInfo, CodeModel

        cpp = CodeModel(classes=[ClassInfo(name="Bar", module="bar", bases=(), lineno=1)])
        result = _registered_module_map(cpp, {"Foo": "ns.Foo", "Bar": "Bar"})
        self.assertEqual(result, {"Bar": ("bar", "Bar")})


class RegistrationExtractionTest(unittest.TestCase):
    

    def _extract(self, files: dict[str, str]) -> dict[str, str]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        _write_project(root, files)
        cpp_files = [root / rel for rel in files]
        return registration.extract_registrations(root, cpp_files)

    def test_a_register_type_same_name(self) -> None:
        table = self._extract(
            {"reg.cpp": 'qmlRegisterType<Backend>("App",1,0,"Backend");\n'}
        )
        self.assertEqual(table, {"Backend": "Backend"})

    def test_a_register_type_aliased_name(self) -> None:
        table = self._extract(
            {"reg.cpp": 'qmlRegisterType<Engine>("App",1,0,"MyEngine");\n'}
        )
        self.assertEqual(table, {"MyEngine": "Engine"})

    def test_a_uncreatable_and_singleton_qml_name(self) -> None:
        table = self._extract(
            {
                "reg.cpp": (
                    'qmlRegisterUncreatableType<Base>("App",1,0,"Base","no");\n'
                    'qmlRegisterSingletonType<Cfg>("App",1,0,"Config", cb);\n'
                )
            }
        )
        self.assertEqual(table["Base"], "Base")
        self.assertEqual(table["Config"], "Cfg")

    def test_a_namespace_qualified_cpp_class_keeps_qualifier(self) -> None:
                                                                  
        table = self._extract(
            {"reg.cpp": 'qmlRegisterType<ns::Core>("App",1,0,"Core");\n'}
        )
        self.assertEqual(table, {"Core": "ns.Core"})

    def test_a_multiline_call(self) -> None:
        table = self._extract(
            {
                "reg.cpp": (
                    "qmlRegisterType<Backend>(\n"
                    '    "App", 1, 0,\n'
                    '    "Backend"\n'
                    ");\n"
                )
            }
        )
        self.assertEqual(table, {"Backend": "Backend"})

    def test_b_qml_element_uses_class_name(self) -> None:
        table = self._extract(
            {"Foo.h": "class Foo {\n    QML_ELEMENT\npublic:\n    int x;\n};\n"}
        )
        self.assertEqual(table, {"Foo": "Foo"})

    def test_b_qml_named_element_uses_arg(self) -> None:
        table = self._extract(
            {"Bar.h": "class Bar {\n    QML_NAMED_ELEMENT(Widget)\n};\n"}
        )
        self.assertEqual(table, {"Widget": "Bar"})

    def test_b_qml_singleton_no_spurious_entry(self) -> None:
        table = self._extract(
            {
                "Svc.h": (
                    "class Svc : public QObject {\n"
                    "    QML_ELEMENT\n"
                    "    QML_SINGLETON\n"
                    "};\n"
                )
            }
        )
        self.assertEqual(table, {"Svc": "Svc"})

    def test_b_export_macro_before_class_name(self) -> None:
        table = self._extract(
            {"Bar.h": "class Q_DECL_EXPORT Bar : public QObject {\n    QML_ELEMENT\n};\n"}
        )
        self.assertEqual(table, {"Bar": "Bar"})

    def test_a_line_commented_call_not_registered(self) -> None:
        table = self._extract(
            {"reg.cpp": '// qmlRegisterType<Backend>("App",1,0,"Backend");\n'}
        )
        self.assertEqual(table, {})

    def test_a_block_commented_call_not_registered(self) -> None:
        table = self._extract(
            {"reg.cpp": '/* qmlRegisterType<Backend>("App",1,0,"Backend"); */\n'}
        )
        self.assertEqual(table, {})

    def test_a_literal_with_comment_markers_still_registered(self) -> None:
                                                   
        table = self._extract(
            {"reg.cpp": 'qmlRegisterType<Backend>("a//b/*c",1,0,"Backend");\n'}
        )
        self.assertEqual(table, {"Backend": "Backend"})

    def test_a_namespaced_cpp_class_qualified_value(self) -> None:
                                                                 
        table = self._extract(
            {"reg.cpp": 'qmlRegisterType<app::Engine>("App",1,0,"MyEngine");\n'}
        )
        self.assertEqual(table, {"MyEngine": "app.Engine"})

    def test_a_bare_cpp_class_simple_name_unchanged(self) -> None:
                                    
        table = self._extract(
            {"reg.cpp": 'qmlRegisterType<Engine>("App",1,0,"MyEngine");\n'}
        )
        self.assertEqual(table, {"MyEngine": "Engine"})

    def test_b_qml_element_in_namespace_qualified_value(self) -> None:
                                                                  
        table = self._extract(
            {"Foo.h": "namespace app {\nclass Backend {\n    QML_ELEMENT\n};\n}\n"}
        )
        self.assertEqual(table, {"Backend": "app.Backend"})

    def test_b_qml_element_in_nested_namespace(self) -> None:
                                           
        table = self._extract(
            {
                "C.h": (
                    "namespace a {\nnamespace b {\n"
                    "class C {\n    QML_ELEMENT\n};\n"
                    "}\n}\n"
                )
            }
        )
        self.assertEqual(table, {"C": "a.b.C"})

    def test_b_qml_named_element_in_namespace_qualified_value(self) -> None:
                                                                            
        table = self._extract(
            {"Bar.h": "namespace app {\nclass Meter {\n    QML_NAMED_ELEMENT(Gauge)\n};\n}\n"}
        )
        self.assertEqual(table, {"Gauge": "app.Meter"})

    def test_determinism_duplicate_qml_name_stable(self) -> None:
        files = {
            "a.cpp": 'qmlRegisterType<Zebra>("App",1,0,"Dup");\n',
            "b.cpp": 'qmlRegisterType<Apple>("App",1,0,"Dup");\n',
        }
        first = self._extract(files)
        second = self._extract(files)
        self.assertEqual(first, second)
                                                      
        self.assertEqual(first, {"Dup": "Apple"})


class CppQmlLinkageTest(unittest.TestCase):
    

    def test_registered_root_type_inheritance_resolved(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Backend.h": "class Backend {\n    QML_ELEMENT\n};\n",
                "Screen.qml": "import QtQuick 2.15\nBackend {\n}\n",
            },
        )
        self.assertEqual(_bases_names(model, "Screen"), [("Backend", True)])

    def test_registered_alias_root_type_uses_cpp_class(self) -> None:
        model = _analyze_dict(
            self,
            {
                "reg.cpp": 'qmlRegisterType<Engine>("App",1,0,"MyEngine");\n',
                "Engine.h": "class Engine {};\n",
                "Screen.qml": "import QtQuick 2.15\nMyEngine {\n}\n",
            },
        )
                                                                       
        self.assertEqual(_bases_names(model, "Screen"), [("Engine", True)])

    def test_registered_child_type_composition(self) -> None:
        model = _analyze_dict(
            self,
            {
                "Backend.h": "class Backend {\n    QML_ELEMENT\n};\n",
                "App.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    Backend { }\n"
                    "}\n"
                ),
            },
        )
        self.assertIn(("App", "Backend"), _comp_pairs(model))

    def test_registered_alias_child_uses_cpp_class(self) -> None:
        model = _analyze_dict(
            self,
            {
                "reg.cpp": 'qmlRegisterType<Engine>("App",1,0,"MyEngine");\n',
                "Engine.h": "class Engine {};\n",
                "App.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    MyEngine { }\n"
                    "}\n"
                ),
            },
        )
        pairs = _comp_pairs(model)
        self.assertIn(("App", "Engine"), pairs)
        self.assertNotIn(("App", "MyEngine"), pairs)

    def test_unregistered_external_type_unchanged(self) -> None:
                                                           
        model = _analyze_dict(
            self,
            {
                "Backend.h": "class Backend {\n    QML_ELEMENT\n};\n",
                "App.qml": (
                    "import QtQuick 2.15\n"
                    "Rectangle {\n"
                    "    Label { }\n"
                    "}\n"
                ),
            },
        )
        self.assertEqual(_bases_names(model, "App"), [("Rectangle", False)])
        self.assertFalse(any(h == "App" for h, _ in _comp_pairs(model)))

    def test_project_qml_type_preferred_over_registration(self) -> None:
                                                      
        model = _analyze_dict(
            self,
            {
                "reg.cpp": 'qmlRegisterType<CppButton>("App",1,0,"MyButton");\n',
                "CppButton.h": "class CppButton {};\n",
                "MyButton.qml": "import QtQuick 2.15\nItem {\n}\n",
                "Screen.qml": "import QtQuick 2.15\nMyButton {\n}\n",
            },
        )
                                                                       
        self.assertEqual(_bases_names(model, "Screen"), [("MyButton", True)])

    def test_external_cpp_endpoint_module_backfilled(self) -> None:
                                                                                
        model = _analyze_dict(
            self,
            {
                "Backend.h": "class Backend {\n    QML_ELEMENT\n};\n",
                "Screen.qml": "import QtQuick 2.15\nBackend {\n}\n",
                "App.qml": (
                    "import QtQuick 2.15\n"
                    "Item {\n"
                    "    Backend { }\n"
                    "}\n"
                ),
            },
        )
        screen = _class(model, "Screen")
                                                                              
        self.assertTrue(screen.bases[0].resolved)
        self.assertEqual(screen.bases[0].base_module, "Backend")
        edge = next(e for e in model.compositions if (e.holder, e.held) == ("App", "Backend"))
        self.assertEqual(edge.holder_module, "App")                 
        self.assertEqual(edge.held_module, "Backend")                        

    def test_external_module_is_definition_file_not_registration_file(self) -> None:
                                                                         
                                            
        model = _analyze_dict(
            self,
            {
                "register.cpp": 'qmlRegisterType<ns::Foo>("App",1,0,"Foo");\n',
                "foo.h": "namespace ns {\nclass Foo {\n};\n}\n",
                "Screen.qml": "import QtQuick 2.15\nFoo {\n}\n",
                "App.qml": (
                    "import QtQuick 2.15\nItem {\n    Foo { }\n}\n"
                ),
            },
        )
        screen = _class(model, "Screen")
        self.assertTrue(screen.bases[0].resolved)
        self.assertEqual(screen.bases[0].name, "ns.Foo")                  
        self.assertEqual(screen.bases[0].base_module, "foo")                          
        edge = next(e for e in model.compositions if e.holder == "App" and e.held == "ns.Foo")
        self.assertEqual(edge.held_module, "foo")

    def test_external_module_qml_named_element(self) -> None:
                                                                   
        model = _analyze_dict(
            self,
            {
                "Engine.h": "class Engine {\n    QML_NAMED_ELEMENT(MyEngine)\n};\n",
                "Screen.qml": "import QtQuick 2.15\nMyEngine {\n}\n",
                "App.qml": (
                    "import QtQuick 2.15\nItem {\n    MyEngine { }\n}\n"
                ),
            },
        )
        screen = _class(model, "Screen")
        self.assertEqual(screen.bases[0].name, "Engine")
        self.assertEqual(screen.bases[0].base_module, "Engine")
        edge = next(e for e in model.compositions if e.holder == "App" and e.held == "Engine")
        self.assertEqual(edge.held_module, "Engine")

    def test_external_absent_qualname_not_generated(self) -> None:
                                                                           
        model = _analyze_dict(
            self,
            {
                                              
                "register.cpp": 'qmlRegisterType<Ghost>("App",1,0,"Ghost");\n',
                "Screen.qml": "import QtQuick 2.15\nGhost {\n}\n",
                "App.qml": (
                    "import QtQuick 2.15\nItem {\n    Ghost { }\n}\n"
                ),
            },
        )
        screen = _class(model, "Screen")
                                                                
        self.assertFalse(screen.bases[0].resolved)
        self.assertIsNone(screen.bases[0].base_module)
                                          
        self.assertFalse(any(e.held == "Ghost" for e in model.compositions))

    def test_determinism_same_input_same_edges(self) -> None:
        files = {
            "Backend.h": "class Backend {\n    QML_ELEMENT\n};\n",
            "Engine.h": "class Engine {\n    QML_NAMED_ELEMENT(MyEngine)\n};\n",
            "App.qml": (
                "import QtQuick 2.15\n"
                "Backend {\n"
                "    MyEngine { }\n"
                "    Backend { }\n"
                "}\n"
            ),
        }
        first = _analyze_dict(self, files)
        second = _analyze_dict(self, files)
        self.assertEqual(
            [(e.holder, e.held) for e in first.compositions],
            [(e.holder, e.held) for e in second.compositions],
        )
        self.assertEqual(
            [(b.name, b.resolved) for b in _class(first, "App").bases],
            [(b.name, b.resolved) for b in _class(second, "App").bases],
        )


if __name__ == "__main__":                    
    unittest.main()
