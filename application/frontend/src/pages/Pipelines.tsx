import { CheckCircle2, Clock, Play, RefreshCw, Workflow } from "lucide-react";
import { useEffect, useState } from "react";
import { PageHeader, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import type { PipelineExecution } from "../lib/types";

const stages = [
  { name: "Ingestion", detail: "S3 → SQS → Lambda", color: "bg-emerald-500" },
  { name: "Bronze → Silver", detail: "Glue + Iceberg", color: "bg-emerald-500" },
  { name: "Data quality", detail: "7 declarative rule sets", color: "bg-emerald-500" },
  { name: "Silver → Gold", detail: "SCD2 star schema", color: "bg-emerald-500" },
  { name: "Warehouse", detail: "Redshift COPY / Spectrum", color: "bg-amber-400" },
];

export default function Pipelines() {
  const [executions, setExecutions] = useState<PipelineExecution[]>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState("");

  const load = () => {
    setLoading(true);
    api.listExecutions().then(setExecutions).catch(() => setExecutions([])).finally(() => setLoading(false));
  };

  useEffect(load, []);

  const run = async () => {
    const batch = `manual-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}`;
    setNotice("");
    try {
      const result = await api.startPipeline(batch, ["orders", "order_items", "customers"]);
      setNotice(`Started ${result.execution_arn.split(":").pop()}. Refresh to follow progress.`);
      load();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not start the pipeline.");
    }
  };

  return (
    <>
      <PageHeader
        title="Pipeline operations"
        subtitle="The medallion workflow runs Bronze → Silver → DQ gate → Gold → Iceberg maintenance, with retries and a DLQ at every hop."
        actions={
          <>
            <button className="btn-secondary" onClick={load} disabled={loading}>
              <RefreshCw size={14} className={loading ? "animate-spin" : ""} /> Refresh
            </button>
            <button className="btn-primary" onClick={run}>
              <Play size={14} /> Run pipeline
            </button>
          </>
        }
      />

      {notice && <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">{notice}</div>}

      <div className="card p-5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold">Medallion workflow</h2>
            <p className="mt-0.5 text-xs text-slate-500">Step Functions Standard workflow · retries with exponential backoff</p>
          </div>
          <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-emerald-700">Healthy</span>
        </div>
        <div className="mt-6 grid gap-3 md:grid-cols-5">
          {stages.map((stage, index) => (
            <div key={stage.name} className="relative rounded-xl border border-slate-200 bg-slate-50/60 p-3">
              <div className="flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${stage.color}`} />
                <span className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Stage {index + 1}</span>
              </div>
              <p className="mt-2 text-xs font-bold text-slate-700">{stage.name}</p>
              <p className="mt-0.5 text-[10px] text-slate-500">{stage.detail}</p>
            </div>
          ))}
        </div>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="card p-5 xl:col-span-2">
          <h2 className="text-sm font-bold">Recent executions</h2>
          <div className="mt-3 overflow-auto">
            <table className="min-w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-[10px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="py-2 pr-3 font-semibold">Execution</th>
                  <th className="py-2 pr-3 font-semibold">Started</th>
                  <th className="py-2 pr-3 font-semibold">Status</th>
                  <th className="py-2 font-semibold">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {executions.map((execution) => (
                  <tr key={execution.execution_arn}>
                    <td className="py-3 pr-3">
                      <div className="flex items-center gap-2">
                        <Workflow size={14} className="text-slate-400" />
                        <span className="font-semibold text-slate-700">{execution.name}</span>
                      </div>
                    </td>
                    <td className="py-3 pr-3 text-slate-500">{execution.started_at ? new Date(execution.started_at).toLocaleString() : "—"}</td>
                    <td className="py-3 pr-3"><StatusBadge status={execution.status} /></td>
                    <td className="py-3 text-slate-500">{execution.stopped_at && execution.started_at ? `${Math.max(1, Math.round((+new Date(execution.stopped_at) - +new Date(execution.started_at)) / 1000))}s` : "—"}</td>
                  </tr>
                ))}
                {!executions.length && (
                  <tr><td colSpan={4} className="py-8 text-center text-slate-400">No executions found.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-bold">Reliability controls</h2>
          <div className="mt-4 space-y-3">
            {[
              { title: "Idempotency ledger", detail: "DynamoDB conditional writes reject duplicate batches.", icon: CheckCircle2 },
              { title: "Retries and DLQs", detail: "SQS redrive after 5 receives; Glue retries once.", icon: RefreshCw },
              { title: "Execution history", detail: "Standard workflows retain 90 days of events.", icon: Clock },
            ].map(({ title, detail, icon: Icon }) => (
              <div key={title} className="flex gap-3 rounded-xl border border-slate-100 p-3">
                <Icon size={15} className="mt-0.5 shrink-0 text-emerald-600" />
                <div>
                  <p className="text-xs font-semibold text-slate-700">{title}</p>
                  <p className="mt-0.5 text-[11px] leading-relaxed text-slate-500">{detail}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
