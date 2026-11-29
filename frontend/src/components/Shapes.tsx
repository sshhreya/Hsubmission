import clsx from "clsx";

/** Abstract geometric marks used as the visual identity (Bauhaus-style). Purely decorative. */
export function Shape({ kind, className }: { kind: "circle" | "arch" | "stripes" | "tri" | "ring" | "quarter"; className?: string }) {
  const c = clsx("pointer-events-none absolute", className);
  const common = { "aria-hidden": true, viewBox: "0 0 100 100", className: c } as const;
  switch (kind) {
    case "circle": return <svg {...common}><circle cx="50" cy="50" r="50" fill="currentColor" /></svg>;
    case "ring": return <svg {...common}><circle cx="50" cy="50" r="42" fill="none" stroke="currentColor" strokeWidth="14" /></svg>;
    case "arch": return <svg {...common}><path d="M0 100V50a50 50 0 0 1 100 0v50z" fill="currentColor" /></svg>;
    case "quarter": return <svg {...common}><path d="M0 100V0a100 100 0 0 1 100 100z" fill="currentColor" /></svg>;
    case "tri": return <svg {...common}><path d="M0 100 50 8l50 92z" fill="currentColor" /></svg>;
    default: return <svg {...common}>{[0, 1, 2, 3, 4].map((i) => <rect key={i} x="0" y={i * 22} width="100" height="10" rx="5" fill="currentColor" />)}</svg>;
  }
}

/** Fixed, quiet background composition behind every page. */
export function Backdrop() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="absolute -right-40 -top-40 h-[34rem] w-[34rem] rounded-full bg-coral/20 blur-3xl" />
      <div className="absolute -bottom-48 left-1/3 h-[32rem] w-[32rem] rounded-full bg-brand-500/15 blur-3xl" />
      <div className="absolute right-[12%] top-24 h-24 w-24 rounded-full border-[18px] border-sun/50" />
      <div className="absolute bottom-24 right-10 h-16 w-40 rounded-t-full bg-mint/25" />
    </div>
  );
}
