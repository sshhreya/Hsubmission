import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, Pager, TableSkeleton } from "../components/ui";
import { api } from "../lib/api";
import { date, money } from "../lib/format";
import type { CustomerRow, Page } from "../lib/types";

export default function Customers() {
  const [sp, setSp] = useSearchParams();
  const p = Object.fromEntries(sp); const page = +(p.page ?? 1); const sort = p.sort ?? "spent"; const desc = p.desc !== "false";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); setSp(n); };
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["customers", p], queryFn: () => api.get<Page<CustomerRow>>("/customers", { ...p, sort, desc, page, size: 15 }) });
  const th = (key: string, label: string) => (
    <th className="th" aria-sort={sort === key ? (desc ? "descending" : "ascending") : "none"}>
      <button className="inline-flex items-center gap-1" onClick={() => { const n = new URLSearchParams(sp); n.set("sort", key); n.set("desc", String(sort === key ? !desc : true)); setSp(n); }}>
        {label}{sort === key && (desc ? <ArrowDown size={12} /> : <ArrowUp size={12} />)}</button></th>);
  const filters: [string, string, string][] = [["min_spent", "Min spent (₹)", "number"], ["min_orders", "Min orders", "number"], ["inactive_days", "Inactive days", "number"], ["tag", "Tag", "text"]];
  return (
    <Card>
      <div className="flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-48 flex-1"><label className="mb-1 block text-xs font-semibold">Search</label><input className="input" placeholder="Name or email" defaultValue={p.q} onKeyDown={(e) => e.key === "Enter" && set("q", e.currentTarget.value)} onBlur={(e) => e.target.value !== (p.q ?? "") && set("q", e.target.value)} /></div>
        {filters.map(([k, l, t]) => <div key={k} className="w-32"><label className="mb-1 block text-xs font-semibold" htmlFor={k}>{l}</label><input id={k} type={t} min={0} className="input" defaultValue={p[k]} onBlur={(e) => e.target.value !== (p[k] ?? "") && set(k, e.target.value)} onKeyDown={(e) => e.key === "Enter" && set(k, e.currentTarget.value)} /></div>)}
        {sp.toString() && <Button variant="ghost" onClick={() => setSp({})}>Clear</Button>}
      </div>
      {error ? <ErrorBox error={error} retry={refetch} /> : isLoading ? <TableSkeleton /> : !data?.items.length ? <Empty title="No customers found" hint="Adjust the filters or import customers from WooCommerce." /> : (
        <div className="overflow-x-auto"><table className="w-full"><thead className="border-y border-slate-100 bg-slate-50/60"><tr>{th("name", "Customer")}<th className="th">Phone</th>{th("orders", "Orders")}{th("spent", "Total spent")}{th("ltv", "LTV")}{th("last", "Last purchase")}<th className="th">Tags</th></tr></thead>
          <tbody>{data.items.map((c) => <tr key={c.id} className="border-b border-slate-50 hover:bg-slate-50/60">
            <td className="td"><Link to={`/customers/${c.id}`} className="font-semibold hover:text-brand-600">{c.name}</Link><div className="text-xs text-ink-soft">{c.email}</div></td>
            <td className="td">{c.phone ?? "—"}</td><td className="td">{c.orders}</td><td className="td">{money(c.total_spent)}</td><td className="td">{money(c.lifetime_value)}</td><td className="td">{date(c.last_purchase)}</td>
            <td className="td"><div className="flex flex-wrap gap-1">{c.tags.map((t) => <span key={t} className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-brand-700">{t}</span>)}</div></td></tr>)}</tbody></table></div>)}
      {data && <Pager page={page} total={data.total} size={15} onPage={(n) => set("page", String(n))} />}
    </Card>
  );
}
