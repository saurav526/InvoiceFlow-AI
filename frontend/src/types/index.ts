export type UserRole = "admin" | "accountant" | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
}

export type InvoiceStatus =
  | "received"
  | "processing"
  | "review_required"
  | "approved"
  | "rejected"
  | "exported"
  | "failed";

export interface InvoiceSummary {
  id: number;
  original_filename: string;
  status: InvoiceStatus;
  vendor_id: number | null;
  vendor_name: string | NoneOrString;
  vendor_gstin: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string;
  total: number | null;
  anomaly_score: number | null;
  export_status: string | null;
  created_at: string;
  updated_at: string;
}

type NoneOrString = string | null;

export interface LineItem {
  id: number;
  description: string;
  qty: number;
  rate: number;
  tax_percent: number;
  amount: number;
}

export interface AuditLog {
  id: number;
  node_name: string;
  inputs: Record<string, unknown> | null;
  outputs: Record<string, unknown> | null;
  latency_ms: number;
  token_count: number;
  cost_usd: number;
  status: string;
  created_at: string;
}

export interface ValidationResults {
  all_passed: boolean;
  gstin_valid: boolean;
  gstin_message: string;
  arithmetic_valid: boolean;
  arithmetic_errors: string[];
  dates_valid: boolean;
  date_errors: string[];
  is_duplicate: boolean;
  duplicate_reasons: string[];
  po_valid: boolean;
  po_message: string;
}

export interface InvoiceDetail extends InvoiceSummary {
  file_path: string;
  file_hash: string;
  mime_type: string;
  po_number: string | null;
  subtotal: number | null;
  cgst: number | null;
  sgst: number | null;
  igst: number | null;
  extracted_data: {
    confidences?: Record<string, number>;
    [key: string]: unknown;
  } | null;
  validation_results: ValidationResults | null;
  anomaly_explanation: string | null;
  decision_reasons: string[] | null;
  export_path: string | null;
  error_message: string | null;
  reviewed_by: string | null;
  line_items: LineItem[];
  audit_logs: AuditLog[];
}

export interface SystemSettings {
  id: number;
  confidence_threshold: number;
  anomaly_threshold: number;
  auto_approve_enabled: boolean;
  max_auto_approve_amount: number;
  updated_at: string;
}

export interface VendorSpendItem {
  vendor_name: string;
  total_spend: number;
  invoice_count: number;
}

export interface DashboardAnalytics {
  total_invoices: number;
  processed_invoices: number;
  auto_approved_count: number;
  review_required_count: number;
  rejected_count: number;
  auto_approval_rate: number;
  hours_saved_estimate: number;
  errors_caught: number;
  total_spend: number;
  spend_by_vendor: VendorSpendItem[];
}
