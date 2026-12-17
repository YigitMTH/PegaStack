from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from natsort import natsort_keygen

from core.scanner import format_size, format_timestamp

_NAT_KEY = natsort_keygen()

# Kopya ekleri: "dosya (1)", "dosya - Copy", "dosya_copy"
COPY_SUFFIX_RE = re.compile(
    r"(?:\s*\((?P<cnum>\d+)\)|\s*[-_ ]+copy(?:\s*(?P<cnum2>\d+))?)+$",
    re.IGNORECASE,
)

# Tarih/saat ekleri (Görsel ve Videolara UYGULANMAZ; Screenshot/fotoğraf yutulmasını engeller)
TIMESTAMP_RE = re.compile(
    r"[\s._-]+(?P<y>(?:19|20)\d{2})[-._](?P<mo>\d{2})[-._](?P<d>\d{2})"
    r"(?:[T\s._-]+(?P<h>\d{2})[-._](?P<mi>\d{2})(?:[-._](?P<s>\d{2}))?)?$",
    re.IGNORECASE,
)

# Açık önekli sürüm: "_v1", "-v2.3.1-beta2", " ver1.0-rc1", "_rev2"
PREFIXED_VERSION_RE = re.compile(
    r"[\s._-]+(?:v|ver|version|rev|r)[\s._-]*"
    r"(?P<nums>\d+(?:\.\d+){0,3})"
    r"(?:[-._]?(?P<stage>dev|alpha|beta|rc|final|fix|hotfix|patch)(?P<snum>\d*))?$",
    re.IGNORECASE,
)

# 3+ parçalı SemVer (ayraç zorunlu): "app-1.2.3", "tool_2.0.1-rc1"
SEMVER_VERSION_RE = re.compile(
    r"[\s._-]+(?P<nums>\d+\.\d+\.\d+(?:\.\d+)?)"
    r"(?:[-._]?(?P<stage>dev|alpha|beta|rc|final|fix|hotfix|patch)(?P<snum>\d*))?$",
    re.IGNORECASE,
)

# 2 parçalı sürüm (ayraç zorunlu, "bolum 1.1" / "ders 2.1" gibi bölüm adları hariç)
TWO_PART_VERSION_RE = re.compile(
    r"[\s._-]+(?P<nums>\d+\.\d+)"
    r"(?:[-._]?(?P<stage>dev|alpha|beta|rc|final|fix|hotfix|patch)(?P<snum>\d*))?$",
    re.IGNORECASE,
)

_SECTION_WORDS = {
    "bolum", "bölüm", "ders", "hafta", "chapter", "part", "unit", "unite",
    "ünite", "section", "lab", "odev", "ödev", "quiz", "soru", "sayfa",
    "modul", "modül", "episode", "ep", "slayt", "slide", "konu", "ek",
}

_NO_TIMESTAMP_CATEGORIES = {"Images", "Videos"}

# final/temiz > rc > beta > alpha > dev
_STAGE_RANK = {
    "dev": 0,
    "alpha": 1,
    "beta": 2,
    "rc": 3,
    "": 4,
    "final": 4,
    "fix": 5,
    "hotfix": 5,
    "patch": 5,
}


def _parse_version_meta(stem: str, category: str = "") -> tuple[str, str, dict[str, Any]]:
    """
    Dosya kökünden (base_name, version_label, sort_meta) çıkarır.
    """
    working = stem.strip()
    copy_labels: list[str] = []
    copy_num = 0
    is_copy = False

    # 1) Sondaki (1), (2), -copy eklerini sırayla soy
    while True:
        m_copy = COPY_SUFFIX_RE.search(working)
        if not m_copy or m_copy.start() <= 0:
            break
        raw_copy = m_copy.group(0).strip()
        copy_labels.insert(0, raw_copy)
        num_str = m_copy.group("cnum") or m_copy.group("cnum2")
        if num_str and num_str.isdigit():
            copy_num = int(num_str)
        is_copy = True
        working = working[: m_copy.start()].rstrip(" ._-")

    base = working
    ver_label = ""
    kind_rank = 0  # 3=explicit version, 2=timestamp, 0=unversioned
    ver_tuple: tuple[int, ...] = ()
    stage_rank = _STAGE_RANK[""]
    stage_num = 0

    # 2) Tarih/saat damgası (Görsel ve Videolarda kapalı!)
    if category not in _NO_TIMESTAMP_CATEGORIES:
        m_ts = TIMESTAMP_RE.search(working)
        if m_ts and m_ts.start() >= 2:
            candidate_base = working[: m_ts.start()].rstrip(" ._-")
            if candidate_base:
                base = candidate_base
                ver_label = m_ts.group(0).lstrip(" ._-")
                kind_rank = 2
                ver_tuple = (
                    int(m_ts.group("y")),
                    int(m_ts.group("mo")),
                    int(m_ts.group("d")),
                    int(m_ts.group("h") or 0),
                    int(m_ts.group("mi") or 0),
                    int(m_ts.group("s") or 0),
                )

    # 3) Açık sürüm kalıpları
    if kind_rank == 0:
        matched = None
        for pattern, check_section in (
            (PREFIXED_VERSION_RE, False),
            (SEMVER_VERSION_RE, False),
            (TWO_PART_VERSION_RE, True),
        ):
            m = pattern.search(working)
            if not m or m.start() < 2:
                continue
            candidate_base = working[: m.start()].rstrip(" ._-")
            if not candidate_base:
                continue
            if check_section:
                last_word = re.split(r"[\s._-]+", candidate_base.lower())[-1]
                if last_word in _SECTION_WORDS:
                    continue
            matched = (m, candidate_base)
            break

        if matched is not None:
            m, candidate_base = matched
            base = candidate_base
            ver_label = m.group(0).lstrip(" ._-")
            kind_rank = 3
            raw_nums = [int(x) for x in m.group("nums").split(".")]
            while len(raw_nums) < 4:
                raw_nums.append(0)
            ver_tuple = tuple(raw_nums[:4])
            stage = (m.group("stage") or "").lower()
            stage_rank = _STAGE_RANK.get(stage, 4)
            snum = m.group("snum") or ""
            stage_num = int(snum) if snum.isdigit() else 0

    # Etiket birleştirme
    if ver_label and copy_labels:
        display_label = f"{ver_label} {' '.join(copy_labels)}"
    elif ver_label:
        display_label = ver_label
    elif copy_labels:
        display_label = " ".join(copy_labels)
    else:
        display_label = "base"

    meta = {
        "kind_rank": kind_rank,
        "ver_tuple": ver_tuple,
        "stage_rank": stage_rank,
        "stage_num": stage_num,
        "clean_rank": 0 if is_copy else 1,  # temiz ad (1) > kopya ad (0)
        "copy_num": copy_num,
    }
    return (base or stem), display_label, meta


def extract_base_and_version(stem: str, category: str = "") -> tuple[str, str]:
    base, label, _ = _parse_version_meta(stem, category=category)
    return base, label


def _child_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    """
    Azalan (reverse=True) sıralamada en güncel ve temiz sürümü başa koyar:
    1) Açık sürüm > tarih damgası > sürümsüz
    2) Sayısal sürüm / tarih büyükten küçüğe
    3) final/temiz > rc > beta > alpha > dev
    4) Temiz dosya adı > (1) / copy kopyası
    5) Değiştirme zamanı
    """
    meta = item.get("_ver_meta") or {}
    return (
        meta.get("kind_rank", 0),
        meta.get("ver_tuple", ()),
        meta.get("stage_rank", 4),
        meta.get("stage_num", 0),
        meta.get("clean_rank", 1),
        meta.get("copy_num", 0),
        item.get("modified_ts", 0.0),
    )


def _sort_key_for_item(item: dict[str, Any], sort_by: str) -> Any:
    if sort_by == "name":
        title = item["title"] if item["is_stack"] else item["file"]["name"]
        return _NAT_KEY(title.lower())
    if sort_by == "size":
        return item["size_bytes"] if item["is_stack"] else item["file"]["size_bytes"]
    if sort_by == "created":
        return item["created_ts"] if item["is_stack"] else item["file"]["created_ts"]
    if sort_by == "type":
        if item["is_stack"]:
            return (item["category"].lower(), item["ext"].lower(), _NAT_KEY(item["title"].lower()))
        f = item["file"]
        return (f["category"].lower(), f["ext"].lower(), _NAT_KEY(f["name"].lower()))
    return item["modified_ts"] if item["is_stack"] else item["file"]["modified_ts"]


def build_stacks(
    files: list[dict[str, Any]],
    sort_by: str = "modified",
    reverse: bool = True,
    category_filter: str | None = None,
) -> list[dict[str, Any]]:
    if category_filter and category_filter != "All":
        scoped = [f for f in files if f["category"] == category_filter]
    else:
        scoped = list(files)

    buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    bucket_display_title: dict[tuple[str, str], str] = {}

    for f in scoped:
        base, ver_label, ver_meta = _parse_version_meta(f["stem"], category=f.get("category", ""))
        ext_low = f["ext"].lower()
        key = (base.lower(), ext_low)

        enriched = dict(f)
        enriched["version_label"] = ver_label
        enriched["_ver_meta"] = ver_meta
        buckets[key].append(enriched)

        if key not in bucket_display_title or len(base) < len(bucket_display_title[key]):
            bucket_display_title[key] = base

    entries: list[dict[str, Any]] = []
    for key, items in buckets.items():
        if len(items) == 1:
            clean_file = dict(items[0])
            clean_file.pop("_ver_meta", None)
            entries.append({"is_stack": False, "file": clean_file})
            continue

        ordered = sorted(items, key=_child_sort_key, reverse=True)
        for child in ordered:
            child.pop("_ver_meta", None)

        total_bytes = sum(x["size_bytes"] for x in ordered)
        latest_mod = max(x["modified_ts"] for x in ordered)
        earliest_cre = min(x["created_ts"] for x in ordered)
        ext = ordered[0]["ext"]
        base_title = bucket_display_title[key]

        entries.append(
            {
                "is_stack": True,
                "title": f"{base_title}{ext}",
                "ext": ext.lower(),
                "count": len(ordered),
                "category": ordered[0]["category"],
                "size_bytes": total_bytes,
                "size_human": format_size(total_bytes),
                "created_ts": earliest_cre,
                "created_str": format_timestamp(earliest_cre),
                "modified_ts": latest_mod,
                "modified_str": format_timestamp(latest_mod),
                "items": ordered,
            }
        )

    entries.sort(key=lambda e: _sort_key_for_item(e, sort_by), reverse=reverse)
    return entries