import { Component, type ReactNode } from "react";

/** Shows what went wrong instead of a blank screen. Resets when `resetKey` (the route) changes. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey: string }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error) { console.error("Page crashed:", error); }
  componentDidUpdate(prev: { resetKey: string }) { if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null }); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="rounded-3xl border border-coral/40 bg-white p-8">
        <h2 className="text-lg font-bold">This page hit an error</h2>
        <p className="mt-2 text-sm text-ink-soft">The rest of the app still works. Details for debugging:</p>
        <pre className="mt-3 overflow-x-auto rounded-xl bg-slate-50 p-3 text-xs">{this.state.error.message}</pre>
        <button className="mt-4 rounded-full bg-ink px-4 py-2 text-sm font-semibold text-white" onClick={() => location.reload()}>Reload page</button>
      </div>
    );
  }
}
