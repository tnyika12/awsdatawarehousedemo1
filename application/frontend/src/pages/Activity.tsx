import { Activity as ActivityIcon, Clock, ShieldCheck, User } from "lucide-react";
import { useEffect, useState } from "react";
import { PageHeader, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import type { ActivityItem } from "../lib/types";

export default function Activity() {
  const [items, setItems] = useState<ActivityItem[]>([]);
  const [filter, setFilter] = useState("all");

  useEffect(() => {
    api.activity().then(setItems).catch(() => setItems([]));
  }, []);

  const filtered = items.filter((item) => filter === "all" || item.status === filter);

  return (
    <>
      <PageHeader
        title="Platform activity"
        subtitle="Every AI request is audited with its decision outcome, row count, latency, and token usage. Questions are stored as SHA-256 digests, not raw text."
        actions={
          <select className="input w-40" value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="all">All outcomes</option>
            <option value="succeeded">Succeeded</option>
            <option value="failed">Failed</option>
          </select>
        }
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="card p-5">
          <div className="flex items-center gap-2 text-slate-500"><ActivityIcon size={15} /><span className="text-xs font-semibold uppercase tracking-wide">Requests today</span></div>
          <p className="mt-2 text-2xl font-bold">{items.length}</p>
        </div>
        <div className="card p-5">
          <div className="flex items-center gap-2 text-slate-500"><ShieldCheck size={15} /><span className="text-xs font-semibold uppercase tracking-wide">Success rate</span></div>
          <p className="mt-2 text-2xl font-bold">{items.length ? `${Math.round((items.filter((item) => item.status === "succeeded").length / items.length) * 100)}%` : "—"}</p>
        </div>
        <div className="card p-5">
          <div className="flex items-center gap-2 text-slate-500"><Clock size={15} /><span className="text-xs font-semibold uppercase tracking-wide">Median latency</span></div>
          <p className="mt-2 text-2xl font-bold">{items.length ? `${Math.round(items.reduce((sum, item) => sum + item.latency_ms, 0) / items.length)} ms` : "—"}</p>
        </div>
      </div>

      <div className="card mt-4 overflow-hidden">
        <table className="min-w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-3 font-semibold">Request</th>
              <th className="px-4 py-3 font-semibold">User</th>
              <th className="px-4 py-3 font-semibold">Outcome</th>
              <th className="px-4 py-3 font-semibold">Rows</th>
              <th className="px-4 py-3 font-semibold">Latency</th>
              <th className="px-4 py-3 font-semibold">Time</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.map((item) => (
              <tr key={item.request_id} className="hover:bg-slate-50/60">
                <td className="px-4 py-3 font-mono text-[11px] text-slate-600">{item.request_id}</td>
                <td className="px-4 py-3"><span className="flex items-center gap-1.5 text-slate-600"><User size={12} />{item.user_id}</span></td>
                <td className="px-4 py-3"><StatusBadge status={item.status} /></td>
                <td className="px-4 py-3 text-slate-600">{item.row_count}</td>
                <td className="px-4 py-3 text-slate-600">{item.latency_ms} ms</td>
                <td className="px-4 py-3 text-slate-500">{new Date(item.created_at).toLocaleString()}</td>
              </tr>
            ))}
            {!filtered.length && <tr><td colSpan={6} className="px-4 py-10 text-center text-slate-400">No activity for this filter.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}
