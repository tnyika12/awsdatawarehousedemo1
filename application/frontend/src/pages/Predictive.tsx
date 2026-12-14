import { BrainCircuit, LineChart as LineChartIcon, RefreshCw, ShieldAlert, Target } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { PageHeader, StatCard } from "../components/ui";

const forecast = [
  { month: "Jul", actual: 342, forecast: null },
  { month: "Aug", actual: 361, forecast: null },
  { month: "Sep", actual: 398, forecast: null },
  { month: "Oct", actual: 421, forecast: null },
  { month: "Nov", actual: 468, forecast: 468 },
  { month: "Dec", actual: null, forecast: 492 },
  { month: "Jan", actual: null, forecast: 447 },
  { month: "Feb", actual: null, forecast: 459 },
];

const segments = [
  { name: "Loyal high-value", x: 82, y: 940, z: 420, fill: "#10b981" },
  { name: "Loyal value", x: 64, y: 610, z: 680, fill: "#101b31" },
  { name: "Promising", x: 38, y: 420, z: 520, fill: "#6366f1" },
  { name: "At risk", x: 24, y: 210, z: 310, fill: "#f59e0b" },
  { name: "Dormant", x: 12, y: 120, z: 240, fill: "#94a3b8" },
];

const models = [
  { name: "Revenue forecast", detail: "XGBoost regressor · weekly retrain", metric: "MAPE 6.8%", icon: LineChartIcon, status: "Production" },
  { name: "Anomaly detection", detail: "Isolation Forest · daily scoring", metric: "Precision 0.91", icon: ShieldAlert, status: "Production" },
  { name: "Customer segmentation", detail: "KMeans · 5 segments", metric: "Silhouette 0.62", icon: Target, status: "Production" },
];

export default function Predictive() {
  return (
    <>
      <PageHeader
        title="Predictive analytics"
        subtitle="SageMaker models trained on curated Gold features, evaluated offline, and served through batch or on-demand inference."
        actions={<button className="btn-secondary"><RefreshCw size={14} /> Refresh models</button>}
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Forecast next month" value="$447K" detail="80% interval $412K–$481K" trend="±6.8% MAPE" icon={<BrainCircuit size={17} />} />
        <StatCard label="Anomalies (7d)" value="3" detail="2 high, 1 medium" icon={<ShieldAlert size={17} />} />
        <StatCard label="Segments" value="5" detail="2.1M customer profiles" icon={<Target size={17} />} />
        <StatCard label="Model drift" value="Low" detail="last evaluation 2h ago" icon={<LineChartIcon size={17} />} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="card p-5 xl:col-span-2">
          <div className="flex items-start justify-between">
            <div>
              <h2 className="text-sm font-bold">Revenue forecast</h2>
              <p className="mt-0.5 text-xs text-slate-500">Actuals through November, forecast with an 80% confidence band</p>
            </div>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-semibold text-slate-500">SageMaker endpoint</span>
          </div>
          <div className="mt-5 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecast} margin={{ top: 5, right: 8, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} width={50} />
                <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="actual" name="Actual ($K)" stroke="#101b31" strokeWidth={2.5} dot={{ r: 3 }} connectNulls={false} />
                <Line type="monotone" dataKey="forecast" name="Forecast ($K)" stroke="#10b981" strokeWidth={2.5} strokeDasharray="5 4" dot={{ r: 3 }} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-bold">Customer segments</h2>
          <p className="mt-0.5 text-xs text-slate-500">Recency vs. monetary value, bubble size = frequency</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 5, right: 8, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" dataKey="x" name="Recency score" tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis type="number" dataKey="y" name="Monetary" tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} width={45} />
                <ZAxis type="number" dataKey="z" range={[60, 300]} />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 12 }} />
                <Scatter data={segments} fill="#10b981" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-3">
        {models.map(({ name, detail, metric, icon: Icon, status }) => (
          <div key={name} className="card p-5">
            <div className="flex items-start justify-between">
              <div className="rounded-xl bg-slate-50 p-2 text-slate-600"><Icon size={18} /></div>
              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-emerald-700">{status}</span>
            </div>
            <h3 className="mt-3 text-sm font-bold">{name}</h3>
            <p className="mt-0.5 text-xs text-slate-500">{detail}</p>
            <div className="mt-4 flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-xs">
              <span className="text-slate-500">Evaluation</span>
              <span className="font-bold text-slate-700">{metric}</span>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
