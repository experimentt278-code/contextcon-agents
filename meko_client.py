"""Minimal MCP client for Meko's context engine.

Speaks JSON-RPC over the streamable-HTTP transport at https://mcp.mekodata.ai/mcp.
No third-party dependencies: urllib only, so the repo runs anywhere.
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any


def _load_env(path: str = ".env") -> None:
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


class MekoMCP:
    def __init__(self, url: str | None = None, api_key: str | None = None) -> None:
        _load_env()
        self.url = url or os.environ["MEKO_MCP_URL"]
        self.api_key = api_key or os.environ["MEKO_API_KEY"]
        self._session_id: str | None = None
        self._next_id = 0

    # -- transport ---------------------------------------------------------
    def _post(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        body = json.dumps(payload).encode()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.api_key}",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=60) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self._session_id = sid
            raw = resp.read().decode()
            ctype = resp.headers.get("Content-Type", "")
        if not raw.strip():
            return None
        if "text/event-stream" in ctype:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    chunk = line[5:].strip()
                    if chunk and chunk != "[DONE]":
                        return json.loads(chunk)
            return None
        return json.loads(raw)

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        self._next_id += 1
        out = self._post({"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params or {}})
        if out is None:
            return None
        if "error" in out:
            raise RuntimeError(f"{method} failed: {out['error']}")
        return out.get("result")

    # -- protocol ----------------------------------------------------------
    def initialize(self) -> dict[str, Any]:
        res = self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "contextcon-agents", "version": "0.1.0"},
            },
        )
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        return res or {}

    def tools(self) -> list[dict[str, Any]]:
        return (self._rpc("tools/list") or {}).get("tools", [])

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        res = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if res is None:
            return None
        if res.get("isError"):
            raise RuntimeError(f"{name} returned an error: {res}")
        out = []
        for item in res.get("content", []):
            if item.get("type") == "text":
                text = item.get("text", "")
                try:
                    out.append(json.loads(text))
                except json.JSONDecodeError:
                    out.append(text)
            else:
                out.append(item)
        return out[0] if len(out) == 1 else out
