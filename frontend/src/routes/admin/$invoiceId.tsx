import { useEffect, useState } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, Plus, Send, ShieldAlert, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { StatusBadge } from "@/components/StatusBadge";
import { RawPayload } from "@/components/RawPayload";
import { useUser } from "@/components/UserProvider";
import { api, invoiceFileUrl, type DecisionPayload, type InvoiceDetail } from "@/lib/api";
import {
  centsToReaisInput,
  formatBRL,
  parseReaisToCentsStrict,
} from "@/lib/format";

export const Route = createFileRoute("/admin/$invoiceId")({
  ssr: false,
  component: DecisionPage,
});

interface ItemForm {
  description: string;
  quantity: string;
  unit_price: string;
  total: string;
}

interface FormState {
  document_number: string;
  series: string;
  issue_date: string;
  due_date: string;
  supplier_name: string;
  supplier_cnpj: string;
  purchase_order_number: string;
  total: string;
  items: ItemForm[];
}

function toForm(invoice: InvoiceDetail): FormState {
  const extracted = (invoice.pending_action?.extracted ??
    invoice.extracted_data ??
    {}) as Record<string, unknown>;
  const items = (extracted.items ?? []) as Array<Record<string, unknown>>;
  return {
    document_number: String(extracted.document_number ?? ""),
    series: String(extracted.series ?? ""),
    issue_date: String(extracted.issue_date ?? ""),
    due_date: String(extracted.due_date ?? ""),
    supplier_name: String(extracted.supplier_name ?? ""),
    supplier_cnpj: String(extracted.supplier_cnpj ?? ""),
    purchase_order_number: String(extracted.purchase_order_number ?? ""),
    total: centsToReaisInput(Number(extracted.total_cents ?? 0)),
    items: items.map((item) => ({
      description: String(item.description ?? ""),
      quantity: String(item.quantity ?? "1"),
      unit_price: centsToReaisInput(Number(item.unit_price_cents ?? 0)),
      total: centsToReaisInput(Number(item.total_cents ?? 0)),
    })),
  };
}

function validateReview(form: FormState): Record<string, string> {
  const errors: Record<string, string> = {};
  const today = new Date().toISOString().slice(0, 10);

  if (!form.document_number.trim()) errors.document_number = "Informe o número.";
  if (!form.supplier_name.trim()) errors.supplier_name = "Informe o fornecedor.";
  if (!form.issue_date) errors.issue_date = "Informe a data de emissão.";
  else if (!/^\d{4}-\d{2}-\d{2}$/.test(form.issue_date))
    errors.issue_date = "Data de emissão inválida.";
  else if (form.issue_date > today)
    errors.issue_date = "A emissão não pode estar no futuro.";
  if (form.due_date && form.issue_date && form.due_date < form.issue_date)
    errors.due_date = "O vencimento não pode ser anterior à emissão.";
  if (form.supplier_cnpj.replace(/\D/g, "").length !== 14)
    errors.supplier_cnpj = "O CNPJ deve ter 14 dígitos.";

  if (form.items.length === 0) errors.items = "Inclua pelo menos um item.";
  form.items.forEach((item, index) => {
    if (!item.description.trim())
      errors[`item-${index}-description`] = "Descrição obrigatória.";
    const quantity = Number(item.quantity.replace(",", "."));
    if (!Number.isFinite(quantity) || quantity <= 0)
      errors[`item-${index}-quantity`] = "Quantidade > 0.";
    const unit = parseReaisToCentsStrict(item.unit_price);
    if (unit === null || unit <= 0)
      errors[`item-${index}-unit_price`] = "Valor unitário inválido.";
    const total = parseReaisToCentsStrict(item.total);
    if (total === null || total <= 0)
      errors[`item-${index}-total`] = "Valor total inválido.";
  });

  const total = parseReaisToCentsStrict(form.total);
  if (total === null || total <= 0) errors.total = "Valor total inválido.";
  return errors;
}

function DecisionPage() {
  const { invoiceId } = Route.useParams();
  const { user } = useUser();
  const [form, setForm] = useState<FormState | null>(null);
  const [formErrors, setFormErrors] = useState<Record<string, string>>({});
  const [formPauseId, setFormPauseId] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const navigate = useNavigate();

  const query = useQuery({
    queryKey: ["invoice", invoiceId],
    queryFn: () => api.getInvoice(invoiceId),
    // Se outro gestor decidir, a tela acha isso sozinha (sem reload).
    refetchInterval: (q) => {
      const status = q.state.data?.status ?? "";
      return status.startsWith("WAITING_") || status === "PROCESSING" ? 2000 : false;
    },
  });

  // O limite é regra do backend: a UI só formata o valor configurado.
  const configQuery = useQuery({
    queryKey: ["config"],
    queryFn: api.config,
    staleTime: 5 * 60 * 1000,
  });

  useEffect(() => {
    if (!query.data) return;
    const pending = (query.data.pending_action ?? {}) as Record<string, unknown>;
    // O pause_id muda a cada nova pausa; é a chave de reidratação do formulário.
    const pauseKey =
      typeof pending.pause_id === "string" ? pending.pause_id : query.data.status;
    if (
      query.data.status === "WAITING_MANUAL_REVIEW" &&
      pauseKey !== formPauseId
    ) {
      setForm(toForm(query.data));
      setFormErrors({});
      setFormPauseId(pauseKey);
    }
    if (
      query.data.status === "WAITING_EMAIL_REVIEW" &&
      pauseKey !== formPauseId
    ) {
      if (typeof pending.subject === "string") setSubject(pending.subject);
      if (typeof pending.body === "string") setBody(pending.body);
      setFormPauseId(pauseKey);
    }
  }, [query.data, formPauseId]);

  const decide = useMutation({
    mutationFn: (payload: DecisionPayload) => api.decide(invoiceId, payload),
    onSuccess: () => {
      toast.success("Decisão registrada. O grafo foi retomado.");
      void navigate({ to: "/notas/$invoiceId", params: { invoiceId } });
    },
    onError: (error: Error) => toast.error(error.message),
  });

  if (query.isLoading) return <Skeleton className="h-96 w-full" />;
  if (query.isError || !query.data) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{(query.error as Error)?.message ?? "Nota não encontrada."}</AlertDescription>
      </Alert>
    );
  }
  if (user.role !== "manager") {
    return (
      <Alert>
        <ShieldAlert className="size-4" />
        <AlertTitle>Apenas o gestor</AlertTitle>
        <AlertDescription>Troque o usuário para Bruno (Gestor) no cabeçalho.</AlertDescription>
      </Alert>
    );
  }

  const invoice = query.data;
  const pending = (invoice.pending_action ?? {}) as Record<string, unknown>;

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => (current ? { ...current, [key]: value } : current));
    setFormErrors((current) => {
      if (!current[key]) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  }

  function updateItem(index: number, key: keyof ItemForm, value: string) {
    setForm((current) => {
      if (!current) return current;
      const items = current.items.map((item, i) =>
        i === index ? { ...item, [key]: value } : item,
      );
      return { ...current, items };
    });
    setFormErrors((current) => {
      const errorKey = `item-${index}-${key}`;
      if (!current[errorKey]) return current;
      const next = { ...current };
      delete next[errorKey];
      return next;
    });
  }

  function correctedData(): Record<string, unknown> {
    if (!form) return {};
    return {
      document_number: form.document_number,
      series: form.series || null,
      issue_date: form.issue_date,
      due_date: form.due_date || null,
      supplier_name: form.supplier_name,
      supplier_cnpj: form.supplier_cnpj.replace(/\D/g, ""),
      purchase_order_number: form.purchase_order_number || null,
      items: form.items.map((item) => ({
        description: item.description,
        quantity: item.quantity.replace(",", "."),
        unit_price_cents: parseReaisToCentsStrict(item.unit_price) ?? 0,
        total_cents: parseReaisToCentsStrict(item.total) ?? 0,
      })),
      total_cents: parseReaisToCentsStrict(form.total) ?? 0,
    };
  }

  function submitReview() {
    if (!form) return;
    const errors = validateReview(form);
    setFormErrors(errors);
    if (Object.keys(errors).length > 0) {
      toast.error("Corrija os campos destacados antes de reenviar.");
      return;
    }
    decide.mutate({ action: "resubmit", corrected_data: correctedData() });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold tracking-tight">Decisão</h1>
        <StatusBadge status={invoice.status} />
        <Button variant="link" asChild className="ml-auto">
          <Link to="/notas/$invoiceId" params={{ invoiceId }}>
            Ver detalhe
          </Link>
        </Button>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <CardHeader>
            <CardTitle className="text-base">PDF original</CardTitle>
          </CardHeader>
          <CardContent>
            <iframe
              title="PDF da nota"
              src={invoiceFileUrl(invoice.id)}
              className="h-[640px] w-full rounded border"
            />
          </CardContent>
        </Card>

        <div className="space-y-4">
          {invoice.status === "WAITING_APPROVAL" && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Aprovação de pagamento</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-sm">
                  Valor <strong>{formatBRL(Number(invoice.extracted_data?.total_cents ?? 0))}</strong>{" "}
                  acima do limite de{" "}
                  {configQuery.data
                    ? formatBRL(configQuery.data.approval_threshold_cents)
                    : "configurado"}
                  .
                </p>
                <div className="space-y-1 text-sm text-muted-foreground">
                  <p>Fornecedor: {String(invoice.extracted_data?.supplier_name ?? "—")}</p>
                  <p>Pedido: {String(invoice.extracted_data?.purchase_order_number ?? "—")}</p>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="comment">Comentário</Label>
                  <Textarea
                    id="comment"
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    placeholder="Opcional"
                  />
                </div>
                <div className="flex gap-2">
                  <Button
                    disabled={decide.isPending}
                    onClick={() => decide.mutate({ action: "approve", comment })}
                  >
                    <Check className="size-4" /> Aprovar pagamento
                  </Button>
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button variant="destructive" disabled={decide.isPending}>
                        <X className="size-4" /> Rejeitar
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Rejeitar a nota?</AlertDialogTitle>
                        <AlertDialogDescription>
                          Esta ação encerra o processamento como rejeitado.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancelar</AlertDialogCancel>
                        <AlertDialogAction
                          onClick={() => decide.mutate({ action: "reject", comment })}
                        >
                          Rejeitar
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </div>
              </CardContent>
            </Card>
          )}

          {invoice.status === "WAITING_EMAIL_REVIEW" && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Revisão do e-mail ao fornecedor</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {Array.isArray(pending.divergences) && pending.divergences.length > 0 && (
                  <Alert>
                    <AlertTitle>Divergências</AlertTitle>
                    <AlertDescription>
                      <ul className="list-disc pl-5 text-sm">
                        {(pending.divergences as Array<Record<string, unknown>>).map((d, i) => (
                          <li key={i}>{JSON.stringify(d)}</li>
                        ))}
                      </ul>
                    </AlertDescription>
                  </Alert>
                )}
                <div className="space-y-1">
                  <Label>Destinatário</Label>
                  <Input value={String(pending.to ?? "")} readOnly />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="subject">Assunto</Label>
                  <Input id="subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="body">Corpo</Label>
                  <Textarea
                    id="body"
                    className="min-h-48"
                    value={body}
                    onChange={(e) => setBody(e.target.value)}
                  />
                </div>
                <div className="flex gap-2">
                  <Button
                    disabled={decide.isPending}
                    onClick={() =>
                      decide.mutate({
                        action: "send_email",
                        email: { subject, body },
                      })
                    }
                  >
                    <Send className="size-4" /> Enviar e-mail (simulado)
                  </Button>
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button variant="destructive" disabled={decide.isPending}>
                        <Trash2 className="size-4" /> Descartar
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Descartar o e-mail?</AlertDialogTitle>
                        <AlertDialogDescription>
                          A nota será rejeitada e nenhum e-mail será registrado como enviado.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancelar</AlertDialogCancel>
                        <AlertDialogAction onClick={() => decide.mutate({ action: "discard" })}>
                          Descartar
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </div>
              </CardContent>
            </Card>
          )}

          {invoice.status === "WAITING_MANUAL_REVIEW" && form && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Revisão manual dos dados</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {Array.isArray(invoice.validation_errors) && invoice.validation_errors.length > 0 && (
                  <Alert variant="destructive">
                    <AlertTitle>Erros de validação</AlertTitle>
                    <AlertDescription>
                      <ul className="list-disc pl-5 text-sm">
                        {invoice.validation_errors.map((error, i) => (
                          <li key={i}>{error}</li>
                        ))}
                      </ul>
                    </AlertDescription>
                  </Alert>
                )}
                {typeof pending.reason === "string" && pending.reason && (
                  <Alert>
                    <AlertDescription>{pending.reason}</AlertDescription>
                  </Alert>
                )}
                {Object.keys(formErrors).length > 0 && (
                  <Alert variant="destructive">
                    <AlertTitle>Corrija os campos</AlertTitle>
                    <AlertDescription>
                      {Object.keys(formErrors).length} campo(s) inválido(s) antes de
                      reenviar.
                    </AlertDescription>
                  </Alert>
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor="document_number">Número</Label>
                    <Input
                      id="document_number"
                      value={form.document_number}
                      onChange={(e) => update("document_number", e.target.value)}
                    />
                    {formErrors.document_number && (
                      <p className="text-xs text-destructive">{formErrors.document_number}</p>
                    )}
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="series">Série</Label>
                    <Input
                      id="series"
                      value={form.series}
                      onChange={(e) => update("series", e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="issue_date">Emissão</Label>
                    <Input
                      id="issue_date"
                      type="date"
                      value={form.issue_date}
                      onChange={(e) => update("issue_date", e.target.value)}
                    />
                    {formErrors.issue_date && (
                      <p className="text-xs text-destructive">{formErrors.issue_date}</p>
                    )}
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="due_date">Vencimento</Label>
                    <Input
                      id="due_date"
                      type="date"
                      value={form.due_date}
                      onChange={(e) => update("due_date", e.target.value)}
                    />
                    {formErrors.due_date && (
                      <p className="text-xs text-destructive">{formErrors.due_date}</p>
                    )}
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <Label htmlFor="supplier_name">Fornecedor</Label>
                    <Input
                      id="supplier_name"
                      value={form.supplier_name}
                      onChange={(e) => update("supplier_name", e.target.value)}
                    />
                    {formErrors.supplier_name && (
                      <p className="text-xs text-destructive">{formErrors.supplier_name}</p>
                    )}
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="supplier_cnpj">CNPJ</Label>
                    <Input
                      id="supplier_cnpj"
                      value={form.supplier_cnpj}
                      onChange={(e) => update("supplier_cnpj", e.target.value)}
                    />
                    {formErrors.supplier_cnpj && (
                      <p className="text-xs text-destructive">{formErrors.supplier_cnpj}</p>
                    )}
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="po">Pedido</Label>
                    <Input
                      id="po"
                      value={form.purchase_order_number}
                      onChange={(e) => update("purchase_order_number", e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="total">Total (R$)</Label>
                    <Input
                      id="total"
                      value={form.total}
                      onChange={(e) => update("total", e.target.value)}
                    />
                    {formErrors.total && (
                      <p className="text-xs text-destructive">{formErrors.total}</p>
                    )}
                  </div>
                </div>

                <div className="space-y-2">
                  <Label>Itens</Label>
                  {formErrors.items && (
                    <p className="text-xs text-destructive">{formErrors.items}</p>
                  )}
                  {form.items.map((item, index) => (
                    <div key={index} className="grid grid-cols-12 items-start gap-2">
                      <div className="col-span-5 space-y-1">
                        <Input
                          aria-label="Descrição"
                          value={item.description}
                          onChange={(e) => updateItem(index, "description", e.target.value)}
                        />
                        {formErrors[`item-${index}-description`] && (
                          <p className="text-xs text-destructive">
                            {formErrors[`item-${index}-description`]}
                          </p>
                        )}
                      </div>
                      <div className="col-span-2 space-y-1">
                        <Input
                          aria-label="Quantidade"
                          value={item.quantity}
                          onChange={(e) => updateItem(index, "quantity", e.target.value)}
                        />
                        {formErrors[`item-${index}-quantity`] && (
                          <p className="text-xs text-destructive">
                            {formErrors[`item-${index}-quantity`]}
                          </p>
                        )}
                      </div>
                      <div className="col-span-2 space-y-1">
                        <Input
                          aria-label="Valor unitário"
                          value={item.unit_price}
                          onChange={(e) => updateItem(index, "unit_price", e.target.value)}
                        />
                        {formErrors[`item-${index}-unit_price`] && (
                          <p className="text-xs text-destructive">
                            {formErrors[`item-${index}-unit_price`]}
                          </p>
                        )}
                      </div>
                      <div className="col-span-2 space-y-1">
                        <Input
                          aria-label="Valor total"
                          value={item.total}
                          onChange={(e) => updateItem(index, "total", e.target.value)}
                        />
                        {formErrors[`item-${index}-total`] && (
                          <p className="text-xs text-destructive">
                            {formErrors[`item-${index}-total`]}
                          </p>
                        )}
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label="Remover item"
                        onClick={() =>
                          setForm((current) =>
                            current
                              ? {
                                  ...current,
                                  items: current.items.filter((_, i) => i !== index),
                                }
                              : current,
                          )
                        }
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </div>
                  ))}
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      setForm((current) =>
                        current
                          ? {
                              ...current,
                              items: [
                                ...current.items,
                                { description: "", quantity: "1", unit_price: "0,00", total: "0,00" },
                              ],
                            }
                          : current,
                      )
                    }
                  >
                    <Plus className="size-4" /> Adicionar item
                  </Button>
                </div>

                <div className="flex gap-2">
                  <Button
                    disabled={decide.isPending}
                    onClick={submitReview}
                  >
                    <Check className="size-4" /> Reenviar para validação
                  </Button>
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button variant="destructive" disabled={decide.isPending}>
                        <X className="size-4" /> Rejeitar
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Rejeitar a nota?</AlertDialogTitle>
                        <AlertDialogDescription>
                          A nota será encerrada como rejeitada.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancelar</AlertDialogCancel>
                        <AlertDialogAction onClick={() => decide.mutate({ action: "reject" })}>
                          Rejeitar
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </div>
                <RawPayload
                  data={pending.extracted}
                  title="Payload bruto pendente"
                />
              </CardContent>
            </Card>
          )}

          {!invoice.status.startsWith("WAITING_") && (
            <Alert>
              <AlertDescription>Esta nota não está aguardando decisão.</AlertDescription>
            </Alert>
          )}
        </div>
      </div>
    </div>
  );
}
