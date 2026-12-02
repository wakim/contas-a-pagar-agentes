export type UserRole = "operator" | "manager";

export interface AppUser {
  name: string;
  role: UserRole;
}

export const USERS: AppUser[] = [
  { name: "Ana", role: "operator" },
  { name: "Bruno", role: "manager" },
];

const STORAGE_KEY = "app-user";

/** Lê do localStorage no navegador; no servidor devolve a operadora padrão. */
export function readUser(): AppUser {
  if (typeof window === "undefined") return USERS[0];
  try {
    const saved = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "null");
    if (saved && (saved.role === "operator" || saved.role === "manager")) {
      return saved as AppUser;
    }
  } catch {
    // valor corrompido: usa o padrão
  }
  return USERS[0];
}

export function saveUser(user: AppUser): void {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(user));
}
