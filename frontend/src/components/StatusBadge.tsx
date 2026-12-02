import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { InvoiceStatus } from "@/lib/api";

const STYLES: Record<InvoiceStatus, { label: string; className: string }> = {
  RECEIVED: { label: "Recebida", className: "bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-100" },
  PROCESSING: { label: "Processando", className: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-100" },
  WAITING_APPROVAL: { label: "Aguardando aprovação", className: "bg-amber-100 text-amber-900 dark:bg-amber-900 dark:text-amber-100" },
  WAITING_EMAIL_REVIEW: { label: "Aguardando revisão do e-mail", className: "bg-amber-100 text-amber-900 dark:bg-amber-900 dark:text-amber-100" },
  WAITING_MANUAL_REVIEW: { label: "Aguardando revisão manual", className: "bg-amber-100 text-amber-900 dark:bg-amber-900 dark:text-amber-100" },
  SCHEDULED: { label: "Pagamento agendado", className: "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-100" },
  SUPPLIER_CONTACTED: { label: "Fornecedor contatado", className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-100" },
  REJECTED: { label: "Rejeitada", className: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-100" },
  FAILED: { label: "Falha no processamento", className: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-100" },
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  const item = STYLES[status as InvoiceStatus] ?? {
    label: status,
    className: "bg-muted text-muted-foreground",
  };
  return (
    <Badge className={cn("font-medium", item.className, className)} variant="secondary">
      {item.label}
    </Badge>
  );
}
