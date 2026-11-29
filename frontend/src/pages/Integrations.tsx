import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button, Card, Confirm, ErrorBox, Field, Skeleton, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { dateTime } from "../lib/format";
import type { Sync } from "../lib/types";

const schema = z.object({
  store_url: z.string().trim().regex(/^https?:\/\/.+/i, "Start with http:// or https://, e.g. https://shop.example.com"),
  consumer_key: z.string().trim().min(1, "Required"), consumer_secret: z.string().trim().min(1, "Required"), verify_ssl: z.boolean(),
});
type Form = z.infer<typeof schema>;
type Woo = Sync & { auto_sync_minutes?: number };

export default function Integrations() {
  const qc = useQueryClient(); const [dc, setDc] = useState(false); const [pub, setPub] = useState("");
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["woo"], queryFn: () => api.get<Woo>("/integrations/woocommerce"), refetchInterval: (q) => (q.state.data?.status === "syncing" ? 2000 : false) });
  const { register, handleSubmit, reset, formState: { errors } } = useForm<Form>({ resolver: zodResolver(schema), defaultValues: { verify_ssl: true } });
  const refresh = () => qc.invalidateQueries({ queryKey: ["woo"] });
  const connect = useMutation({ mutationFn: (v: Form) => api.post("/integrations/woocommerce/connect", { ...v, verify_ssl: v.verify_ssl }), onSuccess: () => { toast.success("Connected. Importing your customers and orders…"); reset({ verify_ssl: true }); refresh(); }, onError: (e: Error) => toast.error(e.message) });
  const sync = useMutation({ mutationFn: () => api.post("/integrations/woocommerce/sync"), onSuccess: () => { toast.success("Sync started"); refresh(); }, onError: (e: Error) => toast.error(e.message) });
  const disc = useMutation({ mutationFn: () => api.post("/integrations/woocommerce/disconnect"), onSuccess: () => { setDc(false); toast.success("Disconnected"); refresh(); } });
  const hooks = useMutation({ mutationFn: () => api.post<{ created: number; already_registered: number }>("/integrations/woocommerce/webhooks/register", { public_url: pub }), onSuccess: (r) => toast.success(`Webhooks ready: ${r.created} created, ${r.already_registered} already there`), onError: (e: Error) => toast.error(e.message) });
  if (error) return <Card><ErrorBox error={error} retry={refetch} /></Card>;
  if (isLoading || !data) return <Skeleton className="h-80" />;
  const connected = data.configured && data.status !== "disconnected";
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="space-y-4">
        <Card className="space-y-4 p-6"><div className="flex items-center justify-between"><h2 className="text-xl font-bold">WooCommerce</h2><StatusBadge status={data.status} /></div>
          <dl className="grid grid-cols-2 gap-3 text-sm"><div><dt className="text-ink-soft">Store</dt><dd className="break-all font-semibold">{data.store_url ?? "—"}</dd></div><div><dt className="text-ink-soft">Last successful sync</dt><dd className="font-semibold">{dateTime(data.last_success_at)}</dd></div>
            <div><dt className="text-ink-soft">Customers imported</dt><dd className="font-semibold">{data.customers_imported}</dd></div><div><dt className="text-ink-soft">Orders imported</dt><dd className="font-semibold">{data.orders_imported}</dd></div></dl>
          {data.status === "syncing" && <div role="progressbar" aria-label="Sync in progress" className="h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-2 w-1/3 animate-pulse rounded-full bg-coral" /></div>}
          {data.last_error && <div role="alert" className="rounded-2xl bg-rose-50 p-3 text-sm text-rose-800"><b>Sync error:</b> {data.last_error}</div>}
          {connected && <p className="text-xs text-ink-soft">Pulse re-checks your store every {data.auto_sync_minutes ?? 15} minutes, and right after the backend starts, so nothing is missed even without webhooks.</p>}
          <div className="flex gap-2"><Button variant="ghost" disabled={!connected || sync.isPending || data.status === "syncing"} onClick={() => sync.mutate()}><RefreshCw size={14} />Sync now</Button>
            <Button variant="danger" disabled={!connected} onClick={() => setDc(true)}>Disconnect</Button></div></Card>
        {connected && <Card className="space-y-3 p-6"><h2 className="text-lg font-bold">Live updates (webhooks)</h2>
          <p className="text-sm text-ink-soft">Optional. Gives instant updates when orders change. WooCommerce must be able to reach this backend, so on your own computer use a tunnel such as ngrok. Needs a <b>Read/Write</b> API key, which Pulse uses only to create its own webhooks.</p>
          <input className="input" aria-label="Public backend URL" placeholder="https://your-tunnel.ngrok.app" value={pub} onChange={(e) => setPub(e.target.value)} />
          <Button disabled={!pub.trim() || hooks.isPending} onClick={() => hooks.mutate()}>{hooks.isPending ? "Registering…" : "Register webhooks"}</Button></Card>}
      </div>
      <Card className="p-6"><h2 className="mb-1 text-xl font-bold">Connect your store</h2>
        <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm text-ink-soft"><li>In WordPress open <b>WooCommerce → Settings → Advanced → REST API</b>.</li><li>Choose <b>Add key</b>, set permissions to <b>Read</b> (or Read/Write for webhooks), and generate it.</li><li>Paste the store URL and the two keys below. They are encrypted on the backend and never shown again.</li></ol>
        <form onSubmit={handleSubmit((v) => connect.mutate(v))} className="space-y-3">
          <Field label="Store URL" error={errors.store_url?.message}><input className="input" placeholder="https://shop.example.com or http://localhost:8080" {...register("store_url")} /></Field>
          <Field label="Consumer key" error={errors.consumer_key?.message}><input className="input" autoComplete="off" placeholder="ck_…" {...register("consumer_key")} /></Field>
          <Field label="Consumer secret" error={errors.consumer_secret?.message}><input className="input" type="password" autoComplete="off" placeholder="cs_…" {...register("consumer_secret")} /></Field>
          <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" {...register("verify_ssl")} /><span>Verify the store’s HTTPS certificate. <span className="text-ink-soft">Turn off only for a local site with a self-signed certificate.</span></span></label>
          <Button disabled={connect.isPending}>{connect.isPending ? "Checking connection…" : connected ? "Reconnect store" : "Connect store"}</Button></form></Card>
      <Confirm open={dc} onClose={() => setDc(false)} onConfirm={() => disc.mutate()} busy={disc.isPending} title="Disconnect WooCommerce?" text="Imported data is kept. The saved API keys are deleted and syncing stops until you reconnect." />
    </div>
  );
}
