import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  Check,
  Download,
  Edit3,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { InvoiceDetail } from "../types";

function confidenceColor(score?: number): string {
  if (score == null) return "bg-slate-100 text-slate-600";
  if (score >= 0.85) return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (score >= 0.7) return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-rose-50 text-rose-700 border-rose-200";
}

export const InvoiceDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState<Record<string, string | number>>({});
  const [busy, setBusy] = useState(false);

  const load = async () => {
    if (!id) return;
    const detail = await api.getInvoice(Number(id));
    setInvoice(detail);
    setEditForm({
      vendor_name: detail.vendor_name || "",
      vendor_gstin: detail.vendor_gstin || "",
      invoice_number: detail.invoice_number || "",
      invoice_date: detail.invoice_date || "",
      subtotal: detail.subtotal ?? 0,
      cgst: detail.cgst ?? 0,
      sgst: detail.sgst ?? 0,
      igst: detail.igst ?? 0,
      total: detail.total ?? 0,
    });
  };

  useEffect(() => {
    load();
    if (!id) return;
    let revoked = false;
    let createdUrl: string | null = null;
    api.fetchInvoiceFileBlobUrl(Number(id)).then((url) => {
      if (revoked) {
        URL.revokeObjectURL(url);
      } else {
        createdUrl = url;
        setFileUrl(url);
      }
    });
    return () => {
      revoked = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [id]);

  if (!invoice) {
    return <div className="text-sm text-slate-500">Loading invoice detail...</div>;
  }

  const canAct = user?.role === "admin" || user?.role === "accountant";
  const confidences = invoice.extracted_data?.confidences || {};

  const handleApprove = async () => {
    setBusy(true);
    try {
      const updated = await api.approveInvoice(invoice.id, "Approved via UI");
      setInvoice(updated);
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    setBusy(true);
    try {
      const updated = await api.rejectInvoice(invoice.id, "Rejected via UI");
      setInvoice(updated);
    } finally {
      setBusy(false);
    }
  };

  const handleSaveEdit = async () => {
    setBusy(true);
    try {
      const updated = await api.editInvoice(invoice.id, {
        ...editForm,
        subtotal: Number(editForm.subtotal),
        cgst: Number(editForm.cgst),
        sgst: Number(editForm.sgst),
        igst: Number(editForm.igst),
        total: Number(editForm.total),
      });
      setInvoice(updated);
      setEditing(false);
    } finally {
      setBusy(false);
    }
  };

  const handleRetry = async () => {
    setBusy(true);
    try {
      await api.retryInvoice(invoice.id);
      setTimeout(load, 1500);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold text-slate-900">
            {invoice.invoice_number || invoice.original_filename}
          </h1>
          <StatusBadge status={invoice.status} />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {invoice.export_path && (
            <button
              onClick={() => api.downloadExportXml(invoice.id)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-indigo-200 bg-indigo-50 text-indigo-700 text-xs font-semibold hover:bg-indigo-100"
            >
              <Download className="h-3.5 w-3.5" />
              Tally XML
            </button>
          )}
          {canAct && invoice.status === "failed" && (
            <button
              onClick={handleRetry}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 text-white text-xs font-semibold"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          )}
          {canAct && (
            <>
              <button
                onClick={() => setEditing(!editing)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-semibold hover:bg-slate-50"
              >
                <Edit3 className="h-3.5 w-3.5" />
                {editing ? "Cancel Edit" : "Edit"}
              </button>
              <button
                onClick={handleReject}
                disabled={busy}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold"
              >
                <X className="h-3.5 w-3.5" />
                Reject
              </button>
              <button
                onClick={handleApprove}
                disabled={busy}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
              >
                <Check className="h-3.5 w-3.5" />
                Approve & Export
              </button>
            </>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: Original Document */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm h-[760px] flex flex-col">
          <div className="text-xs font-semibold text-slate-500 uppercase mb-2">
            Original Document ({invoice.original_filename})
          </div>
          {fileUrl ? (
            invoice.mime_type === "application/pdf" ? (
              <iframe src={fileUrl} title="Invoice PDF" className="w-full flex-1 rounded-lg border" />
            ) : (
              <img
                src={fileUrl}
                alt="Invoice"
                className="w-full flex-1 object-contain rounded-lg border bg-slate-50"
              />
            )
          ) : (
            <div className="flex-1 flex items-center justify-center text-sm text-slate-400">
              Loading document preview...
            </div>
          )}
        </div>

        {/* Right: Extracted Fields, Validations, Anomaly & Agent Trace */}
        <div className="space-y-5">
          {/* Extracted Fields */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide">
                Extracted Fields & Confidence
              </h2>
              {editing && (
                <button
                  onClick={handleSaveEdit}
                  disabled={busy}
                  className="px-3 py-1 rounded-md bg-indigo-600 text-white text-xs font-semibold"
                >
                  Save Changes
                </button>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 text-sm">
              {[
                { key: "vendor_name", label: "Vendor Name", val: invoice.vendor_name },
                { key: "vendor_gstin", label: "Vendor GSTIN", val: invoice.vendor_gstin },
                { key: "invoice_number", label: "Invoice #", val: invoice.invoice_number },
                { key: "invoice_date", label: "Invoice Date", val: invoice.invoice_date },
                { key: "subtotal", label: "Subtotal", val: invoice.subtotal },
                { key: "cgst", label: "CGST", val: invoice.cgst },
                { key: "sgst", label: "SGST", val: invoice.sgst },
                { key: "igst", label: "IGST", val: invoice.igst },
                { key: "total", label: "Total (INR)", val: invoice.total },
              ].map((f) => {
                const conf = confidences[f.key];
                return (
                  <div key={f.key} className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                    <div className="flex items-center justify-between text-xs text-slate-500 mb-1">
                      <span>{f.label}</span>
                      {conf != null && (
                        <span
                          className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${confidenceColor(
                            conf
                          )}`}
                        >
                          {Math.round(conf * 100)}%
                        </span>
                      )}
                    </div>
                    {editing ? (
                      <input
                        value={editForm[f.key] ?? ""}
                        onChange={(e) =>
                          setEditForm((prev) => ({ ...prev, [f.key]: e.target.value }))
                        }
                        className="w-full px-2 py-1 text-xs border border-slate-300 rounded bg-white"
                      />
                    ) : (
                      <div className="font-medium text-slate-900 truncate">
                        {f.val != null ? String(f.val) : "—"}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Decision & Validation */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide">
              Validation & Anomaly Check
            </h2>
            {invoice.validation_results && (
              <div className="space-y-2 text-xs">
                <div className="flex items-center gap-2">
                  {invoice.validation_results.all_passed ? (
                    <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <ShieldAlert className="h-4 w-4 text-rose-600" />
                  )}
                  <span className="font-semibold">
                    {invoice.validation_results.all_passed
                      ? "All deterministic checks passed"
                      : "Deterministic validation issues found"}
                  </span>
                </div>
                <div className="text-slate-600">{invoice.validation_results.gstin_message}</div>
                {invoice.validation_results.arithmetic_errors.map((e, i) => (
                  <div key={i} className="text-rose-600">
                    • {e}
                  </div>
                ))}
                {invoice.validation_results.duplicate_reasons.map((e, i) => (
                  <div key={i} className="text-rose-600">
                    • {e}
                  </div>
                ))}
                {invoice.validation_results.date_errors.map((e, i) => (
                  <div key={i} className="text-rose-600">
                    • {e}
                  </div>
                ))}
              </div>
            )}

            {invoice.anomaly_score != null && (
              <div className="pt-2 border-t border-slate-100 text-xs">
                <div className="font-semibold text-slate-800">
                  Anomaly Score: {invoice.anomaly_score.toFixed(2)}
                </div>
                <p className="text-slate-600 mt-0.5">{invoice.anomaly_explanation}</p>
              </div>
            )}

            {invoice.decision_reasons && invoice.decision_reasons.length > 0 && (
              <div className="pt-2 border-t border-slate-100 text-xs">
                <div className="font-semibold text-slate-800 mb-1">Decision Reasons</div>
                <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
                  {invoice.decision_reasons.map((r, idx) => (
                    <li key={idx}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Agent Trace Timeline */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide mb-3">
              Agent Execution Trace
            </h2>
            <div className="space-y-3">
              {invoice.audit_logs.map((log) => (
                <div
                  key={log.id}
                  className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs"
                >
                  <div className="flex items-center justify-between font-semibold text-slate-800">
                    <span className="uppercase">{log.node_name}</span>
                    <span className="text-slate-500 font-normal">
                      {log.latency_ms.toFixed(0)} ms • {log.token_count} tok • $
                      {log.cost_usd.toFixed(5)}
                    </span>
                  </div>
                  {log.outputs && (
                    <pre className="mt-1.5 text-[11px] text-slate-600 overflow-x-auto">
                      {JSON.stringify(log.outputs, null, 2)}
                    </pre>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
