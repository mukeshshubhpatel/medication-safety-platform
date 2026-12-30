"""Minimal OpenAI calls (embeddings and a JSON chat answer) over plain HTTPS.

Used only for the clinician-facing evidence summary. Nothing here runs unless an
OpenAI API key is configured.
"""
from __future__ import annotations

import json

import httpx

from ..core.config import get_settings

EMBED_DIMENSIONS = 256  # small vectors: enough to rank one label's chunks, cheap to store


def enabled() -> bool:
    return bool(get_settings().openai_api_key)


def _post(path: str, body: dict, timeout: float) -> dict:
    s = get_settings()
    r = httpx.post(f"{s.openai_base_url}{path}", json=body, timeout=timeout,
                   headers={"Authorization": f"Bearer {s.openai_api_key}"})
    if r.status_code >= 400:  # never echo the request (it carries the key in a header only)
        raise RuntimeError(f"OpenAI {path} failed: HTTP {r.status_code} {r.text[:200]}")
    return r.json()


def embed(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    out: list[list[float]] = []
    for i in range(0, len(texts), 96):
        data = _post("/embeddings", {"model": s.openai_embed_model, "input": texts[i:i + 96],
                                     "dimensions": EMBED_DIMENSIONS}, timeout=30)
        out += [[round(x, 5) for x in d["embedding"]] for d in sorted(data["data"], key=lambda d: d["index"])]
    return out


def chat_json(system: str, user: str) -> dict:
    s = get_settings()
    data = _post("/chat/completions", {
        "model": s.openai_chat_model, "temperature": 0, "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }, timeout=45)
    return json.loads(data["choices"][0]["message"]["content"])
