import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/notas/$invoiceId")({
  component: () => <div>Detalhe da nota (em construção).</div>,
});
