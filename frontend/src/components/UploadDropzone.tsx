import { useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { toast } from "sonner";
import { FileUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { api, ApiError, type Invoice } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Props {
  onUploaded: (invoice: Invoice) => void;
}

export function UploadDropzone({ onUploaded }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [duplicateId, setDuplicateId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function send(file: File) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Escolha um arquivo PDF.");
      return;
    }
    setUploading(true);
    setError(null);
    setDuplicateId(null);
    setProgress(0);
    try {
      const invoice = await api.upload(file, setProgress);
      setProgress(100);
      toast.success("PDF enviado! O processamento começou.");
      onUploaded(invoice);
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Não foi possível enviar o PDF.";
      setError(message);
      if (err instanceof ApiError && err.status === 409 && err.invoiceId) {
        setDuplicateId(err.invoiceId);
      }
      toast.error(message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-3">
      <Card
        className={cn(
          "flex flex-col items-center justify-center gap-3 border-2 border-dashed p-10 text-center transition",
          dragging && "border-primary bg-accent",
        )}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const file = e.dataTransfer.files[0];
          if (file) void send(file);
        }}
      >
        <FileUp className="size-8 text-muted-foreground" />
        <p className="font-medium">Arraste um PDF de nota fiscal para cá</p>
        <p className="text-sm text-muted-foreground">Aceitamos arquivos .pdf de até 10 MB</p>
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void send(file);
          }}
        />
        <Button type="button" disabled={uploading} onClick={() => inputRef.current?.click()}>
          Escolher PDF
        </Button>
      </Card>
      {uploading && <Progress value={progress} />}
      {error && (
        <Alert variant="destructive">
          <AlertDescription className="flex flex-wrap items-center gap-1">
            {error}
            {duplicateId && (
              <Link to="/notas/$invoiceId" params={{ invoiceId: duplicateId }} className="underline">
                Ver a nota existente
              </Link>
            )}
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}
