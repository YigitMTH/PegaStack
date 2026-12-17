from __future__ import annotations

import json
import os
import string
from pathlib import Path
from typing import Any


def _get_anchors_file() -> Path:
    cache_dir = Path.home() / ".pegastack_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "anchors.json"


def normalize_dir_key(path_str: str) -> str:
    try:
        resolved = str(Path(path_str).expanduser().resolve())
    except OSError:
        resolved = path_str
    return os.path.normcase(os.path.normpath(resolved))


def _default_anchors() -> list[dict[str, Any]]:
    home = Path.home()
    candidates = [
        ("İndirilenler", home / "Downloads", "downloads", True),
        ("Masaüstü", home / "Desktop", "desktop", False),
        ("Belgeler", home / "Documents", "documents", False),
        ("Resimler", home / "Pictures", "pictures", False),
    ]
    items: list[dict[str, Any]] = []
    for label, p, icon, locked in candidates:
        if p.exists() and p.is_dir():
            items.append(
                {
                    "label": label,
                    "path": str(p),
                    "icon": icon,
                    "locked": locked,
                }
            )
    if not items:
        items.append({"label": home.name or "Home", "path": str(home), "icon": "folder", "locked": True})
    return items


def load_anchors() -> list[dict[str, Any]]:
    path = _get_anchors_file()
    if not path.exists():
        defaults = _default_anchors()
        save_anchors(defaults)
        return _hydrate_anchors(defaults)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not data:
            defaults = _default_anchors()
            save_anchors(defaults)
            return _hydrate_anchors(defaults)
        return _hydrate_anchors(data)
    except Exception:
        defaults = _default_anchors()
        return _hydrate_anchors(defaults)


def _hydrate_anchors(raw_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for item in raw_list:
        p_str = str(item.get("path") or "").strip()
        if not p_str:
            continue
        key = normalize_dir_key(p_str)
        if key in seen:
            continue
        seen.add(key)
        p = Path(p_str)
        cleaned.append(
            {
                "label": str(item.get("label") or p.name or p_str),
                "path": str(p),
                "icon": str(item.get("icon") or "folder"),
                "locked": bool(item.get("locked", False)),
                "exists": p.exists() and p.is_dir(),
            }
        )
    return cleaned


def save_anchors(anchors: list[dict[str, Any]]) -> None:
    payload = [
        {
            "label": a["label"],
            "path": a["path"],
            "icon": a.get("icon", "folder"),
            "locked": bool(a.get("locked", False)),
        }
        for a in anchors
    ]
    _get_anchors_file().write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def add_anchor(folder_path: str, label: str | None = None) -> tuple[bool, list[dict[str, Any]], str | None]:
    p = Path(folder_path).expanduser()
    if not p.exists() or not p.is_dir():
        return False, load_anchors(), "Geçerli bir klasör bulunamadı."

    resolved = str(p.resolve())
    target_key = normalize_dir_key(resolved)
    anchors = load_anchors()

    for existing in anchors:
        if normalize_dir_key(existing["path"]) == target_key:
            return False, anchors, "Bu klasör zaten sabitli."

    display_name = (label or p.name or resolved).strip()
    anchors.append(
        {
            "label": display_name,
            "path": resolved,
            "icon": "folder",
            "locked": False,
            "exists": True,
        }
    )
    save_anchors(anchors)
    return True, _hydrate_anchors(anchors), None


def remove_anchor(folder_path: str) -> tuple[bool, list[dict[str, Any]]]:
    target_key = normalize_dir_key(folder_path)
    anchors = load_anchors()
    kept = [
        a for a in anchors
        if a.get("locked") or normalize_dir_key(a["path"]) != target_key
    ]
    removed = len(kept) != len(anchors)
    if removed:
        save_anchors(kept)
    return removed, _hydrate_anchors(kept)


def get_available_drives() -> list[dict[str, str]]:
    if os.name == "nt":
        drives = []
        for letter in string.ascii_uppercase:
            root = f"{letter}:\\"
            if os.path.exists(root):
                drives.append({"label": f"Yerel Disk ({letter}:)", "short": f"{letter}:", "path": root})
        return drives
    return [{"label": "Kök (/)", "short": "/", "path": "/"}]