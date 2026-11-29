import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button, Card, Confirm, Empty, ErrorBox, Field, Modal, StatusBadge, TableSkeleton } from "../components/ui";
import { api } from "../lib/api";
import { dateTime } from "../lib/format";
import type { Workflow } from "../lib/types";

const TRIGGERS = [["customer_created", "Customer created"], ["order_created", "New order placed"], ["order_status_changed", "Order status changed"], ["customer_inactive", "Customer becomes inactive"]] as const;
const FIELDS = [["total_spent", "Total spent (₹)"], ["order_count", "Order count"], ["days_since_last_order", "Days since last order"]] as const;
const OPS = [["gt", ">"], ["gte", "≥"], ["lt", "<"], ["lte", "≤"], ["eq", "="]] as const;
const ACTIONS = [["add_tag", "Add a tag"], ["create_draft", "Create communication draft"], ["record_followup", "Record follow-up note"]] as const;

const schema = z.object({
  name: z.string().trim().min(1, "Name is required").max(120), description: z.string(),
  trigger: z.enum(["customer_created", "order_created", "order_status_changed", "customer_inactive"]),
  conditions: z.array(z.object({ field: z.enum(["total_spent", "order_count", "days_since_last_order"]), op: z.enum(["gt", "gte", "lt", "lte", "eq"]), value: z.number({ invalid_type_error: "Enter a number" }) })),
  actions: z.array(z.object({ type: z.enum(["add_tag", "create_draft", "record_followup"]), tag: z.string().optional(), subject: z.string().optional(), body: z.string().optional(), text: z.string().optional() })).min(1, "Add at least one action"),
}).superRefine((v, ctx) => v.actions.forEach((a, i) => {
  if (a.type === "add_tag" && !a.tag?.trim()) ctx.addIssue({ code: "custom", path: ["actions", i, "tag"], message: "Tag is required" });
  if (a.type === "create_draft" && (!a.subject?.trim() || !a.body?.trim())) ctx.addIssue({ code: "custom", path: ["actions", i, "subject"], message: "Subject and body are required" });
  if (a.type === "record_followup" && !a.text?.trim()) ctx.addIssue({ code: "custom", path: ["actions", i, "text"], message: "Follow-up text is required" });
}));
type Form = z.infer<typeof schema>;

function Builder({ wf, onClose }: { wf: Workflow | null; onClose: () => void }) {
  const qc = useQueryClient();
  const { register, control, handleSubmit, watch, formState: { errors } } = useForm<Form>({ resolver: zodResolver(schema),
    defaultValues: wf ? { name: wf.name, description: wf.description, trigger: wf.trigger as Form["trigger"], conditions: wf.conditions as Form["conditions"], actions: wf.actions as Form["actions"] }
      : { name: "", description: "", trigger: "order_created", conditions: [], actions: [{ type: "add_tag", tag: "" }] } });
  const cond = useFieldArray({ control, name: "conditions" }); const act = useFieldArray({ control, name: "actions" });
  const save = useMutation({
    mutationFn: (v: Form) => { const body = { ...v, actions: v.actions.map((a) => Object.fromEntries(Object.entries(a).filter(([, x]) => x))) }; return wf ? api.put(`/workflows/${wf.id}`, body) : api.post("/workflows", body); },
    onSuccess: () => { toast.success(wf ? "Workflow updated" : "Workflow created"); qc.invalidateQueries({ queryKey: ["workflows"] }); onClose(); }, onError: (e: Error) => toast.error(e.message) });
  const types = watch("actions");
  return (
    <form onSubmit={handleSubmit((v) => save.mutate(v))} className="space-y-5">
      <Field label="Name" error={errors.name?.message}><input className="input" {...register("name")} /></Field>
      <Field label="Description"><input className="input" {...register("description")} /></Field>
      <section><h3 className="mb-2 text-sm font-bold">1 · Trigger — what starts it?</h3><select aria-label="Trigger" className="input" {...register("trigger")}>{TRIGGERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></section>
      <section><div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-bold">2 · Conditions — when should it continue? (all must match)</h3><Button type="button" variant="ghost" onClick={() => cond.append({ field: "total_spent", op: "gt", value: 0 })}><Plus size={14} />Add</Button></div>
        {!cond.fields.length && <p className="text-sm text-ink-soft">No conditions: runs for every event.</p>}
        {cond.fields.map((f, i) => <div key={f.id} className="mb-2 flex gap-2"><select aria-label="Condition field" className="input" {...register(`conditions.${i}.field`)}>{FIELDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <select aria-label="Operator" className="input w-20" {...register(`conditions.${i}.op`)}>{OPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <input aria-label="Value" type="number" className="input w-32" {...register(`conditions.${i}.value`, { valueAsNumber: true })} />
          <button type="button" aria-label="Remove condition" onClick={() => cond.remove(i)} className="p-2 text-rose-600"><Trash2 size={16} /></button></div>)}</section>
      <section><div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-bold">3 · Actions — what should happen?</h3><Button type="button" variant="ghost" onClick={() => act.append({ type: "add_tag", tag: "" })}><Plus size={14} />Add</Button></div>
        {act.fields.map((f, i) => { const e: any = errors.actions?.[i]; const t = types?.[i]?.type; return (
          <div key={f.id} className="mb-2 space-y-2 rounded-xl bg-slate-50 p-3"><div className="flex gap-2"><select aria-label="Action type" className="input" {...register(`actions.${i}.type`)}>{ACTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            <button type="button" aria-label="Remove action" onClick={() => act.remove(i)} className="p-2 text-rose-600"><Trash2 size={16} /></button></div>
            {t === "add_tag" && <input aria-label="Tag" className="input" placeholder="Tag name, e.g. vip" {...register(`actions.${i}.tag`)} />}
            {t === "create_draft" && <><input aria-label="Draft subject" className="input" placeholder="Subject (use {first_name})" {...register(`actions.${i}.subject`)} /><textarea aria-label="Draft body" className="input h-20" placeholder="Body (use {first_name})" {...register(`actions.${i}.body`)} /></>}
            {t === "record_followup" && <input aria-label="Follow-up text" className="input" placeholder="What should be followed up?" {...register(`actions.${i}.text`)} />}
            {e && <p role="alert" className="text-xs text-rose-600">{e.tag?.message || e.subject?.message || e.text?.message}</p>}</div>); })}
        {errors.actions?.message && <p role="alert" className="text-xs text-rose-600">{errors.actions.message}</p>}</section>
      <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button disabled={save.isPending}>{wf ? "Save changes" : "Create workflow"}</Button></div>
    </form>
  );
}

function Runs({ id }: { id: number }) {
  const { data, isLoading, error } = useQuery({ queryKey: ["runs", id], queryFn: () => api.get<{ id: number; status: string; error: string | null; at: string; result: unknown }[]>(`/workflows/${id}/runs`) });
  if (error) return <ErrorBox error={error} />; if (isLoading) return <TableSkeleton rows={3} />; if (!data?.length) return <Empty title="No executions yet" />;
  return <ul className="space-y-2">{data.map((r) => <li key={r.id} className="rounded-xl bg-slate-50 p-3 text-sm"><div className="flex justify-between"><StatusBadge status={r.status} /><span className="text-xs text-ink-soft">{dateTime(r.at)}</span></div>{r.error && <p className="mt-1 text-rose-700">{r.error}</p>}<pre className="mt-1 overflow-x-auto text-xs text-ink-soft">{JSON.stringify(r.result)}</pre></li>)}</ul>;
}

export default function Workflows() {
  const qc = useQueryClient(); const { data, isLoading, error, refetch } = useQuery({ queryKey: ["workflows"], queryFn: () => api.get<Workflow[]>("/workflows") });
  const [edit, setEdit] = useState<Workflow | null | "new">(null); const [runs, setRuns] = useState<Workflow | null>(null); const [del, setDel] = useState<Workflow | null>(null);
  const toggle = useMutation({ mutationFn: (w: Workflow) => api.patch(`/workflows/${w.id}/enabled`, undefined, { enabled: !w.enabled }), onSuccess: () => qc.invalidateQueries({ queryKey: ["workflows"] }), onError: (e: Error) => toast.error(e.message) });
  const remove = useMutation({ mutationFn: (w: Workflow) => api.del(`/workflows/${w.id}`), onSuccess: () => { toast.success("Workflow deleted"); setDel(null); qc.invalidateQueries({ queryKey: ["workflows"] }); }, onError: (e: Error) => toast.error(e.message) });
  const sweep = useMutation({ mutationFn: () => api.post<{ runs: number }>("/workflows/sweep-inactive"), onSuccess: (r) => { toast.success(`Inactive-customer check ran: ${r.runs} execution(s)`); qc.invalidateQueries({ queryKey: ["workflows"] }); }, onError: (e: Error) => toast.error(e.message) });
  return (
    <Card>
      <div className="flex justify-between gap-2 p-4"><Button variant="ghost" onClick={() => sweep.mutate()} disabled={sweep.isPending}>Run inactive-customer check</Button><Button onClick={() => setEdit("new")}><Plus size={16} />Create workflow</Button></div>
      {error ? <ErrorBox error={error} retry={refetch} /> : isLoading ? <TableSkeleton /> : !data?.length ? <Empty title="No workflows yet" hint="Automate tagging, drafts and follow-ups when something happens in your store." /> :
        <div className="overflow-x-auto"><table className="w-full"><thead className="border-y border-slate-100 bg-slate-50/60"><tr>{["Workflow", "Trigger", "Status", "Last run", "Successful", ""].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
          <tbody>{data.map((w) => <tr key={w.id} className="border-b border-slate-50"><td className="td"><b>{w.name}</b><div className="text-xs text-ink-soft">{w.description}</div></td><td className="td">{TRIGGERS.find((t) => t[0] === w.trigger)?.[1]}</td>
            <td className="td"><button role="switch" aria-checked={w.enabled} aria-label={`Enable ${w.name}`} onClick={() => toggle.mutate(w)} className={`h-6 w-11 rounded-full p-0.5 transition ${w.enabled ? "bg-brand-600" : "bg-slate-300"}`}><span className={`block h-5 w-5 rounded-full bg-white transition ${w.enabled ? "translate-x-5" : ""}`} /></button></td>
            <td className="td">{dateTime(w.last_run_at)}</td><td className="td">{w.successful_runs}</td>
            <td className="td"><div className="flex gap-1"><Button variant="ghost" onClick={() => setRuns(w)}>History</Button><Button variant="ghost" onClick={() => setEdit(w)}>Edit</Button><button aria-label={`Delete ${w.name}`} onClick={() => setDel(w)} className="p-2 text-rose-600"><Trash2 size={16} /></button></div></td></tr>)}</tbody></table></div>}
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit === "new" ? "New workflow" : "Edit workflow"} wide>{edit && <Builder wf={edit === "new" ? null : edit} onClose={() => setEdit(null)} />}</Modal>
      <Modal open={!!runs} onClose={() => setRuns(null)} title={`Executions · ${runs?.name ?? ""}`} wide>{runs && <Runs id={runs.id} />}</Modal>
      <Confirm open={!!del} onClose={() => setDel(null)} busy={remove.isPending} onConfirm={() => del && remove.mutate(del)} title="Delete workflow?" text={`“${del?.name}” and its execution history will be permanently deleted.`} />
    </Card>
  );
}
