






from __future__ import annotations

from .adapter import UnknownLanguageError
from .lang.cpp import CPP_ADAPTER, CPP_QT_ADAPTER
from .lang.cpp_qml import CPP_QML_ADAPTER
from .lang.python import PYTHON_ADAPTER
from .registry import analyze, available_languages, register_adapter

              
register_adapter(PYTHON_ADAPTER)
register_adapter(CPP_ADAPTER)
register_adapter(CPP_QT_ADAPTER)
register_adapter(CPP_QML_ADAPTER)

__all__ = ["analyze", "available_languages", "UnknownLanguageError"]
