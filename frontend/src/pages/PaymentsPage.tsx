import React, { useEffect, useState } from "react";
import { Download, Smartphone } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { formatINR } from "../utils/currency";

export const PaymentsPage: React.FC = () => {
  const { user } = useAuth();
  const [items, setItems] = useState<any[]>([]);
  const [upiList, setUpiList] = useState<any[] | null>(null);

  useEffect(() => {
    api.listPayables().then(setItems);
  }, []);

  const canExport = user?.role === "admin" || user?.role === "accountant";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Payment Batches</h1>
          <p className="text-sm text-slate-500">
            Generate NEFT/RTGS/IMPS bank-upload CSV and UPI payment lists with TDS netted out
          </p>
        </div>
        {canExport && (
          <div className="flex gap-2">
            <button
              onClick={() => api.downloadNeftCsv()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700"
            >
              <Download className="h-4 w-4" /> Export NEFT/RTGS CSV
            </button>
            <button
              onClick={async () => setUpiList(await api.generateUpiBatch())}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-sm font-medium hover:bg-slate-50"
            >
              <Smartphone className="h-4 w-4" /> Generate UPI List
            </button>
          </div>
        )}
      </div>

      <div className="bg-white rounded-xl border overflow-hidden shadow-sm">
        <table className="w-full text-left text-sm border-collapse">
          <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
            <tr>
              <th className="py-3 px-4">Invoice #</th>
              <th className="py-3 px-4">Vendor</th>
              <th className="py-3 px-4 text-right">Gross</th>
              <th className="py-3 px-4">TDS</th>
              <th className="py-3 px-4 text-right">Net Payable</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((i) => (
              <tr key={i.invoice_id}>
                <td className="py-3 px-4 font-medium">{i.invoice_number}</td>
                <td className="py-3 px-4">{i.vendor_name}</td>
                <td className="py-3 px-4 text-right">{formatINR(i.gross_paise)}</td>
                <td className="py-3 px-4 text-xs">
                  {i.tds_section} ({formatINR(i.tds_paise)})
                </td>
                <td className="py-3 px-4 text-right font-semibold text-emerald-700">
                  {formatINR(i.net_payable_paise)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {upiList && (
        <div className="bg-white rounded-xl border p-5 shadow-sm space-y-2">
          <h2 className="text-sm font-semibold uppercase text-slate-800">UPI Payment Batch</h2>
          <div className="space-y-1.5 text-xs">
            {upiList.map((u) => (
              <div key={u.invoice_id} className="p-2.5 rounded bg-slate-50 flex justify-between">
                <span>
                  {u.vendor_name} ({u.invoice_number}) — UPI: <strong>{u.upi_id}</strong>
                </span>
                <span className="font-semibold">{formatINR(u.net_payable_paise)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
