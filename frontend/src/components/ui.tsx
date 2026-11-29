import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, ChevronLeft, ChevronRight, Inbox, X } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

export const Card = ({ children, className, ...p }: { children: ReactNode; className?: string } & React.HTMLAttributes<HTMLDivElement>) => (
  <div {...p} className={clsx("rounded-3xl border border-white bg-white/90 shadow-card backdrop-blur", className)}>{children}</div>
);

export function Button({ variant = "primary", className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" }) {
  return <motion.button whileTap={{ scale: 0.97 }} {...(p as any)} className={clsx(
    "inline-flex h-9 items-center justify-center gap-2 rounded-full px-4 text-sm font-semibold transition-colors disabled:opacity-50 disabled:pointer-events-none",
    variant === "primary" && "bg-ink text-white hover:bg-brand-600",
    variant === "ghost" && "border border-ink/15 bg-white text-ink hover:border-ink/40",
    variant === "danger" && "bg-rose-600 text-white hover:bg-rose-700", className)} />;
}

const TONES: Record<string, string> = {
  completed: "green", approved: "green", success: "green", connected: "green", processing: "blue", syncing: "blue",
  "on-hold": "amber", pending_approval: "amber", skipped: "slate", draft: "slate", disconnected: "slate",
  cancelled: "red", failed: "red", rejected: "red", error: "red", refunded: "red",
};
const TONE_CLS: Record<string, string> = { green: "bg-emerald-50 text-emerald-700", blue: "bg-sky-50 text-sky-700", amber: "bg-amber-50 text-amber-700", red: "bg-rose-50 text-rose-700", slate: "bg-slate-100 text-slate-600" };
export const StatusBadge = ({ status }: { status: string }) => (
  <span className={clsx("inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize", TONE_CLS[TONES[status] ?? "slate"])}>{status.replace(/_/g, " ")}</span>
);

export const Skeleton = ({ className }: { className?: string }) => <div className={clsx("animate-pulse rounded-lg bg-slate-100", className)} />;
export const TableSkeleton = ({ rows = 6 }: { rows?: number }) => <div className="space-y-2 p-4">{Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-9 w-full" />)}</div>;

export const Empty = ({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) => (
  <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
    <div className="rounded-full bg-sun/40 p-3 text-ink"><Inbox size={22} /></div>
    <p className="font-semibold">{title}</p>{hint && <p className="max-w-sm text-sm text-ink-soft">{hint}</p>}{action}
  </div>
);

export const ErrorBox = ({ error, retry }: { error: unknown; retry?: () => void }) => (
  <div role="alert" className="m-4 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
    <AlertTriangle size={18} className="mt-0.5 shrink-0" />
    <div className="flex-1">{error instanceof Error ? error.message : "Something went wrong."}</div>
    {retry && <button onClick={retry} className="font-semibold underline">Retry</button>}
  </div>
);

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-center justify-center p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-ink/40" onClick={onClose} />
          <motion.div role="dialog" aria-modal="true" aria-label={title} initial={{ y: 16, scale: 0.98 }} animate={{ y: 0, scale: 1 }} exit={{ y: 16, opacity: 0 }}
            className={clsx("relative max-h-[90vh] w-full overflow-y-auto rounded-3xl bg-white p-6 shadow-2xl", wide ? "max-w-2xl" : "max-w-md")}>
            <div className="mb-4 flex items-center justify-between"><h2 className="text-lg font-bold">{title}</h2>
              <button onClick={onClose} aria-label="Close" className="rounded-lg p-1 hover:bg-slate-100"><X size={18} /></button></div>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function Confirm({ open, onClose, onConfirm, title, text, busy }: { open: boolean; onClose: () => void; onConfirm: () => void; title: string; text: string; busy?: boolean }) {
  return <Modal open={open} onClose={onClose} title={title}><p className="mb-5 text-sm text-ink-soft">{text}</p>
    <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="danger" onClick={onConfirm} disabled={busy}>Confirm</Button></div></Modal>;
}

export const Pager = ({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) => {
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-ink-soft">
      <span>{total} result{total === 1 ? "" : "s"}</span>
      <div className="flex items-center gap-2">
        <button aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)} className="rounded-lg border p-1.5 disabled:opacity-40"><ChevronLeft size={16} /></button>
        <span>Page {page} of {pages}</span>
        <button aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)} className="rounded-lg border p-1.5 disabled:opacity-40"><ChevronRight size={16} /></button>
      </div>
    </div>
  );
};

export const Field = ({ label, error, children }: { label: string; error?: string; children: ReactNode }) => (
  <label className="block text-sm"><span className="mb-1 block font-semibold">{label}</span>{children}{error && <span role="alert" className="mt-1 block text-xs text-rose-600">{error}</span>}</label>
);
