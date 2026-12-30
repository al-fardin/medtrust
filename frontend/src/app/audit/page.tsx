"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  ShieldCheck,
  RefreshCw,
  Copy,
  Check,
  MessageSquareQuote,
  Utensils,
  AlertTriangle,
} from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api, AuditFinding, SafetyAudit } from "@/lib/api";
import {
  TrafficLightPill,
  SeverityBadge,
  EmptyState,
  ErrorBanner,
  SkeletonCard,
} from "@/components/ui/ClinicalPrimitives";

function FindingSection({
  title,
  subtitle,
  items,
}: {
  title: string;
  subtitle: string;
  items: AuditFinding[];
}) {
  if (!items || items.length === 0) return null;
  return (
    <section className="clinical-card p-5">
      <div className="border-b border-white/10 pb-3">
        <h2 className="font-heading text-base font-bold text-white">{title}</h2>
        <p className="text-xs text-[#C9BDDC]">{subtitle}</p>
      </div>
      <div className="mt-4 space-y-3">
        {items.map((f) => (
          <div key={f.rule_id} className="glass-tile p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="font-heading text-sm font-bold text-white">{f.title}</h3>
              <SeverityBadge severity={f.severity} />
            </div>
            <p className="mt-2 text-xs leading-relaxed text-[#E5DDF5]">{f.explanation}</p>
            {f.recommendation && (
              <p className="mt-2.5 rounded-xl border border-[#8B5CF6]/30 bg-[#8B5CF6]/12 px-3 py-2 text-xs font-medium text-[#DDD6FE]">
                Guidance: {f.recommendation}
              </p>
            )}
            <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px] text-[#9889B2]">
              {f.involved_drugs?.map((d) => (
                <span
                  key={d}
                  className="rounded-lg border border-[#60A5FA]/30 bg-[#60A5FA]/15 px-2 py-0.5 font-semibold text-[#BFDBFE]"
                >
                  {d}
                </span>
              ))}
              {f.involved_biomarker && (
                <span className="rounded-lg border border-[#FBBF24]/30 bg-[#FBBF24]/15 px-2 py-0.5 font-mono-num font-semibold text-[#FDE68A]">
                  {f.involved_biomarker}
                </span>
              )}
              <span className="ml-auto">Reference: {f.citation}</span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export default function AuditPage() {
  const { activePatient, uiLang } = usePatient();
  const [audit, setAudit] = useState<SafetyAudit | null>(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [copied, setCopied] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const loadLatest = useCallback(async (pid: string) => {
    setLoading(true);
    setErr(null);
    try {
      const hist = await api.getAuditHistory(pid);
      if (hist.length > 0) setAudit(hist[0]);
      else setAudit(await api.runAudit(pid));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load safety check");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activePatient?.id) loadLatest(activePatient.id);
  }, [activePatient?.id, loadLatest]);

  async function handleRunFresh() {
    if (!activePatient) return;
    setRunning(true);
    setErr(null);
    try {
      setAudit(await api.runAudit(activePatient.id));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Safety check failed");
    } finally {
      setRunning(false);
    }
  }

  function handleCopyQuestions() {
    if (!audit) return;
    const txt = audit.findings.doctor_questions.map((q, i) => `${i + 1}. ${q}`).join("\n");
    navigator.clipboard.writeText(txt);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (!activePatient) {
    return (
      <EmptyState
        icon={ShieldCheck}
        title="Select a Family Profile"
        description="Choose a family member to check active medications, allergies, and lab results for safety conflicts."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="font-heading text-2xl font-bold text-white">
              {uiLang === "bn" ? "সেকেন্ড-অপিনিয়ন সেফটি চেক" : "Medication & Lab Safety Check"}
            </h1>
            {audit && <TrafficLightPill level={audit.overall_risk} />}
          </div>
          <p className="mt-1 text-sm text-[#C9BDDC]">
            Checks your active prescriptions, allergies, conditions, and latest lab results for
            duplicate ingredients, drug interactions, and important precautions.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRunFresh}
          disabled={running}
          className="btn-primary inline-flex items-center gap-2 rounded-full px-5 text-sm font-semibold disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${running ? "animate-spin" : ""}`} aria-hidden="true" />
          <span>{running ? "Checking Safety..." : "Refresh Safety Check"}</span>
        </button>
      </div>

      <div className="flex items-start gap-2.5 rounded-2xl border border-white/15 bg-white/6 px-4 py-3 text-xs text-[#E5DDF5]">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#FBBF24]" aria-hidden="true" />
        <span>
          <strong className="text-white">Safety Principle:</strong> Never stop or change a
          prescribed medicine on your own based on an automated alert. Use the verified questions
          below to confirm safely with your doctor or pharmacist.
        </span>
      </div>

      {err && <ErrorBanner message={err} onRetry={handleRunFresh} />}

      {loading ? (
        <div className="space-y-4">
          <SkeletonCard lines={4} />
          <SkeletonCard lines={4} />
        </div>
      ) : !audit ? null : (
        <div className="space-y-5">
          <FindingSection
            title="Allergy Conflicts"
            subtitle="Active ingredients matching recorded allergies"
            items={audit.findings.allergy_alerts}
          />
          <FindingSection
            title="Pregnancy, Lactation & Pediatric Safeguards"
            subtitle="Age and maternal-specific medication precautions"
            items={audit.findings.population_gates}
          />
          <FindingSection
            title="Duplicate Active Ingredients & Same-Class Overlap"
            subtitle="Detects hidden duplicate ingredients across combination tablets and multiple doctors"
            items={audit.findings.duplicate_ingredients}
          />
          <FindingSection
            title="Drug–Drug Interactions"
            subtitle="Clinically significant medication combinations to review"
            items={audit.findings.drug_drug_interactions}
          />
          <FindingSection
            title="Medication & Lab / Condition Conflicts"
            subtitle="Cross-checked against latest lab biomarkers and health conditions"
            items={[
              ...audit.findings.drug_lab_contraindications,
              ...audit.findings.drug_condition_conflicts,
            ]}
          />
          <FindingSection
            title="Multi-Doctor Reconciliation Notes"
            subtitle="Active prescriptions from multiple clinics & coverage notes"
            items={[
              ...audit.findings.temporal_conflicts,
              ...audit.findings.unlisted_formulary_notices,
            ]}
          />

          {audit.findings.drug_food_warnings.length > 0 && (
            <section className="clinical-card p-5">
              <div className="flex items-center gap-2 border-b border-white/10 pb-3">
                <Utensils className="h-4 w-4 text-[#A78BFA]" aria-hidden="true" />
                <div>
                  <h2 className="font-heading text-base font-bold text-white">
                    Food &amp; Lifestyle Guard
                  </h2>
                  <p className="text-xs text-[#C9BDDC]">
                    Dietary habits that improve safety and absorption
                  </p>
                </div>
              </div>
              <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                {audit.findings.drug_food_warnings.map((f) => (
                  <div key={f.rule_id} className="glass-tile p-3.5">
                    <div className="font-heading text-sm font-bold text-white">{f.title}</div>
                    <p className="mt-1.5 text-xs leading-relaxed text-[#C9BDDC]">{f.explanation}</p>
                    <div className="mt-2 text-[11px] text-[#9889B2]">Reference: {f.citation}</div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {audit.findings.doctor_questions.length > 0 && (
            <section className="clinical-card border-[#8B5CF6]/40 bg-[#8B5CF6]/12 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/12 pb-3">
                <div className="flex items-center gap-2">
                  <MessageSquareQuote className="h-5 w-5 text-[#C4B5FD]" aria-hidden="true" />
                  <div>
                    <h2 className="font-heading text-base font-bold text-white">
                      Questions to Ask Your Doctor
                    </h2>
                    <p className="text-xs text-[#DDD6FE]">
                      Clear, respectful checklist ready for your next visit
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleCopyQuestions}
                  className="btn-secondary inline-flex items-center gap-1.5 rounded-full px-4 text-xs font-semibold"
                >
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-[#4ADE80]" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" /> Copy Checklist
                    </>
                  )}
                </button>
              </div>
              <ol className="mt-4 list-decimal space-y-2.5 pl-5 text-sm text-[#F5F0FF]">
                {audit.findings.doctor_questions.map((q, i) => (
                  <li key={i} className="leading-relaxed">
                    {q}
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
