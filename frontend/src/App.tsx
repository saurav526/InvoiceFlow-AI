import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LoginPage } from "./pages/LoginPage";

const Layout = lazy(() =>
  import("./components/Layout").then((m) => ({ default: m.Layout }))
);
const AdminPage = lazy(() =>
  import("./pages/AdminPage").then((m) => ({ default: m.AdminPage }))
);
const CopilotPage = lazy(() =>
  import("./pages/CopilotPage").then((m) => ({ default: m.CopilotPage }))
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const GSTR2BPage = lazy(() =>
  import("./pages/GSTR2BPage").then((m) => ({ default: m.GSTR2BPage }))
);
const InvoiceDetailPage = lazy(() =>
  import("./pages/InvoiceDetailPage").then((m) => ({ default: m.InvoiceDetailPage }))
);
const InvoicesPage = lazy(() =>
  import("./pages/InvoicesPage").then((m) => ({ default: m.InvoicesPage }))
);
const PaymentsPage = lazy(() =>
  import("./pages/PaymentsPage").then((m) => ({ default: m.PaymentsPage }))
);
const PurchaseOrdersPage = lazy(() =>
  import("./pages/PurchaseOrdersPage").then((m) => ({ default: m.PurchaseOrdersPage }))
);
const ReportsPage = lazy(() =>
  import("./pages/ReportsPage").then((m) => ({ default: m.ReportsPage }))
);
const ReviewQueuePage = lazy(() =>
  import("./pages/ReviewQueuePage").then((m) => ({ default: m.ReviewQueuePage }))
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage }))
);
const VendorsPage = lazy(() =>
  import("./pages/VendorsPage").then((m) => ({ default: m.VendorsPage }))
);

const PageLoader: React.FC = () => (
  <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
    Loading...
  </div>
);

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return <PageLoader />;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<PageLoader />}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route index element={<DashboardPage />} />
              <Route path="invoices" element={<InvoicesPage />} />
              <Route path="invoices/:id" element={<InvoiceDetailPage />} />
              <Route path="review-queue" element={<ReviewQueuePage />} />
              <Route path="review" element={<Navigate to="/review-queue" replace />} />
              <Route path="vendors" element={<VendorsPage />} />
              <Route path="purchase-orders" element={<PurchaseOrdersPage />} />
              <Route path="gstr2b" element={<GSTR2BPage />} />
              <Route path="payments" element={<PaymentsPage />} />
              <Route path="reports" element={<ReportsPage />} />
              <Route path="copilot" element={<CopilotPage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route path="admin" element={<AdminPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
