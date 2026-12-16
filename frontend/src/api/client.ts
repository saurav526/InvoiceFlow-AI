import type {
  DashboardAnalytics,
  InvoiceDetail,
  InvoiceSummary,
  SystemSettings,
  User,
} from "../types";

const API_BASE = import.meta.env.VITE_API_BASE || "/api";

export function getToken(): string | null {
  return localStorage.getItem("invoiceflow_token");
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem("invoiceflow_token", token);
  } else {
    localStorage.removeItem("invoiceflow_token");
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = 45000
): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      signal: init.signal ?? controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error("Request timed out. The server may be waking up—please try again.");
    }
    throw err;
  } finally {
    window.clearTimeout(timer);
  }
  if (!resp.ok) {
    const errBody = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(errBody.detail || `Request failed (${resp.status})`);
  }
  if (resp.status === 204) {
    return undefined as T;
  }
  return resp.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; token_type: string; user?: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  signup: (payload: {
    email: string;
    password: string;
    full_name: string;
    organization_name: string;
  }) =>
    request<{ access_token: string; token_type: string; user?: User }>("/auth/signup", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),

  googleConfig: () => request<{ enabled: boolean; client_id: string | null }>("/auth/google/config"),

  googleLogin: (id_token: string, organization_name?: string) =>
    request<{ access_token: string; token_type: string; user?: User }>("/auth/google", {
      method: "POST",
      body: JSON.stringify({ id_token, organization_name }),
    }),

  me: () => request<User>("/auth/me"),

  getDashboard: () => request<DashboardAnalytics>("/analytics/dashboard"),
  getCashFlow: () => request<any>("/analytics/cash-flow"),
  getCostAnalytics: () => request<any>("/analytics/costs"),
  getActiveLearning: () => request<any>("/analytics/active-learning"),
  getGSTR2B: () => request<any>("/compliance/gstr2b"),
  uploadGSTR2B: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<any>("/compliance/gstr2b/upload", { method: "POST", body: form });
  },
  syncGSTR2B: (return_period: string, gstin?: string) =>
    request<any>("/compliance/gstr2b/sync", {
      method: "POST",
      body: JSON.stringify({ return_period, ...(gstin ? { gstin } : {}) }),
    }),
  verifyGstin: (gstin: string) =>
    request<any>(`/compliance/gstin/${encodeURIComponent(gstin)}/verify`),
  verifyEinvoice: (payload: {
    irn: string;
    invoice_id?: number;
    vendor_gstin?: string;
    invoice_number?: string;
  }) =>
    request<any>("/compliance/einvoice/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listVendors: () => request<any[]>("/vendors"),
  createVendor: (payload: { name: string; gstin: string; email?: string; category?: string }) =>
    request<any>("/vendors", { method: "POST", body: JSON.stringify(payload) }),

  listPurchaseOrders: () => request<any[]>("/purchase-orders"),
  createPurchaseOrder: (payload: { po_number: string; vendor_id: number; expected_amount: number }) =>
    request<any>("/purchase-orders", { method: "POST", body: JSON.stringify(payload) }),

  listGoodsReceipts: () => request<any[]>("/goods-receipts"),
  createGoodsReceipt: (payload: { grn_number: string; po_id: number; received_amount: number; received_date: string }) =>
    request<any>("/goods-receipts", { method: "POST", body: JSON.stringify(payload) }),

  getBillingPlans: () => request<any[]>("/billing/plans"),
  getBillingInvoices: () => request<any[]>("/billing/invoices"),
  getBillingUsage: () => request<any>("/billing/usage"),
  checkoutPlan: (plan: string, provider = "razorpay") =>
    request<any>("/billing/checkout", { method: "POST", body: JSON.stringify({ plan, provider }) }),

  zohoAuthorize: () => request<{ authorize_url: string }>("/integrations/zoho/authorize"),
  testTallyHttp: (tally_url?: string) =>
    request<any>("/integrations/tally/test", { method: "POST", body: JSON.stringify({ tally_url }) }),

  listOrgs: () => request<any[]>("/admin/organizations"),
  listOrgUsers: () => request<any[]>("/admin/users"),
  createOrgUser: (payload: { email: string; password: string; full_name: string; role: string }) =>
    request<any>("/admin/users", { method: "POST", body: JSON.stringify(payload) }),
  listUserActivity: () => request<any[]>("/admin/activity"),
  verifyAuditChain: () => request<{ valid: boolean; checked_or_failed_id: number; message: string }>("/audit-logs/verify"),

  listPayables: () => request<any[]>("/payments/pending"),
  downloadNeftCsv: async (invoice_ids: number[] = []): Promise<void> => {
    const token = getToken();
    const resp = await fetch(`${API_BASE}/payments/batch/csv`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ invoice_ids }),
    });
    if (!resp.ok) throw new Error("Failed to generate NEFT CSV");
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "neft_rtgs_payment_batch.csv";
    a.click();
    URL.revokeObjectURL(url);
  },
  generateUpiBatch: (invoice_ids: number[] = []) =>
    request<any[]>("/payments/batch/upi", {
      method: "POST",
      body: JSON.stringify({ invoice_ids }),
    }),

  askCopilot: (
    question: string,
    history: Array<{ role: "user" | "assistant"; content: string }> = []
  ) =>
    request<{ answer: string; sql: string; rows: any[] }>("/copilot/ask", {
      method: "POST",
      body: JSON.stringify({ question, history }),
    }),

  downloadReport: async (report_type: string, format: "csv" | "pdf"): Promise<void> => {
    const token = getToken();
    const resp = await fetch(`${API_BASE}/reports/export?report_type=${report_type}&format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to download report");
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${report_type}.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  },

  listInvoices: (params?: { status?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<InvoiceSummary[]>(`/invoices${suffix}`);
  },

  getInvoice: (id: number) => request<InvoiceDetail>(`/invoices/${id}`),

  uploadInvoice: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<InvoiceSummary>("/invoices/upload", {
      method: "POST",
      body: form,
    });
  },

  approveInvoice: (id: number, comment?: string) =>
    request<InvoiceDetail>(`/invoices/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),

  rejectInvoice: (id: number, comment?: string) =>
    request<InvoiceDetail>(`/invoices/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),

  editInvoice: (id: number, updates: Record<string, unknown>) =>
    request<InvoiceDetail>(`/invoices/${id}`, {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),

  retryInvoice: (id: number) =>
    request<InvoiceSummary>(`/invoices/${id}/retry`, {
      method: "POST",
    }),
  getInvoiceSummary: (id: number) =>
    request<{ english: string; hindi: string }>(`/invoices/${id}/summary`, {
      method: "POST",
    }),

  fetchInvoiceFileBlobUrl: async (id: number): Promise<string> => {
    const token = getToken();
    const resp = await fetch(`${API_BASE}/invoices/${id}/file`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to load invoice document");
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  },

  downloadExportXml: async (id: number, filename = `tally_${id}.xml`): Promise<void> => {
    const token = getToken();
    const resp = await fetch(`${API_BASE}/exports/${id}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to download Tally XML");
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },

  getSettings: () => request<SystemSettings>("/settings"),

  updateSettings: (updates: Partial<SystemSettings>) =>
    request<SystemSettings>("/settings", {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),
};
