








from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SETTINGS_DIR: Path = Path.home() / ".code_to_mermaid"
SETTINGS_PATH: Path = SETTINGS_DIR / "settings.json"


def load_settings(path: Path = SETTINGS_PATH) -> dict[str, Any]:
    
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def save_settings(values: dict[str, Any], path: Path = SETTINGS_PATH) -> None:
    



    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(values, ensure_ascii=False, indent=2)
    path.write_text(text, encoding="utf-8")
