"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  Activity,
  Upload,
  Plus,
  TrendingUp,
  TrendingDown,
  Minus,
  CheckCircle2,
  AlertTriangle,
  Table,
} from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from "recharts";
import { usePatient } from "@/context/PatientContext";
import { api, LabReport } from "@/lib/api";
import {
  TrafficLightPill,
  EmptyState,
  ErrorBanner,
  SkeletonCard,
} from "@/components/ui/ClinicalPrimitives";

type TrendData = Awaited<ReturnType<typeof api.getLabTrends>>;

const DEFAULT_UNITS: Record<string, string> = {
  "Serum Creatinine": "mg/dL",
  "HbA1c": "%",
  "Fasting Blood Glucose": "mg/dL",
  "eGFR": "mL/min/1.73m2",
  "Serum Potassium": "mmol/L",
  "ALT (SGPT)": "U/L",
  "LDL Cholesterol": "mg/dL",
  "Hemoglobin (Hb)": "g/dL",
  "TSH": "uIU/mL",
  "Vitamin D (25-OH)": "ng/mL",
};

interface EditableBiomarker {
  test_name: string;
  canonical_code: string;
  value_numeric: string;
  unit: string;
  ref_low: string;
  ref_high: string;
}

export default function LabsPage() {
  const { activePatient, uiLang } = usePatient();
  const [reports, setReports] = useState<LabReport[]>([]);
  const [trends, setTrends] = useState<TrendData | null>(null);
  const [selectedCode, setSelectedCode] = useState<string>("");
  const [showTable, setShowTable] = useState(false);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [reviewLab, setReviewLab] = useState<LabReport | null>(null);
  const [vLabName, setVLabName] = useState("");
  const [vLabDate, setVLabDate] = useState("");
  const [vLabRows, setVLabRows] = useState<EditableBiomarker[]>([]);
  const [verifyingLab, setVerifyingLab] = useState(false);

  const [showManual, setShowManual] = useState(false);
  const [mLabName, setMLabName] = useState("Diagnostic Centre");
  const [mDate, setMDate] = useState(new Date().toISOString().slice(0, 10));
  const [mTestName, setMTestName] = useState("Serum Creatinine");
  const [mValue, setMValue] = useState("");
  const [mUnit, setMUnit] = useState("mg/dL");

  const loadAll = useCallback(async (pid: string) => {
    setLoading(true);
    setErr(null);
    try {
      const [reps, tr] = await Promise.all([api.listLabs(pid), api.getLabTrends(pid)]);
      setReports(reps);
      setTrends(tr);
      const codes = Object.keys(tr.series);
      setSelectedCode((prev) => (prev && tr.series[prev] ? prev : codes[0] || ""));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load lab reports");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activePatient?.id) loadAll(activePatient.id);
  }, [activePatient?.id, loadAll]);

  function openLabVerificationGate(rep: LabReport) {
    setReviewLab(rep);
    setVLabName(rep.lab_name);
    setVLabDate(rep.report_date);
    setVLabRows(
      rep.biomarkers.length > 0
        ? rep.biomarkers.map((b) => ({
            test_name: b.test_name,
            canonical_code: b.canonical_code,
            value_numeric: b.value_numeric != null ? String(b.value_numeric) : "",
            unit: b.unit || "",
            ref_low: b.ref_low != null ? String(b.ref_low) : "",
            ref_high: b.ref_high != null ? String(b.ref_high) : "",
          }))
        : [{ test_name: "Serum Creatinine", canonical_code: "CREATININE", value_numeric: "", unit: "mg/dL", ref_low: "0.6", ref_high: "1.3" }]
    );
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !activePatient) return;
    setUploading(true);
    setErr(null);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("patient_id", activePatient.id);
      fd.append("file", file);
      const rep = await api.extractLab(fd);
      await loadAll(activePatient.id);
      openLabVerificationGate(rep);
      setNotice("Report scanned — confirm values below to update your trends and safety checks.");
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Report scan failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function handleVerifyLabSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!reviewLab || !activePatient) return;
    const validRows = vLabRows.filter((r) => r.test_name.trim() && r.value_numeric.trim());
    if (validRows.length === 0) {
      setErr("Add at least one biomarker value before saving.");
      return;
    }
    setVerifyingLab(true);
    setErr(null);
    try {
      await api.verifyLab(reviewLab.id, {
        lab_name: vLabName,
        report_date: vLabDate,
        report_type: reviewLab.report_type,
        biomarkers: validRows.map((r) => ({
          test_name: r.test_name.trim(),
          canonical_code: r.canonical_code.trim(),
          value_numeric: Number(r.value_numeric),
          value_text: r.value_numeric.trim(),
          unit: r.unit.trim(),
          ref_low: r.ref_low ? Number(r.ref_low) : null,
          ref_high: r.ref_high ? Number(r.ref_high) : null,
        })),
      });
      setReviewLab(null);
      setNotice(`Saved ${validRows.length} biomarker(s) and updated trends.`);
      await loadAll(activePatient.id);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not save lab report");
    } finally {
      setVerifyingLab(false);
    }
  }

  async function handleManualAdd(e: React.FormEvent) {
    e.preventDefault();
    if (!activePatient || !mValue) return;
    setErr(null);
    try {
      const rep = await api.createManualLab({
        patient_id: activePatient.id,
        lab_name: mLabName,
        report_date: mDate,
        report_type: "Manual Lab Entry",
        biomarkers: [{ test_name: mTestName, canonical_code: "", value_numeric: Number(mValue), unit: mUnit }],
      });
      await api.verifyLab(rep.id, {
        lab_name: rep.lab_name,
        report_date: rep.report_date,
        report_type: rep.report_type,
        biomarkers: rep.biomarkers.map((b) => ({
          test_name: b.test_name,
          canonical_code: b.canonical_code,
          value_numeric: b.value_numeric,
          unit: b.unit,
          ref_low: b.ref_low,
          ref_high: b.ref_high,
        })),
      });
      setShowManual(false);
      setMValue("");
      setNotice("Lab value saved and added to trend tracker.");
      await loadAll(activePatient.id);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Could not save lab value");
    }
  }

  if (!activePatient) {
    return (
      <EmptyState
        icon={Activity}
        title="Select a Family Profile"
        description="Choose a family profile to track lab reports and longitudinal health trends."
      />
    );
  }

  const activeSeries = selectedCode && trends?.series[selectedCode] ? trends.series[selectedCode] : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold text-white">
            {uiLang === "bn" ? "ল্যাব রিপোর্ট ও হেলথ ট্রেন্ড" : "Lab Reports & Health Trends"}
          </h1>
          <p className="mt-1 text-sm text-[#C9BDDC]">
            Calm, plain-language explanations paired with multi-date biomarker progression charts.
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
              onChange={handleUpload}
              disabled={uploading}
            />
          </label>
          <button
            type="button"
            onClick={() => setShowManual((v) => !v)}
            className="btn-secondary inline-flex items-center gap-2 rounded-full px-4 text-sm font-semibold"
          >
            <Plus className="h-4 w-4 text-[#C4B5FD]" aria-hidden="true" />
            <span>Add Manual Value</span>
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

      {trends?.population_notice && (
        <div className="flex items-start gap-2.5 rounded-2xl border border-[#FBBF24]/35 bg-[#FBBF24]/12 px-4 py-3 text-xs font-medium text-[#FDE68A]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#FBBF24]" aria-hidden="true" />
          <span>{trends.population_notice}</span>
        </div>
      )}

      {reviewLab && (
        <form onSubmit={handleVerifyLabSubmit} className="clinical-card border-[#A78BFA]/50 space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
            <div>
              <h2 className="font-heading text-base font-bold text-white">Confirm Extracted Lab Values</h2>
              <p className="text-xs text-[#C9BDDC]">Review numbers, units, and date before saving.</p>
            </div>
            <button type="button" onClick={() => setReviewLab(null)} className="btn-secondary rounded-full px-4 text-xs font-semibold">
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Diagnostic Lab</label>
              <input value={vLabName} onChange={(e) => setVLabName(e.target.value)} className="glass-input w-full px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Report Date</label>
              <input type="date" value={vLabDate} onChange={(e) => setVLabDate(e.target.value)} className="glass-input w-full px-3 py-2 text-sm font-mono-num" />
            </div>
          </div>
          <div className="space-y-2">
            {vLabRows.map((row, idx) => (
              <div key={idx} className="glass-tile grid grid-cols-2 gap-2 p-2.5 sm:grid-cols-6">
                <input
                  placeholder="Test Name"
                  value={row.test_name}
                  onChange={(e) => {
                    const next = [...vLabRows];
                    next[idx].test_name = e.target.value;
                    setVLabRows(next);
                  }}
                  className="glass-input col-span-2 px-2.5 py-1.5 text-xs font-medium"
                />
                <input
                  type="number"
                  step="0.01"
                  placeholder="Value"
                  value={row.value_numeric}
                  onChange={(e) => {
                    const next = [...vLabRows];
                    next[idx].value_numeric = e.target.value;
                    setVLabRows(next);
                  }}
                  className="glass-input px-2.5 py-1.5 text-xs font-mono-num"
                />
                <input
                  placeholder="Unit"
                  value={row.unit}
                  onChange={(e) => {
                    const next = [...vLabRows];
                    next[idx].unit = e.target.value;
                    setVLabRows(next);
                  }}
                  className="glass-input px-2.5 py-1.5 text-xs"
                />
                <input
                  placeholder="Ref Low"
                  value={row.ref_low}
                  onChange={(e) => {
                    const next = [...vLabRows];
                    next[idx].ref_low = e.target.value;
                    setVLabRows(next);
                  }}
                  className="glass-input px-2.5 py-1.5 text-xs font-mono-num"
                />
                <input
                  placeholder="Ref High"
                  value={row.ref_high}
                  onChange={(e) => {
                    const next = [...vLabRows];
                    next[idx].ref_high = e.target.value;
                    setVLabRows(next);
                  }}
                  className="glass-input px-2.5 py-1.5 text-xs font-mono-num"
                />
              </div>
            ))}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={() =>
                setVLabRows([...vLabRows, { test_name: "", canonical_code: "", value_numeric: "", unit: "", ref_low: "", ref_high: "" }])
              }
              className="btn-secondary rounded-full px-4 text-xs font-semibold"
            >
              + Add Row
            </button>
            <button type="submit" disabled={verifyingLab} className="btn-primary rounded-full px-6 text-sm font-semibold disabled:opacity-50">
              {verifyingLab ? "Saving..." : "Confirm & Save Report"}
            </button>
          </div>
        </form>
      )}

      {showManual && (
        <form onSubmit={handleManualAdd} className="clinical-card grid grid-cols-1 gap-3 p-5 sm:grid-cols-6">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Test Name</label>
            <select
              value={mTestName}
              onChange={(e) => {
                const name = e.target.value;
                setMTestName(name);
                if (DEFAULT_UNITS[name]) setMUnit(DEFAULT_UNITS[name]);
              }}
              className="glass-input w-full px-3 py-2 text-sm"
            >
              {Object.keys(DEFAULT_UNITS).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Value *</label>
            <input type="number" step="0.01" required value={mValue} onChange={(e) => setMValue(e.target.value)} placeholder="1.8" className="glass-input w-full px-3 py-2 text-sm font-mono-num" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Unit</label>
            <input value={mUnit} onChange={(e) => setMUnit(e.target.value)} className="glass-input w-full px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Date</label>
            <input type="date" value={mDate} onChange={(e) => setMDate(e.target.value)} className="glass-input w-full px-3 py-2 text-sm font-mono-num" />
          </div>
          <div className="flex items-end">
            <button type="submit" className="btn-primary w-full rounded-full text-sm font-semibold">
              Save
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <SkeletonCard lines={5} />
          <SkeletonCard lines={5} />
        </div>
      ) : !trends || Object.keys(trends.series).length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No Lab Reports Yet"
          description="Upload a lab report photo/PDF or add manual values to track trends over time."
        />
      ) : (
        <>
          <section className="clinical-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-4">
              <div>
                <h2 className="font-heading text-base font-bold text-white">Biomarker Progression</h2>
                <p className="text-xs text-[#C9BDDC]">Tap any marker to inspect its history against reference thresholds</p>
              </div>
              <button
                type="button"
                onClick={() => setShowTable((v) => !v)}
                className="btn-secondary inline-flex items-center gap-1.5 rounded-full px-4 text-xs font-semibold"
              >
                <Table className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{showTable ? "Chart View" : "Table View"}</span>
              </button>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {Object.entries(trends.series).map(([code, s]) => {
                const active = code === selectedCode;
                return (
                  <button
                    key={code}
                    type="button"
                    onClick={() => setSelectedCode(code)}
                    className={`min-h-[36px] cursor-pointer rounded-full border px-3.5 py-1 text-xs font-semibold transition-colors ${
                      active
                        ? "border-[#A78BFA] bg-[#8B5CF6] text-white"
                        : "border-white/14 bg-white/6 text-[#E5DDF5] hover:border-[#A78BFA]/60"
                    }`}
                  >
                    {s.test_name}{" "}
                    <span className="ml-1 font-mono-num opacity-85">
                      {s.points[s.points.length - 1]?.value} {s.unit}
                    </span>
                  </button>
                );
              })}
            </div>

            {activeSeries && (
              <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-12">
                <div className="lg:col-span-8">
                  {showTable ? (
                    <div className="overflow-x-auto rounded-2xl border border-white/10">
                      <table className="w-full text-left text-xs text-[#E5DDF5]">
                        <thead className="bg-white/8 text-[#C9BDDC]">
                          <tr>
                            <th className="px-4 py-2.5">Date</th>
                            <th className="px-4 py-2.5">Value ({activeSeries.unit})</th>
                            <th className="px-4 py-2.5">Status</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-white/10">
                          {activeSeries.points.map((pt, i) => (
                            <tr key={i}>
                              <td className="px-4 py-2.5 font-mono-num">{pt.date}</td>
                              <td className="px-4 py-2.5 font-mono-num font-semibold text-white">{pt.value}</td>
                              <td className="px-4 py-2.5 capitalize">{pt.status}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="h-64 w-full" aria-label={`Trend chart for ${activeSeries.test_name}`}>
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={activeSeries.points} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                          <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#B8A9D1" }} axisLine={false} tickLine={false} />
                          <YAxis tick={{ fontSize: 11, fill: "#B8A9D1" }} axisLine={false} tickLine={false} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#140B24",
                              borderRadius: 14,
                              borderColor: "rgba(255,255,255,0.18)",
                              color: "#FFFFFF",
                              fontSize: 12,
                            }}
                          />
                          {activeSeries.ref_high != null && (
                            <ReferenceLine
                              y={activeSeries.ref_high}
                              stroke="#FBBF24"
                              strokeDasharray="4 4"
                              label={{ value: `Upper (${activeSeries.ref_high})`, position: "insideTopRight", fill: "#FDE68A", fontSize: 11 }}
                            />
                          )}
                          {activeSeries.ref_low != null && activeSeries.ref_low > 0 && (
                            <ReferenceLine y={activeSeries.ref_low} stroke="#60A5FA" strokeDasharray="4 4" />
                          )}
                          <Line
                            type="monotone"
                            dataKey="value"
                            stroke="#A78BFA"
                            strokeWidth={3}
                            dot={{ r: 5, fill: "#8B5CF6", stroke: "#FFFFFF", strokeWidth: 2 }}
                            activeDot={{ r: 7, fill: "#C4B5FD" }}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>

                <div className="glass-tile flex flex-col justify-between p-4 lg:col-span-4">
                  <div className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="font-heading text-sm font-bold text-white">{activeSeries.test_name}</h3>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          activeSeries.trend_direction === "improving"
                            ? "bg-[#4ADE80]/15 text-[#86EFAC]"
                            : activeSeries.trend_direction === "worsening"
                              ? "bg-[#FB7185]/18 text-[#FDA4AF]"
                              : "bg-white/10 text-[#D4C8E8]"
                        }`}
                      >
                        {(() => {
                          const pts = activeSeries.points;
                          const delta = pts.length >= 2 ? pts[pts.length - 1].value - pts[0].value : 0;
                          if (delta > 0) return <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />;
                          if (delta < 0) return <TrendingDown className="h-3.5 w-3.5" aria-hidden="true" />;
                          return <Minus className="h-3.5 w-3.5" aria-hidden="true" />;
                        })()}
                        <span className="capitalize">{activeSeries.trend_direction.replace("_", " ")}</span>
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed text-[#F5F0FF]">
                      {uiLang === "bn" ? activeSeries.plain_bn : activeSeries.plain_en}
                    </p>
                    <p className="text-[11px] leading-relaxed text-[#B8A9D1]">
                      {uiLang === "bn" ? activeSeries.plain_en : activeSeries.plain_bn}
                    </p>
                  </div>
                  <div className="mt-4 border-t border-white/10 pt-3 text-xs text-[#B8A9D1]">
                    Reference:{" "}
                    <span className="font-mono-num font-semibold text-white">
                      {activeSeries.ref_low ?? "—"} – {activeSeries.ref_high ?? "—"} {activeSeries.unit}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </section>

          {reports.length > 0 && (
            <section className="space-y-3">
              <h2 className="font-heading text-lg font-bold text-white">
                Latest Report — {reports[0].lab_name} ({reports[0].report_date})
              </h2>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {reports[0].biomarkers.map((bm, i) => (
                  <article key={bm.id || i} className="clinical-card p-4">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="font-heading text-sm font-bold text-white">{bm.test_name}</h3>
                        <div className="mt-1 flex items-baseline gap-2">
                          <span className="font-mono-num text-2xl font-bold text-white">
                            {bm.value_numeric ?? bm.value_text}
                          </span>
                          <span className="text-xs text-[#C9BDDC]">{bm.unit}</span>
                          {bm.ref_low != null && bm.ref_high != null && (
                            <span className="font-mono-num text-[11px] text-[#9889B2]">
                              (Ref: {bm.ref_low}–{bm.ref_high})
                            </span>
                          )}
                        </div>
                      </div>
                      <TrafficLightPill
                        level={bm.urgency || (bm.status === "normal" ? "green" : "amber")}
                        label={bm.status.toUpperCase()}
                      />
                    </div>
                    <p className="mt-2.5 text-xs leading-relaxed text-[#D4C8E8]">
                      {uiLang === "bn" ? bm.plain_bn : bm.plain_en}
                    </p>
                    {bm.next_step && (
                      <p className="mt-2.5 rounded-xl border border-white/10 bg-white/6 px-3 py-2 text-[11px] font-medium text-[#E5DDF5]">
                        Next step: {bm.next_step}
                      </p>
                    )}
                  </article>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
