"use client";

import React, { useEffect, useState, useCallback } from "react";
import { HeartPulse, Plus, Trash2, Pill } from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api, SymptomLog } from "@/lib/api";
import {
  EmergencyBanner,
  EmptyState,
  ErrorBanner,
  SkeletonCard,
} from "@/components/ui/ClinicalPrimitives";

export default function SymptomsPage() {
  const { activePatient, uiLang } = usePatient();
  const [logs, setLogs] = useState<SymptomLog[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [emgTriggers, setEmgTriggers] = useState<{ condition: string; action: string }[]>([]);

  const [text, setText] = useState("");
  const [severity, setSeverity] = useState(2);
  const [bpSys, setBpSys] = useState("");
  const [bpDia, setBpDia] = useState("");
  const [glucose, setGlucose] = useState("");
  const [hr, setHr] = useState("");
  const [tempF, setTempF] = useState("");

  const loadLogs = useCallback(async (pid: string) => {
    setLoading(true);
    setErr(null);
    try {
      setLogs(await api.listSymptoms(pid));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load symptoms");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activePatient?.id) loadLogs(activePatient.id);
  }, [activePatient?.id, loadLogs]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!activePatient || !text.trim()) return;
    setSaving(true);
    setErr(null);
    setEmgTriggers([]);
    try {
      const created = await api.createSymptom({
        patient_id: activePatient.id,
        symptom_text: text.trim(),
        severity,
        vitals: {
          bp_sys: bpSys ? Number(bpSys) : null,
          bp_dia: bpDia ? Number(bpDia) : null,
          fasting_glucose: glucose ? Number(glucose) : null,
          heart_rate: hr ? Number(hr) : null,
          temp_f: tempF ? Number(tempF) : null,
        },
      });
      if (created.emergency_alert?.triggered) {
        setEmgTriggers(created.emergency_alert.triggers);
      }
      setText("");
      setBpSys("");
      setBpDia("");
      setGlucose("");
      setHr("");
      setTempF("");
      await loadLogs(activePatient.id);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not save entry");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    if (!activePatient) return;
    await api.deleteSymptom(id);
    await loadLogs(activePatient.id);
  }

  if (!activePatient) {
    return (
      <EmptyState
        icon={HeartPulse}
        title="Select a Family Profile"
        description="Track daily symptoms and vitals with automatic active-medication side-effect checks."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold text-white">
          {uiLang === "bn" ? "উপসর্গ ও ভাইটালস লগ" : "Symptoms & Vitals Tracker"}
        </h1>
        <p className="mt-1 text-sm text-[#C9BDDC]">
          Log daily symptoms alongside BP, blood sugar, or fever to check for known medication
          side-effects and urgent thresholds.
        </p>
      </div>

      <EmergencyBanner triggers={emgTriggers} />
      {err && <ErrorBanner message={err} />}

      <form onSubmit={handleSubmit} className="clinical-card space-y-4 p-5">
        <div>
          <label htmlFor="symptom-input" className="mb-1.5 block text-xs font-semibold text-[#C9BDDC]">
            Describe Symptom or Discomfort (English / বাংলা / Banglish) *
          </label>
          <textarea
            id="symptom-input"
            required
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="e.g., Mild ankle swelling and dizziness after morning tablet / পা ফুলে আছে ও মাথা ঘুরছে"
            className="glass-input w-full px-3.5 py-2.5 text-sm"
          />
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Severity</label>
            <select
              value={severity}
              onChange={(e) => setSeverity(Number(e.target.value))}
              className="glass-input w-full px-3 py-2 text-sm font-mono-num"
            >
              <option value={1}>1 — Mild</option>
              <option value={2}>2 — Noticeable</option>
              <option value={3}>3 — Moderate</option>
              <option value={4}>4 — Severe</option>
              <option value={5}>5 — Urgent</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">BP Systolic</label>
            <input
              type="number"
              placeholder="120"
              value={bpSys}
              onChange={(e) => setBpSys(e.target.value)}
              className="glass-input w-full px-3 py-2 text-sm font-mono-num"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">BP Diastolic</label>
            <input
              type="number"
              placeholder="80"
              value={bpDia}
              onChange={(e) => setBpDia(e.target.value)}
              className="glass-input w-full px-3 py-2 text-sm font-mono-num"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Glucose</label>
            <input
              type="number"
              placeholder="115"
              value={glucose}
              onChange={(e) => setGlucose(e.target.value)}
              className="glass-input w-full px-3 py-2 text-sm font-mono-num"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Pulse</label>
            <input
              type="number"
              placeholder="72"
              value={hr}
              onChange={(e) => setHr(e.target.value)}
              className="glass-input w-full px-3 py-2 text-sm font-mono-num"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Temp (°F)</label>
            <input
              type="number"
              step="0.1"
              placeholder="98.6"
              value={tempF}
              onChange={(e) => setTempF(e.target.value)}
              className="glass-input w-full px-3 py-2 text-sm font-mono-num"
            />
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="btn-primary inline-flex items-center gap-2 rounded-full px-5 text-sm font-semibold disabled:opacity-50"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>{saving ? "Checking Active Meds..." : "Log & Check Side-Effects"}</span>
          </button>
        </div>
      </form>

      {loading ? (
        <SkeletonCard lines={4} />
      ) : logs.length === 0 ? (
        <EmptyState
          icon={HeartPulse}
          title="No Symptom Entries Yet"
          description="Log any new discomfort, dizziness, cough, or daily vitals above."
        />
      ) : (
        <div className="space-y-4">
          {logs.map((log) => (
            <article key={log.id} className="clinical-card p-5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <span className="font-mono-num text-xs text-[#9889B2]">
                    {log.logged_at.replace("T", " ")}
                  </span>
                  <p className="mt-1 text-sm font-semibold text-white">{log.symptom_text}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded-full border border-white/15 bg-white/8 px-3 py-1 font-mono-num text-xs font-semibold text-[#E5DDF5]">
                    Severity {log.severity}/5
                  </span>
                  <button
                    type="button"
                    onClick={() => handleDelete(log.id)}
                    aria-label="Delete symptom log"
                    className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-full text-[#FDA4AF] hover:bg-[#FB7185]/15"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {Object.values(log.vitals || {}).some((v) => v != null) && (
                <div className="mt-3 flex flex-wrap gap-2 text-xs font-mono-num text-[#E5DDF5]">
                  {log.vitals.bp_sys != null && (
                    <span className="rounded-lg border border-white/12 bg-white/6 px-2.5 py-1">
                      BP: {log.vitals.bp_sys}/{log.vitals.bp_dia ?? "?"} mmHg
                    </span>
                  )}
                  {log.vitals.fasting_glucose != null && (
                    <span className="rounded-lg border border-white/12 bg-white/6 px-2.5 py-1">
                      Glucose: {log.vitals.fasting_glucose} mg/dL
                    </span>
                  )}
                  {log.vitals.heart_rate != null && (
                    <span className="rounded-lg border border-white/12 bg-white/6 px-2.5 py-1">
                      HR: {log.vitals.heart_rate} bpm
                    </span>
                  )}
                  {log.vitals.temp_f != null && (
                    <span className="rounded-lg border border-white/12 bg-white/6 px-2.5 py-1">
                      Temp: {log.vitals.temp_f}°F
                    </span>
                  )}
                </div>
              )}

              {log.correlated_med_notes.length > 0 && (
                <div className="mt-3.5 space-y-2 border-t border-white/10 pt-3">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#FBBF24]">
                    Possible Active Medication Side-Effect Match
                  </div>
                  {log.correlated_med_notes.map((n, i) => (
                    <div
                      key={i}
                      className="flex items-start gap-2.5 rounded-xl border border-[#FBBF24]/30 bg-[#FBBF24]/12 p-3 text-xs text-[#FEF3C7]"
                    >
                      <Pill className="mt-0.5 h-4 w-4 shrink-0 text-[#FBBF24]" aria-hidden="true" />
                      <div>
                        <span className="font-bold text-white">
                          {n.brand_name} ({n.generic_names.join(" + ")})
                        </span>{" "}
                        — matched: <span className="font-semibold text-[#FDE68A]">{n.matched_effect}</span>.{" "}
                        {n.guidance}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
