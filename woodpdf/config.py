"""User configuration persisted to %APPDATA%/WoodPDF/config.json."""

import json
import os
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "WoodPDF"
CONFIG_PATH = APP_DIR / "config.json"
SIGNATURE_DIR = APP_DIR / "signatures"
AUTOSAVE_DIR = APP_DIR / "autosave"
STAMP_DIR = APP_DIR / "stamps"

DEFAULTS = {
    "theme": "dark",            # dark | light | system
    "reading_mode": "normal",   # normal | sepia | white
    "recent_files": [],
    "max_recents": 12,
    "view_mode": "continuous",  # single | continuous | spread
    "zoom_mode": "fit_width",   # fit_width | fit_page | custom
    "zoom": 1.0,
    "autosave_minutes": 3,
    "ocr_language": "eng",
    "tesseract_path": "",
    "last_dir": "",
    "sidebar_visible": True,
    "window_geometry": None,
}


class Config:
    def __init__(self):
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            if CONFIG_PATH.exists():
                stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                self.data.update(stored)
        except Exception:
            pass

    def save(self):
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(
                json.dumps(self.data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def get(self, key, default=None):
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def add_recent(self, path: str):
        recents = [p for p in self.data.get("recent_files", []) if p != path]
        recents.insert(0, path)
        self.data["recent_files"] = recents[: self.get("max_recents", 12)]
        self.save()


config = Config()

for _d in (APP_DIR, SIGNATURE_DIR, AUTOSAVE_DIR, STAMP_DIR):
    try:
        _d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
