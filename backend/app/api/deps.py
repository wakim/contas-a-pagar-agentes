"""Dependências compartilhadas da API."""

from fastapi import Header, HTTPException


def require_manager(
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
) -> None:
    # Isto NÃO é autenticação de verdade: é só um papel simulado para dev.
    if x_user_role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Apenas o gestor pode executar esta ação.",
        )
