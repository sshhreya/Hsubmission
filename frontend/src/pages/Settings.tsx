import { useQuery } from "@tanstack/react-query";
import { Card, ErrorBox, Skeleton, StatusBadge } from "../components/ui";
import { api } from "../lib/api";

function AiStatus() {
  const { data } = useQuery({ queryKey: ["ai-status"], queryFn: () => api.get<{ provider: string; configured: boolean; model: string }>("/assistant/status") });
  if (!data) return null;
  return <Card className="p-6"><h2 className="mb-3 font-bold">AI assistant</h2><div className="flex items-center gap-3 text-sm"><StatusBadge status={data.configured ? "connected" : "disconnected"} />{data.provider} · model <code>{data.model}</code>{!data.configured && <span className="text-ink-soft">— set GROQ_API_KEY in backend/.env</span>}</div></Card>;
}

export default function SettingsPage() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["health"], queryFn: () => api.get<{ status: string; database: string }>("/health") });
  return (
    <div className="max-w-2xl space-y-4">
      <Card className="p-6"><h2 className="mb-3 font-bold">System status</h2>{error ? <ErrorBox error={error} retry={refetch} /> : isLoading || !data ? <Skeleton className="h-8" /> : <div className="flex items-center gap-3 text-sm"><StatusBadge status={data.database === "up" ? "success" : "failed"} />Database {data.database}</div>}</Card>
      <AiStatus />
      <Card className="border-amber-200 bg-amber-50 p-6 text-sm"><h2 className="mb-2 font-bold">Not production-ready</h2>
        <p>This version has no user authentication or authorisation, and WooCommerce credentials entered in the UI are held in backend memory only. Add login, role checks, encrypted credential storage and a security review before exposing it to real users.</p></Card>
    </div>
  );
}
