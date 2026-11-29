import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";

const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => body });
const DASH = { total: 0, items: [], empty: true, metrics: {}, segments: [], revenue_series: [], recent_orders: [], top_customers: [], workflow_activity: [], activity: [], sync: { status: "disconnected" } };
const mount = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={["/"]}><App /></MemoryRouter></QueryClientProvider>);
const mockFetch = (chat: () => unknown, configured = true) => vi.stubGlobal("fetch", vi.fn(async (url: string) =>
  url.includes("/assistant/status") ? ok({ provider: "Groq", configured, model: "grok-test" }) : url.includes("/assistant/chat") ? chat() : ok(DASH)));
beforeEach(() => { Element.prototype.scrollIntoView = () => {}; });
afterEach(() => vi.unstubAllGlobals());

it("opens the AI page from the sidebar and shows the prompt suggestions", async () => {
  mockFetch(() => ok({ reply: "" }));
  mount();
  await userEvent.click(await screen.findByRole("link", { name: /AI Assistant/ }));
  expect(await screen.findByText("Show my highest-value customers.")).toBeInTheDocument();
});

it("warns when the Groq key is missing", async () => {
  mockFetch(() => ok({ reply: "" }), false);
  mount(); await userEvent.click(await screen.findByRole("link", { name: /AI Assistant/ }));
  expect(await screen.findByRole("status")).toHaveTextContent("GROQ_API_KEY");
});

it("renders tool activity, cards and a pending confirmation without crashing", async () => {
  mockFetch(() => ok({ reply: "Found 1 customer and saved a draft.", pending_actions: [{ tool: "add_tag", args: { customer_id: 1, tag: "win-back" } }], tool_events: [
    { tool: "search_customers", args: {}, status: "ok", data: { customers: [{ id: 1, name: "Asha Rao", total_spent: 15000, orders: 2 }] } },
    { tool: "draft_email", args: {}, status: "ok", data: { subject: "We miss you", body: "Hi Asha" } },
    { tool: "save_for_approval", args: {}, status: "ok", data: { communication_id: 7, customer_id: 1 } },
    { tool: "add_tag", args: {}, status: "needs_confirmation", data: {} },
    { tool: "get_customer_history", args: {}, status: "error", data: { error: "Customer not found" } }] }));
  mount(); await userEvent.click(await screen.findByRole("link", { name: /AI Assistant/ }));
  await userEvent.type(await screen.findByLabelText("Message Pulse AI"), "win back{enter}");
  expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
  expect(screen.getByText(/Draft #7/)).toBeInTheDocument(); expect(screen.getByText("Customer not found")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Confirm/ })).toBeInTheDocument();
});

it("survives malformed replies and shows server errors", async () => {
  mockFetch(() => ok({}));  // no reply / events fields at all
  mount(); await userEvent.click(await screen.findByRole("link", { name: /AI Assistant/ }));
  await userEvent.type(await screen.findByLabelText("Message Pulse AI"), "hi{enter}");
  await waitFor(() => expect(screen.getByLabelText("Message Pulse AI")).toBeInTheDocument());
  mockFetch(() => ({ ok: false, status: 502, json: async () => ({ detail: "Groq rejected the API key. Check GROQ_API_KEY." }) }));
  await userEvent.type(screen.getByLabelText("Message Pulse AI"), "again{enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Groq rejected");
});
