import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Button, Card, Empty, ErrorBox, Modal, Pager, StatusBadge, TableSkeleton } from "../components/ui";
import { api } from "../lib/api";
import { dateTime } from "../lib/format";
import type { Comm, Page } from "../lib/types";

const STATUSES = ["draft", "pending_approval", "approved", "rejected"];

export default function Communications() {
  const [sp, setSp] = useSearchParams(); const p = Object.fromEntries(sp); const page = +(p.page ?? 1); const qc = useQueryClient();
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); setSp(n); };
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["comms", p], queryFn: () => api.get<Page<Comm>>("/communications", { ...p, page, size: 15 }) });
  const [open, setOpen] = useState<Comm | null>(null); const [subject, setSubject] = useState(""); const [body, setBody] = useState("");
  useEffect(() => { if (open) { setSubject(open.subject); setBody(open.body); } }, [open]);
  const save = useMutation({
    mutationFn: (v: { subject?: string; body?: string; status?: string }) => api.patch<Comm>(`/communications/${open!.id}`, v),
    onSuccess: (m) => { toast.success("Saved"); setOpen(m); qc.invalidateQueries({ queryKey: ["comms"] }); qc.invalidateQueries({ queryKey: ["pending-count"] }); }, onError: (e: Error) => toast.error(e.message),
  });
  const locked = open && ["approved", "rejected"].includes(open.status);
  return (
    <Card>
      <div className="flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-48 flex-1"><label className="mb-1 block text-xs font-semibold" htmlFor="cq">Search</label><input id="cq" className="input" placeholder="Subject or customer" defaultValue={p.q} onKeyDown={(e) => e.key === "Enter" && set("q", e.currentTarget.value)} /></div>
        <div className="w-48"><label className="mb-1 block text-xs font-semibold" htmlFor="cs">Status</label><select id="cs" className="input" value={p.status ?? ""} onChange={(e) => set("status", e.target.value)}><option value="">All</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</select></div>
      </div>
      {error ? <ErrorBox error={error} retry={refetch} /> : isLoading ? <TableSkeleton /> : !data?.items.length ? <Empty title="No communications" hint="Drafts created by workflows or Pulse AI appear here for review. Nothing is sent automatically." /> :
        <div className="overflow-x-auto"><table className="w-full"><thead className="border-y border-slate-100 bg-slate-50/60"><tr>{["Customer", "Subject", "Type", "Source", "Status", "Created"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
          <tbody>{data.items.map((m) => <tr key={m.id} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setOpen(m)} onClick={() => setOpen(m)} className="cursor-pointer border-b border-slate-50 hover:bg-slate-50/60">
            <td className="td font-semibold">{m.customer_name}</td><td className="td">{m.subject || "(no subject)"}</td><td className="td capitalize">{m.type}</td><td className="td capitalize">{m.source}</td><td className="td"><StatusBadge status={m.status} /></td><td className="td">{dateTime(m.created_at)}</td></tr>)}</tbody></table></div>}
      {data && <Pager page={page} total={data.total} size={15} onPage={(n) => set("page", String(n))} />}
      <Modal open={!!open} onClose={() => setOpen(null)} title="Communication draft" wide>{open && <div className="space-y-3">
        <p className="text-sm text-ink-soft">To {open.customer_name} · <StatusBadge status={open.status} /> · This is a draft only; Pulse never sends email.</p>
        <label className="block text-sm font-semibold">Subject<input className="input mt-1" disabled={!!locked} value={subject} onChange={(e) => setSubject(e.target.value)} /></label>
        <label className="block text-sm font-semibold">Body<textarea className="input mt-1 h-48" disabled={!!locked} value={body} onChange={(e) => setBody(e.target.value)} /></label>
        <div className="flex flex-wrap justify-end gap-2">
          {locked ? <Button variant="ghost" onClick={() => save.mutate({ status: "draft" })}>Reopen as draft</Button> : <>
            <Button variant="ghost" disabled={save.isPending} onClick={() => save.mutate({ subject, body })}>Save draft</Button>
            {open.status === "draft" && <Button variant="ghost" onClick={() => save.mutate({ subject, body, status: "pending_approval" })}>Submit for approval</Button>}
            <Button variant="danger" onClick={() => save.mutate({ status: "rejected" })}>Reject</Button>
            <Button onClick={() => save.mutate({ subject, body, status: "approved" })}>Approve</Button></>}</div></div>}</Modal>
    </Card>
  );
}
