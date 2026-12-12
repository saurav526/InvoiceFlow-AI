import React, { useState } from "react";
import { MessageSquare, Send } from "lucide-react";
import { api } from "../api/client";

export const CopilotPage: React.FC = () => {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<
    Array<{ q: string; answer: string; sql: string; rows: any[]; cost_inr: number }>
  >([]);

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    const q = question.trim();
    try {
      const res = await api.askCopilot(q);
      setHistory((prev) => [{ q, ...res }, ...prev]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Copilot query failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex items-center gap-2.5">
        <MessageSquare className="h-6 w-6 text-indigo-600" />
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Invoice Chat Copilot</h1>
          <p className="text-sm text-slate-500">
            Real-time, read-only, tenant-scoped SQL Q&A over your organization's invoice database
          </p>
        </div>
      </div>

      <form onSubmit={handleAsk} className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder='e.g. "What is our total spend with Zoho Technologies?" or "Which invoices have ITC at risk?"'
          className="flex-1 px-4 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          {loading ? "Querying..." : "Ask"}
        </button>
      </form>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="space-y-4">
        {history.map((item, idx) => (
          <div key={idx} className="bg-white rounded-xl border p-5 shadow-sm space-y-3">
            <div className="text-xs font-semibold text-indigo-600">Q: {item.q}</div>
            <div className="text-sm text-slate-900 whitespace-pre-wrap">{item.answer}</div>
            {item.sql && (
              <div className="p-3 rounded-lg bg-slate-900 text-slate-100 text-xs font-mono overflow-x-auto">
                {item.sql}
              </div>
            )}
            <div className="text-xs text-slate-500">
              {item.sql ? `${item.rows.length} DB row(s) returned • ` : ""}LLM Cost: ₹{item.cost_inr.toFixed(4)}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
