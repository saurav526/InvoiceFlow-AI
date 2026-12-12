import React, { useEffect, useState } from "react";
import { Shield } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";

export const AdminPage: React.FC = () => {
  const { user } = useAuth();
  const [orgs, setOrgs] = useState<any[]>([]);
  const [users, setUsers] = useState<any[]>([]);
  const [activity, setActivity] = useState<any[]>([]);
  const [verifyMsg, setVerifyMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = user?.role === "owner" || user?.role === "admin";

  useEffect(() => {
    if (!isAdmin) return;
    api.listOrgs().then(setOrgs).catch((e) => setError(e.message));
    api.listOrgUsers().then(setUsers).catch((e) => setError(e.message));
    api.listUserActivity().then(setActivity).catch(() => {});
  }, [isAdmin]);

  if (!isAdmin) {
    return (
      <div className="bg-white rounded-xl border p-8 text-center text-sm text-slate-500">
        Admin role required to view organization and user management.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Shield className="h-6 w-6 text-indigo-600" />
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Tenant & User Admin</h1>
            <p className="text-sm text-slate-500">Multi-tenant organizations and RBAC user directory</p>
          </div>
        </div>
        <button
          onClick={async () => {
            const res = await api.verifyAuditChain();
            setVerifyMsg(res.message);
          }}
          className="px-3.5 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold"
        >
          Verify Audit Hash Chain
        </button>
      </div>
      {verifyMsg && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
          {verifyMsg}
        </div>
      )}

      {error && <div className="text-xs text-rose-600">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border p-5 shadow-sm">
          <h2 className="text-sm font-semibold uppercase text-slate-800 mb-3">Organizations</h2>
          <div className="space-y-2 text-sm">
            {orgs.map((o) => (
              <div key={o.id} className="p-3 rounded-lg bg-slate-50 flex justify-between">
                <div>
                  <div className="font-semibold">{o.name}</div>
                  <div className="text-xs text-slate-500">Slug: {o.slug}</div>
                </div>
                <span className="text-xs uppercase font-semibold text-indigo-600">
                  {o.plan} ({o.monthly_invoice_limit}/mo)
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-xl border p-5 shadow-sm">
          <h2 className="text-sm font-semibold uppercase text-slate-800 mb-3">Organization Users</h2>
          <div className="space-y-2 text-sm">
            {users.map((u) => (
              <div key={u.id} className="p-3 rounded-lg bg-slate-50 flex justify-between">
                <div>
                  <div className="font-semibold">{u.full_name}</div>
                  <div className="text-xs text-slate-500">{u.email}</div>
                </div>
                <span className="text-xs uppercase font-semibold text-slate-700">{u.role}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border p-5 shadow-sm">
        <h2 className="text-sm font-semibold uppercase text-slate-800 mb-3">
          User Login & Activity Audit Trail
        </h2>
        <div className="space-y-2 text-xs">
          {activity.map((a) => (
            <div key={a.id} className="p-2.5 rounded-lg bg-slate-50 flex justify-between">
              <div>
                <strong className="uppercase text-indigo-700">{a.event_type}</strong> — {a.email}{" "}
                {a.ip_address && <span className="text-slate-400">({a.ip_address})</span>}
              </div>
              <span className="text-slate-500">{new Date(a.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
