import React from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  AlertCircle,
  Banknote,
  BarChart3,
  Building2,
  ClipboardList,
  FileSpreadsheet,
  FileText,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Settings,
  Shield,
  Sparkles,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const navItems = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/invoices", label: "Invoices", icon: FileText, end: false },
  { to: "/review-queue", label: "Review Queue", icon: AlertCircle, end: false },
  { to: "/vendors", label: "Vendors", icon: Building2, end: false },
  { to: "/purchase-orders", label: "POs & GRNs", icon: ClipboardList, end: false },
  { to: "/gstr2b", label: "GSTR-2B", icon: FileSpreadsheet, end: false },
  { to: "/payments", label: "Payments", icon: Banknote, end: false },
  { to: "/reports", label: "Reports", icon: BarChart3, end: false },
  { to: "/copilot", label: "Chat Copilot", icon: MessageSquare, end: false },
  { to: "/settings", label: "Settings", icon: Settings, end: false },
  { to: "/admin", label: "Admin", icon: Shield, end: false },
];

export const Layout: React.FC = () => {
  const { user, logout } = useAuth();

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col shrink-0">
        <div className="p-5 border-b border-slate-800 flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-indigo-500 flex items-center justify-center">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="font-semibold text-base tracking-tight">InvoiceFlow AI</div>
            <div className="text-xs text-slate-400">GST AP Automation</div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                  isActive
                    ? "bg-indigo-600 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`
              }
            >
              <item.icon className="h-4 w-4" />
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800">
          <div className="text-xs text-slate-400 truncate">{user?.full_name}</div>
          <div className="text-xs text-indigo-300 uppercase tracking-wider mt-0.5">
            {user?.role}
          </div>
          <button
            onClick={logout}
            className="mt-3 w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-auto p-6 lg:p-8">
        <Outlet />
      </main>
    </div>
  );
};
