"use client";

import { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Search, Sparkles, ArrowRight, Zap, GitBranch, BarChart2 } from "lucide-react";

// ── Types ──────────────────────────────────────────────────────────────────
interface ReasoningStep {
  entity_id: string;
  entity_label: string;
  relation: string;
  next_entity_id: string;
  next_entity_label: string;
}

interface ReasoningResult {
  question: string;
  answer: string;
  steps: ReasoningStep[];
  success: boolean;
  error_message?: string;
  hops_count: number;
}

interface VectorSearchResult {
  entity_id: string;
  label: string;
  description?: string;
  score: number;
}

interface VectorQAResult {
  question: string;
  answer: string;
  retrieved_entities: VectorSearchResult[];
  success: boolean;
}

type Mode = "graph" | "vector";

const EXAMPLES = [
  "Who is the CEO of Tesla and where did they go to university?",
  "What country is the Eiffel Tower in and what is its capital?",
  "Who founded Apple and what city were they born in?",
];

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── Typewriter hook ────────────────────────────────────────────────────────
function useTypewriter(text: string, speed = 18) {
  const [displayed, setDisplayed] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    setDisplayed("");
    setDone(false);
    if (!text) return;
    let i = 0;
    const id = setInterval(() => {
      i++;
      setDisplayed(text.slice(0, i));
      if (i >= text.length) { clearInterval(id); setDone(true); }
    }, speed);
    return () => clearInterval(id);
  }, [text, speed]);

  return { displayed, done };
}

// ── ReasoningPath ──────────────────────────────────────────────────────────
function ReasoningPath({ steps }: { steps: ReasoningStep[] }) {
  if (!steps.length) return null;

  const nodes: string[] = [steps[0].entity_label];
  steps.forEach((s) => nodes.push(s.next_entity_label));

  return (
    <div className="mt-6">
      <div className="flex items-center gap-2 mb-4">
        <GitBranch size={14} className="text-blue-400" />
        <span className="text-xs font-medium text-slate-400 uppercase tracking-widest">Reasoning Path</span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {nodes.map((node, i) => (
          <div key={i} className="flex items-center gap-2">
            <motion.div
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: i * 0.12 }}
              className="glass rounded-xl px-4 py-2 text-sm font-medium text-slate-200"
            >
              {node}
            </motion.div>
            {i < steps.length && (
              <motion.div
                initial={{ opacity: 0, width: 0 }}
                animate={{ opacity: 1, width: "auto" }}
                transition={{ delay: i * 0.12 + 0.06 }}
                className="flex items-center gap-1"
              >
                <div className="h-px w-6 path-line" />
                <span className="text-xs text-slate-500 max-w-[100px] truncate">{steps[i].relation}</span>
                <div className="h-px w-6 path-line" />
                <ArrowRight size={12} className="text-purple-400" />
              </motion.div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

// ── VectorEntities ─────────────────────────────────────────────────────────
function VectorEntities({ entities }: { entities: VectorSearchResult[] }) {
  if (!entities.length) return null;
  return (
    <div className="mt-6">
      <div className="flex items-center gap-2 mb-4">
        <BarChart2 size={14} className="text-purple-400" />
        <span className="text-xs font-medium text-slate-400 uppercase tracking-widest">Retrieved Entities</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {entities.map((e, i) => (
          <motion.div
            key={e.entity_id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.07 }}
            className="glass rounded-xl px-3 py-1.5 flex items-center gap-2"
          >
            <span className="text-sm text-slate-200">{e.label}</span>
            <span className="text-xs text-slate-500">{(e.score * 100).toFixed(0)}%</span>
          </motion.div>
        ))}
      </div>
    </div>
  );
}

// ── AnswerCard ─────────────────────────────────────────────────────────────
function AnswerCard({ result, mode }: { result: ReasoningResult | VectorQAResult; mode: Mode }) {
  const { displayed, done } = useTypewriter(result.answer);

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="glass rounded-2xl p-6 mt-6"
    >
      <div className="flex items-center gap-2 mb-4">
        <Sparkles size={14} className="text-blue-400" />
        <span className="text-xs font-medium text-slate-400 uppercase tracking-widest">
          {mode === "graph" ? "GraphRAG Answer" : "Vector RAG Answer"}
        </span>
      </div>
      <p className="text-lg text-slate-100 leading-relaxed">
        {displayed}
        {!done && <span className="cursor" />}
      </p>

      {mode === "graph" && "steps" in result && (
        <ReasoningPath steps={(result as ReasoningResult).steps} />
      )}
      {mode === "vector" && "retrieved_entities" in result && (
        <VectorEntities entities={(result as VectorQAResult).retrieved_entities} />
      )}

      {mode === "graph" && "hops_count" in result && (result as ReasoningResult).hops_count > 0 && (
        <div className="mt-4 pt-4 border-t border-white/5 flex items-center gap-2">
          <Zap size={12} className="text-yellow-400" />
          <span className="text-xs text-slate-500">{(result as ReasoningResult).hops_count} hops traversed</span>
        </div>
      )}
    </motion.div>
  );
}

// ── LoadingDots ────────────────────────────────────────────────────────────
function LoadingDots() {
  return (
    <div className="flex items-center gap-1.5 py-2">
      {[0, 1, 2].map((i) => (
        <motion.div
          key={i}
          className="w-2 h-2 rounded-full bg-blue-400"
          animate={{ opacity: [0.3, 1, 0.3], scale: [0.8, 1.2, 0.8] }}
          transition={{ duration: 1.2, repeat: Infinity, delay: i * 0.2 }}
        />
      ))}
      <span className="ml-2 text-sm text-slate-400">Traversing knowledge graph…</span>
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────────────────────
export default function Home() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<Mode>("graph");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<ReasoningResult | VectorQAResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const hasResult = result !== null;

  async function handleSubmit(q?: string) {
    const question = (q ?? query).trim();
    if (!question || loading) return;
    if (q) setQuery(q);

    setLoading(true);
    setResult(null);
    setError(null);

    try {
      const endpoint = mode === "graph" ? "/api/query" : "/api/baseline/query";
      const res = await fetch(`${API_BASE}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      if (!res.ok) throw new Error(`Server error ${res.status}`);
      const data = await res.json();
      setResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="relative min-h-screen flex flex-col items-center px-4 py-16 overflow-hidden">
      {/* Background orbs */}
      <div className="orb orb-1" />
      <div className="orb orb-2" />
      <div className="orb orb-3" />

      <div className="relative z-10 w-full max-w-2xl flex flex-col items-center">

        {/* Header */}
        <AnimatePresence>
          {!hasResult && (
            <motion.div
              initial={{ opacity: 0, y: -20 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -20, height: 0 }}
              className="text-center mb-12"
            >
              <div className="inline-flex items-center gap-2 glass rounded-full px-4 py-1.5 mb-6 text-xs text-slate-400">
                <Sparkles size={12} className="text-blue-400" />
                Powered by Wikidata Knowledge Graph
              </div>
              <h1 className="text-5xl font-bold gradient-text mb-4 leading-tight">
                Ask Anything
              </h1>
              <p className="text-slate-400 text-lg">
                Multi-hop reasoning across millions of connected facts
              </p>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Mode toggle */}
        <div className="glass rounded-2xl p-1 flex gap-1 mb-6 self-center">
          {(["graph", "vector"] as Mode[]).map((m) => (
            <button
              key={m}
              onClick={() => { setMode(m); setResult(null); setError(null); }}
              className={`px-5 py-2 rounded-xl text-sm font-medium transition-all duration-200 ${
                mode === m
                  ? "bg-blue-500/20 text-blue-300 shadow-inner"
                  : "text-slate-500 hover:text-slate-300"
              }`}
            >
              {m === "graph" ? "⚡ GraphRAG" : "🔍 Vector RAG"}
            </button>
          ))}
        </div>

        {/* Search box */}
        <div className="w-full glass rounded-2xl p-1.5 flex gap-2">
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
            placeholder="Ask a multi-hop question…"
            className="flex-1 bg-transparent px-4 py-3 text-slate-100 placeholder-slate-600 outline-none text-base"
          />
          <button
            onClick={() => handleSubmit()}
            disabled={!query.trim() || loading}
            className="flex items-center gap-2 px-5 py-3 rounded-xl bg-blue-500/20 hover:bg-blue-500/30 text-blue-300 font-medium text-sm transition-all duration-200 disabled:opacity-30 disabled:cursor-not-allowed"
          >
            <Search size={16} />
            Ask
          </button>
        </div>

        {/* Example chips */}
        <AnimatePresence>
          {!hasResult && !loading && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="flex flex-wrap gap-2 mt-5 justify-center"
            >
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => handleSubmit(ex)}
                  className="glass rounded-full px-4 py-1.5 text-xs text-slate-400 hover:text-slate-200 hover:border-white/20 transition-all duration-200"
                >
                  {ex}
                </button>
              ))}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Loading */}
        <AnimatePresence>
          {loading && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="mt-8 w-full"
            >
              <LoadingDots />
            </motion.div>
          )}
        </AnimatePresence>

        {/* Error */}
        <AnimatePresence>
          {error && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="mt-6 w-full glass rounded-2xl p-4 border border-red-500/20 text-red-400 text-sm"
            >
              {error}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Result */}
        <AnimatePresence>
          {result && !loading && (
            <div className="w-full">
              <AnswerCard result={result} mode={mode} />
            </div>
          )}
        </AnimatePresence>

      </div>
    </main>
  );
}
