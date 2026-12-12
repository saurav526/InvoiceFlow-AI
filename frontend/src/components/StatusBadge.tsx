import React from "react";
import type { InvoiceStatus } from "../types";

const STATUS_STYLES: Record<InvoiceStatus, string> = {
  received: "bg-slate-100 text-slate-700 border-slate-200",
  processing: "bg-blue-50 text-blue-700 border-blue-200",
  review_required: "bg-amber-50 text-amber-800 border-amber-200",
  approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
  exported: "bg-indigo-50 text-indigo-700 border-indigo-200",
  rejected: "bg-rose-50 text-rose-700 border-rose-200",
  failed: "bg-red-100 text-red-800 border-red-300",
};

const STATUS_LABELS: Record<InvoiceStatus, string> = {
  received: "Received",
  processing: "Processing",
  review_required: "Review Required",
  approved: "Approved",
  exported: "Exported",
  rejected: "Rejected",
  failed: "Failed",
};

export const StatusBadge: React.FC<{ status: InvoiceStatus }> = ({ status }) => {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${
        STATUS_STYLES[status] || STATUS_STYLES.received
      }`}
    >
      {STATUS_LABELS[status] || status}
    </span>
  );
};
