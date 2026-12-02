import { createFileRoute, Link } from "@tanstack/react-router";
import { FileText, FlaskConical, ListChecks, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export const Route = createFileRoute("/")({ component: HomePage });

function HomePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Notas fiscais</h1>
        <p className="text-muted-foreground">
          Envie notas fiscais, acompanhe o processamento e decida o pagamento.
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex-row items-center gap-3 space-y-0">
            <FileText className="size-5 text-muted-foreground" />
            <CardTitle className="text-base">Notas</CardTitle>
          </CardHeader>
          <CardContent>
            Upload e acompanhamento das notas enviadas.
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex-row items-center gap-3 space-y-0">
            <FlaskConical className="size-5 text-muted-foreground" />
            <CardTitle className="text-base">Exemplos</CardTitle>
          </CardHeader>
          <CardContent>Seis PDFs para testar cada caminho do grafo.</CardContent>
        </Card>
        <Card>
          <CardHeader className="flex-row items-center gap-3 space-y-0">
            <ListChecks className="size-5 text-muted-foreground" />
            <CardTitle className="text-base">Pedidos</CardTitle>
          </CardHeader>
          <CardContent>Pedidos de compra cadastrados no ERP simulado.</CardContent>
        </Card>
        <Card>
          <CardHeader className="flex-row items-center gap-3 space-y-0">
            <ShieldCheck className="size-5 text-muted-foreground" />
            <CardTitle className="text-base">Admin</CardTitle>
          </CardHeader>
          <CardContent>Fila de decisões do gestor.</CardContent>
        </Card>
      </div>
      <Button asChild>
        <Link to="/exemplos">Ver exemplos</Link>
      </Button>
    </div>
  );
}
