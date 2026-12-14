import {
  Activity,
  BarChart3,
  Boxes,
  BrainCircuit,
  Database,
  LayoutDashboard,
  LogOut,
  Menu,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../lib/api";
import { authConfigured, decodeIdToken, logout } from "../lib/auth";

const nav = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/assistant", label: "AI Assistant", icon: Sparkles },
  { to: "/datasets", label: "Data Catalog", icon: Database },
  { to: "/pipelines", label: "Pipelines", icon: Workflow },
  { to: "/predictive", label: "Predictive", icon: BrainCircuit },
  { to: "/activity", label: "Activity", icon: Activity },
];

export default function Layout() {
  const [open, setOpen] = useState(false);
  const identity = decodeIdToken();

  return (
    <div className="min-h-screen bg-cloud">
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 transform bg-ink text-slate-300 transition-transform duration-200 lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center gap-3 border-b border-white/10 px-6">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-mint/15 text-mint">
            <Boxes size={20} />
          </div>
          <div>
            <p className="text-sm font-bold tracking-wide text-white">NEXUS</p>
            <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500">AI Data Warehouse</p>
          </div>
          <button className="ml-auto text-slate-400 lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu">
            <X size={18} />
          </button>
        </div>

        <nav className="mt-6 space-y-1 px-3">
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  isActive ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`
              }
            >
              <Icon size={17} />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="absolute bottom-0 left-0 right-0 border-t border-white/10 p-4">
          <div className="mb-3 flex items-center gap-2 rounded-xl bg-white/5 p-3">
            <div className="grid h-8 w-8 place-items-center rounded-full bg-mint/20 text-xs font-bold text-mint">
              {(identity?.name ?? "TN").slice(0, 2).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-white">{identity?.name ?? "Tobias Nyika"}</p>
              <p className="truncate text-[10px] text-slate-500">{identity?.email ?? "portfolio demo session"}</p>
            </div>
          </div>
          <button onClick={logout} className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-xs text-slate-500 hover:text-slate-300">
            <LogOut size={14} /> Sign out
          </button>
        </div>
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-4 border-b border-slate-200/80 bg-white/80 px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <button className="text-slate-600 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu size={22} />
          </button>
          <div className="hidden items-center gap-2 text-xs text-slate-500 sm:flex">
            <BarChart3 size={14} />
            <span>Retail analytics workspace</span>
          </div>
          <div className="ml-auto flex items-center gap-2">
            {api.isDemo && (
              <span className="rounded-full bg-amber-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-amber-700 ring-1 ring-amber-200">
                Demo data
              </span>
            )}
            <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-emerald-700 ring-1 ring-emerald-200">
              dev
            </span>
            {!authConfigured && (
              <span className="hidden rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-semibold text-slate-500 sm:inline">
                local auth bypass
              </span>
            )}
          </div>
        </header>
        <main className="mx-auto max-w-[1500px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
