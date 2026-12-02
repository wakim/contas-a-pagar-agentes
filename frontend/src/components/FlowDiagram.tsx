import { useEffect, useMemo, useState } from "react";
import mermaid from "mermaid";
import { Alert, AlertDescription } from "@/components/ui/alert";
import type { InvoiceEvent } from "@/lib/api";

const GRAPH_NODES = new Set([
  "load_pdf_text",
  "classify_document",
  "extract_invoice",
  "validate_extraction",
  "match_purchase_order",
  "manager_approval",
  "draft_supplier_email",
  "review_supplier_email",
  "manual_review",
  "schedule_payment",
  "mark_supplier_contacted",
  "reject_document",
]);

let initialized = false;

function decorate(code: string, events: InvoiceEvent[]): string {
  const visited = new Set(
    events.map((e) => e.node).filter((node) => GRAPH_NODES.has(node)),
  );
  if (visited.size === 0) return code;
  const current = [...events].reverse().find((e) => GRAPH_NODES.has(e.node))?.node;
  const previous = [...visited].filter((node) => node !== current);
  const lines = [
    code,
    "classDef visited fill:#dbeafe,stroke:#2563eb,color:#0b1220;",
    "classDef current fill:#fde68a,stroke:#d97706,color:#0b1220,stroke-width:3px;",
  ];
  if (previous.length) lines.push(`class ${previous.join(",")} visited;`);
  if (current) lines.push(`class ${current} current;`);
  return lines.join("\n");
}

export function FlowDiagram({
  code,
  events,
}: {
  code: string;
  events: InvoiceEvent[];
}) {  const [svg, setSvg] = useState("");
  const [error, setError] = useState<string | null>(null);
  // Polling de 2 s cria um array novo, mas os ids não mudam: não re-renderiza.
  const eventsKey = useMemo(() => events.map((event) => event.id).join(","), [events]);

  useEffect(() => {
    if (!code) return;
    if (!initialized) {
      mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral" });
      initialized = true;
    }
    let cancelled = false;
    const id = `flow-${Math.random().toString(36).slice(2)}`;
    mermaid
      .render(id, decorate(code, events))
      .then(({ svg: rendered }) => {
        if (!cancelled) setSvg(rendered);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
    // A dependência real é a assinatura estável dos eventos (eventsKey).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code, eventsKey]);

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>Não foi possível renderizar o fluxo: {error}</AlertDescription>
      </Alert>
    );
  }

  return (
    <div
      className="overflow-auto rounded-lg border bg-white p-4 [&_svg]:mx-auto [&_svg]:max-w-full"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}

// Entrada usada pelo lazy(() => import(...)) da aba Fluxo.
export default FlowDiagram;

