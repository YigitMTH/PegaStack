from __future__ import annotations

import base64
import io
import os
import shutil
import subprocess
import sys
import threading
import zipfile
from collections import OrderedDict
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps
from send2trash import send2trash

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None  # type: ignore[assignment]

_PREVIEW_CACHE: OrderedDict[tuple[str, float, int], dict[str, Any]] = OrderedDict()
_PREVIEW_CACHE_LOCK = threading.Lock()
_MAX_CACHE_ITEMS = 400
_INVALID_NAME_CHARS = set('\\/:*?"<>|')

_TEXT_PREVIEW_EXTS = {
    ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".json", ".yaml", ".yml", ".xml", ".csv", ".ini", ".cfg", ".toml",
    ".c", ".cpp", ".h", ".hpp", ".java", ".cs", ".rs", ".go", ".sql",
    ".sh", ".bat", ".ps1", ".log", ".gitignore", ".env",
}
_AUDIO_PREVIEW_EXTS = {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac", ".opus"}
_VIDEO_PREVIEW_EXTS = {".mp4", ".webm", ".mov", ".m4v", ".ogv"}


def _unique_destination(dest_dir: Path, filename: str) -> Path:
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate

    p = Path(filename)
    stem, suffix = p.stem, p.suffix
    counter = 1
    while True:
        candidate = dest_dir / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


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
    except OSError as exc:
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
    except OSError as exc:
        return {"ok": False, "error": str(exc)}


def trash_file(file_path: str) -> dict[str, Any]:
    path = Path(file_path)
    if not path.exists():
        return {"ok": False, "error": "Öğe bulunamadı."}
    try:
        send2trash(str(path))
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def trash_items(item_paths: list[str]) -> dict[str, Any]:
    deleted = 0
    errors: list[str] = []
    for raw in item_paths:
        res = trash_file(raw)
        if res.get("ok"):
            deleted += 1
        elif res.get("error"):
            errors.append(f"{Path(raw).name}: {res['error']}")
    return {"ok": deleted > 0, "count": deleted, "errors": errors}


def move_file(file_path: str, dest_dir: str) -> dict[str, Any]:
    src = Path(file_path)
    dst_folder = Path(dest_dir)
    if not src.exists():
        return {"ok": False, "error": "Kaynak öğe bulunamadı."}
    if not dst_folder.exists() or not dst_folder.is_dir():
        return {"ok": False, "error": "Hedef klasör geçersiz."}

    try:
        if src.parent.resolve() == dst_folder.resolve():
            return {"ok": False, "skipped": True, "error": "Öğe zaten bu klasörde."}
        if src.is_dir() and _is_subpath(dst_folder, src):
            return {"ok": False, "error": "Bir klasör kendi içine taşınamaz."}
    except OSError:
        pass

    target = _unique_destination(dst_folder, src.name)
    try:
        shutil.move(str(src), str(target))
        return {"ok": True, "new_path": str(target)}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}


def move_items(item_paths: list[str], dest_dir: str) -> dict[str, Any]:
    moved = 0
    skipped = 0
    errors: list[str] = []
    for raw in item_paths:
        res = move_file(raw, dest_dir)
        if res.get("ok"):
            moved += 1
        elif res.get("skipped"):
            skipped += 1
        elif res.get("error"):
            errors.append(f"{Path(raw).name}: {res['error']}")
    return {"ok": moved > 0, "count": moved, "skipped": skipped, "errors": errors}


def rename_item(item_path: str, new_name: str) -> dict[str, Any]:
    src = Path(item_path)
    if not src.exists():
        return {"ok": False, "error": "Öğe bulunamadı."}

    clean_name = (new_name or "").strip()
    if not clean_name or clean_name in (".", ".."):
        return {"ok": False, "error": "Geçerli bir ad girin."}
    if any(ch in _INVALID_NAME_CHARS for ch in clean_name):
        return {"ok": False, "error": 'Ad şu karakterleri içeremez: \\ / : * ? " < > |'}

    if clean_name == src.name:
        return {"ok": True, "new_path": str(src), "unchanged": True}

    target = src.parent / clean_name
    same_case_insensitive = src.name.lower() == clean_name.lower()

    if target.exists() and not same_case_insensitive:
        return {"ok": False, "error": "Bu isimde bir dosya veya klasör zaten var."}

    try:
        if same_case_insensitive and sys.platform == "win32":
            temp_path = _unique_destination(src.parent, f".__pegastack_tmp_{src.name}")
            src.rename(temp_path)
            try:
                temp_path.rename(target)
            except OSError as exc:
                # İkinci adım başarısız olursa geçici adı geri al
                try:
                    if temp_path.exists() and not src.exists():
                        temp_path.rename(src)
                except OSError:
                    pass
                return {"ok": False, "error": str(exc)}
        else:
            src.rename(target)
        return {"ok": True, "new_path": str(target)}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}


def create_folder(parent_dir: str, folder_name: str) -> dict[str, Any]:
    root = Path(parent_dir)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": "Hedef klasör bulunamadı."}

    clean_name = (folder_name or "").strip()
    if not clean_name or clean_name in (".", ".."):
        return {"ok": False, "error": "Geçerli bir klasör adı girin."}
    if any(ch in _INVALID_NAME_CHARS for ch in clean_name):
        return {"ok": False, "error": 'Klasör adı şu karakterleri içeremez: \\ / : * ? " < > |'}

    target = root / clean_name
    if target.exists():
        return {"ok": False, "error": "Bu isimde bir öğe zaten var."}

    try:
        target.mkdir(parents=False, exist_ok=False)
        return {"ok": True, "path": str(target)}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}


def paste_items(source_paths: list[str], dest_dir: str, mode: str = "copy") -> dict[str, Any]:
    dst_folder = Path(dest_dir)
    if not dst_folder.exists() or not dst_folder.is_dir():
        return {"ok": False, "count": 0, "error": "Hedef klasör geçersiz."}

    processed = 0
    errors: list[str] = []

    for raw in source_paths:
        src = Path(raw)
        if not src.exists():
            errors.append(f"{src.name}: bulunamadı")
            continue

        try:
            if src.is_dir() and _is_subpath(dst_folder, src):
                errors.append(f"{src.name}: klasör kendi içine kopyalanamaz/taşınamaz")
                continue

            if mode == "cut":
                if src.parent.resolve() == dst_folder.resolve():
                    continue
                target = _unique_destination(dst_folder, src.name)
                shutil.move(str(src), str(target))
            else:
                target = _unique_destination(dst_folder, src.name)
                if src.is_dir():
                    shutil.copytree(str(src), str(target))
                else:
                    shutil.copy2(str(src), str(target))
            processed += 1
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")

    return {"ok": processed > 0, "count": processed, "errors": errors}


def zip_items(item_paths: list[str], dest_dir: str, archive_name: str = "arsiv.zip") -> dict[str, Any]:
    dst_folder = Path(dest_dir)
    if not dst_folder.exists() or not dst_folder.is_dir():
        return {"ok": False, "error": "Hedef klasör geçersiz."}
    if not item_paths:
        return {"ok": False, "error": "Sıkıştırılacak öğe seçilmedi."}

    clean_name = (archive_name or "arsiv").strip()
    if any(ch in _INVALID_NAME_CHARS for ch in clean_name):
        return {"ok": False, "error": "Arşiv adında geçersiz karakter var."}
    if not clean_name.lower().endswith(".zip"):
        clean_name += ".zip"

    archive_path = _unique_destination(dst_folder, clean_name)
    added = 0
    try:
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for raw in item_paths:
                src = Path(raw)
                if not src.exists():
                    continue
                if src.is_file():
                    zf.write(src, arcname=src.name)
                    added += 1
                elif src.is_dir():
                    base_parent = src.parent
                    for sub in src.rglob("*"):
                        if sub.is_file():
                            zf.write(sub, arcname=str(sub.relative_to(base_parent)))
                            added += 1
        if added == 0:
            archive_path.unlink(missing_ok=True)
            return {"ok": False, "error": "Seçili öğelerde arşivlenecek dosya bulunamadı."}
        return {"ok": True, "path": str(archive_path), "name": archive_path.name, "count": added}
    except OSError as exc:
        archive_path.unlink(missing_ok=True)
        return {"ok": False, "error": str(exc)}


def import_files_into_dir(file_paths: list[str], target_dir: str) -> dict[str, Any]:
    dst_folder = Path(target_dir)
    if not dst_folder.exists() or not dst_folder.is_dir():
        return {"ok": False, "count": 0, "error": "Hedef klasör geçersiz."}

    imported = 0
    errors: list[str] = []
    for raw in file_paths:
        src = Path(raw)
        if not src.exists() or not src.is_file():
            continue
        target = _unique_destination(dst_folder, src.name)
        try:
            shutil.copy2(str(src), str(target))
            imported += 1
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")

    return {"ok": imported > 0, "count": imported, "errors": errors}


def get_image_preview(file_path: str, max_dim: int = 120) -> dict[str, Any]:
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return {"ok": False, "error": "Görsel bulunamadı."}

    try:
        mtime = path.stat().st_mtime
    except OSError as exc:
        return {"ok": False, "error": str(exc)}

    cache_key = (str(path), mtime, max_dim)
    with _PREVIEW_CACHE_LOCK:
        cached = _PREVIEW_CACHE.get(cache_key)
        if cached is not None:
            _PREVIEW_CACHE.move_to_end(cache_key)
            return cached

    ext = path.suffix.lower()
    if ext == ".svg":
        try:
            raw = path.read_bytes()
            if len(raw) > 512 * 1024:
                return {"ok": False, "error": "SVG dosyası önizleme için çok büyük."}
            b64 = base64.b64encode(raw).decode("ascii")
            result = {
                "ok": True,
                "data_uri": f"data:image/svg+xml;base64,{b64}",
                "width": None,
                "height": None,
            }
            _store_cache(cache_key, result)
            return result
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    try:
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            orig_w, orig_h = img.size
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if "A" in img.mode else "RGB")
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            buf = io.BytesIO()
            img.save(buf, format="WEBP", quality=82, method=4)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        result = {
            "ok": True,
            "data_uri": f"data:image/webp;base64,{b64}",
            "width": orig_w,
            "height": orig_h,
        }
        _store_cache(cache_key, result)
        return result
    except Exception as exc:
        return {"ok": False, "error": f"Önizlenemedi: {exc}"}


def get_rich_preview(file_path: str) -> dict[str, Any]:
    """Sağ Ayrıntılar paneli için metin/kod, ses, video ve PDF zengin önizlemesi üretir."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return {"ok": False, "kind": "none"}

    ext = path.suffix.lower()

    if ext in _TEXT_PREVIEW_EXTS or path.name.lower() in {"dockerfile", "makefile", "license", "readme"}:
        try:
            with open(path, "rb") as fh:
                raw = fh.read(16 * 1024)
            text = raw.decode("utf-8", errors="replace")
            lines = text.splitlines()
            truncated = len(lines) > 45 or len(text) > 3200
            snippet = "\n".join(lines[:45])[:3200]
            return {
                "ok": True,
                "kind": "text",
                "text": snippet,
                "truncated": truncated,
                "line_count": len(lines),
            }
        except OSError as exc:
            return {"ok": False, "kind": "none", "error": str(exc)}

    if ext in _AUDIO_PREVIEW_EXTS:
        return {"ok": True, "kind": "audio", "uri": path.resolve().as_uri()}

    if ext in _VIDEO_PREVIEW_EXTS:
        return {"ok": True, "kind": "video", "uri": path.resolve().as_uri()}

    if ext == ".pdf" and PdfReader is not None:
        try:
            reader = PdfReader(str(path), strict=False)
            pages = len(reader.pages)
            first_text = ""
            if pages > 0:
                first_text = (reader.pages[0].extract_text() or "").strip()[:1400]
            return {
                "ok": True,
                "kind": "pdf",
                "pages": pages,
                "text": first_text,
            }
        except Exception:
            return {"ok": True, "kind": "pdf", "pages": None, "text": ""}

    return {"ok": True, "kind": "none"}


def _store_cache(key: tuple[str, float, int], value: dict[str, Any]) -> None:
    with _PREVIEW_CACHE_LOCK:
        _PREVIEW_CACHE[key] = value
        _PREVIEW_CACHE.move_to_end(key)
        while len(_PREVIEW_CACHE) > _MAX_CACHE_ITEMS:
            _PREVIEW_CACHE.popitem(last=False)