from __future__ import annotations

import json
import uuid
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from app.db import get_conn
from app.services.openai_client import OpenAIService
from app.services.rag_orchestrator import HybridClinicalRAGOrchestrator
from app.services.voice_engine import clean_text_for_voice, synthesize_neural_speech, transcribe_audio_bytes

router = APIRouter(prefix="/voice", tags=["voice-ai"])


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    language: str = "bn"
    voice_preset: str = "nabanita"


@router.post("/transcribe")
async def transcribe_voice(
    file: UploadFile = File(...),
    language: str = Form(""),
):
    raw = await file.read()
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file too large (max 15 MB)")
    try:
        return transcribe_audio_bytes(raw, filename=file.filename or "voice.wav", language_hint=language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/tts")
async def text_to_speech(payload: TTSRequest):
    return await synthesize_neural_speech(
        text=payload.text,
        language=payload.language,
        voice_preset=payload.voice_preset,
    )


@router.post("/converse")
async def voice_converse(
    patient_id: str = Form("guest"),
    file: UploadFile = File(...),
    language: str = Form("bn"),
    voice_preset: str = Form("nabanita"),
):
    """End-to-end Gemini Live / ChatGPT Voice turn:
    Audio (.wav/.m4a) -> Whisper Neural STT -> Conversational Hybrid Clinical RAG -> Neural Bangla/EN MP3 Audio.
    Gracefully works for both registered patients and guest mode.
    """
    raw = await file.read()
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio too large")

    try:
        stt = transcribe_audio_bytes(raw, filename=file.filename or "voice.wav", language_hint="")
    except ValueError:
        polite = (
            "আপনার কথা খুব ছোট ছিল বা স্পষ্ট শোনা যায়নি। দয়া করে মাইকের কাছে এসে আবার পরিষ্কারভাবে বলুন।"
            if language == "bn"
            else "I couldn't hear that clearly. Please tap the orb and speak clearly for at least a couple of seconds."
        )
        tts = await synthesize_neural_speech(polite, language=language, voice_preset=voice_preset)
        return {
            "message_id": f"msg-{uuid.uuid4().hex[:8]}",
            "transcript": "",
            "stt_provider": "none",
            "reply_text": polite,
            "spoken_text": polite,
            "urgency": "green",
            "next_steps": [],
            "doctor_questions": [],
            "audio_base64": tts["audio_base64"],
            "mime_type": tts["mime_type"],
            "voice_used": tts["voice_used"],
            "trace_id": "",
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    transcript = stt["transcript"]
    effective_lang = "bn" if stt["language_detected"] == "bn" else (language or "bn")

    conn = get_conn()
    try:
        has_patient = bool(
            patient_id
            and patient_id != "guest"
            and conn.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone()
        )

        if has_patient:
            user_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
            conn.execute(
                "INSERT INTO chat_messages (id, patient_id, role, content) VALUES (?, ?, 'user', ?)",
                (user_msg_id, patient_id, transcript),
            )
            conn.commit()

            orch = HybridClinicalRAGOrchestrator()
            res = await orch.run(
                conn,
                patient_id=patient_id,
                query=transcript,
                mode="voice",
                language=effective_lang,
            )
            ans = res["answer"]
            reply_text = ans.get("plain_summary", "")
            spoken_text = clean_text_for_voice(ans.get("spoken_reply") or reply_text)
            trace_id = res["trace_id"]

            asst_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
            conn.execute(
                """INSERT INTO chat_messages (id, patient_id, role, content, structured_json, citations_json, emergency_json, trace_id)
                   VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?)""",
                (
                    asst_msg_id,
                    patient_id,
                    reply_text,
                    json.dumps(ans),
                    json.dumps(res["citations"]),
                    json.dumps(res["emergency_alert"]),
                    trace_id,
                ),
            )
            conn.commit()
        else:
            # Stateless guest voice conversation (never fails with 404 before profile creation!)
            svc = OpenAIService(conn)
            lang_note = (
                "Write BOTH plain_summary and spoken_reply in warm, natural everyday Bangladeshi Bengali script (বাংলা অক্ষরে)."
                if effective_lang == "bn"
                else "Write BOTH plain_summary and spoken_reply in warm, natural plain English."
            )
            parsed = svc.chat_json(
                system_prompt=(
                    "You are MedTrust, a calm, friendly, intelligent clinical health companion like ChatGPT Voice or Gemini Live. "
                    "Answer the user's question directly in 2 to 4 natural spoken sentences. Never prescribe new drugs or advise stopping prescribed medicines abruptly. "
                    f"{lang_note} "
                    "Return JSON: {\"plain_summary\": str, \"spoken_reply\": str, \"urgency\": \"green\"|\"amber\"|\"red\", \"next_steps\": [str]}"
                ),
                user_prompt=f"User says: {transcript}",
                model_role="chat",
                temperature=0.35,
            ) or {}
            reply_text = parsed.get("plain_summary") or (
                "দুঃখিত, এই মুহূর্তে উত্তর তৈরি করা যায়নি। আবার চেষ্টা করুন।"
                if effective_lang == "bn"
                else "Sorry, I couldn't generate an answer right now. Please try again."
            )
            spoken_text = clean_text_for_voice(parsed.get("spoken_reply") or reply_text)
            ans = {
                "urgency": parsed.get("urgency", "green"),
                "next_steps": parsed.get("next_steps") or [],
                "doctor_questions": [],
            }
            asst_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
            trace_id = ""
    finally:
        conn.close()

    tts = await synthesize_neural_speech(
        text=spoken_text,
        language=effective_lang,
        voice_preset=voice_preset,
    )

    return {
        "message_id": asst_msg_id,
        "transcript": transcript,
        "stt_provider": stt["provider"],
        "reply_text": reply_text,
        "spoken_text": spoken_text,
        "urgency": ans.get("urgency", "green"),
        "next_steps": ans.get("next_steps") or [],
        "doctor_questions": ans.get("doctor_questions") or [],
        "audio_base64": tts["audio_base64"],
        "mime_type": tts["mime_type"],
        "voice_used": tts["voice_used"],
        "trace_id": trace_id,
    }
