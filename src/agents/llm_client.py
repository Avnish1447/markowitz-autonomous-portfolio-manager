"""Lightweight event-triggered Gemini httpx client with deterministic fallback."""

from __future__ import annotations

import json
import os
from typing import Any
import httpx


class GeminiClient:
    """
    Minimal HTTP client for Gemini API (`GEMINI_API_KEY`).
    Automatically falls back to deterministic mode when key is absent or network fails.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-2.5-flash",
        timeout_s: float = 6.0,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "").strip()
        self.model = model
        self.timeout_s = timeout_s
        self.calls_made = 0
        self.failures = 0

    @property
    def is_enabled(self) -> bool:
        return bool(self.api_key)

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
        """Call Gemini generateContent and parse JSON; returns None on fallback/error."""
        if not self.is_enabled:
            return None

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        headers = {"x-goog-api-key": self.api_key}
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        try:
            self.calls_made += 1
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
            candidates = data.get("candidates") or []
            parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
            text = parts[0].get("text", "") if parts else ""
            if not text:
                self.failures += 1
                return None
            return json.loads(text)
        except Exception:
            self.failures += 1
            return None
