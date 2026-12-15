import React, { useEffect, useState } from "react";
import { Building2, Plus, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";

export const VendorsPage: React.FC = () => {
  const { user } = useAuth();
  const [vendors, setVendors] = useState<any[]>([]);
  const [name, setName] = useState("");
  const [gstin, setGstin] = useState("");
  const [category, setCategory] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [gstinStatus, setGstinStatus] = useState<Record<string, any>>({});
  const [verifying, setVerifying] = useState<string | null>(null);

  const handleVerifyGstin = async (g: string) => {
    setVerifying(g);
    try {
      const res = await api.verifyGstin(g);
      setGstinStatus((prev) => ({ ...prev, [g]: res }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "GSTIN verification failed");
    } finally {
      setVerifying(null);
    }
  };

  const load = () => api.listVendors().then(setVendors);
  useEffect(() => {
    load();
  }, []);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createVendor({ name, gstin, category });
      setName("");
      setGstin("");
      setCategory("");
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create vendor");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Vendors</h1>
        <p className="text-sm text-slate-500">GSTIN-verified supplier master with pgvector embeddings</p>
      </div>

      {user?.role !== "viewer" && (
        <form onSubmit={handleAdd} className="bg-white p-4 rounded-xl border border-slate-200 flex flex-wrap gap-3 items-end">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Vendor Name</label>
            <input required value={name} onChange={(e) => setName(e.target.value)} className="px-3 py-1.5 border rounded-lg text-sm" placeholder="Infosys Ltd" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">GSTIN (15 chars)</label>
            <input required minLength={15} maxLength={15} value={gstin} onChange={(e) => setGstin(e.target.value)} className="px-3 py-1.5 border rounded-lg text-sm font-mono" placeholder="29AAACI4798L1Z5" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Category</label>
            <input value={category} onChange={(e) => setCategory(e.target.value)} className="px-3 py-1.5 border rounded-lg text-sm" placeholder="IT Services" />
          </div>
          <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-indigo-600 text-white text-sm font-medium">
            <Plus className="h-4 w-4" /> Add Vendor
          </button>
          {error && <div className="w-full text-xs text-rose-600">{error}</div>}
        </form>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
        <table className="w-full text-left border-collapse text-sm">
          <thead className="bg-slate-50 border-b text-xs uppercase text-slate-500">
            <tr>
              <th className="py-3 px-4">Vendor</th>
              <th className="py-3 px-4">GSTIN</th>
              <th className="py-3 px-4">Category</th>
              <th className="py-3 px-4">MSME</th>
              <th className="py-3 px-4">Risk Score</th>
              <th className="py-3 px-4">Email</th>
              <th className="py-3 px-4">Live GSTIN</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {vendors.map((v) => (
              <tr key={v.id}>
                <td className="py-3 px-4 font-medium flex items-center gap-2"><Building2 className="h-4 w-4 text-slate-400" />{v.name}</td>
                <td className="py-3 px-4 font-mono text-xs">{v.gstin}</td>
                <td className="py-3 px-4 text-slate-600">{v.category || "—"}</td>
                <td className="py-3 px-4">
                  {v.is_msme ? (
                    <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-xs font-semibold">MSME 45d</span>
                  ) : (
                    <span className="text-xs text-slate-400">Standard</span>
                  )}
                </td>
                <td className="py-3 px-4">
                  <span className={`text-xs font-semibold ${(v.risk_score ?? 10) > 50 ? "text-rose-600" : "text-emerald-600"}`}>
                    {v.risk_score ?? 10}/100
                  </span>
                </td>
                <td className="py-3 px-4 text-slate-600">{v.email || "—"}</td>
                <td className="py-3 px-4">
                  {gstinStatus[v.gstin] ? (
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold ${
                        gstinStatus[v.gstin].valid
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-rose-50 text-rose-700"
                      }`}
                      title={gstinStatus[v.gstin].message}
                    >
                      <ShieldCheck className="h-3 w-3" />
                      {gstinStatus[v.gstin].status} ({gstinStatus[v.gstin].filing_compliance_score}%)
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleVerifyGstin(v.gstin)}
                      disabled={verifying === v.gstin}
                      className="text-xs font-medium text-indigo-600 hover:text-indigo-800 disabled:opacity-50"
                    >
                      {verifying === v.gstin ? "Checking..." : "Verify Live"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
