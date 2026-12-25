"""Small Gemini client that returns JSON."""
from __future__ import annotations

import asyncio
import json
import re

import httpx

from .config import Settings


class LLMError(RuntimeError):
    pass


class Busy(LLMError):
    """The model is overloaded or its quota is used up: another model may still answer."""


class Gemini:
    def __init__(self, s: Settings, transport: httpx.AsyncBaseTransport | None = None, wait: float = 2, tries: int = 3, patience: int = 6):
        """patience: the longest pause, in seconds, that a request should sit through."""
        self.s, self.transport, self.wait, self.tries, self.patience = s, transport, wait, tries, patience

    @property
    def enabled(self) -> bool:
        return bool(self.s.gemini_api_key)

    async def _post(self, path: str, body: dict) -> dict:
        if not self.enabled:
            raise LLMError("مفتاح Gemini غير مضبوط في ملف .env")
        last = ""
        async with httpx.AsyncClient(timeout=45, transport=self.transport) as c:
            for attempt in range(self.tries):
                try:
                    r = await c.post(f"{self.s.base_url}/models/{path}", json=body, headers={"x-goog-api-key": self.s.gemini_api_key})
                except httpx.TransportError as e:
                    last = type(e).__name__
                    await asyncio.sleep(self.wait / 2)
                    continue
                if r.status_code in (429, 500, 502, 503, 504):
                    last = f"HTTP {r.status_code}"
                    asked = re.search(r'"retryDelay":\s*"(\d+)', r.text)      # free plans say how long to wait
                    if asked and int(asked.group(1)) > self.patience:
                        raise Busy("انتهت الحصة المتاحة للنموذج الآن")
                    await asyncio.sleep(int(asked.group(1)) + 1 if asked and self.wait else self.wait * (attempt + 1))
                    continue
                if r.status_code >= 400:
                    raise LLMError(f"رفض النموذج الطلب (HTTP {r.status_code})")
                return r.json()
        raise Busy(f"تعذّر الوصول إلى النموذج ({last})")

    async def ask(self, model: str, prompt: str, schema: dict) -> dict:
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema}}
        names = [m.strip() for m in model.split(",") if m.strip()]
        for k, name in enumerate(names * 2):
            try:
                out = await self._post(f"{name}:generateContent", body)
            except Busy:
                if k >= len(names) - 1:
                    raise
                continue
            try:
                return json.loads("".join(p.get("text", "") for p in out["candidates"][0]["content"]["parts"] if not p.get("thought")))
            except (KeyError, IndexError, json.JSONDecodeError):
                continue
        raise LLMError("رد النموذج غير مكتمل")
