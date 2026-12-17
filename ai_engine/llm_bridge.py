from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


# ============================================================================
# LLM SERVER SWITCH SLOT (OpenAI-Compatible: LM Studio, Ollama, vLLM, vb.)
# İleride özel sistem promptu, streaming veya tool-calling eklemek için
# sadece bu dosyayı düzenlemen yeterli.
# ============================================================================


@dataclass
class LLMConfig:
    enabled: bool = False
    base_url: str = "http://127.0.0.1:1234/v1"
    model: str = ""
    api_key: str = ""
    timeout_sec: int = 20

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "LLMConfig":
        if not data:
            return cls()
        return cls(
            enabled=bool(data.get("enabled", False)),
            base_url=str(data.get("base_url") or "http://127.0.0.1:1234/v1").rstrip("/"),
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

    Dönüş: (llm_yaniti, hata_mesaji)
    """
    if not config.enabled:
        return None, None

    if not matches:
        return None, None

    # --- SLOT: Context paketini burada istediğin gibi özelleştirebilirsin ---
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

    url = f"{config.base_url}/chat/completions"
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
        text = body["choices"][0]["message"]["content"].strip()
        return text, None
    except urllib.error.URLError as exc:
        return None, f"LLM sunucusuna ulaşılamadı ({exc.reason})"
    except Exception as exc:
        return None, f"LLM yanıt hatası: {exc}"