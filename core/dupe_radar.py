from __future__ import annotations

import hashlib
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, ImageStat

from core.scanner import format_size
from core.version_stack import build_stacks

_COPY_NAME_RE = re.compile(r"(?:\(\d+\)|- ?copy|_copy)$", re.IGNORECASE)
_MAX_ASPECT_DIFF_RATIO = 0.15
_MIN_GRAY_STDDEV = 6.0
_MIN_GRAY_RANGE = 16


def _quick_hash(path: str, size_bytes: int) -> str | None:
    """Büyük dosyaları anında elemek için ilk 64KB + son 64KB BLAKE2b özeti."""
    chunk = 65_536
    h = hashlib.blake2b(digest_size=16)
    try:
        with open(path, "rb") as fh:
            h.update(fh.read(chunk))
            if size_bytes > chunk * 2:
                fh.seek(-chunk, os.SEEK_END)
                h.update(fh.read(chunk))
        return h.hexdigest()
    except OSError:
        return None


def _full_hash(path: str) -> str | None:
    h = hashlib.blake2b(digest_size=20)
    try:
        with open(path, "rb") as fh:
            while True:
                buf = fh.read(262_144)
                if not buf:
                    break
                h.update(buf)
        return h.hexdigest()
    except OSError:
        return None


def _flatten_to_grayscale(img: Image.Image) -> Image.Image:
    """Şeffaf görselleri sabit nötr gri arka plana composite edip gri tona çevirir."""
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (
        img.mode == "P" and "transparency" in img.info
    )
    if has_alpha:
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (128, 128, 128, 255))
        return Image.alpha_composite(bg, rgba).convert("L")
    return img.convert("L")


def _compute_dhash(path: str) -> tuple[int, int, int] | None:
    """
    Pillow tabanlı 64-bit perceptual difference hash + (genişlik, yükseklik).
    Tek renk / düşük varyanslı veya dejenere bit dizili görselleri eler.
    """
    try:
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            w, h = img.size
            if w <= 0 or h <= 0:
                return None

            gray_full = _flatten_to_grayscale(img)
            sample = gray_full.resize((24, 24), Image.Resampling.BILINEAR)
            lo, hi = sample.getextrema()
            if (hi - lo) < _MIN_GRAY_RANGE:
                return None
            stat = ImageStat.Stat(sample)
            if stat.stddev[0] < _MIN_GRAY_STDDEV:
                return None

            gray = gray_full.resize((9, 8), Image.Resampling.LANCZOS)
            pixels = list(gray.getdata())

        bits = 0
        for row in range(8):
            offset = row * 9
            for col in range(8):
                bits = (bits << 1) | (1 if pixels[offset + col] > pixels[offset + col + 1] else 0)

        ones = bits.bit_count()
        if ones <= 3 or ones >= 61:
            return None

        return bits, w, h
    except Exception:
        return None


def _aspect_ratio_compatible(w1: int, h1: int, w2: int, h2: int) -> bool:
    ar1 = w1 / float(h1)
    ar2 = w2 / float(h2)
    denom = max(ar1, ar2)
    if denom <= 0:
        return False
    return abs(ar1 - ar2) / denom <= _MAX_ASPECT_DIFF_RATIO


def _exact_keep_sort_key(f: dict[str, Any]) -> tuple[int, float, int]:
    """Kopya olmayan temiz isimli ve en güncel dosyayı ilk sıraya (tutulacak) alır."""
    is_copy_name = 1 if _COPY_NAME_RE.search(f["stem"]) else 0
    return (is_copy_name, -f["modified_ts"], len(f["name"]))


def scan_duplicates(
    files: list[dict[str, Any]],
    max_hamming: int = 8,
) -> dict[str, Any]:
    """
    1) Birebir aynı dosyaları (boyut -> hızlı hash -> tam BLAKE2b) gruplar.
    2) Görsel olarak çok benzeyen (en-boy uyumlu + complete-linkage dHash <= max_hamming)
       görselleri gruplar; birebir kopya gruplarından yalnızca keep_path temsilcisini tarar.
    """
    # --- 1. BİREBİR KOPYALAR ---
    by_size: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for f in files:
        if f["size_bytes"] > 0:
            by_size[f["size_bytes"]].append(f)

    exact_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for size_bytes, group in by_size.items():
        if len(group) < 2:
            continue
        by_quick: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for f in group:
            qh = _quick_hash(f["path"], size_bytes)
            if qh:
                by_quick[qh].append(f)

        for q_group in by_quick.values():
            if len(q_group) < 2:
                continue
            for f in q_group:
                fh = _full_hash(f["path"])
                if fh:
                    exact_buckets[fh].append(f)

    exact_groups: list[dict[str, Any]] = []
    exact_trash_keys: set[str] = set()
    exact_reclaimable = 0

    for digest, items in exact_buckets.items():
        if len(items) < 2:
            continue
        ordered = sorted(items, key=_exact_keep_sort_key)
        waste = sum(x["size_bytes"] for x in ordered[1:])
        exact_reclaimable += waste
        trash_list = [x["path"] for x in ordered[1:]]
        for tp in trash_list:
            exact_trash_keys.add(os.path.normcase(tp))

        exact_groups.append(
            {
                "id": digest[:10],
                "kind": "exact",
                "count": len(ordered),
                "size_bytes": ordered[0]["size_bytes"],
                "size_human": ordered[0]["size_human"],
                "reclaimable_bytes": waste,
                "reclaimable_human": format_size(waste),
                "keep_path": ordered[0]["path"],
                "trash_paths": trash_list,
                "items": ordered,
            }
        )

    exact_groups.sort(key=lambda g: g["reclaimable_bytes"], reverse=True)

    # --- 2. BENZER GÖRSELLER (dHash + Aspect Ratio + Complete-Linkage) ---
    img_records: list[tuple[dict[str, Any], int, int, int]] = []
    for f in files:
        if not f.get("is_image") or f.get("ext", "").lower() == ".svg":
            continue
        # Birebir kopya grubundaki ikincil kopyaları görsel taramaya sokma (sadece keep_path girer)
        if os.path.normcase(f["path"]) in exact_trash_keys:
            continue
        res = _compute_dhash(f["path"])
        if res is not None:
            bits, w, h = res
            img_records.append((f, bits, w, h))

    n = len(img_records)
    adj: dict[int, set[int]] = defaultdict(set)
    pair_dists: dict[tuple[int, int], int] = {}

    for i in range(n):
        _, h1, w1, ht1 = img_records[i]
        for j in range(i + 1, n):
            _, h2, w2, ht2 = img_records[j]
            if not _aspect_ratio_compatible(w1, ht1, w2, ht2):
                continue
            dist = (h1 ^ h2).bit_count()
            if dist <= max_hamming:
                adj[i].add(j)
                adj[j].add(i)
                pair_dists[(i, j)] = dist

    # Complete-linkage (clique) kümeleme: gruptaki her çift <= max_hamming olmalı
    candidates = sorted(
        [i for i in range(n) if adj[i]],
        key=lambda i: (-len(adj[i]), -(img_records[i][2] * img_records[i][3]), -img_records[i][0]["size_bytes"]),
    )
    assigned: set[int] = set()
    clusters: list[list[int]] = []

    for seed in candidates:
        if seed in assigned:
            continue
        cluster = [seed]
        neighbors = sorted(
            [nb for nb in adj[seed] if nb not in assigned],
            key=lambda nb: (
                pair_dists[(min(seed, nb), max(seed, nb))],
                -(img_records[nb][2] * img_records[nb][3]),
            ),
        )
        for nb in neighbors:
            if all(nb in adj[member] for member in cluster):
                cluster.append(nb)

        if len(cluster) >= 2:
            assigned.update(cluster)
            clusters.append(cluster)

    visual_groups: list[dict[str, Any]] = []
    visual_reclaimable = 0

    for indices in clusters:
        enriched = []
        for idx in indices:
            f, _, w, h = img_records[idx]
            copy_item = dict(f)
            copy_item["width"] = w
            copy_item["height"] = h
            copy_item["pixels"] = w * h
            enriched.append(copy_item)

        # En yüksek çözünürlük, sonra en büyük boyut, sonra en yeni tarih tutulur
        enriched.sort(key=lambda x: (-x["pixels"], -x["size_bytes"], -x["modified_ts"]))
        waste = sum(x["size_bytes"] for x in enriched[1:])
        visual_reclaimable += waste

        # Grup içi tüm çiftlerin gerçek ortalama mesafesi
        dists = [
            pair_dists[(min(a, b), max(a, b))]
            for i_a, a in enumerate(indices)
            for b in indices[i_a + 1 :]
        ]
        avg_dist = sum(dists) / len(dists) if dists else 0.0
        sim_pct = max(50, min(99, int((1.0 - avg_dist / 64.0) * 100)))

        visual_groups.append(
            {
                "id": f"vis_{indices[0]}",
                "kind": "visual",
                "similarity_pct": sim_pct,
                "count": len(enriched),
                "reclaimable_bytes": waste,
                "reclaimable_human": format_size(waste),
                "keep_path": enriched[0]["path"],
                "trash_paths": [x["path"] for x in enriched[1:]],
                "items": enriched,
            }
        )

    visual_groups.sort(key=lambda g: g["reclaimable_bytes"], reverse=True)

    return {
        "exact_groups": exact_groups,
        "visual_groups": visual_groups,
        "exact_reclaimable_bytes": exact_reclaimable,
        "exact_reclaimable_human": format_size(exact_reclaimable),
        "visual_reclaimable_bytes": visual_reclaimable,
        "visual_reclaimable_human": format_size(visual_reclaimable),
        "total_reclaimable_human": format_size(exact_reclaimable + visual_reclaimable),
    }


def build_stack_prune_plan(
    files: list[dict[str, Any]],
    stack_id: str | None = None,
) -> dict[str, Any]:
    """Versiyon gruplarında yalnızca en güncel sürümü bırakıp eskileri listeler."""
    stacks = build_stacks(files)
    groups: list[dict[str, Any]] = []
    trash_paths: list[str] = []
    total_waste = 0

    for s in stacks:
        if not s["is_stack"]:
            continue
        sid = f"{s['title'].lower()}__{s['ext']}"
        if stack_id is not None and sid != stack_id:
            continue
        keep = s["items"][0]
        olds = s["items"][1:]
        if not olds:
            continue
        waste = sum(x["size_bytes"] for x in olds)
        total_waste += waste
        old_paths = [x["path"] for x in olds]
        trash_paths.extend(old_paths)
        groups.append(
            {
                "stack_id": sid,
                "title": s["title"],
                "keep_name": keep["name"],
                "keep_path": keep["path"],
                "old_count": len(olds),
                "reclaimable_bytes": waste,
                "reclaimable_human": format_size(waste),
                "trash_paths": old_paths,
            }
        )

    return {
        "groups": groups,
        "trash_paths": trash_paths,
        "count": len(trash_paths),
        "reclaimable_bytes": total_waste,
        "reclaimable_human": format_size(total_waste),
    }


def _folder_size_safe(folder_path: Path, max_entries: int = 25_000) -> tuple[int, int, bool]:
    """Alt klasör boyutunu hızlı ve döngü/izin korumalı şekilde hesaplar."""
    total_bytes = 0
    file_count = 0
    visited = 0
    partial = False
    stack = [folder_path]

    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    visited += 1
                    if visited > max_entries:
                        partial = True
                        return total_bytes, file_count, partial
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total_bytes += entry.stat(follow_symlinks=False).st_size
                            file_count += 1
                    except OSError:
                        continue
        except OSError:
            continue

    return total_bytes, file_count, partial


def scan_disk_xray(
    target_dir: Path,
    folders: list[dict[str, Any]],
    files: list[dict[str, Any]],
    limit: int = 40,
) -> dict[str, Any]:
    """Aktif klasördeki alt klasörlerin ve dosyaların alan dağılımını çıkarır."""
    entries: list[dict[str, Any]] = []

    for d in folders:
        size_b, f_count, partial = _folder_size_safe(Path(d["path"]))
        entries.append(
            {
                "name": d["name"],
                "path": d["path"],
                "is_dir": True,
                "category": "Klasör",
                "size_bytes": size_b,
                "size_human": format_size(size_b) + ("+" if partial else ""),
                "file_count": f_count,
                "partial": partial,
            }
        )

    for f in files:
        entries.append(
            {
                "name": f["name"],
                "path": f["path"],
                "is_dir": False,
                "category": f["category"],
                "size_bytes": f["size_bytes"],
                "size_human": f["size_human"],
                "file_count": 1,
                "partial": False,
            }
        )

    entries.sort(key=lambda x: x["size_bytes"], reverse=True)
    total_bytes = sum(x["size_bytes"] for x in entries)
    top_entries = entries[:limit]

    for item in top_entries:
        item["percent"] = round((item["size_bytes"] / total_bytes) * 100.0, 1) if total_bytes > 0 else 0.0

    return {
        "target_dir": str(target_dir),
        "total_bytes": total_bytes,
        "total_human": format_size(total_bytes),
        "item_count": len(entries),
        "items": top_entries,
    }