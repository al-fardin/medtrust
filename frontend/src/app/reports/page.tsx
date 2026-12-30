"use client";

import React, { useEffect, useState } from "react";
import { ClipboardList, Printer, ShieldAlert, PhoneCall } from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api } from "@/lib/api";
import { EmptyState, ErrorBanner, SkeletonCard, TrafficLightPill } from "@/components/ui/ClinicalPrimitives";

interface DoctorBrief {
  generated_date: string;
  patient: {
    name: string;
    age: number;
    sex: string;
    weight_kg?: number | null;
    blood_group?: string | null;
    is_pregnant: boolean;
    allergies: string[];
    chronic_conditions: string[];
  };
  overall_risk: "green" | "amber" | "red";
  active_medications: {
    brand_name: string;
    strength_label: string;
    frequency_pattern: string;
    meal_relation: string;
    ingredients: { generic: string; drug_class: string }[];
  }[];
  latest_biomarkers: {
    test_name: string;
    value_numeric: number;
    unit: string;
    ref_low?: number | null;
    ref_high?: number | null;
    status: string;
    measured_date: string;
  }[];
  recent_symptoms: { logged_at: string; symptom_text: string; severity: number }[];
  priority_safety_flags: { title: string; severity: string; citation: string }[];
  doctor_questions: string[];
  clinical_notice: string;
}

interface SosCard {
  patient_name: string;
  age: number;
  sex: string;
  blood_group: string;
  is_pregnant: boolean;
  allergies: string[];
  chronic_conditions: string[];
  active_medications: { brand_name: string; generics: string[]; strength: string; schedule: string }[];
  emergency_contact: { name?: string; phone?: string; relation?: string };
  updated_date: string;
}

export default function ReportsPage() {
  const { activePatient, uiLang } = usePatient();
  const [brief, setBrief] = useState<DoctorBrief | null>(null);
  const [sos, setSos] = useState<SosCard | null>(null);
  const [tab, setTab] = useState<"brief" | "sos">("brief");
  const [showBanglaSummary, setShowBanglaSummary] = useState(true);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!activePatient?.id) return;
    setLoading(true);
    setErr(null);
    Promise.all([api.getDoctorBrief(activePatient.id), api.getSosCard(activePatient.id)])
      .then(([b, s]) => {
        setBrief(b as unknown as DoctorBrief);
        setSos(s as unknown as SosCard);
      })
      .catch((e) => setErr(e instanceof Error ? e.message : "Could not prepare clinical reports"))
      .finally(() => setLoading(false));
  }, [activePatient?.id]);

  if (!activePatient) {
    return (
      <EmptyState
        icon={ClipboardList}
        title="Select a Family Profile"
        description="Prepare a 1-Page Doctor Visit Brief and Emergency SOS Card for your family member."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold text-white">
            {uiLang === "bn" ? "ডক্টর ভিজিট ব্রিফ ও ইমার্জেন্সি SOS কার্ড" : "1-Page Doctor Brief & SOS Card"}
          </h1>
          <p className="mt-1 text-sm text-[#C9BDDC]">
            Clean clinical summaries that automatically print on crisp white paper for your doctor.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex rounded-full border border-white/14 bg-white/8 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setTab("brief")}
              className={`min-h-[34px] cursor-pointer rounded-full px-3.5 transition-colors ${
                tab === "brief" ? "bg-[#8B5CF6] text-white" : "text-[#C9BDDC] hover:text-white"
              }`}
            >
              1-Page Doctor Brief
            </button>
            <button
              type="button"
              onClick={() => setTab("sos")}
              className={`min-h-[34px] cursor-pointer rounded-full px-3.5 transition-colors ${
                tab === "sos" ? "bg-[#FB7185] text-white" : "text-[#C9BDDC] hover:text-white"
              }`}
            >
              Emergency SOS Card
            </button>
          </div>
          <button
            type="button"
            onClick={() => window.print()}
            className="btn-primary inline-flex items-center gap-2 rounded-full px-5 text-sm font-semibold"
          >
            <Printer className="h-4 w-4" aria-hidden="true" />
            <span>Print / Save PDF</span>
          </button>
        </div>
      </div>

      {err && <ErrorBanner message={err} />}

      {loading ? (
        <SkeletonCard lines={8} />
      ) : tab === "brief" && brief ? (
        <article className="clinical-card mx-auto max-w-4xl space-y-5 p-6 sm:p-8">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-white/15 pb-4">
            <div>
              <div className="text-xs font-bold uppercase tracking-widest text-[#C4B5FD]">
                MedTrust • Patient-Prepared Clinical Consultation Summary
              </div>
              <h2 className="mt-1 font-heading text-2xl font-bold text-white">
                {brief.patient.name}
              </h2>
              <p className="mt-0.5 text-xs text-[#C9BDDC]">
                Age: {brief.patient.age}y • Sex: {brief.patient.sex}
                {brief.patient.weight_kg ? ` • Weight: ${brief.patient.weight_kg} kg` : ""}
                {brief.patient.blood_group ? ` • Blood: ${brief.patient.blood_group}` : ""}
                {brief.patient.is_pregnant ? " • PREGNANT" : ""}
              </p>
            </div>
            <div className="text-right">
              <div className="font-mono-num text-xs text-[#9889B2]">Date: {brief.generated_date}</div>
              <div className="mt-1.5">
                <TrafficLightPill level={brief.overall_risk} />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-2xl border border-[#FB7185]/35 bg-[#FB7185]/12 p-3.5">
              <div className="text-[11px] font-bold uppercase tracking-wider text-[#FDA4AF]">
                Recorded Allergies
              </div>
              <div className="mt-1 text-sm font-semibold text-white">
                {brief.patient.allergies.length > 0 ? brief.patient.allergies.join(", ") : "None recorded"}
              </div>
            </div>
            <div className="glass-tile p-3.5">
              <div className="text-[11px] font-bold uppercase tracking-wider text-[#C9BDDC]">
                Chronic Conditions
              </div>
              <div className="mt-1 text-sm font-semibold text-white">
                {brief.patient.chronic_conditions.length > 0
                  ? brief.patient.chronic_conditions.join(", ")
                  : "None recorded"}
              </div>
            </div>
          </div>

          <div>
            <h3 className="font-heading text-sm font-bold uppercase tracking-wider text-[#C4B5FD]">
              Current Active Medications ({brief.active_medications.length})
            </h3>
            <div className="mt-2 overflow-x-auto rounded-2xl border border-white/10">
              <table className="w-full text-left text-xs text-[#E5DDF5]">
                <thead className="bg-white/8 text-[#C9BDDC]">
                  <tr>
                    <th className="px-3 py-2.5">Brand</th>
                    <th className="px-3 py-2.5">Active Generic(s)</th>
                    <th className="px-3 py-2.5">Strength</th>
                    <th className="px-3 py-2.5">Schedule</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10">
                  {brief.active_medications.map((m, i) => (
                    <tr key={i}>
                      <td className="px-3 py-2.5 font-semibold text-white">{m.brand_name}</td>
                      <td className="px-3 py-2.5 text-[#C9BDDC]">
                        {m.ingredients.map((g) => g.generic).join(" + ")}
                      </td>
                      <td className="px-3 py-2.5 font-mono-num">{m.strength_label}</td>
                      <td className="px-3 py-2.5 font-mono-num">{m.frequency_pattern}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {brief.latest_biomarkers.length > 0 && (
            <div>
              <h3 className="font-heading text-sm font-bold uppercase tracking-wider text-[#C4B5FD]">
                Latest Key Biomarkers
              </h3>
              <div className="mt-2 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                {brief.latest_biomarkers.map((b, i) => (
                  <div
                    key={i}
                    className={`rounded-2xl border p-3 text-xs ${
                      b.status !== "normal"
                        ? "border-[#FBBF24]/35 bg-[#FBBF24]/12"
                        : "border-white/10 bg-white/6"
                    }`}
                  >
                    <div className="font-semibold text-white">{b.test_name}</div>
                    <div className="mt-0.5 font-mono-num text-sm font-bold text-white">
                      {b.value_numeric} <span className="text-[11px] font-normal text-[#C9BDDC]">{b.unit}</span>
                    </div>
                    <div className="font-mono-num text-[10px] text-[#B8A9D1]">
                      {b.measured_date} • {b.status.toUpperCase()}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {brief.priority_safety_flags.length > 0 && (
            <div>
              <h3 className="font-heading text-sm font-bold uppercase tracking-wider text-[#FDA4AF]">
                Safety Flags for Physician Review
              </h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-[#F5F0FF]">
                {brief.priority_safety_flags.map((f, i) => (
                  <li key={i}>
                    <span className="font-semibold text-white">[{f.severity.toUpperCase()}] {f.title}</span>{" "}
                    <span className="text-[#9889B2]">({f.citation})</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {brief.doctor_questions.length > 0 && (
            <div className="glass-tile p-4">
              <h3 className="font-heading text-sm font-bold text-white">
                Patient Questions for Today&apos;s Visit
              </h3>
              <ol className="mt-2 list-decimal space-y-1 pl-5 text-xs text-[#E5DDF5]">
                {brief.doctor_questions.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ol>
            </div>
          )}

          <div className="no-print flex items-center justify-end">
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[#C9BDDC]">
              <input
                type="checkbox"
                checked={showBanglaSummary}
                onChange={(e) => setShowBanglaSummary(e.target.checked)}
              />
              Include Bangla Patient Takeaway Footer (বাংলা সারাংশ)
            </label>
          </div>

          {showBanglaSummary && (
            <div className="rounded-2xl border border-[#4ADE80]/30 bg-[#4ADE80]/12 p-3.5 text-xs text-[#DCFCE7]">
              <div className="font-heading font-bold text-[#86EFAC]">রোগী ও পরিবারের জন্য বাংলা সারাংশ</div>
              <p className="mt-1 leading-relaxed">
                বর্তমানে <strong className="font-mono-num text-white">{brief.active_medications.length}</strong>টি যাচাইকৃত ওষুধ চলছে এবং{" "}
                <strong className="font-mono-num text-white">{brief.priority_safety_flags.length}</strong>টি গুরুত্বপূর্ণ সেফটি পয়েন্ট ডাক্তারের সাথে যাচাই করার জন্য চিহ্নিত করা হয়েছে। নিজে কোনো ওষুধ বন্ধ না করে এই এক পৃষ্ঠার ব্রিফটি আপনার ডাক্তারকে দেখান।
              </p>
            </div>
          )}

          <p className="border-t border-white/10 pt-3 text-[11px] text-[#9889B2]">
            {brief.clinical_notice}
          </p>
        </article>
      ) : sos ? (
        <article className="clinical-card mx-auto max-w-xl border-2 border-[#FB7185]/60 p-6">
          <div className="flex items-center justify-between border-b border-[#FB7185]/40 pb-3">
            <div className="flex items-center gap-2.5 text-[#FDA4AF]">
              <ShieldAlert className="h-6 w-6 text-[#FB7185]" aria-hidden="true" />
              <div>
                <div className="font-heading text-lg font-extrabold tracking-tight text-white">
                  EMERGENCY MEDICAL SOS CARD
                </div>
                <div className="text-[11px] font-medium text-[#C9BDDC]">Updated {sos.updated_date}</div>
              </div>
            </div>
            <div className="rounded-2xl bg-[#E11D48] px-4 py-2 text-center text-white">
              <div className="text-[10px] font-semibold uppercase">Blood</div>
              <div className="font-mono-num text-xl font-bold">{sos.blood_group}</div>
            </div>
          </div>

          <div className="mt-4 space-y-3 text-sm">
            <div className="flex justify-between">
              <span className="font-heading text-lg font-bold text-white">{sos.patient_name}</span>
              <span className="font-mono-num text-[#C9BDDC]">
                {sos.age}y • {sos.sex}
              </span>
            </div>

            <div className="rounded-2xl border border-[#FB7185]/40 bg-[#FB7185]/15 p-3">
              <div className="text-[11px] font-bold uppercase text-[#FDA4AF]">CRITICAL ALLERGIES</div>
              <div className="mt-0.5 font-bold text-white">
                {sos.allergies.length > 0 ? sos.allergies.join(", ") : "No known drug allergies"}
              </div>
            </div>

            <div className="glass-tile p-3">
              <div className="text-[11px] font-bold uppercase text-[#C9BDDC]">CONDITIONS</div>
              <div className="mt-0.5 font-semibold text-white">
                {sos.chronic_conditions.length > 0 ? sos.chronic_conditions.join(", ") : "None listed"}
              </div>
            </div>

            <div className="glass-tile p-3">
              <div className="text-[11px] font-bold uppercase text-[#C9BDDC]">
                ACTIVE MEDICATIONS ({sos.active_medications.length})
              </div>
              <ul className="mt-1 space-y-1 text-xs text-[#E5DDF5]">
                {sos.active_medications.map((m, i) => (
                  <li key={i}>
                    • <span className="font-semibold text-white">{m.brand_name}</span> ({m.generics.join("+")}) —{" "}
                    <span className="font-mono-num text-[#C4B5FD]">
                      {m.strength} ({m.schedule})
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="flex items-center gap-3 rounded-2xl border border-[#4ADE80]/35 bg-[#4ADE80]/15 p-3 text-[#DCFCE7]">
              <PhoneCall className="h-5 w-5 shrink-0 text-[#4ADE80]" aria-hidden="true" />
              <div>
                <div className="text-[11px] font-bold uppercase text-[#86EFAC]">Emergency Contact</div>
                <div className="font-semibold text-white">
                  {sos.emergency_contact.name || "Not set"}{" "}
                  {sos.emergency_contact.relation ? `(${sos.emergency_contact.relation})` : ""} —{" "}
                  <span className="font-mono-num">{sos.emergency_contact.phone || "—"}</span>
                </div>
              </div>
            </div>
          </div>
        </article>
      ) : null}
    </div>
  );
}
