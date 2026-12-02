import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { readUser, saveUser, type AppUser } from "@/lib/user";

interface UserContextValue {
  user: AppUser;
  setUser: (user: AppUser) => void;
  mounted: boolean;
}

const UserContext = createContext<UserContextValue | null>(null);

/** Estado global do usuário simulado; trocar no cabeçalho reflete em toda a UI. */
export function UserProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<AppUser>(() => readUser());
  const [mounted, setMounted] = useState(false);
  const queryClient = useQueryClient();

  useEffect(() => {
    setUserState(readUser());
    setMounted(true);
  }, []);

  const setUser = useCallback(
    (next: AppUser) => {
      setUserState(next);
      saveUser(next);
      void queryClient.invalidateQueries({ queryKey: ["admin-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["admin-queue-count"] });
    },
    [queryClient],
  );

  const value = useMemo(
    () => ({ user, setUser, mounted }),
    [user, setUser, mounted],
  );

  return <UserContext.Provider value={value}>{children}</UserContext.Provider>;
}

export function useUser(): UserContextValue {
  const context = useContext(UserContext);
  if (!context) throw new Error("useUser precisa estar dentro de UserProvider");
  return context;
}
