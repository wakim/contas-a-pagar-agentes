import { useMemo } from "react";
import { Copy, Download } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const MAX_DISPLAY_CHARS = 20_000;

export interface ExtractionAttempt {
  attempt: number;
  payload: unknown;
  errors: string[];
  createdAt?: string;
}

function jsonOf(value: unknown, truncate = true): string {
  const text = JSON.stringify(value ?? null, null, 2);
  if (truncate && text.length > MAX_DISPLAY_CHARS) {
    return `${text.slice(0, MAX_DISPLAY_CHARS)}\n… (payload truncado para exibição)`;
  }
  return text;
}

function copy(text: string) {
  void navigator.clipboard
    .writeText(text)
    .then(() => toast.success("JSON copiado."))
    .catch(() => toast.error("Não foi possível copiar."));
}

function download(text: string, filename: string) {
  const blob = new Blob([text], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function Actions({ text, filename }: { text: string; filename: string }) {
  return (
    <div className="flex gap-2">
      <Button variant="outline" size="sm" onClick={() => copy(text)}>
        <Copy className="size-4" /> Copiar
      </Button>
      <Button variant="outline" size="sm" onClick={() => download(text, filename)}>
        <Download className="size-4" /> Baixar .json
      </Button>
    </div>
  );
}

export function RawPayload({
  data,
  attempts = [],
  title = "Payload bruto",
}: {
  data: unknown;
  attempts?: ExtractionAttempt[];
  title?: string;
}) {
  const text = useMemo(() => jsonOf(data), [data]);

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
        <CardTitle className="text-base">{title}</CardTitle>
        <Actions text={text} filename="payload.json" />
      </CardHeader>
      <CardContent className="space-y-3">
        {data === null || data === undefined ? (
          <p className="text-sm text-muted-foreground">
            Ainda não há extração para mostrar. A nota pode estar aguardando
            processamento ou ter sido rejeitada na classificação.
          </p>
        ) : (
          <pre className="max-h-96 overflow-auto rounded bg-muted p-3 text-xs">
            {text}
          </pre>
        )}

        {attempts.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm font-medium">Histórico por tentativa</p>
            {attempts.map((item) => {
              const attemptText = jsonOf(item.payload);
              return (
                <details key={item.attempt} className="rounded border p-2">
                  <summary className="cursor-pointer text-sm font-medium">
                    Tentativa {item.attempt}
                    {item.errors.length > 0
                      ? ` · ${item.errors.length} erro(s) de validação`
                      : " · sem erros"}
                  </summary>
                  <div className="space-y-2 pt-2">
                    <Actions
                      text={attemptText}
                      filename={`payload-tentativa-${item.attempt}.json`}
                    />
                    <pre className="max-h-64 overflow-auto rounded bg-muted p-2 text-xs">
                      {attemptText}
                    </pre>
                    {item.errors.length > 0 && (
                      <ul className="list-disc pl-5 text-xs text-destructive">
                        {item.errors.map((error, index) => (
                          <li key={index}>{error}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </details>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
