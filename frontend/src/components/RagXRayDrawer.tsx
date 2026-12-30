"use client";

import React, { useState } from "react";
import { Layers, GitBranch, RotateCcw, ShieldCheck, X, Cpu } from "lucide-react";
import { RAGTrace } from "@/lib/api";

export function RagXRayDrawer({
  trace,
  graph,
  onClose,
}: {
  trace: RAGTrace | null;
  graph: {
    nodes: { id: string; label: string; node_type: string; trust_level: string }[];
    edges: { source: string; target: string; relation: string; trust_level: string }[];
  } | null;
  onClose?: () => void;
}) {
  const [tab, setTab] = useState<"dag" | "rrf" | "graph">("dag");

  if (!trace) {
    return (
      <div className="clinical-card flex h-full flex-col items-center justify-center p-6 text-center">
        <Layers className="h-8 w-8 text-[#0891B2]" aria-hidden="true" />
        <h3 className="mt-3 font-heading text-sm font-bold text-[#0F292E]">
          Non-Linear RAG X-Ray Inspector
        </h3>
        <p className="mt-1 text-xs text-[#476268]">
          Send a question or click &quot;Inspect in RAG X-Ray&quot; on any answer or audit to watch
          the 4-store parallel retrieval DAG, RRF fusion scores, Knowledge Graph multi-hop paths,
          and cyclic CRAG reflection loop live.
        </p>
      </div>
    );
  }

  const nodeStatusColor = (status: string) => {
    if (status === "triggered") return { fill: "#FFF1F2", stroke: "#E11D48", text: "#9F1239" };
    if (status === "looped" || status === "rewritten")
      return { fill: "#FFFBEB", stroke: "#D97706", text: "#92400E" };
    if (status === "skipped") return { fill: "#F1F5F9", stroke: "#94A3B8", text: "#64748B" };
    return { fill: "#ECFDF5", stroke: "#0F766E", text: "#065F46" };
  };

  const getNode = (id: string) => trace.nodes.find((n) => n.id === id);

  return (
    <div className="clinical-card flex h-full flex-col overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#DCE8E8] bg-[#F7FAFA] px-4 py-3">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-[#0891B2]" aria-hidden="true" />
          <div>
            <div className="font-heading text-sm font-bold text-[#0F292E]">
              Non-Linear RAG X-Ray
            </div>
            <div className="font-mono-num text-[11px] text-[#476268]">
              {trace.total_duration_ms}ms • {trace.branches_activated.length} branches • CRAG loops:{" "}
              {trace.crag.loop_count}
            </div>
          </div>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close X-Ray inspector"
            className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-[#476268] hover:bg-[#E5F0F0]"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Sub-tabs */}
      <div className="flex border-b border-[#DCE8E8] px-3 pt-2 text-xs font-semibold">
        {[
          { id: "dag", label: "DAG & CRAG Loop" },
          { id: "rrf", label: `RRF Fusion (${trace.rrf_fused.length})` },
          { id: "graph", label: `KG Multi-Hop (${trace.graph_paths.length})` },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id as "dag" | "rrf" | "graph")}
            className={`cursor-pointer border-b-2 px-3 py-2 transition-colors ${
              tab === t.id
                ? "border-[#0F766E] text-[#0F766E]"
                : "border-transparent text-[#647D82] hover:text-[#0F292E]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Content */}
      <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
        {tab === "dag" && (
          <>
            {/* Interactive SVG Non-Linear DAG Visualization */}
            <div className="rounded-xl border border-[#DCE8E8] bg-[#F7FAFA] p-3">
              <div className="mb-2 flex items-center justify-between text-[11px] font-semibold text-[#476268]">
                <span>Live Non-Linear Execution Graph (DAG + Cyclic CRAG)</span>
                {trace.crag.loop_count > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-md bg-[#FFFBEB] px-2 py-0.5 text-[#B45309]">
                    <RotateCcw className="h-3 w-3" /> Loop ×{trace.crag.loop_count}
                  </span>
                )}
              </div>
              <svg viewBox="-10 0 434 330" className="w-full" role="img" aria-label="Non-linear hybrid RAG DAG execution graph">
                <defs>
                  <marker id="arrow" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                    <path d="M0,0 L6,3 L0,6 Z" fill="#0891B2" />
                  </marker>
                  <marker id="arrow-muted" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                    <path d="M0,0 L6,3 L0,6 Z" fill="#94A3B8" />
                  </marker>
                  <marker id="arrow-loop" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                    <path d="M0,0 L6,3 L0,6 Z" fill="#D97706" />
                  </marker>
                </defs>

                {/* Edges from Router to 4 Parallel Branches (dashed gray if skipped) */}
                {[
                  { id: "bm25", bx: 55 },
                  { id: "vector", bx: 155 },
                  { id: "graph", bx: 255 },
                  { id: "deterministic", bx: 355 },
                ].map(({ id, bx }) => {
                  const active = (getNode(id)?.status || "skipped") !== "skipped";
                  return (
                    <g key={id}>
                      <line
                        x1="210"
                        y1="44"
                        x2={bx}
                        y2="92"
                        stroke={active ? "#0891B2" : "#CBD5E1"}
                        strokeWidth={active ? "1.6" : "1.1"}
                        strokeDasharray={active ? undefined : "4 3"}
                        markerEnd={active ? "url(#arrow)" : "url(#arrow-muted)"}
                      />
                      <line
                        x1={bx}
                        y1="132"
                        x2="210"
                        y2="164"
                        stroke={active ? "#0F766E" : "#CBD5E1"}
                        strokeWidth={active ? "1.6" : "1.1"}
                        strokeDasharray={active ? undefined : "4 3"}
                        markerEnd={active ? "url(#arrow)" : "url(#arrow-muted)"}
                      />
                    </g>
                  );
                })}
                {/* RRF -> CRAG -> Synthesis -> Critic */}
                <line x1="210" y1="198" x2="210" y2="216" stroke="#0F766E" strokeWidth="1.5" markerEnd="url(#arrow)" />
                <line x1="210" y1="250" x2="210" y2="268" stroke="#0F766E" strokeWidth="1.5" markerEnd="url(#arrow)" />
                <line x1="210" y1="298" x2="210" y2="306" stroke="#0F766E" strokeWidth="1.5" />

                {/* Cyclic CRAG Loop-Back Curved Edge (padded inside viewBox so it never clips on mobile 390px) */}
                <path
                  d="M 105 233 C -2 233, -2 112, 8 112"
                  fill="none"
                  stroke={trace.crag.loop_count > 0 ? "#D97706" : "#CBD5E1"}
                  strokeWidth={trace.crag.loop_count > 0 ? "2" : "1.2"}
                  strokeDasharray="4 3"
                  markerEnd={trace.crag.loop_count > 0 ? "url(#arrow-loop)" : undefined}
                />

                {/* Node 1: Router */}
                {(() => {
                  const st = nodeStatusColor(getNode("router")?.status || "completed");
                  return (
                    <g>
                      <rect x="95" y="10" width="230" height="34" rx="10" fill={st.fill} stroke={st.stroke} strokeWidth="1.5" />
                      <text x="210" y="31" textAnchor="middle" fontSize="11" fontWeight="700" fill={st.text}>
                        Node 1: Adaptive Router &amp; Triage
                      </text>
                    </g>
                  );
                })()}

                {/* 4 Parallel Retrieval Branches */}
                {[
                  { id: "bm25", label: "BM25 FTS5", x: 10 },
                  { id: "vector", label: "Dense Vector", x: 110 },
                  { id: "graph", label: "Multi-Hop KG", x: 210 },
                  { id: "deterministic", label: "Clinical Rules", x: 310 },
                ].map((b) => {
                  const n = getNode(b.id);
                  const st = nodeStatusColor(n?.status || "skipped");
                  const hits = trace.branch_hits[b.id]?.length || 0;
                  return (
                    <g key={b.id}>
                      <rect x={b.x} y="92" width="90" height="40" rx="9" fill={st.fill} stroke={st.stroke} strokeWidth="1.4" />
                      <text x={b.x + 45} y="109" textAnchor="middle" fontSize="10" fontWeight="700" fill={st.text}>
                        {b.label}
                      </text>
                      <text x={b.x + 45} y="123" textAnchor="middle" fontSize="9.5" fill={st.text}>
                        {hits} hits
                      </text>
                    </g>
                  );
                })}

                {/* Node 3: RRF */}
                <g>
                  <rect x="100" y="164" width="220" height="34" rx="10" fill="#E6F6FA" stroke="#0891B2" strokeWidth="1.5" />
                  <text x="210" y="185" textAnchor="middle" fontSize="11" fontWeight="700" fill="#0E7490">
                    Node 3: Weighted RRF Fusion ({trace.rrf_fused.length})
                  </text>
                </g>

                {/* Node 4: Cyclic CRAG */}
                {(() => {
                  const st = nodeStatusColor(getNode("crag")?.status || "completed");
                  return (
                    <g>
                      <rect x="105" y="216" width="210" height="34" rx="10" fill={st.fill} stroke={st.stroke} strokeWidth="1.5" />
                      <text x="210" y="237" textAnchor="middle" fontSize="11" fontWeight="700" fill={st.text}>
                        Node 4: Cyclic CRAG Gate (loops: {trace.crag.loop_count})
                      </text>
                    </g>
                  );
                })()}

                {/* Node 5 & 6: Synthesis + Critic */}
                {(() => {
                  const st = nodeStatusColor(getNode("critic")?.status || "completed");
                  return (
                    <g>
                      <rect x="75" y="268" width="270" height="44" rx="10" fill={st.fill} stroke={st.stroke} strokeWidth="1.5" />
                      <text x="210" y="287" textAnchor="middle" fontSize="11" fontWeight="700" fill={st.text}>
                        Node 5–6: Synthesis + Safety Critic Gate
                      </text>
                      <text x="210" y="302" textAnchor="middle" fontSize="9.5" fill={st.text}>
                        {trace.critic.passed ? "Verified Safe & Grounded" : "Safety Guardrail Applied"}
                      </text>
                    </g>
                  );
                })()}
              </svg>
            </div>

            {/* Canonical Normalization + CRAG Detail */}
            <div className="space-y-2 rounded-xl border border-[#DCE8E8] bg-white p-3">
              <div className="font-semibold text-[#0F292E]">Canonical Query &amp; CRAG Reflection</div>
              <p className="font-mono-num text-[11px] text-[#476268] break-words">
                {trace.canonical_query}
              </p>
              <p className="text-[11px] text-[#0F766E]">{trace.crag.reason}</p>
              {trace.crag.rewritten_queries.map((rq, i) => (
                <div key={i} className="rounded-lg bg-[#FFFBEB] px-2.5 py-1.5 font-mono-num text-[11px] text-[#92400E]">
                  Loop {i + 1} query: {rq}
                </div>
              ))}
            </div>

            {/* Per-Node Execution Log */}
            <div className="space-y-1.5">
              {trace.nodes.map((n) => (
                <div
                  key={n.id}
                  className="flex items-start justify-between gap-2 rounded-lg border border-[#DCE8E8] bg-[#F7FAFA] px-3 py-2"
                >
                  <div>
                    <div className="font-semibold text-[#0F292E]">{n.label}</div>
                    <div className="text-[11px] text-[#476268]">{n.detail}</div>
                  </div>
                  <span className="shrink-0 font-mono-num text-[11px] text-[#647D82]">
                    {n.duration_ms}ms
                  </span>
                </div>
              ))}
            </div>
          </>
        )}

        {tab === "rrf" && (
          <div className="space-y-2.5">
            {trace.rrf_fused.map((item, idx) => (
              <div key={item.id} className="rounded-xl border border-[#DCE8E8] bg-[#F7FAFA] p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[#0F292E]">
                    [S{idx + 1}] {item.title}
                  </span>
                  <span className="rounded-md bg-white px-2 py-0.5 font-mono-num text-[11px] font-bold text-[#0F766E] border border-[#DCE8E8]">
                    RRF {item.rrf_score}
                  </span>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {item.pinned && (
                    <span className="inline-flex items-center gap-1 rounded bg-[#FFF1F2] px-1.5 py-0.5 text-[10px] font-bold text-[#BE123C]">
                      <ShieldCheck className="h-3 w-3" /> PINNED RULE
                    </span>
                  )}
                  {item.sources.map((src) => (
                    <span
                      key={src}
                      className="rounded bg-[#E6F6FA] px-1.5 py-0.5 text-[10px] font-semibold uppercase text-[#0E7490]"
                    >
                      {src}
                    </span>
                  ))}
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-[#476268]">{item.snippet}</p>
                <div className="mt-1 text-[10px] text-[#647D82]">Source: {item.source_ref}</div>
              </div>
            ))}
          </div>
        )}

        {tab === "graph" && (
          <div className="space-y-3">
            <div className="font-semibold text-[#0F292E]">
              Multi-Hop Clinical Knowledge Graph Paths ({trace.graph_paths.length})
            </div>
            {trace.graph_paths.length === 0 ? (
              <p className="text-[#647D82]">No multi-hop graph paths triggered for this query.</p>
            ) : (
              trace.graph_paths.map((p, i) => (
                <div key={i} className="rounded-xl border border-[#DCE8E8] bg-[#F7FAFA] p-3">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="inline-flex items-center gap-1 font-bold text-[#0891B2]">
                      <GitBranch className="h-3.5 w-3.5" /> {p.hops}-Hop Traversal
                    </span>
                    <span className="rounded bg-white px-2 py-0.5 font-mono-num text-[10px] uppercase text-[#476268]">
                      {p.trust_level}
                    </span>
                  </div>
                  <p className="mt-1.5 font-mono-num text-[11px] leading-relaxed text-[#0F292E] break-words">
                    {p.summary}
                  </p>
                </div>
              ))
            )}

            {graph && graph.nodes.length > 0 && (
              <div className="rounded-xl border border-[#DCE8E8] bg-white p-3">
                <div className="mb-2 font-semibold text-[#0F292E]">
                  Active Patient Subgraph ({graph.nodes.length} nodes, {graph.edges.length} edges)
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {graph.nodes.slice(0, 24).map((nd) => (
                    <span
                      key={nd.id}
                      className="rounded-lg border border-[#DCE8E8] bg-[#F7FAFA] px-2 py-1 text-[11px]"
                    >
                      <span className="font-semibold text-[#0F292E]">{nd.label}</span>{" "}
                      <span className="text-[10px] text-[#647D82]">({nd.node_type})</span>
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
