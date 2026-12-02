import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/admin/$invoiceId")({
  component: () => <div>Decisão (em construção).</div>,
});
