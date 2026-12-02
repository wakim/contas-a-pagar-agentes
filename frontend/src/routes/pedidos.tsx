import { useMemo, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type PurchaseOrderCreateInput } from "@/lib/api";
import { formatBRL, formatCNPJ } from "@/lib/format";
import { readUser } from "@/lib/user";

export const Route = createFileRoute("/pedidos")({ ssr: false, component: OrdersPage });

interface ItemDraft {
  description: string;
  quantity: string;
  price: string;
}

const emptyItem = (): ItemDraft => ({ description: "", quantity: "1", price: "0" });

function centsFromReais(value: string): number {
  return Math.round((Number(value) || 0) * 100);
}

function OrdersPage() {
  const [user] = useState(() => readUser());
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["purchase-orders"], queryFn: () => api.purchaseOrders() });
  const suppliers = useQuery({ queryKey: ["suppliers"], queryFn: () => api.suppliers() });

  const [open, setOpen] = useState(false);
  const [number, setNumber] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const [status, setStatus] = useState<"open" | "closed">("open");
  const [items, setItems] = useState<ItemDraft[]>([emptyItem()]);
  const [formError, setFormError] = useState<string | null>(null);

  const totalPreview = useMemo(
    () =>
      items.reduce(
        (sum, item) =>
          sum + Math.round((Number(item.quantity) || 0) * centsFromReais(item.price)),
        0,
      ),
    [items],
  );

  const create = useMutation({
    mutationFn: (payload: PurchaseOrderCreateInput) => api.createPurchaseOrder(payload),
    onSuccess: (order) => {
      toast.success(`Pedido ${order.number} cadastrado.`);
      void queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      closeDialog();
    },
    onError: (error) => toast.error((error as Error).message),
  });

  function closeDialog() {
    setOpen(false);
    setNumber("");
    setSupplierId("");
    setStatus("open");
    setItems([emptyItem()]);
    setFormError(null);
  }

  function submit() {
    setFormError(null);
    if (!number.trim()) {
      setFormError("Informe o número do pedido.");
      return;
    }
    if (!supplierId) {
      setFormError("Selecione o fornecedor.");
      return;
    }
    if (items.length === 0) {
      setFormError("Adicione pelo menos um item.");
      return;
    }
    for (const [index, item] of items.entries()) {
      if (!item.description.trim()) {
        setFormError(`O item ${index + 1} está sem descrição.`);
        return;
      }
      if (!(Number(item.quantity) > 0)) {
        setFormError(`A quantidade do item ${index + 1} deve ser maior que zero.`);
        return;
      }
      if (Number(item.price) < 0 || Number.isNaN(Number(item.price))) {
        setFormError(`O valor unitário do item ${index + 1} é inválido.`);
        return;
      }
    }
    create.mutate({
      number: number.trim(),
      supplier_id: supplierId,
      status,
      items: items.map((item) => ({
        description: item.description.trim(),
        quantity: item.quantity,
        unit_price_cents: centsFromReais(item.price),
      })),
    });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Pedidos de compra</h1>
          <p className="text-muted-foreground">
            ERP simulado: use estes dados para entender as divergências.
          </p>
        </div>
        {user.role === "manager" && (
          <Button onClick={() => setOpen(true)}>
            <Plus className="size-4" /> Novo pedido
          </Button>
        )}
      </div>

      {query.isLoading && <Skeleton className="h-48 w-full" />}
      {query.isError && (
        <Alert variant="destructive">
          <AlertDescription>{(query.error as Error).message}</AlertDescription>
        </Alert>
      )}
      {query.data?.length === 0 && (
        <p className="py-6 text-center text-sm text-muted-foreground">
          Nenhum pedido cadastrado.
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {query.data?.map((order) => (
          <Card key={order.id}>
            <CardHeader>
              <CardTitle className="flex items-center justify-between text-base">
                <span className="flex items-center gap-2">
                  {order.number}
                  <span className="text-xs font-normal text-muted-foreground">
                    {order.status === "open" ? "aberto" : "fechado"}
                  </span>
                </span>
                <span className="text-sm font-normal text-muted-foreground">
                  {formatBRL(order.total_cents)}
                </span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              <p className="text-sm">
                {order.supplier?.name} · CNPJ {formatCNPJ(order.supplier?.cnpj)}
              </p>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Descrição</TableHead>
                    <TableHead>Qtd</TableHead>
                    <TableHead>Unitário</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {order.items.map((item) => (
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
        ))}
      </div>

      <Dialog open={open} onOpenChange={(next) => (next ? setOpen(true) : closeDialog())}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>Novo pedido de compra</DialogTitle>
            <DialogDescription>
              O total é calculado pela soma dos itens; não é digitado.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4">
            {formError && (
              <Alert variant="destructive">
                <AlertDescription>{formError}</AlertDescription>
              </Alert>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="po-number">Número</Label>
                <Input
                  id="po-number"
                  placeholder="PO-1005"
                  value={number}
                  onChange={(event) => setNumber(event.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label>Status</Label>
                <Select
                  value={status}
                  onValueChange={(value) => setStatus(value as "open" | "closed")}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="open">Aberto</SelectItem>
                    <SelectItem value="closed">Fechado</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-1">
              <Label>Fornecedor</Label>
              <Select value={supplierId} onValueChange={setSupplierId}>
                <SelectTrigger>
                  <SelectValue placeholder="Selecione o fornecedor" />
                </SelectTrigger>
                <SelectContent>
                  {suppliers.data?.map((supplier) => (
                    <SelectItem key={supplier.id} value={supplier.id}>
                      {supplier.name} · {formatCNPJ(supplier.cnpj)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {suppliers.isError && (
                <p className="text-sm text-destructive">
                  Não foi possível carregar os fornecedores.
                </p>
              )}
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <Label>Itens</Label>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setItems((current) => [...current, emptyItem()])}
                >
                  <Plus className="size-4" /> Adicionar item
                </Button>
              </div>
              <div className="space-y-2">
                {items.map((item, index) => (
                  <div key={index} className="grid gap-2 sm:grid-cols-[1fr_100px_120px_40px]">
                    <Input
                      aria-label={`Descrição do item ${index + 1}`}
                      placeholder="Descrição"
                      value={item.description}
                      onChange={(event) =>
                        setItems((current) =>
                          current.map((row, i) =>
                            i === index ? { ...row, description: event.target.value } : row,
                          ),
                        )
                      }
                    />
                    <Input
                      aria-label={`Quantidade do item ${index + 1}`}
                      type="number"
                      min="0"
                      step="0.001"
                      value={item.quantity}
                      onChange={(event) =>
                        setItems((current) =>
                          current.map((row, i) =>
                            i === index ? { ...row, quantity: event.target.value } : row,
                          ),
                        )
                      }
                    />
                    <Input
                      aria-label={`Valor unitário do item ${index + 1} em reais`}
                      type="number"
                      min="0"
                      step="0.01"
                      value={item.price}
                      onChange={(event) =>
                        setItems((current) =>
                          current.map((row, i) =>
                            i === index ? { ...row, price: event.target.value } : row,
                          ),
                        )
                      }
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label={`Remover item ${index + 1}`}
                      disabled={items.length === 1}
                      onClick={() => setItems((current) => current.filter((_, i) => i !== index))}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                ))}
              </div>
              <p className="text-right text-sm">
                Total: <strong>{formatBRL(totalPreview)}</strong>
              </p>
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={closeDialog} disabled={create.isPending}>
              Cancelar
            </Button>
            <Button onClick={submit} disabled={create.isPending}>
              {create.isPending ? "Salvando..." : "Cadastrar pedido"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
