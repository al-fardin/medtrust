"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowLeftRight,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  ExternalLink,
  Pill,
  Building2,
  Banknote,
  Sparkles,
  CheckCircle2,
  XCircle,
  MessageSquareQuote,
} from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api, MedicineCompareResult, MedicineLookupProfile, Prescription } from "@/lib/api";
import { ErrorBanner } from "@/components/ui/ClinicalPrimitives";

const SAMPLE_PAIRS = [
  { label: "Seclo 20 vs Losectil 20", a: "Seclo 20", b: "Losectil 20", hint: "Same Omeprazole" },
  { label: "Bizoran 5/20 vs Olmevas AM 5/20", a: "Bizoran 5/20", b: "Olmevas AM 5/20", hint: "Same FDC (Live MedEx)" },
  { label: "Bizoran 5/20 vs Amlocard 5", a: "Bizoran 5/20", b: "Amlocard 5", hint: "Missing 2nd generic!" },
  { label: "Seclo 20 vs Sergel 20", a: "Seclo 20", b: "Sergel 20", hint: "Different molecule" },
];

function MedicineProfileCard({
  roleLabel,
  accent,
  med,
}: {
  roleLabel: string;
  accent: string;
  med: MedicineLookupProfile;
}) {
  return (
    <article className="clinical-card flex flex-col justify-between p-5">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
          <span className="text-[11px] font-bold uppercase tracking-wider text-[#C4B5FD]">
            {roleLabel}
          </span>
          <span
            className="rounded-full border px-2.5 py-0.5 text-[10px] font-semibold"
            style={{
              borderColor: `${accent}55`,
              backgroundColor: `${accent}20`,
              color: accent,
            }}
          >
            {med.source}
          </span>
        </div>

        <div className="mt-3.5 flex items-baseline justify-between gap-2">
          <h3 className="font-heading text-xl font-bold text-white">
            {med.brand_name || "Unknown"}
          </h3>
          {med.dosage_form && (
            <span className="rounded-full border border-white/14 bg-white/8 px-2.5 py-0.5 text-[11px] font-medium text-[#E5DDF5]">
              {med.dosage_form}
            </span>
          )}
        </div>
        {med.corrected_from && (
          <div className="mt-2 inline-flex items-center rounded-xl border border-[#FBBF24]/40 bg-[#FBBF24]/15 px-2.5 py-1 text-[11px] font-semibold text-[#FDE68A]">
            Auto-corrected spelling: &quot;{med.corrected_from}&quot; → {med.brand_name}
          </div>
        )}

        {med.found ? (
          <div className="mt-4 space-y-3 text-xs">
            <div className="glass-tile p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-[#9889B2]">
                Active Generic Ingredient(s)
              </div>
              <div className="mt-1 font-semibold text-white">{med.generic_raw}</div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {med.normalized_ingredients.map((ing) => (
                  <span
                    key={ing}
                    className="rounded-lg border border-[#60A5FA]/30 bg-[#60A5FA]/15 px-2 py-0.5 font-mono-num text-[11px] font-semibold capitalize text-[#BFDBFE]"
                  >
                    {ing}
                  </span>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="glass-tile p-3">
                <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-[#9889B2]">
                  <Pill className="h-3 w-3 text-[#A78BFA]" aria-hidden="true" /> Strength
                </div>
                <div className="mt-1 font-mono-num text-sm font-bold text-white">
                  {med.strength || "Not listed"}
                </div>
              </div>

              <div className="glass-tile p-3">
                <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-[#9889B2]">
                  <Banknote className="h-3 w-3 text-[#4ADE80]" aria-hidden="true" /> Unit Price
                </div>
                <div className="mt-1 font-mono-num text-sm font-bold text-[#86EFAC]">
                  {med.unit_price_bdt || "—"}
                </div>
              </div>
            </div>

            {med.manufacturer && (
              <div className="flex items-center gap-2 text-xs text-[#C9BDDC]">
                <Building2 className="h-3.5 w-3.5 shrink-0 text-[#A78BFA]" aria-hidden="true" />
                <span>{med.manufacturer}</span>
              </div>
            )}
          </div>
        ) : (
          <p className="mt-3 text-xs leading-relaxed text-[#FDE68A]">
            Could not automatically locate verified composition for &quot;{med.brand_name}&quot;.
            Check the generic name printed on the strip.
          </p>
        )}
      </div>

      {med.source_url && (
        <div className="mt-4 border-t border-white/10 pt-3">
          <a
            href={med.source_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#C4B5FD] hover:text-white"
          >
            <span>Open on MedEx / Source</span>
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        </div>
      )}
    </article>
  );
}

export default function ComparePage() {
  const { activePatient, uiLang } = usePatient();
  const [prescribed, setPrescribed] = useState("");
  const [pharmacy, setPharmacy] = useState("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<MedicineCompareResult | null>(null);
  const [activeMeds, setActiveMeds] = useState<{ brand: string; strength: string }[]>([]);

  useEffect(() => {
    if (!activePatient?.id) {
      setActiveMeds([]);
      return;
    }
    api
      .listPrescriptions(activePatient.id)
      .then((rxs: Prescription[]) => {
        const list: { brand: string; strength: string }[] = [];
        for (const rx of rxs) {
          for (const m of rx.medications) {
            if (m.status === "active") {
              list.push({ brand: m.brand_name, strength: m.strength_label });
            }
          }
        }
        setActiveMeds(list);
      })
      .catch(() => setActiveMeds([]));
  }, [activePatient?.id]);

  async function runCompare(a?: string, b?: string) {
    const medA = (a ?? prescribed).trim();
    const medB = (b ?? pharmacy).trim();
    if (!medA || !medB) {
      setErr("Enter both the doctor's prescribed medicine and the pharmacy's given medicine.");
      return;
    }
    if (a !== undefined) setPrescribed(a);
    if (b !== undefined) setPharmacy(b);
    setLoading(true);
    setErr(null);
    try {
      const res = await api.compareMedicines(medA, medB);
      setResult(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not compare medicines right now.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Header */}
      <div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="font-heading text-2xl font-bold text-white">
            {uiLang === "bn"
              ? "ফার্মেসির ওষুধ যাচাই (Brand Comparator)"
              : "Pharmacy Brand & Generic Checker"}
          </h1>
          <span className="rounded-full border border-[#4ADE80]/30 bg-[#4ADE80]/15 px-3 py-0.5 text-xs font-semibold text-[#86EFAC]">
            Live MedEx + International Fallback
          </span>
        </div>
        <p className="mt-1 text-sm text-[#C9BDDC]">
          {uiLang === "bn"
            ? "ফার্মেসি ডাক্তারের লেখা ব্র্যান্ডের বদলে অন্য ব্র্যান্ড দিয়েছে? MedEx বাংলাদেশ ও আন্তর্জাতিক ডেটাবেজ থেকে সাথে সাথে মিলিয়ে দেখুন দুটি আসলেই একই ওষুধ কি না।"
            : "Pharmacy gave you a different brand than your doctor prescribed? Instantly cross-check active generic ingredients, strength, dosage form, and MedEx Bangladesh unit prices."}
        </p>
      </div>

      {err && <ErrorBanner message={err} />}

      {/* Comparison Input Studio */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          runCompare();
        }}
        className="clinical-card space-y-4 p-5"
      >
        <div className="grid grid-cols-1 items-end gap-3 md:grid-cols-11">
          <div className="md:col-span-5">
            <label htmlFor="med-prescribed" className="mb-1.5 block text-xs font-semibold text-[#C4B5FD]">
              {uiLang === "bn" ? "১. ডাক্তারের প্রেসক্রিপশনের ওষুধ *" : "1. Doctor's Prescribed Medicine *"}
            </label>
            <input
              id="med-prescribed"
              type="text"
              required
              value={prescribed}
              onChange={(e) => setPrescribed(e.target.value)}
              placeholder="e.g., Bizoran 5/20 or Seclo 20"
              className="glass-input min-h-[46px] w-full px-4 text-sm font-medium"
            />
          </div>

          <div className="flex justify-center md:col-span-1">
            <button
              type="button"
              onClick={() => {
                const tmp = prescribed;
                setPrescribed(pharmacy);
                setPharmacy(tmp);
              }}
              aria-label="Swap medicines"
              className="flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-white/15 bg-white/8 text-[#C4B5FD] transition-colors hover:bg-white/16 hover:text-white"
            >
              <ArrowLeftRight className="h-4 w-4" />
            </button>
          </div>

          <div className="md:col-span-5">
            <label htmlFor="med-pharmacy" className="mb-1.5 block text-xs font-semibold text-[#60A5FA]">
              {uiLang === "bn" ? "২. ফার্মেসির দেওয়া বিকল্প ওষুধ *" : "2. Pharmacy's Given Medicine *"}
            </label>
            <input
              id="med-pharmacy"
              type="text"
              required
              value={pharmacy}
              onChange={(e) => setPharmacy(e.target.value)}
              placeholder="e.g., Olmevas AM 5/20 or Losectil 20"
              className="glass-input min-h-[46px] w-full px-4 text-sm font-medium"
            />
          </div>
        </div>

        {/* One-Tap Pick from Patient's Active Prescriptions */}
        {activeMeds.length > 0 && (
          <div className="space-y-1.5">
            <div className="text-[11px] font-semibold text-[#9889B2]">
              {uiLang === "bn"
                ? `${activePatient?.name}-এর চলমান প্রেসক্রিপশন থেকে বেছে নিন:`
                : `Quick-pick from ${activePatient?.name}'s active prescriptions:`}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {activeMeds.map((m, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => setPrescribed(`${m.brand} ${m.strength}`.trim())}
                  className="cursor-pointer rounded-full border border-white/12 bg-white/6 px-3 py-1 text-xs font-medium text-[#E5DDF5] transition-colors hover:border-[#A78BFA]/60 hover:bg-[#8B5CF6]/20"
                >
                  {m.brand} <span className="font-mono-num text-[#B8A9D1]">{m.strength}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-3">
          {/* Quick Example Presets */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#9889B2]">
              <Sparkles className="h-3 w-3 text-[#A78BFA]" /> Try:
            </span>
            {SAMPLE_PAIRS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => runCompare(p.a, p.b)}
                className="cursor-pointer rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] font-medium text-[#C9BDDC] transition-colors hover:border-[#A78BFA]/50 hover:text-white"
              >
                {p.label}
              </button>
            ))}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="btn-primary inline-flex items-center gap-2 rounded-full px-6 text-sm font-semibold disabled:opacity-50"
          >
            <ArrowLeftRight className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>
              {loading
                ? uiLang === "bn"
                  ? "MedEx থেকে যাচাই হচ্ছে..."
                  : "Checking MedEx..."
                : uiLang === "bn"
                  ? "তুলনা ও যাচাই করুন"
                  : "Compare Medicines"}
            </span>
          </button>
        </div>
      </form>

      {/* Live Comparison Result */}
      {result && (
        <div className="space-y-5">
          {/* Verdict Hero Banner */}
          <section
            className={`rounded-3xl border p-5 backdrop-blur-xl sm:p-6 ${
              result.risk_level === "green"
                ? "border-[#4ADE80]/45 bg-[#4ADE80]/14"
                : result.risk_level === "amber"
                  ? "border-[#FBBF24]/45 bg-[#FBBF24]/14"
                  : "border-[#FB7185]/50 bg-[#FB7185]/16"
            }`}
          >
            <div className="flex items-start gap-4">
              <div
                className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${
                  result.risk_level === "green"
                    ? "bg-[#4ADE80]/20 text-[#4ADE80]"
                    : result.risk_level === "amber"
                      ? "bg-[#FBBF24]/20 text-[#FBBF24]"
                      : "bg-[#FB7185]/20 text-[#FB7185]"
                }`}
              >
                {result.risk_level === "green" ? (
                  <ShieldCheck className="h-7 w-7" />
                ) : result.risk_level === "amber" ? (
                  <AlertTriangle className="h-7 w-7" />
                ) : (
                  <ShieldAlert className="h-7 w-7" />
                )}
              </div>

              <div className="min-w-0 flex-1 space-y-2">
                <h2 className="font-heading text-xl font-bold text-white">
                  {uiLang === "bn" ? result.headline_bn : result.headline_en}
                </h2>
                <p className="text-xs font-medium text-[#E5DDF5]">
                  {uiLang === "bn" ? result.headline_en : result.headline_bn}
                </p>
                <p className="text-sm leading-relaxed text-[#F8F5FF]">
                  {uiLang === "bn" ? result.explanation_bn : result.explanation_en}
                </p>

                {/* Ingredient Diff & Match Pills */}
                <div className="flex flex-wrap gap-2 pt-1">
                  {result.matched_ingredients.map((m) => (
                    <span
                      key={m}
                      className="inline-flex items-center gap-1 rounded-full border border-[#4ADE80]/35 bg-[#4ADE80]/15 px-3 py-1 text-xs font-semibold capitalize text-[#86EFAC]"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Match: {m}
                    </span>
                  ))}
                  {result.missing_in_pharmacy.map((m) => (
                    <span
                      key={m}
                      className="inline-flex items-center gap-1 rounded-full border border-[#FB7185]/45 bg-[#FB7185]/20 px-3 py-1 text-xs font-semibold capitalize text-[#FFE4E6]"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Missing in Pharmacy Med: {m}
                    </span>
                  ))}
                  {result.extra_in_pharmacy.map((m) => (
                    <span
                      key={m}
                      className="inline-flex items-center gap-1 rounded-full border border-[#FBBF24]/45 bg-[#FBBF24]/20 px-3 py-1 text-xs font-semibold capitalize text-[#FEF3C7]"
                    >
                      <AlertTriangle className="h-3.5 w-3.5" /> Different Ingredient: {m}
                    </span>
                  ))}
                  {result.price_note && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-black/25 px-3 py-1 font-mono-num text-xs font-semibold text-white">
                      <Banknote className="h-3.5 w-3.5 text-[#4ADE80]" /> {result.price_note}
                    </span>
                  )}
                </div>

                {/* Ready-to-Ask Pharmacist / Doctor Card */}
                {result.pharmacist_question && (
                  <div className="mt-3 flex items-start gap-2 rounded-2xl border border-white/15 bg-black/25 p-3 text-xs text-[#F5F0FF]">
                    <MessageSquareQuote className="mt-0.5 h-4 w-4 shrink-0 text-[#C4B5FD]" />
                    <div>
                      <span className="font-bold text-[#DDD6FE]">Say to Pharmacist / Doctor: </span>
                      {result.pharmacist_question}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </section>

          {/* Side-by-Side Verified MedEx Drug Profiles */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <MedicineProfileCard
              roleLabel="Doctor's Prescribed Medicine"
              accent="#C4B5FD"
              med={result.prescribed}
            />
            <MedicineProfileCard
              roleLabel="Pharmacy's Given Medicine"
              accent="#60A5FA"
              med={result.pharmacy}
            />
          </div>
        </div>
      )}
    </div>
  );
}
