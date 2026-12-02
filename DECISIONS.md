# Decisões do projeto

Registro de escolhas feitas durante a implementação. Atualizado ao longo das etapas.

## Ambiente (Etapa 0)

- **Decisão do usuário: usar Podman.** O Docker Desktop não estava instalado;
  o **Podman 6.1.4** já estava disponível (máquina Hyper-V rodando). Todos os
  comandos de subida do banco usam `podman compose up -d`. O arquivo
  `docker-compose.yml` continua sendo um Compose padrão, aceito pelo Podman.
  Um shim temporário `docker.cmd` criado durante a exploração foi removido.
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
- O template de demonstração foi removido: rotas `about` e `demo`, e os
  componentes Header/Footer/ThemeToggle antigos (substituídos pelo cabeçalho do
  app, `AppHeader`).

## Banco e domínio (Etapa 1)

- As tabelas são criadas com `Base.metadata.create_all(engine)` no startup;
  não há Alembic neste projeto, conforme a especificação.
- Só é validado o CNPJ **numérico** (14 dígitos). O formato alfanumérico da
  Receita Federal fica como melhoria futura.
- `samples/fixtures.json` é gerado pelo `scripts/seed.py` com semente fixa
  (`20261115`), para os PDFs de exemplo e o banco usarem os mesmos CNPJs.

## Grafo e LLM (Etapa 2)

- Confirmei na versão instalada (`langgraph-checkpoint-postgres 3.2.1`) que
  `PostgresSaver` aceita um `psycopg_pool.ConnectionPool` diretamente
  (`Conn = psycopg.Connection | ConnectionPool`); a configuração recomendada
  (`autocommit=True`, `prepare_threshold=0`, `row_factory=dict_row`) foi mantida
  e `setup()` é chamado uma vez no startup.
- Os nós com `interrupt()` gravam status e `pending_action` **antes** da pausa,
  de forma idempotente. A sessão do banco é fechada antes do `interrupt()`, para
  não ficar presa durante a espera. Como a API muda o status para `PROCESSING`
  antes de retomar, a deduplicação do evento "Execução pausada" compara a
  contagem de pausas e de decisões humanas daquele nó (Etapa 5).
- Tokens de entrada/saída não são reportados de forma confiável pela saída
  estruturada do `ChatOpenAI`; os eventos `llm` registram função e duração em ms.
- O mock troca dois dígitos do total na primeira tentativa quando
  `MOCK_FIRST_ATTEMPT_ERROR=true`, para que o loop extrair → validar apareça
  mesmo sem chave de API.

## API (Etapa 3)

- Os papéis `operator`/`manager` vêm dos headers `X-User-Name` e `X-User-Role`.
  **Isto não é autenticação de verdade**: qualquer cliente pode enviar o header.
  Só serve para desenvolvimento; o README deixará isso explícito.
- O roteiro de verificação existe em `scripts/smoke.sh` (Git Bash/WSL) e também
  em `scripts/smoke.ps1` (PowerShell), porque o ambiente é Windows. Ambos foram
  executados com sucesso.
- Upload duplicado devolve HTTP 409 com `detail` contendo `message` e
  `invoice_id`, para o frontend linkar a nota existente.
- `GET /api/graph` expõe o Mermaid gerado pelo próprio grafo compilado, sem
  duplicar o diagrama no código.

## Frontend (Etapas 4–5)

- Os dados são buscados **no navegador** com TanStack Query chamando o FastAPI
  direto (`VITE_API_URL`); não usamos server functions do TanStack Start. As
  rotas de dados usam `ssr: false` para evitar divergência entre servidor e
  cliente.
- O usuário/papel fica no `localStorage` (`app-user`) e é enviado em
  `X-User-Name`/`X-User-Role`. Reforçando: não é autenticação.
- O polling de 2 s só fica ativo enquanto alguma nota está em `RECEIVED` ou
  `PROCESSING`.
- O PDF é exibido em `<iframe>` apontando para a API; o upload usa o componente
  próprio `UploadDropzone` (sem biblioteca de dropzone).
- A rota `/admin` é `src/routes/admin/index.tsx` e a decisão é
  `src/routes/admin/$invoiceId.tsx`. Um `admin.tsx` na raiz viraria layout pai
  (sem `<Outlet />`), então a listagem não apareceria ao abrir a decisão.
- Datas são gravadas em UTC (`datetime.now(timezone.utc)`) para o navegador
  converter corretamente para o horário local; com `datetime.now()` ingênuo o
  "há quanto tempo" aparecia 3 h adiantado.
- O evento "Execução pausada" não é duplicado na retomada: o nó humano compara
  a quantidade de pausas e de decisões humanas daquele nó antes de gravar.

## LLM real, fluxo e recuperação (Etapa 6)

- **LLM real bloqueado**: `backend/.env` existe, mas `OPENCODE_API_KEY` está
  vazia. Não inventei chave nem li credenciais de outros lugares. Todo o caminho
  real (`ChatOpenAI` + `with_structured_output(function_calling)` + tratamento de
  401/402/403) está implementado; falta apenas a chave e a rodada dos 6 exemplos.
- A aba Fluxo usa **Mermaid 12.4.1** no navegador. O diagrama vem de
  `GET /api/graph`; o frontend acrescenta `classDef`/`class` para pintar os nós já
  visitados (azul) e o mais recente (amarelo) a partir dos eventos.
- Recuperação: no startup, notas em `PROCESSING` com `updated_at` há mais de
  2 minutos são retomadas com `graph.invoke(None, config)` e recebem o evento
  "Execução retomada após reinício.".
- Para testar a recuperação sem LLM real, adicionei `MOCK_DELAY_MS` (padrão 0):
  um atraso artificial no mock. O teste foi feito derrubando o uvicorn durante a
  extração, envelhecendo `updated_at` em 3 minutos e subindo de novo; a nota
  terminou em `SCHEDULED` a partir do checkpoint.

## Publicação no GitHub (pós-entrega)

- O repositório foi publicado em
  <https://github.com/wakim/contas-a-pagar-agentes>, branch `main`, usando o
  remote SSH `git@github.com:wakim/contas-a-pagar-agentes.git`.
- A branch local `master` foi renomeada para `main` antes do primeiro push, para
  coincidir com o padrão atual do GitHub.

## README e entrega (Etapa 7)

- O `README.md` documenta Podman como caminho principal, mas o
  `docker-compose.yml` continua compatível com Docker Desktop.
- `VERSIONS.md` foi gerado com as versões instaladas. A única dependência
  transitiva "atrás" é `uuid-utils` 0.20.0, limitada pelo `langsmith`.
- Os testes e o `npm run build` foram rodados no estado final. A rodada com LLM
  real permanece bloqueada pela `OPENCODE_API_KEY` ausente; ao preenchê-la, basta
  reiniciar o backend com `LLM_PROVIDER=real`.
