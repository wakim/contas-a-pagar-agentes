# Progresso do projeto

Checklist de construção, na ordem. A especificação completa está no `AGENTS.md`
(as referências entre parênteses apontam para as seções dele).

**Como usar (agente):**
- Marque `[x]` assim que concluir uma tarefa. Não marque o que não foi verificado.
- Ao fim de cada etapa, rode as verificações dela. Só passe para a próxima com todas marcadas.
- Se algo falhar e você não conseguir resolver, escreva logo abaixo da tarefa:
  `> BLOQUEADO: motivo` e siga para o que não depende dela.
- Pode adicionar subtarefas, mas não apague nem reordene as existentes.
- Para retomar um trabalho interrompido: comece pela primeira tarefa `[ ]` deste arquivo.

**Status geral:** Projeto entregue. Todas as etapas e verificações concluídas, incluindo a rodada com LLM real (OpenCode Go, modelo `deepseek-v4.1-flash`) em 02/12/2026 e os extras pós-entrega de gerenciamento (exclusão de notas e cadastro manual de pedidos).

---

## Etapa 0 — Esqueleto

- [x] Criar estrutura de pastas (seção 3) e `.gitignore` (seção 10)
- [x] Criar `DECISIONS.md` vazio com um título
- [x] `docker-compose.yml` com `postgres:19`, healthcheck e volume (seção 10)
- [x] `docker/init.sql` criando o banco `invoices_test`
- [x] Backend: `uv init --python 3.15`, `.python-version` e `requires-python = ">=3.15"` (seção 2)
  > Plano B aplicado: zstandard não tem wheel cp315; `.python-version` e `requires-python` passaram para 3.14 (ver DECISIONS.md).
- [x] Dependências Python instaladas sem fixar versão (`uv add`), `uv.lock` gerado
- [x] `backend/.env.example` (seção 10) e `app/config.py` com pydantic-settings
- [x] `app/db.py` (engine, `SessionLocal`, `Base`) e `app/main.py` com CORS e `GET /api/health`
- [x] Conferir Node.js 26 LTS instalado (`node -v`); criar `frontend/.nvmrc` com `26` e `engines` no `package.json`
  > Node não estava instalado; instalei o 26.14.0 LTS (ver DECISIONS.md).
- [x] Frontend criado com o CLI do TanStack + add-ons tanstack-query e shadcn (seção 11)
- [x] shadcn inicializado (`components.json`, alias `@/`) e componentes da lista instalados pelo CLI
- [x] `Toaster` do sonner no `__root.tsx`
- [x] Remover páginas de demonstração do template
- [x] `frontend/.env.example` e cabeçalho com links e seletor de usuário (seção 11)

**Verificações**
- [x] `podman compose up -d` sobe o Postgres saudável (Podman, por decisão do usuário)
- [x] `curl localhost:8000/api/health` responde com `"db": true`
- [x] `npm run dev` abre `localhost:3000` com o cabeçalho
- [x] `npm run build` termina sem erro
- [x] `uv run python --version` mostra 3.14.10 (Plano B) e `SELECT version()` no banco mostra PostgreSQL 19
- [x] `uv tree --outdated` e `npm outdated` sem pacotes desatualizados (exceto `uuid-utils`, limitado pelo `langsmith`)
- [x] Um `Button` do shadcn renderiza com o tema (claro e escuro)

---

## Etapa 1 — Banco, seed e PDFs de exemplo

- [x] `app/models.py` com todas as tabelas (seção 4)
- [x] `create_all` no startup
- [x] `domain/cnpj.py`: `only_digits`, `is_valid_cnpj`, `generate_cnpj`, `format_cnpj` (seção 7.6)
- [x] `tests/test_cnpj.py` (válidos, inválidos, dígitos repetidos, com e sem máscara)
- [x] `domain/money.py` (formatar centavos em reais)
- [x] `scripts/seed.py` idempotente com 4 fornecedores e 4 pedidos (seção 4)
- [x] `samples/fixtures.json` com os CNPJs gerados
- [x] `scripts/generate_samples.py` gerando os 6 PDFs (seção 5)
- [x] `samples/expected.json` com o status esperado de cada PDF

**Verificações**
- [x] Rodar o seed duas vezes não duplica registros (4/4/4)
- [x] Os 6 PDFs existem e o texto extraído com `pdfplumber` mostra os rótulos da seção 5
- [x] `uv run pytest tests/test_cnpj.py` passa (5 testes)

---

## Etapa 2 — Domínio, LLM e grafo (sem API e sem frontend)

**Domínio**
- [x] `domain/validation.py` com as 6 regras e mensagens em pt-BR (seção 7.5)
- [x] `domain/matching.py` com fornecedor, pedido, itens e total (seção 7.7)
- [x] `tests/test_validation.py` (um teste por regra, caso válido e inválido)
- [x] `tests/test_matching.py` (match, divergência de preço, quantidade, item ausente, total, fornecedor e pedido não encontrados)

**LLM**
- [x] `llm/schemas.py` (seção 8.2)
- [x] `llm/prompts.py` (seção 8.3)
- [x] `llm/mock.py` com regex e `MOCK_FIRST_ATTEMPT_ERROR` (seção 8.4)
- [x] `llm/client.py` com modo mock e modo real via OpenCode Zen + `deepseek-v4.1-flash` (seção 8.1)
- [x] Registro de cada chamada como evento `kind="llm"` com duração

**Grafo**
- [x] `app/events.py` com `log()` e `set_status()`
- [x] `graph/state.py` (seção 7.2)
- [x] `graph/routes.py` com as 6 funções de aresta (seção 7.4)
- [x] `tests/test_routes.py` cobrindo todos os ramos
- [x] `graph/nodes.py` com os 12 nós (seção 7.3)
- [x] Nós humanos com `interrupt()` idempotentes (seção 7.8)
- [x] `graph/builder.py` com o comentário explicando onde está o loop
- [x] `graph/runner.py` com `start_run`, `resume_run` e tratamento de erro → `FAILED` (seção 7.9)
- [x] PostgresSaver com pool e `setup()` (seção 7.9)
- [x] `scripts/run_graph_cli.py`
- [x] `tests/test_graph_end_to_end.py` com os 6 exemplos e as retomadas

**Verificações**
- [x] `uv run pytest` passa inteiro (38 testes)
- [x] `run_graph_cli.py samples/01_nf_ok_abaixo_limite.pdf` mostra `extract_invoice` duas vezes e termina em `SCHEDULED`
- [x] Exemplo 04 mostra 3 tentativas de extração e para em `WAITING_MANUAL_REVIEW`

---

## Etapa 3 — API

- [x] `app/storage.py` (salvar com nome uuid, ler com segurança)
- [x] `app/schemas.py` com os modelos de resposta
- [x] `POST /api/invoices` com validações, sha256 e 409 em duplicado
- [x] `GET /api/invoices`, `GET /api/invoices/{id}`, `GET /api/invoices/{id}/file`
- [x] Execução em segundo plano com `BackgroundTasks`
- [x] Checagem de papel pelos headers `X-User-Name` e `X-User-Role`
- [x] `GET /api/admin/queue`
- [x] `POST /api/admin/invoices/{id}/decision` com ações permitidas e `SELECT ... FOR UPDATE` (seção 9)
- [x] `GET /api/samples`, `GET /api/samples/{name}/file`, `POST /api/samples/{name}/submit`
- [x] `GET /api/purchase-orders` e `GET /api/graph`
- [x] `POST /api/dev/reset` só com `APP_ENV=dev`
- [x] `backend/scripts/smoke.sh` com o roteiro da verificação (+ `smoke.ps1`)

**Verificações**
- [x] `smoke.ps1` passa: reset → exemplo 02 → `WAITING_APPROVAL` → 403 como operador → aprovar como gestor → `SCHEDULED`
- [x] Reenviar o mesmo PDF retorna 409
- [x] Enviar um arquivo que não é PDF retorna 400 com mensagem em pt-BR

---

## Etapa 4 — Frontend: notas, exemplos, detalhe e pedidos

- [x] `src/lib/api.ts` com tipos, headers de usuário e tratamento de erro
- [x] `src/lib/format.ts` (BRL, CNPJ, data e hora)
- [x] Componente `StatusBadge` (shadcn `Badge`)
- [x] Componente `UploadDropzone` (shadcn `Card` + `Button` + `Progress`)
- [x] Componente `Timeline` (shadcn `ScrollArea` + `Badge` + `Tooltip`)
- [x] `/` — upload com arrastar e soltar, erro 409 com link, tabela e filtro
- [x] `/exemplos` — `Card` por exemplo, enviar exemplo, ver PDF, limpar tudo com `AlertDialog`
- [x] `/notas/$invoiceId` — topo, PDF e `Tabs` com dados extraídos, conferência e linha do tempo
- [x] `/pedidos` — tabela de pedidos com itens
- [x] Polling a cada 2 s enquanto houver nota em `RECEIVED` ou `PROCESSING`
- [x] Estados de carregamento (`Skeleton`), vazio e erro (`Alert`) em todas as telas
- [x] Toasts (`sonner`) para upload, duplicado e erros

**Verificações**
- [x] Pelo navegador, os 6 exemplos chegam ao status esperado (02 já tinha sido aprovado pelo smoke; revalidado na Etapa 5)
- [x] Nenhum `window.alert`/`confirm`/`prompt` no código (`grep`)
- [x] A linha do tempo atualiza sozinha e o PDF aparece no detalhe (iframe verificado no navegador)
- [x] `npm run build` sem erros

---

## Etapa 5 — Frontend: admin

- [x] `/admin` — aviso para operador, fila agrupada por tipo, mais antigas primeiro
- [x] Contador de pendências no cabeçalho para o gestor
- [x] `/admin/$invoiceId` — tela de aprovação
- [x] `/admin/$invoiceId` — tela de revisão de e-mail com assunto e corpo editáveis
- [x] `/admin/$invoiceId` — tela de revisão manual com formulário e tabela de itens editável
- [x] Rejeitar e Descartar pedem confirmação com `AlertDialog`
- [x] Toast de sucesso e volta para o detalhe após decidir

**Verificações**
- [x] Como gestor: aprovar o exemplo 02 → `SCHEDULED`
- [x] Como gestor: editar o assunto e enviar o e-mail do exemplo 03 → `SUPPLIER_CONTACTED`, com o assunto editado no detalhe
- [x] Como gestor: corrigir o total do exemplo 04 para R$ 1.600,00 e reenviar → `SCHEDULED`
- [x] Como operadora: o Admin mostra o aviso de permissão

---

## Etapa 6 — LLM real, fluxo visual e recuperação

- [x] Confirmar que `deepseek-v4.1-flash` aparece em `/v1/models` do OpenCode Zen (ou registrar a troca em `DECISIONS.md`)
  > Confirmado em 02/12/2026 no endpoint do OpenCode Go (`/inference/go/openai/v1`): `deepseek-v4.1-flash` existe, com tool calling e structured output. Não houve troca de modelo.
- [x] Rodar os 6 exemplos com `LLM_PROVIDER=real` e ajustar prompts se preciso (registrar em `DECISIONS.md`)
  > Rodada concluída sem ajuste de prompts. O cliente ganhou os cabeçalhos `x-opencode-session` e `User-Agent` exigidos pelo plano Go (ver `DECISIONS.md`).
- [x] Mensagens de erro em pt-BR para 401, 402 e 403 do gateway (teste em `tests/test_llm_client.py`)
- [x] Aba "Fluxo" com o Mermaid de `/api/graph` e o caminho percorrido destacado
- [x] Retomada no startup das notas presas em `PROCESSING` com `graph.invoke(None, config)`

**Verificações**
- [x] Os 6 exemplos chegam ao resultado esperado com o LLM real
  > 01 `SCHEDULED`; 02 `WAITING_APPROVAL` → aprovar `SCHEDULED` e rejeitar `REJECTED`; 03 `WAITING_EMAIL_REVIEW` → enviar (assunto editado) `SUPPLIER_CONTACTED`; 04 `WAITING_MANUAL_REVIEW` (3 tentativas) → corrigir total para R$ 1.600,00 → `SCHEDULED`; 05 `WAITING_MANUAL_REVIEW` → rejeitar `REJECTED`; 06 `REJECTED`. Nenhuma nota ficou em `PROCESSING`.
- [x] Derrubar o backend no meio de um processamento e subir de novo faz a nota terminar (testado com `MOCK_DELAY_MS`; evento "Execução retomada após reinício" e status final `SCHEDULED`)
- [x] A aba Fluxo mostra o caminho correto para os exemplos 01 e 03

---

## Etapa 7 — README e acabamento

- [x] `README.md` em pt-BR: pré-requisitos e como subir do zero
- [x] README: como rodar os testes
- [x] README: mock × LLM real (onde pegar a chave do OpenCode, como listar e trocar o modelo)
- [x] README: diagrama do grafo e "onde está o loop e onde está o grafo", apontando os arquivos
- [x] README: aviso de que os papéis não são autenticação de verdade
- [x] README: seção "Ideias de exercícios"
- [x] Revisar `DECISIONS.md` para que todas as decisões estejam registradas
- [x] Rodar de novo `uv tree --outdated` e `npm outdated` e atualizar o que estiver atrás (rodando os testes depois)
  > Atualizei `langsmith` 0.16.4 → 0.16.5. Só `uuid-utils` continua atrás, limitado por `langsmith<1.0`.
- [x] Gerar `VERSIONS.md` com as versões exatas de runtimes e dependências diretas

**Verificações**
- [x] Seguindo só o README, com banco zerado (`podman compose down -v`), é possível subir tudo e processar um exemplo
- [x] `uv run pytest` (41 testes) e `npm run build` passam no estado final

---

## Extras pós-entrega — exclusão de notas e pedidos manuais

- [x] `DELETE /api/invoices/{id}` só para gestor, apagando eventos, decisões, pagamento, e-mails, PDF e checkpoint
- [x] Bloqueio da exclusão em `RECEIVED`/`PROCESSING` com 409
- [x] `POST /api/purchase-orders` (gestor) com fornecedor existente, número único e total calculado pelos itens
- [x] `GET /api/suppliers` para alimentar o formulário de pedido
- [x] UI: excluir nota pela lista e pelo detalhe, sempre com `AlertDialog`
- [x] UI: "Novo pedido" em `/pedidos`, com itens dinâmicos, valores em reais e prévia do total
- [x] `tests/test_management_api.py` cobrindo os dois recursos

**Verificações**
- [x] `uv run pytest -q` passa (47 testes)
- [x] `npm run build` sem erros
- [x] Teste no navegador: criar `PO-UI-TESTE` (R$ 21,00) como gestor, excluir uma nota pela lista e cancelar a exclusão no detalhe
- [x] Integração HTTP: 403 para operadora, 409 para número duplicado, 204 na exclusão, 404 depois, PDF e checkpoint removidos
- [x] Nenhum resquício de teste no banco principal (pedido e nota de teste removidos)

---

## Entrega final

- [x] Todas as verificações acima marcadas (ou bloqueios explicados)
- [x] Resumo ao usuário: o que foi construído, saída dos testes, comandos para subir, decisões e pendências
- [x] Repositório publicado: <https://github.com/wakim/contas-a-pagar-agentes> (branch `main`)

---

## Pós-entrega — backlog de melhorias

- [ ] Executar o backlog documentado em [`IMPROVEMENTS.md`](IMPROVEMENTS.md)
  (revisão de 02/12/2026). Ordem sugerida: P0 → CI/testes → P1 → P2 → P3.
  Este bloco é independente das etapas acima e não altera o estado da entrega
  original.
  > P0 (P0-1 a P0-8) concluído em 02/12/2026; P3-3, P1-1/P1-2/P1-4/P1-5/P1-6/P1-7
  > e P2-1 a P2-9 concluídos em 02/12/2026; P3-4 descartado com justificativa.
  > Fora do escopo desta rodada: P1-3 (observabilidade), P3-1 (CI) e P3-2
  > (lacunas de teste). Registro completo em `IMPROVEMENTS.md`.
