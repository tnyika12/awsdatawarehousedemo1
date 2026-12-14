import { CheckCircle2, FileUp, Loader2, X } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "../lib/api";

const ENTITIES = ["orders", "order_items", "customers", "products", "payments", "returns", "web_events", "stores"];

export default function UploadDialog({ onClose }: { onClose: () => void }) {
  const [entity, setEntity] = useState("orders");
  const [file, setFile] = useState<File | null>(null);
  const [state, setState] = useState<"idle" | "uploading" | "done" | "error">("idle");
  const [message, setMessage] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const submit = async () => {
    if (!file) return;
    setState("uploading");
    setMessage("");
    try {
      const contentType = file.name.endsWith(".ndjson") ? "application/x-ndjson" : "text/csv";
      const presigned = await api.presignUpload(entity, file.name, contentType);
      if (!api.isDemo) {
        const form = new FormData();
        Object.entries(presigned.fields).forEach(([key, value]) => form.append(key, value));
        form.append("file", file);
        const response = await fetch(presigned.upload_url, { method: "POST", body: form });
        if (!response.ok) throw new Error("Upload to S3 failed.");
      }
      setState("done");
      setMessage(`Queued ${file.name} for ${entity}. The ingestion Lambda will validate and promote it.`);
    } catch (error) {
      setState("error");
      setMessage(error instanceof Error ? error.message : "Upload failed.");
    }
  };

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/50 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl">
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-lg font-bold">Upload a dataset</h2>
            <p className="mt-1 text-sm text-slate-500">CSV or NDJSON, up to 50 MB. Files land in the Bronze uploads prefix.</p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100" aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <div className="mt-5 space-y-4">
          <div>
            <label className="label">Entity contract</label>
            <select className="input" value={entity} onChange={(event) => setEntity(event.target.value)}>
              {ENTITIES.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </div>
          <button
            onClick={() => inputRef.current?.click()}
            className="flex w-full flex-col items-center gap-2 rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/60 px-4 py-8 text-center transition hover:border-emerald-300 hover:bg-emerald-50/30"
          >
            <FileUp size={26} className="text-slate-400" />
            <span className="text-sm font-semibold text-slate-700">{file ? file.name : "Choose a CSV or NDJSON file"}</span>
            <span className="text-xs text-slate-400">{file ? `${(file.size / 1024).toFixed(1)} KB` : "The presigned URL expires in 15 minutes"}</span>
          </button>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.ndjson,application/json"
            className="hidden"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
        </div>

        {message && (
          <div className={`mt-4 flex items-start gap-2 rounded-xl p-3 text-xs ${state === "error" ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-700"}`}>
            {state === "done" && <CheckCircle2 size={14} className="mt-0.5 shrink-0" />}
            <span>{message}</span>
          </div>
        )}

        <div className="mt-6 flex justify-end gap-2">
          <button className="btn-secondary" onClick={onClose}>Cancel</button>
          <button className="btn-primary" disabled={!file || state === "uploading" || state === "done"} onClick={submit}>
            {state === "uploading" && <Loader2 size={14} className="animate-spin" />}
            {state === "uploading" ? "Uploading" : state === "done" ? "Uploaded" : "Upload and ingest"}
          </button>
        </div>
      </div>
    </div>
  );
}
