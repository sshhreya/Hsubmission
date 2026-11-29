import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "./lib/api";
import { StatusBadge } from "./components/ui";
import Customers from "./pages/Customers";

const wrap = (ui: JSX.Element) => <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>;
afterEach(() => vi.restoreAllMocks());

describe("api client", () => {
  it("turns error responses into ApiError with the server message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 404, json: async () => ({ detail: "Customer not found" }) }));
    await expect(api.get("/customers/9")).rejects.toMatchObject({ status: 404, message: "Customer not found" });
  });
  it("reports an unreachable backend", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("down")));
    await expect(api.get("/x")).rejects.toBeInstanceOf(ApiError);
  });
});

describe("components", () => {
  it("renders a readable status badge", () => { render(<StatusBadge status="pending_approval" />); expect(screen.getByText("pending approval")).toBeInTheDocument(); });
  it("lists customers from the API", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ total: 1, items: [{ id: 1, name: "Asha Rao", email: "a@x.com", phone: null, orders: 2, total_spent: 12000, lifetime_value: 12000, first_purchase: null, last_purchase: null, tags: ["vip"] }] }) }));
    render(wrap(<Customers />));
    expect(await screen.findByText("Asha Rao")).toBeInTheDocument(); expect(screen.getByText("vip")).toBeInTheDocument();
  });
  it("shows an error state with retry when the API fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({ detail: "boom" }) }));
    render(wrap(<Customers />));
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
    await waitFor(() => expect(screen.getByText("Retry")).toBeInTheDocument());
  });
  it("shows the empty state", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ total: 0, items: [] }) }));
    render(wrap(<Customers />)); expect(await screen.findByText("No customers found")).toBeInTheDocument();
  });
});
