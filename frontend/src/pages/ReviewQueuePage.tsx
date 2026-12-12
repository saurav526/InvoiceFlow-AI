import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { InvoiceSummary } from "../types";
import { formatINR } from "../utils/currency";

export const ReviewQueuePage: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [items, setItems] = useState<InvoiceSummary[]>([]);
  const [activeLearning, setActiveLearning] = useState<any>(null);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [loading, setLoading] = useState(true);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const loadQueue = useCallback(() => {
    Promise.all([
      api.listInvoices({ status: "review_required" }),
      api.getActiveLearning().catch(() => null),
    ])
      .then(([invs, al]) => {
        setItems(invs);
        setActiveLearning(al);
        setSelectedIdx(0);
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const canAct =
    user?.role === "owner" ||
    user?.role === "admin" ||
    user?.role === "accountant" ||
    user?.role === "approver";

  useEffect(() => {
    const onKeyDown = async (e: KeyboardEvent) => {
      if (
        document.activeElement?.tagName === "INPUT" ||
        document.activeElement?.tagName === "TEXTAREA" ||
        items.length === 0
      ) {
        return;
      }
      const key = e.key.toLowerCase();
      const current = items[selectedIdx];
      if (key === "j") {
        setSelectedIdx((i) => Math.min(items.length - 1, i + 1));
      } else if (key === "k") {
        setSelectedIdx((i) => Math.max(0, i - 1));
      } else if (key === "e" && current) {
        navigate(`/invoices/${current.id}`);
      } else if (key === "a" && current && canAct) {
        await api.approveInvoice(current.id, "Approved via keyboard shortcut (A)");
        setActionMsg(`Approved ${current.invoice_number || current.original_filename}`);
        loadQueue();
      } else if (key === "r" && current && canAct) {
        await api.rejectInvoice(current.id, "Rejected via keyboard shortcut (R)");
        setActionMsg(`Rejected ${current.invoice_number || current.original_filename}`);
        loadQueue();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [items, selectedIdx, canAct, navigate, loadQueue]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Human Review Queue</h1>
          <p className="text-sm text-slate-500">
            Invoices flagged for low confidence, validation errors, or amount anomalies
          </p>
        </div>
        <div className="text-xs text-slate-500 flex items-center gap-2">
          <span>Shortcuts:</span>
          <kbd className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">J</kbd>/
          <kbd className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">K</kbd> Move
          <kbd className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">A</kbd> Approve
          <kbd className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">R</kbd> Reject
          <kbd className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">E</kbd> Edit
        </div>
      </div>

      {actionMsg && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
          {actionMsg}
        </div>
      )}

      {activeLearning?.field_uncertainty?.length > 0 && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 shadow-sm">
          <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 uppercase mb-2">
            Active Learning — Least Certain & Most Corrected Fields
          </div>
          <div className="flex flex-wrap gap-2">
            {activeLearning.field_uncertainty.slice(0, 5).map((f: any) => (
              <span
                key={f.field_name}
                className="px-2.5 py-1 rounded-lg bg-slate-50 dark:bg-slate-800 border dark:border-slate-700 text-xs text-slate-700 dark:text-slate-200"
              >
                <strong>{f.field_name}</strong>: {Math.round(f.avg_confidence * 100)}% avg conf •{" "}
                {f.correction_count} edits
              </span>
            ))}
          </div>
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-500">Loading review queue...</div>
      ) : items.length === 0 ? (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-10 text-center text-sm text-slate-500">
          All caught up! No invoices currently require human review.
        </div>
      ) : (
        <div className="grid gap-3">
          {items.map((inv, idx) => (
            <Link
              key={inv.id}
              to={`/invoices/${inv.id}`}
              className={`bg-white dark:bg-slate-900 rounded-xl border p-4 transition flex items-center justify-between gap-4 shadow-sm ${
                idx === selectedIdx
                  ? "border-indigo-500 ring-2 ring-indigo-500/30"
                  : "border-slate-200 dark:border-slate-800 hover:border-indigo-300"
              }`}
            >
              <div className="flex items-center gap-3 min-w-0">
                <div className="h-9 w-9 rounded-lg bg-amber-50 flex items-center justify-center shrink-0">
                  <AlertCircle className="h-5 w-5 text-amber-600" />
                </div>
                <div className="min-w-0">
                  <div className="font-semibold text-slate-900 dark:text-white text-sm truncate">
                    {inv.invoice_number || inv.original_filename} — {inv.vendor_name || "Unknown"}
                  </div>
                  <div className="text-xs text-slate-500 truncate">
                    GSTIN: {inv.vendor_gstin || "N/A"} • Total: {formatINR(inv.total_paise)} • Anomaly:{" "}
                    {inv.anomaly_score != null ? Number(inv.anomaly_score).toFixed(2) : "N/A"}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3 shrink-0">
                <StatusBadge status={inv.status} />
                <ArrowRight className="h-4 w-4 text-slate-400" />
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
};
