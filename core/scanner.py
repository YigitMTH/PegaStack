from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

CATEGORY_MAP: dict[str, set[str]] = {
    "Images": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico", ".tiff", ".avif"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".rtf", ".csv", ".odt", ".epub"},
    "Code": {".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json", ".yaml", ".yml", ".xml", ".c", ".cpp", ".h", ".hpp", ".java", ".cs", ".rs", ".go", ".sql", ".sh", ".bat", ".ps1", ".ini", ".cfg", ".toml"},
    "Videos": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".flv", ".m4v"},
    "Audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus"},
    "Installers": {".exe", ".msi", ".msix", ".appx", ".dmg", ".pkg", ".deb", ".rpm", ".apk"},
}

DOWNLOADING_EXTENSIONS = {".crdownload", ".part", ".tmp", ".download"}
IGNORED_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
IGNORED_DIRS = {"$recycle.bin", "system volume information", "recovery", "config.msi"}


def get_default_downloads_dir() -> Path:
    downloads = Path.home() / "Downloads"
    return downloads if downloads.exists() else Path.home()


def format_size(size_bytes: int) -> str:
    val = float(max(0, size_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(val)} B"
            return f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{size_bytes} B"


def format_timestamp(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def detect_category(ext: str) -> str:
    low = ext.lower()
    if low in DOWNLOADING_EXTENSIONS:
        return "Downloading"
    for cat, exts in CATEGORY_MAP.items():
        if low in exts:
            return cat
    return "Other"


def scan_directory(target_dir: str | Path | None = None) -> list[dict[str, Any]]:
    root = Path(target_dir) if target_dir else get_default_downloads_dir()
    if not root.exists() or not root.is_dir():
        return []

    results: list[dict[str, Any]] = []
    try:
        with os.scandir(root) as it:
            for entry in it:
                if entry.name.lower() in IGNORED_FILES:
                    continue
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue

                p = Path(entry.path)
                ext = p.suffix.lower()
                category = detect_category(ext)

                results.append(
                    {
                        "name": entry.name,
                        "stem": p.stem,
                        "ext": ext,
                        "path": entry.path,
                        "size_bytes": st.st_size,
                        "size_human": format_size(st.st_size),
                        "created_ts": st.st_ctime,
                        "created_str": format_timestamp(st.st_ctime),
                        "modified_ts": st.st_mtime,
                        "modified_str": format_timestamp(st.st_mtime),
                        "category": category,
                        "is_image": category == "Images",
                    }
                )
    except OSError:
        return []

    return results


def scan_subdirectories(target_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Tek seviyeli alt klasör taraması (Windows Explorer klasör gezinmesi için)."""
    root = Path(target_dir) if target_dir else get_default_downloads_dir()
    if not root.exists() or not root.is_dir():
        return []

    folders: list[dict[str, Any]] = []
    try:
        with os.scandir(root) as it:
            for entry in it:
                if entry.name.lower() in IGNORED_DIRS:
                    continue
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue

                folders.append(
                    {
                        "name": entry.name,
                        "path": entry.path,
                        "is_dir": True,
                        "created_ts": st.st_ctime,
                        "created_str": format_timestamp(st.st_ctime),
                        "modified_ts": st.st_mtime,
                        "modified_str": format_timestamp(st.st_mtime),
                    }
                )
    except OSError:
        return []

    folders.sort(key=lambda d: d["name"].lower())
    return folders