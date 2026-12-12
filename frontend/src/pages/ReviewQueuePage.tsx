import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowRight } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { InvoiceSummary } from "../types";
import { formatINR } from "../utils/currency";

export const ReviewQueuePage: React.FC = () => {
  const [items, setItems] = useState<InvoiceSummary[]>([]);
  const [activeLearning, setActiveLearning] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.listInvoices({ status: "review_required" }),
      api.getActiveLearning().catch(() => null),
    ])
      .then(([invs, al]) => {
        setItems(invs);
        setActiveLearning(al);
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Human Review Queue</h1>
        <p className="text-sm text-slate-500">
          Invoices flagged for low confidence, validation errors, or amount anomalies
        </p>
      </div>

      {activeLearning?.field_uncertainty?.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs font-semibold text-slate-700 uppercase mb-2">
            Active Learning — Least Certain & Most Corrected Fields
          </div>
          <div className="flex flex-wrap gap-2">
            {activeLearning.field_uncertainty.slice(0, 5).map((f: any) => (
              <span
                key={f.field_name}
                className="px-2.5 py-1 rounded-lg bg-slate-50 border text-xs text-slate-700"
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
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          All caught up! No invoices currently require human review.
        </div>
      ) : (
        <div className="grid gap-3">
          {items.map((inv) => (
            <Link
              key={inv.id}
              to={`/invoices/${inv.id}`}
              className="bg-white rounded-xl border border-slate-200 p-4 hover:border-indigo-300 transition flex items-center justify-between gap-4 shadow-sm"
            >
              <div className="flex items-center gap-3">
                <div className="h-9 w-9 rounded-lg bg-amber-50 flex items-center justify-center">
                  <AlertCircle className="h-5 w-5 text-amber-600" />
                </div>
                <div>
                  <div className="font-semibold text-slate-900 text-sm">
                    {inv.invoice_number || inv.original_filename} — {inv.vendor_name || "Unknown"}
                  </div>
                  <div className="text-xs text-slate-500">
                    GSTIN: {inv.vendor_gstin || "N/A"} • Total: {formatINR(inv.total_paise)} • Anomaly:{" "}
                    {inv.anomaly_score != null ? Number(inv.anomaly_score).toFixed(2) : "N/A"}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3">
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
