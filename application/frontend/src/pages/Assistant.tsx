import { Bot, ChevronDown, FileText, Loader2, Send, ShieldCheck, Sparkles, User } from "lucide-react";
import { useState } from "react";
import { DataTable, PageHeader, ResultChart, SqlBlock } from "../components/ui";
import { api } from "../lib/api";
import type { QueryResponse } from "../lib/types";

const suggestions = [
  "Which product categories drove the most revenue last quarter?",
  "Show monthly revenue and order volume for the last 12 months.",
  "Which regions have the highest return rate?",
  "Compare average order value by loyalty tier.",
];

interface ChatEntry {
  role: "user" | "assistant";
  text: string;
  result?: QueryResponse;
  citations?: { index: number; source: string }[];
}

export default function Assistant() {
  const [tab, setTab] = useState<"warehouse" | "documents">("warehouse");
  const [question, setQuestion] = useState("");
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showSql, setShowSql] = useState(true);

  const submit = async (prompt = question) => {
    const trimmed = prompt.trim();
    if (trimmed.length < 5 || loading) return;
    setQuestion("");
    setError("");
    setEntries((current) => [...current, { role: "user", text: trimmed }]);
    setLoading(true);
    try {
      if (tab === "warehouse") {
        const result = await api.ask(trimmed);
        setEntries((current) => [...current, { role: "assistant", text: result.summary, result }]);
      } else {
        const result = await api.askDocuments(trimmed);
        setEntries((current) => [...current, { role: "assistant", text: result.answer, citations: result.citations }]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "The assistant could not answer that question.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <PageHeader
        title="AI assistant"
        subtitle="Ask business questions in plain English. Every warehouse answer is generated from the approved semantic layer, validated, row-limited, and executed with a read-only role."
        actions={
          <div className="flex rounded-xl border border-slate-200 bg-white p-1">
            <button
              onClick={() => setTab("warehouse")}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${tab === "warehouse" ? "bg-ink text-white" : "text-slate-500"}`}
            >
              Warehouse
            </button>
            <button
              onClick={() => setTab("documents")}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${tab === "documents" ? "bg-ink text-white" : "text-slate-500"}`}
            >
              Documents
            </button>
          </div>
        }
      />

      <div className="grid gap-4 xl:grid-cols-4">
        <div className="card flex min-h-[640px] flex-col xl:col-span-3">
          <div className="flex-1 space-y-4 overflow-auto p-4 sm:p-5">
            {!entries.length && (
              <div className="grid h-full place-items-center py-10 text-center">
                <div className="max-w-lg">
                  <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-emerald-50 text-emerald-600">
                    {tab === "warehouse" ? <Sparkles size={22} /> : <FileText size={22} />}
                  </div>
                  <h2 className="mt-4 text-lg font-bold">
                    {tab === "warehouse" ? "What do you want to know?" : "Ask your internal documents"}
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    {tab === "warehouse"
                      ? "The assistant writes Redshift SQL against facts, dimensions, and approved metrics. It never executes SQL directly."
                      : "Answers are grounded in Bedrock Knowledge Base passages and always include citations."}
                  </p>
                  <div className="mt-5 grid gap-2 sm:grid-cols-2">
                    {(tab === "warehouse" ? suggestions : ["What is our refund policy?", "Summarize the data governance standard."]).map((item) => (
                      <button key={item} onClick={() => submit(item)} className="rounded-xl border border-slate-200 p-3 text-left text-xs text-slate-600 transition hover:border-emerald-300 hover:bg-emerald-50/30">
                        {item}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {entries.map((entry, index) => (
              <div key={index} className={`flex gap-3 ${entry.role === "user" ? "justify-end" : ""}`}>
                {entry.role === "assistant" && (
                  <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-ink text-mint">
                    <Bot size={15} />
                  </div>
                )}
                <div className={`max-w-[92%] ${entry.role === "user" ? "rounded-2xl rounded-tr-sm bg-navy px-4 py-2.5 text-sm text-white" : "flex-1"}`}>
                  {entry.role === "user" ? (
                    entry.text
                  ) : entry.result ? (
                    <div className="space-y-3">
                      <p className="text-sm leading-relaxed text-slate-700">{entry.result.summary}</p>
                      {entry.result.chart.type !== "table" && (
                        <div className="rounded-xl border border-slate-200 bg-white p-3">
                          <p className="mb-1 text-xs font-bold text-slate-700">{entry.result.chart.title}</p>
                          <ResultChart result={entry.result} />
                        </div>
                      )}
                      <div className="overflow-hidden rounded-xl border border-slate-200">
                        <button onClick={() => setShowSql((value) => !value)} className="flex w-full items-center justify-between bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-600">
                          <span className="flex items-center gap-1.5"><ShieldCheck size={13} className="text-emerald-600" /> SQL validated · LIMIT 500 · read-only</span>
                          <ChevronDown size={14} className={showSql ? "rotate-180 transition" : "transition"} />
                        </button>
                        {showSql && <div className="p-2"><SqlBlock sql={entry.result.sql} /></div>}
                      </div>
                      <DataTable columns={entry.result.columns} rows={entry.result.rows} />
                      <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-500">
                        <p><span className="font-semibold text-slate-700">Why this query:</span> {entry.result.explanation}</p>
                        {entry.result.assumptions.length > 0 && <p className="mt-1"><span className="font-semibold text-slate-700">Assumptions:</span> {entry.result.assumptions.join("; ")}</p>}
                        <p className="mt-1 text-[10px] text-slate-400">
                          {entry.result.row_count} rows · {entry.result.tables.join(", ")} · {entry.result.input_tokens + entry.result.output_tokens} tokens · {entry.result.latency_ms} ms
                        </p>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      <p className="text-sm leading-relaxed text-slate-700">{entry.text}</p>
                      {entry.citations && (
                        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                          <p className="mb-1 text-[10px] font-bold uppercase tracking-wide text-slate-500">Sources</p>
                          {entry.citations.map((citation) => (
                            <p key={citation.index} className="truncate text-xs text-slate-600">[{citation.index}] {citation.source}</p>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
                {entry.role === "user" && (
                  <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-slate-200 text-slate-600"><User size={15} /></div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 size={14} className="animate-spin text-emerald-600" /> Generating, validating, and running the query...
              </div>
            )}
            {error && <div className="rounded-xl bg-rose-50 p-3 text-xs text-rose-700">{error}</div>}
          </div>

          <div className="border-t border-slate-200 p-3 sm:p-4">
            <div className="flex items-end gap-2 rounded-2xl border border-slate-200 bg-white p-2 focus-within:border-emerald-400 focus-within:ring-2 focus-within:ring-emerald-500/10">
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    submit();
                  }
                }}
                rows={1}
                placeholder={tab === "warehouse" ? "Ask about revenue, orders, returns, customers..." : "Ask about policies, definitions, or runbooks..."}
                className="max-h-32 min-h-[40px] flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none placeholder:text-slate-400"
              />
              <button onClick={() => submit()} disabled={loading || question.trim().length < 5} className="btn-primary h-10 w-10 !px-0" aria-label="Send">
                <Send size={15} />
              </button>
            </div>
            <p className="mt-2 text-center text-[10px] text-slate-400">AI can make mistakes. Review the SQL, assumptions, and source data before acting.</p>
          </div>
        </div>

        <div className="space-y-4">
          <div className="card p-5">
            <h2 className="text-sm font-bold">Safety pipeline</h2>
            <ol className="mt-4 space-y-3">
              {[
                "Question and schema context",
                "Bedrock generates SQL",
                "sqlglot parses one SELECT",
                "Table and column allowlist",
                "PII and function deny-list",
                "Row limit wrapped (max 500)",
                "Read-only Redshift execution",
                "Audit record in DynamoDB",
              ].map((step, index) => (
                <li key={step} className="flex gap-3 text-xs">
                  <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-slate-100 text-[10px] font-bold text-slate-500">{index + 1}</span>
                  <span className="text-slate-600">{step}</span>
                </li>
              ))}
            </ol>
          </div>
          <div className="card bg-emerald-50/60 p-5">
            <div className="flex items-center gap-2 text-emerald-700">
              <ShieldCheck size={16} />
              <h2 className="text-sm font-bold">Guardrails</h2>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-emerald-800">
              The model never receives PII columns and never holds database credentials. Prompt-injection text in retrieved documents is treated as untrusted data.
            </p>
          </div>
        </div>
      </div>
    </>
  );
}
