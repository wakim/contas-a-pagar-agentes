# Contas a Pagar com Agentes

Sistema de contas a pagar que recebe PDFs de notas fiscais, processa cada nota
com um grafo de agentes (LangGraph + LLM) e pausa para decisões humanas quando
necessário. O operador envia notas; o gestor aprova, rejeita, revisa e-mails e
corrige dados na área Admin.

O LLM só é usado para **classificar**, **extrair** e **redigir e-mail**. As regras
de negócio (limite de valor, conferência com o pedido, validação de CNPJ e datas)
são código determinístico.

> **Repositório:** <https://github.com/wakim/contas-a-pagar-agentes> (branch `main`)

---

## Stack

| Camada | Tecnologia |
|---|---|
| Frontend | React + TypeScript + TanStack Start + TanStack Query + Tailwind + shadcn/ui |
| Backend | Python + FastAPI (endpoints síncronos) + Uvicorn |
| Agentes | LangGraph com checkpointer PostgresSaver |
| LLM | OpenCode (Zen ou Go, compatível com OpenAI) via `langchain-openai` |
| Banco | PostgreSQL 19 em container (Podman Compose) |
| PDFs | `pdfplumber` (leitura) e `reportlab` (exemplos) |
| Testes | `pytest` no backend; `npm run build` no frontend |

Versões exatas: veja [`VERSIONS.md`](VERSIONS.md).

---

## Pré-requisitos

- **Podman** (recomendado neste projeto) ou Docker Desktop com Compose.
  No Windows, confirme com `podman --version`.
- **uv** (`uv --version`) — baixa o Python do projeto automaticamente.
- **Node.js 26 LTS** e **npm** (`node -v`, `npm -v`).
- Opcional: Git Bash ou WSL para rodar `scripts/smoke.sh`.

> O projeto foi escrito para Python 3.15, mas está rodando em **3.14.10** porque
> o `zstandard` ainda não publica wheel `cp315` e não há compilador C++ nesta
> máquina. Isso está registrado em `DECISIONS.md`; para voltar ao 3.15 basta
> instalar o Microsoft C++ Build Tools (ou aguardar o wheel) e restaurar
> `backend/.python-version` e `requires-python`.

---

## Subindo tudo do zero

### 0. Clone o repositório

```bash
git clone git@github.com:wakim/contas-a-pagar-agentes.git
cd contas-a-pagar-agentes
```

Se ainda não tiver uma chave SSH configurada no GitHub, use a URL HTTPS:
`https://github.com/wakim/contas-a-pagar-agentes.git`.

### 1. Banco (Postgres 19)

```bash
podman compose up -d
podman compose ps        # deve mostrar graph-postgres Up/healthy
```

O `docker-compose.yml` é um arquivo Compose padrão: funciona com `podman compose`
ou `docker compose`. O volume `pgdata` guarda os dados. O script
`docker/init.sql` também cria o banco `invoices_test` usado pelos testes.

Para apagar o banco e começar de novo:

```bash
podman compose down -v
podman compose up -d
```

### 2. Backend

```bash
cd backend
uv sync
cp .env.example .env          # no PowerShell: Copy-Item .env.example .env
uv run alembic upgrade head   # cria/atualiza o schema (o startup também roda)
uv run python scripts/seed.py
uv run python scripts/generate_samples.py
uv run uvicorn app.main:app --reload --port 8000
```

- O schema é versionado com **Alembic**. `uv run alembic upgrade head` cria um
  banco zerado; o startup da API repete a migração de forma idempotente. Para uma
  nova migração: `uv run alembic revision --autogenerate -m "descricao"`.
- `seed.py` é idempotente e cria 4 fornecedores e 4 pedidos fictícios.
- `generate_samples.py` gera os 6 PDFs em `backend/samples/`.
- Health check: <http://localhost:8000/api/health> deve devolver
  `{"status":"ok","db":true,"llm_provider":"mock"}`.

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env          # no PowerShell: Copy-Item .env.example .env
npm run dev
```

Abra <http://localhost:3000>. O frontend fala direto com o FastAPI em
`VITE_API_URL` (padrão `http://localhost:8000`).

### 4. Use o sistema

1. Em **Exemplos**, clique em **Enviar** no `01_nf_ok_abaixo_limite.pdf`.
2. Abra a nota: a linha do tempo mostra o grafo andando e a aba **Fluxo** mostra
   o caminho percorrido. O PDF aparece ao lado.
3. Troque o usuário para **Bruno (Gestor)** e abra **Admin** para decidir as
   pendências.

### 5. Detalhes de UX

- Trocar o usuário no cabeçalho atualiza menus, ações e contador **sem recarregar
  a página**; a escolha fica no `localStorage`.
- A tabela de notas abre com clique, **Enter** ou **Espaço** (foco visível).
- No detalhe, o PDF tem **Abrir em nova aba** e **Baixar** além do iframe.
- O upload mostra o progresso real do envio (`XMLHttpRequest`).
- A revisão manual valida os campos no navegador e destaca o que está inválido.
- A tela de decisão atualiza sozinha a cada 2 s enquanto aguarda/processa e
  reidrata o formulário quando chega uma nova pausa.
- A aba **Dados extraídos** tem **Payload bruto** (copiar/baixar JSON) e o
  **histórico por tentativa** do loop, útil para depurar o exemplo 04.
- O Mermaid da aba **Fluxo** só é carregado quando a aba é aberta.

---

## Testes

Com o banco no ar:

```bash
cd backend
uv run pytest -q
```

Os testes usam o banco `invoices_test` e o LLM mock (sem rede e sem chave). Também
podem ser rodados individualmente, por exemplo `uv run pytest tests/test_cnpj.py`.

Frontend:

```bash
cd frontend
npm run build
```

Roteiro de API (Etapa 3):

```bash
cd backend
pwsh -NoProfile -File scripts/smoke.ps1
# ou, no Git Bash/WSL:
bash scripts/smoke.sh
```

> O `smoke.ps1` usa `-SkipHttpErrorCheck` e precisa do **PowerShell 7** (`pwsh`).
> O Windows PowerShell 5.1 não tem esse parâmetro.

O roteiro faz reset → envia o exemplo 02 → espera `WAITING_APPROVAL` → confirma
403 como operadora → aprova como gestor → espera `SCHEDULED` → confirma 409 no
reenvio e 400 para arquivo que não é PDF.

---

## Exemplos incluídos

| Arquivo | O que testa | Resultado esperado |
|---|---|---|
| `01_nf_ok_abaixo_limite.pdf` | Tudo confere, valor ≤ R$ 5.000 | `SCHEDULED` |
| `02_nf_ok_acima_limite.pdf` | Tudo confere, valor > R$ 5.000 | `WAITING_APPROVAL` → aprovar `SCHEDULED` / rejeitar `REJECTED` |
| `03_nf_divergencia_preco.pdf` | Preço diferente do pedido | `WAITING_EMAIL_REVIEW` → enviar `SUPPLIER_CONTACTED` |
| `04_nf_total_inconsistente.pdf` | Total impresso errado | 3 tentativas → `WAITING_MANUAL_REVIEW` |
| `05_nf_fornecedor_desconhecido.pdf` | CNPJ válido não cadastrado | `WAITING_MANUAL_REVIEW` |
| `06_proposta_comercial.pdf` | Não é nota fiscal | `REJECTED` |

Com `MOCK_FIRST_ATTEMPT_ERROR=true`, o mock erra o total na primeira extração de
propósito para o loop aparecer; a segunda tentativa vem correta.

---

## Gerenciamento (gestor)

Duas ações ficam disponíveis quando o usuário selecionado é **Bruno (Gestor)**:

- **Excluir nota**: menu de ações na tabela de notas ou botão **Excluir** no
  detalhe. A exclusão é definitiva e remove a nota, os eventos, as decisões, o
  pagamento agendado, os e-mails, o PDF em disco e o checkpoint do grafo. Notas em
  `RECEIVED` ou `PROCESSING` não podem ser excluídas (HTTP 409) para não
  interromper o grafo no meio da execução.
- **Novo pedido**: em **Pedidos**, botão **Novo pedido**. Escolha um fornecedor já
  cadastrado, informe um número único, o status (aberto/fechado) e os itens. O
  total é calculado pela soma dos itens; os valores unitários são digitados em
  reais e convertidos para centavos. Número duplicado retorna HTTP 409.

Endpoints novos: `DELETE /api/invoices/{id}`, `GET /api/suppliers`,
`POST /api/purchase-orders`. Como o resto dos papéis, **isto não é autenticação**:
o `X-User-Role` só simula quem é o gestor.

`GET /api/config` expõe `approval_threshold_cents`, `max_extraction_attempts` e
`llm_provider`. A tela de decisão formata o limite a partir desse endpoint, então
mudar `APPROVAL_THRESHOLD_CENTS` no `.env` (e reiniciar o backend) já reflete na
interface, sem rebuild do frontend.

---

## Mock × LLM real (OpenCode)

O padrão é `LLM_PROVIDER=mock`: determinístico, sem rede e sem custo. É o modo dos
testes e o único que funciona sem chave.

Para usar o LLM real:

1. Crie uma chave em <https://opencode.ai/auth>.
2. Edite `backend/.env` (o arquivo é ignorado pelo git; nunca versione a chave):

```ini
LLM_PROVIDER=real
OPENCODE_API_KEY=sua-chave-aqui
LLM_MODEL=deepseek-v4.1-flash
# plano Go (chave atual do projeto):
OPENCODE_BASE_URL=https://opencode.ai/inference/go/openai/v1/
# plano Zen: https://opencode.ai/zen/v1
```

3. Confirme que o modelo aparece na lista:

```bash
# Git Bash / WSL
curl "$OPENCODE_BASE_URL/models" -H "Authorization: Bearer $OPENCODE_API_KEY"
# PowerShell
curl.exe "$env:OPENCODE_BASE_URL/models" -H "Authorization: Bearer $env:OPENCODE_API_KEY"
```

4. Reinicie o backend e rode os exemplos. Ajuste prompts em
   `backend/app/llm/prompts.py` se necessário.

Notas importantes:

- No plano **Go**, o gateway exige um session ID estável por conversa e um user
  agent próprio; sem eles a resposta é 400 ("missing x-opencode-session"). O
  cliente já envia `x-opencode-session` (um por nota) e
  `User-Agent: contas-a-pagar-agentes/1.0`.
- O projeto usa `ChatOpenAI` com `with_structured_output(..., method="function_calling")`.
  Não use os modelos GPT (Responses API) nem Claude (API da Anthropic) neste
  cliente.
- Erros comuns: **401** = chave errada; **402/403** = sem crédito ou o plano não
  inclui o modelo. O backend grava essas causas em pt-BR na linha do tempo.
- **Validação com LLM real (02/12/2026):** os 6 exemplos chegaram aos resultados
  esperados com `deepseek-v4.1-flash` no OpenCode Go, incluindo as decisões
  humanas (aprovar, rejeitar, enviar e-mail com assunto editado e corrigir o
  total na revisão manual). O loop do exemplo 04 rodou 3 tentativas antes da
  revisão manual.

---

## API: listas e paginação

- `GET /api/invoices` e `GET /api/admin/queue` aceitam `limit` (padrão 50,
  máximo 200) e `offset` (padrão 0), por exemplo
  `GET /api/invoices?status=SCHEDULED&limit=20&offset=40`.
- A lista devolve um payload enxuto (`InvoiceListItem`): identificadores, status,
  fornecedor, número e valor resumidos. O JSON completo (`extracted_data`,
  `pending_action`) fica em `GET /api/invoices/{id}`, e caminhos internos
  (`stored_path`, `sha256`) não são mais expostos.
- O detalhe carrega fornecedor, pedido com itens, eventos, e-mail e pagamento em
  um número previsível de queries (`selectinload`).

## Regras de negócio (P1-7)

- **Duplicidade de negócio:** o `sha256` pega o mesmo arquivo; além dele, o
  `match_purchase_order` procura outra nota com o mesmo `(CNPJ do emitente,
  número da nota)` e grava um evento de aviso ("Possível nota duplicada"), sem
  bloquear o fluxo — a decisão continua humana.
- **Itens do pedido ausentes na nota:** geram a divergência
  `item_missing_in_invoice` e seguem para o e-mail ao fornecedor.
- **Vencimento no passado:** a nota vai para revisão manual
  (`review_reason`), sem agendar pagamento.
- **Tolerâncias configuráveis:** `UNIT_PRICE_TOLERANCE_BPS` (padrão 50 = 0,5%),
  `TOTAL_TOLERANCE_CENTS` (5) e `MAX_INVOICE_AGE_DAYS` (365). Qualquer
  `match_result` fora de `match`/`divergence`/`*_not_found` cai em revisão manual.

---

## Onde está o loop e onde está o grafo

- **O loop** é `extract_invoice ⇄ validate_extraction`. O nó `extract_invoice`
  (`backend/app/graph/nodes.py`) recebe os erros da validação anterior como
  feedback no prompt. `validate_extraction` roda as regras de
  `backend/app/domain/validation.py`. A aresta que fecha o ciclo está em
  `backend/app/graph/builder.py`, e a decisão (tentar de novo ou ir para revisão
  manual) está em `after_validate`, em `backend/app/graph/routes.py`.
- **O grafo** é o processo inteiro em volta do loop: ler PDF, classificar,
  extrair, validar, conferir o pedido, pausar para humano, agendar ou rejeitar.
  A montagem e as arestas estão em `builder.py`; as pausas usam `interrupt()` nos
  nós `manager_approval`, `review_supplier_email` e `manual_review`; a execução,
  o `PostgresSaver` e a retomada após queda estão em `runner.py`.

```mermaid
flowchart TD
    START([início]) --> load_pdf_text
    load_pdf_text --> classify_document
    classify_document -->|nota_fiscal| extract_invoice
    classify_document -->|outro| reject_document
    extract_invoice --> validate_extraction
    validate_extraction -->|ok| match_purchase_order
    validate_extraction -->|erro e tentativas < 3| extract_invoice
    validate_extraction -->|erro e tentativas >= 3| manual_review
    manual_review -->|corrigido| validate_extraction
    manual_review -->|rejeitar| reject_document
    match_purchase_order -->|confere e <= limite| schedule_payment
    match_purchase_order -->|confere e > limite| manager_approval
    match_purchase_order -->|divergência| draft_supplier_email
    match_purchase_order -->|fornecedor ou pedido não encontrado| manual_review
    manager_approval -->|aprovar| schedule_payment
    manager_approval -->|rejeitar| reject_document
    draft_supplier_email --> review_supplier_email
    review_supplier_email -->|enviar| mark_supplier_contacted
    review_supplier_email -->|descartar| reject_document
    schedule_payment --> END([fim])
    mark_supplier_contacted --> END
    reject_document --> END
```

O diagrama acima também é servido por `GET /api/graph` e renderizado na aba
**Fluxo**, com os nós visitados destacados.

### Recuperação após reinício

Cada nota é uma `thread_id` do LangGraph. Se o backend cair no meio de um
processamento, ao subir de novo ele procura notas em `PROCESSING` há mais de
2 minutos e notas em `RECEIVED` há mais de 1 minuto. `RECEIVED` órfã começa do
zero (ou continua, se já houver checkpoint); `PROCESSING` continua do último
checkpoint. A linha do tempo registra "Execução retomada após reinício.".

Notas em `FAILED` não são retomadas automaticamente. O gestor pode usar
`POST /api/admin/invoices/{id}/retry` (ou o botão **Tentar novamente** no
detalhe): a nota volta para `PROCESSING`, limpa `error_message` e retoma uma
decisão pendente ou o checkpoint; sem checkpoint, começa do zero.

As decisões do gestor usam um outbox: `decisions.payload` é gravado na mesma
transação que muda a nota para `PROCESSING` e o grafo é retomado pelo `id` da
decisão. Se o processo cair entre o commit e a retomada, a recuperação reaplica a
decisão pendente (`applied_at IS NULL`) sem duplicar eventos. Uma decisão já
aplicada não é reaplicada por outro worker (`FOR UPDATE SKIP LOCKED` +
`claimed_at`).

---

## Papéis (não é autenticação)

O frontend envia `X-User-Name` e `X-User-Role` (`operator` ou `manager`), com a
escolha salva no `localStorage`. **Isto não é autenticação de verdade**: qualquer
cliente pode forjar o header. Serve apenas para demonstrar o fluxo de decisão.
A API responde 403 nas rotas de Admin quando o papel não é `manager`.

### Segurança e privacidade no modo demo

- `/api/dev/reset` só existe com `APP_ENV=dev`; fora disso responde **404**.
- Upload e decisões têm rate limit em memória (`RATE_LIMIT_UPLOAD_PER_MINUTE` e
  `RATE_LIMIT_DECISIONS_PER_MINUTE`; `0` desliga). Em produção, prefira limitar
  no proxy/gateway.
- Erros devolvidos à interface não incluem traceback nem caminho absoluto; o
  detalhe completo fica no log do servidor.
- **Dados enviados ao provedor LLM:** o texto integral extraído do PDF (emitente,
  CNPJ, itens, valores e demais dados impressos) vai no prompt de classificação e
  extração. Não há redação automática de PII nesta versão.
- **Retenção:** política padrão de **180 dias** (`RETENTION_DAYS`) para PDFs,
  eventos, decisões, e-mails e pagamentos. O expurgo é manual:

  ```bash
  cd backend
  uv run python scripts/purge.py --days 180          # dry-run
  uv run python scripts/purge.py --days 180 --apply  # apaga de verdade
  ```

  Só notas em status terminal entram no expurgo; notas aguardando humano ou em
  processamento são preservadas.

---

## Estrutura

```
backend/
  app/
    api/            upload, admin, samples, pedidos, fornecedores, dev/reset
    domain/         CNPJ, validação, conferência nota × pedido, dinheiro
    graph/          estado, nós, arestas, builder e runner
    llm/            schemas, prompts, mock e cliente OpenCode Zen
    main.py         FastAPI, CORS, lifespan e recuperação
  scripts/          seed, geração dos PDFs, CLI do grafo, smoke tests
  tests/            pytest (CNPJ, validação, matching, rotas, grafo)
frontend/
  src/routes/       /, /exemplos, /pedidos, /notas/$id, /admin, /admin/$id
  src/components/   StatusBadge, UploadDropzone, Timeline, FlowDiagram
  src/lib/          api.ts, format.ts, user.ts
```

---

## Limitações conhecidas

- PDFs escaneados (sem texto) não são suportados; a nota é rejeitada com motivo.
- PDFs com mais de 20 páginas ou 200 mil caracteres (configuráveis em
  `MAX_PDF_PAGES`/`MAX_PDF_CHARS`) vão para revisão manual, assim como PDFs
  corrompidos.
- Falha transitória do LLM (429/5xx/rede) é repetida com backoff; se persistir,
  a nota vai para revisão manual. Resposta fora do schema também cai em revisão
  manual, e o e-mail ao fornecedor usa um template determinístico nesse caso.
  As instruções do PDF são tratadas como dados (prompt anti-injeção).
- Só CNPJ numérico é validado (o alfanumérico da Receita é melhoria futura).
- O envio de e-mail é **simulado**; nenhum e-mail sai de verdade.
- O schema é criado por migrações Alembic (`backend/alembic/`); os testes
  continuam usando `create_all` num banco separado (`invoices_test`).
- A rodada com LLM real foi validada com o plano OpenCode Go; com uma chave do
  plano Zen, troque apenas `OPENCODE_BASE_URL`.

---

## Backlog de melhorias

A revisão pós-entrega (02/12/2026) está documentada em
[`IMPROVEMENTS.md`](IMPROVEMENTS.md): correções de confiabilidade (P0),
arquitetura e observabilidade (P1), frontend/UX (P2) e processo/testes (P3), com
evidências, critérios de aceite, testes e ordem sugerida por sessão.

---

## Ideias de exercícios

1. Adicionar um nó de detecção de nota duplicada por número + CNPJ (além do
   sha256 do arquivo).
2. Rodar classificação e extração em paralelo e juntar os resultados.
3. Adicionar limite de custo por nota (somar tokens das chamadas ao LLM).
4. Criar um nó que consulta o fornecedor em uma API externa antes de conferir.
5. Implementar autenticação real (ex.: OIDC) no lugar dos headers de papel.
6. Adicionar paginação e busca na lista de notas.
7. Trocar o mock por um segundo modelo real e comparar a qualidade da extração.
8. Criar um relatório de divergências por fornecedor a partir dos eventos.
