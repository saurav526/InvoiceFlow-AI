import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, Search, UploadCloud } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { InvoiceSummary } from "../types";

const STATUS_OPTIONS = [
  "",
  "received",
  "processing",
  "review_required",
  "approved",
  "exported",
  "rejected",
  "failed",
];

export const InvoicesPage: React.FC = () => {
  const { user } = useAuth();
  const [invoices, setInvoices] = useState<InvoiceSummary[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);

  const fetchInvoices = () => {
    setLoading(true);
    api
      .listInvoices({
        status: statusFilter || undefined,
        search: search || undefined,
      })
      .then(setInvoices)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchInvoices();
  }, [statusFilter]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await api.uploadInvoice(file);
      fetchInvoices();
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Invoices</h1>
          <p className="text-sm text-slate-500">
            All uploaded GST invoices and their autonomous processing status
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={fetchInvoices}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          {user?.role !== "viewer" && (
            <label className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium cursor-pointer transition">
              <UploadCloud className="h-4 w-4" />
              {uploading ? "Uploading..." : "Upload"}
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                onChange={handleUpload}
                className="hidden"
              />
            </label>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 bg-white p-3.5 rounded-xl border border-slate-200">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search vendor, GSTIN, invoice #..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && fetchInvoices()}
            className="w-full pl-9 pr-3 py-1.5 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-1.5 text-sm border border-slate-200 rounded-lg bg-white"
        >
          {STATUS_OPTIONS.map((s) => (
            <option key={s} value={s}>
              {s ? s.replace("_", " ").toUpperCase() : "ALL STATUSES"}
            </option>
          ))}
        </select>
        <button
          onClick={fetchInvoices}
          className="px-3.5 py-1.5 rounded-lg bg-slate-900 text-white text-sm font-medium"
        >
          Filter
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
        <table className="w-full text-left border-collapse">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-500 uppercase">
            <tr>
              <th className="py-3 px-4">Invoice #</th>
              <th className="py-3 px-4">Vendor</th>
              <th className="py-3 px-4">GSTIN</th>
              <th className="py-3 px-4">Date</th>
              <th className="py-3 px-4 text-right">Total</th>
              <th className="py-3 px-4">Anomaly</th>
              <th className="py-3 px-4">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 text-sm">
            {loading ? (
              <tr>
                <td colSpan={7} className="py-8 text-center text-slate-400">
                  Loading invoices...
                </td>
              </tr>
            ) : invoices.length === 0 ? (
              <tr>
                <td colSpan={7} className="py-8 text-center text-slate-400">
                  No invoices match the current filter.
                </td>
              </tr>
            ) : (
              invoices.map((inv) => (
                <tr key={inv.id} className="hover:bg-slate-50 transition">
                  <td className="py-3 px-4 font-medium">
                    <Link
                      to={`/invoices/${inv.id}`}
                      className="text-indigo-600 hover:underline"
                    >
                      {inv.invoice_number || inv.original_filename}
                    </Link>
                  </td>
                  <td className="py-3 px-4 text-slate-700">{inv.vendor_name || "—"}</td>
                  <td className="py-3 px-4 font-mono text-xs text-slate-600">
                    {inv.vendor_gstin || "—"}
                  </td>
                  <td className="py-3 px-4 text-slate-600">{inv.invoice_date || "—"}</td>
                  <td className="py-3 px-4 text-right font-medium text-slate-900">
                    {inv.total != null
                      ? `₹${inv.total.toLocaleString("en-IN", { minimumFractionDigits: 2 })}`
                      : "—"}
                  </td>
                  <td className="py-3 px-4">
                    {inv.anomaly_score != null ? (
                      <span
                        className={`text-xs font-semibold ${
                          inv.anomaly_score > 0.65 ? "text-rose-600" : "text-emerald-600"
                        }`}
                      >
                        {inv.anomaly_score.toFixed(2)}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="py-3 px-4">
                    <StatusBadge status={inv.status} />
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
