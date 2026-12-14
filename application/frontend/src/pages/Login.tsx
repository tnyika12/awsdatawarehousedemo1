import { ArrowRight, Boxes, ShieldCheck, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { authConfigured, handleCallback, login } from "../lib/auth";

export default function Login() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState("");
  const code = params.get("code");
  const state = params.get("state");

  useEffect(() => {
    if (code && state) {
      handleCallback(code, state)
        .then(() => navigate("/", { replace: true }))
        .catch((err: Error) => setError(err.message));
    }
  }, [code, state, navigate]);

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col justify-between bg-ink p-8 text-white sm:p-12">
        <div className="flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-mint/15 text-mint"><Boxes size={22} /></div>
          <div>
            <p className="text-sm font-bold tracking-wide">NEXUS</p>
            <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500">AI Data Warehouse</p>
          </div>
        </div>
        <div className="max-w-md">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-mint">Enterprise analytics</p>
          <h1 className="mt-3 text-4xl font-bold leading-tight">Ask your warehouse a question. Get governed answers.</h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-400">
            A medallion lakehouse on AWS, a curated Redshift star schema, and a Bedrock assistant that validates every query before it runs.
          </p>
          <div className="mt-8 space-y-3">
            {[
              { icon: ShieldCheck, text: "Cognito sign-in with group-based access" },
              { icon: Sparkles, text: "NL2SQL with schema allowlists and read-only execution" },
            ].map(({ icon: Icon, text }) => (
              <div key={text} className="flex items-center gap-3 text-sm text-slate-300"><Icon size={16} className="text-mint" />{text}</div>
            ))}
          </div>
        </div>
        <p className="text-[10px] text-slate-600">Portfolio project · synthetic data only · no production credentials</p>
      </div>

      <div className="flex items-center justify-center bg-cloud p-6">
        <div className="w-full max-w-sm">
          <h2 className="text-2xl font-bold">Welcome back</h2>
          <p className="mt-1 text-sm text-slate-500">Sign in to the analytics workspace.</p>
          {error && <div className="mt-4 rounded-xl bg-rose-50 p-3 text-xs text-rose-700">{error}</div>}
          <button
            onClick={() => (authConfigured ? login() : navigate("/"))}
            className="btn-primary mt-6 w-full"
          >
            {authConfigured ? "Continue with Cognito" : "Enter demo workspace"} <ArrowRight size={15} />
          </button>
          {!authConfigured && (
            <p className="mt-3 text-center text-[11px] text-slate-400">
              Cognito environment variables are not set, so the app runs in demo mode. Configure VITE_COGNITO_* and VITE_API_URL for the deployed stack.
            </p>
          )}
          <p className="mt-8 text-center text-[11px] text-slate-400">By continuing you agree to the internal acceptable-use policy.</p>
        </div>
      </div>
    </div>
  );
}
