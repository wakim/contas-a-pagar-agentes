"""Cliente LLM: mock determinístico ou gateway OpenCode (API compatível com OpenAI)."""

import threading
import time
from collections import OrderedDict
from typing import Any, Callable

from app import events
from app.config import settings
from app.llm import mock, prompts
from app.llm.schemas import Classification, InvoiceExtraction, SupplierEmail
# Um modelo por nota daria crescimento sem limite. O LRU limita a memória; se uma
# sessão for evictada, o gateway simplesmente recria a sessão na próxima chamada
# (o session id continua sendo enviado em cada request).
MAX_CACHED_MODELS = 64
_chat_models: OrderedDict[str, Any] = OrderedDict()
_models_lock = threading.Lock()

# O plano OpenCode Go exige um session ID estável por conversa e um user agent
# próprio; sem eles o gateway responde 400. Uma nota (thread) = uma conversa.
USER_AGENT = "contas-a-pagar-agentes/1.0"


class LLMError(RuntimeError):
    """Erro de LLM classificado para o grafo decidir o caminho."""


class LLMConfigError(LLMError):
    """Chave/configuração/plano: exige correção humana, não adianta repetir."""


class LLMTransientError(LLMError):
    """429/5xx/rede: pode tentar de novo; se persistir, vira revisão manual."""


class LLMSchemaError(LLMError):
    """Resposta fora do schema/parse: fallback para revisão manual."""


def _cache_get(session_id: str) -> Any | None:
    with _models_lock:
        model = _chat_models.get(session_id)
        if model is not None:
            _chat_models.move_to_end(session_id)
        return model


def _cache_put(session_id: str, model: Any) -> None:
    with _models_lock:
        _chat_models[session_id] = model
        _chat_models.move_to_end(session_id)
        while len(_chat_models) > MAX_CACHED_MODELS:
            _chat_models.popitem(last=False)


def _chat(session_id: str = "standalone"):
    cached = _cache_get(session_id)
    if cached is not None:
        return cached

    from langchain_openai import ChatOpenAI

    if not settings.opencode_api_key:
        raise RuntimeError(
            "OPENCODE_API_KEY não configurado. Defina a chave em backend/.env "
            "ou use LLM_PROVIDER=mock."
        )
    model = ChatOpenAI(
        model=settings.llm_model,
        base_url=settings.opencode_base_url,
        api_key=settings.opencode_api_key,
        temperature=0,
        timeout=60,
        max_retries=2,
        default_headers={
            "x-opencode-session": session_id,
            "User-Agent": USER_AGENT,
        },
    )
    _cache_put(session_id, model)
    return model


def _friendly_error(exc: Exception) -> LLMError:
    """Classifica o erro em configuração, transitório ou schema (mensagens pt-BR)."""
    if isinstance(exc, LLMError):
        return exc
    text = str(exc)
    lowered = text.lower()
    name = type(exc).__name__

    if any(code in text for code in ("401", "402", "403")):
        if "401" in text:
            return LLMConfigError(
                "O gateway OpenCode recusou a chave de API (401). Confira "
                "OPENCODE_API_KEY em backend/.env."
            )
        return LLMConfigError(
            "O gateway OpenCode negou o acesso (402/403): sem crédito ou o plano "
            "não inclui o modelo configurado."
        )
    if (
        name in {"ValidationError", "OutputParserException", "JsonDecodeError"}
        or "failed to parse" in lowered
        or "validation error" in lowered
        or "structured output" in lowered
    ):
        return LLMSchemaError(
            "O LLM devolveu uma resposta fora do formato esperado; a nota foi "
            "encaminhada para revisão manual."
        )
    if any(
        token in lowered
        for token in (
            "429",
            "500",
            "502",
            "503",
            "504",
            "rate limit",
            "timeout",
            "timed out",
            "temporar",
            "connection",
        )
    ):
        return LLMTransientError(
            "O provedor de LLM está temporariamente indisponível (429/5xx/rede). "
            "Tente novamente em instantes."
        )
    return LLMTransientError(f"Falha ao chamar o LLM: {text[:300]}")


def _invoke(
    function_name: str,
    schema: type,
    prompt: str,
    mock_call: Callable[[], Any],
    invoice_id: str | None,
) -> Any:
    start = time.perf_counter()
    attempts = max(1, int(settings.llm_transient_retries) + 1)
    result: Any = None
    last_error: LLMError | None = None
    for attempt in range(1, attempts + 1):
        try:
            if settings.llm_provider == "mock":
                result = mock_call()
            else:
                model = _chat(invoice_id or "standalone").with_structured_output(
                    schema, method="function_calling"
                )
                result = model.invoke(prompt)
            break
        except Exception as exc:
            friendly = _friendly_error(exc)
            last_error = friendly
            if isinstance(friendly, LLMConfigError):
                raise friendly from exc
            if isinstance(friendly, LLMTransientError) and attempt < attempts:
                # Backoff explícito entre tentativas transitórias.
                time.sleep(max(0, settings.llm_retry_backoff_ms) / 1000)
                continue
            if invoice_id:
                events.log(
                    invoice_id,
                    "llm",
                    "error",
                    f"Chamada ao LLM ({function_name}) falhou: {friendly}",
                    {
                        "function": function_name,
                        "attempt": attempt,
                        "error_type": type(friendly).__name__,
                    },
                )
            raise friendly from exc

    duration_ms = int((time.perf_counter() - start) * 1000)
    if invoice_id:
        events.log(
            invoice_id,
            "llm",
            "llm",
            f"Chamada ao LLM ({function_name}) concluída em {duration_ms} ms.",
            {
                "function": function_name,
                "duration_ms": duration_ms,
                "attempts": attempt,
                "error_type": type(last_error).__name__ if last_error else None,
            },
        )
    return result


def classify(text: str, invoice_id: str | None = None) -> Classification:
    return _invoke(
        "classify",
        Classification,
        prompts.classification_prompt(text),
        lambda: mock.classify(text),
        invoice_id,
    )


def extract(
    text: str, previous_errors: list[str] | None = None, invoice_id: str | None = None
) -> InvoiceExtraction:
    errors = previous_errors or []
    return _invoke(
        "extract",
        InvoiceExtraction,
        prompts.extraction_prompt(text, errors),
        lambda: mock.extract(text, errors),
        invoice_id,
    )


def draft_email(
    supplier_name: str,
    invoice_number: str,
    po_number: str,
    divergences: list[dict],
    invoice_id: str | None = None,
) -> SupplierEmail:
    prompt = prompts.email_prompt(
        supplier_name,
        invoice_number,
        po_number,
        mock.divergences_text(divergences),
    )
    return _invoke(
        "draft_email",
        SupplierEmail,
        prompt,
        lambda: mock.draft_email(supplier_name, invoice_number, po_number, divergences),
        invoice_id,
    )
