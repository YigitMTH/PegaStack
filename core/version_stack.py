from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from natsort import natsort_keygen, natsorted

from core.scanner import format_size, format_timestamp, scan_directory

_natsort_key = natsort_keygen()

# Sonda yer alan kopya ekleri: " (1)", " (2)", " - Copy", "_copy"
COPY_SUFFIX_RE = re.compile(r"(?:\s*\(\d+\)|\s*-\s*copy|\s*_copy)+$", re.IGNORECASE)

# Tarih/saat damgaları: "-2026-12-17_12-46", "_2026-12-17"
TIMESTAMP_RE = re.compile(
    r"[\s._-]+(?:19|20)\d{2}[-._]\d{2}[-._]\d{2}(?:[T\s._-]+\d{2}[-._]\d{2}(?:[-._]\d{2})?)?$",
    re.IGNORECASE,
)

# Versiyon kalıpları: "_v1.2.3", "-1.2.1", " v2.0-beta"
VERSION_RE = re.compile(
    r"[\s._-]*(?:v|ver|version|rev|r)?\d+(?:\.\d+){1,3}(?:[-._]?(?:alpha|beta|rc|dev|final|fix|hotfix)\d*)?$",
    re.IGNORECASE,
)

# Tek haneli açık versiyonlar: "_v2", "-v10"
SHORT_VERSION_RE = re.compile(r"[\s._-]+v\d+$", re.IGNORECASE)


def extract_base_and_version(stem: str) -> tuple[str, str]:
    """Dosya adından versiyon, tarih damgası veya kopya eklerini ayırır."""
    working = stem.strip()
    extracted_parts: list[str] = []

    copy_match = COPY_SUFFIX_RE.search(working)
    if copy_match:
        extracted_parts.insert(0, copy_match.group(0).strip())
        working = working[: copy_match.start()].strip()

    ts_match = TIMESTAMP_RE.search(working)
    if ts_match:
        extracted_parts.insert(0, ts_match.group(0).strip(" ._-"))
        working = working[: ts_match.start()].strip(" ._-")
    else:
        ver_match = VERSION_RE.search(working) or SHORT_VERSION_RE.search(working)
        if ver_match:
            extracted_parts.insert(0, ver_match.group(0).strip(" ._-"))
            working = working[: ver_match.start()].strip(" ._-")

    base_name = working if working else stem
    version_label = " ".join(extracted_parts) if extracted_parts else "base"
    return base_name, version_label


def _child_sort_key(item: dict[str, Any]) -> tuple[int, Any, float]:
    """Yığın içinde versiyon/tarih > (1)/(2) kopya > base sırasını korur."""
    label = item["version_label"]
    if label == "base":
        rank = 0
    elif COPY_SUFFIX_RE.fullmatch(label):
        rank = 1
    else:
        rank = 2
    return (rank, _natsort_key(label.lower()), item["modified_ts"])


def _sort_key_for_item(item: dict[str, Any], sort_by: str) -> Any:
    if sort_by == "name":
        return item["title"].lower()
    if sort_by == "size":
        return item["size_bytes"]
    if sort_by == "created":
        return item["created_ts"]
    if sort_by == "type":
        return (item["category"].lower(), item["ext"].lower(), item["title"].lower())
    return item["modified_ts"]


def build_stacks(
    files: list[dict[str, Any]],
    sort_by: str = "modified",
    reverse: bool = True,
    category_filter: str | None = None,
) -> list[dict[str, Any]]:
    """
    Dosya listesini versiyon gruplarına ayırır ve seçilen File Explorer presetine göre sıralar.
    sort_by seçenekleri: 'modified', 'created', 'name', 'size', 'type'
    """
    if category_filter and category_filter != "All":
        files = [f for f in files if f["category"] == category_filter]

    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for f in files:
        base_name, version_label = extract_base_and_version(f["stem"])
        enriched = {**f, "base_name": base_name, "version_label": version_label}
        group_key = (base_name.lower(), f["ext"].lower())
        groups[group_key].append(enriched)

    output: list[dict[str, Any]] = []

    for (_, ext), items in groups.items():
        if len(items) == 1:
            single = items[0]
            output.append(
                {
                    "is_stack": False,
                    "title": single["name"],
                    "ext": ext,
                    "category": single["category"],
                    "size_bytes": single["size_bytes"],
                    "size_human": single["size_human"],
                    "created_ts": single["created_ts"],
                    "created_str": single["created_str"],
                    "modified_ts": single["modified_ts"],
                    "modified_str": single["modified_str"],
                    "count": 1,
                    "file": single,
                    "items": [single],
                }
            )
        else:
            ordered_items = sorted(items, key=_child_sort_key, reverse=True)
            total_size = sum(x["size_bytes"] for x in ordered_items)
            latest_mod = max(x["modified_ts"] for x in ordered_items)
            earliest_created = min(x["created_ts"] for x in ordered_items)
            display_title = f"{ordered_items[0]['base_name']}{ext}"

            output.append(
                {
                    "is_stack": True,
                    "title": display_title,
                    "ext": ext,
                    "category": ordered_items[0]["category"],
                    "size_bytes": total_size,
                    "size_human": format_size(total_size),
                    "created_ts": earliest_created,
                    "created_str": format_timestamp(earliest_created),
                    "modified_ts": latest_mod,
                    "modified_str": format_timestamp(latest_mod),
                    "count": len(ordered_items),
                    "file": None,
                    "items": ordered_items,
                }
            )

    if sort_by == "name":
        return natsorted(output, key=lambda x: _sort_key_for_item(x, "name"), reverse=reverse)

    return sorted(output, key=lambda x: _sort_key_for_item(x, sort_by), reverse=reverse)


if __name__ == "__main__":
    scanned = scan_directory()
    stacks = build_stacks(scanned, sort_by="modified", reverse=True)
    stack_count = sum(1 for s in stacks if s["is_stack"])
    print(f"Toplam dosya: {len(scanned)} | Görünen satır: {len(stacks)} | Versiyon grubu: {stack_count}\n")
    for entry in stacks[:15]:
        if entry["is_stack"]:
            print(f"[STACK x{entry['count']}] {entry['title']} ({entry['size_human']})")
            for child in entry["items"]:
                print(f"    └─ {child['version_label']} | {child['name']} ({child['size_human']})")
        else:
            print(f"[FILE]       {entry['title']} ({entry['size_human']}) - {entry['modified_str']}")