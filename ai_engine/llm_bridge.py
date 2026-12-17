from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

_DEFAULT_LLM_URL = "http://127.0.0.1:1234/v1"
_MD_LINK_RE = re.compile(r"^\[[^\]]*\]\((https?://[^)\s]+)\)$")


def _clean_base_url(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text:
        return _DEFAULT_LLM_URL
    m = _MD_LINK_RE.match(text)
    if m:
        text = m.group(1)
    return text.rstrip("/")


@dataclass
class LLMConfig:
    enabled: bool = False
    base_url: str = _DEFAULT_LLM_URL
    model: str = ""
    api_key: str = ""
    timeout_sec: int = 20

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "LLMConfig":
        if not data:
            return cls()
        return cls(
            enabled=bool(data.get("enabled", False)),
            base_url=_clean_base_url(data.get("base_url")),
            model=str(data.get("model") or "").strip(),
            api_key=str(data.get("api_key") or "").strip(),
            timeout_sec=int(data.get("timeout_sec") or 20),
        )


def synthesize_with_llm(
    query: str,
    matches: list[dict[str, Any]],
    config: LLMConfig,
) -> tuple[str | None, str | None]:
    """
    Switch açıkken ONNX aramasının bulduğu dosya özetlerini OpenAI-uyumlu
    sunucuya paslar ve kısa bir Türkçe yanıt üretir.
    """
    if not config.enabled or not matches:
        return None, None

    context_lines = []
    for idx, m in enumerate(matches[:6], start=1):
        context_lines.append(
            f"{idx}. {m['name']} ({m['size_human']}, {m['category']}, {m['modified_str']}) -> {m['reason']}"
        )
    context_block = "\n".join(context_lines)

    payload = {
        "model": config.model or "local-model",
        "temperature": 0.2,
        "max_tokens": 220,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Sen PegaStack masaüstü dosya yöneticisinin lokal asistanısın. "
                    "Yalnızca verilen dosya listesine dayanarak kullanıcıya 1-3 cümlelik kısa, "
                    "net Türkçe yanıt ver. Uydurma dosya adı yazma."
                ),
            },
            {
                "role": "user",
                "content": f"Kullanıcı sorgusu: {query}\n\nBulunan dosyalar:\n{context_block}",
            },
        ],
    }

    url = f"{_clean_base_url(config.base_url)}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=config.timeout_sec) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        choices = body.get("choices") if isinstance(body, dict) else None
        if not choices or not isinstance(choices, list):
            return None, "LLM boş yanıt döndürdü"
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        raw_content = message.get("content") if isinstance(message, dict) else None
        text = (raw_content or "").strip() if isinstance(raw_content, str) else ""
        if not text:
            return None, "LLM boş içerik döndürdü"
        return text, None
    except urllib.error.URLError as exc:
        return None, f"LLM sunucusuna ulaşılamadı ({exc.reason})"
    except Exception as exc:
        return None, f"LLM yanıt hatası: {exc}"