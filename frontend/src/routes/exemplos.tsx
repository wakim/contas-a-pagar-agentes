import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ExternalLink, Send, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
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
import { api, sampleFileUrl } from "@/lib/api";

export const Route = createFileRoute("/exemplos")({ ssr: false, component: SamplesPage });

function SamplesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const samples = useQuery({ queryKey: ["samples"], queryFn: () => api.listSamples() });
  const submit = useMutation({
    mutationFn: (name: string) => api.submitSample(name),
    onSuccess: (invoice) => {
      toast.success("Exemplo enviado para processamento.");
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
      void navigate({ to: "/notas/$invoiceId", params: { invoiceId: invoice.id } });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  const reset = useMutation({
    mutationFn: () => api.reset(),
    onSuccess: () => {
      toast.success("Banco e arquivos limpos.");
      void queryClient.invalidateQueries();
    },
    onError: (error: Error) => toast.error(error.message),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Exemplos</h1>
          <p className="text-muted-foreground">
            Seis PDFs que exercitam cada caminho do grafo.
          </p>
        </div>
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button variant="destructive">
              <Trash2 className="size-4" /> Limpar tudo (dev)
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Limpar tudo?</AlertDialogTitle>
              <AlertDialogDescription>
                Apaga notas, eventos, decisões, pagamentos, e-mails, arquivos enviados e
                checkpoints. Fornecedores e pedidos são mantidos.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancelar</AlertDialogCancel>
              <AlertDialogAction onClick={() => reset.mutate()}>Limpar</AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>

      {samples.isLoading && <Skeleton className="h-40 w-full" />}
      {samples.isError && (
        <Alert variant="destructive">
          <AlertDescription>{(samples.error as Error).message}</AlertDescription>
        </Alert>
      )}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {samples.data?.map((sample) => (
          <Card key={sample.name} className="flex flex-col">
            <CardHeader>
              <CardTitle className="text-base">{sample.name}</CardTitle>
              <CardDescription>{sample.description}</CardDescription>
            </CardHeader>
            <CardContent className="mt-auto space-y-3">
              <div className="flex items-center gap-2 text-sm">
                <span className="text-muted-foreground">Resultado:</span>
                <StatusBadge status={sample.expected_status} />
              </div>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" asChild>
                  <a href={sampleFileUrl(sample.name)} target="_blank" rel="noreferrer">
                    <ExternalLink className="size-4" /> Ver PDF
                  </a>
                </Button>
                <Button
                  size="sm"
                  disabled={submit.isPending}
                  onClick={() => submit.mutate(sample.name)}
                >
                  <Send className="size-4" /> Enviar
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
