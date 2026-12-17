from __future__ import annotations

import json
import os
import sys
import threading
from collections import Counter, OrderedDict
from pathlib import Path
from typing import Any

import webview

from ai_engine.context_search import run_context_search
from ai_engine.embedder import get_embedder
from core.actions import (
    create_folder,
    get_image_preview,
    get_rich_preview,
    import_files_into_dir,
    move_file,
    move_items,
    open_file,
    paste_items,
    rename_item,
    reveal_in_explorer,
    trash_file,
    trash_items,
    zip_items,
)
from core.anchors import (
    add_anchor,
    get_available_drives,
    load_anchors,
    normalize_dir_key,
    remove_anchor,
)
from core.dupe_radar import (
    build_stack_prune_plan,
    scan_disk_xray,
    scan_duplicates,
)
from core.scanner import (
    format_size,
    get_default_downloads_dir,
    scan_directory,
    scan_subdirectories,
)
from core.tidy_rules import (
    DEFAULT_RULES_DOC,
    apply_tidy_plan,
    get_rules_file_path,
    load_rules_doc,
    preview_tidy_plan,
    save_rules_doc,
    undo_last_tidy,
)
from core.version_stack import build_stacks

MAX_CACHED_DIRS = 12


def get_base_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def _dialog_types() -> tuple[Any, Any]:
    if hasattr(webview, "FileDialog"):
        return webview.FileDialog.FOLDER, webview.FileDialog.OPEN
    return webview.FOLDER_DIALOG, webview.OPEN_DIALOG


def _build_breadcrumbs(path: Path) -> list[dict[str, str]]:
    chain = list(reversed([path, *path.parents]))
    crumbs: list[dict[str, str]] = []
    for p in chain:
        label = p.name or p.drive or str(p)
        crumbs.append({"label": label, "path": str(p)})
    return crumbs


def _folder_to_search_item(folder: dict[str, Any]) -> dict[str, Any]:
    """Alt klasörleri Context Search + ONNX embedder sözleşmesine uyumlu hale getirir."""
    return {
        "name": folder["name"],
        "stem": folder["name"],
        "ext": "",
        "path": folder["path"],
        "size_bytes": 0,
        "size_human": "Klasör",
        "created_ts": folder["created_ts"],
        "created_str": folder["created_str"],
        "modified_ts": folder["modified_ts"],
        "modified_str": folder["modified_str"],
        "category": "Klasör",
        "is_image": False,
        "is_dir": True,
    }


class PegaStackAPI:
    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._target_dir: Path = get_default_downloads_dir()
        self._cache_lock = threading.Lock()
        self._dir_cache: OrderedDict[str, tuple[list[dict[str, Any]], list[dict[str, Any]]]] = OrderedDict()
        self._dir_signatures: dict[str, str] = {}

    def bind_window(self, window: webview.Window) -> None:
        self._window = window

    def _invalidate_cache(self) -> None:
        with self._cache_lock:
            self._dir_cache.clear()
            self._dir_signatures.clear()

    def _ensure_dir_cache(
        self,
        dir_path: Path,
        force: bool = False,
        trigger_embed: bool = True,
        check_signature: bool = False,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        key = normalize_dir_key(str(dir_path))
        current_sig: str | None = None

        if check_signature and not force:
            current_sig = self.get_dir_signature(str(dir_path))

        with self._cache_lock:
            if not force and key in self._dir_cache:
                cached_sig = self._dir_signatures.get(key)
                if not check_signature or (current_sig and cached_sig == current_sig):
                    self._dir_cache.move_to_end(key)
                    folders_c, files_c = self._dir_cache[key]
                    return list(folders_c), list(files_c)

        folders = scan_subdirectories(dir_path)
        files = scan_directory(dir_path)
        sig = current_sig if current_sig is not None else self.get_dir_signature(str(dir_path))

        with self._cache_lock:
            self._dir_cache[key] = (folders, files)
            self._dir_signatures[key] = sig
            self._dir_cache.move_to_end(key)
            while len(self._dir_cache) > MAX_CACHED_DIRS:
                old_k, _ = self._dir_cache.popitem(last=False)
                self._dir_signatures.pop(old_k, None)

        if trigger_embed:
            searchable = [_folder_to_search_item(d) for d in folders] + files
            if searchable:
                get_embedder().trigger_background_sync(searchable)
        return list(folders), list(files)

    def _resolve_target(self, target_dir: str | None) -> Path:
        if target_dir:
            p = Path(target_dir).expanduser()
            if p.exists() and p.is_dir():
                return p.resolve()
        if self._target_dir.exists() and self._target_dir.is_dir():
            return self._target_dir
        return get_default_downloads_dir()

    def get_dir_signature(self, target_dir: str | None = None) -> str:
        """Canlı klasör takibi için ultra hızlı değişiklik imzası."""
        root = self._resolve_target(target_dir)
        count = 0
        total_size = 0
        max_mtime = 0
        name_hash = 0
        try:
            with os.scandir(root) as it:
                for entry in it:
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    count += 1
                    total_size += st.st_size
                    mt = int(st.st_mtime * 100)
                    if mt > max_mtime:
                        max_mtime = mt
                    name_hash ^= hash((entry.name, mt, st.st_size))
        except OSError:
            return ""
        return f"{count}:{total_size}:{max_mtime}:{name_hash}"

    def get_state(
        self,
        sort_by: str = "modified",
        reverse: bool = True,
        category: str = "All",
        search_query: str = "",
        force_refresh: bool = False,
        target_dir: str | None = None,
    ) -> dict[str, Any]:
        active_dir = self._resolve_target(target_dir)
        self._target_dir = active_dir

        all_folders, all_files = self._ensure_dir_cache(active_dir, force=force_refresh)

        category_counts = dict(Counter(f["category"] for f in all_files))
        category_counts["All"] = len(all_files)

        query = (search_query or "").strip().lower()
        if query:
            filtered_files = [
                f
                for f in all_files
                if query in f["name"].lower()
                or query in f["ext"].lower()
                or query in f["category"].lower()
            ]
            filtered_folders = [d for d in all_folders if query in d["name"].lower()]
        else:
            filtered_files = all_files
            filtered_folders = all_folders

        visible_folders = list(filtered_folders) if category == "All" else []
        if sort_by == "modified":
            visible_folders.sort(key=lambda d: d["modified_ts"], reverse=reverse)
        elif sort_by == "created":
            visible_folders.sort(key=lambda d: d["created_ts"], reverse=reverse)
        else:
            visible_folders.sort(key=lambda d: d["name"].lower(), reverse=(reverse if sort_by == "name" else False))

        stacks = build_stacks(
            filtered_files,
            sort_by=sort_by,
            reverse=reverse,
            category_filter=category,
        )

        total_bytes = sum(f["size_bytes"] for f in all_files)
        stack_groups = sum(1 for s in stacks if s["is_stack"])
        parent_dir = str(active_dir.parent) if active_dir.parent != active_dir else None

        return {
            "target_dir": str(active_dir),
            "folder_name": active_dir.name or active_dir.drive or str(active_dir),
            "parent_dir": parent_dir,
            "breadcrumbs": _build_breadcrumbs(active_dir),
            "folders": visible_folders,
            "total_folders": len(all_folders),
            "total_files": len(all_files),
            "visible_rows": len(stacks) + len(visible_folders),
            "stack_groups": stack_groups,
            "total_size_human": format_size(total_bytes),
            "category_counts": category_counts,
            "stacks": stacks,
            "signature": self.get_dir_signature(str(active_dir)),
        }

    def get_anchors(self) -> dict[str, Any]:
        return {
            "anchors": load_anchors(),
            "drives": get_available_drives(),
        }

    def add_anchor_dialog(self) -> dict[str, Any]:
        if not self._window:
            return {"ok": False}
        folder_dialog, _ = _dialog_types()
        result = self._window.create_file_dialog(
            folder_dialog,
            directory=str(self._target_dir),
        )
        if not result:
            return {"ok": False, "cancelled": True}
        ok, anchors, err = add_anchor(result[0])
        return {"ok": ok, "anchors": anchors, "added_path": result[0], "error": err}

    def pin_folder(self, folder_path: str) -> dict[str, Any]:
        ok, anchors, err = add_anchor(folder_path)
        return {"ok": ok, "anchors": anchors, "error": err}

    def remove_anchor(self, folder_path: str) -> dict[str, Any]:
        removed, anchors = remove_anchor(folder_path)
        cleaned = get_embedder().remove_directory_vectors(folder_path) if removed else 0
        return {"ok": removed, "anchors": anchors, "cleaned_vectors": cleaned}

    def resolve_path(self, raw_path: str) -> dict[str, Any]:
        text = (raw_path or "").strip().strip('"')
        if not text:
            return {"ok": False, "error": "Klasör yolu boş."}
        p = Path(text).expanduser()
        if p.exists() and p.is_dir():
            return {"ok": True, "path": str(p.resolve())}
        return {"ok": False, "error": f"Klasör bulunamadı: {text}"}

    def get_ai_status(self) -> dict[str, Any]:
        return get_embedder().get_status()

    def context_search(
        self,
        query: str,
        llm_config: dict[str, Any] | None = None,
        scope: str = "current",
        target_dir: str | None = None,
    ) -> dict[str, Any]:
        if scope == "anchors":
            merged: list[dict[str, Any]] = []
            seen_paths: set[str] = set()
            for anchor in load_anchors():
                if not anchor.get("exists"):
                    continue
                # İmza kontrolüyle dışarıdan yeni inen dosyaları anında yakala
                folders, files = self._ensure_dir_cache(
                    Path(anchor["path"]),
                    force=False,
                    trigger_embed=False,
                    check_signature=True,
                )
                combined = [_folder_to_search_item(d) for d in folders] + files
                for item in combined:
                    k = os.path.normcase(item["path"])
                    if k not in seen_paths:
                        seen_paths.add(k)
                        merged.append(item)
            if merged:
                get_embedder().trigger_background_sync(merged)
            search_items = merged
        else:
            active_dir = self._resolve_target(target_dir)
            folders, files = self._ensure_dir_cache(
                active_dir,
                force=False,
                check_signature=True,
            )
            search_items = [_folder_to_search_item(d) for d in folders] + files

        result = run_context_search(query, search_items, llm_config=llm_config)
        for m in result.get("matches", []):
            p = Path(m["path"])
            m["parent_dir"] = str(p.parent)
            m["folder_name"] = p.parent.name or str(p.parent)
            if "is_dir" not in m:
                m["is_dir"] = p.is_dir()
        return result

    # =========================================================================
    # FAZ 2: DUPE RADARI, STACK PRUNE, DİSK RÖNTGENİ & AKILLI DÜZENLEYİCİ
    # =========================================================================
    def scan_duplicates(self, target_dir: str | None = None, max_hamming: int = 8) -> dict[str, Any]:
        active_dir = self._resolve_target(target_dir)
        _, files = self._ensure_dir_cache(active_dir, force=True, trigger_embed=False)
        safe_hamming = max(0, min(int(max_hamming), 16))
        res = scan_duplicates(files, max_hamming=safe_hamming)
        res["target_dir"] = str(active_dir)
        res["scanned_files"] = len(files)
        return res

    def get_stack_prune_plan(
        self,
        target_dir: str | None = None,
        stack_id: str | None = None,
    ) -> dict[str, Any]:
        active_dir = self._resolve_target(target_dir)
        _, files = self._ensure_dir_cache(active_dir, force=True, trigger_embed=False)
        plan = build_stack_prune_plan(files, stack_id=stack_id)
        plan["target_dir"] = str(active_dir)
        return plan

    def prune_stacks(
        self,
        target_dir: str | None = None,
        stack_id: str | None = None,
    ) -> dict[str, Any]:
        active_dir = self._resolve_target(target_dir)
        _, files = self._ensure_dir_cache(active_dir, force=True, trigger_embed=False)
        plan = build_stack_prune_plan(files, stack_id=stack_id)
        if not plan["trash_paths"]:
            return {"ok": False, "count": 0, "error": "Temizlenecek eski sürüm bulunamadı."}
        res = trash_items(plan["trash_paths"])
        if res.get("ok"):
            self._invalidate_cache()
        res["reclaimable_human"] = plan["reclaimable_human"]
        return res

    def scan_disk_xray(self, target_dir: str | None = None, limit: int = 40) -> dict[str, Any]:
        active_dir = self._resolve_target(target_dir)
        folders, files = self._ensure_dir_cache(active_dir, force=True, trigger_embed=False)
        return scan_disk_xray(active_dir, folders, files, limit=max(10, min(int(limit), 100)))

    def get_tidy_rules(self) -> dict[str, Any]:
        return {
            "ok": True,
            "doc": load_rules_doc(),
            "path": str(get_rules_file_path()),
        }

    def save_tidy_rules(self, rules_doc: dict[str, Any]) -> dict[str, Any]:
        ok, err = save_rules_doc(rules_doc)
        return {"ok": ok, "error": err, "doc": load_rules_doc() if ok else None}

    def reset_tidy_rules(self) -> dict[str, Any]:
        fresh = json.loads(json.dumps(DEFAULT_RULES_DOC))
        save_rules_doc(fresh)
        return {"ok": True, "doc": fresh, "path": str(get_rules_file_path())}

    def preview_tidy(
        self,
        target_dir: str | None = None,
        rules_doc: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        active_dir = self._resolve_target(target_dir)
        _, files = self._ensure_dir_cache(active_dir, force=True, trigger_embed=False)
        plan = preview_tidy_plan(active_dir, files, rules_doc=rules_doc)
        plan["target_dir"] = str(active_dir)
        return plan

    def apply_tidy(self, moves: list[dict[str, Any]]) -> dict[str, Any]:
        res = apply_tidy_plan(list(moves))
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def undo_tidy(self) -> dict[str, Any]:
        res = undo_last_tidy()
        if res.get("ok"):
            self._invalidate_cache()
        return res

    # =========================================================================
    # STANDART DOSYA İŞLEMLERİ
    # =========================================================================
    def choose_folder(self, current_dir: str | None = None) -> dict[str, Any]:
        if not self._window:
            return {"ok": False}
        folder_dialog, _ = _dialog_types()
        start_dir = str(self._resolve_target(current_dir))
        result = self._window.create_file_dialog(
            folder_dialog,
            directory=start_dir,
        )
        if result and len(result) > 0:
            self._target_dir = Path(result[0])
            self._invalidate_cache()
            return {"ok": True, "target_dir": str(self._target_dir)}
        return {"ok": False}

    def import_files(self, target_dir: str | None = None) -> dict[str, Any]:
        if not self._window:
            return {"ok": False, "count": 0}
        _, open_dialog = _dialog_types()
        result = self._window.create_file_dialog(
            open_dialog,
            allow_multiple=True,
        )
        if not result:
            return {"ok": False, "count": 0}
        dest = self._resolve_target(target_dir)
        res = import_files_into_dir(list(result), str(dest))
        if res.get("count", 0) > 0:
            self._invalidate_cache()
        return res

    def create_folder(self, parent_dir: str, folder_name: str) -> dict[str, Any]:
        dest = self._resolve_target(parent_dir)
        res = create_folder(str(dest), folder_name)
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def rename_item(self, item_path: str, new_name: str) -> dict[str, Any]:
        res = rename_item(item_path, new_name)
        if res.get("ok") and not res.get("unchanged"):
            self._invalidate_cache()
        return res

    def paste_items(self, source_paths: list[str], dest_dir: str, mode: str = "copy") -> dict[str, Any]:
        dest = self._resolve_target(dest_dir)
        res = paste_items(list(source_paths), str(dest), mode=mode)
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def move_file_dialog(self, file_path: str, current_dir: str | None = None) -> dict[str, Any]:
        return self.move_items_dialog([file_path], current_dir)

    def move_items_dialog(self, item_paths: list[str], current_dir: str | None = None) -> dict[str, Any]:
        if not self._window or not item_paths:
            return {"ok": False}
        folder_dialog, _ = _dialog_types()
        start_dir = str(self._resolve_target(current_dir))
        result = self._window.create_file_dialog(
            folder_dialog,
            directory=start_dir,
        )
        if not result:
            return {"ok": False, "cancelled": True}
        res = move_items(list(item_paths), result[0])
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def move_items_to_dir(self, item_paths: list[str], dest_dir: str) -> dict[str, Any]:
        res = move_items(list(item_paths), dest_dir)
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def zip_items(self, item_paths: list[str], dest_dir: str, archive_name: str) -> dict[str, Any]:
        dest = self._resolve_target(dest_dir)
        res = zip_items(list(item_paths), str(dest), archive_name=archive_name)
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def open_file(self, file_path: str) -> dict[str, Any]:
        return open_file(file_path)

    def reveal_file(self, file_path: str) -> dict[str, Any]:
        return reveal_in_explorer(file_path)

    def delete_file(self, file_path: str) -> dict[str, Any]:
        res = trash_file(file_path)
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def delete_items(self, item_paths: list[str]) -> dict[str, Any]:
        res = trash_items(list(item_paths))
        if res.get("ok"):
            self._invalidate_cache()
        return res

    def get_thumbnail(self, file_path: str, max_dim: int = 480) -> dict[str, Any]:
        safe_dim = max(64, min(int(max_dim), 640))
        return get_image_preview(file_path, max_dim=safe_dim)

    def get_full_preview(self, file_path: str) -> dict[str, Any]:
        return get_image_preview(file_path, max_dim=1400)

    def get_rich_preview(self, file_path: str) -> dict[str, Any]:
        return get_rich_preview(file_path)


def main() -> None:
    base_dir = get_base_path()
    index_html = base_dir / "ui" / "index.html"

    api = PegaStackAPI()
    window = webview.create_window(
        title="PegaStack",
        url=index_html.as_uri(),
        js_api=api,
        width=1320,
        height=840,
        min_size=(960, 620),
        background_color="#0d1115",
    )
    api.bind_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()