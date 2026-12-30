export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8000/api";

export interface Patient {
  id: string;
  name: string;
  age: number;
  sex: string;
  weight_kg?: number | null;
  is_pregnant: boolean;
  is_lactating: boolean;
  blood_group?: string | null;
  allergies: string[];
  chronic_conditions: string[];
  emergency_contact: {
    name?: string;
    phone?: string;
    relation?: string;
  };
  preferred_language: "bn" | "en" | "banglish";
  created_at?: string;
}

export interface Ingredient {
  generic: string;
  drug_class: string;
  strength_value?: string;
  strength_unit?: string;
}

export interface Medication {
  id: string;
  prescription_id: string;
  patient_id: string;
  brand_name: string;
  strength_label: string;
  frequency_pattern: string;
  meal_relation: string;
  med_course_type: "short_course" | "chronic_ongoing";
  duration_days?: number | null;
  start_date?: string | null;
  end_date?: string | null;
  status: "active" | "completed" | "paused" | "historical" | "superseded";
  confidence: number;
  verified: boolean;
  formulary_coverage: "curated_verified" | "ai_inferred" | "unlisted";
  ingredients: Ingredient[];
}

export interface Prescription {
  id: string;
  patient_id: string;
  doctor_name: string;
  specialty: string;
  prescribed_date: string;
  diagnosis: string;
  raw_file_path?: string | null;
  file_url?: string | null;
  record_mode: "active_current" | "historical_archive";
  verification_status: "pending_review" | "verified";
  superseded_by_id?: string | null;
  extraction_notes?: string;
  medications: Medication[];
  created_at?: string;
}

export interface ScheduleSlotItem {
  medication_id: string;
  brand_name: string;
  strength_label: string;
  ingredients: Ingredient[];
  meal_note: string;
  rationale: string;
  citation: string;
  formulary_coverage: string;
}

export interface DailySchedule {
  patient_id: string;
  slots: {
    id: string;
    label: string;
    label_bn: string;
    time_window: string;
    order: number;
    items: ScheduleSlotItem[];
  }[];
  spacing_notes: {
    drugs: string[];
    min_gap_hours: number;
    reason: string;
    citation: string;
  }[];
  total_active_medications: number;
}

export interface LabBiomarker {
  id?: string;
  test_name: string;
  canonical_code: string;
  value_numeric?: number | null;
  value_text?: string;
  unit: string;
  ref_low?: number | null;
  ref_high?: number | null;
  status: "low" | "normal" | "high" | "critical";
  measured_date: string;
  plain_en?: string;
  plain_bn?: string;
  urgency?: "green" | "amber" | "red";
  next_step?: string;
}

export interface LabReport {
  id: string;
  patient_id: string;
  lab_name: string;
  report_date: string;
  report_type: string;
  file_url?: string | null;
  verification_status: "pending_review" | "verified";
  summary_json?: Record<string, unknown>;
  biomarkers: LabBiomarker[];
}

export interface AuditFinding {
  rule_id: string;
  severity: "major" | "moderate" | "minor";
  title: string;
  explanation: string;
  recommendation?: string;
  doctor_question?: string;
  citation: string;
  involved_drugs?: string[];
  involved_biomarker?: string;
}

export interface SafetyAudit {
  id: string;
  patient_id: string;
  overall_risk: "green" | "amber" | "red";
  trace_id?: string | null;
  created_at: string;
  findings: {
    duplicate_ingredients: AuditFinding[];
    drug_drug_interactions: AuditFinding[];
    drug_lab_contraindications: AuditFinding[];
    drug_condition_conflicts: AuditFinding[];
    drug_food_warnings: AuditFinding[];
    allergy_alerts: AuditFinding[];
    population_gates: AuditFinding[];
    temporal_conflicts: AuditFinding[];
    unlisted_formulary_notices: AuditFinding[];
    doctor_questions: string[];
  };
}

export interface SymptomLog {
  id: string;
  patient_id: string;
  logged_at: string;
  symptom_text: string;
  severity: number;
  vitals: Record<string, number | null>;
  correlated_med_notes: {
    brand_name: string;
    generic_names: string[];
    matched_effect: string;
    guidance: string;
    citation: string;
  }[];
  emergency_alert?: {
    triggered: boolean;
    triggers: { condition: string; action: string }[];
  };
}

export interface RAGTrace {
  id: string;
  query: string;
  canonical_query: string;
  language: string;
  branches_activated: string[];
  nodes: {
    id: string;
    label: string;
    status: "completed" | "triggered" | "skipped" | "looped" | "rewritten";
    duration_ms: number;
    detail: string;
  }[];
  edges: { from: string; to: string; label?: string; active: boolean }[];
  branch_hits: Record<
    string,
    { id: string; title: string; score: number; source_ref: string; snippet: string }[]
  >;
  rrf_fused: {
    id: string;
    title: string;
    rrf_score: number;
    sources: string[];
    source_ref: string;
    pinned: boolean;
    snippet: string;
  }[];
  crag: {
    loop_count: number;
    initial_sufficient: boolean;
    rewritten_queries: string[];
    abstained: boolean;
    reason: string;
  };
  critic: {
    passed: boolean;
    rewritten: boolean;
    notes: string[];
  };
  graph_paths: { hops: number; summary: string; trust_level: string }[];
  total_duration_ms: number;
  offline_mode: boolean;
}

export interface ChatResponse {
  message_id: string;
  trace_id: string;
  emergency_alert: {
    triggered: boolean;
    triggers: { condition: string; action: string }[];
  };
  answer: {
    plain_summary: string;
    urgency: "green" | "amber" | "red";
    urgency_label: string;
    next_steps: string[];
    doctor_questions: string[];
    uncertainty_note?: string | null;
  };
  citations: {
    id: string;
    label: string;
    source_ref: string;
    snippet: string;
    source_type: string;
  }[];
  trace: RAGTrace;
}

export interface MedicineLookupProfile {
  brand_name: string;
  dosage_form: string;
  generic_raw: string;
  normalized_ingredients: string[];
  strength: string;
  manufacturer: string;
  unit_price_bdt: string;
  source: string;
  source_url: string;
  corrected_from?: string;
  found: boolean;
}

export interface MedicineCompareResult {
  verdict:
    | "EXACT_EQUIVALENT"
    | "SAME_GENERIC_DIFFERENT_STRENGTH_OR_FORM"
    | "DIFFERENT_MEDICINE"
    | "UNVERIFIED";
  is_same_medicine: boolean;
  risk_level: "green" | "amber" | "red";
  headline_en: string;
  headline_bn: string;
  explanation_en: string;
  explanation_bn: string;
  matched_ingredients: string[];
  missing_in_pharmacy: string[];
  extra_in_pharmacy: string[];
  strength_match: boolean | null;
  form_match: boolean | null;
  price_note: string;
  pharmacist_question: string;
  prescribed: MedicineLookupProfile;
  pharmacy: MedicineLookupProfile;
}

export interface AppSettings {
  api_key_configured: boolean;
  api_key_masked: string;
  openai_base_url: string;
  chat_model: string;
  router_model: string;
  vision_model: string;
  embedding_model: string;
  confidence_threshold: number;
  max_crag_loops: number;
  rrf_weights: {
    bm25: number;
    vector: number;
    graph: number;
    deterministic: number;
  };
  vector_status: {
    total_chunks: number;
    embedded_chunks: number;
    mismatched_chunks: number;
    reindex_required: boolean;
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || JSON.stringify(err);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Patients
  listPatients: () => request<Patient[]>("/patients"),
  createPatient: (body: Partial<Patient>) =>
    request<Patient>("/patients", { method: "POST", body: JSON.stringify(body) }),
  deletePatient: (id: string) =>
    request<{ deleted: boolean }>(`/patients/${id}`, { method: "DELETE" }),

  // Prescriptions
  listPrescriptions: (patientId: string) =>
    request<Prescription[]>(`/prescriptions?patient_id=${encodeURIComponent(patientId)}`),
  extractPrescription: (formData: FormData) =>
    request<Prescription>("/prescriptions/extract", { method: "POST", body: formData }),
  createManualPrescription: (body: Record<string, unknown>) =>
    request<Prescription>("/prescriptions/manual", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  verifyPrescription: (id: string, body: Record<string, unknown>) =>
    request<Prescription>(`/prescriptions/${id}/verify`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deletePrescription: (id: string) =>
    request<{ deleted: boolean }>(`/prescriptions/${id}`, { method: "DELETE" }),

  // Schedule
  getSchedule: (patientId: string) =>
    request<DailySchedule>(`/schedule/${encodeURIComponent(patientId)}`),

  // Labs
  listLabs: (patientId: string) =>
    request<LabReport[]>(`/labs?patient_id=${encodeURIComponent(patientId)}`),
  extractLab: (formData: FormData) =>
    request<LabReport>("/labs/extract", { method: "POST", body: formData }),
  createManualLab: (body: Record<string, unknown>) =>
    request<LabReport>("/labs/manual", { method: "POST", body: JSON.stringify(body) }),
  verifyLab: (id: string, body: Record<string, unknown>) =>
    request<LabReport>(`/labs/${id}/verify`, { method: "POST", body: JSON.stringify(body) }),
  getLabTrends: (patientId: string) =>
    request<{
      patient_id: string;
      population_notice?: string | null;
      series: Record<
        string,
        {
          test_name: string;
          unit: string;
          ref_low?: number | null;
          ref_high?: number | null;
          plain_en: string;
          plain_bn: string;
          trend_direction: "improving" | "worsening" | "stable" | "single_point";
          points: { date: string; value: number; status: string }[];
        }
      >;
    }>(`/labs/${encodeURIComponent(patientId)}/trends`),

  // Audit
  runAudit: (patientId: string) =>
    request<SafetyAudit>(`/audit/${encodeURIComponent(patientId)}/run`, { method: "POST" }),
  getAuditHistory: (patientId: string) =>
    request<SafetyAudit[]>(`/audit/${encodeURIComponent(patientId)}/history`),

  // Symptoms
  listSymptoms: (patientId: string) =>
    request<SymptomLog[]>(`/symptoms?patient_id=${encodeURIComponent(patientId)}`),
  createSymptom: (body: Record<string, unknown>) =>
    request<SymptomLog>("/symptoms", { method: "POST", body: JSON.stringify(body) }),
  deleteSymptom: (id: string) =>
    request<{ deleted: boolean }>(`/symptoms/${id}`, { method: "DELETE" }),

  // Reports
  getDoctorBrief: (patientId: string) =>
    request<Record<string, unknown>>(`/reports/${encodeURIComponent(patientId)}/doctor-brief`),
  getSosCard: (patientId: string) =>
    request<Record<string, unknown>>(`/reports/${encodeURIComponent(patientId)}/sos-card`),

  // Chat, Traces & Graph
  sendChat: (body: { patient_id: string; message: string; language: string }) =>
    request<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(body) }),
  getChatHistory: (patientId: string) =>
    request<
      {
        id: string;
        role: "user" | "assistant";
        content: string;
        structured_json?: ChatResponse["answer"] | null;
        citations_json?: ChatResponse["citations"] | null;
        emergency_json?: ChatResponse["emergency_alert"] | null;
        trace_id?: string | null;
        created_at: string;
      }[]
    >(`/chat/${encodeURIComponent(patientId)}/history`),
  getTrace: (traceId: string) => request<RAGTrace>(`/traces/${encodeURIComponent(traceId)}`),
  getGraph: (patientId: string) =>
    request<{
      nodes: { id: string; label: string; node_type: string; trust_level: string }[];
      edges: { source: string; target: string; relation: string; trust_level: string }[];
    }>(`/graph/${encodeURIComponent(patientId)}`),

  // Knowledge Base
  listKbDocuments: () =>
    request<
      {
        id: string;
        source_type: string;
        title: string;
        source_ref: string;
        chunk_count: number;
        created_at: string;
      }[]
    >("/kb/documents"),
  uploadKbFile: (formData: FormData) =>
    request<{ id: string; title: string; chunk_count: number; source_type: string }>(
      "/kb/documents/upload",
      { method: "POST", body: formData }
    ),
  uploadKbText: (body: { title: string; source_ref: string; content: string }) =>
    request<{ id: string; title: string; chunk_count: number; source_type: string }>(
      "/kb/documents/text",
      { method: "POST", body: JSON.stringify(body) }
    ),
  deleteKbDocument: (docId: string) =>
    request<{ deleted: boolean }>(`/kb/documents/${encodeURIComponent(docId)}`, {
      method: "DELETE",
    }),

  // Medicine Brand Comparator (MedEx + Formulary + OpenFDA)
  compareMedicines: (prescribed_medicine: string, pharmacy_medicine: string) =>
    request<MedicineCompareResult>("/compare/medicines", {
      method: "POST",
      body: JSON.stringify({ prescribed_medicine, pharmacy_medicine }),
    }),

  // Settings
  getSettings: () => request<AppSettings>("/settings"),
  updateSettings: (body: Record<string, unknown>) =>
    request<AppSettings>("/settings", { method: "PUT", body: JSON.stringify(body) }),
  testConnection: () =>
    request<{ ok: boolean; model?: string; message: string }>("/settings/test-connection", {
      method: "POST",
    }),
  reindexVectors: () =>
    request<{ ok?: boolean; reindexed: number; embedding_model: string; message: string }>(
      "/settings/reindex-vectors",
      { method: "POST" }
    ),
};
