import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { formatBRL, formatCNPJ } from "@/lib/format";

export const Route = createFileRoute("/pedidos")({ ssr: false, component: OrdersPage });

function OrdersPage() {
  const query = useQuery({ queryKey: ["purchase-orders"], queryFn: () => api.purchaseOrders() });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Pedidos de compra</h1>
        <p className="text-muted-foreground">ERP simulado: use estes dados para entender as divergências.</p>
      </div>
      {query.isLoading && <Skeleton className="h-48 w-full" />}
      {query.isError && (
        <Alert variant="destructive">
          <AlertDescription>{(query.error as Error).message}</AlertDescription>
        </Alert>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {query.data?.map((order) => (
          <Card key={order.id}>
            <CardHeader>
              <CardTitle className="flex items-center justify-between text-base">
                {order.number}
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
    </div>
  );
}
