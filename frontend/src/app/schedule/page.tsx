"use client";

import React, { useEffect, useState } from "react";
import { Clock, Printer, ShieldAlert, Sun, Sunset, Moon, Coffee, Utensils } from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api, DailySchedule } from "@/lib/api";
import { EmptyState, ErrorBanner, SkeletonCard } from "@/components/ui/ClinicalPrimitives";

const SLOT_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  early_morning_empty: Sun,
  pre_breakfast: Coffee,
  with_breakfast: Utensils,
  midday_after_lunch: Sun,
  pre_dinner: Sunset,
  after_dinner_bedtime: Moon,
};

export default function SchedulePage() {
  const { activePatient, uiLang } = usePatient();
  const [schedule, setSchedule] = useState<DailySchedule | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!activePatient?.id) return;
    setLoading(true);
    setErr(null);
    api
      .getSchedule(activePatient.id)
      .then(setSchedule)
      .catch((e) => setErr(e instanceof Error ? e.message : "Failed to load schedule"))
      .finally(() => setLoading(false));
  }, [activePatient?.id]);

  if (!activePatient) {
    return (
      <EmptyState
        icon={Clock}
        title="No Active Profile Selected"
        description="Select a family member to generate their peak-effectiveness medication routine."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold text-white">
            {uiLang === "bn" ? "ওষুধ খাওয়ার ডেইলি রুটিন" : "Peak Daily Medication Routine"}
          </h1>
          <p className="mt-1 text-sm text-[#C9BDDC]">
            Optimized 6-slot schedule for <span className="font-semibold text-white">{activePatient.name}</span> — automatically spaces absorption-blocking medicines apart.
          </p>
        </div>

        <button
          type="button"
          onClick={() => window.print()}
          className="no-print btn-primary inline-flex items-center gap-2 rounded-full px-5 text-sm font-semibold"
        >
          <Printer className="h-4 w-4" aria-hidden="true" />
          <span>{uiLang === "bn" ? "রুটিন প্রিন্ট করুন" : "Print Routine Card"}</span>
        </button>
      </div>

      {err && <ErrorBanner message={err} />}

      {loading ? (
        <div className="space-y-4">
          <SkeletonCard lines={3} />
          <SkeletonCard lines={3} />
        </div>
      ) : !schedule || schedule.total_active_medications === 0 ? (
        <EmptyState
          icon={Clock}
          title="No Active Verified Medications"
          description="Confirm at least one Active prescription to generate your daily peak-absorption routine."
        />
      ) : (
        <>
          {schedule.spacing_notes.length > 0 && (
            <section className="rounded-2xl border border-[#FBBF24]/30 bg-[#FBBF24]/12 p-4 backdrop-blur-md">
              <div className="flex items-start gap-3">
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-[#FBBF24]" aria-hidden="true" />
                <div className="space-y-1.5">
                  <h2 className="font-heading text-sm font-bold text-[#FDE68A]">
                    Automatic Absorption-Gap Protection Applied
                  </h2>
                  <ul className="space-y-1 text-xs text-[#FEF3C7]">
                    {schedule.spacing_notes.map((n, i) => (
                      <li key={i}>
                        <span className="font-semibold text-white">{n.drugs.join(" ↔ ")}</span> (min{" "}
                        <span className="font-mono-num font-bold">{n.min_gap_hours}h</span> gap):{" "}
                        {n.reason} <span className="opacity-75">[{n.citation}]</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </section>
          )}

          <div className="space-y-4">
            {schedule.slots.map((slot) => {
              const Icon = SLOT_ICONS[slot.id] || Clock;
              const empty = slot.items.length === 0;
              return (
                <section key={slot.id} className={`clinical-card p-5 ${empty ? "opacity-55" : ""}`}>
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
                    <div className="flex items-center gap-3">
                      <div
                        className={`flex h-10 w-10 items-center justify-center rounded-xl border border-white/12 ${
                          empty ? "bg-white/6 text-[#9889B2]" : "bg-[#8B5CF6]/20 text-[#C4B5FD]"
                        }`}
                      >
                        <Icon className="h-5 w-5" aria-hidden="true" />
                      </div>
                      <div>
                        <h3 className="font-heading text-base font-bold text-white">
                          {uiLang === "bn" ? slot.label_bn : slot.label}
                        </h3>
                        <p className="text-xs text-[#B8A9D1]">
                          {uiLang === "bn" ? slot.label : slot.label_bn}
                        </p>
                      </div>
                    </div>
                    <span className="rounded-full border border-white/15 bg-white/8 px-3.5 py-1 font-mono-num text-xs font-semibold text-[#DDD6FE]">
                      {slot.time_window}
                    </span>
                  </div>

                  {empty ? (
                    <p className="mt-3 text-xs text-[#9889B2]">No medicines scheduled in this slot.</p>
                  ) : (
                    <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                      {slot.items.map((item) => (
                        <div key={`${slot.id}-${item.medication_id}`} className="glass-tile p-4">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <span className="font-heading text-base font-bold text-white">
                                {item.brand_name}
                              </span>{" "}
                              <span className="font-mono-num text-xs font-semibold text-[#C4B5FD]">
                                {item.strength_label}
                              </span>
                            </div>
                            <span className="rounded-full border border-[#60A5FA]/30 bg-[#60A5FA]/15 px-2.5 py-0.5 text-[11px] font-semibold text-[#BFDBFE]">
                              {item.meal_note}
                            </span>
                          </div>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {item.ingredients.map((ing, i) => (
                              <span
                                key={i}
                                className="rounded-lg border border-white/10 bg-white/8 px-2 py-0.5 text-[11px] font-medium text-[#E5DDF5]"
                              >
                                {ing.generic}
                              </span>
                            ))}
                          </div>
                          <p className="mt-2.5 text-xs leading-relaxed text-[#C9BDDC]">
                            {item.rationale}{" "}
                            <span className="text-[#9889B2]">({item.citation})</span>
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
