import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Shape } from "../components/Shapes";
import { Button, Card, Empty, ErrorBox, Skeleton, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { dateTime, money } from "../lib/format";
import type { Dashboard } from "../lib/types";

const TONES = [
  { bg: "bg-brand-600", fg: "text-white", mark: "text-white/20", shape: "circle" },
  { bg: "bg-white", fg: "text-ink", mark: "text-coral", shape: "arch" },
  { bg: "bg-coral", fg: "text-white", mark: "text-ink/25", shape: "quarter" },
  { bg: "bg-sun", fg: "text-ink", mark: "text-white/60", shape: "ring" },
  { bg: "bg-mint", fg: "text-ink", mark: "text-ink/15", shape: "stripes" },
  { bg: "bg-ink", fg: "text-white", mark: "text-brand-500/60", shape: "tri" },
] as const;

export default function Overview() {
  const [days, setDays] = useState(30); const nav = useNavigate(); const [prompt, setPrompt] = useState("");
  const { data: d, isLoading, error, refetch } = useQuery({ queryKey: ["dashboard", days], queryFn: () => api.get<Dashboard>("/dashboard", { days }) });
  if (error) return <Card><ErrorBox error={error} retry={refetch} /></Card>;
  if (isLoading || !d) return <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-28" />)}</div>;
  if (d.empty) return <Card><Empty title="No data yet" hint="Connect your WooCommerce store to import customers and orders." action={<Link to="/integrations"><Button>Connect WooCommerce</Button></Link>} /></Card>;
  const m = d.metrics;
  const cards = [
    ["Total customers", m.total_customers, "/customers"], ["Orders", m.total_orders, "/orders"], ["Revenue", money(m.total_revenue), "/orders?status=completed"],
    ["Avg order value", money(m.average_order_value), "/orders"], ["Repeat customers", m.repeat_customers, "/customers?min_orders=2"], ["Inactive (60d+)", m.inactive_customers, "/customers?inactive_days=60"],
  ] as const;
  const maxSeg = Math.max(1, ...d.segments.map((s) => s.value));
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between"><p className="text-sm text-ink-soft">Orders, revenue and AOV cover the selected range.</p>
        <select aria-label="Date range" className="input w-40" value={days} onChange={(e) => setDays(+e.target.value)}>
          {[7, 30, 90, 365].map((n) => <option key={n} value={n}>Last {n} days</option>)}</select></div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map(([label, v, to], i) => { const t = TONES[i]; return (
          <motion.div key={label} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}>
            <Link to={to} className={`relative block h-32 overflow-hidden rounded-3xl p-5 transition hover:-translate-y-0.5 ${t.bg} ${t.fg}`}>
              <Shape kind={t.shape} className={`-bottom-5 -right-5 h-28 w-28 ${t.mark}`} />
              <p className="text-sm font-semibold opacity-80">{label}</p><p className="mt-2 font-display text-3xl font-extrabold">{v}</p>
            </Link>
          </motion.div>); })}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2"><h2 className="mb-3 font-bold">Revenue overview</h2>
          {d.revenue_series.length === 0 ? <Empty title="No revenue in this range" /> : <div className="h-64"><ResponsiveContainer><AreaChart data={d.revenue_series}>
            <defs><linearGradient id="g" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#6d5ef5" stopOpacity={0.3} /><stop offset="100%" stopColor="#6d5ef5" stopOpacity={0} /></linearGradient></defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#eee" /><XAxis dataKey="date" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} width={60} />
            <Tooltip formatter={(v: number) => money(v)} /><Area dataKey="revenue" stroke="#6d5ef5" strokeWidth={2} fill="url(#g)" /></AreaChart></ResponsiveContainer></div>}</Card>
        <Card className="p-5"><h2 className="mb-3 font-bold">Customer segments</h2><div className="space-y-3">
          {d.segments.map((s) => <div key={s.name}><div className="mb-1 flex justify-between text-sm"><span>{s.name}</span><b>{s.value}</b></div>
            <div className="h-2 rounded-full bg-slate-100"><motion.div className="h-2 rounded-full bg-coral" initial={{ width: 0 }} animate={{ width: `${(s.value / maxSeg) * 100}%` }} /></div></div>)}</div></Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5"><h2 className="mb-3 font-bold">Orders over time</h2><div className="h-48"><ResponsiveContainer><BarChart data={d.revenue_series}>
          <XAxis dataKey="date" hide /><YAxis allowDecimals={false} width={30} tick={{ fontSize: 11 }} /><Tooltip /><Bar dataKey="orders" fill="#8b7bff" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div></Card>
        <Card className="p-5"><h2 className="mb-3 font-bold">Top customers by lifetime value</h2><ul className="space-y-2">
          {d.top_customers.map((c) => <li key={c.id} className="flex justify-between text-sm"><Link className="font-semibold hover:text-brand-600" to={`/customers/${c.id}`}>{c.name}</Link><span>{money(c.lifetime_value)}</span></li>)}</ul></Card>
        <Card className="p-5"><h2 className="mb-3 flex items-center gap-2 font-bold"><Sparkles size={16} className="text-brand-600" />Ask Pulse AI</h2>
          <form onSubmit={(e) => { e.preventDefault(); nav("/assistant", { state: { prompt } }); }} className="space-y-2">
            <textarea className="input h-24" aria-label="Ask Pulse AI" placeholder="Which high-value customers haven't ordered in 60 days?" value={prompt} onChange={(e) => setPrompt(e.target.value)} />
            <Button className="w-full" disabled={!prompt.trim()}>Ask</Button></form></Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="overflow-x-auto lg:col-span-2"><h2 className="p-5 pb-2 font-bold">Recent orders</h2><table className="w-full"><tbody>
          {d.recent_orders.map((o) => <tr key={o.id} className="border-t border-slate-100"><td className="td"><Link className="font-semibold hover:text-brand-600" to={`/orders/${o.id}`}>#{o.external_id}</Link></td>
            <td className="td">{o.customer_name}</td><td className="td">{money(o.total)}</td><td className="td"><StatusBadge status={o.status} /></td></tr>)}</tbody></table></Card>
        <Card className="p-5 space-y-4"><div><h2 className="mb-2 font-bold">WooCommerce sync</h2><div className="flex items-center gap-2"><StatusBadge status={d.sync.status} /><span className="text-xs text-ink-soft">{d.sync.last_success_at ? dateTime(d.sync.last_success_at) : "never synced"}</span></div></div>
          <div><h2 className="mb-2 font-bold">Workflow activity</h2>{d.workflow_activity.length === 0 ? <p className="text-sm text-ink-soft">No runs yet.</p> :
            d.workflow_activity.map((r, i) => <div key={i} className="flex justify-between py-1 text-sm"><Link to="/workflows">Workflow #{r.workflow_id}</Link><StatusBadge status={r.status} /></div>)}</div>
          <div><h2 className="mb-2 font-bold">Recent activity</h2>{d.activity.length === 0 ? <p className="text-sm text-ink-soft">Nothing yet.</p> :
            d.activity.slice(0, 4).map((a, i) => <Link key={i} to={`/customers/${a.customer_id}`} className="block truncate py-1 text-sm hover:text-brand-600">{a.text}</Link>)}</div></Card>
      </div>
    </div>
  );
}
