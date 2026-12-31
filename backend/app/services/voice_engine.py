from __future__ import annotations

import base64
import io
import re
from typing import Any
import edge_tts
from app.config import get_provider_chain
from app.services.openai_client import OpenAIService


CLINICAL_STT_PROMPT = (
    "Bangladeshi patient speaking in natural Bengali (বাংলা), Banglish, or English about health, symptoms, and medicines "
    "like Napa, Seclo, Sergel, Losectil, Bizoran, Amlocard, Clopid, Monas, Fexo, Atova, Comet, Maxpro, Olmevas AM, Ace, "
    "prescription, blood pressure, diabetes, creatinine, gastric, fever, headache."
)

BANGLA_RE = re.compile(r"[\u0980-\u09FF]")


def clean_text_for_voice(text: str) -> str:
    """Strip markdown, brackets, citation tags [S1], and symbols so Neural TTS sounds 100% human."""
    cleaned = re.sub(r"\[S\d+\]", "", text or "")
    cleaned = re.sub(r"\[[^\]]+\]\([^\)]+\)", "", cleaned)
    cleaned = re.sub(r"[*_`#>~]+", " ", cleaned)
    cleaned = re.sub(r"^\s*[-•]\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _detect_audio_filename(audio_bytes: bytes, fallback: str = "voice.wav") -> str:
    head = audio_bytes[:16]
    if head.startswith(b"RIFF") and b"WAVE" in head:
        return "voice.wav"
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return "voice.m4a"
    if head.startswith(b"OggS"):
        return "voice.ogg"
    if head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "voice.mp3"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "voice.webm"
    return fallback or "voice.wav"


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "voice.wav",
    language_hint: str = "",
) -> dict[str, Any]:
    """Transcribe Bangla/Banglish/English speech using OpenAI Whisper with Groq Whisper failover."""
    if not audio_bytes or len(audio_bytes) < 200:
        raise ValueError("Audio recording is too short. Please speak clearly for at least 1 second.")

    safe_filename = _detect_audio_filename(audio_bytes, fallback=filename)
    svc = OpenAIService()
    chain = get_provider_chain()
    errors: list[str] = []

    for spec in chain:
        name = spec["name"]
        if name not in {"openai", "groq"}:
            continue
        model = "whisper-1" if name == "openai" else "whisper-large-v3-turbo"
        try:
            client = svc._make_client(spec)
            buf = io.BytesIO(audio_bytes)
            buf.name = safe_filename
            kwargs: dict[str, Any] = {
                "model": model,
                "file": buf,
                "prompt": CLINICAL_STT_PROMPT,
            }
            if language_hint in {"bn", "en"} and name == "openai":
                kwargs["language"] = language_hint
            res = client.audio.transcriptions.create(**kwargs)
            transcript = (getattr(res, "text", None) or (res.get("text") if isinstance(res, dict) else "") or "").strip()
            if transcript:
                detected = "bn" if BANGLA_RE.search(transcript) else ("en" if language_hint == "en" else "auto")
                return {
                    "transcript": transcript,
                    "language_detected": detected,
                    "provider": f"{name}:{model}",
                }
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            continue

    raise RuntimeError("Voice transcription failed: " + (" | ".join(errors) or "No Whisper-compatible provider configured"))


async def _synthesize_edge_neural_mp3(text: str, voice_id: str) -> bytes:
    comm = edge_tts.Communicate(text=text, voice=voice_id, rate="+2%")
    chunks: list[bytes] = []
    async for ch in comm.stream():
        if ch.get("type") == "audio" and ch.get("data"):
            chunks.append(ch["data"])
    return b"".join(chunks)


def _synthesize_openai_tts_mp3(text: str, voice: str = "nova") -> bytes:
    svc = OpenAIService()
    for spec in get_provider_chain():
        if spec["name"] != "openai":
            continue
        client = svc._make_client(spec)
        resp = client.audio.speech.create(
            model="tts-1",
            voice=voice if voice in {"alloy", "ash", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer"} else "nova",
            input=text[:3800],
            response_format="mp3",
        )
        return resp.content
    raise RuntimeError("OpenAI TTS unavailable")


async def synthesize_neural_speech(
    text: str,
    language: str = "bn",
    voice_preset: str = "nabanita",
) -> dict[str, Any]:
    """Generate natural human-like neural MP3 audio.

    - Bangla / Banglish -> Microsoft Azure Neural Dhaka Bangla (bn-BD-NabanitaNeural / bn-BD-PradeepNeural)
      with OpenAI Neural TTS failover.
    - English / OpenAI preset -> OpenAI Neural TTS (nova / coral) with Azure Neural English failover.
    """
    spoken = clean_text_for_voice(text)
    if not spoken:
        return {"audio_base64": "", "mime_type": "audio/mpeg", "voice_used": "none"}

    has_bangla = bool(BANGLA_RE.search(spoken))
    preset = (voice_preset or "nabanita").lower().strip()

    # For Bangla text, Azure Dhaka Neural Bangla sounds dramatically more natural & native than English-accented TTS
    if has_bangla or (language == "bn" and preset in {"nabanita", "pradeep", "auto"}):
        edge_voice = "bn-BD-PradeepNeural" if preset == "pradeep" else "bn-BD-NabanitaNeural"
        try:
            mp3 = await _synthesize_edge_neural_mp3(spoken, edge_voice)
            if mp3:
                return {
                    "audio_base64": base64.b64encode(mp3).decode("ascii"),
                    "mime_type": "audio/mpeg",
                    "voice_used": edge_voice,
                }
        except Exception:
            pass
        # Failover to OpenAI Neural TTS
        try:
            mp3 = _synthesize_openai_tts_mp3(spoken, voice="coral" if preset == "coral" else "nova")
            if mp3:
                return {
                    "audio_base64": base64.b64encode(mp3).decode("ascii"),
                    "mime_type": "audio/mpeg",
                    "voice_used": "openai-nova",
                }
        except Exception:
            pass
    else:
        # English / explicit OpenAI voice -> ChatGPT-quality OpenAI Neural TTS primary, Azure Neural English failover
        oa_voice = preset if preset in {"nova", "coral", "sage", "alloy", "echo", "shimmer"} else "nova"
        try:
            mp3 = _synthesize_openai_tts_mp3(spoken, voice=oa_voice)
            if mp3:
                return {
                    "audio_base64": base64.b64encode(mp3).decode("ascii"),
                    "mime_type": "audio/mpeg",
                    "voice_used": f"openai-{oa_voice}",
                }
        except Exception:
            pass
        try:
            edge_en = "en-US-AndrewNeural" if preset == "pradeep" else "en-US-AriaNeural"
            mp3 = await _synthesize_edge_neural_mp3(spoken, edge_en)
            if mp3:
                return {
                    "audio_base64": base64.b64encode(mp3).decode("ascii"),
                    "mime_type": "audio/mpeg",
                    "voice_used": edge_en,
                }
        except Exception:
            pass

    return {"audio_base64": "", "mime_type": "audio/mpeg", "voice_used": "unavailable"}
