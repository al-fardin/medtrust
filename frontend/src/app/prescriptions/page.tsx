"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  Upload,
  Plus,
  CheckCircle2,
  Trash2,
  AlertTriangle,
  FileText,
  Archive,
  Pill,
} from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api, API_BASE, Prescription } from "@/lib/api";
import {
  ConfidenceMeter,
  EmptyState,
  ErrorBanner,
  SkeletonCard,
} from "@/components/ui/ClinicalPrimitives";

interface EditableMed {
  brand_name: string;
  strength_label: string;
  frequency_pattern: string;
  meal_relation: string;
  med_course_type: "short_course" | "chronic_ongoing";
  duration_days: string;
  confidence: number;
  ingredients: { generic: string; drug_class: string; strength_value?: string; strength_unit?: string }[];
}

export default function PrescriptionsPage() {
  const { activePatient, uiLang } = usePatient();
  const [list, setList] = useState<Prescription[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [reviewRx, setReviewRx] = useState<Prescription | null>(null);
  const [vDoctor, setVDoctor] = useState("");
  const [vSpec, setVSpec] = useState("");
  const [vDate, setVDate] = useState("");
  const [vDiag, setVDiag] = useState("");
  const [vMode, setVMode] = useState<"active_current" | "historical_archive">("active_current");
  const [vSupersede, setVSupersede] = useState("");
  const [vMeds, setVMeds] = useState<EditableMed[]>([]);
  const [verifying, setVerifying] = useState(false);

  const loadList = useCallback(async (pid: string) => {
    setLoading(true);
    setErr(null);
    try {
      setList(await api.listPrescriptions(pid));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load prescriptions");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activePatient?.id) loadList(activePatient.id);
  }, [activePatient?.id, loadList]);

  function openVerificationGate(rx: Prescription) {
    setReviewRx(rx);
    setVDoctor(rx.doctor_name);
    setVSpec(rx.specialty);
    setVDate(rx.prescribed_date);
    setVDiag(rx.diagnosis);
    setVMode(rx.record_mode);
    setVSupersede("");
    setVMeds(
      rx.medications.length > 0
        ? rx.medications.map((m) => ({
            brand_name: m.brand_name,
            strength_label: m.strength_label,
            frequency_pattern: m.frequency_pattern,
            meal_relation: m.meal_relation,
            med_course_type: m.med_course_type,
            duration_days: m.duration_days ? String(m.duration_days) : "",
            confidence: m.confidence,
            ingredients: m.ingredients || [],
          }))
        : [
            {
              brand_name: "",
              strength_label: "",
              frequency_pattern: "1+0+1",
              meal_relation: "after_meal",
              med_course_type: "chronic_ongoing",
              duration_days: "30",
              confidence: 1.0,
              ingredients: [],
            },
          ]
    );
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !activePatient) return;
    setUploading(true);
    setErr(null);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("patient_id", activePatient.id);
      fd.append("file", file);
      const rx = await api.extractPrescription(fd);
      await loadList(activePatient.id);
      openVerificationGate(rx);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Scan failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function handleManualStart() {
    if (!activePatient) return;
    setErr(null);
    try {
      const rx = await api.createManualPrescription({
        patient_id: activePatient.id,
        doctor_name: "Attending Physician",
        specialty: "Medicine",
        prescribed_date: new Date().toISOString().slice(0, 10),
        diagnosis: "",
        record_mode: "active_current",
        medications: [],
      });
      await loadList(activePatient.id);
      openVerificationGate(rx);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not create draft prescription");
    }
  }

  async function handleVerifySubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!reviewRx || !activePatient) return;
    const cleaned = vMeds.filter((m) => m.brand_name.trim());
    if (cleaned.length === 0) {
      setErr("Add at least one medicine before saving.");
      return;
    }
    setVerifying(true);
    setErr(null);
    try {
      await api.verifyPrescription(reviewRx.id, {
        doctor_name: vDoctor,
        specialty: vSpec,
        prescribed_date: vDate,
        diagnosis: vDiag,
        record_mode: vMode,
        supersede_prescription_id: vSupersede || null,
        medications: cleaned.map((m) => ({
          brand_name: m.brand_name.trim(),
          strength_label: m.strength_label.trim(),
          frequency_pattern: m.frequency_pattern.trim() || "1+0+0",
          meal_relation: m.meal_relation,
          med_course_type: m.med_course_type,
          duration_days: m.duration_days ? Number(m.duration_days) : null,
          status: vMode === "historical_archive" ? "historical" : "active",
          confidence: 1.0,
          ingredients: m.ingredients || [],
        })),
      });
      setReviewRx(null);
      setNotice("Prescription saved! Your daily medication routine and safety checks are updated.");
      await loadList(activePatient.id);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not confirm prescription");
    } finally {
      setVerifying(false);
    }
  }

  async function handleDelete(id: string) {
    if (!activePatient) return;
    await api.deletePrescription(id);
    if (reviewRx?.id === id) setReviewRx(null);
    await loadList(activePatient.id);
  }

  if (!activePatient) {
    return (
      <EmptyState
        icon={FileText}
        title="Select a Family Profile First"
        description="Choose a family member or explore the sample profile from Home."
      />
    );
  }

  const hostBase = API_BASE.replace(/\/api$/, "");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold text-white">
            {uiLang === "bn" ? "আপনার প্রেসক্রিপশনসমূহ" : "Prescriptions"}
          </h1>
          <p className="mt-1 text-sm text-[#C9BDDC]">
            Snap a photo, upload a PDF, or add medicines manually. Always confirm detected medicines
            before activating your schedule.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label className="btn-primary inline-flex items-center gap-2 rounded-full px-5 text-sm font-semibold">
            <Upload className="h-4 w-4" aria-hidden="true" />
            <span>{uploading ? "Scanning..." : "Scan Photo / PDF"}</span>
            <input
              type="file"
              accept="image/*,.pdf"
              capture="environment"
              className="sr-only"
              onChange={handleFileUpload}
              disabled={uploading}
            />
          </label>
          <button
            type="button"
            onClick={handleManualStart}
            className="btn-secondary inline-flex items-center gap-2 rounded-full px-4 text-sm font-semibold"
          >
            <Plus className="h-4 w-4 text-[#C4B5FD]" aria-hidden="true" />
            <span>Manual Entry</span>
          </button>
        </div>
      </div>

      {err && <ErrorBanner message={err} />}
      {notice && (
        <div className="flex items-center gap-2 rounded-2xl border border-[#4ADE80]/35 bg-[#4ADE80]/15 px-4 py-3 text-sm font-medium text-[#86EFAC]">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {reviewRx && (
        <section className="clinical-card border-[#A78BFA]/50 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
            <div>
              <h2 className="font-heading text-lg font-bold text-white">
                Confirm Prescription Details
              </h2>
              <p className="text-xs text-[#C9BDDC]">
                {reviewRx.extraction_notes ||
                  "Confirm spelling, dosage (1+0+1), and whether this prescription is currently active or a past record."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setReviewRx(null)}
              className="btn-secondary rounded-full px-4 text-xs font-semibold"
            >
              Close
            </button>
          </div>

          <form onSubmit={handleVerifySubmit} className="mt-4 grid grid-cols-1 gap-6 lg:grid-cols-12">
            {reviewRx.file_url && (
              <div className="lg:col-span-4">
                <div className="glass-tile p-3">
                  <p className="mb-2 text-xs font-semibold text-[#C9BDDC]">Uploaded Image / PDF</p>
                  {reviewRx.file_url.toLowerCase().endsWith(".pdf") ? (
                    <a
                      href={`${hostBase}${reviewRx.file_url}`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-2 rounded-xl bg-white/10 px-3 py-2 text-xs font-semibold text-[#C4B5FD] underline"
                    >
                      <FileText className="h-4 w-4" /> Open Uploaded PDF
                    </a>
                  ) : (
                    <img
                      src={`${hostBase}${reviewRx.file_url}`}
                      alt="Uploaded prescription for confirmation"
                      className="clinical-preview max-h-[460px] w-full rounded-xl object-contain"
                    />
                  )}
                </div>
              </div>
            )}

            <div className={reviewRx.file_url ? "space-y-4 lg:col-span-8" : "space-y-4 lg:col-span-12"}>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Doctor</label>
                  <input value={vDoctor} onChange={(e) => setVDoctor(e.target.value)} className="glass-input w-full px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Specialty</label>
                  <input value={vSpec} onChange={(e) => setVSpec(e.target.value)} placeholder="Cardiology / Medicine" className="glass-input w-full px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Date</label>
                  <input type="date" value={vDate} onChange={(e) => setVDate(e.target.value)} className="glass-input w-full px-3 py-2 text-sm font-mono-num" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Status Mode</label>
                  <select
                    value={vMode}
                    onChange={(e) => setVMode(e.target.value as "active_current" | "historical_archive")}
                    className="glass-input w-full px-3 py-2 text-sm font-medium"
                  >
                    <option value="active_current">Active Current Rx</option>
                    <option value="historical_archive">Past / Historical Archive</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Diagnosis / Notes</label>
                  <input value={vDiag} onChange={(e) => setVDiag(e.target.value)} placeholder="e.g., Hypertension, Type 2 Diabetes" className="glass-input w-full px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Replaces Older Rx (Optional)</label>
                  <select value={vSupersede} onChange={(e) => setVSupersede(e.target.value)} className="glass-input w-full px-3 py-2 text-sm">
                    <option value="">None — keep existing prescriptions</option>
                    {list
                      .filter((r) => r.id !== reviewRx.id && r.record_mode === "active_current")
                      .map((r) => (
                        <option key={r.id} value={r.id}>
                          Replace: {r.doctor_name} ({r.prescribed_date})
                        </option>
                      ))}
                  </select>
                </div>
              </div>

              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-[#C9BDDC]">
                    Medicines ({vMeds.length})
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setVMeds([
                        ...vMeds,
                        {
                          brand_name: "",
                          strength_label: "",
                          frequency_pattern: "1+0+0",
                          meal_relation: "after_meal",
                          med_course_type: "chronic_ongoing",
                          duration_days: "30",
                          confidence: 1.0,
                          ingredients: [],
                        },
                      ])
                    }
                    className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#A78BFA]/40 bg-[#8B5CF6]/20 px-3 py-1 text-xs font-semibold text-[#DDD6FE] hover:bg-[#8B5CF6]/35"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add Row
                  </button>
                </div>

                {vMeds.map((m, idx) => {
                  const lowConf = m.confidence < 0.85;
                  return (
                    <div
                      key={idx}
                      className={`grid grid-cols-1 gap-2 rounded-2xl border p-3 sm:grid-cols-12 ${
                        lowConf
                          ? "border-[#FBBF24]/45 bg-[#FBBF24]/10"
                          : "border-white/10 bg-white/5"
                      }`}
                    >
                      <div className="sm:col-span-3">
                        <input
                          placeholder="Brand (e.g., Bizoran)"
                          value={m.brand_name}
                          onChange={(e) => {
                            const next = [...vMeds];
                            next[idx].brand_name = e.target.value;
                            setVMeds(next);
                          }}
                          className="glass-input w-full px-2.5 py-1.5 text-sm font-medium"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <input
                          placeholder="Strength"
                          value={m.strength_label}
                          onChange={(e) => {
                            const next = [...vMeds];
                            next[idx].strength_label = e.target.value;
                            setVMeds(next);
                          }}
                          className="glass-input w-full px-2.5 py-1.5 text-sm font-mono-num"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <input
                          placeholder="1+0+1"
                          value={m.frequency_pattern}
                          onChange={(e) => {
                            const next = [...vMeds];
                            next[idx].frequency_pattern = e.target.value;
                            setVMeds(next);
                          }}
                          className="glass-input w-full px-2.5 py-1.5 text-sm font-mono-num"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <select
                          value={m.meal_relation}
                          onChange={(e) => {
                            const next = [...vMeds];
                            next[idx].meal_relation = e.target.value;
                            setVMeds(next);
                          }}
                          className="glass-input w-full px-2 py-1.5 text-xs"
                        >
                          <option value="empty_stomach">Empty Stomach</option>
                          <option value="before_meal">Before Meal</option>
                          <option value="after_meal">After Meal</option>
                          <option value="bedtime">Bedtime</option>
                          <option value="anytime">Anytime</option>
                        </select>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 sm:col-span-3">
                        <div className="flex items-center gap-1.5">
                          <select
                            aria-label="Course type"
                            value={m.med_course_type}
                            onChange={(e) => {
                              const next = [...vMeds];
                              next[idx].med_course_type = e.target.value as "short_course" | "chronic_ongoing";
                              setVMeds(next);
                            }}
                            className="glass-input px-1.5 py-1 text-[11px]"
                          >
                            <option value="chronic_ongoing">Ongoing</option>
                            <option value="short_course">Short</option>
                          </select>
                          <input
                            type="number"
                            min={1}
                            placeholder="Days"
                            value={m.duration_days}
                            onChange={(e) => {
                              const next = [...vMeds];
                              next[idx].duration_days = e.target.value;
                              setVMeds(next);
                            }}
                            className="glass-input w-14 px-1.5 py-1 text-[11px] font-mono-num"
                          />
                        </div>
                        <div className="flex items-center gap-1">
                          <ConfidenceMeter confidence={m.confidence} />
                          <button
                            type="button"
                            onClick={() => setVMeds(vMeds.filter((_, i) => i !== idx))}
                            aria-label="Remove medicine row"
                            className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-[#FDA4AF] hover:bg-[#FB7185]/20"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                      {lowConf && (
                        <div className="flex items-center gap-1.5 text-[11px] font-medium text-[#FDE68A] sm:col-span-12">
                          <AlertTriangle className="h-3.5 w-3.5 text-[#FBBF24]" aria-hidden="true" />
                          Handwriting was slightly unclear — please confirm the medicine name above.
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              <div className="flex justify-end pt-2">
                <button
                  type="submit"
                  disabled={verifying}
                  className="btn-primary inline-flex items-center gap-2 rounded-full px-6 text-sm font-semibold disabled:opacity-50"
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>{verifying ? "Saving..." : "Confirm & Save Prescription"}</span>
                </button>
              </div>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <div className="space-y-4">
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
        </div>
      ) : list.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No Prescriptions Yet"
          description="Snap a photo, upload a PDF, or use Manual Entry to organize active and past prescriptions."
        />
      ) : (
        <div className="space-y-4">
          {list.map((rx) => (
            <article key={rx.id} className="clinical-card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/10 pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-heading text-base font-bold text-white">
                      {rx.doctor_name}
                    </h3>
                    {rx.specialty && (
                      <span className="rounded-full border border-white/12 bg-white/8 px-2.5 py-0.5 text-xs font-medium text-[#D4C8E8]">
                        {rx.specialty}
                      </span>
                    )}
                    <span className="font-mono-num text-xs text-[#9889B2]">
                      {rx.prescribed_date}
                    </span>
                    {rx.verification_status === "pending_review" ? (
                      <span className="rounded-full border border-[#FBBF24]/35 bg-[#FBBF24]/15 px-2.5 py-0.5 text-xs font-semibold text-[#FDE68A]">
                        Needs Confirmation
                      </span>
                    ) : rx.record_mode === "historical_archive" ? (
                      <span className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/8 px-2.5 py-0.5 text-xs font-semibold text-[#C9BDDC]">
                        <Archive className="h-3 w-3" aria-hidden="true" />
                        Past Record
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full border border-[#4ADE80]/30 bg-[#4ADE80]/15 px-2.5 py-0.5 text-xs font-semibold text-[#86EFAC]">
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                        Active
                      </span>
                    )}
                  </div>
                  {rx.diagnosis && (
                    <p className="mt-1 text-xs text-[#C9BDDC]">Diagnosis: {rx.diagnosis}</p>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => openVerificationGate(rx)}
                    className="btn-secondary rounded-full px-3.5 text-xs font-semibold"
                  >
                    {rx.verification_status === "pending_review" ? "Review & Confirm" : "Edit"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(rx.id)}
                    aria-label="Delete prescription"
                    className="flex h-10 w-10 cursor-pointer items-center justify-center rounded-full border border-[#FB7185]/35 bg-[#FB7185]/12 text-[#FDA4AF] hover:bg-[#FB7185]/25"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {rx.medications.map((m) => (
                  <div key={m.id} className="glass-tile p-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Pill className="h-4 w-4 text-[#A78BFA]" aria-hidden="true" />
                        <span className="font-heading text-sm font-bold text-white">
                          {m.brand_name}
                        </span>
                        <span className="font-mono-num text-xs text-[#C9BDDC]">
                          {m.strength_label}
                        </span>
                      </div>
                      <span className="rounded-lg border border-white/15 bg-white/10 px-2 py-0.5 font-mono-num text-xs font-semibold text-[#DDD6FE]">
                        {m.frequency_pattern}
                      </span>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {m.ingredients.map((ing, i) => (
                        <span
                          key={i}
                          className="rounded-md border border-[#60A5FA]/25 bg-[#60A5FA]/14 px-2 py-0.5 text-[11px] font-medium text-[#BFDBFE]"
                        >
                          {ing.generic} ({ing.drug_class})
                        </span>
                      ))}
                      {m.formulary_coverage !== "curated_verified" && (
                        <span className="rounded-md border border-[#FBBF24]/30 bg-[#FBBF24]/15 px-2 py-0.5 text-[11px] font-medium text-[#FDE68A]">
                          Confirm generic with pharmacist
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
