import { ArrowUpRight, Database, DollarSign, ShieldCheck, ShoppingCart, Sparkles, Workflow } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader, StatCard, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import type { PipelineExecution } from "../lib/types";

const revenueTrend = [
  { month: "Jun", revenue: 318, orders: 2840 },
  { month: "Jul", revenue: 342, orders: 3012 },
  { month: "Aug", revenue: 361, orders: 3188 },
  { month: "Sep", revenue: 398, orders: 3420 },
  { month: "Oct", revenue: 421, orders: 3610 },
  { month: "Nov", revenue: 468, orders: 3924 },
];

export default function Dashboard() {
  const [executions, setExecutions] = useState<PipelineExecution[]>([]);
  useEffect(() => {
    api.listExecutions().then(setExecutions).catch(() => setExecutions([]));
  }, []);
  const succeeded = executions.filter((item) => item.status === "SUCCEEDED").length;
  const successRate = executions.length ? Math.round((succeeded / executions.length) * 100) : 100;

  return (
    <>
      <PageHeader
        title="Platform overview"
        subtitle="A live view of retail revenue, data quality, and the medallion pipeline. Demo values are shown until the API is connected."
        actions={
          <Link to="/assistant" className="btn-primary">
            <Sparkles size={15} /> Ask the assistant
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Net revenue" value="$468.2K" detail="vs. prior month" trend="+11.2%" icon={<DollarSign size={17} />} />
        <StatCard label="Orders" value="3,924" detail="completed + shipped" trend="+8.7%" icon={<ShoppingCart size={17} />} />
        <StatCard label="DQ pass rate" value="99.4%" detail="7 rule sets" trend="+0.3 pts" icon={<ShieldCheck size={17} />} />
        <StatCard label="Pipeline success" value={`${successRate}%`} detail="last 30 days" icon={<Workflow size={17} />} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="card p-5 xl:col-span-2">
          <div className="flex items-start justify-between">
            <div>
              <h2 className="text-sm font-bold text-ink">Revenue and order volume</h2>
              <p className="mt-0.5 text-xs text-slate-500">Monthly Gold-layer aggregates, last six months</p>
            </div>
            <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-emerald-700">Gold layer</span>
          </div>
          <div className="mt-5 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={revenueTrend} margin={{ top: 5, right: 8, left: -10, bottom: 0 }}>
                <defs>
                  <linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#10b981" stopOpacity={0.28} />
                    <stop offset="100%" stopColor="#10b981" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} width={50} />
                <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 12 }} formatter={(value: number) => [`$${value}K`, "Revenue"]} />
                <Area type="monotone" dataKey="revenue" stroke="#10b981" strokeWidth={2.5} fill="url(#revenueFill)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card flex flex-col bg-ink p-5 text-white">
          <div className="flex items-center gap-2">
            <Sparkles size={16} className="text-mint" />
            <h2 className="text-sm font-bold">AI insight of the day</h2>
          </div>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            Electronics revenue grew <span className="font-semibold text-white">18.4%</span> month over month, driven by a higher average order value rather than more orders. Home &amp; Kitchen volume is flat, but its return rate ticked up to <span className="font-semibold text-white">6.1%</span>.
          </p>
          <div className="mt-4 rounded-xl bg-white/5 p-3 text-xs text-slate-400">
            Generated from Gold tables and a 30-day comparison. Review the SQL and assumptions before acting on it.
          </div>
          <Link to="/assistant" className="mt-auto inline-flex items-center gap-1 pt-5 text-xs font-semibold text-mint hover:text-emerald-300">
            Explore in the assistant <ArrowUpRight size={13} />
          </Link>
        </div>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="card p-5 xl:col-span-2">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold">Recent pipeline runs</h2>
              <p className="mt-0.5 text-xs text-slate-500">Step Functions medallion workflow</p>
            </div>
            <Link to="/pipelines" className="text-xs font-semibold text-slate-500 hover:text-ink">View all</Link>
          </div>
          <div className="mt-4 divide-y divide-slate-100">
            {executions.slice(0, 4).map((execution) => (
              <div key={execution.execution_arn} className="flex items-center gap-3 py-3">
                <div className="grid h-8 w-8 place-items-center rounded-lg bg-slate-50 text-slate-500">
                  <Workflow size={14} />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-semibold text-slate-700">{execution.name}</p>
                  <p className="text-[10px] text-slate-400">{execution.started_at ? new Date(execution.started_at).toLocaleString() : "scheduled"}</p>
                </div>
                <StatusBadge status={execution.status} />
              </div>
            ))}
            {!executions.length && <p className="py-6 text-center text-sm text-slate-400">No pipeline runs yet.</p>}
          </div>
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-bold">Warehouse coverage</h2>
          <p className="mt-0.5 text-xs text-slate-500">Curated semantic layer</p>
          <div className="mt-5 space-y-4">
            {[
              { label: "Fact tables", value: "2", width: "w-1/3" },
              { label: "Dimensions", value: "4", width: "w-2/3" },
              { label: "Approved metrics", value: "8", width: "w-4/5" },
              { label: "DQ rule sets", value: "7", width: "w-11/12" },
            ].map((item) => (
              <div key={item.label}>
                <div className="mb-1 flex justify-between text-xs">
                  <span className="text-slate-500">{item.label}</span>
                  <span className="font-semibold text-slate-700">{item.value}</span>
                </div>
                <div className="h-1.5 rounded-full bg-slate-100">
                  <div className={`h-1.5 rounded-full bg-mint ${item.width}`} />
                </div>
              </div>
            ))}
          </div>
          <div className="mt-6 flex items-center gap-2 rounded-xl bg-slate-50 p-3 text-[11px] text-slate-500">
            <Database size={14} /> Bronze, Silver, and Gold are isolated by prefix, KMS key, and Lake Formation grants.
          </div>
        </div>
      </div>
    </>
  );
}
