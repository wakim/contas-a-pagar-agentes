import { readUser } from "@/lib/user";

export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type InvoiceStatus =
  | "RECEIVED"
  | "PROCESSING"
  | "WAITING_APPROVAL"
  | "WAITING_EMAIL_REVIEW"
  | "WAITING_MANUAL_REVIEW"
  | "SCHEDULED"
  | "SUPPLIER_CONTACTED"
  | "REJECTED"
  | "FAILED";

export interface InvoiceListItem {
  id: string;
  original_filename: string | null;
  status: InvoiceStatus;
  doc_type: string | null;
  extraction_attempts: number;
  supplier_id: string | null;
  purchase_order_id: string | null;
  error_message: string | null;
  supplier_name: string | null;
  document_number: string | null;
  total_cents: number | null;
  created_at: string;
  updated_at: string;
}

export interface Invoice {
  id: string;
  original_filename: string | null;
  status: InvoiceStatus;
  doc_type: string | null;
  extracted_data: Record<string, unknown> | null;
  validation_errors: string[] | null;
  divergences: Array<Record<string, unknown>> | null;
  extraction_attempts: number;
  supplier_id: string | null;
  purchase_order_id: string | null;
  pending_action: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface InvoiceEvent {
  id: string;
  node: string;
  kind: "info" | "warning" | "error" | "llm" | "human";
  message: string;
  data: Record<string, unknown> | null;
  created_at: string;
}

export interface Supplier {
  id: string;
  name: string;
  cnpj: string;
  email: string;
}

export interface PurchaseOrderItem {
  id: string;
  description: string;
  quantity: string | number;
  unit_price_cents: number;
}

export interface PurchaseOrder {
  id: string;
  number: string;
  status: string;
  total_cents: number;
  created_at: string;
  supplier: Supplier | null;
  items: PurchaseOrderItem[];
}

export interface ScheduledPayment {
  id: string;
  amount_cents: number;
  due_date: string;
  created_at: string;
}

export interface SupplierEmail {
  id: string;
  to_email: string;
  subject: string;
  body: string;
  status: string;
  created_at: string;
}

export interface InvoiceDetail extends Invoice {
  supplier: Supplier | null;
  purchase_order: PurchaseOrder | null;
  events: InvoiceEvent[];
  scheduled_payment: ScheduledPayment | null;
  emails: SupplierEmail[];
}

export interface Sample {
  name: string;
  description: string;
  expected_status: string;
  url: string;
}

export interface AppConfig {
  approval_threshold_cents: number;
  max_extraction_attempts: number;
  llm_provider: string;
}

export interface QueueCount {
  count: number;
  by_status: Record<string, number>;
}

export interface DecisionPayload {
  action: string;
  comment?: string;
  email?: { subject: string; body: string };
  corrected_data?: Record<string, unknown>;
}

export interface PurchaseOrderCreateInput {
  number: string;
  supplier_id: string;
  status: "open" | "closed";
  items: Array<{
    description: string;
    quantity: string | number;
    unit_price_cents: number;
  }>;
}

export class ApiError extends Error {
  status: number;
  invoiceId?: string;
  constructor(message: string, status: number, invoiceId?: string) {
    super(message);
    this.status = status;
    this.invoiceId = invoiceId;
  }
}

function headers(): Record<string, string> {
  const user = readUser();
  return {
    "Content-Type": "application/json",
    "X-User-Name": user.name,
    "X-User-Role": user.role,
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { ...headers(), ...(init?.headers ?? {}) },
  });
  if (!response.ok) {
    let detail: unknown = null;
    try {
      detail = (await response.json()).detail;
    } catch {
      detail = null;
    }
    if (detail && typeof detail === "object") {
      const d = detail as { message?: string; invoice_id?: string };
      throw new ApiError(d.message ?? "Erro na API.", response.status, d.invoice_id);
    }
    throw new ApiError(String(detail ?? "Erro na API."), response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  config: () => request<AppConfig>("/api/config"),
  listInvoices: (status?: string) =>
    request<InvoiceListItem[]>(
      `/api/invoices${status ? `?status=${encodeURIComponent(status)}` : ""}`,
    ),
  getInvoice: (id: string) => request<InvoiceDetail>(`/api/invoices/${id}`),
  deleteInvoice: (id: string) =>
    request<void>(`/api/invoices/${id}`, { method: "DELETE" }),
  listSamples: () => request<Sample[]>("/api/samples"),
  purchaseOrders: () => request<PurchaseOrder[]>("/api/purchase-orders"),
  createPurchaseOrder: (payload: PurchaseOrderCreateInput) =>
    request<PurchaseOrder>("/api/purchase-orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  suppliers: () => request<Supplier[]>("/api/suppliers"),
  adminQueue: () => request<InvoiceListItem[]>("/api/admin/queue"),
  adminQueueCount: () => request<QueueCount>("/api/admin/queue/count"),
  graph: () => request<{ mermaid: string }>("/api/graph"),
  submitSample: (name: string) =>
    request<Invoice>(`/api/samples/${encodeURIComponent(name)}/submit`, { method: "POST" }),
  decide: (id: string, payload: DecisionPayload) =>
    request<{ status: string }>(`/api/admin/invoices/${id}/decision`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  retry: (id: string) =>
    request<{ status: string; invoice_id: string; mode: string }>(
      `/api/admin/invoices/${id}/retry`,
      { method: "POST" },
    ),
  reset: () => request<{ status: string }>("/api/dev/reset", { method: "POST" }),
  upload: (file: File, onProgress?: (percent: number) => void): Promise<Invoice> => {
    const user = readUser();
    const form = new FormData();
    form.append("file", file);
    return new Promise<Invoice>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_URL}/api/invoices`);
      xhr.setRequestHeader("X-User-Name", user.name);
      xhr.setRequestHeader("X-User-Role", user.role);
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };
      xhr.onload = () => {
        const ok = xhr.status >= 200 && xhr.status < 300;
        if (ok) {
          try {
            resolve(JSON.parse(xhr.responseText) as Invoice);
          } catch {
            reject(new ApiError("Resposta inválida do servidor.", xhr.status));
          }
          return;
        }
        let detail: unknown = null;
        try {
          detail = JSON.parse(xhr.responseText).detail;
        } catch {
          detail = null;
        }
        if (detail && typeof detail === "object") {
          const d = detail as { message?: string; invoice_id?: string };
          reject(
            new ApiError(d.message ?? "Erro no upload.", xhr.status, d.invoice_id),
          );
          return;
        }
        reject(new ApiError(String(detail ?? "Erro no upload."), xhr.status));
      };
      xhr.onerror = () =>
        reject(new ApiError("Não foi possível enviar o PDF.", 0));
      xhr.send(form);
    });
  },
};

export const invoiceFileUrl = (id: string) => `${API_URL}/api/invoices/${id}/file`;
export const sampleFileUrl = (name: string) =>
  `${API_URL}/api/samples/${encodeURIComponent(name)}/file`;
