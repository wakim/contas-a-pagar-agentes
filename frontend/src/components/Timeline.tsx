import {
  Bot,
  Clock3,
  Info,
  TriangleAlert,
  UserRound,
  CircleX,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import type { InvoiceEvent } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

const ICONS = {
  info: Info,
  warning: TriangleAlert,
  error: CircleX,
  llm: Bot,
  human: UserRound,
} as const;

const LABELS = {
  info: "informação",
  warning: "aviso",
  error: "erro",
  llm: "IA",
  human: "humano",
} as const;

export function Timeline({ events }: { events: InvoiceEvent[] }) {
  if (!events.length) {
    return <p className="text-sm text-muted-foreground">Nenhum evento ainda.</p>;
  }
  return (
    <ScrollArea className="h-[520px] pr-4">
      <ol className="space-y-4">
        {events.map((event) => {
          const Icon = ICONS[event.kind as keyof typeof ICONS] ?? Info;
          const duration = event.data?.duration_ms;
          return (
            <li key={event.id} className="flex gap-3">
              <div className="mt-1 rounded-full border p-1.5">
                <Icon className="size-3.5" />
              </div>
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline" className="text-xs">
                    {LABELS[event.kind as keyof typeof LABELS] ?? event.kind}
                  </Badge>
                  <span className="text-xs font-medium text-muted-foreground">{event.node}</span>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span className="ml-auto flex items-center gap-1 text-xs text-muted-foreground">
                        <Clock3 className="size-3" />
                        {formatDateTime(event.created_at)}
                      </span>
                    </TooltipTrigger>
                    <TooltipContent>{event.created_at}</TooltipContent>
                  </Tooltip>
                </div>
                <p className="text-sm">{event.message}</p>
                {duration !== undefined && (
                  <p className="text-xs text-muted-foreground">Duração: {String(duration)} ms</p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </ScrollArea>
  );
}
