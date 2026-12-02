import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { CircleUserRound } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useUser } from "@/components/UserProvider";
import { api } from "@/lib/api";
import { USERS } from "@/lib/user";

export default function AppHeader() {
  const { user, setUser, mounted } = useUser();

  const queue = useQuery({
    queryKey: ["admin-queue-count"],
    queryFn: () => api.adminQueueCount(),
    enabled: mounted && user.role === "manager",
    refetchInterval: 5000,
  });

  function changeUser(value: string) {
    const next = USERS.find((u) => u.name === value) || USERS[0];
    setUser(next);
  }

  return (
    <header className="sticky top-0 z-40 border-b bg-background/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-background/80">
      <nav className="mx-auto flex max-w-7xl flex-wrap items-center gap-4 py-3">
        <Link to="/" className="text-lg font-semibold tracking-tight">
          Contas a Pagar
        </Link>
        <div className="flex flex-1 flex-wrap items-center gap-4 text-sm">
          <Link to="/" activeProps={{ className: "font-semibold underline" }}>
            Notas
          </Link>
          <Link
            to="/exemplos"
            activeProps={{ className: "font-semibold underline" }}
          >
            Exemplos
          </Link>
          <Link
            to="/pedidos"
            activeProps={{ className: "font-semibold underline" }}
          >
            Pedidos
          </Link>
          <Link
            to="/admin"
            activeProps={{ className: "font-semibold underline" }}
            className="flex items-center gap-1"
          >
            Admin
            {user.role === "manager" && (queue.data?.count ?? 0) > 0 && (
              <Badge variant="destructive" className="h-5 px-1.5 text-xs">
                {queue.data?.count}
              </Badge>
            )}
          </Link>
        </div>
        <div className="flex items-center gap-2">
          <CircleUserRound className="size-4 text-muted-foreground" />
          <Select value={user.name} onValueChange={changeUser}>
            <SelectTrigger className="w-48" aria-label="Usuário">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {USERS.map((u) => (
                <SelectItem key={u.name} value={u.name}>
                  {u.name} ({u.role === "manager" ? "Gestor" : "Operadora"})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </nav>
    </header>
  );
}
