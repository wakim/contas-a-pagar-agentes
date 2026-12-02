# Versões exatas

Gerado ao final da Etapa 7. Os arquivos de lock (`backend/uv.lock` e
`frontend/package-lock.json`) guardam a árvore completa; abaixo estão os runtimes
e as dependências diretas.

## Runtimes

| Item | Versão |
|---|---|
| Python | **3.14.10** (Plano B; alvo original 3.15 — ver `DECISIONS.md`) |
| PostgreSQL | **19.0** (imagem `postgres:19`) |
| Node.js | **26.14.0** (LTS "Lithium") |
| npm | **11.21.3** |
| uv | **0.13.9** |
| Podman | **6.1.4** (usado no lugar do Docker Desktop) |

## Backend — dependências diretas

| Pacote | Versão |
|---|---|
| fastapi | 0.165.0 |
| uvicorn[standard] | 0.55.0 |
| python-multipart | 0.0.34 |
| pydantic-settings | 2.16.3 |
| sqlalchemy | 2.1.9 |
| alembic | 1.20.1 |
| psycopg[binary,pool] | 3.3.9 |
| langgraph | 1.2.25 |
| langgraph-checkpoint-postgres | 3.2.1 |
| langchain-openai | 1.8.5 |
| pdfplumber | 0.11.11 |
| reportlab | 5.1.3 |
| pytest (dev) | 9.2.0 |
| httpx (dev) | 0.29.0 |

## Frontend — dependências diretas

| Pacote | Versão instalada |
|---|---|
| @tailwindcss/typography | 0.5.20 |
| @tailwindcss/vite | 4.3.5 |
| @tanstack/devtools-vite | 0.8.7 |
| @tanstack/react-devtools | 0.10.15 |
| @tanstack/react-query | 5.108.4 |
| @tanstack/react-query-devtools | 5.108.4 |
| @tanstack/react-router | 1.170.46 |
| @tanstack/react-router-devtools | 1.167.4 |
| @tanstack/react-router-ssr-query | 1.167.3 |
| @tanstack/react-start | 1.170.0 |
| @types/node | 26.6.11 |
| @types/react | 19.3.3 |
| @types/react-dom | 19.3.0 |
| @vitejs/plugin-react | 6.3.1 |
| class-variance-authority | 0.7.1 |
| clsx | 2.1.1 |
| cn | 0.5.2 |
| lucide-react | 1.86.0 |
| mermaid | 12.4.1 |
| next-themes | 0.4.6 |
| radix-ui | 1.8.1 |
| react | 19.3.1 |
| react-dom | 19.3.1 |
| sonner | 2.0.8 |
| tailwind-merge | 3.7.3 |
| tailwindcss | 4.3.5 |
| tw-animate-css | 1.4.0 |
| typescript | 7.0.2 |
| vite | 8.4.1 |

## Observações de atualização

- `uv tree --outdated` não aponta pacotes atualizáveis, exceto
  `uuid-utils 0.20.0` (existe 1.3.0), que é limitado por
  `langsmith` (`uuid-utils<1.0`).
- `npm outdated` não aponta pacotes desatualizados.
- A validação da Etapa 6 (02/12/2026) usou o LLM real `deepseek-v4.1-flash` no
  gateway OpenCode Go (`https://opencode.ai/inference/go/openai/v1/`); nenhuma
  dependência foi adicionada ou atualizada por causa disso.
