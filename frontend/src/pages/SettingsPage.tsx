import React, { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { SystemSettings } from "../types";
import { formatINR } from "../utils/currency";

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [billing, setBilling] = useState<any>(null);
  const [plans, setPlans] = useState<any[]>([]);
  const [billInvoices, setBillInvoices] = useState<any[]>([]);
  const [integrationMsg, setIntegrationMsg] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getSettings().then(setSettings);
    api.getBillingUsage().then(setBilling).catch(() => {});
    api.getBillingPlans().then(setPlans).catch(() => {});
    api.getBillingInvoices().then(setBillInvoices).catch(() => {});
  }, []);

  if (!settings) {
    return <div className="text-sm text-slate-500">Loading settings...</div>;
  }

  const isAdmin = user?.role === "owner" || user?.role === "admin";

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    setError(null);
    try {
      const updated = await api.updateSettings({
        confidence_threshold: settings.confidence_threshold,
        anomaly_threshold: settings.anomaly_threshold,
        auto_approve_enabled: settings.auto_approve_enabled,
        max_auto_approve_paise: settings.max_auto_approve_paise,
      });
      setSettings(updated);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings");
    }
  };

  return (
    <div className="max-w-2xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Decision Thresholds</h1>
        <p className="text-sm text-slate-500">
          Configure straight-through auto-approval guardrails for the Decision Agent
        </p>
      </div>

      <form
        onSubmit={handleSave}
        className="bg-white rounded-xl border border-slate-200 p-6 space-y-5 shadow-sm"
      >
        <div className="flex items-center justify-between">
          <div>
            <div className="text-sm font-medium text-slate-900">Enable Auto-Approval</div>
            <div className="text-xs text-slate-500">
              Automatically approve and export invoices passing all checks
            </div>
          </div>
          <input
            type="checkbox"
            disabled={!isAdmin}
            checked={settings.auto_approve_enabled}
            onChange={(e) =>
              setSettings({ ...settings, auto_approve_enabled: e.target.checked })
            }
            className="h-4 w-4 accent-indigo-600"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">
            Minimum Field Confidence Threshold ({settings.confidence_threshold.toFixed(2)})
          </label>
          <input
            type="range"
            min="0.5"
            max="0.99"
            step="0.01"
            disabled={!isAdmin}
            value={settings.confidence_threshold}
            onChange={(e) =>
              setSettings({ ...settings, confidence_threshold: parseFloat(e.target.value) })
            }
            className="w-full"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">
            Maximum Anomaly Score Threshold ({settings.anomaly_threshold.toFixed(2)})
          </label>
          <input
            type="range"
            min="0.1"
            max="0.95"
            step="0.05"
            disabled={!isAdmin}
            value={settings.anomaly_threshold}
            onChange={(e) =>
              setSettings({ ...settings, anomaly_threshold: parseFloat(e.target.value) })
            }
            className="w-full"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">
            Max Auto-Approve Amount (Paise — ₹{(settings.max_auto_approve_paise / 100).toLocaleString("en-IN")})
          </label>
          <input
            type="number"
            disabled={!isAdmin}
            value={settings.max_auto_approve_paise}
            onChange={(e) =>
              setSettings({
                ...settings,
                max_auto_approve_paise: parseInt(e.target.value, 10) || 0,
              })
            }
            className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
          />
        </div>

        {error && <div className="text-xs text-rose-600">{error}</div>}
        {saved && <div className="text-xs text-emerald-600">Settings saved successfully.</div>}

        {isAdmin ? (
          <button
            type="submit"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium"
          >
            <Save className="h-4 w-4" />
            Save Thresholds
          </button>
        ) : (
          <div className="text-xs text-slate-400">Only admins can modify threshold settings.</div>
        )}
      </form>

      {/* Integrations & Billing */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Accounting Integrations</h2>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            disabled={!isAdmin}
            onClick={async () => {
              const res = await api.zohoAuthorize();
              setIntegrationMsg(`Zoho OAuth2 URL: ${res.authorize_url}`);
            }}
            className="px-3.5 py-2 rounded-lg border border-slate-300 text-xs font-semibold hover:bg-slate-50 disabled:opacity-50"
          >
            Connect Zoho Books (OAuth2)
          </button>
          <button
            type="button"
            onClick={async () => {
              const res = await api.testTallyHttp();
              setIntegrationMsg(`TallyPrime HTTP (${res.status}): ${res.message}`);
            }}
            className="px-3.5 py-2 rounded-lg border border-slate-300 text-xs font-semibold hover:bg-slate-50"
          >
            Test TallyPrime HTTP
          </button>
        </div>
        {integrationMsg && (
          <div className="p-2.5 rounded bg-slate-50 border text-xs text-slate-700 break-all">
            {integrationMsg}
          </div>
        )}
      </div>

      {billing && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-3 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Plan & Usage Metering</h2>
          <div className="text-sm text-slate-700">
            Organization: <strong>{billing.organization_name}</strong> • Plan:{" "}
            <strong className="uppercase">{billing.plan}</strong> • Usage:{" "}
            <strong>
              {billing.invoices_used_this_month} / {billing.monthly_invoice_limit}
            </strong>{" "}
            invoices this month
          </div>
          {isAdmin && plans.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2">
              {plans.map((p) => (
                <div key={p.code} className="p-4 rounded-xl border bg-slate-50 flex flex-col justify-between gap-3">
                  <div>
                    <div className="font-semibold text-slate-900">{p.name}</div>
                    <div className="text-lg font-bold text-indigo-700 mt-1">
                      {formatINR(p.monthly_price_paise)}/mo
                    </div>
                    <div className="text-[11px] text-slate-500">
                      +18% GST ({formatINR(p.gst_amount_paise)}) = {formatINR(p.total_with_gst_paise)}
                    </div>
                    <div className="text-xs text-slate-600 mt-1">
                      Up to {p.monthly_invoice_limit.toLocaleString("en-IN")} invoices/mo
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      const res = await api.checkoutPlan(p.code, "razorpay");
                      setIntegrationMsg(
                        `Upgraded to ${res.plan} (${res.total_display} incl. 18% GST) — Invoice ${res.billing_invoice_number}`
                      );
                      api.getBillingUsage().then(setBilling);
                      api.getBillingInvoices().then(setBillInvoices);
                    }}
                    className="w-full py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800"
                  >
                    Select {p.name} (Razorpay Test)
                  </button>
                </div>
              ))}
            </div>
          )}
          {billInvoices.length > 0 && (
            <div className="pt-3 border-t space-y-1.5 text-xs">
              <div className="font-semibold text-slate-700 uppercase">GST Subscription Invoices</div>
              {billInvoices.map((bi) => (
                <div key={bi.id} className="p-2.5 rounded bg-slate-50 flex justify-between">
                  <span>
                    <strong>{bi.invoice_number}</strong> ({bi.plan_code.toUpperCase()}, SAC {bi.sac_code})
                  </span>
                  <span>
                    Base {formatINR(bi.base_amount_paise)} + GST {formatINR(bi.gst_amount_paise)} ={" "}
                    <strong>{formatINR(bi.total_paise)}</strong>
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
