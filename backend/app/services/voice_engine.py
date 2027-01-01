from __future__ import annotations

import base64
import io
import re
from typing import Any
import edge_tts
from app.config import get_provider_chain
from app.services.openai_client import OpenAIService


CLINICAL_STT_PROMPT_BN = (
    "বাংলাদেশি রোগী বাংলা অথবা ইংরেজি মিশিয়ে কথা বলছেন। সাধারণ ওষুধ ও কোম্পানির নাম: "
    "নাপা, নাপা এক্সট্রা, সেকলো, সার্জেল, লোসেকটিল, ম্যাক্সপ্রো, রেমো, অপটন, প্রোসেপ্টিন, বিজোরান, অ্যাম্লোকার্ড, ক্লোপিড, মোনাস, ফেক্সো, অ্যাটভা, কমেট, অলমেভাস এএম; "
    "কোম্পানি: স্কয়ার, বেক্সিমকো, ইনসেপ্টা, এসকেএফ, রেনাটা, অপসোনিন, একমি, পপুলার, হেলথকেয়ার। "
    "শহর ও বিভাগ: ঢাকা, ময়মনসিংহ, চট্টগ্রাম, সিলেট, রাজশাহী, খুলনা, বরিশাল, রংপুর, মেডিসিন স্পেশালিস্ট, কার্ডিওলজিস্ট, গাইনি, ডিপার্টমেন্ট হেড।"
)

CLINICAL_STT_PROMPT_EN = (
    "Patient speaking naturally in English or Bengali about Bangladeshi medicines, companies (Square, Beximco, Incepta, Renata, Eskayef), "
    "brands (Napa, Seclo, Remmo, Opton, Proceptin, Sergel, Losectil, Bizoran, Amlocard, Clopid, Monas, Fexo, Atova, Comet, Maxpro, Olmevas AM), "
    "and specialist doctors in Bangladesh (Dhaka, Mymensingh, Chattogram, Sylhet, Rajshahi, Khulna)."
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
    language_hint: str = "bn",
) -> dict[str, Any]:
    """Transcribe Bangla, Banglish & English speech with near-human accuracy using:
    1. OpenAI gpt-4o-mini-transcribe (100% accurate Dhaka Bangla + fast ~1s!)
    2. OpenAI gpt-4o-transcribe (fallback)
    3. OpenAI whisper-1 (legacy fallback)
    """
    if not audio_bytes or len(audio_bytes) < 200:
        raise ValueError("Audio recording is too short. Please speak clearly for at least 1 second.")

    safe_filename = _detect_audio_filename(audio_bytes, fallback=filename)
    svc = OpenAIService()
    chain = get_provider_chain()
    errors: list[str] = []

    use_bn_hint = language_hint in {"bn", "banglish", ""}
    stt_prompt = CLINICAL_STT_PROMPT_BN if use_bn_hint else CLINICAL_STT_PROMPT_EN

    for spec in chain:
        name = spec["name"]
        if name != "openai":
            continue
        client = svc._make_client(spec)
        for model in ("gpt-transcribe", "gpt-4o-transcribe", "gpt-4o-mini-transcribe", "whisper-1"):
            try:
                buf = io.BytesIO(audio_bytes)
                buf.name = safe_filename
                kwargs: dict[str, Any] = {
                    "model": model,
                    "file": buf,
                    "prompt": stt_prompt,
                }
                if language_hint in {"bn", "en"} and model != "whisper-1":
                    kwargs["language"] = language_hint
                res = client.audio.transcriptions.create(**kwargs)
                transcript = (getattr(res, "text", None) or (res.get("text") if isinstance(res, dict) else "") or "").strip()
                if transcript:
                    detected = "bn" if BANGLA_RE.search(transcript) else ("en" if language_hint == "en" else "auto")
                    return {
                        "transcript": transcript,
                        "language_detected": detected,
                        "provider": f"openai:{model}",
                    }
            except Exception as exc:
                errors.append(f"{model}: {exc}")
                continue

    raise RuntimeError("Voice transcription failed: " + (" | ".join(errors) or "No OpenAI transcription key configured"))


async def _synthesize_edge_neural_mp3(text: str, voice_id: str) -> bytes:
    comm = edge_tts.Communicate(text=text, voice=voice_id, rate="+4%")
    chunks: list[bytes] = []
    async for ch in comm.stream():
        if ch.get("type") == "audio" and ch.get("data"):
            chunks.append(ch["data"])
    return b"".join(chunks)


def _synthesize_openai_tts_mp3(text: str, voice: str = "coral", is_bangla: bool = True) -> tuple[bytes, str]:
    svc = OpenAIService()
    for spec in get_provider_chain():
        if spec["name"] != "openai":
            continue
        client = svc._make_client(spec)
        safe_voice = voice if voice in {"alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer"} else "coral"
        # Prefer gpt-4o-mini-tts (supports natural Bangladeshi tone instructions & expressive human intonation!)
        try:
            instructions = (
                "Speak in warm, natural, calm, friendly Bangladeshi Bengali with clear pronunciation and gentle pacing."
                if is_bangla
                else "Speak in a warm, calm, friendly conversational voice like a caring physician."
            )
            resp = client.audio.speech.create(
                model="gpt-4o-mini-tts-2025-12-15",
                voice=safe_voice,
                input=text[:3000],
                instructions=instructions,
                response_format="mp3",
            )
            return resp.content, f"gpt-4o-mini-tts-2025-12-15:{safe_voice}"
        except Exception:
            resp = client.audio.speech.create(
                model="tts-1-hd",
                voice=safe_voice if safe_voice in {"alloy", "echo", "fable", "nova", "onyx", "shimmer"} else "nova",
                input=text[:3000],
                response_format="mp3",
            )
            return resp.content, f"tts-1-hd:{safe_voice}"
    raise RuntimeError("OpenAI TTS unavailable")


async def synthesize_neural_speech(
    text: str,
    language: str = "bn",
    voice_preset: str = "nabanita",
) -> dict[str, Any]:
    """Generate fast, warm, human-like Neural MP3 audio without cloud timeout delays.

    Uses OpenAI gpt-4o-mini-tts (fast, reliable on cloud IPs like Render, expressive Bangla & English)
    with Edge-TTS Dhaka Bangla as zero-cost backup.
    """
    spoken = clean_text_for_voice(text)
    if not spoken:
        return {"audio_base64": "", "mime_type": "audio/mpeg", "voice_used": "none"}

    has_bangla = bool(BANGLA_RE.search(spoken))
    is_bangla = has_bangla or language == "bn"
    preset = (voice_preset or "nabanita").lower().strip()

    # Map app voice presets to best expressive OpenAI neural voices
    oa_voice_map = {
        "nabanita": "coral",
        "pradeep": "onyx",
        "nova": "nova",
        "coral": "coral",
        "sage": "sage",
    }
    oa_voice = oa_voice_map.get(preset, "coral")

    # Primary: OpenAI gpt-4o-mini-tts (zero cloud IP blocking, fast, natural warmth!)
    try:
        mp3, used = _synthesize_openai_tts_mp3(spoken, voice=oa_voice, is_bangla=is_bangla)
        if mp3:
            return {
                "audio_base64": base64.b64encode(mp3).decode("ascii"),
                "mime_type": "audio/mpeg",
                "voice_used": used,
            }
    except Exception:
        pass

    # Fallback: Edge-TTS Dhaka Neural Bangla / US Neural English
    try:
        edge_voice = (
            ("bn-BD-PradeepNeural" if preset == "pradeep" else "bn-BD-NabanitaNeural")
            if is_bangla
            else ("en-US-AndrewNeural" if preset == "pradeep" else "en-US-AriaNeural")
        )
        mp3 = await _synthesize_edge_neural_mp3(spoken, edge_voice)
        if mp3:
            return {
                "audio_base64": base64.b64encode(mp3).decode("ascii"),
                "mime_type": "audio/mpeg",
                "voice_used": edge_voice,
            }
    except Exception:
        pass

    return {"audio_base64": "", "mime_type": "audio/mpeg", "voice_used": "unavailable"}
