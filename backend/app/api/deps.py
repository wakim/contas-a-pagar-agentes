"""Dependências compartilhadas da API."""

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException


@dataclass(frozen=True)
class CurrentUser:
    """Usuário simulado pelos headers. Não é autenticação de verdade."""

    name: str
    role: str


def current_user(
    x_user_name: str | None = Header(default=None, alias="X-User-Name"),
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
) -> CurrentUser:
    return CurrentUser(
        name=(x_user_name or "").strip(),
        role=(x_user_role or "").strip(),
    )


def require_manager(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    # Isto NÃO é autenticação de verdade: é só um papel simulado para dev.
    # A ordem importa: operador recebe 403 mesmo sem nome; gestor sem nome recebe
    # 400, porque a decisão precisa de um autor para a auditoria.
    if user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Apenas o gestor pode executar esta ação.",
        )
    if not user.name:
        raise HTTPException(
            status_code=400,
            detail="Informe o nome do usuário no header X-User-Name.",
        )
    return user
