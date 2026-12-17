from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

CATEGORY_MAP: dict[str, set[str]] = {
    "Images": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico", ".tiff", ".avif"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv", ".rtf"},
    "Code": {".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json", ".yaml", ".yml", ".cpp", ".c", ".h", ".java", ".cs", ".rs", ".go", ".sql", ".sh"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".flv"},
    "Audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac"},
    "Installers": {".exe", ".msi", ".msix", ".bat", ".apk", ".iso", ".dmg"},
}

DOWNLOADING_EXTENSIONS = {".crdownload", ".part", ".tmp", ".download"}
IGNORED_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}


def get_default_downloads_dir() -> Path:
    return Path.home() / "Downloads"


def format_size(size_bytes: int) -> str:
    if size_bytes < 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(size_bytes)
    for unit in units:
        if size < 1024.0 or unit == units[-1]:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size_bytes} B"


def format_timestamp(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def detect_category(ext: str) -> str:
    ext_lower = ext.lower()
    if ext_lower in DOWNLOADING_EXTENSIONS:
        return "Downloading"
    for category, extensions in CATEGORY_MAP.items():
        if ext_lower in extensions:
            return category
    return "Other"


def scan_directory(target_dir: str | Path | None = None) -> list[dict[str, Any]]:
    folder = Path(target_dir) if target_dir else get_default_downloads_dir()
    if not folder.exists() or not folder.is_dir():
        return []

    results: list[dict[str, Any]] = []

    try:
        entries = list(os.scandir(folder))
    except OSError:
        return []

    for entry in entries:
        if not entry.is_file():
            continue
        if entry.name.lower() in IGNORED_FILES:
            continue

        try:
            stat = entry.stat()
        except OSError:
            continue

        path_obj = Path(entry.path)
        ext = path_obj.suffix.lower()
        category = detect_category(ext)

        results.append(
            {
                "name": entry.name,
                "stem": path_obj.stem,
                "ext": ext,
                "path": str(path_obj),
                "category": category,
                "size_bytes": stat.st_size,
                "size_human": format_size(stat.st_size),
                "created_ts": stat.st_ctime,
                "created_str": format_timestamp(stat.st_ctime),
                "modified_ts": stat.st_mtime,
                "modified_str": format_timestamp(stat.st_mtime),
                "is_image": category == "Images",
                "is_downloading": ext in DOWNLOADING_EXTENSIONS,
            }
        )

    return results