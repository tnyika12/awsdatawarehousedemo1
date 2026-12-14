import { CheckCircle2, Copy, XCircle } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";
import type { QueryResponse } from "../lib/types";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-[28px]">{title}</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-500">{subtitle}</p>
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({
  label,
  value,
  detail,
  trend,
  icon,
}: {
  label: string;
  value: string;
  detail: string;
  trend?: string;
  icon: ReactNode;
}) {
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        <div className="rounded-lg bg-slate-50 p-2 text-slate-500">{icon}</div>
      </div>
      <p className="mt-3 text-2xl font-bold tracking-tight text-ink">{value}</p>
      <div className="mt-1 flex items-center gap-2 text-xs">
        {trend && <span className="font-semibold text-emerald-600">{trend}</span>}
        <span className="text-slate-400">{detail}</span>
      </div>
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toUpperCase();
  const style =
    normalized === "SUCCEEDED" || normalized === "SUCCESS" || normalized === "RUNNING"
      ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
      : normalized === "FAILED" || normalized === "TIMED_OUT" || normalized === "ABORTED"
        ? "bg-rose-50 text-rose-700 ring-rose-200"
        : "bg-amber-50 text-amber-700 ring-amber-200";
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ring-1 ${style}`}>
      {normalized === "FAILED" ? <XCircle size={11} /> : <CheckCircle2 size={11} />}
      {normalized.replace("_", " ")}
    </span>
  );
}

export function DataTable({
  columns,
  rows,
  empty = "No rows returned.",
  maxHeight = "360px",
}: {
  columns: string[];
  rows: (string | number | boolean | null)[][];
  empty?: string;
  maxHeight?: string;
}) {
  if (!rows.length) return <p className="px-4 py-8 text-center text-sm text-slate-400">{empty}</p>;
  return (
    <div className="overflow-auto rounded-xl border border-slate-200" style={{ maxHeight }}>
      <table className="min-w-full text-left text-xs">
        <thead className="sticky top-0 bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
          <tr>
            {columns.map((column) => (
              <th key={column} className="whitespace-nowrap px-3 py-2.5 font-semibold">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white">
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex} className="hover:bg-slate-50/60">
              {row.map((cell, cellIndex) => (
                <td key={cellIndex} className="whitespace-nowrap px-3 py-2 text-slate-600">
                  {cell === null ? <span className="text-slate-300">null</span> : String(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SqlBlock({ sql }: { sql: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <div className="overflow-hidden rounded-xl border border-slate-800 bg-ink">
      <div className="flex items-center justify-between border-b border-white/10 px-3 py-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Validated Redshift SQL</span>
        <button onClick={copy} className="flex items-center gap-1 text-[11px] text-slate-400 hover:text-white">
          {copied ? <CheckCircle2 size={12} className="text-mint" /> : <Copy size={12} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="max-h-64 overflow-auto p-3 text-[11px] leading-relaxed text-emerald-200">
        <code>{sql}</code>
      </pre>
    </div>
  );
}

export function ResultChart({ result }: { result: QueryResponse }) {
  const { chart, columns, rows } = result;
  if (chart.type === "table" || chart.type === "metric") return null;
  const x = chart.x_field ?? columns[0];
  const y = chart.y_field ?? columns[1];
  const xIndex = columns.indexOf(x);
  const yIndex = columns.indexOf(y);
  if (xIndex < 0 || yIndex < 0) return null;
  const data = rows.map((row) => ({ name: String(row[xIndex] ?? ""), value: Number(row[yIndex] ?? 0) }));
  const common = (
    <>
      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
      <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} />
      <YAxis tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} width={56} />
      <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 12 }} />
    </>
  );
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        {chart.type === "line" ? (
          <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            {common}
            <Line type="monotone" dataKey="value" stroke="#10b981" strokeWidth={2.5} dot={false} />
          </LineChart>
        ) : (
          <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            {common}
            <Bar dataKey="value" fill="#101b31" radius={[6, 6, 0, 0]} />
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}
