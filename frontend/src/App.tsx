import { Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import Assistant from "./pages/Assistant";
import Communications from "./pages/Communications";
import CustomerDetail from "./pages/CustomerDetail";
import Customers from "./pages/Customers";
import Integrations from "./pages/Integrations";
import Orders, { OrderDetail } from "./pages/Orders";
import Overview from "./pages/Overview";
import SettingsPage from "./pages/Settings";
import Workflows from "./pages/Workflows";

export default function App() {
  return (
    <Routes><Route element={<AppLayout />}>
      <Route index element={<Overview />} />
      <Route path="customers" element={<Customers />} /><Route path="customers/:id" element={<CustomerDetail />} />
      <Route path="orders" element={<Orders />} /><Route path="orders/:id" element={<OrderDetail />} />
      <Route path="workflows" element={<Workflows />} /><Route path="communications" element={<Communications />} />
      <Route path="assistant" element={<Assistant />} /><Route path="integrations" element={<Integrations />} />
      <Route path="settings" element={<SettingsPage />} />
      <Route path="*" element={<p className="p-10 text-center text-ink-soft">Page not found.</p>} />
    </Route></Routes>
  );
}
