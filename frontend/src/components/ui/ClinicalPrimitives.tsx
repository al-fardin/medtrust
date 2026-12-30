"use client";

import React from "react";
import {
  ShieldCheck,
  AlertTriangle,
  ShieldAlert,
  Info,
  RefreshCw,
} from "lucide-react";

export function TrafficLightPill({
  level,
  label,
}: {
  level: "green" | "amber" | "red";
  label?: string;
}) {
  const map = {
    green: {
      bg: "bg-[#4ADE80]/15 border-[#4ADE80]/30 text-[#86EFAC]",
      icon: ShieldCheck,
      defaultLabel: "Safe / Within Range",
    },
    amber: {
      bg: "bg-[#FBBF24]/15 border-[#FBBF24]/30 text-[#FDE68A]",
      icon: AlertTriangle,
      defaultLabel: "Verify with Doctor",
    },
    red: {
      bg: "bg-[#FB7185]/15 border-[#FB7185]/35 text-[#FDA4AF]",
      icon: ShieldAlert,
      defaultLabel: "Priority Review Needed",
    },
  };
  const cfg = map[level] || map.amber;
  const Icon = cfg.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${cfg.bg}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label || cfg.defaultLabel}</span>
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: "major" | "moderate" | "minor" }) {
  const level = severity === "major" ? "red" : severity === "moderate" ? "amber" : "green";
  const text =
    severity === "major" ? "Major Risk" : severity === "moderate" ? "Moderate Caution" : "Advisory";
  return <TrafficLightPill level={level} label={text} />;
}

export function ConfidenceMeter({ confidence }: { confidence: number }) {
  const pct = Math.round(confidence * 100);
  const low = confidence < 0.85;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-xs font-mono-num font-medium ${
        low
          ? "border-[#FBBF24]/35 bg-[#FBBF24]/15 text-[#FDE68A]"
          : "border-[#4ADE80]/30 bg-[#4ADE80]/15 text-[#86EFAC]"
      }`}
    >
      {low && <AlertTriangle className="h-3 w-3" aria-hidden="true" />}
      {pct}% {low ? "Verify" : "Scan"}
    </span>
  );
}

export function EmergencyBanner({
  triggers,
}: {
  triggers: { condition: string; action: string }[];
}) {
  if (!triggers || triggers.length === 0) return null;
  return (
    <div
      role="alert"
      className="rounded-2xl border border-[#FB7185]/60 bg-[#FB7185]/15 p-4 text-[#FFE4E6] backdrop-blur-md"
    >
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-0.5 h-6 w-6 shrink-0 text-[#FB7185]" aria-hidden="true" />
        <div className="space-y-1.5">
          <p className="font-heading text-base font-bold text-white">
            Emergency Medical Attention Advised — জরুরি চিকিৎসা নিন
          </p>
          <ul className="space-y-1 text-sm text-[#FFE4E6]">
            {triggers.map((t, i) => (
              <li key={i}>
                <span className="font-semibold text-white">{t.condition}:</span> {t.action}
              </li>
            ))}
          </ul>
          <p className="text-xs font-medium text-[#FDA4AF]">
            Do not wait for an AI reply during an acute emergency. Go to the nearest Emergency
            Department or call emergency services (999 in Bangladesh) immediately.
          </p>
        </div>
      </div>
    </div>
  );
}

export function EmptyState({
  icon: Icon = Info,
  title,
  description,
  action,
}: {
  icon?: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="clinical-card flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-white/15 bg-[#8B5CF6]/20 text-[#C4B5FD]">
        <Icon className="h-7 w-7" aria-hidden="true" />
      </div>
      <h3 className="font-heading text-lg font-bold text-white">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm text-[#C9BDDC]">{description}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FB7185]/40 bg-[#FB7185]/15 px-4 py-3 text-sm text-[#FFE4E6]"
    >
      <div className="flex items-center gap-2.5">
        <ShieldAlert className="h-4 w-4 shrink-0 text-[#FB7185]" aria-hidden="true" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-white/20 bg-white/10 px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-white/20"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </button>
      )}
    </div>
  );
}

export function SkeletonCard({ lines = 3 }: { lines?: number }) {
  return (
    <div className="clinical-card animate-pulse p-5">
      <div className="h-4 w-1/3 rounded-md bg-white/10" />
      <div className="mt-4 space-y-2.5">
        {Array.from({ length: lines }).map((_, i) => (
          <div
            key={i}
            className="h-3 rounded-md bg-white/8"
            style={{ width: `${92 - i * 14}%` }}
          />
        ))}
      </div>
    </div>
  );
}
