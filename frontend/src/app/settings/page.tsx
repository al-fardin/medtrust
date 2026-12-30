"use client";

import React from "react";
import { ShieldCheck, Globe, Lock } from "lucide-react";
import { usePatient } from "@/context/PatientContext";

export default function SettingsPage() {
  const { uiLang, setUiLang } = usePatient();

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold text-white">
          {uiLang === "bn" ? "পছন্দ ও নিরাপত্তা" : "Preferences & Safety Policy"}
        </h1>
        <p className="mt-1 text-sm text-[#C9BDDC]">
          Customize your display language and review MedTrust&apos;s clinical safety commitments.
        </p>
      </div>

      <section className="clinical-card space-y-4 p-5">
        <div className="flex items-center gap-2 font-heading text-base font-bold text-white">
          <Globe className="h-5 w-5 text-[#A78BFA]" aria-hidden="true" />
          <span>Display Language</span>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setUiLang("en")}
            className={`min-h-[44px] cursor-pointer rounded-full border px-5 text-sm font-semibold transition-colors ${
              uiLang === "en"
                ? "border-[#A78BFA] bg-[#8B5CF6] text-white"
                : "border-white/15 bg-white/8 text-[#C9BDDC]"
            }`}
          >
            English
          </button>
          <button
            type="button"
            onClick={() => setUiLang("bn")}
            className={`min-h-[44px] cursor-pointer rounded-full border px-5 text-sm font-semibold transition-colors ${
              uiLang === "bn"
                ? "border-[#A78BFA] bg-[#8B5CF6] text-white"
                : "border-white/15 bg-white/8 text-[#C9BDDC]"
            }`}
          >
            বাংলা
          </button>
        </div>
      </section>

      <section className="clinical-card space-y-3 p-5 text-sm text-[#D4C8E8]">
        <div className="flex items-center gap-2 font-heading text-base font-bold text-white">
          <ShieldCheck className="h-5 w-5 text-[#4ADE80]" aria-hidden="true" />
          <span>Clinical Safety Commitment</span>
        </div>
        <p className="leading-relaxed">
          MedTrust is a patient education and safety-check companion. It helps you organize
          prescriptions, understand lab trends calmly, and prepare questions for your physician. It
          never diagnoses conditions, prescribes medications, or advises stopping physician-prescribed
          treatments on your own.
        </p>
      </section>

      <section className="clinical-card space-y-3 p-5 text-sm text-[#D4C8E8]">
        <div className="flex items-center gap-2 font-heading text-base font-bold text-white">
          <Lock className="h-5 w-5 text-[#60A5FA]" aria-hidden="true" />
          <span>Privacy &amp; Data Protection</span>
        </div>
        <p className="leading-relaxed">
          Direct personal identifiers such as full names, phone numbers, and email addresses are
          automatically removed from text queries before AI clinical processing.
        </p>
      </section>
    </div>
  );
}
