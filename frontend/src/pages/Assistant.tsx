import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Check, Loader2, Send, Sparkles, Wrench } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { toast } from "sonner";
import { Shape } from "../components/Shapes";
import { Button, Card, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { money } from "../lib/format";

interface Ev { tool: string; args: Record<string, unknown>; status: string; data: any }
interface Pending { tool: string; args: { customer_id?: number; tag?: string } }
interface Msg { role: "user" | "assistant"; content: string; events?: Ev[]; pending?: Pending[]; error?: boolean }
interface Reply { reply?: string; tool_events?: Ev[]; pending_actions?: Pending[] }

const LABEL: Record<string, string> = { search_customers: "Searching customers", get_customer_history: "Analysing purchase history", get_sales_summary: "Summarising sales", add_tag: "Tagging customer", draft_email: "Preparing communication draft", save_for_approval: "Saving draft for approval" };
const PROMPTS = ["Find customers who spent more than ₹10,000 but haven't purchased in the last 60 days, and prepare win-back emails.", "Show my highest-value customers.", "Give me a summary of recent sales.", "Find customers with more than three orders."];

function Cards({ ev }: { ev: Ev }) {
  const d = ev.data ?? {};
  if (ev.tool === "search_customers" && Array.isArray(d.customers)) return <div className="mt-2 divide-y rounded-2xl border bg-white">{d.customers.map((c: any) => <Link key={c.id} to={`/customers/${c.id}`} className="flex justify-between gap-3 px-3 py-2 text-sm hover:bg-slate-50"><span className="font-semibold">{c.name}</span><span>{money(c.total_spent)} · {c.orders} orders</span></Link>)}</div>;
  if (ev.tool === "save_for_approval" && d.communication_id) return <Link to="/communications?status=pending_approval" className="mt-2 flex items-center justify-between rounded-2xl border bg-white px-3 py-2 text-sm">Draft #{d.communication_id} for customer #{d.customer_id}<StatusBadge status="pending_approval" /></Link>;
  if (ev.tool === "draft_email" && d.body) return <div className="mt-2 rounded-2xl border bg-white p-3 text-sm"><p className="font-semibold">{d.subject}</p><p className="mt-1 whitespace-pre-wrap text-ink-soft">{d.body}</p><p className="mt-2 text-xs text-amber-700">Draft preview — not saved yet</p></div>;
  if (ev.tool === "get_sales_summary" && d.revenue !== undefined) return <div className="mt-2 rounded-2xl border bg-white p-3 text-sm">{d.orders} orders · {money(d.revenue)} revenue in {d.days} days</div>;
  return null;
}

export default function Assistant() {
  const loc = useLocation(); const qc = useQueryClient();
  const [msgs, setMsgs] = useState<Msg[]>([]); const [input, setInput] = useState(""); const end = useRef<HTMLDivElement>(null); const started = useRef(false);
  const status = useQuery({ queryKey: ["ai-status"], queryFn: () => api.get<{ provider: string; configured: boolean; model: string }>("/assistant/status") });
  const chat = useMutation({
    mutationFn: (h: Msg[]) => api.post<Reply>("/assistant/chat", { messages: h.filter((m) => !m.error).map(({ role, content }) => ({ role, content })) }),
    onSuccess: (r) => { setMsgs((m) => [...m, { role: "assistant", content: r?.reply ?? "", events: Array.isArray(r?.tool_events) ? r.tool_events : [], pending: Array.isArray(r?.pending_actions) ? r.pending_actions : [] }]); qc.invalidateQueries({ queryKey: ["pending-count"] }); },
    onError: (e: Error) => setMsgs((m) => [...m, { role: "assistant", content: e.message, error: true }]),
  });
  const confirm = useMutation({ mutationFn: (p: Pending) => api.post("/assistant/confirm", p), onSuccess: (_, p) => { toast.success("Done: tag added"); setMsgs((m) => m.map((x) => ({ ...x, pending: x.pending?.filter((q) => q !== p) }))); }, onError: (e: Error) => toast.error(e.message) });
  const send = (text: string) => { if (!text.trim() || chat.isPending) return; const next = [...msgs, { role: "user", content: text } as Msg]; setMsgs(next); setInput(""); chat.mutate(next); };
  useEffect(() => { const p = (loc.state as { prompt?: string } | null)?.prompt; if (p && !started.current) { started.current = true; send(p); } }, []);  // eslint-disable-line
  useEffect(() => { end.current?.scrollIntoView?.({ behavior: "smooth" }); }, [msgs, chat.isPending]);
  const off = status.data && !status.data.configured;
  return (
    <Card className="flex h-[calc(100vh-11rem)] min-h-[28rem] flex-col overflow-hidden">
      {off && <div role="status" className="border-b border-sun/50 bg-sun/20 px-5 py-2.5 text-sm">The AI isn’t connected yet. Create a free key at <a className="font-semibold underline" href="https://console.groq.com/keys" target="_blank" rel="noreferrer">console.groq.com/keys</a>, add it as <code className="font-semibold">GROQ_API_KEY</code> in <code>backend/.env</code>, and restart the backend.</div>}
      <div className="flex-1 space-y-4 overflow-y-auto p-5" aria-live="polite">
        {!msgs.length && <div className="relative mx-auto max-w-xl overflow-hidden rounded-3xl bg-ink p-7 text-white">
          <Shape kind="circle" className="-right-8 -top-8 h-36 w-36 text-brand-600" /><Shape kind="arch" className="-bottom-4 right-16 h-20 w-20 text-coral" /><Shape kind="ring" className="bottom-4 right-3 h-14 w-14 text-sun" />
          <div className="relative"><div className="mb-3 grid h-11 w-11 place-items-center rounded-2xl bg-white/15"><Sparkles /></div>
            <h2 className="text-2xl font-extrabold">Ask Pulse AI</h2><p className="mt-1 max-w-sm text-sm text-white/70">Powered by {status.data?.provider ?? "Groq"}. It searches your CRM with real tools. Drafts wait for your approval and nothing is emailed.</p></div></div>}
        {!msgs.length && <div className="mx-auto grid max-w-xl gap-2">{PROMPTS.map((p) => <button key={p} onClick={() => send(p)} className="rounded-2xl border border-ink/10 bg-white px-4 py-2.5 text-left text-sm transition hover:border-coral hover:bg-coral/5">{p}</button>)}</div>}
        <AnimatePresence initial={false}>{msgs.map((m, i) => (
          <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={m.role === "user" ? "flex justify-end" : ""}>
            <div className={m.role === "user" ? "max-w-[85%] rounded-3xl rounded-br-lg bg-brand-600 px-4 py-2.5 text-sm text-white" : "max-w-full"}>
              {m.events?.map((e, k) => <div key={k}><div className="mt-1 flex items-center gap-2 text-xs text-ink-soft"><Wrench size={12} />{LABEL[e.tool] ?? e.tool}<StatusBadge status={e.status === "ok" ? "success" : e.status === "error" ? "failed" : "pending_approval"} /></div>{e.status === "error" && <p className="text-xs text-rose-700">{String(e.data?.error ?? "Tool failed")}</p>}<Cards ev={e} /></div>)}
              <p className={`mt-2 whitespace-pre-wrap text-sm ${m.error ? "text-rose-700" : ""}`} role={m.error ? "alert" : undefined}>{m.content}</p>
              {m.pending?.map((p, k) => <div key={k} className="mt-2 flex items-center justify-between gap-3 rounded-2xl border border-sun bg-sun/20 px-3 py-2 text-sm"><span>Confirm: add tag “{p.args.tag}” to customer #{p.args.customer_id}? <b>Not done yet.</b></span>
                <Button className="h-8" onClick={() => confirm.mutate(p)} disabled={confirm.isPending}><Check size={14} />Confirm</Button></div>)}
            </div></motion.div>))}</AnimatePresence>
        {chat.isPending && <div className="flex items-center gap-2 text-sm text-ink-soft"><Loader2 className="animate-spin" size={16} />The AI is working with your CRM data…</div>}
        <div ref={end} />
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="flex gap-2 border-t border-ink/5 p-4">
        <input className="input rounded-full" aria-label="Message Pulse AI" placeholder="Ask about customers, sales or follow-ups…" value={input} onChange={(e) => setInput(e.target.value)} />
        <Button disabled={!input.trim() || chat.isPending} aria-label="Send"><Send size={16} /></Button></form>
    </Card>
  );
}
