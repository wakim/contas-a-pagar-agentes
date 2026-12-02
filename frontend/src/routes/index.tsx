import { useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { StatusBadge } from "@/components/StatusBadge";
import { UploadDropzone } from "@/components/UploadDropzone";
import { api, type Invoice } from "@/lib/api";
import { formatBRL, formatDateTime, isRunning } from "@/lib/format";

export const Route = createFileRoute("/")({ ssr: false, component: InvoicesPage });

const STATUS_OPTIONS = [
  ["all", "Todos os status"],
  ["RECEIVED", "Recebida"],
  ["PROCESSING", "Processando"],
  ["WAITING_APPROVAL", "Aguardando aprovação"],
  ["WAITING_EMAIL_REVIEW", "Aguardando e-mail"],
  ["WAITING_MANUAL_REVIEW", "Aguardando revisão manual"],
  ["SCHEDULED", "Pagamento agendado"],
  ["SUPPLIER_CONTACTED", "Fornecedor contatado"],
  ["REJECTED", "Rejeitada"],
  ["FAILED", "Falha"],
];

function field(invoice: Invoice, key: string): string {
  const value = invoice.extracted_data?.[key];
  return value === undefined || value === null ? "—" : String(value);
}

function InvoicesPage() {
  const [filter, setFilter] = useState("all");
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const status = filter === "all" ? undefined : filter;
  const query = useQuery({
    queryKey: ["invoices", status],
    queryFn: () => api.listInvoices(status),
    refetchInterval: (q) =>
      q.state.data?.some((i) => isRunning(i.status)) ? 2000 : false,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Notas fiscais</h1>
          <p className="text-muted-foreground">Envie PDFs e acompanhe o grafo de agentes.</p>
        </div>
        <Button
          variant="outline"
          size="icon"
          onClick={() => void query.refetch()}
          aria-label="Atualizar lista"
        >
          <RefreshCw className="size-4" />
        </Button>
      </div>

      <UploadDropzone
        onUploaded={(invoice) => {
          queryClient.invalidateQueries({ queryKey: ["invoices"] });
          void navigate({ to: "/notas/$invoiceId", params: { invoiceId: invoice.id } });
        }}
      />

      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3 space-y-0">
          <CardTitle>Notas enviadas</CardTitle>
          <Select value={filter} onValueChange={setFilter}>
            <SelectTrigger className="w-64">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {STATUS_OPTIONS.map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </CardHeader>
        <CardContent>
          {query.isLoading && (
            <div className="space-y-2">
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          )}
          {query.isError && (
            <Alert variant="destructive">
              <AlertDescription>
                Não foi possível carregar as notas: {(query.error as Error).message}
              </AlertDescription>
            </Alert>
          )}
          {query.data?.length === 0 && (
            <p className="py-6 text-center text-sm text-muted-foreground">
              Nenhuma nota enviada ainda.
            </p>
          )}
          {query.data && query.data.length > 0 && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Arquivo</TableHead>
                  <TableHead>Fornecedor</TableHead>
                  <TableHead>Número</TableHead>
                  <TableHead>Valor</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Data</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {query.data.map((invoice) => (
                  <TableRow
                    key={invoice.id}
                    className="cursor-pointer"
                    onClick={() =>
                      void navigate({
                        to: "/notas/$invoiceId",
                        params: { invoiceId: invoice.id },
                      })
                    }
                  >
                    <TableCell className="font-medium">{invoice.original_filename}</TableCell>
                    <TableCell>{field(invoice, "supplier_name")}</TableCell>
                    <TableCell>{field(invoice, "document_number")}</TableCell>
                    <TableCell>{formatBRL(Number(field(invoice, "total_cents")) || 0)}</TableCell>
                    <TableCell>
                      <StatusBadge status={invoice.status} />
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {formatDateTime(invoice.created_at)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
