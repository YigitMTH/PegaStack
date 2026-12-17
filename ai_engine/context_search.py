from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from core.scanner import format_size
from core.version_stack import build_stacks

TEXT_READABLE_EXTS = {
    ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".json", ".yaml", ".yml", ".xml", ".csv", ".ini", ".cfg", ".toml",
    ".c", ".cpp", ".h", ".hpp", ".java", ".cs", ".rs", ".go", ".sql",
    ".sh", ".bat", ".ps1", ".log", ".env",
}

MAX_CONTENT_FILE_BYTES = 2 * 1024 * 1024  # 2 MB üstü metin dosyalarını okuma
MAX_READ_BYTES = 32 * 1024                # İlk 32 KB önizleme/arama için yeterli

# (path, mtime) -> içerik metni önbelleği
_TEXT_CACHE: dict[tuple[str, float], str] = {}
_MAX_TEXT_CACHE = 300

CATEGORY_KEYWORDS: dict[str, set[str]] = {
    "Images": {"foto", "fotograf", "resim", "gorsel", "image", "img", "png", "jpg", "jpeg", "webp", "svg", "ekran", "ss"},
    "Archives": {"zip", "rar", "7z", "arsiv", "archive", "sikistirilmis"},
    "Documents": {"pdf", "belge", "dokuman", "doc", "docx", "word", "excel", "slayt", "sunum", "pptx", "not", "markdown", "md"},
    "Code": {"kod", "code", "script", "python", "py", "html", "css", "js", "cpp", "java", "json"},
    "Videos": {"video", "mp4", "mkv", "mov", "film", "klip"},
    "Audio": {"ses", "audio", "mp3", "wav", "muzik", "sarki"},
    "Installers": {"kurulum", "installer", "exe", "msi", "setup", "program", "apk"},
    "Downloading": {"inen", "indirilen", "downloading", "crdownload", "part"},
}

STOP_WORDS = {
    "ve", "veya", "ile", "icin", "olan", "bir", "bu", "su", "o", "da", "de",
    "dosya", "dosyalari", "dosyalar", "dosyasini", "dosyam", "bul", "getir",
    "goster", "listele", "ara", "bak", "nerede", "hangi", "hangisi", "var",
    "mi", "mu", "mı", "mü", "en", "son", "icinde", "gecen", "olanlar",
    "tane", "adet", "buyuk", "kucuk", "yeni", "eski", "bugun", "dun",
    "hafta", "ay", "gun", "saat", "ustu", "alti", "fazla", "az", "uzeri",
    "versiyon", "versiyonlu", "yigin", "stack", "kopya", "grup", "gruplu",
    "file", "files", "find", "show", "get", "in", "of", "the", "largest",
    "smallest", "biggest", "newest", "oldest", "today", "yesterday",
}

SIZE_RE = re.compile(
    r"(?P<op>[><]=?|\b(?:ustu|uzeri|fazla|buyuk|alti|az|kucuk)\b)?\s*"
    r"(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>kb|mb|gb|b)\b\s*"
    r"(?P<op_after>ustu|uzeri|fazla|buyuk|alti|az|kucuk)?",
    re.IGNORECASE,
)

LAST_N_DAYS_RE = re.compile(r"\bson\s+(\d+)\s*(gun|saat)\b")
TOP_N_RE = re.compile(r"\b(?:en\s+(?:buyuk|kucuk|yeni|eski)\s+)?(\d+)\s*(?:tane|adet|dosya)?\b")


def normalize_tr(text: str) -> str:
    """Türkçe karakterleri ASCII'ye indirgeyip küçük harfe çevirir."""
    table = str.maketrans({
        "İ": "i", "I": "i", "ı": "i",
        "Ğ": "g", "ğ": "g",
        "Ü": "u", "ü": "u",
        "Ş": "s", "ş": "s",
        "Ö": "o", "ö": "o",
        "Ç": "c", "ç": "c",
    })
    return text.translate(table).lower()


def _read_text_snippet_source(file_info: dict[str, Any]) -> str:
    ext = file_info.get("ext", "").lower()
    if ext not in TEXT_READABLE_EXTS:
        return ""
    if file_info.get("size_bytes", 0) > MAX_CONTENT_FILE_BYTES:
        return ""

    path_str = file_info["path"]
    mtime = file_info["modified_ts"]
    key = (path_str, mtime)
    if key in _TEXT_CACHE:
        return _TEXT_CACHE[key]

    try:
        with open(path_str, "rb") as fh:
            raw = fh.read(MAX_READ_BYTES)
        text = raw.decode("utf-8", errors="ignore")
    except OSError:
        text = ""

    if len(_TEXT_CACHE) >= _MAX_TEXT_CACHE:
        oldest = next(iter(_TEXT_CACHE))
        _TEXT_CACHE.pop(oldest, None)
    _TEXT_CACHE[key] = text
    return text


def _extract_snippet(raw_text: str, norm_term: str, radius: int = 44) -> str:
    norm_text = normalize_tr(raw_text)
    idx = norm_text.find(norm_term)
    if idx == -1:
        return ""
    start = max(0, idx - radius)
    end = min(len(raw_text), idx + len(norm_term) + radius)
    piece = raw_text[start:end].replace("\r", " ").replace("\n", " ")
    piece = re.sub(r"\s+", " ", piece).strip()
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(raw_text) else ""
    return f"{prefix}{piece}{suffix}"


def _size_to_bytes(num_str: str, unit: str) -> int:
    val = float(num_str.replace(",", "."))
    mult = {
        "b": 1,
        "kb": 1024,
        "mb": 1024 ** 2,
        "gb": 1024 ** 3,
    }.get(unit.lower(), 1)
    return int(val * mult)


def run_context_search(
    query: str,
    files: list[dict[str, Any]],
    default_limit: int = 8,
) -> dict[str, Any]:
    raw_query = (query or "").strip()
    if not raw_query:
        return {
            "reply": "Ne aramak istersin? Örnek: 'bugün inen dosyalar', 'en büyük 5 zip', 'içinde context geçen md'.",
            "matches": [],
            "applied_filters": [],
        }

    norm_q = normalize_tr(raw_query)
    now = time.time()
    applied_filters: list[str] = []

    candidates = list(files)

    # 1) Versiyonlu / yığınlanmış dosya filtresi
    wants_stacks = any(w in norm_q for w in ("versiyon", "yigin", "stack", "kopya", "surum"))
    stacked_paths: set[str] = set()
    if wants_stacks:
        stacks = build_stacks(candidates)
        for s in stacks:
            if s["is_stack"]:
                for item in s["items"]:
                    stacked_paths.add(item["path"])
        candidates = [f for f in candidates if f["path"] in stacked_paths]
        applied_filters.append("Versiyon grupları")

    # 2) Kategori filtresi
    matched_categories: set[str] = set()
    query_tokens = set(re.findall(r"[a-z0-9._-]+", norm_q))
    for cat, kws in CATEGORY_KEYWORDS.items():
        if query_tokens & kws:
            matched_categories.add(cat)

    if matched_categories:
        candidates = [f for f in candidates if f["category"] in matched_categories]
        applied_filters.append("Tür: " + ", ".join(sorted(matched_categories)))

    # 3) Zaman filtresi
    cutoff_min: float | None = None
    cutoff_max: float | None = None

    last_n = LAST_N_DAYS_RE.search(norm_q)
    if last_n:
        amount = int(last_n.group(1))
        unit = last_n.group(2)
        seconds = amount * (3600 if unit == "saat" else 86400)
        cutoff_min = now - seconds
        applied_filters.append(f"Son {amount} {unit}")
    elif "bugun" in norm_q or "today" in norm_q:
        lt = time.localtime(now)
        start_of_today = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, lt.tm_wday, lt.tm_yday, lt.tm_isdst))
        cutoff_min = start_of_today
        applied_filters.append("Bugün")
    elif "dun" in norm_q or "yesterday" in norm_q:
        lt = time.localtime(now)
        start_of_today = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, lt.tm_wday, lt.tm_yday, lt.tm_isdst))
        cutoff_min = start_of_today - 86400
        cutoff_max = start_of_today
        applied_filters.append("Dün")
    elif "bu hafta" in norm_q or "gecen hafta" in norm_q:
        cutoff_min = now - 7 * 86400
        applied_filters.append("Son 7 gün")
    elif "bu ay" in norm_q:
        cutoff_min = now - 30 * 86400
        applied_filters.append("Son 30 gün")

    if cutoff_min is not None:
        candidates = [
            f for f in candidates
            if f["modified_ts"] >= cutoff_min and (cutoff_max is None or f["modified_ts"] < cutoff_max)
        ]

    # 4) Boyut filtresi (>50mb, 10mb altı vb.)
    size_match = SIZE_RE.search(norm_q)
    size_span_text = ""
    if size_match:
        size_span_text = size_match.group(0)
        threshold = _size_to_bytes(size_match.group("num"), size_match.group("unit"))
        op = (size_match.group("op") or size_match.group("op_after") or ">").lower()
        is_less = op in ("<", "<=", "alti", "az", "kucuk")
        if is_less:
            candidates = [f for f in candidates if f["size_bytes"] <= threshold]
            applied_filters.append(f"≤ {format_size(threshold)}")
        else:
            candidates = [f for f in candidates if f["size_bytes"] >= threshold]
            applied_filters.append(f"≥ {format_size(threshold)}")

    # 5) Sıralama niyeti
    sort_mode = "relevance"
    if any(p in norm_q for p in ("en buyuk", "buyukten", "largest", "biggest", "en agir")):
        sort_mode = "size_desc"
        applied_filters.append("Büyükten küçüğe")
    elif any(p in norm_q for p in ("en kucuk", "kucukten", "smallest")):
        sort_mode = "size_asc"
        applied_filters.append("Küçükten büyüğe")
    elif any(p in norm_q for p in ("en eski", "oldest")):
        sort_mode = "date_asc"
        applied_filters.append("Eskiden yeniye")
    elif any(p in norm_q for p in ("en yeni", "son inen", "newest")):
        sort_mode = "date_desc"
        applied_filters.append("Yeniden eskiye")

    # 6) Adet limiti (örn: "en büyük 5 dosya")
    limit = default_limit
    cleaned_for_limit = norm_q.replace(size_span_text, " ")
    cleaned_for_limit = LAST_N_DAYS_RE.sub(" ", cleaned_for_limit)
    top_match = TOP_N_RE.search(cleaned_for_limit)
    if top_match:
        val = int(top_match.group(1))
        if 1 <= val <= 30:
            limit = val

    # 7) Serbest anahtar kelimeler (dosya adı + metin içeriği araması)
    # Tırnak içi ifadeleri öncelikli al
    quoted_phrases = [normalize_tr(p) for p in re.findall(r"['\"]([^'\"]+)['\"]", raw_query) if p.strip()]
    residual = cleaned_for_limit
    for q_phrase in quoted_phrases:
        residual = residual.replace(q_phrase, " ")

    all_cat_words = set().union(*CATEGORY_KEYWORDS.values())
    free_terms: list[str] = list(quoted_phrases)
    for tok in re.findall(r"[a-z0-9._-]+", residual):
        if len(tok) < 2 or tok.isdigit():
            continue
        if tok in STOP_WORDS or tok in all_cat_words:
            continue
        if tok not in free_terms:
            free_terms.append(tok)

    scored: list[tuple[float, dict[str, Any], str]] = []

    if free_terms:
        for f in candidates:
            score = 0.0
            reasons: list[str] = []
            norm_name = normalize_tr(f["name"])

            name_hits = [t for t in free_terms if t in norm_name]
            if name_hits:
                score += 12.0 * len(name_hits)
                reasons.append("İsim eşleşmesi")

            content_snippet = ""
            if len(name_hits) < len(free_terms):
                raw_content = _read_text_snippet_source(f)
                if raw_content:
                    norm_content = normalize_tr(raw_content)
                    content_hits = [t for t in free_terms if t in norm_content]
                    if content_hits:
                        score += 7.0 * len(content_hits)
                        content_snippet = _extract_snippet(raw_content, content_hits[0])
                        reasons.append("İçerik eşleşmesi")

            if score > 0:
                reason_text = f"“{content_snippet}”" if content_snippet else " • ".join(reasons)
                scored.append((score, f, reason_text))
    else:
        for f in candidates:
            reason = f"{f['category']} • {f['modified_str']}"
            scored.append((1.0, f, reason))

    # Sıralama uygula
    if sort_mode == "size_desc":
        scored.sort(key=lambda x: (x[1]["size_bytes"], x[0]), reverse=True)
    elif sort_mode == "size_asc":
        scored.sort(key=lambda x: (x[1]["size_bytes"], -x[0]))
    elif sort_mode == "date_asc":
        scored.sort(key=lambda x: x[1]["modified_ts"])
    elif sort_mode == "date_desc":
        scored.sort(key=lambda x: x[1]["modified_ts"], reverse=True)
    else:
        scored.sort(key=lambda x: (x[0], x[1]["modified_ts"]), reverse=True)

    total_found = len(scored)
    top_items = scored[:limit]

    matches = [
        {
            "name": item["name"],
            "path": item["path"],
            "category": item["category"],
            "size_human": item["size_human"],
            "modified_str": item["modified_str"],
            "is_image": item["is_image"],
            "reason": reason,
        }
        for _, item, reason in top_items
    ]

    if total_found == 0:
        filter_note = f" ({', '.join(applied_filters)})" if applied_filters else ""
        reply = f"Bu kriterle eşleşen dosya bulamadım{filter_note}. Farklı bir kelime veya daha geniş bir aralık deneyebilirsin."
    else:
        filter_summary = f" [{', '.join(applied_filters)}]" if applied_filters else ""
        if total_found > len(matches):
            reply = f"Toplam {total_found} dosya eşleşti{filter_summary}. En alakalı {len(matches)} tanesini aşağıya getirdim:"
        else:
            reply = f"{total_found} dosya buldum{filter_summary}:"

    return {
        "reply": reply,
        "matches": matches,
        "applied_filters": applied_filters,
    }