"""One real model call, with the provider's own token accounting.

Standard library only. The key comes from GEMINI_API_KEY, or from the file named
by GEMINI_KEY_FILE, so nothing secret lives in this repo.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")


def _key() -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key.strip()
    path = os.environ.get("GEMINI_KEY_FILE")
    if path and Path(path).exists():
        return Path(path).read_text().strip()
    raise RuntimeError("no Gemini key: set GEMINI_API_KEY or GEMINI_KEY_FILE")


def ask(prompt: str, model: str = DEFAULT_MODEL, json_out: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0},
    }
    if json_out:
        body["generationConfig"]["responseMimeType"] = "application/json"
    payload = json.dumps(body).encode()
    last: Exception | None = None
    data: dict[str, Any] = {}
    for attempt in range(3):
        req = urllib.request.Request(
            API.format(model=model, key=_key()),
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read())
            break
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (429, 500, 502, 503, 504):
                time.sleep(2 + attempt * 3)
                continue
            raise
    else:
        raise RuntimeError(f"model call failed after retries: {last}")
    usage = data.get("usageMetadata", {}) or {}
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError):
        text = ""
    return {
        "text": text,
        "input_tokens": usage.get("promptTokenCount") or 0,
        "output_tokens": usage.get("candidatesTokenCount") or 0,
        "total_tokens": usage.get("totalTokenCount") or 0,
        "model": model,
    }
