from __future__ import annotations

import json
import re
import statistics
import time
from pathlib import Path
from typing import Any

from ai_engine.embedder import get_embedder
from ai_engine.llm_bridge import LLMConfig, synthesize_with_llm
from core.scanner import format_size
from core.version_stack import build_stacks

_TR_TRANS = str.maketrans(
    {
        "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
        "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u",
    }
)

_CAMEL_SPLIT_RE = re.compile(r"([a-z0-9])([A-Z])")
_ALIAS_SCHEMA_VERSION = 2

# Operatörleri (<, >, =) koruyan ham sorgu üzerinde çalışan boyut kalıbı
SIZE_RE = re.compile(
    r"(?<![a-z0-9])"
    r"(?:(?P<op>[><]=?|\b(?:ustu|uzeri|fazla|buyuk|alti|az|kucuk)\b)\s*)?"
    r"(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>gb|mb|kb|byte|bayt|b)\b"
    r"(?:\s*(?P<op_after>ustu|uzeri|fazla|buyuk|alti|az|kucuk|\+))?"
)

LAST_N_TIME_RE = re.compile(r"\bson\s+(\d+)\s*(gun|saat)\b")
TOP_N_RE = re.compile(
    r"(?:\ben\s+(?:buyuk|kucuk|yeni|eski)\s+(\d+)\b|\b(\d+)\s*(?:tane|adet|dosya\w*|klasor\w*)\b)"
)

STACK_INTENT_RE = re.compile(r"\b(?:versiyon\w*|surum\w*|stack\w*|yigin\w*)\b")
TODAY_RE = re.compile(r"\b(?:bugun\w*|today)\b")
YESTERDAY_RE = re.compile(r"\b(?:dun|dunku|yesterday)\b")
WEEK_RE = re.compile(r"\b(?:bu\s+hafta|son\s+hafta|haftalik)\b")
MONTH_RE = re.compile(r"\b(?:bu\s+ay|son\s+ay|aylik)\b")
FOLDER_INTENT_RE = re.compile(r"\b(?:klasor\w*|dizin\w*|folder\w*)\b")
INSIDE_FOLDER_RE = re.compile(r"\b(?:klasor\w*\s+icin\w*|dizin\w*\s+icin\w*|klasorun\w*|icindeki|icinde)\b")
FILE_WORD_RE = re.compile(r"\b(?:dosya\w*|file\w*)\b")
ALL_RESULTS_RE = re.compile(r"\b(?:hepsi\w*|tum\w*|butun)\b")

SORT_BIGGEST_RE = re.compile(r"\ben\s+buyuk\b")
SORT_SMALLEST_RE = re.compile(r"\ben\s+kucuk\b")
SORT_NEWEST_RE = re.compile(r"\b(?:en\s+yeni|son\s+inen\w*|en\s+son)\b")
SORT_OLDEST_RE = re.compile(r"\ben\s+eski\b")

CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Images": ("gorsel", "gorseller", "gorselleri", "resim", "resimler", "resimleri", "foto", "fotograf", "image", "png", "jpg", "jpeg", "webp", "svg", "gif"),
    "Archives": ("arsiv", "arsivler", "arsivleri", "zip", "rar", "7z", "tar", "iso"),
    "Documents": ("belge", "belgeler", "belgeleri", "dokuman", "pdf", "word", "doc", "docx", "excel", "xlsx", "slayt", "pptx", "sunum", "not", "notlar", "notlari", "txt", "md", "markdown"),
    "Code": ("kod", "kodlar", "kodlari", "code", "script", "python", "py", "js", "ts", "html", "css", "json", "cpp", "c++", "c#", "csharp", "java"),
    "Videos": ("video", "videolar", "videolari", "mp4", "mkv", "mov", "avi", "klip"),
    "Audio": ("ses", "sesler", "sesleri", "muzik", "audio", "mp3", "wav", "flac", "ogg"),
    "Installers": ("kurulum", "kurulumlar", "setup", "installer", "exe", "msi", "apk"),
}

EXT_HINTS = {
    "pdf", "zip", "rar", "7z", "png", "jpg", "jpeg", "webp", "svg", "gif",
    "mp4", "mkv", "mov", "mp3", "wav", "flac", "exe", "msi", "docx", "doc",
    "xlsx", "xls", "pptx", "ppt", "txt", "md", "py", "js", "ts", "html",
    "css", "json", "cpp", "csv", "lnk",
}

STRUCTURAL_TOKENS = {
    "bana", "benim", "lutfen", "bir", "bu", "su", "ve", "veya", "ile", "icin",
    "olan", "olanlar", "icinde", "icindeki", "gecen", "ilgili", "hakkinda",
    "nerede", "bul", "getir", "goster", "listele", "ver", "bak", "ara", "var",
    "mi", "mu", "dosya", "dosyalar", "dosyalari", "dosyalarini", "dosyasini",
    "dosyasi", "klasor", "klasorler", "klasorleri", "klasorlerini", "klasoru",
    "dizin", "dizinler", "dizinleri", "folder", "folders",
    "en", "buyuk", "kucuk", "yeni", "eski", "son", "bugun", "bugunku", "dun",
    "dunku", "hafta", "haftalik", "ay", "aylik", "gun", "saat", "inen",
    "inenler", "indirilen", "indirilenler", "ustu", "uzeri", "alti", "fazla",
    "az", "tane", "adet", "versiyon", "versiyonlu", "versiyonlular", "versiyonlar",
    "surum", "surumlu", "surumler", "stack", "stackler", "yigin", "yiginlar",
    "hepsi", "hepsini", "tum", "tumu", "tumunu", "butun",
}

# Kullanıcı tarafından ~/.pegastack_cache/search_aliases.json içinden genişletilebilir kavram grupları
DEFAULT_ALIAS_GROUPS: list[dict[str, list[str]]] = [
    {
        "terms": ["sillytavern", "silly tavern", "st", "st sheets", "st sheet", "lorebook", "worldbook", "worldinfo", "tavern"],
        "content_hints": ["chara_card_v2", "mes_example", "first_mes", "character_book", "world_info", "sillytavern"],
    },
    {
        "terms": ["karakter", "character", "character sheet", "char sheet", "st sheets", "st sheet", "persona", "lorebook"],
        "content_hints": ["chara_card_v2", "first_mes", "personality", "scenario"],
    },
    {
        "terms": ["pegastack", "pega stack", "ps"],
        "content_hints": ["pegastack"],
    },
    {
        "terms": ["contextstitch", "context stitch", "contextsticher"],
        "content_hints": ["contextstitch"],
    },
    {
        "terms": ["screenshot", "ekran goruntusu", "ss"],
        "content_hints": [],
    },
    {
        "terms": ["odev", "homework", "assignment", "lab", "rapor", "proje", "project"],
        "content_hints": [],
    },
    {
        "terms": ["ders", "lecture", "slayt", "slide", "not", "notes", "sinav", "vize", "final"],
        "content_hints": [],
    },
    {
        "terms": ["tasarim", "design", "figma", "canva", "mockup"],
        "content_hints": [],
    },
    {
        "terms": ["python", "py"],
        "content_hints": [],
    },
    {
        "terms": ["javascript", "js"],
        "content_hints": [],
    },
    {
        "terms": ["typescript", "ts"],
        "content_hints": [],
    },
    {
        "terms": ["cpp", "c++"],
        "content_hints": [],
    },
    {
        "terms": ["csharp", "c#"],
        "content_hints": [],
    },
]

TR_SUFFIXES: tuple[str, ...] = tuple(
    sorted(
        {
            "larindan", "lerinden", "larina", "lerine", "larini", "lerini",
            "lardan", "lerden", "larda", "lerde", "larin", "lerin",
            "lari", "leri", "lar", "ler",
            "daki", "deki", "taki", "teki",
            "ndan", "nden", "dan", "den", "tan", "ten",
            "nin", "nun", "ini", "unu", "ina", "una",
            "si", "su", "yi", "yu", "ni", "nu", "da", "de", "ta", "te",
            "in", "un", "li", "lu",
            "i", "u", "a", "e",
        },
        key=len,
        reverse=True,
    )
)

_ALIAS_CACHE: tuple[float, list[dict[str, list[str]]]] = (0.0, [])


def _get_aliases_file() -> Path:
    cache_dir = Path.home() / ".pegastack_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "search_aliases.json"


def _load_alias_groups() -> list[dict[str, list[str]]]:
    global _ALIAS_CACHE
    path = _get_aliases_file()

    def _write_defaults() -> None:
        try:
            path.write_text(
                json.dumps(
                    {"version": _ALIAS_SCHEMA_VERSION, "groups": DEFAULT_ALIAS_GROUPS},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    if not path.exists():
        _write_defaults()

    try:
        mtime = path.stat().st_mtime
        if _ALIAS_CACHE[1] and abs(_ALIAS_CACHE[0] - mtime) < 1e-3:
            return _ALIAS_CACHE[1]
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and int(raw.get("version", 1)) < _ALIAS_SCHEMA_VERSION:
            _write_defaults()
            raw = {"version": _ALIAS_SCHEMA_VERSION, "groups": DEFAULT_ALIAS_GROUPS}
            mtime = path.stat().st_mtime

        groups = raw.get("groups") if isinstance(raw, dict) else raw
        if isinstance(groups, list) and groups:
            cleaned: list[dict[str, list[str]]] = []
            for g in groups:
                if not isinstance(g, dict):
                    continue
                # Tek harfli alias'lara izin verme ("c#" -> "c" gibi patlamaları önler)
                terms = [
                    nt for t in (g.get("terms") or [])
                    if len(nt := normalize_tr(str(t))) >= 2
                ]
                hints = [
                    nh for h in (g.get("content_hints") or [])
                    if len(nh := normalize_tr(str(h))) >= 3
                ]
                if terms:
                    cleaned.append({"terms": terms, "content_hints": hints})
            if cleaned:
                _ALIAS_CACHE = (mtime, cleaned)
                return cleaned
    except Exception:
        pass
    return DEFAULT_ALIAS_GROUPS


def normalize_tr(text: str) -> str:
    low = text.translate(_TR_TRANS).lower()
    return re.sub(r"[^a-z0-9.#+_-]+", " ", low).strip()


def _normalize_preserving_ops(text: str) -> str:
    """SIZE_RE çalışmadan önce <, >, =, +, , işaretlerini korur."""
    low = text.translate(_TR_TRANS).lower()
    return re.sub(r"[^a-z0-9.<>=+,#_-]+", " ", low).strip()


def _normalize_camel(text: str) -> str:
    split = _CAMEL_SPLIT_RE.sub(r"\1 \2", text)
    return normalize_tr(split)


def _compact_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.translate(_TR_TRANS).lower())


def _extract_initials_keys(raw_name: str) -> set[str]:
    """
    'Silly tavern Open.lnk' -> {'st', 'sto'}
    'HorsePower Update.txt' -> {'hp', 'hpu'}
    'PegaStack' -> {'ps'}
    """
    stem = raw_name.rsplit(".", 1)[0] if "." in raw_name else raw_name
    camel = _CAMEL_SPLIT_RE.sub(r"\1 \2", stem)
    words = [w for w in re.split(r"[^a-z0-9]+", camel.translate(_TR_TRANS).lower()) if w]
    keys: set[str] = set()
    if len(words) >= 2:
        full_init = "".join(w[0] for w in words[:5])
        if 2 <= len(full_init) <= 5:
            keys.add(full_init)
        keys.add(words[0][0] + words[1][0])
        if len(words) >= 3:
            keys.add(words[0][0] + words[1][0] + words[2][0])
    return keys


def _expand_term_variants(term: str) -> list[str]:
    """
    Kontrollü Türkçe ek soyucu:
    - Tek harfli ünlü ekleri (i/u/a/e) yalnızca kök >= 5 harf kalıyorsa soyulur.
    - 2 harfli ekler kök >= 4 harf kalıyorsa soyulur.
    - 3+ harfli ekler kök >= 3 harf kalıyorsa soyulur.
    """
    base = normalize_tr(term)
    if not base:
        return []

    variants: list[str] = [base]
    seen: set[str] = {base}
    cur = base

    for _ in range(2):
        stripped = None
        for suf in TR_SUFFIXES:
            if not cur.endswith(suf):
                continue
            cand = cur[: -len(suf)]
            if len(suf) == 1:
                min_stem = 5
            elif len(suf) == 2:
                min_stem = 4
            else:
                min_stem = 3
            if len(cand) >= min_stem:
                stripped = cand
                break
        if stripped and stripped not in seen:
            variants.append(stripped)
            seen.add(stripped)
            cur = stripped
        else:
            break

    for v in list(variants):
        if len(v) >= 5 and v.endswith("s") and not v.endswith("ss"):
            sing = v[:-1]
            if sing not in seen:
                variants.append(sing)
                seen.add(sing)

    return variants


def _expand_concept_aliases(
    keyword_terms: list[str],
    term_variant_groups: list[list[str]],
) -> tuple[list[str], list[str]]:
    groups = _load_alias_groups()
    query_tokens = {v for grp in term_variant_groups for v in grp}
    query_phrase = " ".join(keyword_terms)
    query_compact = _compact_key(query_phrase)

    name_aliases: list[str] = []
    content_aliases: list[str] = []
    seen_name: set[str] = set(query_tokens)
    seen_content: set[str] = set(query_tokens)

    for grp in groups:
        grp_terms = grp["terms"]
        hit = False
        for t in grp_terms:
            if t in query_tokens or (len(t) >= 4 and t in query_phrase):
                hit = True
                break
            ct = _compact_key(t)
            if len(ct) >= 5 and ct == query_compact:
                hit = True
                break
        if not hit:
            continue

        for t in grp_terms:
            if len(t) >= 2 and t not in seen_name:
                name_aliases.append(t)
                seen_name.add(t)
        for h in grp.get("content_hints") or []:
            if len(h) >= 3 and h not in seen_content:
                content_aliases.append(h)
                seen_content.add(h)

    if 2 <= len(keyword_terms) <= 4:
        acronym = "".join(w[0] for w in keyword_terms if w and w[0].isalpha())
        if len(acronym) >= 2 and acronym not in seen_name:
            name_aliases.append(acronym)
            seen_name.add(acronym)

    return name_aliases, content_aliases


def _size_to_bytes(num_str: str, unit: str) -> int:
    val = float(num_str.replace(",", "."))
    u = unit.lower()
    mult = {"b": 1, "byte": 1, "bayt": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3}.get(u, 1)
    return int(val * mult)


def _extract_snippet(raw_text: str, variants: list[str], radius: int = 52) -> str:
    if not raw_text:
        return ""
    norm_raw = raw_text.translate(_TR_TRANS).lower()
    for v in variants:
        if len(v) < 3:
            continue
        idx = norm_raw.find(v)
        if idx != -1:
            start = max(0, idx - radius)
            end = min(len(raw_text), idx + len(v) + radius)
            piece = re.sub(r"\s+", " ", raw_text[start:end]).strip()
            prefix = "…" if start > 0 else ""
            suffix = "…" if end < len(raw_text) else ""
            return f"{prefix}{piece}{suffix}"
    return ""


def _single_variant_matches(v: str, norm_target: str, compact_target: str) -> bool:
    if not v:
        return False
    n = len(v)
    if n <= 3 or "#" in v or "+" in v:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(v)}(?![a-z0-9])", norm_target))
    if n == 4:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(v)}", norm_target))
    if v in norm_target:
        return True
    cv = _compact_key(v)
    return len(cv) >= 5 and cv in compact_target


def _term_matches(term_variants: list[str], norm_target: str, compact_target: str) -> bool:
    for v in term_variants:
        if _single_variant_matches(v, norm_target, compact_target):
            return True
    return False


def run_context_search(
    query: str,
    items: list[dict[str, Any]],
    default_limit: int = 16,
    llm_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw_query = (query or "").strip()
    if not raw_query:
        return {
            "reply": "Bir arama sorgusu yazın (ör. 'en büyük 5 dosya', 'sillytavern dosyalarını ver').",
            "matches": [],
            "applied_filters": [],
        }

    # 1) Boyut filtresini <, >, = işaretleri silinmeden önce ayıkla
    ops_norm_q = _normalize_preserving_ops(raw_query)
    applied_filters: list[str] = []
    min_bytes: int | None = None
    max_bytes: int | None = None
    working_ops_q = ops_norm_q

    for m_size in SIZE_RE.finditer(ops_norm_q):
        unit = m_size.group("unit")
        op_before = (m_size.group("op") or "").strip()
        op_after = (m_size.group("op_after") or "").strip()
        if unit == "b" and not op_before and not op_after:
            continue

        threshold = _size_to_bytes(m_size.group("num"), unit)
        op_tok = op_after or op_before
        if op_tok in ("<", "<=", "alti", "az", "kucuk"):
            max_bytes = threshold
            applied_filters.append(f"<= {format_size(threshold)}")
        else:
            min_bytes = threshold
            applied_filters.append(f">= {format_size(threshold)}")
        working_ops_q = working_ops_q.replace(m_size.group(0), " ", 1)

    norm_q = normalize_tr(working_ops_q)
    cleaned_q = norm_q
    limit = default_limit

    # 2) Adet limiti ve "tüm/hepsi"
    m_top = TOP_N_RE.search(norm_q)
    if m_top:
        num = int(m_top.group(1) or m_top.group(2))
        limit = max(1, min(num, 50))
        cleaned_q = TOP_N_RE.sub(" ", cleaned_q)
    elif ALL_RESULTS_RE.search(norm_q):
        limit = 40
        cleaned_q = ALL_RESULTS_RE.sub(" ", cleaned_q)

    # 3) Zaman filtreleri (\b kelime sınırlı; yakalanan span'lar cleaned_q'dan temizlenir)
    now = time.time()
    min_mtime: float | None = None
    max_mtime: float | None = None

    m_last = LAST_N_TIME_RE.search(norm_q)
    if m_last:
        qty = int(m_last.group(1))
        unit = m_last.group(2)
        delta = qty * (86400 if unit == "gun" else 3600)
        min_mtime = now - delta
        applied_filters.append(f"Son {qty} {'gün' if unit == 'gun' else 'saat'}")
        cleaned_q = LAST_N_TIME_RE.sub(" ", cleaned_q)
    elif TODAY_RE.search(norm_q):
        lt = time.localtime(now)
        start_today = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        min_mtime = start_today
        applied_filters.append("Bugün")
        cleaned_q = TODAY_RE.sub(" ", cleaned_q)
    elif YESTERDAY_RE.search(norm_q):
        lt = time.localtime(now)
        start_today = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        min_mtime = start_today - 86400
        max_mtime = start_today
        applied_filters.append("Dün")
        cleaned_q = YESTERDAY_RE.sub(" ", cleaned_q)
    elif WEEK_RE.search(norm_q):
        min_mtime = now - 7 * 86400
        applied_filters.append("Son 7 gün")
        cleaned_q = WEEK_RE.sub(" ", cleaned_q)
    elif MONTH_RE.search(norm_q):
        min_mtime = now - 30 * 86400
        applied_filters.append("Son 30 gün")
        cleaned_q = MONTH_RE.sub(" ", cleaned_q)

    # 4) Versiyon yığını filtresi (\b kelime sınırlı + span temizliği)
    only_versioned = bool(STACK_INTENT_RE.search(norm_q))
    if only_versioned:
        applied_filters.append("Versiyon grupları")
        cleaned_q = STACK_INTENT_RE.sub(" ", cleaned_q)

    # 5) Sıralama niyeti (+ span temizliği)
    sort_mode: str | None = None
    if SORT_BIGGEST_RE.search(norm_q):
        sort_mode = "size_desc"
        applied_filters.append("En büyükten küçüğe")
        cleaned_q = SORT_BIGGEST_RE.sub(" ", cleaned_q)
    elif SORT_SMALLEST_RE.search(norm_q):
        sort_mode = "size_asc"
        applied_filters.append("En küçükten büyüğe")
        cleaned_q = SORT_SMALLEST_RE.sub(" ", cleaned_q)
    elif SORT_NEWEST_RE.search(norm_q):
        sort_mode = "newest"
        applied_filters.append("En yeniden eskiye")
        cleaned_q = SORT_NEWEST_RE.sub(" ", cleaned_q)
    elif SORT_OLDEST_RE.search(norm_q):
        sort_mode = "oldest"
        applied_filters.append("En eskiden yeniye")
        cleaned_q = SORT_OLDEST_RE.sub(" ", cleaned_q)

    # 6) Kategori, uzantı ve klasör niyeti
    has_inside_folder = bool(INSIDE_FOLDER_RE.search(norm_q))
    has_folder_word = bool(FOLDER_INTENT_RE.search(norm_q))
    has_file_word = bool(FILE_WORD_RE.search(norm_q))

    if has_inside_folder:
        cleaned_q = INSIDE_FOLDER_RE.sub(" ", cleaned_q)
    if has_file_word:
        cleaned_q = FILE_WORD_RE.sub(" ", cleaned_q)

    target_categories: set[str] = set()
    target_exts: set[str] = set()
    q_words = [w.strip("._-") for w in cleaned_q.split() if w.strip("._-")]

    for w in q_words:
        w_no_dot = w.lstrip(".")
        if w_no_dot in EXT_HINTS:
            target_exts.add(f".{w_no_dot}")
        for cat, kws in CATEGORY_KEYWORDS.items():
            if w_no_dot in kws:
                target_categories.add(cat)

    only_folders_intent = (
        has_folder_word
        and not has_inside_folder
        and not has_file_word
        and not target_categories
        and not target_exts
        and not only_versioned
        and min_bytes is None
        and max_bytes is None
    )
    if only_folders_intent:
        applied_filters.append("Yalnızca klasörler")
        cleaned_q = FOLDER_INTENT_RE.sub(" ", cleaned_q)
        q_words = [w.strip("._-") for w in cleaned_q.split() if w.strip("._-")]

    # 7) Anahtar terimleri ayır (kategori/uzantı harici somut arama kelimeleri var mı?)
    cat_words = {kw for kws in CATEGORY_KEYWORDS.values() for kw in kws}
    non_cat_terms: list[str] = []
    all_content_terms: list[str] = []

    for w in q_words:
        w_clean = w.lstrip(".")
        if len(w_clean) < 2 or w_clean.isdigit():
            continue
        if w_clean in STRUCTURAL_TOKENS:
            continue
        all_content_terms.append(w_clean)
        if w_clean in EXT_HINTS or w_clean in cat_words:
            continue
        non_cat_terms.append(w_clean)

    # Eğer yalnızca kategori/uzantı + yapısal filtre varsa sert kategori filtresi uygula;
    # yanında somut terimler varsa (örn. "ders notu", "js folder") klasörleri yutmamak için kategoriyi bonus yap!
    pure_filter_query = len(non_cat_terms) == 0
    hard_ext_filter = bool(target_exts) and not (has_folder_word and not has_inside_folder)
    hard_cat_filter = bool(target_categories) and pure_filter_query and not target_exts

    if hard_ext_filter:
        applied_filters.append("Uzantı: " + ", ".join(sorted(target_exts)))
    elif hard_cat_filter:
        applied_filters.append("Tür: " + ", ".join(sorted(target_categories)))

    # 8) Adayları yapısal filtrelere göre süz
    candidates = list(items)
    if only_folders_intent:
        candidates = [it for it in candidates if it.get("is_dir")]

    if min_bytes is not None or max_bytes is not None:
        candidates = [it for it in candidates if not it.get("is_dir")]
        if min_bytes is not None:
            candidates = [it for it in candidates if it["size_bytes"] >= min_bytes]
        if max_bytes is not None:
            candidates = [it for it in candidates if it["size_bytes"] <= max_bytes]

    if min_mtime is not None:
        candidates = [it for it in candidates if it["modified_ts"] >= min_mtime]
    if max_mtime is not None:
        candidates = [it for it in candidates if it["modified_ts"] < max_mtime]

    if hard_ext_filter:
        candidates = [it for it in candidates if it.get("ext", "").lower() in target_exts]
    elif hard_cat_filter:
        candidates = [it for it in candidates if it.get("category") in target_categories]

    if only_versioned:
        only_files = [it for it in candidates if not it.get("is_dir")]
        stacks = build_stacks(only_files)
        versioned_paths: set[str] = set()
        for s in stacks:
            if s["is_stack"]:
                for ch in s["items"]:
                    versioned_paths.add(ch["path"])
        candidates = [it for it in only_files if it["path"] in versioned_paths]

    # Sadece yapısal filtre / saf kategori / saf uzantı aramasıysa
    if pure_filter_query and (applied_filters or hard_ext_filter or hard_cat_filter):
        if sort_mode == "size_desc":
            candidates = [it for it in candidates if not it.get("is_dir")]
            candidates.sort(key=lambda x: x["size_bytes"], reverse=True)
        elif sort_mode == "size_asc":
            candidates = [it for it in candidates if not it.get("is_dir")]
            candidates.sort(key=lambda x: x["size_bytes"])
        elif sort_mode == "oldest":
            candidates.sort(key=lambda x: x["modified_ts"])
        else:
            candidates.sort(key=lambda x: x["modified_ts"], reverse=True)

        picked = candidates[:limit]
        reason = " • ".join(applied_filters) if applied_filters else "Eşleşen öğe"
        matches = [_to_match(it, reason) for it in picked]
        reply = (
            f"{len(candidates)} öğe bulundu. İlk {len(matches)} sonuç:"
            if matches
            else "Bu filtrelere uyan dosya veya klasör bulunamadı."
        )
        return _maybe_wrap_llm(raw_query, reply, matches, applied_filters, llm_config)

    # Skorlanacak anahtar terimler: sert uzantı filtresi uygulandıysa o uzantı adını çıkar
    keyword_terms = [
        t for t in all_content_terms
        if not (hard_ext_filter and t in EXT_HINTS)
    ] or list(all_content_terms)

    if not keyword_terms:
        candidates.sort(key=lambda x: x["modified_ts"], reverse=True)
        picked = candidates[:limit]
        matches = [_to_match(it, "Eşleşen öğe") for it in picked]
        reply = f"{len(candidates)} öğe bulundu." if matches else "Eşleşen öğe bulunamadı."
        return _maybe_wrap_llm(raw_query, reply, matches, applied_filters, llm_config)

    # 9) Hibrit Skorlama: Doğrudan Ad/İçerik + Kavram/Kısaltma + Baş Harf + ONNX Anlamsal
    semantic_query = " ".join(keyword_terms)
    embedder = get_embedder()
    text_map, onnx_scores, ai_status = embedder.search_cached_hybrid(semantic_query, candidates)

    term_variant_groups = [_expand_term_variants(t) for t in keyword_terms]
    name_aliases, content_aliases = _expand_concept_aliases(keyword_terms, term_variant_groups)
    short_query_acronyms = [t for t in keyword_terms if 2 <= len(t) <= 4 and t.isalpha()]

    # Model türüne duyarlı anlamsal eşik (e5 taban skoru ~0.75+, MiniLM ~0.35)
    model_name_low = str(ai_status.get("model_name") or "").lower()
    is_e5 = "e5" in model_name_low
    base_min_sim = 0.81 if is_e5 else 0.50
    sim_bonus_floor = 0.76 if is_e5 else 0.38
    sim_label_floor = 0.83 if is_e5 else 0.56
    dynamic_min_sim = base_min_sim

    if onnx_scores:
        sim_vals = list(onnx_scores.values())
        if len(sim_vals) >= 12:
            med = statistics.median(sim_vals)
            if is_e5:
                dynamic_min_sim = min(0.89, max(base_min_sim, med + 0.04))
            else:
                dynamic_min_sim = min(0.68, max(base_min_sim, med + 0.14))

    strict_sim = 0.86 if is_e5 else max(dynamic_min_sim + 0.08, 0.64)

    # (score, item, reason, is_semantic_only, sim)
    scored: list[tuple[float, dict[str, Any], str, bool, float]] = []

    for it in candidates:
        path = it["path"]
        norm_name = _normalize_camel(it["name"])
        compact_name = _compact_key(it["name"])
        initials = _extract_initials_keys(it["name"])

        raw_content = text_map.get(path, "")
        norm_content = normalize_tr(raw_content[:24_000]) if raw_content else ""
        compact_content = _compact_key(raw_content[:8_000]) if raw_content else ""

        name_hits = 0
        content_hits = 0
        matched_variants: list[str] = []

        for variants in term_variant_groups:
            if _term_matches(variants, norm_name, compact_name):
                name_hits += 1
                matched_variants.extend(variants)
            elif norm_content and _term_matches(variants, norm_content, compact_content):
                content_hits += 1
                matched_variants.extend(variants)

        alias_name_hit: str | None = None
        alias_content_hit: str | None = None
        acronym_initial_hit: str | None = None

        for al in name_aliases:
            if _single_variant_matches(al, norm_name, compact_name):
                alias_name_hit = al
                break

        if not alias_name_hit and short_query_acronyms:
            for acr in short_query_acronyms:
                if acr in initials:
                    acronym_initial_hit = acr
                    break

        if norm_content:
            for ch in content_aliases:
                if _single_variant_matches(ch, norm_content, compact_content):
                    alias_content_hit = ch
                    break
            if not alias_content_hit and not alias_name_hit:
                for al in name_aliases:
                    if len(al) >= 4 and _single_variant_matches(al, norm_content, compact_content):
                        alias_content_hit = al
                        break

        sim = onnx_scores.get(path, 0.0) if onnx_scores else 0.0
        lexical_total = name_hits + content_hits
        concept_hit = bool(alias_name_hit or alias_content_hit or acronym_initial_hit)
        is_semantic_only = (lexical_total == 0 and not concept_hit)

        # 0 bayt boş dosyalarda salt anlamsal gürültüyü engelle
        if is_semantic_only and (not it.get("is_dir") and it.get("size_bytes", 0) == 0):
            continue

        if is_semantic_only and sim < dynamic_min_sim:
            continue

        score = 0.0
        reasons: list[str] = []

        if name_hits > 0:
            coverage = name_hits / len(term_variant_groups)
            score += 4.5 * name_hits + 2.0 * coverage
            if name_hits == len(term_variant_groups):
                score += 1.5
            reasons.append("Klasör adında eşleşme" if it.get("is_dir") else "Dosya adında eşleşme")

        if content_hits > 0:
            score += 2.6 * content_hits
            snippet = _extract_snippet(raw_content, matched_variants)
            if snippet:
                reasons.append(f"İçerik: “{snippet}”")
            else:
                reasons.append("Klasör içeriğinde eşleşme" if it.get("is_dir") else "İçerikte eşleşme")

        if alias_name_hit:
            # 2 harfli kısa alias'lar (st, ps, ss) daha temkinli ağırlık alır
            score += 1.7 if len(alias_name_hit) <= 2 else 3.2
            label = "Klasör" if it.get("is_dir") else "Ad"
            reasons.append(f"{label} kısaltma/kavram eşleşmesi ({alias_name_hit})")
        elif acronym_initial_hit:
            score += 2.4
            reasons.append(f"Baş harf kısaltması ({acronym_initial_hit.upper()})")

        if alias_content_hit:
            score += 2.2
            reasons.append(f"İçerik kavram eşleşmesi ({alias_content_hit})")

        # Yumuşak kategori bonusu (klasörleri dışlamadan alakalı türleri öne çıkarır)
        if target_categories and not hard_cat_filter and it.get("category") in target_categories:
            score += 1.4

        if sim >= sim_bonus_floor:
            score += sim * (2.2 if not is_semantic_only else 3.0)
            if is_semantic_only:
                reasons.append(f"%{int(sim * 100)} anlamsal eşleşme")
            elif sim >= sim_label_floor:
                reasons.append(f"%{int(sim * 100)} anlamsal")

        if it.get("is_dir") and (name_hits > 0 or alias_name_hit):
            score += 0.4

        scored.append((score, it, " • ".join(reasons) or "Alakalı öğe", is_semantic_only, sim))

    # Güçlü doğrudan/kavram eşleşmesi varsa zayıf salt-anlamsal gürültüyü bastır
    has_direct_hits = any(not row[3] for row in scored)
    if has_direct_hits:
        scored = [row for row in scored if (not row[3]) or row[4] >= strict_sim]

    if sort_mode == "size_desc":
        scored.sort(key=lambda x: (x[1]["size_bytes"], x[0]), reverse=True)
    elif sort_mode == "size_asc":
        scored.sort(key=lambda x: (-x[1]["size_bytes"], x[0]), reverse=True)
    elif sort_mode == "newest":
        scored.sort(key=lambda x: (x[1]["modified_ts"], x[0]), reverse=True)
    elif sort_mode == "oldest":
        scored.sort(key=lambda x: (-x[1]["modified_ts"], x[0]), reverse=True)
    else:
        scored.sort(key=lambda x: (x[0], x[1]["modified_ts"]), reverse=True)

    top = scored[:limit]
    matches = [_to_match(it, reason) for _, it, reason, _, _ in top]

    if matches:
        note = ""
        if ai_status.get("fastembed_installed") and not ai_status.get("model_loaded"):
            note = " (ONNX arka planda hazırlanıyor)"
        extra = " (hepsi için 'tüm ...' yazabilirsin)" if len(scored) > len(matches) else ""
        reply = f"{len(scored)} eşleşme bulundu. İlk {len(matches)} öğe{extra}:{note}"
    else:
        reply = "Bu sorguyla eşleşen bir dosya veya klasör bulamadım."

    return _maybe_wrap_llm(raw_query, reply, matches, applied_filters, llm_config)


def _to_match(it: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "name": it["name"],
        "path": it["path"],
        "category": it["category"],
        "size_human": it["size_human"],
        "modified_str": it["modified_str"],
        "is_image": bool(it.get("is_image", False)),
        "is_dir": bool(it.get("is_dir", False)),
        "reason": reason,
    }


def _maybe_wrap_llm(
    query: str,
    default_reply: str,
    matches: list[dict[str, Any]],
    applied_filters: list[str],
    llm_config: dict[str, Any] | None,
) -> dict[str, Any]:
    reply = default_reply
    cfg = LLMConfig.from_dict(llm_config)
    if cfg.enabled and matches:
        llm_text, llm_err = synthesize_with_llm(query, matches, cfg)
        if llm_text:
            reply = llm_text
        elif llm_err:
            reply = f"{default_reply} ({llm_err})"
    return {
        "reply": reply,
        "matches": matches,
        "applied_filters": applied_filters,
    }