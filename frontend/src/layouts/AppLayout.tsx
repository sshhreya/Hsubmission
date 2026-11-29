import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { motion } from "framer-motion";
import { Bell, LayoutDashboard, Menu, MessageSquareText, Package, PanelLeftClose, PanelLeftOpen, Plug, Search, Settings, Sparkles, Users, Workflow } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { Backdrop, Shape } from "../components/Shapes";
import { api } from "../lib/api";
import type { Comm, Page } from "../lib/types";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, desc: "How your customers and orders are performing." },
  { to: "/customers", label: "Customers", icon: Users, desc: "Everyone who buys from your store, with their history." },
  { to: "/orders", label: "Orders", icon: Package, desc: "Orders synchronised from WooCommerce." },
  { to: "/workflows", label: "Workflows", icon: Workflow, desc: "Automate follow-ups with a trigger, conditions and actions." },
  { to: "/communications", label: "Communications", icon: MessageSquareText, desc: "Review and approve drafts. Nothing is sent automatically." },
  { to: "/assistant", label: "AI Assistant", icon: Sparkles, desc: "Ask the AI to analyse customers and prepare drafts." },
  { to: "/integrations", label: "Integrations", icon: Plug, desc: "Connect and monitor your WooCommerce store." },
  { to: "/settings", label: "Settings", icon: Settings, desc: "Environment and security status." },
];

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const loc = useLocation(); const nav = useNavigate(); const [q, setQ] = useState("");
  const cur = NAV.find((n) => (n.to === "/" ? loc.pathname === "/" : loc.pathname.startsWith(n.to))) ?? NAV[0];
  const pending = useQuery({ queryKey: ["pending-count"], queryFn: () => api.get<Page<Comm>>("/communications", { status: "pending_approval", size: 1 }), refetchInterval: 30000 });

  return (
    <div className="flex min-h-screen">
      <Backdrop />
      {mobile && <div className="fixed inset-0 z-30 bg-ink/50 md:hidden" onClick={() => setMobile(false)} />}
      <motion.aside animate={{ width: collapsed ? 84 : 264 }} transition={{ type: "spring", stiffness: 300, damping: 32 }}
        className={clsx("fixed inset-y-0 left-0 z-40 flex flex-col overflow-hidden bg-ink p-3 text-white md:sticky md:top-0 md:h-screen md:translate-x-0", mobile ? "translate-x-0" : "-translate-x-full")}>
        <Shape kind="circle" className="-bottom-10 -left-10 h-40 w-40 text-brand-600/70" />
        <Shape kind="arch" className="bottom-6 left-24 h-24 w-24 text-coral/80" />
        <Shape kind="ring" className="-right-6 bottom-28 h-24 w-24 text-sun/70" />
        <div className="relative mb-6 flex items-center gap-3 px-2 pt-2">
          <div className="relative grid h-10 w-10 shrink-0 place-items-center overflow-hidden rounded-2xl bg-coral"><Shape kind="quarter" className="-bottom-1 -right-1 h-7 w-7 text-ink" /><Shape kind="circle" className="left-1.5 top-1.5 h-3.5 w-3.5 text-sun" /></div>
          {!collapsed && <span className="font-display text-xl font-extrabold tracking-tight">Pulse<span className="text-coral">CRM</span></span>}
        </div>
        <nav className="relative flex-1 space-y-1" aria-label="Main">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} onClick={() => setMobile(false)} title={label}
              className={({ isActive }) => clsx("relative flex items-center gap-3 rounded-2xl px-3 py-2.5 text-sm font-semibold transition-colors", isActive ? "bg-white/12 text-white" : "text-white/65 hover:bg-white/8 hover:text-white")}>
              {({ isActive }) => (<>
                {isActive && <span className="absolute -left-3 top-2.5 h-5 w-1.5 rounded-r-full bg-coral" />}
                <Icon size={18} className="shrink-0" />{!collapsed && label}</>)}
            </NavLink>
          ))}
        </nav>
        <button onClick={() => setCollapsed((c) => !c)} className="relative mb-2 hidden items-center gap-3 rounded-2xl px-3 py-2 text-sm text-white/65 hover:bg-white/8 md:flex" aria-label="Toggle sidebar">
          {collapsed ? <PanelLeftOpen size={18} /> : <><PanelLeftClose size={18} /> Collapse</>}
        </button>
        <div className="relative mb-24 flex items-center gap-3 rounded-2xl bg-white/10 p-2.5 backdrop-blur">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-sun text-sm font-bold text-ink">PA</div>
          {!collapsed && <div className="min-w-0"><p className="truncate text-sm font-semibold">Local admin</p><p className="truncate text-xs text-white/60">No login yet (dev)</p></div>}
        </div>
      </motion.aside>

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-ink/5 bg-white/70 px-4 py-3 backdrop-blur-md md:px-8">
          <button className="rounded-xl p-2 hover:bg-white md:hidden" aria-label="Open menu" onClick={() => setMobile(true)}><Menu size={20} /></button>
          <div className="min-w-0 flex-1"><h1 className="truncate text-2xl font-extrabold">{cur.label}</h1><p className="hidden truncate text-sm text-ink-soft sm:block">{cur.desc}</p></div>
          <form onSubmit={(e) => { e.preventDefault(); nav(`/customers?q=${encodeURIComponent(q)}`); }} className="relative hidden w-64 lg:block" role="search">
            <Search size={16} className="absolute left-3.5 top-2.5 text-slate-400" />
            <input className="input rounded-full pl-10" placeholder="Search customers…" aria-label="Search customers" value={q} onChange={(e) => setQ(e.target.value)} />
          </form>
          <button onClick={() => nav("/communications?status=pending_approval")} className="relative rounded-full bg-white p-2.5 shadow-card" aria-label={`${pending.data?.total ?? 0} drafts awaiting approval`}>
            <Bell size={18} />{!!pending.data?.total && <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full bg-coral px-1 text-[10px] font-bold text-white">{pending.data.total}</span>}
          </button>
        </header>
        <main className="mx-auto max-w-7xl p-4 md:p-8">
          <ErrorBoundary resetKey={loc.pathname}>
            <motion.div key={loc.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}><Outlet /></motion.div>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
