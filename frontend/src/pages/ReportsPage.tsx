import React from "react";
import { FileSpreadsheet, FileText } from "lucide-react";
import { api } from "../api/client";

const REPORTS = [
  { id: "vendor_ledger", title: "Vendor Ledger", desc: "All supplier invoices, statuses, and ₹ totals" },
  { id: "tds_summary", title: "TDS Summary", desc: "Section-wise TDS deductions (194C/194J/194I/194Q)" },
  { id: "gst_summary", title: "GST Summary", desc: "CGST/SGST/IGST breakdown and GSTR-2B status" },
  { id: "ageing_report", title: "Payables Ageing Report", desc: "Due-date ageing and MSME 45-day tracking in ₹" },
];

export const ReportsPage: React.FC = () => {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Financial & Compliance Reports</h1>
        <p className="text-sm text-slate-500">Export real-time ₹ ledgers and tax summaries to Excel (CSV) or PDF</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {REPORTS.map((r) => (
          <div key={r.id} className="bg-white rounded-xl border p-5 shadow-sm flex flex-col justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">{r.title}</h2>
              <p className="text-xs text-slate-500 mt-1">{r.desc}</p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => api.downloadReport(r.id, "csv")}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold hover:bg-slate-50"
              >
                <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" /> Excel / CSV
              </button>
              <button
                onClick={() => api.downloadReport(r.id, "pdf")}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold hover:bg-slate-50"
              >
                <FileText className="h-3.5 w-3.5 text-rose-600" /> PDF Report
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
