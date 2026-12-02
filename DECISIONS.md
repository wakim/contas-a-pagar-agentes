# Decisões do projeto

Registro de escolhas feitas durante a implementação. Atualizado ao longo das etapas.

## Ambiente (Etapa 0)

- O Docker Desktop **não** estava instalado nem no PATH nesta máquina, apesar do
  enunciado. Estava disponível o **Podman 6.1.4** (com máquina Hyper-V já
  rodando). Para que `docker compose up -d` funcione como especificado, criei um
  pequeno shim `docker.cmd` em `%LOCALAPPDATA%\Programs\bin` que repassa os
  comandos para o Podman (`docker compose ...` → `podman compose ...`). O
  `docker-compose.yml` continua sendo um arquivo Compose padrão, compatível com
  Docker Desktop em outras máquinas.
- O Node.js 26 LTS também não estava instalado. Instalei a versão
  **26.14.0 (Lithium)** em `%LOCALAPPDATA%\Programs\node26` a partir do site
  oficial e coloquei esse diretório no PATH do usuário.

- O `postgres:19` (como o `postgres:18`) exige que o volume seja montado em
  `/var/lib/postgresql`, não em `/var/lib/postgresql/data`. Ajustei o
  `docker-compose.yml`; é uma correção de compatibilidade, não uma troca de
  versão.

## Plano B de compatibilidade (Etapa 0)

- **Python 3.15 → 3.14.** `uv sync` com Python 3.15.2 falha ao compilar
  `zstandard==0.25.0` (dependência transitiva de `langsmith` → `langchain-core`
  → `langgraph`): a versão mais recente só publica wheels até `cp314`, e não há
  compilador Microsoft C++ na máquina. Conferi no índice PyPI que não existe
  wheel `cp315`. Apliquei o Plano B da especificação: `backend/.python-version`
  e `requires-python` passaram para 3.14 (a versão instalada é 3.14.10). Para
  voltar a 3.15 no futuro basta instalar o "Microsoft C++ Build Tools" ou
  aguardar um wheel `cp315` do zstandard e restaurar os dois arquivos.
- `uv tree --outdated` aponta apenas `uuid-utils 0.20.0 → 1.3.0`, mas o
  `langsmith` instalado restringe `uuid-utils<1.0`; a versão 0.20.0 já é a
  mais recente permitida. Não forcei o upgrade (evita quebrar a dependência).

## Frontend (Etapa 0)

- O CLI `npx @tanstack/cli@latest create frontend --add-ons tanstack-query,shadcn -y`
  funcionou (o add-on `shadcn` existe na versão atual). Depois ajustei os
  aliases de `components.json` de `#/` para `@/`, como pede a especificação.
- `frontend/.git` (criado pelo CLI) foi removido: o projeto inteiro é um único
  repositório git na raiz.
- O template de demonstração (`about`, `demo`, Header/Footer/ThemeToggle foi
  substituído pelo cabeçalho do app) foi removido.

## Banco e domínio (Etapa 1)

- As tabelas são criadas com `Base.metadata.create_all(engine)` no startup;
  não há Alembic neste projeto, conforme a especificação.
- Só é validado o CNPJ **numérico** (14 dígitos). O formato alfanumérico da
  Receita Federal fica como melhoria futura.
- `samples/fixtures.json` é gerado pelo `scripts/seed.py` com semente fixa
  (`20261115`), para os PDFs de exemplo e o banco usarem os mesmos CNPJs.

## A definir nas próximas etapas

(As decisões de modelagem, API e frontend serão registradas aqui.)
