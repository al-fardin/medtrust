"use client";

import React, { useEffect, useState, useCallback, useRef, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import {
  Send,
  MessageCircleHeart,
  BookOpen,
  Sparkles,
  HelpCircle,
  ChevronDown,
  ChevronUp,
  ShieldCheck,
} from "lucide-react";
import { usePatient } from "@/context/PatientContext";
import { api, ChatResponse } from "@/lib/api";
import {
  EmergencyBanner,
  EmptyState,
  ErrorBanner,
  TrafficLightPill,
} from "@/components/ui/ClinicalPrimitives";

interface ChatItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  structured_json?: ChatResponse["answer"] | null;
  citations_json?: ChatResponse["citations"] | null;
  emergency_json?: ChatResponse["emergency_alert"] | null;
}

const SAMPLE_PROMPTS = [
  "আব্বুর Seclo আর Clopid একসাথে খাওয়া কি নিরাপদ?",
  "Why is Serum Creatinine rising and is Voltalin safe?",
  "Bizoran ar Amlocard eksathe khele ki kono shomossha hobe?",
  "When should Coralcal-D and Ferix be taken for best absorption?",
];

function ChatPageInner() {
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q");
  const { activePatient, uiLang } = usePatient();
  const [messages, setMessages] = useState<ChatItem[]>([]);
  const [input, setInput] = useState("");
  const [replyLang, setReplyLang] = useState<"bn" | "en" | "banglish">("bn");
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [openSources, setOpenSources] = useState<Record<string, boolean>>({});
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const sentInitialRef = useRef(false);

  const loadChat = useCallback(async (pid: string) => {
    try {
      const hist = await api.getChatHistory(pid);
      setMessages(hist);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load conversation");
    }
  }, []);

  useEffect(() => {
    if (activePatient?.id) loadChat(activePatient.id);
  }, [activePatient?.id, loadChat]);

  const handleSend = useCallback(
    async (promptOverride?: string) => {
      const msg = (promptOverride ?? input).trim();
      if (!msg || !activePatient || sending) return;
      setSending(true);
      setErr(null);
      if (!promptOverride) setInput("");

      const tempUser: ChatItem = { id: `tmp-${Date.now()}`, role: "user", content: msg };
      setMessages((prev) => [...prev, tempUser]);

      try {
        const res = await api.sendChat({
          patient_id: activePatient.id,
          message: msg,
          language: replyLang,
        });
        const asst: ChatItem = {
          id: res.message_id,
          role: "assistant",
          content: res.answer.plain_summary,
          structured_json: res.answer,
          citations_json: res.citations,
          emergency_json: res.emergency_alert,
        };
        setMessages((prev) => [...prev, asst]);
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Could not get a reply right now. Please try again.");
      } finally {
        setSending(false);
      }
    },
    [activePatient, input, replyLang, sending]
  );

  useEffect(() => {
    if (initialQ && activePatient?.id && !sentInitialRef.current) {
      sentInitialRef.current = true;
      handleSend(initialQ);
    }
  }, [initialQ, activePatient?.id, handleSend]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, sending]);

  if (!activePatient) {
    return (
      <EmptyState
        icon={MessageCircleHeart}
        title={uiLang === "bn" ? "একটি প্রোফাইল নির্বাচন করুন" : "Select a Family Profile"}
        description={
          uiLang === "bn"
            ? "ওষুধ, রিপোর্ট বা উপসর্গ নিয়ে প্রশ্ন করতে পরিবারের একজন সদস্য নির্বাচন করুন।"
            : "Choose a family member to ask personalized questions about their medicines, timing, and lab reports."
        }
      />
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-heading text-xl font-bold text-white sm:text-2xl">
            {uiLang === "bn" ? "মেডট্রাস্ট কেয়ার অ্যাসিস্ট্যান্ট" : "MedTrust Care Assistant"}
          </h1>
          <p className="text-xs text-[#C9BDDC] sm:text-sm">
            {uiLang === "bn"
              ? `${activePatient.name}-এর প্রেসক্রিপশন ও রিপোর্ট অনুযায়ী বাংলা, Banglish বা ইংরেজিতে প্রশ্ন করুন`
              : `Personalized, evidence-backed answers for ${activePatient.name} in বাংলা, Banglish, or English`}
          </p>
        </div>

        <div className="inline-flex rounded-full border border-white/14 bg-white/8 p-0.5 text-xs font-semibold">
          {(
            [
              ["bn", "বাংলা"],
              ["banglish", "Banglish"],
              ["en", "English"],
            ] as const
          ).map(([code, lbl]) => (
            <button
              key={code}
              type="button"
              onClick={() => setReplyLang(code)}
              className={`min-h-[32px] cursor-pointer rounded-full px-3 transition-colors ${
                replyLang === code ? "bg-[#8B5CF6] text-white" : "text-[#C9BDDC] hover:text-white"
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      </div>

      {err && <ErrorBanner message={err} />}

      <section className="clinical-card flex h-[calc(100dvh-295px)] min-h-[380px] flex-col overflow-hidden sm:h-[68vh]">
        <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6">
          {messages.length === 0 && (
            <div className="mx-auto max-w-xl space-y-5 py-6 text-center">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl border border-white/15 bg-[#8B5CF6]/20 text-[#C4B5FD]">
                <Sparkles className="h-7 w-7" aria-hidden="true" />
              </div>
              <div>
                <h2 className="font-heading text-lg font-bold text-white">
                  {uiLang === "bn"
                    ? `${activePatient.name}-এর স্বাস্থ্য নিয়ে কী জানতে চান?`
                    : `How can I help with ${activePatient.name}'s care today?`}
                </h2>
                <p className="mt-1.5 text-xs leading-relaxed text-[#C9BDDC] sm:text-sm">
                  {uiLang === "bn"
                    ? "ওষুধ খাওয়ার সঠিক সময়, দুটি ওষুধ একসাথে খাওয়া যাবে কি না, বা ল্যাব রিপোর্টের মানে সহজ ভাষায় জেনে নিন।"
                    : "Ask about medication timing, drug interactions, lab report meanings, or side effects."}
                </p>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {SAMPLE_PROMPTS.map((sp) => (
                  <button
                    key={sp}
                    type="button"
                    onClick={() => handleSend(sp)}
                    className="glass-tile cursor-pointer p-3.5 text-left text-xs font-medium leading-relaxed text-[#F5F0FF] transition-colors hover:border-[#A78BFA]/50 hover:bg-white/10"
                  >
                    {sp}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) =>
            m.role === "user" ? (
              <div key={m.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-gradient-to-br from-[#8B5CF6] to-[#6D28D9] px-4 py-3 text-sm leading-relaxed text-white shadow-md">
                  {m.content}
                </div>
              </div>
            ) : (
              <div key={m.id} className="space-y-2.5">
                {m.emergency_json?.triggered && (
                  <EmergencyBanner triggers={m.emergency_json.triggers} />
                )}
                <div className="glass-tile rounded-2xl rounded-bl-sm p-4 sm:p-5">
                  {m.structured_json && (
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <TrafficLightPill
                        level={m.structured_json.urgency}
                        label={m.structured_json.urgency_label}
                      />
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#86EFAC]">
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        Clinical Safety Checked
                      </span>
                    </div>
                  )}

                  <p className="whitespace-pre-line text-sm leading-relaxed text-[#F5F0FF]">
                    {m.structured_json?.plain_summary || m.content}
                  </p>

                  {m.structured_json?.next_steps && m.structured_json.next_steps.length > 0 && (
                    <div className="mt-3.5 rounded-xl border border-white/10 bg-black/25 p-3.5">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[#C4B5FD]">
                        {uiLang === "bn" ? "পরবর্তী করণীয়" : "Recommended Next Steps"}
                      </div>
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#E5DDF5]">
                        {m.structured_json.next_steps.map((s, i) => (
                          <li key={i}>{s}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {m.structured_json?.doctor_questions &&
                    m.structured_json.doctor_questions.length > 0 && (
                      <div className="mt-2.5 rounded-xl border border-[#8B5CF6]/30 bg-[#8B5CF6]/12 p-3.5">
                        <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#DDD6FE]">
                          <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
                          {uiLang === "bn" ? "ডাক্তারকে যে প্রশ্নগুলো করবেন" : "Questions to Ask Your Doctor"}
                        </div>
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#F5F0FF]">
                          {m.structured_json.doctor_questions.map((q, i) => (
                            <li key={i}>{q}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                  {m.citations_json && m.citations_json.length > 0 && (
                    <div className="mt-3 border-t border-white/10 pt-2.5">
                      <button
                        type="button"
                        onClick={() =>
                          setOpenSources((prev) => ({ ...prev, [m.id]: !prev[m.id] }))
                        }
                        className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-semibold text-[#C9BDDC] hover:text-white"
                      >
                        <BookOpen className="h-3.5 w-3.5 text-[#A78BFA]" aria-hidden="true" />
                        <span>Verified Clinical Sources ({m.citations_json.length})</span>
                        {openSources[m.id] ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                      {openSources[m.id] && (
                        <div className="mt-2 space-y-1.5">
                          {m.citations_json.map((c) => (
                            <div
                              key={c.id}
                              className="rounded-xl border border-white/10 bg-black/30 px-3 py-2 text-[11px] text-[#C9BDDC]"
                            >
                              <span className="font-mono-num font-bold text-[#A78BFA]">
                                [{c.id}]
                              </span>{" "}
                              <span className="font-semibold text-white">{c.label}</span>{" "}
                              <span className="text-[#9889B2]">— {c.source_ref}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            )
          )}

          {sending && (
            <div className="glass-tile flex items-center gap-2.5 p-4 text-xs font-medium text-[#C9BDDC]">
              <span className="h-2 w-2 animate-ping rounded-full bg-[#A78BFA]" aria-hidden="true" />
              <span>
                {uiLang === "bn"
                  ? "আপনার প্রেসক্রিপশন, রিপোর্ট ও ক্লিনিক্যাল গাইডলাইন যাচাই করা হচ্ছে..."
                  : "Reviewing prescriptions, lab history, and clinical references..."}
              </span>
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="flex items-center gap-2 border-t border-white/10 bg-black/25 p-3"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              uiLang === "bn"
                ? "ওষুধ, রিপোর্ট বা উপসর্গ নিয়ে প্রশ্ন লিখুন..."
                : "Ask about medicines, timing, lab values, or symptoms..."
            }
            className="glass-input min-h-[44px] flex-1 px-4 text-sm"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            aria-label="Send question"
            className="btn-primary inline-flex items-center gap-1.5 px-4 text-sm font-semibold disabled:opacity-50"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            <span className="hidden sm:inline">{uiLang === "bn" ? "পাঠান" : "Send"}</span>
          </button>
        </form>
      </section>
    </div>
  );
}

export default function ChatPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-[#C9BDDC]">Loading Care Assistant...</div>}>
      <ChatPageInner />
    </Suspense>
  );
}
