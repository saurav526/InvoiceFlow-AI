import React, { useEffect, useState } from "react";
import { FileSpreadsheet, RefreshCw, ShieldAlert, ShieldCheck, UploadCloud } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { formatINR } from "../utils/currency";

export const GSTR2BPage: React.FC = () => {
  const { user } = useAuth();
  const [data, setData] = useState<any>(null);
  const [uploading, setUploading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [returnPeriod, setReturnPeriod] = useState("122026");
  const [msg, setMsg] = useState<string | null>(null);

  const load = () => api.getGSTR2B().then(setData);
  useEffect(() => {
    load();
  }, []);

  const handleSync = async () => {
    setSyncing(true);
    setMsg(null);
    try {
      const res = await api.syncGSTR2B(returnPeriod);
      setMsg(
        `Synced GSTR-2B (${res.return_period} via ${res.source}): ${res.matched_count} matched, ${res.missing_in_2b_count} missing (ITC at risk: ${formatINR(res.itc_at_risk_paise)}).`
      );
      load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "GSP sync failed");
    } finally {
      setSyncing(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setMsg(null);
    try {
      const res = await api.uploadGSTR2B(file);
      setMsg(
        `Reconciled ${res.imported_records} GSTR-2B records: ${res.matched_count} matched, ${res.missing_in_2b_count} missing (ITC at risk: ${formatINR(res.itc_at_risk_paise)}).`
      );
      load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">GSTR-2B Reconciliation</h1>
          <p className="text-sm text-slate-500">
            Match supplier invoices against GST portal GSTR-2B JSON to protect Input Tax Credit
          </p>
        </div>
        {user?.role !== "viewer" && (
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={returnPeriod}
              onChange={(e) => setReturnPeriod(e.target.value)}
              maxLength={6}
              placeholder="MMYYYY"
              title="Return Period (MMYYYY)"
              className="w-24 px-2.5 py-2 border rounded-lg text-sm font-mono bg-white"
            />
            <button
              type="button"
              onClick={handleSync}
              disabled={syncing}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-sm font-medium"
            >
              <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "Syncing..." : "Sync from GST Portal"}
            </button>
            <label className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium cursor-pointer">
              <UploadCloud className="h-4 w-4" />
              {uploading ? "Reconciling..." : "Upload GSTR-2B JSON"}
              <input type="file" accept=".json" onChange={handleUpload} className="hidden" />
            </label>
          </div>
        )}
      </div>

      {msg && (
        <div className="p-3.5 rounded-lg bg-indigo-50 border border-indigo-200 text-sm text-indigo-800">
          {msg}
        </div>
      )}

      <div className="bg-white rounded-xl border p-5 flex items-center justify-between shadow-sm">
        <div className="flex items-center gap-3">
          <FileSpreadsheet className="h-6 w-6 text-amber-600" />
          <div>
            <div className="text-xs uppercase text-slate-500 font-semibold">Total ITC at Risk</div>
            <div className="text-2xl font-bold text-amber-600">
              {formatINR(data?.itc_at_risk_paise ?? 0)}
            </div>
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border overflow-hidden shadow-sm">
        <table className="w-full text-left text-sm border-collapse">
          <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
            <tr>
              <th className="py-3 px-4">Invoice #</th>
              <th className="py-3 px-4">Vendor</th>
              <th className="py-3 px-4">GSTIN</th>
              <th className="py-3 px-4 text-right">Total</th>
              <th className="py-3 px-4">2B Status</th>
              <th className="py-3 px-4 text-right">ITC at Risk</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {(data?.items || []).map((row: any) => (
              <tr key={row.invoice_id}>
                <td className="py-3 px-4 font-medium">{row.invoice_number}</td>
                <td className="py-3 px-4">{row.vendor_name || "—"}</td>
                <td className="py-3 px-4 font-mono text-xs">{row.vendor_gstin || "—"}</td>
                <td className="py-3 px-4 text-right">{formatINR(row.total_paise)}</td>
                <td className="py-3 px-4">
                  {row.gstr2b_status === "matched" ? (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                      <ShieldCheck className="h-3.5 w-3.5" /> Matched
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-amber-700">
                      <ShieldAlert className="h-3.5 w-3.5" /> {row.gstr2b_status}
                    </span>
                  )}
                </td>
                <td className="py-3 px-4 text-right font-semibold text-rose-600">
                  {formatINR(row.itc_at_risk_paise)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
