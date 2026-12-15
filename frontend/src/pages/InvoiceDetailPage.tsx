import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  Check,
  Download,
  Edit3,
  Languages,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { InvoiceDetail } from "../types";
import { formatINR } from "../utils/currency";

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
  const [activeField, setActiveField] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionBanner, setActionBanner] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);
  const [summary, setSummary] = useState<{ english: string; hindi: string } | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [summaryLang, setSummaryLang] = useState<"both" | "en" | "hi">("both");

  const loadSummary = async (invoiceId: number) => {
    setSummaryLoading(true);
    setSummaryError(null);
    try {
      const res = await api.getInvoiceSummary(invoiceId);
      setSummary(res);
    } catch (err) {
      setSummaryError(err instanceof Error ? err.message : "Failed to generate AI summary");
    } finally {
      setSummaryLoading(false);
    }
  };

  const load = async () => {
    if (!id) return;
    const detail = await api.getInvoice(Number(id));
    setInvoice(detail);
    if (detail.status !== "received" && detail.status !== "processing") {
      loadSummary(detail.id);
    }
    setEditForm({
      vendor_name: detail.vendor_name || "",
      vendor_gstin: detail.vendor_gstin || "",
      invoice_number: detail.invoice_number || "",
      invoice_date: detail.invoice_date || "",
      subtotal_paise: detail.subtotal_paise ?? 0,
      cgst_paise: detail.cgst_paise ?? 0,
      sgst_paise: detail.sgst_paise ?? 0,
      igst_paise: detail.igst_paise ?? 0,
      total_paise: detail.total_paise ?? 0,
    });
  };

  useEffect(() => {
    load();
    if (!id) return;
    let revoked = false;
    let createdUrl: string | null = null;
    api
      .fetchInvoiceFileBlobUrl(Number(id))
      .then((url) => {
        if (revoked) {
          URL.revokeObjectURL(url);
        } else {
          createdUrl = url;
          setFileUrl(url);
        }
      })
      .catch(() => {
        if (!revoked) setFileUrl(null);
      });
    return () => {
      revoked = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [id]);

  if (!invoice) {
    return <div className="text-sm text-slate-500">Loading invoice detail...</div>;
  }

  const canAct =
    user?.role === "owner" ||
    user?.role === "admin" ||
    user?.role === "accountant" ||
    user?.role === "approver";
  const confidences = invoice.extracted_data?.confidences || {};

  const handleApprove = async () => {
    setBusy(true);
    setActionBanner(null);
    try {
      const updated = await api.approveInvoice(invoice.id, "Approved via UI");
      setInvoice(updated);
      const exportName = updated.export_path?.split("/").pop() || "Tally XML";
      setActionBanner({
        type: "success",
        text: `Invoice approved and exported (${exportName}). You can download the Tally XML below or above.`,
      });
    } catch (err) {
      setActionBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Approve & Export failed",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    setBusy(true);
    setActionBanner(null);
    try {
      const updated = await api.rejectInvoice(invoice.id, "Rejected via UI");
      setInvoice(updated);
      setActionBanner({
        type: "success",
        text: "Invoice rejected and moved out of the approval queue.",
      });
    } catch (err) {
      setActionBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Reject failed",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveEdit = async () => {
    setBusy(true);
    setActionBanner(null);
    try {
      const updated = await api.editInvoice(invoice.id, {
        ...editForm,
        subtotal_paise: Number(editForm.subtotal_paise),
        cgst_paise: Number(editForm.cgst_paise),
        sgst_paise: Number(editForm.sgst_paise),
        igst_paise: Number(editForm.igst_paise),
        total_paise: Number(editForm.total_paise),
      });
      setInvoice(updated);
      setEditing(false);
      setActionBanner({
        type: "success",
        text: "Changes saved and deterministic validations re-run.",
      });
    } catch (err) {
      setActionBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to save changes",
      });
    } finally {
      setBusy(false);
    }
  };

  const handleDownloadXml = async () => {
    setActionBanner(null);
    try {
      await api.downloadExportXml(invoice.id);
    } catch (err) {
      setActionBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to download Tally XML",
      });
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
              onClick={handleDownloadXml}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-indigo-200 bg-indigo-50 text-indigo-700 text-xs font-semibold hover:bg-indigo-100"
            >
              <Download className="h-3.5 w-3.5" />
              Download Tally XML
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
              {invoice.status !== "rejected" && (
                <button
                  onClick={handleReject}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold disabled:opacity-50"
                >
                  <X className="h-3.5 w-3.5" />
                  {busy ? "Working..." : "Reject"}
                </button>
              )}
              {invoice.status !== "exported" && invoice.status !== "approved" ? (
                <button
                  onClick={handleApprove}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  {busy ? "Exporting..." : "Approve & Export"}
                </button>
              ) : (
                <span className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold">
                  <Check className="h-3.5 w-3.5" />
                  Approved &amp; Exported
                </span>
              )}
            </>
          )}
        </div>
      </div>

      {actionBanner && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 px-4 py-3 rounded-xl border text-xs font-medium ${
            actionBanner.type === "success"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-rose-50 border-rose-200 text-rose-800"
          }`}
        >
          <span>{actionBanner.text}</span>
          {actionBanner.type === "success" && invoice.export_path && (
            <button
              type="button"
              onClick={handleDownloadXml}
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-emerald-600 text-white hover:bg-emerald-700 font-semibold"
            >
              <Download className="h-3.5 w-3.5" />
              Download XML
            </button>
          )}
        </div>
      )}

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
              <div className="relative w-full flex-1 rounded-lg border bg-slate-50 overflow-hidden">
                <img
                  src={fileUrl}
                  alt="Invoice"
                  className="w-full h-full object-contain"
                />
                {((invoice.extracted_data?.bounding_boxes as any[]) || [])
                  .filter((b) => !activeField || b.field_name === activeField)
                  .map((b, idx) => (
                    <div
                      key={idx}
                      title={b.field_name}
                      className="absolute border-2 border-indigo-500 bg-indigo-500/15 pointer-events-none rounded"
                      style={{
                        left: `${b.x * 100}%`,
                        top: `${b.y * 100}%`,
                        width: `${b.width * 100}%`,
                        height: `${b.height * 100}%`,
                      }}
                    />
                  ))}
              </div>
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
                { key: "subtotal_paise", label: "Subtotal", val: formatINR(invoice.subtotal_paise) },
                { key: "cgst_paise", label: "CGST", val: formatINR(invoice.cgst_paise) },
                { key: "sgst_paise", label: "SGST", val: formatINR(invoice.sgst_paise) },
                { key: "igst_paise", label: "IGST", val: formatINR(invoice.igst_paise) },
                { key: "total_paise", label: "Total (INR)", val: formatINR(invoice.total_paise) },
              ].map((f) => {
                const conf = confidences[f.key];
                return (
                  <div
                    key={f.key}
                    onMouseEnter={() => setActiveField(f.key.replace("_paise", ""))}
                    onMouseLeave={() => setActiveField(null)}
                    className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 hover:border-indigo-300 transition"
                  >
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
                {(invoice.validation_results.arithmetic_errors || []).map((e, i) => (
                  <div key={i} className="text-rose-600">
                    • {e}
                  </div>
                ))}
                {(invoice.validation_results.duplicate_reasons || []).map((e, i) => (
                  <div key={i} className="text-rose-600">
                    • {e}
                  </div>
                ))}
                {(invoice.validation_results.date_errors || []).map((e, i) => (
                  <div key={i} className="text-rose-600">
                    • {e}
                  </div>
                ))}
              </div>
            )}

            {invoice.anomaly_score != null && (
              <div className="pt-2 border-t border-slate-100 text-xs">
                <div className="font-semibold text-slate-800">
                  Anomaly Score: {Number(invoice.anomaly_score).toFixed(2)}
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

          {/* India GST, TDS, MSME & 3-Way Compliance */}
          {(invoice as any).compliance_results && (
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-2 text-xs">
              <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide">
                GST, TDS & Compliance
              </h2>
              <div className="grid grid-cols-2 gap-2">
                <div className="p-2 rounded bg-slate-50">
                  <span className="text-slate-500">GSTR-2B Status: </span>
                  <strong className="uppercase">{(invoice as any).gstr2b_status}</strong>
                </div>
                <div className="p-2 rounded bg-slate-50">
                  <span className="text-slate-500">ITC Eligibility: </span>
                  <strong>
                    {(invoice as any).compliance_results.itc_eligible ? "Eligible" : "Blocked 17(5)"}
                  </strong>
                </div>
                <div className="p-2 rounded bg-slate-50">
                  <span className="text-slate-500">TDS ({(invoice as any).tds_section || "NONE"}): </span>
                  <strong>{formatINR((invoice as any).tds_amount_paise || 0)}</strong>
                </div>
                <div className="p-2 rounded bg-slate-50">
                  <span className="text-slate-500">Net Payable: </span>
                  <strong>{formatINR((invoice as any).net_payable_paise ?? invoice.total_paise)}</strong>
                </div>
                {(invoice as any).compliance_results?.gstin_live_status && (
                  <div className="p-2 rounded bg-slate-50">
                    <span className="text-slate-500">Live GSTIN: </span>
                    <strong
                      className={
                        (invoice as any).compliance_results.gstin_live_status.valid
                          ? "text-emerald-700"
                          : "text-rose-700"
                      }
                    >
                      {(invoice as any).compliance_results.gstin_live_status.status} (
                      {(invoice as any).compliance_results.gstin_live_status.filing_compliance_score}%)
                    </strong>
                  </div>
                )}
                {(invoice as any).compliance_results?.irp_verification && (
                  <div className="p-2 rounded bg-slate-50">
                    <span className="text-slate-500">E-Invoice IRP: </span>
                    <strong
                      className={
                        (invoice as any).compliance_results.irp_verification.valid
                          ? "text-emerald-700"
                          : "text-rose-700"
                      }
                    >
                      {(invoice as any).compliance_results.irp_verification.status}
                    </strong>
                  </div>
                )}
              </div>
              {(invoice as any).compliance_results?.bank_fraud_alert && (
                <div className="p-2.5 rounded bg-rose-50 border border-rose-200 text-rose-700 font-semibold">
                  {(invoice as any).compliance_results.bank_fraud_message}
                </div>
              )}
              {(invoice as any).compliance_results?.msme?.alert && (
                <div className="p-2.5 rounded bg-amber-50 border border-amber-200 text-amber-800 font-semibold">
                  {(invoice as any).compliance_results.msme.alert}
                </div>
              )}
            </div>
          )}

          {/* AI Bilingual Invoice Summary (English & Hindi) */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-indigo-600" />
                <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wide">
                  AI Invoice Summary (English &amp; हिंदी)
                </h2>
              </div>
              <div className="flex items-center gap-2">
                <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
                  {(
                    [
                      { key: "both", label: "Both" },
                      { key: "en", label: "English" },
                      { key: "hi", label: "हिंदी" },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.key}
                      type="button"
                      onClick={() => setSummaryLang(tab.key)}
                      className={`px-2.5 py-1 rounded-md font-medium transition ${
                        summaryLang === tab.key
                          ? "bg-white text-indigo-600 shadow-sm"
                          : "text-slate-600 hover:text-slate-900"
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => loadSummary(invoice.id)}
                  disabled={summaryLoading}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700 disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${summaryLoading ? "animate-spin" : ""}`} />
                  {summaryLoading ? "Generating..." : "Regenerate"}
                </button>
              </div>
            </div>

            {summaryError && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
                {summaryError}
              </div>
            )}

            {summaryLoading && !summary ? (
              <div className="space-y-2 animate-pulse">
                <div className="h-3 bg-slate-200 rounded w-3/4" />
                <div className="h-3 bg-slate-200 rounded w-full" />
                <div className="h-3 bg-slate-200 rounded w-5/6" />
              </div>
            ) : summary ? (
              <div className="space-y-3">
                {(summaryLang === "both" || summaryLang === "en") && summary.english && (
                  <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                    <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-indigo-600">
                      <Languages className="h-3.5 w-3.5" />
                      English Summary
                    </div>
                    <p className="text-xs text-slate-800 leading-relaxed whitespace-pre-wrap">
                      {summary.english}
                    </p>
                  </div>
                )}
                {(summaryLang === "both" || summaryLang === "hi") && summary.hindi && (
                  <div className="p-3.5 rounded-lg bg-amber-50/50 border border-amber-200/80 space-y-1">
                    <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-amber-800">
                      <Languages className="h-3.5 w-3.5" />
                      हिंदी सारांश (Hindi Summary)
                    </div>
                    <p className="text-xs text-slate-800 leading-relaxed whitespace-pre-wrap">
                      {summary.hindi}
                    </p>
                  </div>
                )}
              </div>
            ) : (
              <div className="text-xs text-slate-500">
                Click <strong>Regenerate</strong> to generate an English &amp; Hindi AI summary of this invoice.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
