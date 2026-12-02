import { useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/StatusBadge";
import { api, type Invoice } from "@/lib/api";
import { formatBRL, formatRelative } from "@/lib/format";
import { readUser, saveUser, USERS, type AppUser } from "@/lib/user";

export const Route = createFileRoute("/admin/")({ ssr: false, component: AdminPage });

const GROUPS: Array<{ title: string; statuses: string[] }> = [
  { title: "Aprovação de pagamento", statuses: ["WAITING_APPROVAL"] },
  { title: "Revisão de e-mail ao fornecedor", statuses: ["WAITING_EMAIL_REVIEW"] },
  { title: "Revisão manual de dados", statuses: ["WAITING_MANUAL_REVIEW"] },
];

function valueOf(invoice: Invoice): number {
  return Number(invoice.extracted_data?.total_cents ?? 0);
}

function AdminPage() {
  const [user, setUser] = useState<AppUser>(() => readUser());

  useEffect(() => {
    setUser(readUser());
  }, []);

  const queue = useQuery({
    queryKey: ["admin-queue"],
    queryFn: () => api.adminQueue(),
    enabled: user.role === "manager",
    refetchInterval: 3000,
  });

  if (user.role !== "manager") {
    return (
      <Alert>
        <ShieldAlert className="size-4" />
        <AlertTitle>Área do gestor</AlertTitle>
        <AlertDescription className="space-y-3">
          <p>
            A fila de decisões só pode ser acessada pelo gestor. Você está como{" "}
            <strong>{user.name} (Operadora)</strong>.
          </p>
          <Button
            onClick={() => {
              saveUser(USERS[1]);
              window.location.reload();
            }}
          >
            Trocar para Bruno (Gestor)
          </Button>
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Admin</h1>
        <p className="text-muted-foreground">Pendências que precisam de uma decisão humana.</p>
      </div>

      {queue.isLoading && <Skeleton className="h-40 w-full" />}
      {queue.isError && (
        <Alert variant="destructive">
          <AlertDescription>{(queue.error as Error).message}</AlertDescription>
        </Alert>
      )}
      {queue.data?.length === 0 && (
        <Card>
          <CardContent className="py-8 text-center text-muted-foreground">
            Nenhuma pendência no momento.
          </CardContent>
        </Card>
      )}

      {GROUPS.map((group) => {
        const items = (queue.data ?? []).filter((i) => group.statuses.includes(i.status));
        if (items.length === 0) return null;
        return (
          <section key={group.title} className="space-y-3">
            <h2 className="text-lg font-semibold">
              {group.title} ({items.length})
            </h2>
            <div className="grid gap-3 md:grid-cols-2">
              {items.map((invoice) => (
                <Card key={invoice.id}>
                  <CardHeader className="flex-row items-start justify-between gap-2 space-y-0">
                    <CardTitle className="text-base">
                      {String(invoice.extracted_data?.supplier_name ?? invoice.original_filename)}
                    </CardTitle>
                    <StatusBadge status={invoice.status} />
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    <p>
                      Nota {String(invoice.extracted_data?.document_number ?? "—")} ·{" "}
                      <strong>{formatBRL(valueOf(invoice))}</strong>
                    </p>
                    <p className="text-muted-foreground">
                      Esperando {formatRelative(invoice.updated_at)}
                    </p>
                    <Button asChild size="sm">
                      <Link to="/admin/$invoiceId" params={{ invoiceId: invoice.id }}>
                        Decidir
                      </Link>
                    </Button>
                  </CardContent>
                </Card>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
