from __future__ import annotations

import base64
import json
import re
import sqlite3
from typing import Any
import numpy as np
from openai import OpenAI
from app.config import get_provider_chain, get_runtime_settings


def scrub_pii_from_text(text: str, patient: dict[str, Any] | None = None) -> str:
    """Strips direct non-clinical identifiers (names, phone numbers, emails) before cloud LLM calls."""
    if not text:
        return ""
    cleaned = text
    if patient:
        names_to_strip: list[str] = []
        raw_name = (patient.get("name") or "").strip()
        if raw_name:
            names_to_strip.append(raw_name)
            # Also strip name before parentheses e.g. "Patient Name (Nickname)"
            base_part = re.sub(r"\(.*?\)", "", raw_name).strip()
            if len(base_part) >= 3:
                names_to_strip.append(base_part)
        ec = patient.get("emergency_contact") or {}
        if isinstance(ec, dict):
            if ec.get("name"):
                names_to_strip.append(str(ec["name"]).strip())
            if ec.get("phone"):
                names_to_strip.append(str(ec["phone"]).strip())
        for token in sorted(set(names_to_strip), key=len, reverse=True):
            if len(token) >= 3:
                cleaned = re.sub(re.escape(token), "[REDACTED_ID]", cleaned, flags=re.IGNORECASE)

    # Strip emails and phone numbers while preserving ISO clinical dates (YYYY-MM-DD)
    cleaned = re.sub(r"\b[\w\.-]+@[\w\.-]+\.\w+\b", "[REDACTED_EMAIL]", cleaned)

    def _mask_phone(match: re.Match) -> str:
        val = match.group(0).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
            return val
        return "[REDACTED_PHONE]"

    cleaned = re.sub(r"(?<!\w)(\+?\d[\d\-\s]{8,16}\d)(?!\w)", _mask_phone, cleaned)
    return cleaned


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {"result": parsed}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return {}


def _is_fatal_provider_error(exc: Exception) -> bool:
    """Detect billing/quota/auth/outage errors where we should immediately fail over to the next provider."""
    msg = str(exc).lower()
    return any(
        sig in msg
        for sig in (
            "401", "402", "403", "429", "500", "502", "503", "504",
            "insufficient_quota", "quota", "billing", "rate limit",
            "invalid_api_key", "authentication", "timeout", "connection",
        )
    )


class OpenAIService:
    """Multi-provider OpenAI-compatible client with automatic failover:
    OpenAI (Primary) -> Google Gemini (Free Tier) -> Groq (Free Tier) -> xAI Grok -> Deterministic Fallback.
    """

    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        self.conn = conn
        self.last_provider: str = ""
        self.last_error: str = ""

    def _settings(self) -> dict[str, Any]:
        if self.conn is not None:
            return get_runtime_settings(self.conn)
        from app.config import DEFAULT_SETTINGS
        return dict(DEFAULT_SETTINGS)

    def _providers(self) -> list[dict[str, str]]:
        return get_provider_chain(self._settings())

    def is_configured(self) -> bool:
        return bool(self._providers())

    def _make_client(self, spec: dict[str, str]) -> OpenAI:
        return OpenAI(api_key=spec["api_key"], base_url=spec["base_url"], timeout=25.0)

    def _completion_kwargs(self, model: str, temperature: float | None = None, fast_reasoning: bool = False) -> dict[str, Any]:
        """Handle GPT-5 reasoning model parameter rules cleanly (GPT-5 models reject non-default temperature)."""
        kw: dict[str, Any] = {"model": model}
        is_gpt5 = model.lower().startswith("gpt-5") or model.lower().startswith("o1") or model.lower().startswith("o3")
        if is_gpt5:
            if fast_reasoning:
                kw["reasoning_effort"] = "low"
        elif temperature is not None:
            kw["temperature"] = temperature
        return kw

    def test_connection(self) -> dict[str, Any]:
        providers = self._providers()
        if not providers:
            return {
                "ok": False,
                "message": "No LLM API key configured (set OPENAI_API_KEY, GEMINI_API_KEY, GROQ_API_KEY, or XAI_API_KEY in backend/.env).",
            }
        errors: list[str] = []
        for spec in providers:
            model = spec["router_model"]
            try:
                client = self._make_client(spec)
                kw = self._completion_kwargs(model, temperature=0, fast_reasoning=True)
                resp = client.chat.completions.create(
                    **kw,
                    messages=[{"role": "user", "content": "Reply with OK."}],
                )
                reply = (resp.choices[0].message.content or "").strip()
                self.last_provider = spec["name"]
                return {
                    "ok": True,
                    "provider": spec["name"],
                    "model": model,
                    "failover_used": spec["name"] != providers[0]["name"],
                    "configured_providers": [p["name"] for p in providers],
                    "message": f"Connected via {spec['name'].upper()} ({model}): {reply}",
                }
            except Exception as exc:
                errors.append(f"{spec['name']}: {exc}")
        return {
            "ok": False,
            "configured_providers": [p["name"] for p in providers],
            "message": "All configured providers failed: " + " | ".join(errors),
        }

    def embed_texts(
        self, texts: list[str], patient: dict[str, Any] | None = None
    ) -> tuple[list[np.ndarray], str]:
        settings = self._settings()
        default_model = settings.get("embedding_model", "text-embedding-3-small")
        providers = self._providers()
        if not providers or not texts:
            return [], default_model
        safe_texts = [scrub_pii_from_text(t, patient) for t in texts]
        for spec in providers:
            model = spec.get("embedding_model") or ""
            if not model:
                continue
            try:
                client = self._make_client(spec)
                resp = client.embeddings.create(model=model, input=safe_texts)
                vecs = [np.array(item.embedding, dtype=np.float32) for item in resp.data]
                if vecs:
                    self.last_provider = spec["name"]
                    return vecs, model
            except Exception as exc:
                self.last_error = f"{spec['name']}: {exc}"
                continue
        return [], default_model

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model_role: str = "chat",
        patient: dict[str, Any] | None = None,
        temperature: float = 0.2,
    ) -> dict[str, Any] | None:
        providers = self._providers()
        if not providers:
            return None
        safe_user = scrub_pii_from_text(user_prompt, patient)

        for spec in providers:
            if model_role == "spell":
                # Ultra-fast, low-cost/free model ONLY for tough spelling disambiguation against local catalog
                model = "gpt-4o-mini" if spec["name"] == "openai" else spec["router_model"]
            elif model_role == "router":
                model = spec["router_model"]
            else:
                model = spec["chat_model"]
            fast_mode = model_role in {"router", "voice", "spell"}
            client = self._make_client(spec)
            try:
                kw = self._completion_kwargs(model, temperature=temperature, fast_reasoning=fast_mode)
                resp = client.chat.completions.create(
                    **kw,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": safe_user},
                    ],
                    response_format={"type": "json_object"},
                )
                parsed = _extract_json_object(resp.choices[0].message.content or "")
                if parsed:
                    self.last_provider = spec["name"]
                    return parsed
            except Exception as exc:
                self.last_error = f"{spec['name']}: {exc}"
                if _is_fatal_provider_error(exc):
                    # Quota exhausted, billing error, auth error, or outage -> immediately try next backup provider
                    continue
                # Non-fatal schema/format error -> retry once on same provider without strict response_format / reasoning_effort
                try:
                    kw_fallback = self._completion_kwargs(model, temperature=temperature, fast_reasoning=False)
                    resp = client.chat.completions.create(
                        **kw_fallback,
                        messages=[
                            {"role": "system", "content": system_prompt + "\nReturn ONLY valid JSON."},
                            {"role": "user", "content": safe_user},
                        ],
                    )
                    parsed = _extract_json_object(resp.choices[0].message.content or "")
                    if parsed:
                        self.last_provider = spec["name"]
                        return parsed
                except Exception as exc2:
                    self.last_error = f"{spec['name']}: {exc2}"
                    continue
        return None

    def vision_extract_json(
        self,
        system_prompt: str,
        user_prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
    ) -> dict[str, Any] | None:
        providers = self._providers()
        if not providers:
            return None
        b64 = base64.b64encode(image_bytes).decode("ascii")

        for spec in providers:
            model = spec.get("vision_model") or ""
            if not model:
                continue
            client = self._make_client(spec)
            try:
                kw = self._completion_kwargs(model, temperature=0.1, fast_reasoning=True)
                resp = client.chat.completions.create(
                    **kw,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:{mime_type};base64,{b64}", "detail": "high"},
                                },
                            ],
                        },
                    ],
                    response_format={"type": "json_object"},
                )
                parsed = _extract_json_object(resp.choices[0].message.content or "")
                if parsed:
                    self.last_provider = spec["name"]
                    return parsed
            except Exception as exc:
                self.last_error = f"{spec['name']}: {exc}"
                if _is_fatal_provider_error(exc):
                    continue
                try:
                    kw_fb = self._completion_kwargs(model, temperature=0.1, fast_reasoning=False)
                    resp = client.chat.completions.create(
                        **kw_fb,
                        messages=[
                            {"role": "system", "content": system_prompt + "\nReturn ONLY valid JSON."},
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": user_prompt},
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                                    },
                                ],
                            },
                        ],
                    )
                    parsed = _extract_json_object(resp.choices[0].message.content or "")
                    if parsed:
                        self.last_provider = spec["name"]
                        return parsed
                except Exception as exc2:
                    self.last_error = f"{spec['name']}: {exc2}"
                    continue
        return None
