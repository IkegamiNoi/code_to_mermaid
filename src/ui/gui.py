








from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from . import settings
from .pipeline import PipelineError, RunConfig, format_summary, run

                                                          
_DIAGRAM_ITEMS: tuple[tuple[str, str], ...] = (
    ("関数呼び出し", "callgraph"),
    ("モジュール依存", "module_deps"),
    ("クラス図", "class_diagram"),
    ("集約呼び出し", "agg_callgraph"),
)

                                                       
_LANGUAGE_ITEMS: tuple[tuple[str, str], ...] = (
    ("Python", "python"),
    ("C++", "cpp"),
    ("C++ & Qt", "cpp_qt"),
    ("C++ & QML", "cpp_qml"),
)

                                     
_ENCODING_CHOICES: tuple[str, ...] = ("utf-8", "cp932")


class App:
    

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        root.title("code_to_mermaid")
        self._saved = settings.load_settings()

        self._target = tk.StringVar(value=self._saved.get("target_dir", ""))
        self._out = tk.StringVar(value=self._saved.get("out_dir", ""))
        self._base = tk.StringVar(value=self._saved.get("base_name", ""))
        saved_language = self._saved.get("language", "python")
        self._language_display = tk.StringVar(value=self._display_for_language(saved_language))
        self._encoding = tk.StringVar(value=self._saved.get("encoding", "utf-8"))
        saved_diagrams = self._saved.get("diagrams", ["callgraph"])
        self._diagram_vars: dict[str, tk.BooleanVar] = {
            key: tk.BooleanVar(value=key in saved_diagrams)
            for _, key in _DIAGRAM_ITEMS
        }
        self._format = tk.StringVar(value=self._saved.get("output_format", "mermaid"))
        self._include_tests = tk.BooleanVar(value=self._saved.get("include_tests", False))
        self._category = tk.BooleanVar(value=self._saved.get("category", True))
        self._markdown = tk.BooleanVar(value=self._saved.get("markdown", False))
        self._strip_prefix = tk.BooleanVar(value=self._saved.get("strip_prefix", False))
        self._direction = tk.StringVar(value=self._saved.get("direction", "TD"))
        self._collapsed = tk.StringVar(value=self._saved.get("collapsed", "auto"))
        self._excludes = tk.StringVar(value=self._saved.get("excludes_text", ""))

        self._run_button: ttk.Button | None = None
        self._result: tk.Text | None = None
        self._build_widgets()

                                                                 
    def _build_widgets(self) -> None:
        
        frame = ttk.Frame(self._root, padding=8)
        frame.pack(fill="both", expand=True)
        row = 0
        row = self._build_path_section(frame, row)       
        row = self._build_language_section(frame, row)                   
        row = self._build_diagram_section(frame, row)     
        row = self._build_format_section(frame, row)     
        row = self._build_option_section(frame, row)     
        row = self._build_run_button(frame, row)     
        self._build_result_area(frame, row)     

    def _build_path_section(self, frame: ttk.Frame, row: int) -> int:
        
                     
        row = self._path_row(frame, row, "解析対象フォルダ", self._target)
                             
        row = self._path_row(frame, row, "出力先フォルダ", self._out)
                   
        ttk.Label(frame, text="出力ベース名").grid(row=row, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self._base, width=40).grid(
            row=row, column=1, sticky="we"
        )
        return row + 1

    def _build_language_section(self, frame: ttk.Frame, row: int) -> int:
        
        ttk.Label(frame, text="解析言語").grid(row=row, column=0, sticky="w")
        lang_frame = ttk.Frame(frame)
        lang_frame.grid(row=row, column=1, sticky="w")
        ttk.Combobox(
            lang_frame,
            textvariable=self._language_display,
            values=[label for label, _ in _LANGUAGE_ITEMS],
            state="readonly",
            width=12,
        ).pack(side="left")
        ttk.Label(lang_frame, text="エンコーディング").pack(side="left", padx=(12, 4))
        ttk.Combobox(
            lang_frame,
            textvariable=self._encoding,
            values=_ENCODING_CHOICES,
            state="normal",
            width=10,
        ).pack(side="left")
        return row + 1

    def _build_diagram_section(self, frame: ttk.Frame, row: int) -> int:
        
        ttk.Label(frame, text="図の種類").grid(row=row, column=0, sticky="nw")
        diagram_frame = ttk.Frame(frame)
        diagram_frame.grid(row=row, column=1, sticky="w")
        for label, key in _DIAGRAM_ITEMS:
            ttk.Checkbutton(
                diagram_frame, text=label, variable=self._diagram_vars[key]
            ).pack(anchor="w")
        return row + 1

    def _build_format_section(self, frame: ttk.Frame, row: int) -> int:
        
        ttk.Label(frame, text="出力形式").grid(row=row, column=0, sticky="nw")
        format_frame = ttk.Frame(frame)
        format_frame.grid(row=row, column=1, sticky="w")
        for label, value in (("mermaid", "mermaid"), ("json", "json"), ("両方", "both")):
            ttk.Radiobutton(
                format_frame, text=label, value=value, variable=self._format
            ).pack(side="left")
        return row + 1

    def _build_option_section(self, frame: ttk.Frame, row: int) -> int:
        
        ttk.Label(frame, text="オプション").grid(row=row, column=0, sticky="nw")
        opt_frame = ttk.Frame(frame)
        opt_frame.grid(row=row, column=1, sticky="w")
        ttk.Checkbutton(
            opt_frame, text="テストを含める", variable=self._include_tests
        ).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(opt_frame, text="カテゴリ付与", variable=self._category).grid(
            row=0, column=1, sticky="w"
        )
        ttk.Checkbutton(opt_frame, text="Markdown 出力", variable=self._markdown).grid(
            row=1, column=0, sticky="w"
        )
        ttk.Checkbutton(
            opt_frame, text="先頭パッケージ名を省く", variable=self._strip_prefix
        ).grid(row=1, column=1, sticky="w")
        ttk.Label(opt_frame, text="流れ方向").grid(row=2, column=0, sticky="w")
        ttk.Combobox(
            opt_frame,
            textvariable=self._direction,
            values=("TD", "LR"),
            state="readonly",
            width=6,
        ).grid(row=2, column=1, sticky="w")
        ttk.Label(opt_frame, text="折りたたみ初期状態").grid(row=3, column=0, sticky="w")
        ttk.Combobox(
            opt_frame,
            textvariable=self._collapsed,
            values=("auto", "all", "none"),
            state="readonly",
            width=6,
        ).grid(row=3, column=1, sticky="w")
        ttk.Label(opt_frame, text="追加除外パターン(;区切り)").grid(
            row=4, column=0, sticky="w"
        )
        ttk.Entry(opt_frame, textvariable=self._excludes, width=30).grid(
            row=4, column=1, sticky="we"
        )
        return row + 1

    def _build_run_button(self, frame: ttk.Frame, row: int) -> int:
        
        self._run_button = ttk.Button(frame, text="実行", command=self._on_run)
        self._run_button.grid(row=row, column=0, columnspan=2, pady=6)
        return row + 1

    def _build_result_area(self, frame: ttk.Frame, row: int) -> None:
        
        self._result = tk.Text(frame, height=18, width=80, state="disabled")
        self._result.grid(row=row, column=0, columnspan=2, sticky="nsew")
        frame.rowconfigure(row, weight=1)
        frame.columnconfigure(1, weight=1)

    def _path_row(
        self, frame: ttk.Frame, row: int, label: str, var: tk.StringVar
    ) -> int:
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w")
        entry_frame = ttk.Frame(frame)
        entry_frame.grid(row=row, column=1, sticky="we")
        ttk.Entry(entry_frame, textvariable=var, width=34).pack(side="left", fill="x")
        ttk.Button(
            entry_frame, text="参照…", command=lambda: self._browse(var)
        ).pack(side="left")
        return row + 1

    @staticmethod
    def _display_for_language(language: str) -> str:
        
        for label, lang_id in _LANGUAGE_ITEMS:
            if lang_id == language:
                return label
        return _LANGUAGE_ITEMS[0][0]

    @staticmethod
    def _language_from_display(display: str) -> str:
        
        for label, lang_id in _LANGUAGE_ITEMS:
            if label == display:
                return lang_id
        return _LANGUAGE_ITEMS[0][1]

    def _browse(self, var: tk.StringVar) -> None:
        chosen = filedialog.askdirectory()
        if chosen:
            var.set(chosen)

                                                                          
    def _build_config(self) -> RunConfig:
        diagrams = tuple(
            key for _, key in _DIAGRAM_ITEMS if self._diagram_vars[key].get()
        )
        excludes = tuple(
            part.strip() for part in self._excludes.get().split(";") if part.strip()
        )
        out_text = self._out.get().strip()
        base_text = self._base.get().strip()
        encoding = self._encoding.get().strip() or "utf-8"
        return RunConfig(
            target_dir=Path(self._target.get().strip()),
            out_dir=Path(out_text) if out_text else None,
            base_name=base_text or None,
            language=self._language_from_display(self._language_display.get()),
            encoding=encoding,
            diagrams=diagrams,
            output_format=self._format.get(),                          
            include_tests=self._include_tests.get(),
            excludes=excludes,
            category=self._category.get(),
            direction=self._direction.get(),                          
            collapsed=self._collapsed.get(),                          
            markdown=self._markdown.get(),
            strip_prefix=self._strip_prefix.get(),
        )

    def _on_run(self) -> None:
        assert self._run_button is not None
        if not self._target.get().strip():
            self._show("エラー: 解析対象フォルダを指定してください。")
            return
        self._run_button.state(["disabled"])
        self._root.update_idletasks()
        try:
            config = self._build_config()
            try:
                result = run(config)
            except PipelineError as exc:
                self._show(f"エラー: {exc}")
                return
            self._persist(config)
            self._show(format_summary(result))
        finally:
            self._run_button.state(["!disabled"])

    def _persist(self, config: RunConfig) -> None:
        
        values = {
            "target_dir": str(config.target_dir),
            "out_dir": self._out.get().strip(),
            "base_name": self._base.get().strip(),
            "language": config.language,
            "encoding": config.encoding,
            "diagrams": list(config.diagrams),
            "output_format": config.output_format,
            "include_tests": config.include_tests,
            "category": config.category,
            "markdown": config.markdown,
            "strip_prefix": config.strip_prefix,
            "direction": config.direction,
            "collapsed": config.collapsed,
            "excludes_text": self._excludes.get().strip(),
        }
        try:
            settings.save_settings(values)
        except OSError as exc:
            self._append(f"\n(設定の保存に失敗しました: {exc})")

    def _show(self, text: str) -> None:
        assert self._result is not None
        self._result.configure(state="normal")
        self._result.delete("1.0", "end")
        self._result.insert("1.0", text)
        self._result.configure(state="disabled")

    def _append(self, text: str) -> None:
        assert self._result is not None
        self._result.configure(state="normal")
        self._result.insert("end", text)
        self._result.configure(state="disabled")


def main() -> int:
    
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0
