import { useQuery } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, Pager, Skeleton, StatusBadge, TableSkeleton } from "../components/ui";
import { api } from "../lib/api";
import { date, dateTime, money } from "../lib/format";
import type { OrderRow, Page } from "../lib/types";

const STATUSES = ["pending", "processing", "on-hold", "completed", "cancelled", "refunded", "failed"];

export default function Orders() {
  const [sp, setSp] = useSearchParams(); const p = Object.fromEntries(sp); const page = +(p.page ?? 1);
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); setSp(n); };
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["orders", p], queryFn: () => api.get<Page<OrderRow>>("/orders", { ...p, page, size: 15 }) });
  return (
    <Card>
      <div className="flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-48 flex-1"><label className="mb-1 block text-xs font-semibold" htmlFor="oq">Search</label><input id="oq" className="input" placeholder="Order # or customer" defaultValue={p.q} onKeyDown={(e) => e.key === "Enter" && set("q", e.currentTarget.value)} onBlur={(e) => e.target.value !== (p.q ?? "") && set("q", e.target.value)} /></div>
        <div className="w-40"><label className="mb-1 block text-xs font-semibold" htmlFor="os">Status</label><select id="os" className="input" value={p.status ?? ""} onChange={(e) => set("status", e.target.value)}><option value="">All</option>{STATUSES.map((s) => <option key={s}>{s}</option>)}</select></div>
        <div><label className="mb-1 block text-xs font-semibold" htmlFor="df">From</label><input id="df" type="date" className="input" value={p.date_from ?? ""} onChange={(e) => set("date_from", e.target.value)} /></div>
        <div><label className="mb-1 block text-xs font-semibold" htmlFor="dt">To</label><input id="dt" type="date" className="input" value={p.date_to ?? ""} onChange={(e) => set("date_to", e.target.value)} /></div>
        {sp.toString() && <Button variant="ghost" onClick={() => setSp({})}>Clear</Button>}
      </div>
      {error ? <ErrorBox error={error} retry={refetch} /> : isLoading ? <TableSkeleton /> : !data?.items.length ? <Empty title="No orders found" hint="Orders appear here after the WooCommerce import." /> :
        <div className="overflow-x-auto"><table className="w-full"><thead className="border-y border-slate-100 bg-slate-50/60"><tr>{["Order", "Customer", "Date", "Total", "Payment", "Status", "Items"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
          <tbody>{data.items.map((o) => <tr key={o.id} className="border-b border-slate-50 hover:bg-slate-50/60"><td className="td"><Link className="font-semibold hover:text-brand-600" to={`/orders/${o.id}`}>#{o.external_id}</Link></td>
            <td className="td">{o.customer_id ? <Link to={`/customers/${o.customer_id}`} className="hover:text-brand-600">{o.customer_name}</Link> : "Guest"}</td><td className="td">{date(o.ordered_at)}</td><td className="td">{money(o.total)}</td><td className="td">{o.payment_status ?? "—"}</td><td className="td"><StatusBadge status={o.status} /></td><td className="td">{o.items}</td></tr>)}</tbody></table></div>}
      {data && <Pager page={page} total={data.total} size={15} onPage={(n) => set("page", String(n))} />}
    </Card>
  );
}

interface Detail { id: number; external_id: number; status: string; payment_status: string | null; total: number; ordered_at: string; customer: { id: number; name: string; email: string; phone: string | null } | null; items: { name: string; quantity: number; unit_price: number; line_total: number }[]; timeline: { status: string; at: string }[] }

export function OrderDetail() {
  const { id } = useParams();
  const { data: o, isLoading, error, refetch } = useQuery({ queryKey: ["order", id], queryFn: () => api.get<Detail>(`/orders/${id}`) });
  if (error) return <Card><ErrorBox error={error} retry={refetch} /></Card>;
  if (isLoading || !o) return <Skeleton className="h-80" />;
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="overflow-x-auto lg:col-span-2"><div className="flex items-center justify-between p-5"><div><h2 className="text-xl font-bold">Order #{o.external_id}</h2><p className="text-sm text-ink-soft">{dateTime(o.ordered_at)} · {o.payment_status ?? "payment n/a"}</p></div><StatusBadge status={o.status} /></div>
        <table className="w-full"><thead className="border-y border-slate-100 bg-slate-50/60"><tr>{["Product", "Qty", "Price", "Line total"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
          <tbody>{o.items.map((i, k) => <tr key={k} className="border-b border-slate-50"><td className="td">{i.name}</td><td className="td">{i.quantity}</td><td className="td">{money(i.unit_price)}</td><td className="td">{money(i.line_total)}</td></tr>)}</tbody></table>
        <p className="p-5 text-right text-lg font-bold">Total {money(o.total)}</p></Card>
      <div className="space-y-4">
        <Card className="p-5"><h3 className="mb-2 font-bold">Customer</h3>{o.customer ? <><Link className="font-semibold hover:text-brand-600" to={`/customers/${o.customer.id}`}>{o.customer.name}</Link><p className="text-sm text-ink-soft">{o.customer.email}</p></> : <p className="text-sm text-ink-soft">Guest checkout</p>}</Card>
        <Card className="p-5"><h3 className="mb-3 font-bold">Timeline</h3>{!o.timeline.length ? <p className="text-sm text-ink-soft">No status history recorded.</p> :
          <ol className="space-y-3 border-l-2 border-brand-100 pl-4">{o.timeline.map((t, i) => <li key={i}><StatusBadge status={t.status} /><div className="mt-1 text-xs text-ink-soft">{dateTime(t.at)}</div></li>)}</ol>}</Card>
      </div>
    </div>
  );
}
