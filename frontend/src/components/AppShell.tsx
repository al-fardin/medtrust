"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Home,
  FileText,
  Clock,
  Activity,
  ShieldCheck,
  HeartPulse,
  ClipboardList,
  MessageCircleHeart,
  UserPlus,
  Search,
  ChevronDown,
  Menu,
  X,
  AlertCircle,
  ScanLine,
  Bell,
  ArrowLeftRight,
} from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", labelEn: "Home", labelBn: "হোম", icon: Home },
  { href: "/prescriptions", labelEn: "Prescriptions", labelBn: "প্রেসক্রিপশন", icon: FileText },
  { href: "/compare", labelEn: "Compare Meds", labelBn: "ওষুধ যাচাই", icon: ArrowLeftRight },
  { href: "/schedule", labelEn: "Daily Routine", labelBn: "ওষুধের রুটিন", icon: Clock },
  { href: "/labs", labelEn: "Lab Reports", labelBn: "ল্যাব রিপোর্ট", icon: Activity },
  { href: "/audit", labelEn: "Safety Check", labelBn: "সেফটি চেক", icon: ShieldCheck },
  { href: "/symptoms", labelEn: "Symptoms & Vitals", labelBn: "উপসর্গ ও ভাইটালস", icon: HeartPulse },
  { href: "/reports", labelEn: "Doctor Brief & SOS", labelBn: "ডক্টর ব্রিফ ও SOS", icon: ClipboardList },
  { href: "/chat", labelEn: "Care Assistant", labelBn: "কেয়ার অ্যাসিস্ট্যান্ট", icon: MessageCircleHeart },
];

const MOBILE_BOTTOM_TABS = [
  { href: "/", labelEn: "Home", labelBn: "হোম", icon: Home },
  { href: "/schedule", labelEn: "Routine", labelBn: "রুটিন", icon: Clock },
  { href: "/prescriptions", labelEn: "Scan", labelBn: "স্ক্যান", icon: ScanLine },
  { href: "/audit", labelEn: "Safety", labelBn: "সেফটি", icon: ShieldCheck },
  { href: "/chat", labelEn: "Ask AI", labelBn: "সহায়তা", icon: MessageCircleHeart },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const {
    patients,
    activePatient,
    setActivePatientId,
    refreshPatients,
    uiLang,
    setUiLang,
    serviceError,
  } = usePatient();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [showAddModal, setShowAddModal] = useState(false);
  const [quickSearch, setQuickSearch] = useState("");
  const [saving, setSaving] = useState(false);
  const [formErr, setFormErr] = useState<string | null>(null);

  const [form, setForm] = useState({
    name: "",
    age: "35",
    sex: "male" as "male" | "female" | "other",
    weight_kg: "",
    is_pregnant: false,
    is_lactating: false,
    blood_group: "O+",
    allergies: "",
    chronic_conditions: "",
    ec_name: "",
    ec_phone: "",
    ec_relation: "",
    preferred_language: "bn" as "bn" | "en" | "banglish",
  });

  function getInitials(name?: string) {
    if (!name) return "MT";
    return name
      .split(/\s+/)
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase() || "")
      .join("");
  }

  function handleQuickSearch(e: React.FormEvent) {
    e.preventDefault();
    const q = quickSearch.trim();
    if (!q) return;
    setQuickSearch("");
    router.push(`/chat?q=${encodeURIComponent(q)}`);
  }

  async function handleAddPatient(e: React.FormEvent) {
    e.preventDefault();
    if (!form.name.trim()) {
      setFormErr("Please enter the family member's name.");
      return;
    }
    setSaving(true);
    setFormErr(null);
    try {
      const created = await api.createPatient({
        name: form.name.trim(),
        age: Number(form.age) || 30,
        sex: form.sex,
        weight_kg: form.weight_kg ? Number(form.weight_kg) : null,
        is_pregnant: form.sex === "female" ? form.is_pregnant : false,
        is_lactating: form.sex === "female" ? form.is_lactating : false,
        blood_group: form.blood_group || null,
        allergies: form.allergies.split(",").map((s) => s.trim()).filter(Boolean),
        chronic_conditions: form.chronic_conditions.split(",").map((s) => s.trim()).filter(Boolean),
        emergency_contact: {
          name: form.ec_name.trim(),
          phone: form.ec_phone.trim(),
          relation: form.ec_relation.trim(),
        },
        preferred_language: form.preferred_language,
      });
      await refreshPatients();
      setActivePatientId(created.id);
      setShowAddModal(false);
      setForm({
        name: "",
        age: "35",
        sex: "male",
        weight_kg: "",
        is_pregnant: false,
        is_lactating: false,
        blood_group: "O+",
        allergies: "",
        chronic_conditions: "",
        ec_name: "",
        ec_phone: "",
        ec_relation: "",
        preferred_language: "bn",
      });
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : "Could not save family profile");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="min-h-dvh px-0 py-0 lg:px-6 lg:py-5">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-xl focus:bg-[#8B5CF6] focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>

      {/* Spatial Frame Wrapper */}
      <div className="mx-auto flex max-w-[1400px] items-start gap-4">
        {/* Desktop Floating VisionOS Ornament Icon Rail */}
        <aside
          aria-label="Primary navigation"
          className="no-print glass-rail sticky top-8 hidden shrink-0 flex-col items-center gap-2 rounded-full px-2 py-3 lg:flex"
        >
          <Link
            href="/"
            title="MedTrust"
            className="mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-gradient-to-br from-[#8B5CF6] to-[#6D28D9] text-white shadow-lg"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
              <path d="M12 2L4 5v6c0 5.55 3.84 10.74 8 12 4.16-1.26 8-6.45 8-12V5l-8-3z" />
              <path d="M12 8v8M8 12h8" strokeLinecap="round" />
            </svg>
          </Link>

          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                title={uiLang === "bn" ? item.labelBn : item.labelEn}
                aria-label={uiLang === "bn" ? item.labelBn : item.labelEn}
                className={`group relative flex h-11 w-11 items-center justify-center rounded-full transition-colors ${
                  active
                    ? "bg-white/22 text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.35)]"
                    : "text-[#C9BDDC] hover:bg-white/10 hover:text-white"
                }`}
              >
                <Icon className="h-[19px] w-[19px]" aria-hidden="true" />
              </Link>
            );
          })}
        </aside>

        {/* Main Rounded Frosted Glass Canvas */}
        <div className="glass-shell flex min-h-dvh w-full flex-col lg:min-h-[calc(100dvh-40px)] lg:rounded-[30px]">
          {/* Top Spatial Glass Bar (Search + Bell + Profile Pill) */}
          <header className="no-print sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-[#1B102F]/70 px-4 py-3.5 backdrop-blur-xl sm:px-6 lg:rounded-t-[30px] lg:bg-transparent">
            <div className="flex flex-1 items-center gap-2.5">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open menu"
                className="flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-full border border-white/15 bg-white/8 text-white hover:bg-white/15 lg:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>

              <Link href="/" className="font-heading text-base font-bold text-white lg:hidden">
                MedTrust
              </Link>

              {/* Frosted Search Bar (VisionOS Style) */}
              <form onSubmit={handleQuickSearch} className="relative hidden max-w-md flex-1 sm:block">
                <Search
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#A798C2]"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={quickSearch}
                  onChange={(e) => setQuickSearch(e.target.value)}
                  placeholder={
                    uiLang === "bn"
                      ? "যেকোনো ওষুধ, রিপোর্ট বা লক্ষণ নিয়ে জিজ্ঞেস করুন..."
                      : "Find any medicine, lab report, or ask MedTrust..."
                  }
                  className="h-11 w-full rounded-full border border-white/14 bg-white/8 pl-10 pr-4 text-sm text-white placeholder-[#A798C2] transition-colors focus:border-[#A78BFA]/60 focus:bg-white/12 focus:outline-none"
                />
              </form>
            </div>

            {/* Right Utility Pills */}
            <div className="flex items-center gap-2">
              {/* Language Segmented Pill */}
              <div
                role="group"
                aria-label="Interface language"
                className="inline-flex rounded-full border border-white/14 bg-white/8 p-0.5 text-xs font-semibold"
              >
                <button
                  type="button"
                  onClick={() => setUiLang("en")}
                  className={`min-h-[32px] cursor-pointer rounded-full px-2.5 transition-colors ${
                    uiLang === "en" ? "bg-[#8B5CF6] text-white shadow-sm" : "text-[#C9BDDC] hover:text-white"
                  }`}
                >
                  EN
                </button>
                <button
                  type="button"
                  onClick={() => setUiLang("bn")}
                  className={`min-h-[32px] cursor-pointer rounded-full px-2.5 transition-colors ${
                    uiLang === "bn" ? "bg-[#8B5CF6] text-white shadow-sm" : "text-[#C9BDDC] hover:text-white"
                  }`}
                >
                  বাংলা
                </button>
              </div>

              {/* Safety Alerts Bell */}
              <Link
                href="/audit"
                aria-label="Safety notifications"
                className="hidden h-10 w-10 items-center justify-center rounded-full border border-white/14 bg-white/8 text-[#E5DDF5] transition-colors hover:bg-white/15 sm:flex"
              >
                <Bell className="h-4 w-4" aria-hidden="true" />
              </Link>

              {/* Family Profile Dropdown Pill (Just like Sarah Lee card in reference!) */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setProfileMenuOpen((v) => !v)}
                  className="flex min-h-[42px] cursor-pointer items-center gap-2.5 rounded-full border border-white/16 bg-white/10 pl-1.5 pr-3 text-left transition-colors hover:bg-white/16"
                >
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#A78BFA] to-[#6D28D9] text-xs font-bold text-white">
                    {getInitials(activePatient?.name)}
                  </span>
                  <div className="hidden min-w-0 sm:block">
                    <div className="max-w-[140px] truncate text-xs font-semibold text-white">
                      {activePatient ? activePatient.name : "Add Profile"}
                    </div>
                    <div className="text-[10px] text-[#C9BDDC]">
                      {activePatient
                        ? `${activePatient.age}y • ${activePatient.blood_group || "Family Care"}`
                        : "Tap to setup"}
                    </div>
                  </div>
                  <ChevronDown className="h-3.5 w-3.5 text-[#C9BDDC]" aria-hidden="true" />
                </button>

                {profileMenuOpen && (
                  <div className="clinical-card absolute right-0 mt-2 w-64 p-2 shadow-2xl">
                    <div className="px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-wider text-[#9889B2]">
                      {uiLang === "bn" ? "পরিবারের সদস্য পরিবর্তন করুন" : "Switch Family Member"}
                    </div>
                    <div className="space-y-1">
                      {patients.map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          onClick={() => {
                            setActivePatientId(p.id);
                            setProfileMenuOpen(false);
                          }}
                          className={`flex w-full cursor-pointer items-center justify-between rounded-xl px-3 py-2 text-left text-xs font-medium transition-colors ${
                            p.id === activePatient?.id
                              ? "bg-[#8B5CF6]/25 text-white"
                              : "text-[#D4C8E8] hover:bg-white/8"
                          }`}
                        >
                          <span className="truncate">{p.name}</span>
                          <span className="font-mono-num text-[11px] text-[#A798C2]">{p.age}y</span>
                        </button>
                      ))}
                    </div>
                    <div className="mt-2 border-t border-white/10 pt-2">
                      <button
                        type="button"
                        onClick={() => {
                          setProfileMenuOpen(false);
                          setShowAddModal(true);
                        }}
                        className="flex w-full cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-[#C4B5FD] hover:bg-white/10"
                      >
                        <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{uiLang === "bn" ? "নতুন সদস্য যোগ করুন" : "Add Family Member"}</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </header>

          {/* Service Notice */}
          {serviceError && (
            <div className="no-print mx-4 mt-4 flex items-center gap-2.5 rounded-2xl border border-[#FB7185]/40 bg-[#FB7185]/15 px-4 py-3 text-sm text-[#FFE4E6] sm:mx-6">
              <AlertCircle className="h-4 w-4 shrink-0 text-[#FB7185]" aria-hidden="true" />
              <span>{serviceError}</span>
            </div>
          )}

          {/* Main Workspace Content */}
          <main
            id="main-content"
            className="flex-1 px-4 pb-28 pt-5 sm:px-6 lg:px-7 lg:pb-8 lg:pt-6"
          >
            {children}
          </main>
        </div>
      </div>

      {/* Mobile Slide-Over Glass Drawer */}
      {mobileOpen && (
        <div className="no-print fixed inset-0 z-50 lg:hidden">
          <div
            className="fixed inset-0 bg-black/55 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col border-r border-white/15 bg-[#1B1030]/95 p-4 backdrop-blur-2xl">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#6D28D9] text-white">
                  <ShieldCheck className="h-5 w-5" />
                </span>
                <div>
                  <div className="font-heading text-sm font-bold text-white">MedTrust</div>
                  <div className="text-[11px] text-[#B8A9D1]">Personal Care Companion</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close menu"
                className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-full bg-white/10 text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <nav className="mt-4 flex-1 space-y-1 overflow-y-auto">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={`flex min-h-[44px] items-center gap-3 rounded-xl px-3.5 text-sm font-medium transition-colors ${
                      active
                        ? "bg-[#8B5CF6]/25 font-semibold text-white"
                        : "text-[#C9BDDC] hover:bg-white/8 hover:text-white"
                    }`}
                  >
                    <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
                    <span>{uiLang === "bn" ? item.labelBn : item.labelEn}</span>
                  </Link>
                );
              })}
            </nav>

            <button
              type="button"
              onClick={() => {
                setMobileOpen(false);
                setShowAddModal(true);
              }}
              className="btn-primary mt-3 flex items-center justify-center gap-2 text-xs font-semibold"
            >
              <UserPlus className="h-4 w-4" /> Add Family Member
            </button>
          </aside>
        </div>
      )}

      {/* Floating VisionOS Glass Mobile Bottom Pill Dock */}
      <nav
        aria-label="Mobile navigation"
        className="no-print fixed inset-x-3 bottom-3 z-30 pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        <div className="glass-rail mx-auto grid max-w-md grid-cols-5 rounded-full px-1.5 py-1.5">
          {MOBILE_BOTTOM_TABS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex min-h-[48px] flex-col items-center justify-center gap-0.5 rounded-full text-[10px] font-semibold transition-colors ${
                  active ? "bg-white/20 text-white" : "text-[#C9BDDC] hover:text-white"
                }`}
              >
                <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
                <span>{uiLang === "bn" ? item.labelBn : item.labelEn}</span>
              </Link>
            );
          })}
        </div>
      </nav>

      {/* Add Family Member Glass Modal */}
      {showAddModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="add-member-title"
          className="no-print fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-md"
        >
          <div className="clinical-card max-h-[90dvh] w-full max-w-lg overflow-y-auto p-6">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <h2 id="add-member-title" className="font-heading text-lg font-bold text-white">
                {uiLang === "bn" ? "পরিবারের নতুন সদস্য যোগ করুন" : "Add Family Member"}
              </h2>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                aria-label="Close dialog"
                className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleAddPatient} className="mt-4 space-y-4">
              {formErr && (
                <div className="rounded-xl border border-[#FB7185]/40 bg-[#FB7185]/15 p-3 text-xs font-medium text-[#FFE4E6]">
                  {formErr}
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">
                    Full Name / Relation *
                  </label>
                  <input
                    type="text"
                    required
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    placeholder="e.g., Ammu (Rahima Begum)"
                    className="glass-input w-full px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Age *</label>
                  <input
                    type="number"
                    min={0}
                    max={125}
                    required
                    value={form.age}
                    onChange={(e) => setForm({ ...form, age: e.target.value })}
                    className="glass-input w-full px-3.5 py-2.5 text-sm font-mono-num"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Sex</label>
                  <select
                    value={form.sex}
                    onChange={(e) =>
                      setForm({ ...form, sex: e.target.value as "male" | "female" | "other" })
                    }
                    className="glass-input w-full px-3.5 py-2.5 text-sm"
                  >
                    <option value="male">Male</option>
                    <option value="female">Female</option>
                    <option value="other">Other</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Weight (kg)</label>
                  <input
                    type="number"
                    step="0.5"
                    value={form.weight_kg}
                    onChange={(e) => setForm({ ...form, weight_kg: e.target.value })}
                    placeholder="65"
                    className="glass-input w-full px-3.5 py-2.5 text-sm font-mono-num"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">Blood Group</label>
                  <input
                    type="text"
                    value={form.blood_group}
                    onChange={(e) => setForm({ ...form, blood_group: e.target.value })}
                    placeholder="B+"
                    className="glass-input w-full px-3.5 py-2.5 text-sm"
                  />
                </div>
              </div>

              {form.sex === "female" && (
                <div className="flex flex-wrap gap-4 rounded-xl border border-[#FBBF24]/30 bg-[#FBBF24]/12 p-3 text-xs font-medium text-[#FDE68A]">
                  <label className="flex cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      checked={form.is_pregnant}
                      onChange={(e) => setForm({ ...form, is_pregnant: e.target.checked })}
                    />
                    Currently Pregnant
                  </label>
                  <label className="flex cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      checked={form.is_lactating}
                      onChange={(e) => setForm({ ...form, is_lactating: e.target.checked })}
                    />
                    Breastfeeding
                  </label>
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">
                  Known Allergies (comma-separated)
                </label>
                <input
                  type="text"
                  value={form.allergies}
                  onChange={(e) => setForm({ ...form, allergies: e.target.value })}
                  placeholder="e.g., Penicillin, Sulfa"
                  className="glass-input w-full px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">
                  Health Conditions (comma-separated)
                </label>
                <input
                  type="text"
                  value={form.chronic_conditions}
                  onChange={(e) => setForm({ ...form, chronic_conditions: e.target.value })}
                  placeholder="e.g., Hypertension, Type 2 Diabetes"
                  className="glass-input w-full px-3.5 py-2.5 text-sm"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">
                    Emergency Contact
                  </label>
                  <input
                    type="text"
                    value={form.ec_name}
                    onChange={(e) => setForm({ ...form, ec_name: e.target.value })}
                    placeholder="Contact person"
                    className="glass-input w-full px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#C9BDDC]">
                    Emergency Phone
                  </label>
                  <input
                    type="tel"
                    value={form.ec_phone}
                    onChange={(e) => setForm({ ...form, ec_phone: e.target.value })}
                    placeholder="+880-17..."
                    className="glass-input w-full px-3.5 py-2.5 text-sm font-mono-num"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="btn-secondary px-4 text-sm font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="btn-primary px-5 text-sm font-semibold disabled:opacity-50"
                >
                  {saving ? "Saving..." : "Save Profile"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
