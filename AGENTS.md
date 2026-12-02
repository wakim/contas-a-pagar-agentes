# Projeto: Contas a Pagar com Agentes (LangGraph + FastAPI + TanStack Start)

Este arquivo é a especificação completa do projeto. Leia tudo antes de começar.
**Implemente o projeto inteiro, do começo ao fim, numa única execução, sem parar
para pedir confirmação entre etapas.** O resultado esperado é o sistema completo
da seção 12 (tudo, incluindo LLM real, aba Fluxo, recuperação após reinício e
README). As etapas da seção 12 são só a **ordem de construção** e uma lista de
verificações para você rodar sozinho enquanto avança; elas não são pontos de parada.
Só pare antes do fim se estiver realmente bloqueado (ex.: falta a chave de API ou
o Docker não sobe); nesse caso explique o bloqueio e o que já está pronto.

O usuário está **aprendendo** loop engineering e graph engineering. Por isso:
- Escreva comentários curtos em português nos pontos-chave: onde existe um loop
  (ciclo extrair → validar), onde há uma aresta condicional, onde há um `interrupt()`
  (pausa para humano) e por que um nó usa ou não usa IA.
- Prefira código simples e explícito a abstrações espertas.

---

## 0. Regras de trabalho para o agente

1. O arquivo `PROGRESS.md` **já existe** na raiz, com todas as etapas quebradas em
   tarefas e verificações pendentes. Ele é o seu roteiro: siga as tarefas na ordem,
   marque `[x]` em cada uma assim que concluir e verificar, e atualize o "Status
   geral" no topo. Siga as regras de uso escritas no próprio arquivo. Não recrie o
   arquivo do zero. Ao retomar um trabalho interrompido, comece pela primeira
   tarefa `[ ]` dele.
2. Antes de usar uma API de biblioteca que você não tem certeza, consulte a
   documentação oficial da versão instalada. Isto vale especialmente para
   LangGraph (interrupt, Command, PostgresSaver) e TanStack Start (rotas, CLI).
   Não invente nomes de funções.
3. Rode os testes e os comandos de verificação você mesmo ao fim de cada etapa,
   corrija o que falhar e só então siga para a próxima. Não deixe erros
   acumulados para o final. Só declare o projeto pronto se **todas** as
   verificações da seção 12 passarem.
4. Nunca coloque chaves de API no código nem faça commit de `.env`. Use
   `.env.example` com valores de exemplo.
5. Código, nomes de variáveis, tabelas e endpoints em **inglês**. Textos da
   interface, mensagens de erro mostradas ao usuário e prompts do LLM em
   **português do Brasil**.
6. Se algo da especificação for impossível ou ambíguo, escolha a opção mais simples,
   registre a decisão em `DECISIONS.md` e siga em frente.
7. Não adicione bibliotecas além das listadas sem necessidade real. Se adicionar,
   registre em `DECISIONS.md`.

---

## 1. O que o sistema faz

Um usuário (operador) faz upload de um PDF de nota fiscal na aplicação web. Um
grafo de agentes (LangGraph) no backend processa a nota:

1. Lê o texto do PDF.
2. Classifica o documento (é nota fiscal ou não?) — **usa IA**.
3. Extrai os dados estruturados da nota — **usa IA**.
4. Valida a extração com regras determinísticas (CNPJ, soma dos itens, datas).
   Se falhar, devolve os erros para a IA e tenta de novo — **este é o loop**,
   com no máximo 3 tentativas.
5. Confere a nota contra o pedido de compra cadastrado (ERP simulado no Postgres).
6. Decide o caminho com **regras de negócio em código** (não IA):
   - Tudo confere e valor ≤ R$ 5.000,00 → agenda o pagamento automaticamente.
   - Tudo confere e valor > R$ 5.000,00 → pausa e espera aprovação do gestor.
   - Há divergência com o pedido → a IA redige um e-mail ao fornecedor e o gestor
     revisa antes de "enviar" (o envio é simulado, apenas registrado).
   - Extração falhou 3 vezes, fornecedor ou pedido não encontrado → revisão manual.
   - Documento não é nota fiscal → rejeitado.
7. Cada passo grava um evento (linha do tempo) no banco. A interface mostra o
   status e a linha do tempo atualizando sozinha.

O gestor usa a área **Admin** da mesma aplicação para aprovar, rejeitar, revisar
e-mails e corrigir dados manualmente.

---

## 2. Stack e versões

| Camada | Tecnologia |
|---|---|
| Frontend | React + TypeScript + **TanStack Start** (rotas por arquivo) + TanStack Query + Tailwind CSS + **shadcn/ui** (componentes) + `lucide-react` (ícones) + `sonner` (toasts) |
| Backend | **Python 3.15** + **FastAPI** (endpoints síncronos `def`) + Uvicorn |
| Agentes | **LangGraph** com checkpointer **PostgresSaver** (síncrono) |
| LLM | **OpenCode Zen** (gateway compatível com a API da OpenAI) via `langchain-openai` (`ChatOpenAI` com `base_url`). Chave `OPENCODE_API_KEY` |
| Banco | **PostgreSQL 19** via Docker Compose (imagem `postgres:19`). SQLAlchemy (última versão, API síncrona) + psycopg 3 |
| PDFs | Salvos em disco local (`backend/storage/invoices/`). O banco guarda só o caminho |
| Leitura de PDF | `pdfplumber` |
| Geração de PDFs de exemplo | `reportlab` |
| Gerenciador Python | `uv` |
| Node.js | **Node.js 26 LTS** com `npm` |
| Testes | `pytest` (backend). Frontend: verificação manual + `npm run build` sem erros |

**Por que tudo síncrono no backend:** é mais simples e evita erros comuns de
async. O grafo roda em segundo plano via `BackgroundTasks` do FastAPI, que executa
funções síncronas num threadpool. Não misture async e sync.

### Política de versões: sempre a última versão estável

Este projeto usa a **última versão estável de tudo**. Referência (dezembro de 2026):

| Item | Versão | Observação |
|---|---|---|
| Python | **3.15** | Lançado em 9 de outubro de 2026 |
| PostgreSQL | **19** | Lançado em 19 de novembro de 2026 |
| Node.js | **26 LTS** | LTS desde 28 de outubro de 2026. Não use o Node 27 (ainda não é LTS) |
| Bibliotecas Python e npm | **a mais recente no momento da instalação** | Ver regras abaixo |

Regras:
1. **Runtimes fixados no projeto:**
   - `backend/.python-version` com `3.15` e, no `pyproject.toml`,
     `requires-python = ">=3.15"`. Crie o projeto com `uv init --python 3.15`.
     O `uv` baixa o Python 3.15 sozinho se não estiver instalado.
   - `frontend/.nvmrc` com `26` e `"engines": {"node": ">=26"}` no `package.json`.
   - `docker-compose.yml` com `image: postgres:19` (nunca `latest`, para não
     mudar de versão principal sem querer).
2. **Bibliotecas:** instale sempre sem fixar versão, para pegar a mais recente:
   `uv add fastapi` (não `fastapi==x.y`) e `npm install pacote@latest`. Use
   `npx shadcn@latest` e `npx @tanstack/cli@latest`. Os arquivos de lock
   (`uv.lock` e `package-lock.json`) registram as versões exatas e devem ir para o git.
3. **Nada de versões antigas copiadas de exemplos.** Se um tutorial ou a sua memória
   sugerir uma versão específica antiga, ignore e instale a mais recente. Isto
   vale especialmente para LangGraph, LangChain, FastAPI, SQLAlchemy, TanStack,
   Tailwind e shadcn: as APIs mudam entre versões, então **consulte a documentação
   da versão que foi instalada**, não a que você lembra.
4. **Conferência ao final da etapa 0 e da entrega:** rode `uv tree --outdated`
   (ou `uv pip list --outdated`) e `npm outdated` e atualize o que estiver atrás.
   O resultado esperado é nenhum pacote desatualizado.
5. **Plano B de compatibilidade** (só se algo realmente quebrar):
   - Se alguma biblioteca Python ainda não tiver suporte ao 3.15 (erro de
     instalação ou de wheel), primeiro tente a versão mais nova dela. Se não
     resolver, use Python 3.14 e registre em `DECISIONS.md` qual biblioteca causou
     a troca.
   - Se a imagem `postgres:19` der problema, use `postgres:18` e registre.
   - Nunca rebaixe mais de uma versão principal sem perguntar ao usuário.
6. **`VERSIONS.md`:** ao final, gere na raiz uma tabela com a versão exata de
   Python, PostgreSQL, Node.js, npm, uv e de cada dependência direta (backend e
   frontend), para o usuário saber exatamente o que está rodando.

Pacotes Python (adicione com `uv add`, sem fixar versão):
```
fastapi "uvicorn[standard]" python-multipart pydantic-settings
sqlalchemy "psycopg[binary,pool]"
langgraph langgraph-checkpoint-postgres
langchain-openai
pdfplumber reportlab
```
Dev: `pytest httpx`

---

## 3. Estrutura de pastas

```
/
├── AGENTS.md                 (este arquivo)
├── PROGRESS.md             (checklist de etapas; já existe)
├── DECISIONS.md
├── VERSIONS.md               (versões exatas, gerado no final)
├── README.md                 (como rodar tudo, escrito na etapa 7)
├── docker-compose.yml        (só o Postgres)
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── storage/invoices/     (PDFs enviados; no .gitignore)
│   ├── samples/              (PDFs de exemplo gerados)
│   ├── scripts/
│   │   ├── generate_samples.py
│   │   ├── seed.py
│   │   └── run_graph_cli.py  (roda o grafo para um PDF pelo terminal)
│   ├── app/
│   │   ├── main.py           (FastAPI app, lifespan, CORS, routers)
│   │   ├── config.py         (Settings com pydantic-settings)
│   │   ├── db.py             (engine, SessionLocal, Base, create_all)
│   │   ├── models.py         (tabelas SQLAlchemy)
│   │   ├── schemas.py        (modelos Pydantic da API)
│   │   ├── storage.py        (salvar/ler PDFs com segurança)
│   │   ├── events.py         (helper para gravar eventos e mudar status)
│   │   ├── api/
│   │   │   ├── invoices.py
│   │   │   ├── admin.py
│   │   │   ├── samples.py
│   │   │   └── dev.py        (reset do banco, só em dev)
│   │   ├── domain/
│   │   │   ├── cnpj.py       (validação de CNPJ)
│   │   │   ├── validation.py (regras de validação da extração)
│   │   │   ├── matching.py   (conferência nota × pedido)
│   │   │   └── money.py      (formatação em reais)
│   │   ├── llm/
│   │   │   ├── client.py     (escolhe LLM real ou mock)
│   │   │   ├── prompts.py    (todos os prompts)
│   │   │   ├── schemas.py    (InvoiceExtraction, Classification, SupplierEmail)
│   │   │   └── mock.py       (LLM falso baseado em regex)
│   │   └── graph/
│   │       ├── state.py      (InvoiceState)
│   │       ├── nodes.py      (um função por nó)
│   │       ├── routes.py     (funções de aresta condicional)
│   │       ├── builder.py    (monta e compila o StateGraph)
│   │       └── runner.py     (start_run, resume_run)
│   └── tests/
│       ├── test_cnpj.py
│       ├── test_validation.py
│       ├── test_matching.py
│       ├── test_routes.py
│       └── test_graph_end_to_end.py
└── frontend/                 (gerado pelo CLI do TanStack)
```

---

## 4. Banco de dados

Use SQLAlchemy (última versão) com `Mapped[...]` e `mapped_column`. IDs `uuid` gerados no
Python (`uuid.uuid4`). Datas com timezone (`DateTime(timezone=True)`).
**Dinheiro sempre em centavos como inteiro** (`int`), nunca `float`.

Para simplificar, crie as tabelas com `Base.metadata.create_all(engine)` no
startup (não use Alembic neste projeto; registre isso em `DECISIONS.md`).

### Tabelas

**suppliers**
- `id` uuid PK
- `name` text not null
- `cnpj` char(14) unique not null (só dígitos)
- `email` text not null

**purchase_orders**
- `id` uuid PK
- `number` text unique not null (ex.: `PO-1001`)
- `supplier_id` FK → suppliers
- `status` text not null: `open` | `closed`
- `total_cents` int not null
- `created_at`

**purchase_order_items**
- `id` uuid PK
- `purchase_order_id` FK → purchase_orders
- `description` text not null
- `quantity` numeric(12,3) not null
- `unit_price_cents` int not null

**invoices**
- `id` uuid PK (também é o `thread_id` do LangGraph)
- `original_filename` text
- `stored_path` text not null (caminho relativo dentro de `STORAGE_DIR`)
- `sha256` char(64) unique not null (detecta upload duplicado)
- `status` text not null (ver seção 6)
- `doc_type` text null: `nota_fiscal` | `outro`
- `extracted_data` jsonb null (último resultado da extração)
- `validation_errors` jsonb null (lista de strings)
- `divergences` jsonb null (lista de objetos, ver seção 7.3)
- `extraction_attempts` int default 0
- `supplier_id` FK null
- `purchase_order_id` FK null
- `pending_action` jsonb null (o que o humano precisa decidir; ver seção 8)
- `error_message` text null
- `created_at`, `updated_at`

**invoice_events** (linha do tempo)
- `id` uuid PK
- `invoice_id` FK
- `node` text (nome do nó do grafo, ou `api`)
- `kind` text: `info` | `warning` | `error` | `llm` | `human`
- `message` text (pt-BR, legível)
- `data` jsonb null
- `created_at`

**decisions** (decisões humanas)
- `id`, `invoice_id`, `action` text, `decided_by` text, `comment` text null,
  `payload` jsonb null, `created_at`

**scheduled_payments**
- `id`, `invoice_id` unique, `amount_cents` int, `due_date` date, `created_at`

**supplier_emails**
- `id`, `invoice_id`, `to_email`, `subject`, `body`,
  `status`: `draft` | `sent_simulated` | `discarded`, `created_at`

As tabelas do checkpointer do LangGraph são criadas por `checkpointer.setup()`.
Não crie essas tabelas manualmente.

### Dados iniciais (`scripts/seed.py`)

Empresas **fictícias**. Gere CNPJs válidos com a função `generate_cnpj()` de
`domain/cnpj.py` usando uma semente fixa (os mesmos CNPJs a cada execução) e
salve-os também em `backend/samples/fixtures.json` para o gerador de PDFs usar.

| Fornecedor | E-mail |
|---|---|
| Papelaria Horizonte Ltda | financeiro@papelariahorizonte.example |
| TecnoParts Componentes Ltda | cobranca@tecnoparts.example |
| Limpeza Total Serviços Ltda | contato@limpezatotal.example |
| Gráfica Aurora Ltda | financeiro@graficaaurora.example |

| Pedido | Fornecedor | Itens |
|---|---|---|
| PO-1001 | Papelaria Horizonte | Papel A4 75g caixa 10 resmas — 50 × R$ 25,00 = R$ 1.250,00 |
| PO-1002 | TecnoParts | Monitor 27 polegadas — 8 × R$ 2.300,00 = R$ 18.400,00 |
| PO-1003 | Limpeza Total | Kit limpeza profissional — 20 × R$ 89,90 = R$ 1.798,00 |
| PO-1004 | Gráfica Aurora | Cartão de visita couchê (cento) — 500 × R$ 3,20 = R$ 1.600,00 |

O seed deve ser idempotente (rodar duas vezes não duplica nada).

---

## 5. PDFs de exemplo (`scripts/generate_samples.py`)

Gere com `reportlab` em `backend/samples/`. Layout simples, parecido com uma
DANFE simplificada, **sempre com os mesmos rótulos** para o mock conseguir ler:

```
NOTA FISCAL DE SERVIÇO / PRODUTO (EXEMPLO FICTÍCIO)
Número: 000123   Série: 1
Data de emissão: 15/11/2026   Vencimento: 15/12/2026
Emitente: Papelaria Horizonte Ltda
CNPJ emitente: 12.345.678/0001-95
Destinatário: Empresa Exemplo S.A.   CNPJ: 98.765.432/0001-10
Pedido de compra: PO-1001

Itens
Descrição | Qtd | Valor unit. | Valor total
Papel A4 75g caixa 10 resmas | 50 | R$ 25,00 | R$ 1.250,00

VALOR TOTAL DA NOTA: R$ 1.250,00
```

Use datas relativas à data atual (emissão = hoje − 5 dias, vencimento = hoje + 25
dias) para nenhuma nota parecer "do futuro".

| Arquivo | Conteúdo | Resultado esperado |
|---|---|---|
| `01_nf_ok_abaixo_limite.pdf` | Igual ao PO-1001 | `SCHEDULED` (pagamento agendado sem humano) |
| `02_nf_ok_acima_limite.pdf` | Igual ao PO-1002 (R$ 18.400,00) | `WAITING_APPROVAL` → aprovar → `SCHEDULED`; rejeitar → `REJECTED` |
| `03_nf_divergencia_preco.pdf` | PO-1003, mas 20 × R$ 99,90 = R$ 1.998,00 | `WAITING_EMAIL_REVIEW` → enviar → `SUPPLIER_CONTACTED` |
| `04_nf_total_inconsistente.pdf` | PO-1004, itens somam R$ 1.600,00 mas o total impresso é R$ 1.860,00 | Validação falha 3× → `WAITING_MANUAL_REVIEW` |
| `05_nf_fornecedor_desconhecido.pdf` | "Fornecedor Desconhecido ME", CNPJ válido mas não cadastrado | `WAITING_MANUAL_REVIEW` |
| `06_proposta_comercial.pdf` | Uma proposta comercial em texto corrido, sem campos de nota | `REJECTED` (classificado como `outro`) |

Escreva `backend/samples/expected.json` com o status final esperado de cada arquivo
(antes de qualquer decisão humana). Os testes usam esse arquivo.

---

## 6. Status da nota

| Status | Significado |
|---|---|
| `RECEIVED` | Upload feito, grafo ainda não começou |
| `PROCESSING` | Grafo rodando |
| `WAITING_APPROVAL` | Pausado: gestor precisa aprovar pagamento acima do limite |
| `WAITING_EMAIL_REVIEW` | Pausado: gestor precisa revisar o e-mail ao fornecedor |
| `WAITING_MANUAL_REVIEW` | Pausado: dados precisam de correção manual |
| `SCHEDULED` | Pagamento agendado (fim) |
| `SUPPLIER_CONTACTED` | E-mail ao fornecedor "enviado" (fim) |
| `REJECTED` | Rejeitado (fim) |
| `FAILED` | Erro inesperado de sistema (fim; mostra `error_message`) |

Os status `WAITING_*` são os que aparecem na fila do Admin.

---

## 7. O grafo (o coração do projeto)

### 7.1 Diagrama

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

O ciclo `extract_invoice ⇄ validate_extraction` **é o loop**. O grafo é o processo
inteiro em volta dele. Explique isso num comentário em `builder.py`.

### 7.2 Estado (`graph/state.py`)

Use `TypedDict` com `total=False`. Só tipos serializáveis em JSON (str, int,
bool, list, dict, None). Datas como string ISO. Dinheiro em centavos (int).

```python
class InvoiceState(TypedDict, total=False):
    invoice_id: str
    pdf_text: str
    doc_type: str                 # "nota_fiscal" | "outro"
    extracted: dict | None        # InvoiceExtraction.model_dump(mode="json")
    validation_errors: list[str]
    extraction_attempts: int
    supplier_id: str | None
    purchase_order_id: str | None
    match_result: str             # "match" | "divergence" | "supplier_not_found" | "po_not_found"
    divergences: list[dict]
    email_draft: dict | None      # {"to": ..., "subject": ..., "body": ...}
    human_decision: dict | None   # último resume recebido
    final_status: str
```

### 7.3 Nós (`graph/nodes.py`)

Cada nó: recebe `state`, devolve **só as chaves que mudou**. Cada nó grava ao
menos um evento com `events.log(invoice_id, node, kind, message, data)` e, quando
muda o status, usa `events.set_status(invoice_id, status)`. Cada nó abre sua
própria sessão do banco (`with SessionLocal() as s:`).

| Nó | IA? | O que faz |
|---|---|---|
| `load_pdf_text` | não | Lê o PDF com `pdfplumber`, junta o texto de todas as páginas. Se o texto vier vazio (PDF escaneado), registra erro e define `doc_type="outro"` com motivo "PDF sem texto (escaneado não é suportado)". Status → `PROCESSING` |
| `classify_document` | sim | Chama o LLM com o prompt de classificação. Saída estruturada `Classification`. Salva `doc_type` na nota |
| `extract_invoice` | sim | Incrementa `extraction_attempts`. Se houver `validation_errors` no estado, inclui no prompt (é o feedback do loop). Saída estruturada `InvoiceExtraction`. Salva `extracted_data` e tentativas na nota |
| `validate_extraction` | não | Roda `domain/validation.py`. Salva `validation_errors`. Lista vazia = ok |
| `match_purchase_order` | não | Roda `domain/matching.py`. Salva `supplier_id`, `purchase_order_id`, `divergences` |
| `manager_approval` | não (humano) | Grava `pending_action`, status `WAITING_APPROVAL`, chama `interrupt(...)` |
| `draft_supplier_email` | sim | LLM redige e-mail a partir das divergências. Grava em `supplier_emails` com status `draft` |
| `review_supplier_email` | não (humano) | Grava `pending_action` com o rascunho, status `WAITING_EMAIL_REVIEW`, `interrupt(...)`. Se o gestor editar assunto/corpo, usa a versão editada |
| `manual_review` | não (humano) | Grava `pending_action` com dados extraídos e erros/motivo, status `WAITING_MANUAL_REVIEW`, `interrupt(...)`. Se o gestor mandar dados corrigidos, substitui `extracted` e zera `validation_errors` |
| `schedule_payment` | não | Cria `scheduled_payments` (vencimento da nota ou hoje + 30 dias). Idempotente (se já existe, não duplica). Status `SCHEDULED` |
| `mark_supplier_contacted` | não | Marca e-mail como `sent_simulated`. **Não envia e-mail de verdade.** Status `SUPPLIER_CONTACTED` |
| `reject_document` | não | Status `REJECTED` com o motivo no evento |

### 7.4 Arestas condicionais (`graph/routes.py`)

Funções puras, sem banco e sem IA, fáceis de testar:

```python
def after_classify(state) -> str:            # "extract_invoice" | "reject_document"
def after_validate(state) -> str:            # "match_purchase_order" | "extract_invoice" | "manual_review"
def after_match(state) -> str:               # "schedule_payment" | "manager_approval" | "draft_supplier_email" | "manual_review"
def after_manager_approval(state) -> str:    # "schedule_payment" | "reject_document"
def after_email_review(state) -> str:        # "mark_supplier_contacted" | "reject_document"
def after_manual_review(state) -> str:       # "validate_extraction" | "reject_document"
```

O limite de aprovação vem de `settings.approval_threshold_cents` (padrão 500000)
e o máximo de tentativas de `settings.max_extraction_attempts` (padrão 3).

### 7.5 Regras de validação (`domain/validation.py`)

`validate(extracted: dict) -> list[str]`. Mensagens em pt-BR, específicas, porque
**elas voltam para o LLM como feedback**. Exemplos de mensagens boas:
"A soma dos itens é R$ 1.600,00, mas o total extraído é R$ 1.860,00."

Regras:
1. Campos obrigatórios presentes: número, data de emissão, nome e CNPJ do
   emitente, pelo menos 1 item, total.
2. CNPJ do emitente válido (dígitos verificadores).
3. Para cada item: `quantity * unit_price_cents` ≈ `total_cents` (tolerância de 1
   centavo por item, arredondando com `ROUND_HALF_UP`).
4. Soma de `total_cents` dos itens = `total_cents` da nota (tolerância 1 centavo).
5. Data de emissão não pode estar no futuro nem ter mais de 365 dias.
6. Se houver vencimento, ele não pode ser anterior à emissão.

### 7.6 Validação de CNPJ (`domain/cnpj.py`)

```python
WEIGHTS_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
WEIGHTS_2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

def only_digits(value: str) -> str: ...

def _check_digit(digits: str, weights: list[int]) -> str:
    total = sum(int(d) * w for d, w in zip(digits, weights))
    rest = total % 11
    return "0" if rest < 2 else str(11 - rest)

def is_valid_cnpj(value: str) -> bool:
    d = only_digits(value)
    if len(d) != 14 or d == d[0] * 14:
        return False
    return d[12] == _check_digit(d[:12], WEIGHTS_1) and d[13] == _check_digit(d[:13], WEIGHTS_2)

def generate_cnpj(rng: random.Random) -> str:
    base = "".join(str(rng.randint(0, 9)) for _ in range(8)) + "0001"
    d1 = _check_digit(base, WEIGHTS_1)
    d2 = _check_digit(base + d1, WEIGHTS_2)
    return base + d1 + d2

def format_cnpj(d: str) -> str:  # "12.345.678/0001-95"
```

Observação para `DECISIONS.md`: o projeto valida só CNPJ numérico. O CNPJ
alfanumérico da Receita Federal fica como melhoria futura.

### 7.7 Conferência nota × pedido (`domain/matching.py`)

`match(session, extracted) -> MatchResult` com `result`, `supplier_id`,
`purchase_order_id`, `divergences`.

1. Busca o fornecedor pelo CNPJ (só dígitos). Não achou → `supplier_not_found`.
2. Busca o pedido pelo `purchase_order_number` extraído, que precisa pertencer ao
   fornecedor e estar `open`. Se a nota não informar o pedido e o fornecedor tiver
   exatamente 1 pedido aberto, usa esse. Senão → `po_not_found`.
3. Compara itens pela descrição normalizada (minúsculas, sem acentos via
   `unicodedata`, espaços colapsados). Para cada item da nota gere divergência se:
   - não existe no pedido → `{"type": "item_not_in_po", "description": ...}`
   - quantidade maior que a do pedido → `{"type": "quantity", "description", "invoice": q, "po": q}`
   - preço unitário diferente em mais de 0,5% → `{"type": "unit_price", "description", "invoice_cents", "po_cents"}`
4. Total da nota diferente do total do pedido em mais de R$ 0,05 →
   `{"type": "total", "invoice_cents", "po_cents"}`.
5. Sem divergências → `match`. Com divergências → `divergence`.

### 7.8 Pausa para humano com `interrupt()` — leia com atenção

Use `from langgraph.types import interrupt, Command`.

- Dentro do nó humano: grave `pending_action` e o status **antes** de chamar
  `interrupt(payload)`. O valor retornado por `interrupt()` é a decisão do humano.
- **Pegadinha importante:** quando o grafo é retomado, o nó que chamou
  `interrupt()` **roda de novo desde o começo**. Por isso, tudo o que vem antes do
  `interrupt()` precisa ser idempotente (gravar o mesmo status e o mesmo
  `pending_action` de novo não causa problema; inserir linhas novas causa). Não
  insira eventos duplicados: grave o evento "aguardando decisão" só se o status
  atual ainda não for o `WAITING_*` correspondente.
- Depois do `interrupt()`, limpe `pending_action` (`None`) e grave um evento
  `kind="human"` com a decisão.
- Para retomar: `graph.invoke(Command(resume=decision_dict), config)` com o mesmo
  `thread_id`.
- O frontend **não** lê o estado do LangGraph. Ele lê `invoices.pending_action` e
  `invoices.status`. Isso mantém a API simples.

### 7.9 Checkpointer e execução (`graph/builder.py` e `graph/runner.py`)

- Crie no startup do FastAPI (lifespan) um `psycopg_pool.ConnectionPool` com
  `kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}`,
  um `PostgresSaver(pool)`, chame `.setup()` uma vez e compile o grafo com
  `builder.compile(checkpointer=checkpointer)`. Feche o pool no shutdown.
  Confira na documentação da versão instalada de `langgraph-checkpoint-postgres`
  se esse é o jeito recomendado; ajuste se necessário e registre em `DECISIONS.md`.
- **Atenção às duas URLs:** SQLAlchemy usa `postgresql+psycopg://...` e o psycopg
  puro usa `postgresql://...`. Use duas variáveis de ambiente (seção 10).
- `config = {"configurable": {"thread_id": str(invoice_id)}, "recursion_limit": 50}`.
- `start_run(invoice_id)`: chama `graph.invoke({"invoice_id": ..., "extraction_attempts": 0}, config)`.
- `resume_run(invoice_id, decision)`: chama `graph.invoke(Command(resume=decision), config)`.
- Ambos envolvem tudo em `try/except Exception`: em caso de erro, status `FAILED`,
  `error_message` preenchido e evento `kind="error"` com o traceback resumido.
  Nunca deixe a nota presa em `PROCESSING`.
- Ambos rodam via `BackgroundTasks.add_task(...)` a partir dos endpoints.
- `scripts/run_graph_cli.py caminho.pdf` deve rodar o grafo de forma síncrona
  pelo terminal e imprimir cada nó executado (use `graph.stream(..., stream_mode="updates")`).
  Útil para depurar sem frontend.

---

## 8. LLM

### 8.1 Cliente (`llm/client.py`)

- `LLM_PROVIDER=mock` → usa `llm/mock.py` (padrão nos testes; não precisa de chave).
- `LLM_PROVIDER=real` → usa o **OpenCode Zen**, que expõe uma API compatível com a
  da OpenAI. Crie o modelo assim:
  ```python
  from langchain_openai import ChatOpenAI

  model = ChatOpenAI(
      model=settings.llm_model,            # padrão: "deepseek-v4.1-flash"
      base_url=settings.opencode_base_url, # https://opencode.ai/zen/v1
      api_key=settings.opencode_api_key,   # OPENCODE_API_KEY
      temperature=0,
      timeout=60,
      max_retries=2,
  )
  ```
- A chave é a mesma que o usuário usa no opencode (criada em https://opencode.ai/auth).
  Ela vai só em `backend/.env` como `OPENCODE_API_KEY`. Nunca no código.
- **Escolha do modelo:** liste os modelos disponíveis com
  `curl https://opencode.ai/zen/v1/models -H "Authorization: Bearer $OPENCODE_API_KEY"`.
  **O modelo do projeto é `deepseek-v4.1-flash`** (DeepSeek V4.1 Flash, servido pelo
  endpoint `/v1/chat/completions`). Antes de usar, confirme que esse ID aparece na
  lista de modelos. Se não aparecer (o nome pode ter mudado), use a versão Flash
  mais recente do DeepSeek da lista e registre em `DECISIONS.md`. Não troque para
  outro modelo sem o usuário pedir. Por ser um modelo mais leve, capriche nos
  prompts e confie no loop de validação para corrigir erros de extração.
  Os modelos GPT do Zen usam a Responses API e os
  modelos Claude usam um endpoint no formato da Anthropic; **não use esses dois
  grupos** com `ChatOpenAI` neste projeto. - **Assinatura OpenCode Go:** se a chave for do plano Go em vez do Zen, a base URL
  muda para `https://opencode.ai/zen/go/v1` e só os modelos desse plano funcionam.
  Por isso a base URL é configurável.
- Use **saída estruturada** com
  `model.with_structured_output(PydanticModel, method="function_calling")`.
  Use `function_calling` (e não `json_schema`), porque nem todo modelo do gateway
  aceita `json_schema`. Se o modelo escolhido não suportar tool calling, troque de
  modelo em vez de tentar extrair JSON de texto livre.
- Exponha três funções: `classify(text) -> Classification`,
  `extract(text, previous_errors) -> InvoiceExtraction`,
  `draft_email(supplier_name, invoice_number, po_number, divergences) -> SupplierEmail`.
- `temperature=0`, timeout de 60 s e `max_retries=2` (o próprio `ChatOpenAI` refaz
  a chamada em erro de rede). Erro 401 = chave errada; 402/403 = falta crédito ou o
  plano não inclui o modelo. Mostre essas causas em pt-BR no evento de erro.
- Registre cada chamada como evento `kind="llm"` com nome da função, duração em ms
  e, se disponível, tokens de entrada e saída.

### 8.2 Schemas (`llm/schemas.py`)

```python
class Classification(BaseModel):
    doc_type: Literal["nota_fiscal", "outro"]
    reason: str

class InvoiceItem(BaseModel):
    description: str
    quantity: Decimal
    unit_price_cents: int
    total_cents: int

class InvoiceExtraction(BaseModel):
    document_number: str
    series: str | None = None
    issue_date: date
    due_date: date | None = None
    supplier_name: str
    supplier_cnpj: str          # só dígitos, 14 caracteres
    buyer_cnpj: str | None = None
    purchase_order_number: str | None = None
    items: list[InvoiceItem]
    total_cents: int

class SupplierEmail(BaseModel):
    subject: str
    body: str
```

### 8.3 Prompts (`llm/prompts.py`)

Classificação:
```
Você classifica documentos de contas a pagar.
Responda "nota_fiscal" se o texto for uma nota fiscal ou fatura com emitente,
CNPJ, itens e valor total. Caso contrário responda "outro".
Explique o motivo em uma frase.

Documento:
<<<
{pdf_text}
>>>
```

Extração:
```
Extraia os dados da nota fiscal abaixo.
Regras:
- Valores em centavos, como inteiros (R$ 1.250,00 = 125000).
- CNPJ só com dígitos (14 caracteres).
- Datas no formato AAAA-MM-DD.
- Copie a descrição dos itens exatamente como está no documento.
- Não invente dados. Se o número do pedido de compra não aparecer, deixe nulo.
- Extraia o valor total exatamente como impresso, mesmo que pareça errado.

{feedback_block}

Documento:
<<<
{pdf_text}
>>>
```
`feedback_block` fica vazio na 1ª tentativa. Nas seguintes:
```
Sua extração anterior foi rejeitada pela validação automática com estes erros:
- {erro 1}
- {erro 2}
Releia o documento com atenção e corrija. Se o próprio documento estiver
inconsistente, mantenha o valor impresso.
```

E-mail ao fornecedor:
```
Escreva um e-mail curto, educado e formal, em português do Brasil, para o
fornecedor {supplier_name}, sobre a nota fiscal {invoice_number} referente ao
pedido {po_number}. Liste claramente cada divergência encontrada, com valores
em reais, e peça uma nota corrigida ou uma explicação. Assine como
"Equipe de Contas a Pagar". Não invente informações além destas divergências:
{divergences_text}
```

### 8.4 Mock (`llm/mock.py`)

Determinístico, sem rede, baseado em regex sobre o layout dos PDFs de exemplo:
- `classify`: `nota_fiscal` se o texto contém "CNPJ emitente" e "VALOR TOTAL"; senão `outro`.
- `extract`: lê os campos pelos rótulos fixos.
- **Simulação do loop:** se `MOCK_FIRST_ATTEMPT_ERROR=true`, na 1ª tentativa
  (quando `previous_errors` está vazio) o mock devolve o total com dois dígitos
  trocados (ex.: 125000 → 152000). A validação pega o erro, o loop roda e a 2ª
  tentativa vem certa. Assim o usuário vê o loop funcionando mesmo sem chave de API.
- `draft_email`: monta o texto com um template a partir das divergências.

---

## 9. API (FastAPI)

Prefixo `/api`. CORS liberado para `CORS_ORIGINS`. Respostas em JSON com
modelos Pydantic em `schemas.py`. Dinheiro sempre em centavos; o frontend formata.

**Papéis (simplificado, só para desenvolvimento):** o frontend envia os headers
`X-User-Name` e `X-User-Role` (`operator` | `manager`). Endpoints de decisão
exigem `manager` e respondem 403 caso contrário. Escreva em `DECISIONS.md` e no
README que **isto não é autenticação de verdade**.

| Método e rota | Descrição |
|---|---|
| `GET /api/health` | `{"status":"ok","db":true,"llm_provider":"mock"}` |
| `POST /api/invoices` | Upload multipart (campo `file`). Valida: extensão `.pdf`, primeiros bytes `%PDF`, até 10 MB. Calcula sha256; se já existir, 409 com `{"detail": "...", "invoice_id": "..."}`. Salva como `STORAGE_DIR/<uuid>.pdf` (nunca use o nome original no caminho). Cria a nota `RECEIVED`, evento "Arquivo recebido", agenda `start_run`. Responde 201 com a nota |
| `GET /api/invoices` | Lista, mais recentes primeiro. Filtro opcional `?status=` |
| `GET /api/invoices/{id}` | Detalhe: nota + fornecedor + pedido (com itens) + eventos em ordem cronológica + pagamento agendado + e-mail |
| `GET /api/invoices/{id}/file` | Devolve o PDF (`FileResponse`, `application/pdf`, `Content-Disposition: inline`) |
| `GET /api/admin/queue` | Notas com status `WAITING_*` (exige `manager`) |
| `POST /api/admin/invoices/{id}/decision` | Corpo: `{"action": ..., "comment": "...", "email": {"subject","body"}?, "corrected_data": {...}?}`. Valida se a ação é permitida para o status atual (tabela abaixo). Em uma transação com `SELECT ... FOR UPDATE`, confere o status, grava em `decisions`, muda status para `PROCESSING` e agenda `resume_run`. Se o status mudou nesse meio tempo, 409 |
| `GET /api/samples` | Lista os PDFs de `backend/samples/` com o resultado esperado |
| `GET /api/samples/{name}/file` | Baixa um exemplo |
| `POST /api/samples/{name}/submit` | Envia o exemplo como se fosse um upload (reaproveita a mesma função do upload) |
| `GET /api/purchase-orders` | Lista pedidos com itens (para consulta na interface) |
| `GET /api/graph` | `{"mermaid": graph.get_graph().draw_mermaid()}` |
| `POST /api/dev/reset` | Só se `APP_ENV=dev`: apaga notas, eventos, decisões, pagamentos, e-mails, arquivos enviados e checkpoints. Mantém fornecedores e pedidos |

Ações permitidas:

| Status | Ações |
|---|---|
| `WAITING_APPROVAL` | `approve`, `reject` |
| `WAITING_EMAIL_REVIEW` | `send_email` (com `email` editado opcional), `discard` |
| `WAITING_MANUAL_REVIEW` | `resubmit` (com `corrected_data` obrigatório, validado como `InvoiceExtraction`), `reject` |

---

## 10. Configuração

`backend/.env.example`:
```
APP_ENV=dev
DATABASE_URL=postgresql+psycopg://app:app@localhost:5432/invoices
CHECKPOINT_DATABASE_URL=postgresql://app:app@localhost:5432/invoices
STORAGE_DIR=./storage/invoices
SAMPLES_DIR=./samples
CORS_ORIGINS=http://localhost:3000
LLM_PROVIDER=mock
LLM_MODEL=deepseek-v4.1-flash
OPENCODE_BASE_URL=https://opencode.ai/zen/v1
OPENCODE_API_KEY=
MOCK_FIRST_ATTEMPT_ERROR=true
APPROVAL_THRESHOLD_CENTS=500000
MAX_EXTRACTION_ATTEMPTS=3
```

`frontend/.env.example`:
```
VITE_API_URL=http://localhost:8000
```

`docker-compose.yml`: serviço `postgres` (imagem `postgres:19`), usuário/senha/banco
`app`/`app`/`invoices`, porta 5432, volume nomeado, healthcheck com `pg_isready`.
Para os testes, crie também o banco `invoices_test` (script de init em
`docker/init.sql` montado em `/docker-entrypoint-initdb.d/`).

Adicione ao `.gitignore`: `.env`, `backend/storage/`, `node_modules/`, `.venv/`,
`__pycache__/`, `dist/`, `.output/`.

---

## 11. Frontend (TanStack Start)

Crie com o CLI oficial (confira na documentação se o comando mudou):
```
npx @tanstack/cli create frontend --add-ons tanstack-query,shadcn -y
```
Se o add-on `shadcn` não existir no CLI (veja com
`npx @tanstack/cli create --list-add-ons --framework React`), crie só com
`tanstack-query` e depois inicialize o shadcn dentro de `frontend/`:
```
npx shadcn@latest init
```
Siga o guia oficial de instalação do shadcn para TanStack Start
(ui.shadcn.com/docs/installation/tanstack). Se o CLI do TanStack não funcionar, use
`npm create @tanstack/start@latest frontend`. Registre o caminho usado em
`DECISIONS.md`. Mantenha o Tailwind que vier no template. Remova as páginas de
demonstração do template.

### shadcn/ui — regras
- **Sempre adicione componentes pelo CLI** (`npx shadcn@latest add <nome>`). Nunca
  escreva à mão um componente que o shadcn já oferece.
- Os componentes ficam em `src/components/ui/`. Não edite esses arquivos, exceto
  para ajustes de tema. Componentes do app (ex.: `StatusBadge`, `Timeline`,
  `InvoiceItemsTable`) ficam em `src/components/` e são **composições** dos
  componentes do shadcn.
- Use o alias `@/` (ex.: `import { Button } from "@/components/ui/button"`).
  Confirme que `components.json` e o `tsconfig` estão configurados com esse alias.
- Ícones só do `lucide-react`. Nada de emoji como ícone.
- Use as variáveis de tema do shadcn (`bg-background`, `text-muted-foreground`,
  `border`, `bg-primary` etc.) em vez de cores fixas do Tailwind, para o modo
  escuro funcionar. Cores de status podem usar classes do Tailwind (ex.: verde para
  `SCHEDULED`), sempre com variante `dark:`.
- Não use `window.alert`, `window.confirm` nem `window.prompt`: use `AlertDialog`
  para confirmações e `sonner` (`toast`) para avisos.

Componentes a instalar logo no início:
```
npx shadcn@latest add button card table badge tabs input textarea label select alert alert-dialog dialog skeleton separator scroll-area tooltip sonner dropdown-menu progress
```

Onde usar cada um:

| Componente | Uso |
|---|---|
| `Button` | Todas as ações. `variant="destructive"` para Rejeitar, Descartar e Limpar tudo |
| `Card` | Cartões de exemplos, blocos do detalhe, itens da fila do Admin |
| `Table` | Lista de notas, itens da nota, conferência nota × pedido, pedidos |
| `Badge` | `StatusBadge` (com cor por status) e tipo de evento na linha do tempo |
| `Tabs` | Seções do detalhe da nota (Dados extraídos, Conferência, Linha do tempo, Fluxo) |
| `Input`, `Textarea`, `Label` | Formulários de decisão e revisão manual |
| `Select` | Seletor de usuário no cabeçalho e filtro por status |
| `Alert` | Erros de validação, aviso de permissão, "Aguardando decisão do gestor", erro de API |
| `AlertDialog` | Confirmação de "Limpar tudo" e de Rejeitar |
| `Skeleton` | Estados de carregamento |
| `Progress` | Progresso do upload |
| `ScrollArea` | Linha do tempo longa |
| `Tooltip` | Horário completo e duração das chamadas ao LLM na linha do tempo |
| `DropdownMenu` | Ações secundárias numa linha da tabela, se necessário |
| `sonner` (`Toaster` + `toast`) | Sucesso no upload, decisão registrada, erro 409 de duplicado |

O `Toaster` vai uma única vez no layout raiz (`src/routes/__root.tsx`).

Área de upload: não existe componente pronto de dropzone no shadcn. Faça um
componente `UploadDropzone` em `src/components/` usando um `Card` com borda
tracejada, `<input type="file" accept="application/pdf">` escondido, eventos de
arrastar e soltar e um `Button` "Escolher PDF". Não instale biblioteca de dropzone.

### Princípios
- Busque dados **no navegador** com TanStack Query chamando o FastAPI direto
  (`VITE_API_URL`). Não use server functions do TanStack Start neste projeto
  (registre em `DECISIONS.md`). Se o SSR atrapalhar alguma rota, desative o SSR
  nela (`ssr: false`).
- Um único cliente em `src/lib/api.ts` com `fetch`, tipos TypeScript espelhando
  os schemas do backend, envio automático dos headers de usuário e papel, e erro
  tratado (mostrar `detail` do FastAPI).
- `src/lib/format.ts`: `formatBRL(cents)` com `Intl.NumberFormat("pt-BR", {style:"currency", currency:"BRL"})`,
  `formatCNPJ`, `formatDateTime` (pt-BR).
- Componente `StatusBadge` (baseado no `Badge` do shadcn) com cor e rótulo em pt-BR para cada status.
- Polling: na tela de detalhe e na lista, `refetchInterval: 2000` enquanto houver
  nota em `RECEIVED` ou `PROCESSING`; pare quando não houver.
- Estados de carregamento, vazio e erro em todas as telas.

### Cabeçalho (em todas as páginas)
Nome do app "Contas a Pagar", links "Notas", "Exemplos", "Pedidos", "Admin" (com
contador de pendências quando o papel for gestor) e um seletor de usuário:
"Ana (Operadora)" ou "Bruno (Gestor)". Salve a escolha no `localStorage`.

### Rotas (arquivos em `src/routes/`)

**`/` — Notas**
- Área de upload com arrastar e soltar e botão "Escolher PDF". Aceita só PDF.
  Mostra progresso e o erro de duplicado (409) com link para a nota existente.
- Tabela: arquivo, fornecedor, número, valor, status, data. Clique abre o detalhe.
- Filtro por status.

**`/exemplos` — PDFs de exemplo**
- Cartões com cada PDF de exemplo: nome, o que ele testa, resultado esperado,
  botões "Ver PDF" e "Enviar para processamento" (usa `/api/samples/{name}/submit`
  e navega para o detalhe da nota criada).
- Botão "Limpar tudo (dev)" que chama `/api/dev/reset` com confirmação dentro da
  página (não use `window.confirm`).

**`/notas/$invoiceId` — Detalhe**
- Topo: status, fornecedor, número, valor, pedido vinculado.
- Coluna esquerda: PDF em `<iframe>` apontando para `/api/invoices/{id}/file`.
- Coluna direita, em abas ou seções:
  - **Dados extraídos**: tabela de itens e campos; erros de validação em destaque;
    número de tentativas de extração ("Extraído na 2ª tentativa").
  - **Conferência com o pedido**: itens da nota × itens do pedido lado a lado,
    divergências destacadas.
  - **Linha do tempo**: eventos em ordem, com ícone por `kind`, nome do nó, mensagem
    e horário. Eventos `llm` mostram duração. Isto é o que mostra o grafo andando.
  - **Fluxo**: o diagrama do grafo (renderize o Mermaid de `/api/graph` com o
    pacote `mermaid`) com os nós já visitados e o nó atual destacados a partir
    dos eventos. Faça este item na etapa 6.
- Se a nota estiver `WAITING_*` e o usuário for gestor: botão "Decidir" que leva
  ao Admin. Se for operador: aviso "Aguardando decisão do gestor".

**`/admin` — Fila do gestor**
- Se o papel não for gestor: mensagem explicando e botão para trocar de usuário.
- Lista de pendências agrupadas por tipo (aprovação, e-mail, revisão manual),
  mais antigas primeiro, com valor e há quanto tempo estão esperando.

**`/admin/$invoiceId` — Decisão**
- Mostra o PDF ao lado do formulário de decisão.
- `WAITING_APPROVAL`: resumo (valor, fornecedor, pedido, "Valor acima do limite de
  R$ 5.000,00"), campo de comentário, botões "Aprovar pagamento" e "Rejeitar".
- `WAITING_EMAIL_REVIEW`: lista de divergências, campos editáveis de destinatário
  (só leitura), assunto e corpo, botões "Enviar e-mail (simulado)" e "Descartar".
- `WAITING_MANUAL_REVIEW`: motivo e erros; formulário com os dados extraídos
  editáveis (campos e tabela de itens com adicionar/remover linha, valores digitados
  em reais e convertidos para centavos); botões "Reenviar para validação" e "Rejeitar".
- Depois de decidir: mensagem de sucesso e volta para o detalhe, onde a linha do
  tempo continua atualizando.

**`/pedidos` — Pedidos de compra**
- Tabela simples dos pedidos com itens (só leitura). Ajuda a entender as divergências.

---

## 12. Ordem de construção e verificações

Construa nesta ordem, sem parar entre as etapas. Em cada etapa, rode as
verificações de "Pronto quando" antes de seguir. O LLM falso (`LLM_PROVIDER=mock`)
continua existindo para os testes automáticos e para rodar sem custo, mas a
entrega final é com o LLM real configurado e testado (etapa 6).

Ao terminar tudo, responda ao usuário com: o que foi construído, a saída dos
testes, os comandos para subir o sistema, o que ficou registrado em
`DECISIONS.md` e qualquer verificação que não passou (com o motivo).

### Etapa 0 — Esqueleto
- Estrutura de pastas, `docker-compose.yml`, `.gitignore`, `.env.example`,
  `DECISIONS.md` (o `PROGRESS.md` já existe).
- Backend com `uv`, FastAPI com `/api/health` conectando no banco.
- Frontend criado com o CLI do TanStack, página inicial com o cabeçalho.

**Pronto quando:** `docker compose up -d` sobe o Postgres; `uv run uvicorn app.main:app --reload`
responde em `curl localhost:8000/api/health`; `npm run dev` abre a página em
`localhost:3000` e `npm run build` termina sem erro.

### Etapa 1 — Banco, seed e exemplos
- Modelos, `create_all`, `domain/cnpj.py` com testes, `seed.py`, `generate_samples.py`,
  `expected.json`.

**Pronto quando:** `uv run python scripts/seed.py` roda duas vezes sem duplicar;
`uv run python scripts/generate_samples.py` gera os 6 PDFs; `uv run pytest tests/test_cnpj.py` passa;
abrir os PDFs mostra o layout da seção 5.

### Etapa 2 — Domínio e grafo com mock (sem API, sem frontend)
- `validation.py`, `matching.py`, `routes.py`, `llm/` com mock, `graph/` completo
  com PostgresSaver, `run_graph_cli.py`.
- Testes: `test_validation.py`, `test_matching.py`, `test_routes.py` (cada função
  de rota com todos os ramos) e `test_graph_end_to_end.py` (para cada PDF de
  exemplo, roda o grafo com mock contra o banco `invoices_test` e confere o
  status esperado de `expected.json`; para os que pausam, retoma com uma decisão
  e confere o status final).

**Pronto quando:** `uv run pytest` passa inteiro; `uv run python scripts/run_graph_cli.py samples/01_nf_ok_abaixo_limite.pdf`
mostra os nós na ordem, incluindo **duas** execuções de `extract_invoice` (por
causa do `MOCK_FIRST_ATTEMPT_ERROR`), e termina em `SCHEDULED`.

### Etapa 3 — API
- Todos os endpoints da seção 9, execução em segundo plano, decisões com retomada.

**Pronto quando:** este roteiro funciona com `curl` (escreva-o em `backend/scripts/smoke.sh`):
reset → submeter exemplo 02 → esperar `WAITING_APPROVAL` → decisão como operador
dá 403 → decisão `approve` como gestor → esperar `SCHEDULED`. Reenviar o mesmo
arquivo dá 409.

### Etapa 4 — Frontend: notas, exemplos, detalhe
- Cabeçalho, `/`, `/exemplos`, `/notas/$invoiceId` (sem a aba Fluxo), `/pedidos`.

**Pronto quando:** pelo navegador, enviar cada exemplo leva ao status esperado,
a linha do tempo aparece atualizando sozinha e o PDF aparece no detalhe;
`npm run build` sem erros.

### Etapa 5 — Frontend: admin
- `/admin` e `/admin/$invoiceId` com as três telas de decisão.

**Pronto quando:** pelo navegador, como "Bruno (Gestor)": aprovar o exemplo 02 leva
a `SCHEDULED`; enviar o e-mail do exemplo 03 (editando o assunto) leva a
`SUPPLIER_CONTACTED` e o assunto editado aparece no detalhe; corrigir o total do
exemplo 04 para R$ 1.600,00 e reenviar leva a `SCHEDULED`. Como "Ana (Operadora)",
o Admin mostra o aviso de permissão.

### Etapa 6 — LLM real e visualização do fluxo
- Testar com `LLM_PROVIDER=real` e a chave do OpenCode do usuário (`OPENCODE_API_KEY`). Ajustar prompts se algum
  exemplo não chegar ao resultado esperado (registre o que mudou em `DECISIONS.md`).
- Aba "Fluxo" com o diagrama Mermaid destacando o caminho percorrido.
- Recuperação: no startup, para notas em `PROCESSING` há mais de 2 minutos, chame
  `graph.invoke(None, config)` para continuar do último checkpoint. Registre um
  evento "Execução retomada após reinício". (Isto mostra o valor do checkpointer.)

**Pronto quando:** os 6 exemplos chegam aos resultados esperados com o LLM real;
matar o backend no meio de um processamento e subir de novo faz a nota terminar.

### Etapa 7 — README e acabamento
- `README.md` em pt-BR: pré-requisitos, como subir tudo do zero, como rodar os
  testes, como alternar entre mock e LLM real (OpenCode Zen: onde pegar a chave, como listar e trocar o modelo), o diagrama do grafo, um parágrafo
  explicando "onde está o loop e onde está o grafo" apontando os arquivos, e uma
  seção "Ideias de exercícios" (ex.: adicionar um nó de detecção de nota
  duplicada por número + CNPJ; rodar classificação e extração em paralelo;
  adicionar limite de custo por nota).

**Pronto quando:** seguindo só o README, numa máquina limpa, é possível subir e
processar um exemplo.

---

## 13. Erros comuns a evitar

- Usar `float` para dinheiro. Use centavos `int` e `Decimal` para quantidades.
- Esquecer que o nó com `interrupt()` re-executa ao retomar (seção 7.8).
- Colocar objetos não serializáveis no estado do grafo (datas, Decimal, modelos
  Pydantic, sessões do banco). Converta com `model_dump(mode="json")`.
- Usar a URL `postgresql+psycopg://` no psycopg puro (ela é só do SQLAlchemy).
- Deixar a nota presa em `PROCESSING` depois de uma exceção.
- Salvar o PDF com o nome original (risco de path traversal e colisão).
- Chamar o LLM para decidir regras de negócio (limite de valor, quem aprova). Isso
  é código, nas funções de `routes.py`.
- Fazer o frontend depender do formato interno do estado do LangGraph.
- Enviar e-mail de verdade. O envio é sempre simulado.
