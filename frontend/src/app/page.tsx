"use client";

import React, { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  ShieldCheck,
  Clock,
  Activity,
  Sparkles,
  ScanLine,
  MessageCircleHeart,
  ClipboardList,
  AlertTriangle,
  ArrowUpRight,
  Pill,
  BarChart3,
  HeartPulse,
  ArrowLeftRight,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  PieChart,
  Pie,
} from "recharts";
import { usePatient } from "@/context/PatientContext";
import { api, DailySchedule, SafetyAudit, LabReport } from "@/lib/api";
import {
  TrafficLightPill,
  EmptyState,
  ErrorBanner,
  SkeletonCard,
  SeverityBadge,
} from "@/components/ui/ClinicalPrimitives";

export default function DashboardPage() {
  const { activePatient, refreshPatients, setActivePatientId, uiLang, loading: ctxLoading } = usePatient();
  const [schedule, setSchedule] = useState<DailySchedule | null>(null);
  const [audit, setAudit] = useState<SafetyAudit | null>(null);
  const [labs, setLabs] = useState<LabReport[]>([]);
  const [chartTab, setChartTab] = useState<"routine" | "labs" | "safety">("routine");
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [newAge, setNewAge] = useState("");
  const [newSex, setNewSex] = useState("male");
  const [err, setErr] = useState<string | null>(null);

  const loadOverview = useCallback(async (pid: string) => {
    setBusy(true);
    setErr(null);
    try {
      const [sched, audHist, labList] = await Promise.all([
        api.getSchedule(pid),
        api.getAuditHistory(pid),
        api.listLabs(pid),
      ]);
      setSchedule(sched);
      setLabs(labList);
      if (audHist.length > 0) {
        setAudit(audHist[0]);
      } else {
        const fresh = await api.runAudit(pid);
        setAudit(fresh);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load health overview");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (activePatient?.id) {
      loadOverview(activePatient.id);
    }
  }, [activePatient?.id, loadOverview]);

  async function handleCreateFirstProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    setErr(null);
    try {
      const created = await api.createPatient({
        name: newName.trim(),
        age: newAge ? Number(newAge) : undefined,
        sex: newSex,
        preferred_language: uiLang,
      });
      await refreshPatients();
      setActivePatientId(created.id);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not create profile");
    } finally {
      setCreating(false);
    }
  }

  if (ctxLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
        <SkeletonCard lines={4} />
      </div>
    );
  }

  if (!activePatient) {
    return (
      <div className="mx-auto max-w-xl space-y-5 py-8">
        <EmptyState
          icon={ShieldCheck}
          title={uiLang === "bn" ? "MedTrust-এ স্বাগতম" : "Welcome to MedTrust"}
          description={
            uiLang === "bn"
              ? "শুরু করতে আপনার বা পরিবারের সদস্যের প্রোফাইল তৈরি করুন — অথবা সরাসরি ফার্মেসির ওষুধ যাচাই (MedEx) ব্যবহার করুন।"
              : "Create your personal or family health profile to start scanning prescriptions, tracking labs, and running safety audits — or check a pharmacy brand on MedEx right away."
          }
          action={
            <div className="w-full space-y-4">
              {err && <ErrorBanner message={err} />}
              <form onSubmit={handleCreateFirstProfile} className="space-y-3 text-left">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C4B5FD]">
                    {uiLang === "bn" ? "রোগীর নাম *" : "Patient Name *"}
                  </label>
                  <input
                    required
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    placeholder={uiLang === "bn" ? "যেমন: আপনার নাম" : "e.g., Full Name"}
                    className="glass-input min-h-[44px] w-full px-3.5 text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-[#C4B5FD]">
                      {uiLang === "bn" ? "বয়স" : "Age"}
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={120}
                      value={newAge}
                      onChange={(e) => setNewAge(e.target.value)}
                      placeholder="Years"
                      className="glass-input min-h-[44px] w-full px-3.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-[#C4B5FD]">
                      {uiLang === "bn" ? "লিঙ্গ" : "Sex"}
                    </label>
                    <select
                      value={newSex}
                      onChange={(e) => setNewSex(e.target.value)}
                      className="glass-input min-h-[44px] w-full px-3 text-sm"
                    >
                      <option value="male">Male</option>
                      <option value="female">Female</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2.5 pt-2">
                  <button
                    type="submit"
                    disabled={creating}
                    className="btn-primary inline-flex flex-1 items-center justify-center gap-2 px-5 text-sm font-semibold disabled:opacity-50"
                  >
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                    <span>
                      {creating
                        ? "Creating..."
                        : uiLang === "bn"
                          ? "প্রোফাইল তৈরি করুন"
                          : "Create Health Profile"}
                    </span>
                  </button>
                  <Link
                    href="/compare"
                    className="btn-secondary inline-flex items-center gap-1.5 rounded-full px-4 text-xs font-semibold"
                  >
                    <ArrowLeftRight className="h-3.5 w-3.5 text-[#4ADE80]" aria-hidden="true" />
                    <span>{uiLang === "bn" ? "ওষুধ যাচাই (MedEx)" : "Compare Meds"}</span>
                  </Link>
                </div>
              </form>
            </div>
          }
        />
      </div>
    );
  }

  const latestLabBiomarkers = labs[0]?.biomarkers || [];
  const normalCount = latestLabBiomarkers.filter((b) => b.status === "normal").length;
  const watchCount = latestLabBiomarkers.filter((b) => b.status === "high" || b.status === "low").length;
  const critCount = latestLabBiomarkers.filter((b) => b.status === "critical").length;
  const totalLabs = Math.max(1, latestLabBiomarkers.length);

  const topFindings = audit
    ? [
        ...audit.findings.allergy_alerts,
        ...audit.findings.population_gates,
        ...audit.findings.duplicate_ingredients,
        ...audit.findings.drug_drug_interactions,
        ...audit.findings.drug_lab_contraindications,
      ]
    : [];

  // Capsule Bar Chart Data (switches dynamically with segmented pill!)
  const slotShortNames: Record<string, string> = {
    early_morning_empty: "6 AM",
    pre_breakfast: "7 AM",
    with_breakfast: "8 AM",
    midday_after_lunch: "2 PM",
    pre_dinner: "8 PM",
    after_dinner_bedtime: "10 PM",
  };

  const routineBars = (schedule?.slots || []).map((s) => ({
    name: slotShortNames[s.id] || s.label.slice(0, 6),
    value: s.items.length,
    fullLabel: s.label,
  }));
  const maxRoutineVal = Math.max(1, ...routineBars.map((b) => b.value));

  const safetyBars = [
    { name: "Dup FDC", value: audit?.findings.duplicate_ingredients.length || 0, fullLabel: "Duplicate Ingredients" },
    { name: "Drug×Drug", value: audit?.findings.drug_drug_interactions.length || 0, fullLabel: "Drug Interactions" },
    { name: "Drug×Lab", value: audit?.findings.drug_lab_contraindications.length || 0, fullLabel: "Lab Conflicts" },
    { name: "Food", value: audit?.findings.drug_food_warnings.length || 0, fullLabel: "Food Guidance" },
    { name: "Allergy", value: audit?.findings.allergy_alerts.length || 0, fullLabel: "Allergy Alerts" },
  ];
  const maxSafetyVal = Math.max(1, ...safetyBars.map((b) => b.value));

  const labBars = latestLabBiomarkers.slice(0, 7).map((b) => ({
    name: b.canonical_code.slice(0, 6),
    value: b.value_numeric ?? 0,
    fullLabel: `${b.test_name} (${b.unit})`,
    flagged: b.status !== "normal",
  }));

  const activeBars =
    chartTab === "routine" ? routineBars : chartTab === "safety" ? safetyBars : labBars;

  // Donut 1: Daily Timing Split
  const morningDoses = (schedule?.slots || [])
    .filter((s) => ["early_morning_empty", "pre_breakfast", "with_breakfast"].includes(s.id))
    .reduce((acc, s) => acc + s.items.length, 0);
  const middayDoses = (schedule?.slots || [])
    .filter((s) => s.id === "midday_after_lunch")
    .reduce((acc, s) => acc + s.items.length, 0);
  const eveningDoses = (schedule?.slots || [])
    .filter((s) => ["pre_dinner", "after_dinner_bedtime"].includes(s.id))
    .reduce((acc, s) => acc + s.items.length, 0);
  const totalDoses = Math.max(1, morningDoses + middayDoses + eveningDoses);

  const timingDonut = [
    { name: "Morning", value: morningDoses || 1, pct: Math.round((morningDoses / totalDoses) * 100), color: "#8B5CF6" },
    { name: "Midday", value: middayDoses, pct: Math.round((middayDoses / totalDoses) * 100), color: "#60A5FA" },
    { name: "Evening", value: eveningDoses, pct: Math.round((eveningDoses / totalDoses) * 100), color: "#E2DCF2" },
  ];

  // Donut 2: Lab Health Pulse
  const labDonut = [
    { name: "Normal", value: normalCount, pct: Math.round((normalCount / totalLabs) * 100), color: "#4ADE80" },
    { name: "Watch", value: watchCount, pct: Math.round((watchCount / totalLabs) * 100), color: "#FBBF24" },
    { name: "Critical", value: critCount, pct: Math.round((critCount / totalLabs) * 100), color: "#FB7185" },
  ];
  const labDonutSafe = labDonut.some((d) => d.value > 0)
    ? labDonut
    : [{ name: "No Labs", value: 1, pct: 100, color: "#4B3A6B" }];

  return (
    <div className="space-y-5">
      {/* Top Title + Pill Action Bar (Matches Reference "Analytics" Row!) */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-heading text-2xl font-bold text-white sm:text-[28px]">
            {uiLang === "bn" ? "স্বাস্থ্য ওভারভিউ" : "Health Overview"}
          </h1>
          {audit && (
            <TrafficLightPill
              level={audit.overall_risk}
              label={
                audit.overall_risk === "red"
                  ? uiLang === "bn"
                    ? "ডাক্তারের যাচাই প্রয়োজন"
                    : "Doctor Review Advised"
                  : audit.overall_risk === "amber"
                    ? "Caution Notes"
                    : "All Clear"
              }
            />
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/prescriptions"
            className="btn-primary inline-flex items-center gap-2 rounded-full px-4 text-xs font-semibold sm:text-sm"
          >
            <ScanLine className="h-4 w-4" aria-hidden="true" />
            <span>{uiLang === "bn" ? "প্রেসক্রিপশন স্ক্যান" : "Scan Rx"}</span>
          </Link>
          <Link
            href="/compare"
            className="btn-secondary inline-flex items-center gap-1.5 rounded-full px-4 text-xs font-semibold"
          >
            <ArrowLeftRight className="h-3.5 w-3.5 text-[#4ADE80]" aria-hidden="true" />
            <span>{uiLang === "bn" ? "ওষুধ যাচাই" : "Compare Meds"}</span>
          </Link>
          <Link
            href="/reports"
            className="btn-secondary inline-flex items-center gap-1.5 rounded-full px-4 text-xs font-semibold"
          >
            <ClipboardList className="h-3.5 w-3.5 text-[#C4B5FD]" aria-hidden="true" />
            <span>Doctor Brief</span>
          </Link>
          <Link
            href="/chat"
            className="btn-secondary inline-flex items-center gap-1.5 rounded-full px-4 text-xs font-semibold"
          >
            <MessageCircleHeart className="h-3.5 w-3.5 text-[#60A5FA]" aria-hidden="true" />
            <span>Ask AI</span>
          </Link>
        </div>
      </div>

      {err && <ErrorBanner message={err} onRetry={() => loadOverview(activePatient.id)} />}

      {busy ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <SkeletonCard lines={6} />
          </div>
          <div className="space-y-4 lg:col-span-4">
            <SkeletonCard lines={3} />
            <SkeletonCard lines={3} />
          </div>
        </div>
      ) : (
        <>
          {/* TOP BENTO ROW (8 cols Main Capsule Stats + 4 cols Stacked Donut Rings) */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Left 8 Cols: General Care Stats + Rounded Capsule Bar Chart */}
            <section className="clinical-card p-5 lg:col-span-8">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <BarChart3 className="h-4 w-4 text-[#A78BFA]" aria-hidden="true" />
                  <span>{uiLang === "bn" ? "দৈনিক স্বাস্থ্য বিশ্লেষণ" : "Care Analytics"}</span>
                </div>

                {/* Segmented Glass Pill Tabs (Like Meetings | Hours | Participants) */}
                <div className="inline-flex rounded-full border border-white/10 bg-black/25 p-1 text-xs font-semibold">
                  {(
                    [
                      ["routine", "Routine"],
                      ["safety", "Safety"],
                      ["labs", "Labs"],
                    ] as const
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setChartTab(id)}
                      className={`min-h-[30px] cursor-pointer rounded-full px-3.5 transition-colors ${
                        chartTab === id
                          ? "bg-white/16 text-white shadow-xs"
                          : "text-[#A798C2] hover:text-white"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-12">
                {/* 2 Stacked Translucent Metric Tiles */}
                <div className="grid grid-cols-2 gap-3 md:col-span-4 md:grid-cols-1">
                  <Link
                    href="/schedule"
                    className="glass-tile flex flex-col justify-between p-4 transition-colors hover:border-[#A78BFA]/40"
                  >
                    <div className="text-xs font-medium text-[#C9BDDC]">Active medicines</div>
                    <div className="mt-3 flex items-baseline gap-2.5">
                      <span className="font-mono-num text-3xl font-bold text-white">
                        {schedule?.total_active_medications ?? 0}
                      </span>
                      <span className="rounded-full bg-[#4ADE80]/15 px-2 py-0.5 font-mono-num text-[11px] font-semibold text-[#86EFAC]">
                        {schedule?.spacing_notes.length ?? 0} gap rule
                      </span>
                    </div>
                  </Link>

                  <Link
                    href="/audit"
                    className="glass-tile flex flex-col justify-between p-4 transition-colors hover:border-[#A78BFA]/40"
                  >
                    <div className="text-xs font-medium text-[#C9BDDC]">Priority alerts</div>
                    <div className="mt-3 flex items-baseline gap-2.5">
                      <span className="font-mono-num text-3xl font-bold text-white">
                        {topFindings.length}
                      </span>
                      <span className="rounded-full bg-[#FB7185]/15 px-2 py-0.5 font-mono-num text-[11px] font-semibold text-[#FDA4AF]">
                        {audit?.findings.doctor_questions.length ?? 0} Qs
                      </span>
                    </div>
                  </Link>
                </div>

                {/* Rounded Pearl & Electric-Violet Capsule Bar Chart */}
                <div className="h-[225px] md:col-span-8">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={activeBars} margin={{ top: 10, right: 8, left: -24, bottom: 0 }} barSize={16}>
                      <XAxis
                        dataKey="name"
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#A798C2", fontSize: 11 }}
                      />
                      <YAxis
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#83739F", fontSize: 11 }}
                        allowDecimals={false}
                      />
                      <Tooltip
                        cursor={{ fill: "rgba(255,255,255,0.04)", radius: 10 }}
                        contentStyle={{
                          backgroundColor: "#140B24",
                          border: "1px solid rgba(255,255,255,0.18)",
                          borderRadius: 14,
                          color: "#FFFFFF",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="value" radius={[10, 10, 10, 10]}>
                        {activeBars.map((entry, idx) => {
                          const isPeak =
                            chartTab === "routine"
                              ? entry.value === maxRoutineVal && entry.value > 0
                              : chartTab === "safety"
                                ? entry.value === maxSafetyVal && entry.value > 0
                                : "flagged" in entry && Boolean(entry.flagged);
                          return (
                            <Cell
                              key={idx}
                              fill={isPeak ? "#8B5CF6" : "rgba(235, 229, 248, 0.78)"}
                            />
                          );
                        })}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </section>

            {/* Right 4 Cols: 2 Stacked Donut Ring Cards */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-4 lg:grid-cols-1">
              {/* Card 1: Daily Dose Distribution */}
              <section className="clinical-card p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold text-white">
                    <Pill className="h-4 w-4 text-[#60A5FA]" aria-hidden="true" />
                    <span>Dose Timing</span>
                  </div>
                  <Link href="/schedule" className="text-[11px] font-semibold text-[#C4B5FD] hover:text-white">
                    Timeline
                  </Link>
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <ul className="space-y-2 text-xs">
                    {timingDonut.map((d) => (
                      <li key={d.name} className="flex items-center gap-2.5">
                        <span
                          className="h-2.5 w-2.5 rounded-full"
                          style={{ backgroundColor: d.color }}
                          aria-hidden="true"
                        />
                        <span className="w-16 text-[#D4C8E8]">{d.name}</span>
                        <span className="font-mono-num font-semibold text-white">{d.pct}%</span>
                      </li>
                    ))}
                  </ul>
                  <div className="h-[102px] w-[102px] shrink-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={timingDonut}
                          dataKey="value"
                          innerRadius={30}
                          outerRadius={46}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {timingDonut.map((d, i) => (
                            <Cell key={i} fill={d.color} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </section>

              {/* Card 2: Lab Health Pulse */}
              <section className="clinical-card p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold text-white">
                    <HeartPulse className="h-4 w-4 text-[#4ADE80]" aria-hidden="true" />
                    <span>Lab Pulse</span>
                  </div>
                  <Link href="/labs" className="text-[11px] font-semibold text-[#C4B5FD] hover:text-white">
                    Trends
                  </Link>
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <ul className="space-y-2 text-xs">
                    {labDonut.map((d) => (
                      <li key={d.name} className="flex items-center gap-2.5">
                        <span
                          className="h-2.5 w-2.5 rounded-full"
                          style={{ backgroundColor: d.color }}
                          aria-hidden="true"
                        />
                        <span className="w-16 text-[#D4C8E8]">{d.name}</span>
                        <span className="font-mono-num font-semibold text-white">{d.pct}%</span>
                      </li>
                    ))}
                  </ul>
                  <div className="h-[102px] w-[102px] shrink-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={labDonutSafe}
                          dataKey="value"
                          innerRadius={30}
                          outerRadius={46}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {labDonutSafe.map((d, i) => (
                            <Cell key={i} fill={d.color} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </section>
            </div>
          </div>

          {/* BOTTOM BENTO ROW (2 Equal 6-Col Cards matching "Time spent" & "Talk to listen ratio"!) */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Left 6 Cols: Priority Safety Highlights */}
            <section className="clinical-card p-5 lg:col-span-6">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-[#A78BFA]" aria-hidden="true" />
                  <h2 className="font-heading text-sm font-bold text-white">
                    {uiLang === "bn" ? "গুরুত্বপূর্ণ সেফটি চেক" : "Priority Safety Highlights"}
                  </h2>
                </div>
                <Link
                  href="/audit"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#C4B5FD] hover:text-white"
                >
                  Full Report <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>

              {topFindings.length === 0 ? (
                <p className="py-8 text-center text-xs text-[#A798C2]">
                  All active prescriptions and lab markers look aligned.
                </p>
              ) : (
                <div className="mt-4 space-y-3">
                  {topFindings.slice(0, 4).map((f) => {
                    const barPct = f.severity === "major" ? 88 : f.severity === "moderate" ? 56 : 30;
                    const barColor =
                      f.severity === "major"
                        ? "#FB7185"
                        : f.severity === "moderate"
                          ? "#FBBF24"
                          : "#4ADE80";
                    return (
                      <Link
                        key={f.rule_id}
                        href="/audit"
                        className="glass-tile block p-3.5 transition-colors hover:border-[#A78BFA]/40"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-white">{f.title}</span>
                          <SeverityBadge severity={f.severity} />
                        </div>
                        <div className="mt-2.5 flex items-center gap-3">
                          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/10">
                            <div
                              className="h-full rounded-full"
                              style={{ width: `${barPct}%`, backgroundColor: barColor }}
                            />
                          </div>
                          <span className="shrink-0 font-mono-num text-[10px] text-[#A798C2]">
                            {f.citation.split("/")[0]}
                          </span>
                        </div>
                      </Link>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Right 6 Cols: Today's Medication Routine Split Bars */}
            <section className="clinical-card p-5 lg:col-span-6">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <div className="flex items-center gap-2">
                  <Clock className="h-4 w-4 text-[#60A5FA]" aria-hidden="true" />
                  <h2 className="font-heading text-sm font-bold text-white">
                    {uiLang === "bn" ? "আজকের ওষুধ খাওয়ার রুটিন" : "Today's Medication Routine"}
                  </h2>
                </div>
                <Link
                  href="/schedule"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#C4B5FD] hover:text-white"
                >
                  Open Schedule <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>

              {!schedule || schedule.total_active_medications === 0 ? (
                <p className="py-8 text-center text-xs text-[#A798C2]">
                  Scan or add a prescription to generate today&apos;s routine.
                </p>
              ) : (
                <div className="mt-4 space-y-3">
                  {schedule.slots
                    .filter((s) => s.items.length > 0)
                    .map((slot) => {
                      const ratio = Math.min(100, Math.round((slot.items.length / maxRoutineVal) * 100));
                      return (
                        <div key={slot.id} className="glass-tile p-3.5">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-semibold text-white">
                              {uiLang === "bn" ? slot.label_bn : slot.label}
                            </span>
                            <span className="font-mono-num text-[11px] font-semibold text-[#C4B5FD]">
                              {slot.time_window}
                            </span>
                          </div>
                          {/* Split Violet-Pearl Progress Bar (Like Talk to Listen Ratio!) */}
                          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/12">
                            <div
                              className="h-full rounded-full bg-gradient-to-r from-[#8B5CF6] to-[#C4B5FD]"
                              style={{ width: `${ratio}%` }}
                            />
                          </div>
                          <div className="mt-2.5 flex flex-wrap gap-1.5">
                            {slot.items.map((it) => (
                              <span
                                key={`${slot.id}-${it.medication_id}`}
                                className="rounded-lg border border-white/12 bg-white/8 px-2 py-0.5 text-[11px] font-medium text-[#F5F0FF]"
                              >
                                {it.brand_name}{" "}
                                <span className="font-mono-num text-[#B8A9D1]">
                                  {it.strength_label}
                                </span>
                              </span>
                            ))}
                          </div>
                        </div>
                      );
                    })}

                  {schedule.spacing_notes.length > 0 && (
                    <div className="flex items-start gap-2 rounded-2xl border border-[#FBBF24]/30 bg-[#FBBF24]/12 p-3 text-xs text-[#FDE68A]">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#FBBF24]" aria-hidden="true" />
                      <span>{schedule.spacing_notes[0].reason}</span>
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
