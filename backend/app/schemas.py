from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class EmergencyContact(BaseModel):
    name: str = ""
    phone: str = ""
    relation: str = ""


class PatientCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    age: int = Field(..., ge=0, le=125)
    sex: Literal["male", "female", "other"] = "male"
    weight_kg: float | None = Field(default=None, ge=1, le=350)
    is_pregnant: bool = False
    is_lactating: bool = False
    blood_group: str | None = None
    allergies: list[str] = Field(default_factory=list)
    chronic_conditions: list[str] = Field(default_factory=list)
    emergency_contact: EmergencyContact = Field(default_factory=EmergencyContact)
    preferred_language: Literal["bn", "en", "banglish"] = "bn"


class MedicationIngredientIn(BaseModel):
    generic: str
    drug_class: str = "General"
    strength_value: str = ""
    strength_unit: str = ""


class MedicationIn(BaseModel):
    id: str | None = None
    brand_name: str
    strength_label: str = ""
    frequency_pattern: str = "1+0+0"
    meal_relation: str = "after_meal"
    med_course_type: Literal["short_course", "chronic_ongoing"] = "chronic_ongoing"
    duration_days: int | None = None
    status: Literal["active", "completed", "paused", "historical", "superseded"] = "active"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    ingredients: list[MedicationIngredientIn] = Field(default_factory=list)


class ManualPrescriptionCreate(BaseModel):
    patient_id: str
    doctor_name: str = "Attending Physician"
    specialty: str = ""
    prescribed_date: str
    diagnosis: str = ""
    record_mode: Literal["active_current", "historical_archive"] = "active_current"
    medications: list[MedicationIn] = Field(default_factory=list)


class PrescriptionVerifyIn(BaseModel):
    doctor_name: str | None = None
    specialty: str | None = None
    prescribed_date: str | None = None
    diagnosis: str | None = None
    record_mode: Literal["active_current", "historical_archive"] = "active_current"
    supersede_prescription_id: str | None = None
    medications: list[MedicationIn]


class BiomarkerIn(BaseModel):
    test_name: str
    canonical_code: str = ""
    value_numeric: float | None = None
    value_text: str = ""
    unit: str = ""
    ref_low: float | None = None
    ref_high: float | None = None


class ManualLabCreate(BaseModel):
    patient_id: str
    lab_name: str = "Diagnostic Lab"
    report_date: str
    report_type: str = "General Panel"
    biomarkers: list[BiomarkerIn]


class LabVerifyIn(BaseModel):
    lab_name: str | None = None
    report_date: str | None = None
    report_type: str | None = None
    biomarkers: list[BiomarkerIn]


class SymptomCreate(BaseModel):
    patient_id: str
    symptom_text: str = Field(..., min_length=1)
    severity: int = Field(default=2, ge=1, le=5)
    vitals: dict[str, float | None] = Field(default_factory=dict)
    logged_at: str | None = None


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    identifier: str = Field(..., min_length=4, max_length=120)  # Email or Phone
    password: str = Field(..., min_length=6, max_length=128)
    age: int = Field(default=28, ge=0, le=125)
    sex: Literal["male", "female", "other"] = "male"
    preferred_language: Literal["bn", "en", "banglish"] = "bn"


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=4, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class ChatSessionCreate(BaseModel):
    title: str = Field(default="New Conversation", max_length=120)


class ChatRequest(BaseModel):
    patient_id: str
    message: str = Field(..., min_length=1)
    language: Literal["bn", "en", "banglish"] = "bn"
    session_id: str | None = None


class KBTextCreate(BaseModel):
    title: str = Field(..., min_length=1)
    source_ref: str = "User Reference"
    content: str = Field(..., min_length=1)


class SettingsUpdate(BaseModel):
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    chat_model: str | None = None
    router_model: str | None = None
    vision_model: str | None = None
    embedding_model: str | None = None
    confidence_threshold: float | None = None
    max_crag_loops: int | None = None
    rrf_weights: dict[str, float] | None = None


class StructuredRulePackIn(BaseModel):
    pack_id: str
    source: str
    brands: list[dict[str, Any]] = Field(default_factory=list)
    drug_drug: list[dict[str, Any]] = Field(default_factory=list)
    drug_food: list[dict[str, Any]] = Field(default_factory=list)
