import { Database, Eye, Search, Upload } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import UploadDialog from "../components/UploadDialog";
import { DataTable, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import type { PreviewResponse, TableSummary } from "../lib/types";

export default function Datasets() {
  const [tables, setTables] = useState<TableSummary[]>([]);
  const [query, setQuery] = useState("");
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.listTables().then(setTables).catch((err: Error) => setError(err.message)).finally(() => setLoading(false));
  }, []);

  const filtered = useMemo(
    () => tables.filter((table) => `${table.schema_name}.${table.table_name}`.toLowerCase().includes(query.toLowerCase())),
    [tables, query],
  );

  const openPreview = async (table: TableSummary) => {
    setError("");
    try {
      setPreview(await api.previewTable(table.schema_name, table.table_name));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed.");
    }
  };

  return (
    <>
      <PageHeader
        title="Data catalog"
        subtitle="Browse the curated Gold star schema and preview rows through the read-only warehouse role."
        actions={
          <button className="btn-primary" onClick={() => setUploadOpen(true)}>
            <Upload size={15} /> Upload dataset
          </button>
        }
      />

      <div className="grid gap-4 xl:grid-cols-5">
        <div className="card p-4 xl:col-span-2">
          <div className="relative">
            <Search size={15} className="pointer-events-none absolute left-3 top-3 text-slate-400" />
            <input className="input pl-9" placeholder="Search tables..." value={query} onChange={(event) => setQuery(event.target.value)} />
          </div>
          <div className="mt-3 max-h-[560px] space-y-1 overflow-auto">
            {loading && <p className="p-4 text-sm text-slate-400">Loading catalog...</p>}
            {filtered.map((table) => (
              <button
                key={`${table.schema_name}.${table.table_name}`}
                onClick={() => openPreview(table)}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition ${
                  preview?.table_name === table.table_name ? "bg-ink text-white" : "hover:bg-slate-50"
                }`}
              >
                <Database size={15} className={preview?.table_name === table.table_name ? "text-mint" : "text-slate-400"} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-semibold">{table.table_name}</p>
                  <p className={`text-[10px] ${preview?.table_name === table.table_name ? "text-slate-400" : "text-slate-400"}`}>
                    {table.schema_name} · {table.table_type.toLowerCase()}
                  </p>
                </div>
                <Eye size={13} className={preview?.table_name === table.table_name ? "text-slate-300" : "text-slate-300"} />
              </button>
            ))}
            {!loading && !filtered.length && <p className="p-4 text-sm text-slate-400">No tables match that search.</p>}
          </div>
        </div>

        <div className="card p-5 xl:col-span-3">
          {preview ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold">{preview.schema_name}.{preview.table_name}</h2>
                  <p className="mt-0.5 text-xs text-slate-500">{preview.row_count} preview rows · read-only connection</p>
                </div>
                <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  LIMIT 25
                </span>
              </div>
              <div className="mt-4">
                <DataTable columns={preview.columns} rows={preview.rows} maxHeight="460px" />
              </div>
            </>
          ) : (
            <div className="grid h-full min-h-[320px] place-items-center text-center">
              <div>
                <Database size={28} className="mx-auto text-slate-300" />
                <p className="mt-3 text-sm font-semibold text-slate-600">Select a table to preview</p>
                <p className="mt-1 max-w-xs text-xs text-slate-400">The API validates identifiers and uses a read-only Redshift user. PII columns are not exposed to the AI assistant.</p>
              </div>
            </div>
          )}
          {error && <p className="mt-3 rounded-lg bg-rose-50 p-3 text-xs text-rose-700">{error}</p>}
        </div>
      </div>

      {uploadOpen && <UploadDialog onClose={() => setUploadOpen(false)} />}
    </>
  );
}
