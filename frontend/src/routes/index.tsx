import { useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MoreHorizontal, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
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
import { useUser } from "@/components/UserProvider";
import { api, type InvoiceListItem } from "@/lib/api";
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

function InvoicesPage() {
  const [filter, setFilter] = useState("all");
  const { user } = useUser();
  const [pendingDelete, setPendingDelete] = useState<InvoiceListItem | null>(null);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const status = filter === "all" ? undefined : filter;
  const query = useQuery({
    queryKey: ["invoices", status],
    queryFn: () => api.listInvoices(status),
    refetchInterval: (q) =>
      q.state.data?.some((i) => isRunning(i.status)) ? 2000 : false,
  });

  const remove = useMutation({
    mutationFn: (id: string) => api.deleteInvoice(id),
    onSuccess: () => {
      toast.success("Nota excluída.");
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
      void queryClient.invalidateQueries({ queryKey: ["admin-queue-count"] });
      setPendingDelete(null);
    },
    onError: (error) => {
      toast.error((error as Error).message);
      setPendingDelete(null);
    },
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
                  <TableHead className="w-10" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {query.data.map((invoice) => (
                  <TableRow
                    key={invoice.id}
                    role="link"
                    tabIndex={0}
                    aria-label={`Abrir nota ${invoice.original_filename ?? invoice.id}`}
                    className="cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                    onClick={() =>
                      void navigate({
                        to: "/notas/$invoiceId",
                        params: { invoiceId: invoice.id },
                      })
                    }
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        void navigate({
                          to: "/notas/$invoiceId",
                          params: { invoiceId: invoice.id },
                        });
                      }
                    }}
                  >
                    <TableCell className="font-medium">{invoice.original_filename}</TableCell>
                    <TableCell>{invoice.supplier_name ?? "—"}</TableCell>
                    <TableCell>{invoice.document_number ?? "—"}</TableCell>
                    <TableCell>{formatBRL(invoice.total_cents ?? 0)}</TableCell>
                    <TableCell>
                      <StatusBadge status={invoice.status} />
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {formatDateTime(invoice.created_at)}
                    </TableCell>
                    <TableCell
                      onClick={(event) => event.stopPropagation()}
                      onKeyDown={(event) => event.stopPropagation()}
                    >
                      {user.role === "manager" && (
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon" aria-label="Ações da nota">
                              <MoreHorizontal className="size-4" />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem
                              className="text-destructive focus:text-destructive"
                              onSelect={() => setPendingDelete(invoice)}
                            >
                              <Trash2 className="size-4" /> Excluir nota
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <AlertDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open && !remove.isPending) setPendingDelete(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Excluir esta nota?</AlertDialogTitle>
            <AlertDialogDescription>
              A nota <strong>{pendingDelete?.original_filename}</strong>, seus eventos,
              decisões, pagamento/e-mails, o PDF e o checkpoint do grafo serão apagados.
              Esta ação não pode ser desfeita.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={remove.isPending}>Cancelar</AlertDialogCancel>
            <AlertDialogAction
              disabled={remove.isPending}
              className="bg-destructive text-white hover:bg-destructive/90"
              onClick={(event) => {
                event.preventDefault();
                if (pendingDelete) remove.mutate(pendingDelete.id);
              }}
            >
              {remove.isPending ? "Excluindo..." : "Excluir"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
