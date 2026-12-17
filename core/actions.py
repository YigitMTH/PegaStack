from __future__ import annotations

import base64
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps
from send2trash import send2trash

# (path, mtime, max_dim) -> data_uri önbelleği
_PREVIEW_CACHE: dict[tuple[str, float, int], dict[str, Any]] = {}
_MAX_CACHE_ITEMS = 400


def _unique_destination(dest_dir: Path, filename: str) -> Path:
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    counter = 1
    while True:
        candidate = dest_dir / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def open_file(file_path: str) -> dict[str, Any]:
    path = Path(file_path)
    if not path.exists():
        return {"ok": False, "error": "Dosya bulunamadı."}
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def reveal_in_explorer(file_path: str) -> dict[str, Any]:
    path = Path(file_path)
    if not path.exists():
        return {"ok": False, "error": "Dosya bulunamadı."}
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def trash_file(file_path: str) -> dict[str, Any]:
    path = Path(file_path)
    if not path.exists():
        return {"ok": False, "error": "Dosya zaten yok."}
    try:
        send2trash(str(path))
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def move_file(file_path: str, dest_dir: str) -> dict[str, Any]:
    src = Path(file_path)
    dst_folder = Path(dest_dir)
    if not src.exists():
        return {"ok": False, "error": "Kaynak dosya bulunamadı."}
    if not dst_folder.exists() or not dst_folder.is_dir():
        return {"ok": False, "error": "Hedef klasör geçersiz."}
    if src.parent.resolve() == dst_folder.resolve():
        return {"ok": False, "error": "Dosya zaten bu klasörde."}
    try:
        target = _unique_destination(dst_folder, src.name)
        shutil.move(str(src), str(target))
        return {"ok": True, "new_path": str(target)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def import_files_into_dir(file_paths: list[str], target_dir: str) -> dict[str, Any]:
    dst_folder = Path(target_dir)
    if not dst_folder.exists() or not dst_folder.is_dir():
        return {"ok": False, "error": "Hedef klasör bulunamadı.", "count": 0}

    imported = 0
    errors: list[str] = []

    for raw_path in file_paths:
        src = Path(raw_path)
        if not src.exists() or not src.is_file():
            continue
        if src.parent.resolve() == dst_folder.resolve():
            continue
        try:
            target = _unique_destination(dst_folder, src.name)
            shutil.copy2(str(src), str(target))
            imported += 1
        except Exception as exc:
            errors.append(f"{src.name}: {exc}")

    return {"ok": imported > 0 or not errors, "count": imported, "errors": errors}


def get_image_preview(file_path: str, max_dim: int = 120) -> dict[str, Any]:
    path = Path(file_path)
    if not path.exists():
        return {"ok": False, "error": "Görsel bulunamadı."}

    try:
        mtime = path.stat().st_mtime
    except OSError as exc:
        return {"ok": False, "error": str(exc)}

    cache_key = (str(path), mtime, max_dim)
    if cache_key in _PREVIEW_CACHE:
        return _PREVIEW_CACHE[cache_key]

    ext = path.suffix.lower()
    if ext == ".svg":
        try:
            raw = path.read_bytes()
            encoded = base64.b64encode(raw).decode("ascii")
            result = {
                "ok": True,
                "data_uri": f"data:image/svg+xml;base64,{encoded}",
                "width": None,
                "height": None,
            }
            _store_cache(cache_key, result)
            return result
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    try:
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            orig_w, orig_h = img.size
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            buf = io.BytesIO()
            img.save(buf, format="WEBP", quality=82)
            encoded = base64.b64encode(buf.getvalue()).decode("ascii")

            result = {
                "ok": True,
                "data_uri": f"data:image/webp;base64,{encoded}",
                "width": orig_w,
                "height": orig_h,
            }
            _store_cache(cache_key, result)
            return result
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _store_cache(key: tuple[str, float, int], value: dict[str, Any]) -> None:
    if len(_PREVIEW_CACHE) >= _MAX_CACHE_ITEMS:
        oldest_key = next(iter(_PREVIEW_CACHE))
        _PREVIEW_CACHE.pop(oldest_key, None)
    _PREVIEW_CACHE[key] = value