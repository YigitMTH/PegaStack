from __future__ import annotations

import logging
import os
import re
import sqlite3
import threading
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import numpy as np

# Windows symlink uyarısını kapat
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

try:
    from fastembed import TextEmbedding
except ImportError:
    TextEmbedding = None  # type: ignore[assignment]

try:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    logging.getLogger("pypdf._reader").setLevel(logging.ERROR)
except ImportError:
    PdfReader = None  # type: ignore[assignment]

TEXT_READABLE_EXTS = {
    ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".json", ".yaml", ".yml", ".xml", ".csv", ".ini", ".cfg", ".toml",
    ".c", ".cpp", ".h", ".hpp", ".java", ".cs", ".rs", ".go", ".sql",
    ".sh", ".bat", ".ps1", ".log",
}

MAX_TEXT_FILE_BYTES = 4 * 1024 * 1024
MAX_READ_BYTES = 128 * 1024
MAX_FULL_TEXT_CHARS = 96_000
MAX_EMBED_TEXT_CHARS = 560
MAX_PDF_PAGES = 5
EMBED_BATCH_SIZE = 16

PREFERRED_MODELS = (
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "intfloat/multilingual-e5-small",
    "BAAI/bge-small-en-v1.5",
)


def _get_cache_root() -> Path:
    cache_dir = Path.home() / ".pegastack_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _get_cache_db_path() -> Path:
    return _get_cache_root() / "embeddings.sqlite3"


def _get_models_cache_dir() -> Path:
    models_dir = _get_cache_root() / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    return models_dir


def _extract_docx_text(path_str: str) -> str:
    try:
        with zipfile.ZipFile(path_str) as zf:
            if "word/document.xml" not in zf.namelist():
                return ""
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        parts = [elem.text for elem in root.iter() if elem.tag.endswith("}t") and elem.text]
        return " ".join(parts)[:MAX_FULL_TEXT_CHARS].strip()
    except Exception:
        return ""


def _extract_pptx_text(path_str: str) -> str:
    try:
        chunks: list[str] = []
        with zipfile.ZipFile(path_str) as zf:
            slide_names = sorted(
                n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            )
            for name in slide_names[:15]:
                root = ET.fromstring(zf.read(name))
                parts = [elem.text for elem in root.iter() if elem.tag.endswith("}t") and elem.text]
                if parts:
                    chunks.append(" ".join(parts))
                if sum(len(c) for c in chunks) >= MAX_FULL_TEXT_CHARS:
                    break
        return "\n".join(chunks)[:MAX_FULL_TEXT_CHARS].strip()
    except Exception:
        return ""


def extract_document_text(file_info: dict[str, Any]) -> str:
    """Metin, kod, PDF, DOCX ve PPTX dosyalarından aranabilir metin çıkarır."""
    ext = file_info.get("ext", "").lower()
    size_bytes = file_info.get("size_bytes", 0)
    path_str = file_info["path"]

    if ext in TEXT_READABLE_EXTS and size_bytes <= MAX_TEXT_FILE_BYTES:
        try:
            with open(path_str, "rb") as fh:
                raw = fh.read(MAX_READ_BYTES)
            return raw.decode("utf-8", errors="ignore")[:MAX_FULL_TEXT_CHARS].strip()
        except OSError:
            return ""

    if ext == ".docx" and size_bytes <= 20 * 1024 * 1024:
        return _extract_docx_text(path_str)

    if ext == ".pptx" and size_bytes <= 30 * 1024 * 1024:
        return _extract_pptx_text(path_str)

    if ext == ".pdf" and PdfReader is not None and size_bytes <= 20 * 1024 * 1024:
        try:
            reader = PdfReader(path_str, strict=False)
            chunks: list[str] = []
            for page in reader.pages[:MAX_PDF_PAGES]:
                text = (page.extract_text() or "").strip()
                if text:
                    chunks.append(text)
                if sum(len(c) for c in chunks) >= MAX_FULL_TEXT_CHARS:
                    break
            return "\n".join(chunks)[:MAX_FULL_TEXT_CHARS].strip()
        except Exception:
            return ""

    return ""


def _build_smart_embed_text(file_info: dict[str, Any], full_text: str) -> str:
    """
    ONNX modelinin 128-token penceresini boşa harcamamak için
    şablon/protokol satırlarını atlayıp dosya adı + başlıklar + anlamlı özeti birleştirir.
    """
    clean_stem = re.sub(r"[_\-\[\]()]+", " ", file_info["stem"]).strip()
    header = f"{file_info['name']} | {clean_stem} | {file_info['category']} {file_info['ext']}"

    if not full_text:
        return header[:MAX_EMBED_TEXT_CHARS]

    headings: list[str] = []
    body_lines: list[str] = []
    in_code_fence = False

    for raw_line in full_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue
        if line.startswith(">") or "ContextStitch AI Sync Protocol" in line:
            continue
        if line.startswith("#"):
            clean_h = line.lstrip("# ").strip()
            if clean_h and len(headings) < 8:
                headings.append(clean_h)
            continue
        if len(line) >= 6 and len(body_lines) < 10:
            body_lines.append(line)
        if len(headings) >= 8 and len(body_lines) >= 10:
            break

    pieces = [header]
    if headings:
        pieces.append(" | ".join(headings))
    if body_lines:
        pieces.append(" ".join(body_lines))

    summary = re.sub(r"\s+", " ", " — ".join(pieces)).strip()
    return summary[:MAX_EMBED_TEXT_CHARS]


class LocalOnnxEmbedder:
    def __init__(self) -> None:
        self._db_lock = threading.Lock()
        self._model_lock = threading.Lock()
        self._sync_lock = threading.Lock()

        self._model: Any = None
        self._model_name: str | None = None
        self._state: str = "idle"
        self._progress: int = 0
        self._total: int = 0
        self._init_error: str | None = None
        self._sync_generation: int = 0

        self._db_path = _get_cache_db_path()
        self._models_dir = _get_models_cache_dir()
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._init_db()

    def _init_db(self) -> None:
        with self._db_lock:
            cols = {
                row[1]
                for row in self._conn.execute("PRAGMA table_info(file_vectors)").fetchall()
            }
            if cols and "full_text" not in cols:
                self._conn.execute("DROP TABLE IF EXISTS file_vectors")

            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS file_vectors (
                    path TEXT PRIMARY KEY,
                    mtime REAL NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    full_text TEXT NOT NULL,
                    vector BLOB NOT NULL
                )
                """
            )
            self._conn.commit()

    def _pick_model_name(self) -> str:
        assert TextEmbedding is not None
        try:
            supported = {m["model"] for m in TextEmbedding.list_supported_models()}
            for candidate in PREFERRED_MODELS:
                if candidate in supported:
                    return candidate
        except Exception:
            pass
        return PREFERRED_MODELS[0]

    def _ensure_model(self) -> bool:
        if TextEmbedding is None:
            self._state = "unavailable"
            self._init_error = "fastembed kurulu değil (pip install -r requirements.txt)"
            return False

        if self._model is not None:
            return True

        with self._model_lock:
            if self._model is not None:
                return True
            self._state = "loading"
            try:
                chosen = self._pick_model_name()
                self._model = TextEmbedding(
                    model_name=chosen,
                    cache_dir=str(self._models_dir),
                )
                self._model_name = chosen
                self._init_error = None
                return True
            except Exception as exc:
                self._state = "error"
                self._init_error = str(exc)
                return False

    def _format_for_model(self, text: str, is_query: bool) -> str:
        if self._model_name and "e5" in self._model_name.lower():
            prefix = "query: " if is_query else "passage: "
            return prefix + text
        return text

    def get_status(self) -> dict[str, Any]:
        with self._db_lock:
            row = self._conn.execute("SELECT COUNT(*) FROM file_vectors").fetchone()
            indexed_count = int(row[0]) if row else 0
        return {
            "fastembed_installed": TextEmbedding is not None,
            "model_loaded": self._model is not None,
            "model_name": self._model_name or PREFERRED_MODELS[0],
            "indexed_count": indexed_count,
            "state": self._state,
            "progress": self._progress,
            "total": self._total,
            "error": self._init_error,
        }

    def trigger_background_sync(self, files: list[dict[str, Any]]) -> None:
        if TextEmbedding is None or not files:
            return

        snapshot = list(files)
        with self._sync_lock:
            self._sync_generation += 1
            gen = self._sync_generation

        thread = threading.Thread(
            target=self._background_sync_worker,
            args=(snapshot, gen),
            daemon=True,
        )
        thread.start()

    def _background_sync_worker(self, files: list[dict[str, Any]], gen: int) -> None:
        if not self._ensure_model():
            return

        assert self._model is not None and self._model_name is not None
        model_name = self._model_name

        with self._db_lock:
            rows = self._conn.execute(
                "SELECT path, mtime, size_bytes, model FROM file_vectors"
            ).fetchall()

        cached_meta = {path: (mtime, size_bytes, row_model) for path, mtime, size_bytes, row_model in rows}
        pending: list[dict[str, Any]] = []
        for f in files:
            hit = cached_meta.get(f["path"])
            if (
                hit is not None
                and abs(hit[0] - f["modified_ts"]) < 1e-3
                and hit[1] == f["size_bytes"]
                and hit[2] == model_name
            ):
                continue
            pending.append(f)

        if not pending:
            if gen == self._sync_generation:
                self._state = "ready"
                self._progress = len(files)
                self._total = len(files)
            return

        self._state = "indexing"
        self._total = len(pending)
        self._progress = 0

        for start in range(0, len(pending), EMBED_BATCH_SIZE):
            if gen != self._sync_generation:
                return

            batch = pending[start : start + EMBED_BATCH_SIZE]
            full_texts: list[str] = []
            embed_inputs: list[str] = []

            for f in batch:
                ft = extract_document_text(f)
                full_texts.append(ft)
                summary = _build_smart_embed_text(f, ft)
                embed_inputs.append(self._format_for_model(summary, is_query=False))

            with self._model_lock:
                vectors = list(self._model.embed(embed_inputs, batch_size=EMBED_BATCH_SIZE))

            upsert_rows = []
            for f, ft, raw_vec in zip(batch, full_texts, vectors):
                vec = np.asarray(raw_vec, dtype=np.float32)
                norm = float(np.linalg.norm(vec))
                if norm > 0:
                    vec = vec / norm
                upsert_rows.append(
                    (f["path"], f["modified_ts"], f["size_bytes"], model_name, ft, vec.tobytes())
                )

            with self._db_lock:
                self._conn.executemany(
                    """
                    INSERT OR REPLACE INTO file_vectors
                    (path, mtime, size_bytes, model, full_text, vector)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    upsert_rows,
                )
                self._conn.commit()

            self._progress = min(len(pending), start + len(batch))

        if gen == self._sync_generation:
            self._state = "ready"

    def search_cached_hybrid(
        self,
        query: str,
        files: list[dict[str, Any]],
    ) -> tuple[dict[str, str], dict[str, float] | None, dict[str, Any]]:
        if self._state == "idle" and TextEmbedding is not None:
            self.trigger_background_sync(files)

        file_by_path = {f["path"]: f for f in files}
        text_map: dict[str, str] = {}
        vec_map: dict[str, np.ndarray] = {}

        with self._db_lock:
            rows = self._conn.execute(
                "SELECT path, mtime, size_bytes, model, full_text, vector FROM file_vectors"
            ).fetchall()

        current_model = self._model_name
        for path, mtime, size_bytes, row_model, full_text, blob in rows:
            f = file_by_path.get(path)
            if f is None:
                continue
            if abs(mtime - f["modified_ts"]) < 1e-3 and size_bytes == f["size_bytes"]:
                text_map[path] = full_text
                if current_model is None or row_model == current_model:
                    vec_map[path] = np.frombuffer(blob, dtype=np.float32)

        for f in files:
            path = f["path"]
            if path in text_map:
                continue
            if f.get("ext", "").lower() in TEXT_READABLE_EXTS:
                text_map[path] = extract_document_text(f)
            else:
                text_map[path] = ""

        onnx_scores: dict[str, float] | None = None
        if self._model is not None and vec_map:
            q_formatted = self._format_for_model(query, is_query=True)
            with self._model_lock:
                q_vec = np.asarray(next(iter(self._model.embed([q_formatted]))), dtype=np.float32)
            q_norm = float(np.linalg.norm(q_vec))
            if q_norm > 0:
                q_vec = q_vec / q_norm

            onnx_scores = {}
            for path, vec in vec_map.items():
                if vec.shape == q_vec.shape:
                    onnx_scores[path] = float(np.dot(vec, q_vec))

        return text_map, onnx_scores, self.get_status()


_EMBEDDER_INSTANCE: LocalOnnxEmbedder | None = None


def get_embedder() -> LocalOnnxEmbedder:
    global _EMBEDDER_INSTANCE
    if _EMBEDDER_INSTANCE is None:
        _EMBEDDER_INSTANCE = LocalOnnxEmbedder()
    return _EMBEDDER_INSTANCE