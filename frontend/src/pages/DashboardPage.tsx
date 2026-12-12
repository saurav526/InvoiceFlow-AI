import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  FileCheck2,
  IndianRupee,
  UploadCloud,
} from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DashboardAnalytics } from "../types";
import { formatINR, formatINRCompact } from "../utils/currency";

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardAnalytics | null>(null);
  const [cashFlow, setCashFlow] = useState<any>(null);
  const [costs, setCosts] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const loadDashboard = () => {
    Promise.all([api.getDashboard(), api.getCashFlow(), api.getCostAnalytics()])
      .then(([d, cf, c]) => {
        setData(d);
        setCashFlow(cf);
        setCosts(c);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    try {
      const inv = await api.uploadInvoice(file);
      setUploadMsg(`Uploaded "${inv.original_filename}" (#${inv.id}) — processing started.`);
      setTimeout(loadDashboard, 1500);
    } catch (err) {
      setUploadMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  if (loading) {
    return <div className="text-sm text-slate-500">Loading dashboard metrics...</div>;
  }

  const maxSpend = Math.max(...(data?.spend_by_vendor.map((v) => v.total_spend_paise) || [1]), 1);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Operations Dashboard</h1>
          <p className="text-sm text-slate-500">
            Real-time overview of agentic GST invoice processing and anomaly detection
          </p>
        </div>

        {user?.role !== "viewer" && (
          <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium cursor-pointer transition shadow-sm">
            <UploadCloud className="h-4 w-4" />
            {uploading ? "Uploading..." : "Upload Invoice (PDF/IMG)"}
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg"
              onChange={handleUpload}
              disabled={uploading}
              className="hidden"
            />
          </label>
        )}
      </div>

      {uploadMsg && (
        <div className="p-3.5 rounded-lg bg-indigo-50 border border-indigo-200 text-sm text-indigo-800 flex items-center justify-between">
          <span>{uploadMsg}</span>
          <Link to="/invoices" className="font-semibold underline">
            View Invoices
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium uppercase">
            <span>Invoices Processed</span>
            <FileCheck2 className="h-4 w-4 text-indigo-600" />
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-900">
            {data?.processed_invoices ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data?.total_invoices ?? 0} total uploaded
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium uppercase">
            <span>Auto-Approval Rate</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-3xl font-bold text-emerald-600">
            {data?.auto_approval_rate ?? 0}%
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data?.auto_approved_count ?? 0} straight-through
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium uppercase">
            <span>₹ Saved Est.</span>
            <Clock className="h-4 w-4 text-blue-600" />
          </div>
          <div className="mt-2 text-3xl font-bold text-slate-900">
            {formatINRCompact(data?.inr_saved_estimate_paise ?? 0)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data?.hours_saved_estimate ?? 0}h saved ({formatINR(data?.inr_saved_estimate_paise ?? 0)})
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium uppercase">
            <span>Errors Caught</span>
            <AlertTriangle className="h-4 w-4 text-amber-600" />
          </div>
          <div className="mt-2 text-3xl font-bold text-amber-600">
            {data?.errors_caught ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data?.review_required_count ?? 0} awaiting review • ITC Risk:{" "}
            {formatINRCompact(data?.itc_at_risk_paise ?? 0)}
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between mb-5">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Spend by Vendor</h2>
            <p className="text-xs text-slate-500">
              Approved & pending spend across top Indian GST vendors
            </p>
          </div>
          <div className="flex items-center gap-1 text-sm font-semibold text-slate-700" title={formatINR(data?.total_spend_paise ?? 0)}>
            <IndianRupee className="h-4 w-4" />
            {formatINRCompact(data?.total_spend_paise ?? 0)} ({formatINR(data?.total_spend_paise ?? 0)})
          </div>
        </div>

        {data && data.spend_by_vendor.length > 0 ? (
          <div className="space-y-3.5">
            {data.spend_by_vendor.map((v) => {
              const pct = Math.max(4, Math.round((v.total_spend_paise / maxSpend) * 100));
              return (
                <div key={v.vendor_name} className="space-y-1">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-700 truncate max-w-xs">{v.vendor_name}</span>
                    <span className="text-slate-600">
                      {formatINR(v.total_spend_paise)} ({v.invoice_count} inv)
                    </span>
                  </div>
                  <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-indigo-600 rounded-full transition-all"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-sm text-slate-400 py-8 text-center">
            No processed vendor spend data yet. Upload an invoice or run the seed script.
          </div>
        )}
      </div>

      {/* Cash-Flow Forecast & LLM Cost Observability */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900 mb-1">
            8-Week Cash-Flow Payables Forecast
          </h2>
          <p className="text-xs text-slate-500 mb-4">
            Upcoming weekly payables & crunch risk ({cashFlow?.crunch_weeks?.length ?? 0} crunch weeks)
          </p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={cashFlow?.weekly_forecast || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="week" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="projected_payables" fill="#4f46e5" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">LLM Cost & Latency</h2>
              <p className="text-xs text-slate-500">Per-invoice cost and node execution telemetry</p>
            </div>
            <Cpu className="h-5 w-5 text-indigo-600" />
          </div>
          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="p-3 rounded-lg bg-slate-50">
              <div className="text-xs text-slate-500">Total Cost (₹)</div>
              <div className="text-lg font-bold text-slate-900">
                ₹{(costs?.total_cost_inr ?? 0).toFixed(4)}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50">
              <div className="text-xs text-slate-500">Cost / Invoice</div>
              <div className="text-lg font-bold text-slate-900">
                ₹{(costs?.avg_cost_per_invoice_inr ?? 0).toFixed(4)}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50">
              <div className="text-xs text-slate-500">Tokens</div>
              <div className="text-lg font-bold text-slate-900">{costs?.total_tokens ?? 0}</div>
            </div>
          </div>
          <div className="space-y-1.5 text-xs">
            {(costs?.latency_by_node || []).map((n: any) => (
              <div key={n.node_name} className="flex justify-between py-1 border-b border-slate-100">
                <span className="uppercase font-medium text-slate-700">{n.node_name}</span>
                <span className="text-slate-500">{n.avg_latency_ms} ms avg</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
