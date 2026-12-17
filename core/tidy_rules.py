from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from core.actions import _unique_destination
from core.scanner import format_size

DEFAULT_RULES_DOC: dict[str, Any] = {
    "version": 1,
    "rules": [
        {
            "id": "images",
            "name": "Görselleri Topla",
            "enabled": True,
            "match": {
                "categories": ["Images"],
                "extensions": [],
                "name_contains": [],
                "regex": "",
                "min_size_mb": None,
                "max_size_mb": None,
            },
            "destination": "Görseller",
        },
        {
            "id": "archives",
            "name": "Arşivleri Topla",
            "enabled": True,
            "match": {
                "categories": ["Archives"],
                "extensions": [],
                "name_contains": [],
                "regex": "",
                "min_size_mb": None,
                "max_size_mb": None,
            },
            "destination": "Arşivler",
        },
        {
            "id": "documents",
            "name": "Belgeleri Topla",
            "enabled": True,
            "match": {
                "categories": ["Documents"],
                "extensions": [],
                "name_contains": [],
                "regex": "",
                "min_size_mb": None,
                "max_size_mb": None,
            },
            "destination": "Belgeler",
        },
        {
            "id": "installers",
            "name": "Kurulum Dosyaları",
            "enabled": True,
            "match": {
                "categories": ["Installers"],
                "extensions": [],
                "name_contains": [],
                "regex": "",
                "min_size_mb": None,
                "max_size_mb": None,
            },
            "destination": "Kurulumlar",
        },
    ],
}


def _cache_dir() -> Path:
    d = Path.home() / ".pegastack_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_rules_file_path() -> Path:
    return _cache_dir() / "tidy_rules.json"


def _get_undo_file_path() -> Path:
    return _cache_dir() / "last_tidy_undo.json"


def _parse_optional_mb(val: Any) -> tuple[bool, float | None]:
    if val is None or val == "":
        return True, None
    if isinstance(val, bool):
        return False, None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return False, None
    if num < 0:
        return False, None
    return True, num


def load_rules_doc() -> dict[str, Any]:
    path = get_rules_file_path()
    if not path.exists():
        save_rules_doc(DEFAULT_RULES_DOC)
        return json.loads(json.dumps(DEFAULT_RULES_DOC))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("rules"), list):
            return data
    except Exception:
        pass
    return json.loads(json.dumps(DEFAULT_RULES_DOC))


def save_rules_doc(doc: dict[str, Any]) -> tuple[bool, str | None]:
    if not isinstance(doc, dict) or not isinstance(doc.get("rules"), list):
        return False, "JSON kökünde 'rules' dizisi bulunmalıdır."

    for idx, rule in enumerate(doc["rules"]):
        if not isinstance(rule, dict):
            return False, f"Kural #{idx + 1} geçerli bir nesne değil."
        if not str(rule.get("destination") or "").strip():
            return False, f"Kural #{idx + 1} için 'destination' alanı zorunlu."

        match_cfg = rule.get("match")
        if match_cfg is not None and not isinstance(match_cfg, dict):
            return False, f"Kural #{idx + 1} için 'match' bir nesne olmalıdır."

        if isinstance(match_cfg, dict):
            regex_str = str(match_cfg.get("regex") or "").strip()
            if regex_str:
                try:
                    re.compile(regex_str)
                except re.error as exc:
                    return False, f"Kural #{idx + 1} regex hatası: {exc}"

            ok_min, min_val = _parse_optional_mb(match_cfg.get("min_size_mb"))
            if not ok_min:
                return False, f"Kural #{idx + 1} 'min_size_mb' sıfır veya pozitif bir sayı olmalıdır."

            ok_max, max_val = _parse_optional_mb(match_cfg.get("max_size_mb"))
            if not ok_max:
                return False, f"Kural #{idx + 1} 'max_size_mb' sıfır veya pozitif bir sayı olmalıdır."

            if min_val is not None and max_val is not None and min_val > max_val:
                return False, f"Kural #{idx + 1} 'min_size_mb', 'max_size_mb' değerinden büyük olamaz."

    get_rules_file_path().write_text(
        json.dumps(doc, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return True, None


def _matches_rule(file_info: dict[str, Any], match_cfg: dict[str, Any]) -> bool:
    if not isinstance(match_cfg, dict):
        return False

    cats = [str(c).lower() for c in (match_cfg.get("categories") or []) if str(c).strip()]
    exts = [
        (str(e).lower() if str(e).startswith(".") else f".{str(e).lower()}")
        for e in (match_cfg.get("extensions") or [])
        if str(e).strip()
    ]
    contains = [str(s).lower() for s in (match_cfg.get("name_contains") or []) if str(s).strip()]
    regex_str = str(match_cfg.get("regex") or "").strip()

    ok_min, min_mb = _parse_optional_mb(match_cfg.get("min_size_mb"))
    ok_max, max_mb = _parse_optional_mb(match_cfg.get("max_size_mb"))
    if not ok_min or not ok_max:
        return False

    if not any([cats, exts, contains, regex_str, min_mb is not None, max_mb is not None]):
        return False

    if cats and file_info["category"].lower() not in cats:
        return False
    if exts and file_info["ext"].lower() not in exts:
        return False
    if contains:
        low_name = file_info["name"].lower()
        if not any(part in low_name for part in contains):
            return False
    if regex_str:
        try:
            if not re.search(regex_str, file_info["name"], re.IGNORECASE):
                return False
        except re.error:
            return False

    size_mb = file_info["size_bytes"] / (1024 * 1024)
    if min_mb is not None and size_mb < min_mb:
        return False
    if max_mb is not None and size_mb > max_mb:
        return False

    return True


def preview_tidy_plan(
    target_dir: Path,
    files: list[dict[str, Any]],
    rules_doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    doc = rules_doc if rules_doc is not None else load_rules_doc()
    rules = [r for r in doc.get("rules", []) if r.get("enabled", True)]

    moves: list[dict[str, Any]] = []
    by_dest: dict[str, int] = {}

    for f in files:
        if f.get("category") == "Downloading":
            continue
        for rule in rules:
            if _matches_rule(f, rule.get("match") or {}):
                raw_dest = str(rule.get("destination") or "").strip()
                dest_path = Path(raw_dest).expanduser()
                if not dest_path.is_absolute():
                    dest_path = target_dir / dest_path
                try:
                    if Path(f["path"]).parent.resolve() == dest_path.resolve():
                        break
                except OSError:
                    pass

                moves.append(
                    {
                        "name": f["name"],
                        "src": f["path"],
                        "dest_dir": str(dest_path),
                        "dest_label": raw_dest,
                        "rule_name": str(rule.get("name") or rule.get("id") or "Kural"),
                        "size_bytes": f["size_bytes"],
                        "size_human": f["size_human"],
                    }
                )
                by_dest[raw_dest] = by_dest.get(raw_dest, 0) + 1
                break

    total_bytes = sum(m["size_bytes"] for m in moves)
    return {
        "count": len(moves),
        "total_size_human": format_size(total_bytes),
        "summary_by_dest": by_dest,
        "moves": moves,
        "has_undo": _has_undo_history(),
    }


def apply_tidy_plan(moves: list[dict[str, Any]]) -> dict[str, Any]:
    if not moves:
        return {"ok": False, "count": 0, "error": "Uygulanacak taşınma işlemi yok."}

    executed: list[dict[str, str]] = []
    created_dirs: list[str] = []
    errors: list[str] = []

    for m in moves:
        src = Path(m["src"])
        dst_dir = Path(m["dest_dir"])
        if not src.exists():
            continue
        try:
            if not dst_dir.exists():
                dst_dir.mkdir(parents=True, exist_ok=True)
                created_dirs.append(str(dst_dir))
            target = _unique_destination(dst_dir, src.name)
            shutil.move(str(src), str(target))
            executed.append({"src": str(src), "dst": str(target)})
        except OSError as exc:
            errors.append(f"{src.name}: {exc}")

    if executed:
        _get_undo_file_path().write_text(
            json.dumps({"moves": executed, "created_dirs": created_dirs}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "ok": len(executed) > 0,
        "count": len(executed),
        "errors": errors,
        "has_undo": _has_undo_history(),
    }


def _has_undo_history() -> bool:
    p = _get_undo_file_path()
    if not p.exists():
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return bool(data.get("moves"))
    except Exception:
        return False


def undo_last_tidy() -> dict[str, Any]:
    undo_file = _get_undo_file_path()
    if not undo_file.exists():
        return {"ok": False, "count": 0, "error": "Geri alınacak bir düzenleme geçmişi yok.", "has_undo": False}

    try:
        data = json.loads(undo_file.read_text(encoding="utf-8"))
    except Exception:
        return {"ok": False, "count": 0, "error": "Geri alma kaydı okunamadı.", "has_undo": True}

    moves = data.get("moves") or []
    created_dirs = data.get("created_dirs") or []
    restored = 0
    remaining: list[dict[str, str]] = []
    errors: list[str] = []

    for item in reversed(moves):
        dst = Path(item["dst"])
        orig_src = Path(item["src"])
        if not dst.exists():
            continue
        try:
            orig_src.parent.mkdir(parents=True, exist_ok=True)
            target = orig_src if not orig_src.exists() else _unique_destination(orig_src.parent, orig_src.name)
            shutil.move(str(dst), str(target))
            restored += 1
        except OSError as exc:
            errors.append(f"{dst.name}: {exc}")
            remaining.append(item)

    # Boş kalan otomatik oluşturulmuş klasörleri nazikçe temizle
    for d_str in reversed(created_dirs):
        d = Path(d_str)
        try:
            if d.exists() and d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        except OSError:
            pass

    # Kilitli/hata veren dosyalar varsa geri alma kaydını koru (ikinci deneme şansı)
    if remaining:
        remaining.reverse()
        undo_file.write_text(
            json.dumps({"moves": remaining, "created_dirs": created_dirs}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        has_undo = True
    elif restored > 0 or not errors:
        undo_file.unlink(missing_ok=True)
        has_undo = False
    else:
        has_undo = True

    return {
        "ok": restored > 0,
        "count": restored,
        "errors": errors,
        "error": errors[0] if (restored == 0 and errors) else None,
        "has_undo": has_undo,
    }