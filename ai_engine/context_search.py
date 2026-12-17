from __future__ import annotations

import re
import time
from typing import Any

from ai_engine.embedder import get_embedder
from ai_engine.llm_bridge import LLMConfig, synthesize_with_llm
from core.scanner import format_size
from core.version_stack import build_stacks

SIZE_RE = re.compile(
    r"(?P<op>[><]=?|\b(?:ustu|uzeri|fazla|buyuk|alti|az|kucuk)\b)?\s*"
    r"(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>kb|mb|gb|b)\b\s*"
    r"(?P<op_after>ustu|uzeri|fazla|buyuk|alti|az|kucuk)?",
    re.IGNORECASE,
)

LAST_N_TIME_RE = re.compile(r"\bson\s+(\d+)\s*(gun|saat)\b")
TOP_N_RE = re.compile(
    r"(?:\ben\s+(?:buyuk|kucuk|yeni|eski)\s+(\d+)\b|\b(\d+)\s*(?:tane|adet|dosya)\b)"
)

STRUCTURAL_TOKENS = {
    "bana", "benim", "lutfen", "bir", "bu", "su", "ve", "veya", "ile", "icin",
    "olan", "olanlar", "icinde", "gecen", "ilgili", "hakkinda", "nerede", "hangi",
    "en", "buyuk", "kucuk", "yeni", "eski", "son", "inen", "bugun", "dun",
    "hafta", "gecen", "ay", "gun", "saat",
    "dosya", "dosyalar", "dosyalari", "dosyalarini", "dosyasini", "dosyam",
    "versiyon", "versiyonlu", "versiyonlular", "yigin", "stack", "surum",
    "tane", "adet", "ustu", "uzeri", "alti", "fazla", "az",
    "bul", "getir", "goster", "listele", "ver", "ara", "bak",
    "largest", "biggest", "smallest", "newest", "oldest", "today", "yesterday",
    "show", "find", "list", "files", "file", "my", "the", "me",
}


def normalize_tr(text: str) -> str:
    table = str.maketrans({
        "İ": "i", "I": "i", "ı": "i",
        "Ğ": "g", "ğ": "g",
        "Ü": "u", "ü": "u",
        "Ş": "s", "ş": "s",
        "Ö": "o", "ö": "o",
        "Ç": "c", "ç": "c",
    })
    return text.translate(table).lower()


def _size_to_bytes(num_str: str, unit: str) -> int:
    val = float(num_str.replace(",", "."))
    mult = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3}.get(unit.lower(), 1)
    return int(val * mult)


def _extract_snippet(raw_text: str, query_terms: list[str], radius: int = 52) -> str:
    if not raw_text:
        return ""
    norm_text = normalize_tr(raw_text)
    for term in query_terms:
        idx = norm_text.find(term)
        if idx != -1:
            start = max(0, idx - radius)
            end = min(len(raw_text), idx + len(term) + radius)
            piece = re.sub(r"\s+", " ", raw_text[start:end]).strip()
            return f"{'…' if start > 0 else ''}{piece}{'…' if end < len(raw_text) else ''}"
    return ""


def run_context_search(
    query: str,
    files: list[dict[str, Any]],
    default_limit: int = 8,
    llm_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw_query = (query or "").strip()
    if not raw_query:
        return {
            "reply": "Ne aramak istersin? Örnek: 'devre ödevi pdf', 'en büyük 5 dosya', 'bugün inen zip'.",
            "matches": [],
            "applied_filters": [],
            "engine_mode": "idle",
        }

    norm_q = normalize_tr(raw_query)
    now = time.time()
    applied_filters: list[str] = []
    candidates = list(files)

    # 1) Versiyon grubu filtresi
    if any(w in norm_q for w in ("versiyon", "yigin", "stack", "surum")):
        stacks = build_stacks(candidates)
        stacked_paths = {item["path"] for s in stacks if s["is_stack"] for item in s["items"]}
        candidates = [f for f in candidates if f["path"] in stacked_paths]
        applied_filters.append("Versiyon grupları")

    # 2) Zaman filtresi
    cutoff_min: float | None = None
    cutoff_max: float | None = None

    last_n = LAST_N_TIME_RE.search(norm_q)
    if last_n:
        amount = int(last_n.group(1))
        unit = last_n.group(2)
        cutoff_min = now - amount * (3600 if unit == "saat" else 86400)
        applied_filters.append(f"Son {amount} {unit}")
    elif "bugun" in norm_q or "today" in norm_q:
        lt = time.localtime(now)
        cutoff_min = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, lt.tm_wday, lt.tm_yday, lt.tm_isdst))
        applied_filters.append("Bugün")
    elif "dun" in norm_q or "yesterday" in norm_q:
        lt = time.localtime(now)
        start_today = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, lt.tm_wday, lt.tm_yday, lt.tm_isdst))
        cutoff_min = start_today - 86400
        cutoff_max = start_today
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

    # 3) Boyut filtresi
    size_match = SIZE_RE.search(norm_q)
    size_span = ""
    if size_match:
        size_span = size_match.group(0)
        threshold = _size_to_bytes(size_match.group("num"), size_match.group("unit"))
        op = (size_match.group("op") or size_match.group("op_after") or ">").lower()
        if op in ("<", "<=", "alti", "az", "kucuk"):
            candidates = [f for f in candidates if f["size_bytes"] <= threshold]
            applied_filters.append(f"≤ {format_size(threshold)}")
        else:
            candidates = [f for f in candidates if f["size_bytes"] >= threshold]
            applied_filters.append(f"≥ {format_size(threshold)}")

    # 4) Sıralama niyeti
    sort_mode = "relevance"
    if any(p in norm_q for p in ("en buyuk", "buyukten", "largest", "biggest")):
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

    # 5) Limit ve kalan anlamsal terimler
    limit = default_limit
    residual = norm_q.replace(size_span, " ") if size_span else norm_q
    residual = LAST_N_TIME_RE.sub(" ", residual)

    top_match = TOP_N_RE.search(residual)
    if top_match:
        val = int(top_match.group(1) or top_match.group(2))
        if 1 <= val <= 30:
            limit = val

    semantic_terms = [
        tok for tok in re.findall(r"[a-z0-9._-]+", residual)
        if len(tok) >= 2 and not tok.isdigit() and tok not in STRUCTURAL_TOKENS
    ]
    needs_semantic = len(semantic_terms) > 0

    engine_mode = "filter"
    ai_note = ""
    scored: list[tuple[float, dict[str, Any], str]] = []

    if needs_semantic and candidates:
        embedder = get_embedder()
        semantic_query = " ".join(semantic_terms)
        text_map, onnx_scores, ai_status = embedder.search_cached_hybrid(semantic_query, candidates)

        has_onnx = onnx_scores is not None
        engine_mode = "hybrid-onnx" if has_onnx else "fulltext"
        model_name = (ai_status.get("model_name") or "").lower()
        base_min_sim = 0.78 if "e5" in model_name else 0.44

        if not has_onnx and ai_status.get("state") in ("loading", "indexing"):
            ai_note = " (ONNX arka planda hazırlanıyor, şimdilik tam metin + isim tarandı)"

        lexical_entries: list[tuple[float, dict[str, Any], str]] = []
        semantic_only_entries: list[tuple[float, dict[str, Any], str]] = []

        for f in candidates:
            path = f["path"]
            norm_name = normalize_tr(f["name"])
            raw_text = text_map.get(path, "")
            norm_text = normalize_tr(raw_text) if raw_text else ""
            sim = onnx_scores.get(path, 0.0) if onnx_scores is not None else 0.0

            name_hits = sum(1 for t in semantic_terms if t in norm_name)
            content_hits = sum(1 for t in semantic_terms if t in norm_text)
            content_freq = sum(norm_text.count(t) for t in semantic_terms) if content_hits else 0

            if name_hits > 0 or content_hits > 0:
                score = (1.5 * name_hits) + (1.0 * content_hits) + min(0.4, 0.04 * content_freq) + (0.6 * sim)
                snippet = _extract_snippet(raw_text, semantic_terms) if content_hits > 0 else ""

                if snippet and name_hits > 0:
                    reason = f"İsim + içerik • “{snippet}”"
                elif snippet:
                    reason = f"İçerik ({content_freq}x) • “{snippet}”"
                else:
                    reason = "Dosya adı eşleşmesi"
                lexical_entries.append((score, f, reason))
            elif has_onnx and sim >= base_min_sim:
                pct = max(0, min(99, int(sim * 100)))
                semantic_only_entries.append((sim, f, f"%{pct} anlamsal eşleşme"))

        # Güçlü birebir/içerik eşleşmeleri zaten varsa alakasız anlamsal gürültüyü ele
        if len(lexical_entries) >= 3:
            strict_sim = base_min_sim + 0.14
            semantic_only_entries = [x for x in semantic_only_entries if x[0] >= strict_sim]

        scored = lexical_entries + semantic_only_entries
    else:
        for f in candidates:
            scored.append((1.0, f, f"{f['category']} • {f['modified_str']}"))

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
        reply = f"Eşleşen dosya bulamadım{filter_note}.{ai_note}"
    else:
        filter_summary = f" [{', '.join(applied_filters)}]" if applied_filters else ""
        if total_found > len(matches):
            reply = f"{total_found} eşleşme bulundu{filter_summary}. En alakalı {len(matches)} dosya:{ai_note}"
        else:
            reply = f"{total_found} dosya buldum{filter_summary}:{ai_note}"

    # --- LLM SERVER SWITCH SLOT ENTEGRASYONU ---
    cfg = LLMConfig.from_dict(llm_config)
    if cfg.enabled and matches:
        llm_reply, llm_err = synthesize_with_llm(raw_query, matches, cfg)
        if llm_reply:
            reply = llm_reply
            engine_mode = f"{engine_mode}+llm"
        elif llm_err:
            reply = f"{reply} ({llm_err})"

    return {
        "reply": reply,
        "matches": matches,
        "applied_filters": applied_filters,
        "engine_mode": engine_mode,
    }