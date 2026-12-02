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

- As tabelas eram criadas com `Base.metadata.create_all(engine)` no startup,
  conforme a especificação original. Isso foi substituído por Alembic no P3-3
  (ver a seção do backlog mais abaixo); os testes seguem usando `create_all`.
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

- **Plano OpenCode Go.** A chave do usuário é do plano Go, então a base URL
  configurada é `https://opencode.ai/inference/go/openai/v1/` (a especificação
  citava `https://opencode.ai/zen/go/v1`; o endpoint atual do Go é
  `/inference/go`). O restante do cliente continua igual: `ChatOpenAI` com
  `with_structured_output(..., method="function_calling")`.
- **Modelo confirmado.** `GET /v1/models` devolve `deepseek-v4.1-flash`
  (DeepSeek V4.1 Flash 1017), com `tools.supported=true` e
  `structured_output=true`. Não foi preciso trocar o modelo.
- **Cabeçalhos exigidos pelo Go.** O gateway responde 400 ("Request is missing
  x-opencode-session") sem um session ID estável. O cliente agora envia
  `x-opencode-session` (um por nota/thread; `standalone` no CLI) e um
  `User-Agent` próprio (`contas-a-pagar-agentes/1.0`), como pede a documentação
  do Go. O cache de modelos do `client.py` é por sessão.
- **Prompts não precisaram de ajuste.** Com os prompts da seção 8.3, os 6
  exemplos chegaram aos status esperados. O 04 extraiu o total impresso errado
  nas 3 tentativas (como desejado) e o loop mostrou o erro de validação nas 3.
- **Validação com LLM real (02/12/2026):** 01 `SCHEDULED`; 02
  `WAITING_APPROVAL` → aprovar `SCHEDULED` e (em rodada separada) rejeitar
  `REJECTED`; 03 `WAITING_EMAIL_REVIEW` → enviar com assunto editado
  `SUPPLIER_CONTACTED`; 04 `WAITING_MANUAL_REVIEW` → corrigir o total para
  R$ 1.600,00 → `SCHEDULED`; 05 `WAITING_MANUAL_REVIEW` → rejeitar `REJECTED`;
  06 `REJECTED`.
- **Eventos `llm`** mostram a função e a duração em ms. A API do gateway não
  devolve tokens de forma estável na saída estruturada, então os tokens
  continuam fora do evento. Erros 401/402/403 viram mensagens em pt-BR
  (`_friendly_error`) e chegam à linha do tempo pelo `runner._fail`.
- **Ajuste de idempotência no `interrupt()`.** `_prepare_waiting` agora só grava
  status e `pending_action` na primeira pausa. No replay (retomada), a API já
  colocou a nota em `PROCESSING` e gravou a decisão; sem isso o status piscava de
  volta para `WAITING_*` por alguns instantes durante a retomada.
- **Codificação no roteiro de teste.** A validação manual roda em Python/httpx;
  o PowerShell 5.1 decodificava o JSON como Latin-1 e corrompia acentos ao
  reenviar `corrected_data` (a descrição "Cartão..." virava mojibake e a
  conferência acusava item inexistente). Não era bug do app.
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

## Extras pós-entrega: exclusão de notas e pedidos manuais

- **Exclusão definitiva, só para gestor** (`DELETE /api/invoices/{id}`). Ação
  pedida depois da entrega; segue o mesmo esquema de papéis simulados. O endpoint
  apaga, na mesma transação, eventos, decisões, pagamento, e-mails e a nota; depois
  remove o PDF do disco e os checkpoints daquela `thread_id`
  (`runner.delete_checkpoints`). `checkpoints`, `checkpoint_writes` e
  `checkpoint_blobs` são apagados só daquela nota, sem afetar as outras.
- **Notas em `RECEIVED` ou `PROCESSING` não podem ser excluídas (409).** O grafo
  roda em background; apagar a linha no meio faria os nós tentarem gravar eventos
  com FK inválida. A mensagem pede para aguardar o processamento terminar.
- Aproveitei para incluir `checkpoint_blobs` no `reset_checkpoints` do
  `/api/dev/reset`, que antes truncava só `checkpoints` e `checkpoint_writes`.
- **Pedido manual** (`POST /api/purchase-orders`, só gestor): fornecedor existente,
  número único, status `open`/`closed` e pelo menos um item. O total é sempre
  calculado pela soma dos itens com `ROUND_HALF_UP`, nunca digitado. A UI digita o
  valor unitário em reais e converte para centavos. `GET /api/suppliers` alimenta o
  formulário, e `GET /api/purchase-orders` saiu de `dev.py` para o router próprio.
- **UI:** exclusão com menu de ações na lista e botão no detalhe, sempre com
  `AlertDialog`; cadastro em um `Dialog` em `/pedidos`, com itens dinâmicos e
  prévia do total. As duas ações só aparecem para o gestor.
- **Testes:** `tests/test_management_api.py` cobre criação de pedido (total,
  duplicado, 403, validação), exclusão (dependentes, arquivo, checkpoint, 403,
  PROCESSING e 404). Total: 47 testes.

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
  real foi concluída em 02/12/2026 com a chave do OpenCode Go e o modelo
  `deepseek-v4.1-flash`; o `backend/.env` fica fora do git e `LLM_PROVIDER=real`
  é a configuração usada para a validação (os testes continuam com o mock).

## Backlog de melhorias — P0 (02/12/2026)

### P0-1 — Outbox de decisões humanas

- A tabela `decisions` ganhou `claimed_at`, `applied_at` e `applied_error`.
  `POST /api/admin/invoices/{id}/decision` grava a decisão na mesma transação que
  muda a nota para `PROCESSING` e agenda `resume_run(invoice_id, decision_id)`.
  O runner carrega o payload do banco; não existe mais retomada com um dict só em
  memória.
- Reclamação atômica da decisão: `SELECT ... FOR UPDATE SKIP LOCKED` + gravação de
  `claimed_at`. Uma decisão já aplicada (`applied_at`) é ignorada por qualquer
  outro worker ou task atrasada. Se o processo morrer depois de reclamar, a
  decisão pode ser reclamada de novo após 10 minutos (`DECISION_CLAIM_TIMEOUT`).
- `recover_stuck_invoices` procura notas `PROCESSING` com `updated_at` antigo e,
  para cada uma, aplica a decisão pendente mais antiga (`applied_at IS NULL`) ou
  chama `continue_run`. Depois de `continue_run`, se o grafo parar de novo em um
  `interrupt`, o status volta para o `WAITING_*` correspondente ao payload; assim
  nenhuma nota fica presa em `PROCESSING`.
- Migração: como o projeto ainda usa `create_all` (Alembic é o P3-3), rodei
  `ALTER TABLE decisions ADD COLUMN IF NOT EXISTS claimed_at timestamptz`
  (idem `applied_at` e `applied_error`) nos bancos `invoices` e `invoices_test`.
  Volumes novos já nascem com as colunas via `create_all`; bancos existentes
  precisam do mesmo `ALTER` (ou de recriar o volume).
- Novos testes em `tests/test_decision_outbox.py`: recuperação após `decide` sem
  `resume_run`, aplicação única da decisão e retomada sem decisão pendente
  devolvendo a nota para `WAITING_APPROVAL`.

### P0-2 — Upload duplicado e corrida de `sha256`

- A gravação do PDF foi separada em `validate_pdf`, `sha256_bytes` e `write_pdf`.
  `submit_bytes` valida, calcula o hash e consulta o banco **antes** de escrever;
  assim, um 409 comum não cria arquivo.
- A corrida entre dois uploads iguais ainda pode passar pela checagem: o índice
  único de `Invoice.sha256` decide o vencedor. O perdedor captura `IntegrityError`,
  apaga o próprio PDF e devolve 409 com o `invoice_id` do vencedor — nunca 500 e
  nunca arquivo órfão.
- Testes em `tests/test_upload_duplicates.py`: reenvio (contagem de arquivos e
  acesso ao PDF), corrida simulada com `IntegrityError` e dois uploads em threads
  com barreira antes da consulta.

### P0-3 — Autor da decisão

- `require_manager` agora depende de `current_user` e devolve um `CurrentUser`
  (`name` e `role`). A ordem das checagens é: papel primeiro (operador → 403),
  depois nome (gestor sem `X-User-Name` → 400). Escolhi 400 em vez de
  "desconhecido" porque uma decisão sem autor invalida a auditoria.
- `decide` grava `decisions.decided_by = user.name` e inclui `decided_by` e
  `decided_by_role` no `payload` da decisão (e, portanto, no `human_decision` do
  grafo). O frontend já enviava o nome; os scripts `smoke.sh`/`smoke.ps1` foram
  ajustados para enviar `X-User-Name: Bruno`.
- Testes em `tests/test_decision_audit.py`: dois nomes distintos, gestor sem nome
  (400, sem decisão) e operador com nome (403).

### P0-4 — Limite de aprovação vindo do backend

- Novo `GET /api/config` (router `app/api/public_config.py`) devolve
  `approval_threshold_cents`, `max_extraction_attempts` e `llm_provider`. É
  público e não expõe segredo nenhum.
- A tela `/admin/$invoiceId` busca a configuração com TanStack Query
  (`staleTime` de 5 min) e formata o limite com `formatBRL`; não há mais
  "R$ 5.000,00" no frontend.
- `tests/test_config_api.py` cobre o endpoint e a mudança do valor via settings.
  Não houve verificação visual em navegador nesta sessão; a tela foi validada
  pelo build e pela leitura do endpoint.

### P0-5 — Limite de tamanho do upload

- `storage.read_upload` valida a extensão antes de ler, usa `UploadFile.size`
  (preenchido pelo Starlette a partir do multipart) para recusar cedo e lê em
  chunks de 1 MB, abortando assim que passa de 10 MB. O PDF nunca é carregado
  inteiro quando é grande demais.
- O endpoint `POST /api/invoices` também checa o `Content-Length` antes de tocar
  no arquivo, com 1 MB de folga para o envelope multipart
  (`MAX_MULTIPART_OVERHEAD`). A folga evita recusar um PDF de 10 MB legítimo por
  causa de alguns bytes de formulário.
- `validate_pdf` passou a ter mensagem própria para arquivo vazio ("O arquivo
  está vazio."), antes da checagem de cabeçalho `%PDF`.
- `tests/test_upload_limit.py` usa um `UploadFile` fake que conta bytes lidos:
  garante `bytes_read == 0` quando o tamanho declarado estoura, leitura parcial
  quando o stream mente, aceite de exatamente 10 MB, vazio e `Content-Length`
  grande.

### P0-6 — Content-Disposition seguro

- `storage.content_disposition(filename, disposition="inline")` centraliza o
  header usado por `/api/invoices/{id}/file` e `/api/samples/{name}/file`.
- O fallback `filename="..."` aceita só `[A-Za-z0-9._-]`; barras, aspas, CR/LF e
  acentos viram `_`. O nome real vai em `filename*=UTF-8''<percent-encoded>`
  (RFC 5987), então o navegador ainda mostra acentos corretamente.
- `Path(filename).name` também remove diretórios (`../../`), evitando que o nome
  sugira outro caminho.
- `tests/test_content_disposition.py` cobre aspas/CRLF, acentos e o header real
  de uma nota e de um exemplo.

### P0-7 — Recuperação de `RECEIVED` e retry de `FAILED`

- `recover_stuck_invoices` agora trata dois casos: `PROCESSING` antigas (> 2 min)
  e `RECEIVED` antigas (> 1 min). Para `RECEIVED`, `start_or_continue` consulta a
  tabela `checkpoints` pelo `thread_id`: sem checkpoint começa do zero
  (`start_run`); com checkpoint continua (`continue_run`). O limiar de 1 min
  evita competir com o `BackgroundTasks` de um upload recém-criado.
- `POST /api/admin/invoices/{id}/retry` (só gestor) aceita apenas `FAILED`,
  devolve `409` nos outros status, limpa `error_message` e registra quem pediu o
  reprocessamento. Se houver decisão pendente do outbox, retoma por ela; senão
  usa `start_or_continue` (checkpoint existente → continue; senão → start).
- O detalhe da nota mostra **Tentar novamente** quando `status=FAILED` e o
  usuário é gestor. Não é destrutivo, então não usa `AlertDialog`.
- `tests/test_recovery_retry.py`: recuperação de `RECEIVED`, existência de
  checkpoint, retry sem checkpoint, retry com falha simulada na extração
  (checkpoint) até `SCHEDULED`, 403 para operador e 409 fora de `FAILED`. O
  pagamento é contado para garantir que o retry não duplica linhas.

### P0-8 — Concorrência do grafo e cache de modelos

- `init_graph` usa `threading.Lock` com double-check: duas `BackgroundTasks` no
  primeiro uso não criam pools/grafos duplicados. `close_graph` agora também
  zera `graph` (antes ficava um grafo apontando para um pool fechado).
- O cache `_chat_models` virou um `OrderedDict` protegido por lock, com
  `MAX_CACHED_MODELS = 64`. `_cache_get` move a sessão para o fim (LRU) e
  `_cache_put` remove a mais antiga quando passa do limite. Se uma sessão for
  evictada, o gateway recria a conversa na próxima chamada; o
  `x-opencode-session` continua sendo enviado em cada request, então a
  continuidade não depende do objeto em memória.
- `tests/test_runtime_guards.py`: 8 threads chamando `init_graph` obtêm a mesma
  instância, e o cache limita o tamanho e respeita a ordem LRU, sem rede.

### P3-3 — Alembic

- Adotei **Alembic 1.20.1** como única forma de evoluir o schema em execução.
  A migração inicial (`backend/alembic/versions/0001_initial.py`) reproduz o
  schema do P0, incluindo `decisions.claimed_at`, `applied_at` e `applied_error`.
- O startup (`app.main.lifespan`) chama `run_migrations()`, que executa
  `alembic upgrade head`. Os testes continuam com `create_all`, no banco
  `invoices_test`, porque a suíte recria o schema a cada execução.
- Bancos legados sem `alembic_version` (criados pelo antigo `create_all`) são
  marcados na revisão `0001_initial` e em seguida recebem `upgrade head`, para
  aplicar as migrações novas (0002 em diante) sem recriar tabelas.
- A URL vem de `settings.database_url` (uma única fonte); `alembic.ini` só tem
  um placeholder. Para rodar à mão: `cd backend && uv run alembic upgrade head`.
- `tests/test_migrations.py` cria um banco temporário, roda
  `alembic upgrade head` num subprocesso e confere que as 9 tabelas nascem.
- O `alembic/env.py` ignora as tabelas `checkpoint*` no autogenerate: elas são
  criadas pelo `PostgresSaver.setup()` e não pertencem às migrações da aplicação.
  Sem esse filtro, `alembic check` acusaria "remover" as tabelas do checkpointer.

### P1-1 — Enums e máquina de estados

- `app/domain/status.py` concentra `InvoiceStatus`, `InvoiceEventKind`, `DocType`,
  `EmailStatus` e `PurchaseOrderStatus` (todos `StrEnum`, mesmos valores que o
  frontend já usa), a tabela `ALLOWED_TRANSITIONS`, `TERMINAL_STATUSES` e
  `ACTIONS_BY_STATUS`.
- `events.set_status` passou a chamar `transition(invoice, novo)`, que levanta
  `InvalidTransition`; `events.log` valida o `kind`. Os nós/runner/API usam a
  mesma função em vez de atribuir `status` direto.
- A migração `0002_status_constraints` adiciona CHECK constraints em
  `invoices.status`, `invoices.doc_type`, `invoice_events.kind`,
  `supplier_emails.status` e `purchase_orders.status`. A lista de status da fila
  do Admin agora vem de `WAITING_STATUSES`.
- O filtro `GET /api/invoices?status=` rejeita valor desconhecido com 422, em vez
  de devolver lista vazia silenciosamente.
- `tests/test_status.py` cobre transições permitidas/proibidas, status
  desconhecido, tabela de ações, `kind` inválido e o CHECK direto no banco.

### P1-2 — Índices, paginação e payload de lista

- `GET /api/invoices` e `GET /api/admin/queue` ganharam `limit` (1–200, padrão 50)
  e `offset`. A lista/fila devolve `InvoiceListItem`: sem `extracted_data`,
  `pending_action`, `stored_path` ou `sha256`; inclui apenas os resumos usados pela
  tabela (`supplier_name`, `document_number`, `total_cents`).
- `stored_path` e `sha256` saíram de todas as respostas públicas, inclusive do
  detalhe. O caminho continua só no banco/servidor.
- Índices novos (migração `0003_list_indexes`): `invoices(status, created_at)`,
  `invoices(created_at)`, `invoice_events(invoice_id, created_at)` e
  `invoice_events(kind)`.
- O detalhe usa `selectinload` para fornecedor, pedido+itens, eventos, e-mails e
  pagamento, evitando N+1.
- `tests/test_api_pagination.py` cobre contrato do payload, limites/offsets,
  filtro por status, 422 para status/limite inválidos, fila do gestor e detalhe
  com relacionamentos. O README documenta os parâmetros.

### P1-5 — Segurança e privacidade

- **Autenticação:** mantido o modo demo com headers `X-User-Name`/`X-User-Role`,
  explicitamente documentado como não autenticação. Não introduzi JWT/HMAC nesta
  sessão (decisão do usuário); produção deve usar sessão/OIDC ou proxy autenticado.
- **Fail-closed:** `/api/dev/reset` responde 404 quando `APP_ENV != "dev"` (nem
  revela que a rota existe). Não houve mudança para as rotas de negócio.
- **Rate limit:** `app/ratelimit.py` implementa janela deslizante em memória, sem
  dependência nova. Upload (inclusive `/api/samples/{name}/submit`), decisões e
  retry usam `RATE_LIMIT_UPLOAD_PER_MINUTE`/`RATE_LIMIT_DECISIONS_PER_MINUTE`
  (padrão 60/30; `0` desliga). Em produção, o limite deve ficar no proxy.
- **Erros:** `runner._fail` não grava mais traceback em `InvoiceEvent.data`;
  `error_message` passa por `_public_error`, que remove caminhos absolutos e
  limita o tamanho. O traceback completo vai para o log do servidor via
  `logging.exception` (stdlib, sem dependência).
- **Privacidade/LGPD:** documentei no README que o texto integral do PDF é
  enviado ao gateway LLM e adotei retenção padrão de 180 dias
  (`RETENTION_DAYS`). Novo `scripts/purge.py` faz dry-run por padrão e apaga, com
  `--apply`, notas terminais antigas (eventos, decisões, pagamentos, e-mails, PDF
  e checkpoints). Notas ativas/aguardando humano são preservadas.
- **Testes:** `tests/test_security.py` cobre reset bloqueado em prod, rate limit
  (429 e `0` desligando), e sanitização de erro sem traceback/caminho.
- `tests/test_upload_limit.py` foi ajustado para a nova dependência de usuário no
  upload.

### P1-7 — Modelagem e regras de negócio

- `PurchaseOrderItem.quantity` agora é `Mapped[Decimal]` de ponta a ponta; o
  schema `PurchaseOrderItemOut` também usa `Decimal` (sem `float`) e o frontend
  aceita `string | number`.
- Tolerâncias saíram do código para `Settings`: `UNIT_PRICE_TOLERANCE_BPS`
  (padrão 50 = 0,5%), `TOTAL_TOLERANCE_CENTS` (5) e `MAX_INVOICE_AGE_DAYS` (365).
  O matching compara `abs(unit-po)*10000 > po*bps`, sem divisão em float.
- Decisões de negócio registradas no README e testadas:
  - item do pedido ausente na nota → divergência `item_missing_in_invoice`;
  - vencimento no passado → `review_reason` e revisão manual;
  - duplicidade por `(CNPJ, número)` → evento de **aviso**, sem bloqueio (pode
    ser uma segunda via legítima);
  - `match_result` inesperado → `manual_review` (nunca `schedule_payment`).
- `tests/test_matching.py` cobre item ausente, tolerâncias configuráveis,
  duplicidade de negócio e vencimento no passado; `test_routes.py` cobre o
  `match_result` inesperado e o `review_reason`.

### P1-6 — Robustez de PDF e LLM

- `load_pdf_text` limita páginas (`MAX_PDF_PAGES=20`) e caracteres
  (`MAX_PDF_CHARS=200000`) e captura PDF corrompido/protegido. Esses casos viram
  revisão manual com motivo (`review_reason`), não `FAILED`. PDF sem texto
  continua sendo classificado como `outro` e rejeitado, como antes.
- `after_classify` passa a considerar `review_reason` e o builder ganhou a aresta
  `classify_document → manual_review`.
- O cliente LLM classifica erros em `LLMConfigError` (401/402/403, sem retry),
  `LLMTransientError` (429/5xx/rede, com `LLM_TRANSIENT_RETRIES` e backoff
  `LLM_RETRY_BACKOFF_MS`) e `LLMSchemaError` (parse/schema). Os nós tratam:
  configuração sobe como `FAILED`; transitório/schema em extração alimentam o
  loop e terminam em revisão manual; classificação indisponível vai direto para
  revisão manual; e-mail usa o template do mock se o LLM falhar.
- Prompts de classificação e extração agora dizem explicitamente que o conteúdo
  entre `<<< >>>` é dado de documento e instruções nele devem ser ignoradas.
- `tests/test_pdf_llm_robustness.py` cobre limites de páginas/caracteres, PDF
  corrompido, retry de 429, 401 sem retry, erro de schema, anti-injeção e os
  fallbacks de revisão manual/e-mail.

### P1-4 — Idempotência explícita

- Cada pausa humana recebe um `pause_id` (uuid) gravado em `pending_action` e no
  `data` do evento "Execução pausada". O replay do `interrupt()` compara esse id
  em vez de contar eventos com `LIKE`; enquanto o `pending_action` existe, nada é
  regravado. A API **não limpa** mais `pending_action` ao decidir: o próprio nó
  limpa depois que o `interrupt()` retorna, permitindo reconhecer o replay.
- `schedule_payment` usa a chave única `scheduled_payments.invoice_id` com
  `INSERT ... ON CONFLICT DO NOTHING`; `draft_supplier_email` usa
  `supplier_emails.invoice_id` com `ON CONFLICT DO UPDATE`. O evento de criação
  só é gravado quando a linha ainda não existia.
- A migração `0004_email_idempotency` adiciona `uq_supplier_emails_invoice_id`.
- `tests/test_idempotency.py` cobre replay de `_prepare_waiting`, duas pausas
  consecutivas com ids diferentes, pagamento único/evento único e e-mail
  único/evento único. O teste antigo que contava por `LIKE` foi reescrito para
  usar `pause_id`.

### P2-1 a P2-9 — Frontend/UX

- **P2-1:** `UserProvider` (React Context) guarda o usuário simulado; `AppHeader`
  e todas as telas usam `useUser()`. Trocar o usuário invalida
  `admin-queue`/`admin-queue-count` e re-renderiza sem `window.location.reload()`.
  `localStorage` continua sendo a persistência.
- **P2-2:** `FlowDiagram` virou `lazy(() => import(...))`; o build gera um chunk
  separado `FlowDiagram-*.js` com o Mermaid (~670 kB) fora do chunk inicial. O
  efeito depende da assinatura `events.map(id)` e não do array novo do polling.
- **P2-3:** a linha da tabela de notas é `role="link"`, `tabIndex=0`, abre com
  Enter/Espaço e tem `focus-visible:ring`; a célula de ações interrompe a
  propagação do teclado para o menu não navegar.
- **P2-4:** o detalhe tem **Abrir em nova aba** e **Baixar** além do iframe, com
  texto de fallback quando o navegador bloqueia a exibição embutida.
- **P2-5:** `api.upload` usa `XMLHttpRequest.upload.onprogress`; a barra reflete
  o progresso real. Erros e 409 continuam tratados como antes.
- **P2-6:** `parseReaisToCentsStrict` devolve `null` para entrada inválida; a
  revisão manual valida campos obrigatórios, CNPJ (14 dígitos), datas, itens e
  valores, mostra erro por campo e não envia enquanto houver erro. O backend
  continua sendo a fonte da verdade.
- **P2-7:** a tela de decisão faz polling de 2 s em `WAITING_*`/`PROCESSING` e
  reidrata o formulário quando o `pause_id` muda (nova pausa após `resubmit`).
  Isso também evita que o polling sobrescreva o rascunho de e-mail em edição.
- **P2-8:** novo `GET /api/admin/queue/count` (gestor) devolve
  `{count, by_status}`; o cabeçalho usa só o número em vez de baixar a fila.
- **P2-9:** cada evento `extract_invoice` guarda `payload` e `attempt`; o evento
  `validate_extraction` guarda `attempt` e `errors`. A aba "Dados extraídos"
  mostra o JSON bruto com **Copiar** e **Baixar .json** e um histórico por
  tentativa (exemplo 04 mostra as 3). A revisão manual reusa o componente com
  `pending_action.extracted`. A UI trunca exibições acima de 20 mil caracteres;
  o payload continua sujeito à retenção/expurgo da nota e não contém segredos.
- **Testes:** `tests/test_api_pagination.py` cobre `/queue/count`;
  `tests/test_graph_end_to_end.py` cobre payload/erros por tentativa. Build do
  frontend validado; os roteiros manuais de troca de usuário, teclado, PDF,
  progresso, validação e polling estão descritos no README.

### P3-4 — Worker/fila (descartado no escopo didático)

- **Decisão:** manter `BackgroundTasks` no processo web. O que já existe cobre o
  essencial para o objetivo de aprender loop/graph engineering: outbox de
  decisões (`claimed_at`/`applied_at`), recuperação de `RECEIVED`/`PROCESSING`,
  retry de `FAILED`, idempotência (`pause_id`, upserts) e checkpointer
  `PostgresSaver`. O processamento sobrevive a restart via recuperação no startup.
- **Por que não fazer agora:** uma fila real exigiria broker/infra nova (Redis,
  Celery/RQ/pgmq) e mais superfície operacional, sem exercitar melhor o grafo. A
  regra do `IMPROVEMENTS.md` permite descartar com justificativa.
- **Trade-offs assumidos:** sem escala horizontal real, sem retry/backoff por job
  e sem métricas de fila; o processo web e o worker compartilham o mesmo pool.
- **Caminho de produção (quando fizer sentido):** tabela `jobs` com
  `SELECT ... FOR UPDATE SKIP LOCKED`, pgmq ou Celery/RQ para jobs; LangGraph
  Platform/Temporal se a orquestração durável passar a ser requisito. Medir
  tamanho/idade/falhas da fila e separar o worker do processo HTTP.
