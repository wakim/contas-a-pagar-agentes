"""Cliente LLM: mock determinístico ou gateway OpenCode (API compatível com OpenAI)."""

import time
from typing import Any, Callable

from app import events
from app.config import settings
from app.llm import mock, prompts
from app.llm.schemas import Classification, InvoiceExtraction, SupplierEmail

_chat_models: dict[str, Any] = {}

# O plano OpenCode Go exige um session ID estável por conversa e um user agent
# próprio; sem eles o gateway responde 400. Uma nota (thread) = uma conversa.
USER_AGENT = "contas-a-pagar-agentes/1.0"


def _chat(session_id: str = "standalone"):
    if session_id not in _chat_models:
        from langchain_openai import ChatOpenAI

        if not settings.opencode_api_key:
            raise RuntimeError(
                "OPENCODE_API_KEY não configurado. Defina a chave em backend/.env "
                "ou use LLM_PROVIDER=mock."
            )
        _chat_models[session_id] = ChatOpenAI(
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
    return _chat_models[session_id]


def _friendly_error(exc: Exception) -> RuntimeError:
    text = str(exc)
    if "401" in text:
        return RuntimeError(
            "O gateway OpenCode recusou a chave de API (401). Confira OPENCODE_API_KEY em backend/.env."
        )
    if "402" in text or "403" in text:
        return RuntimeError(
            "O gateway OpenCode negou o acesso (402/403): sem crédito ou o plano não inclui "
            "o modelo configurado."
        )
    return RuntimeError(f"Falha ao chamar o LLM: {text[:500]}")


def _invoke(
    function_name: str,
    schema: type,
    prompt: str,
    mock_call: Callable[[], Any],
    invoice_id: str | None,
) -> Any:
    start = time.perf_counter()
    try:
        if settings.llm_provider == "mock":
            result = mock_call()
        else:
            model = _chat(invoice_id or "standalone").with_structured_output(
                schema, method="function_calling"
            )
            result = model.invoke(prompt)
    except RuntimeError:
        raise
    except Exception as exc:
        raise _friendly_error(exc) from exc

    duration_ms = int((time.perf_counter() - start) * 1000)
    if invoice_id:
        events.log(
            invoice_id,
            "llm",
            "llm",
            f"Chamada ao LLM ({function_name}) concluída em {duration_ms} ms.",
            {"function": function_name, "duration_ms": duration_ms},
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
