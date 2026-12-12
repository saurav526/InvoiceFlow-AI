import React, { useEffect, useState } from "react";
import { api } from "../api/client";

export const PurchaseOrdersPage: React.FC = () => {
  const [pos, setPos] = useState<any[]>([]);
  const [grns, setGrns] = useState<any[]>([]);

  useEffect(() => {
    api.listPurchaseOrders().then(setPos);
    api.listGoodsReceipts().then(setGrns);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Purchase Orders & GRNs</h1>
        <p className="text-sm text-slate-500">Three-way matching baseline (PO + Goods Receipt + Invoice)</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 uppercase mb-3">Purchase Orders</h2>
          <table className="w-full text-sm text-left">
            <thead className="text-xs text-slate-500 border-b">
              <tr><th className="py-2">PO #</th><th className="py-2">Amount</th><th className="py-2">Status</th></tr>
            </thead>
            <tbody className="divide-y">
              {pos.map((p) => (
                <tr key={p.id}>
                  <td className="py-2 font-medium">{p.po_number}</td>
                  <td className="py-2">₹{Number(p.expected_amount).toLocaleString("en-IN")}</td>
                  <td className="py-2 uppercase text-xs text-emerald-700">{p.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 uppercase mb-3">Goods Receipt Notes (GRN)</h2>
          <table className="w-full text-sm text-left">
            <thead className="text-xs text-slate-500 border-b">
              <tr><th className="py-2">GRN #</th><th className="py-2">Received</th><th className="py-2">Date</th></tr>
            </thead>
            <tbody className="divide-y">
              {grns.map((g) => (
                <tr key={g.id}>
                  <td className="py-2 font-medium">{g.grn_number}</td>
                  <td className="py-2">₹{Number(g.received_amount).toLocaleString("en-IN")}</td>
                  <td className="py-2 text-slate-600">{g.received_date}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
