import { lazy, Suspense, useState } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, ExternalLink, FileText, Gavel, RotateCcw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { StatusBadge } from "@/components/StatusBadge";
import { Timeline } from "@/components/Timeline";
import { RawPayload } from "@/components/RawPayload";
import { useUser } from "@/components/UserProvider";
import { api, invoiceFileUrl, type PurchaseOrderItem } from "@/lib/api";
import { formatBRL, formatCNPJ, isRunning, isWaiting } from "@/lib/format";

// Mermaid só carrega quando a aba Fluxo é aberta (fora do chunk inicial).
const FlowDiagram = lazy(() => import("@/components/FlowDiagram"));

export const Route = createFileRoute("/notas/$invoiceId")({
  ssr: false,
  component: InvoiceDetailPage,
});

interface ExtractedItem {
  description: string;
  quantity: string | number;
  unit_price_cents: number;
  total_cents: number;
}

function InvoiceDetailPage() {
  const { invoiceId } = Route.useParams();
  const { user } = useUser();
  const [deleteOpen, setDeleteOpen] = useState(false);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["invoice", invoiceId],
    queryFn: () => api.getInvoice(invoiceId),
    refetchInterval: (q) => (isRunning(q.state.data?.status ?? "") ? 2000 : false),
  });
  const graphQuery = useQuery({ queryKey: ["graph"], queryFn: () => api.graph() });

  const retry = useMutation({
    mutationFn: () => api.retry(invoiceId),
    onSuccess: () => {
      toast.success("Reprocessamento iniciado.");
      void queryClient.invalidateQueries({ queryKey: ["invoice", invoiceId] });
      void queryClient.invalidateQueries({ queryKey: ["admin-queue-count"] });
    },
    onError: (error) => toast.error((error as Error).message),
  });

  const remove = useMutation({
    mutationFn: () => api.deleteInvoice(invoiceId),
    onSuccess: () => {
      toast.success("Nota excluída.");
      queryClient.removeQueries({ queryKey: ["invoice", invoiceId] });
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
      void queryClient.invalidateQueries({ queryKey: ["admin-queue-count"] });
      void navigate({ to: "/" });
    },
    onError: (error) => {
      toast.error((error as Error).message);
      setDeleteOpen(false);
    },
  });

  if (query.isLoading) return <Skeleton className="h-96 w-full" />;
  if (query.isError || !query.data) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Erro</AlertTitle>
        <AlertDescription>{(query.error as Error)?.message ?? "Nota não encontrada."}</AlertDescription>
      </Alert>
    );
  }

  const invoice = query.data;
  const extracted = (invoice.extracted_data ?? {}) as Record<string, unknown>;
  const items = (extracted.items ?? []) as ExtractedItem[];
  const poItems: PurchaseOrderItem[] = invoice.purchase_order?.items ?? [];
  const total = Number(extracted.total_cents ?? 0);

  // Histórico por tentativa: o evento extract guarda o payload e o validate
  // correspondente guarda os erros daquela tentativa.
  const extractionHistory = invoice.events
    .filter(
      (event) =>
        event.node === "extract_invoice" &&
        event.data &&
        event.data.payload !== undefined,
    )
    .map((event) => {
      const attempt = Number(event.data?.attempt ?? 0);
      const validation = invoice.events.find(
        (candidate) =>
          candidate.node === "validate_extraction" &&
          Number(candidate.data?.attempt ?? -1) === attempt,
      );
      return {
        attempt,
        payload: event.data?.payload,
        errors: (validation?.data?.errors as string[] | undefined) ?? [],
        createdAt: event.created_at,
      };
    })
    .sort((a, b) => a.attempt - b.attempt);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight">
              Nota {String(extracted.document_number ?? invoice.original_filename ?? invoice.id)}
            </h1>
            <StatusBadge status={invoice.status} />
          </div>
          <p className="text-sm text-muted-foreground">
            {extracted.supplier_name ? `${String(extracted.supplier_name)} · ` : ""}
            CNPJ {formatCNPJ(String(extracted.supplier_cnpj ?? ""))}
          </p>
          <p className="text-sm">
            Valor: <strong>{formatBRL(total)}</strong>
            {invoice.purchase_order && (
              <>
                {" · Pedido "}
                <Link
                  to="/pedidos"
                  className="underline underline-offset-2"
                >
                  {invoice.purchase_order.number}
                </Link>
              </>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {isWaiting(invoice.status) &&
            (user.role === "manager" ? (
              <Button asChild>
                <Link to="/admin/$invoiceId" params={{ invoiceId }}>
                  <Gavel className="size-4" /> Decidir
                </Link>
              </Button>
            ) : (
              <Alert className="max-w-sm">
                <AlertTitle>Aguardando decisão do gestor</AlertTitle>
                <AlertDescription>Esta nota está na fila do Admin.</AlertDescription>
              </Alert>
            ))}
          {invoice.status === "FAILED" && user.role === "manager" && (
            <Button
              variant="outline"
              onClick={() => retry.mutate()}
              disabled={retry.isPending}
            >
              <RotateCcw className="size-4" /> Tentar novamente
            </Button>
          )}
          {user.role === "manager" && (
            <Button variant="outline" onClick={() => setDeleteOpen(true)}>
              <Trash2 className="size-4" /> Excluir
            </Button>
          )}
        </div>
      </div>

      {invoice.error_message && (
        <Alert variant="destructive">
          <AlertTitle>Falha no processamento</AlertTitle>
          <AlertDescription>{invoice.error_message}</AlertDescription>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <CardHeader className="flex-row items-center gap-2 space-y-0">
            <FileText className="size-5 text-muted-foreground" />
            <CardTitle className="text-base">PDF original</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="mb-2 flex flex-wrap gap-2">
              <Button variant="outline" size="sm" asChild>
                <a href={invoiceFileUrl(invoice.id)} target="_blank" rel="noreferrer">
                  <ExternalLink className="size-4" /> Abrir em nova aba
                </a>
              </Button>
              <Button variant="outline" size="sm" asChild>
                <a href={invoiceFileUrl(invoice.id)} download>
                  <Download className="size-4" /> Baixar
                </a>
              </Button>
            </div>
            <iframe
              title="PDF da nota"
              src={invoiceFileUrl(invoice.id)}
              className="h-[600px] w-full rounded border"
            />
            <p className="pt-2 text-xs text-muted-foreground">
              O PDF não aparece? Use <strong>Abrir em nova aba</strong> ou{" "}
              <strong>Baixar</strong>; alguns navegadores bloqueiam a exibição
              embutida de arquivos.
            </p>
          </CardContent>
        </Card>

        <Tabs defaultValue="dados">
          <TabsList className="grid w-full grid-cols-4">
            <TabsTrigger value="dados">Dados extraídos</TabsTrigger>
            <TabsTrigger value="conferencia">Conferência</TabsTrigger>
            <TabsTrigger value="linha">Linha do tempo</TabsTrigger>
            <TabsTrigger value="fluxo">Fluxo</TabsTrigger>
          </TabsList>

          <TabsContent value="dados" className="space-y-3 pt-4">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Campos</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-sm">
                <p>Número: {String(extracted.document_number ?? "—")}</p>
                <p>Série: {String(extracted.series ?? "—")}</p>
                <p>Emissão: {String(extracted.issue_date ?? "—")}</p>
                <p>Vencimento: {String(extracted.due_date ?? "—")}</p>
                <p>Fornecedor: {String(extracted.supplier_name ?? "—")}</p>
                <p>Pedido: {String(extracted.purchase_order_number ?? "—")}</p>
                <p>
                  Tentativas de extração:{" "}
                  <Badge variant="secondary">
                    Extraído na {invoice.extraction_attempts}ª tentativa
                  </Badge>
                </p>
              </CardContent>
            </Card>
            {invoice.validation_errors && invoice.validation_errors.length > 0 && (
              <Alert variant="destructive">
                <AlertTitle>Erros de validação</AlertTitle>
                <AlertDescription>
                  <ul className="list-disc pl-5">
                    {invoice.validation_errors.map((error, i) => (
                      <li key={i}>{error}</li>
                    ))}
                  </ul>
                </AlertDescription>
              </Alert>
            )}
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Descrição</TableHead>
                  <TableHead>Qtd</TableHead>
                  <TableHead>Unitário</TableHead>
                  <TableHead>Total</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((item, i) => (
                  <TableRow key={i}>
                    <TableCell>{item.description}</TableCell>
                    <TableCell>{String(item.quantity)}</TableCell>
                    <TableCell>{formatBRL(item.unit_price_cents)}</TableCell>
                    <TableCell>{formatBRL(item.total_cents)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {invoice.scheduled_payment && (
              <Alert>
                <AlertTitle>Pagamento agendado</AlertTitle>
                <AlertDescription>
                  {formatBRL(invoice.scheduled_payment.amount_cents)} com vencimento em{" "}
                  {invoice.scheduled_payment.due_date}.
                </AlertDescription>
              </Alert>
            )}
            {invoice.emails.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">E-mail ao fornecedor</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 text-sm">
                  {invoice.emails.map((email) => (
                    <div key={email.id} className="space-y-1">
                      <p className="text-muted-foreground">
                        Para {email.to_email} · status {email.status}
                      </p>
                      <p className="font-medium">{email.subject}</p>
                      <pre className="whitespace-pre-wrap font-sans text-muted-foreground">
                        {email.body}
                      </pre>
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}
            <RawPayload
              data={invoice.extracted_data}
              attempts={extractionHistory}
              title="Payload bruto da extração"
            />
          </TabsContent>

          <TabsContent value="conferencia" className="space-y-3 pt-4">
            {invoice.divergences && invoice.divergences.length > 0 && (
              <Alert>
                <AlertTitle>Divergências encontradas</AlertTitle>
                <AlertDescription>
                  <ul className="list-disc pl-5">
                    {invoice.divergences.map((d, i) => (
                      <li key={i}>{JSON.stringify(d)}</li>
                    ))}
                  </ul>
                </AlertDescription>
              </Alert>
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Itens da nota</CardTitle>
                </CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow><TableHead>Descrição</TableHead><TableHead>Qtd</TableHead><TableHead>Unit.</TableHead></TableRow>
                    </TableHeader>
                    <TableBody>
                      {items.map((item, i) => (
                        <TableRow key={i}>
                          <TableCell>{item.description}</TableCell>
                          <TableCell>{String(item.quantity)}</TableCell>
                          <TableCell>{formatBRL(item.unit_price_cents)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Itens do pedido</CardTitle>
                </CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow><TableHead>Descrição</TableHead><TableHead>Qtd</TableHead><TableHead>Unit.</TableHead></TableRow>
                    </TableHeader>
                    <TableBody>
                      {poItems.map((item) => (
                        <TableRow key={item.id}>
                          <TableCell>{item.description}</TableCell>
                          <TableCell>{item.quantity}</TableCell>
                          <TableCell>{formatBRL(item.unit_price_cents)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          <TabsContent value="linha" className="pt-4">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Linha do tempo</CardTitle>
              </CardHeader>
              <CardContent>
                <Timeline events={invoice.events} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="fluxo" className="pt-4">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Fluxo do grafo</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-sm text-muted-foreground">
                  Nós em azul já foram visitados; o nó em amarelo é o mais recente.
                  As arestas condicionais ficam em <code>routes.py</code>.
                </p>
                {graphQuery.isLoading && <Skeleton className="h-64 w-full" />}
                {graphQuery.isError && (
                  <Alert variant="destructive">
                    <AlertDescription>{(graphQuery.error as Error).message}</AlertDescription>
                  </Alert>
                )}
                {graphQuery.data && (
                  <Suspense fallback={<Skeleton className="h-64 w-full" />}>
                    <FlowDiagram code={graphQuery.data.mermaid} events={invoice.events} />
                  </Suspense>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>

      <AlertDialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Excluir esta nota?</AlertDialogTitle>
            <AlertDialogDescription>
              A nota, seus eventos, decisões, pagamento/e-mails, o PDF e o checkpoint do
              grafo serão apagados. Esta ação não pode ser desfeita.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={remove.isPending}>Cancelar</AlertDialogCancel>
            <AlertDialogAction
              disabled={remove.isPending}
              className="bg-destructive text-white hover:bg-destructive/90"
              onClick={(event) => {
                event.preventDefault();
                remove.mutate();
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
