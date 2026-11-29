import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { zodResolver } from "@hookform/resolvers/zod";
import { X } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";
import { Button, Card, Empty, ErrorBox, Skeleton, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { date, dateTime, money } from "../lib/format";

interface Detail { id: number; name: string; email: string; phone: string | null; tags: string[]; stats: Record<string, number | string | null>; orders: { id: number; external_id: number; status: string; total: number; ordered_at: string }[]; notes: { id: number; body: string; created_at: string }[]; communications: { id: number; subject: string; status: string; created_at: string }[]; activity: { type: string; text: string; at: string }[] }
const noteSchema = z.object({ body: z.string().trim().min(1, "Write a note first") });
const tagSchema = z.object({ name: z.string().trim().min(1, "Enter a tag").max(40) });

export default function CustomerDetail() {
  const { id } = useParams(); const qc = useQueryClient(); const key = ["customer", id];
  const { data: c, isLoading, error, refetch } = useQuery({ queryKey: key, queryFn: () => api.get<Detail>(`/customers/${id}`) });
  const done = (msg: string) => () => { toast.success(msg); qc.invalidateQueries({ queryKey: key }); };
  const fail = (e: Error) => toast.error(e.message);
  const noteF = useForm<z.infer<typeof noteSchema>>({ resolver: zodResolver(noteSchema) });
  const tagF = useForm<z.infer<typeof tagSchema>>({ resolver: zodResolver(tagSchema) });
  const addNote = useMutation({ mutationFn: (b: { body: string }) => api.post(`/customers/${id}/notes`, b), onSuccess: () => { noteF.reset(); done("Note added")(); }, onError: fail });
  const addTag = useMutation({ mutationFn: (b: { name: string }) => api.post(`/customers/${id}/tags`, b), onSuccess: () => { tagF.reset(); done("Tag added")(); }, onError: fail });
  const rmTag = useMutation({ mutationFn: (n: string) => api.del(`/customers/${id}/tags/${encodeURIComponent(n)}`), onSuccess: done("Tag removed"), onError: fail });
  if (error) return <Card><ErrorBox error={error} retry={refetch} /></Card>;
  if (isLoading || !c) return <Skeleton className="h-96" />;
  const s = c.stats;
  const stats: [string, string][] = [["Total spent", money(s.total_spent as number)], ["Lifetime value", money(s.lifetime_value as number)], ["Orders", String(s.orders)], ["Avg order value", money(s.avg_order_value as number)], ["First purchase", date(s.first_purchase as string)], ["Last purchase", date(s.last_purchase as string)]];
  return (
    <div className="space-y-6">
      <Card className="flex flex-wrap items-center justify-between gap-4 p-6">
        <div><h2 className="text-2xl font-bold">{c.name}</h2><p className="text-sm text-ink-soft">{c.email} · {c.phone ?? "no phone"}</p>
          <p className="mt-1 text-xs text-ink-soft">Customer and order data is read-only from WooCommerce.</p></div>
        <div className="flex flex-wrap items-center gap-2">{c.tags.map((t) => <span key={t} className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2.5 py-1 text-xs font-semibold text-brand-700">{t}<button aria-label={`Remove tag ${t}`} onClick={() => rmTag.mutate(t)}><X size={12} /></button></span>)}
          <form onSubmit={tagF.handleSubmit((v) => addTag.mutate(v))} className="flex gap-1"><input aria-label="New tag" className="input h-8 w-28" placeholder="Add tag" {...tagF.register("name")} /><Button className="h-8" variant="ghost">Add</Button></form></div>
        {tagF.formState.errors.name && <p role="alert" className="w-full text-xs text-rose-600">{tagF.formState.errors.name.message}</p>}
      </Card>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">{stats.map(([l, v]) => <Card key={l} className="p-4"><p className="text-xs text-ink-soft">{l}</p><p className="mt-1 font-bold">{v}</p></Card>)}</div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="overflow-x-auto lg:col-span-2"><h3 className="p-5 pb-2 font-bold">Order history</h3>
          {!c.orders.length ? <Empty title="No orders yet" /> : <table className="w-full"><tbody>{c.orders.map((o) => <tr key={o.id} className="border-t border-slate-100"><td className="td"><Link className="font-semibold hover:text-brand-600" to={`/orders/${o.id}`}>#{o.external_id}</Link></td><td className="td">{date(o.ordered_at)}</td><td className="td">{money(o.total)}</td><td className="td"><StatusBadge status={o.status} /></td></tr>)}</tbody></table>}</Card>
        <Card className="p-5"><h3 className="mb-3 font-bold">Internal notes</h3>
          <form onSubmit={noteF.handleSubmit((v) => addNote.mutate(v))} className="mb-3 space-y-2"><textarea aria-label="Note" className="input h-20" placeholder="Add a note…" {...noteF.register("body")} />
            {noteF.formState.errors.body && <p role="alert" className="text-xs text-rose-600">{noteF.formState.errors.body.message}</p>}<Button disabled={addNote.isPending}>Save note</Button></form>
          <ul className="space-y-2">{c.notes.map((n) => <li key={n.id} className="rounded-xl bg-slate-50 p-3 text-sm">{n.body}<div className="mt-1 text-xs text-ink-soft">{dateTime(n.created_at)}</div></li>)}</ul></Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-5"><h3 className="mb-3 font-bold">Communication history</h3>{!c.communications.length ? <p className="text-sm text-ink-soft">No communications yet.</p> :
          c.communications.map((m) => <Link key={m.id} to="/communications" className="flex items-center justify-between py-1.5 text-sm hover:text-brand-600"><span className="truncate">{m.subject || "(no subject)"}</span><StatusBadge status={m.status} /></Link>)}</Card>
        <Card className="p-5"><h3 className="mb-3 font-bold">Activity</h3><ul className="space-y-2 border-l-2 border-brand-100 pl-4">{c.activity.map((a, i) => <li key={i} className="text-sm">{a.text}<div className="text-xs text-ink-soft">{dateTime(a.at)}</div></li>)}</ul></Card>
      </div>
    </div>
  );
}
