from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any

import webview

from ai_engine.context_search import run_context_search
from ai_engine.embedder import get_embedder
from core.actions import (
    get_image_preview,
    import_files_into_dir,
    move_file,
    open_file,
    reveal_in_explorer,
    trash_file,
)
from core.scanner import format_size, get_default_downloads_dir, scan_directory
from core.version_stack import build_stacks


def get_base_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def _dialog_types() -> tuple[Any, Any]:
    if hasattr(webview, "FileDialog"):
        return webview.FileDialog.FOLDER, webview.FileDialog.OPEN
    return webview.FOLDER_DIALOG, webview.OPEN_DIALOG


class PegaStackAPI:
    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._target_dir: Path = get_default_downloads_dir()
        self._cached_files: list[dict[str, Any]] = []

    def bind_window(self, window: webview.Window) -> None:
        self._window = window

    def _ensure_cache(self, force: bool = False) -> list[dict[str, Any]]:
        if force or not self._cached_files:
            self._cached_files = scan_directory(self._target_dir)
        return self._cached_files

    def get_state(
        self,
        sort_by: str = "modified",
        reverse: bool = True,
        category: str = "All",
        search_query: str = "",
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        all_files = self._ensure_cache(force=force_refresh)

        category_counts = dict(Counter(f["category"] for f in all_files))
        category_counts["All"] = len(all_files)

        query = (search_query or "").strip().lower()
        if query:
            filtered = [
                f
                for f in all_files
                if query in f["name"].lower()
                or query in f["ext"].lower()
                or query in f["category"].lower()
            ]
        else:
            filtered = all_files

        stacks = build_stacks(
            filtered,
            sort_by=sort_by,
            reverse=reverse,
            category_filter=category,
        )

        total_bytes = sum(f["size_bytes"] for f in all_files)
        stack_groups = sum(1 for s in stacks if s["is_stack"])

        return {
            "target_dir": str(self._target_dir),
            "total_files": len(all_files),
            "visible_rows": len(stacks),
            "stack_groups": stack_groups,
            "total_size_human": format_size(total_bytes),
            "category_counts": category_counts,
            "stacks": stacks,
        }

    def get_ai_status(self) -> dict[str, Any]:
        return get_embedder().get_status()

    def context_search(self, query: str, llm_config: dict[str, Any] | None = None) -> dict[str, Any]:
        all_files = self._ensure_cache(force=False)
        return run_context_search(query, all_files, llm_config=llm_config)

    def choose_folder(self) -> dict[str, Any]:
        if not self._window:
            return {"ok": False}
        folder_dialog, _ = _dialog_types()
        result = self._window.create_file_dialog(
            folder_dialog,
            directory=str(self._target_dir),
        )
        if result and len(result) > 0:
            self._target_dir = Path(result[0])
            self._cached_files = []
            return {"ok": True, "target_dir": str(self._target_dir)}
        return {"ok": False}

    def import_files(self) -> dict[str, Any]:
        if not self._window:
            return {"ok": False, "count": 0}
        _, open_dialog = _dialog_types()
        result = self._window.create_file_dialog(
            open_dialog,
            allow_multiple=True,
        )
        if not result:
            return {"ok": False, "count": 0}
        res = import_files_into_dir(list(result), str(self._target_dir))
        if res.get("count", 0) > 0:
            self._cached_files = []
        return res

    def move_file_dialog(self, file_path: str) -> dict[str, Any]:
        if not self._window:
            return {"ok": False}
        folder_dialog, _ = _dialog_types()
        result = self._window.create_file_dialog(
            folder_dialog,
            directory=str(self._target_dir),
        )
        if not result:
            return {"ok": False, "cancelled": True}
        res = move_file(file_path, result[0])
        if res.get("ok"):
            self._cached_files = []
        return res

    def open_file(self, file_path: str) -> dict[str, Any]:
        return open_file(file_path)

    def reveal_file(self, file_path: str) -> dict[str, Any]:
        return reveal_in_explorer(file_path)

    def delete_file(self, file_path: str) -> dict[str, Any]:
        res = trash_file(file_path)
        if res.get("ok"):
            self._cached_files = []
        return res

    def get_thumbnail(self, file_path: str, max_dim: int = 480) -> dict[str, Any]:
        safe_dim = max(64, min(int(max_dim), 640))
        return get_image_preview(file_path, max_dim=safe_dim)

    def get_full_preview(self, file_path: str) -> dict[str, Any]:
        return get_image_preview(file_path, max_dim=1400)


def main() -> None:
    base_dir = get_base_path()
    index_html = base_dir / "ui" / "index.html"

    api = PegaStackAPI()
    window = webview.create_window(
        title="PegaStack",
        url=index_html.as_uri(),
        js_api=api,
        width=1280,
        height=820,
        min_size=(960, 620),
        background_color="#0d1115",
    )
    api.bind_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()