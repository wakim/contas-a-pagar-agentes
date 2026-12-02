"""Estados do domínio e a única tabela de transições válidas.

Os valores são strings (StrEnum), então continuam iguais aos que o frontend já
consome. Qualquer status/kind/doc_type/e-mail fora destes enums é rejeitado no
Python e também por CHECK CONSTRAINT no banco.
"""

from enum import StrEnum


class InvoiceStatus(StrEnum):
    RECEIVED = "RECEIVED"
    PROCESSING = "PROCESSING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    WAITING_EMAIL_REVIEW = "WAITING_EMAIL_REVIEW"
    WAITING_MANUAL_REVIEW = "WAITING_MANUAL_REVIEW"
    SCHEDULED = "SCHEDULED"
    SUPPLIER_CONTACTED = "SUPPLIER_CONTACTED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class InvoiceEventKind(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    LLM = "llm"
    HUMAN = "human"


class DocType(StrEnum):
    NOTA_FISCAL = "nota_fiscal"
    OUTRO = "outro"


class EmailStatus(StrEnum):
    DRAFT = "draft"
    SENT_SIMULATED = "sent_simulated"
    DISCARDED = "discarded"


class PurchaseOrderStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


WAITING_STATUSES = (
    InvoiceStatus.WAITING_APPROVAL,
    InvoiceStatus.WAITING_EMAIL_REVIEW,
    InvoiceStatus.WAITING_MANUAL_REVIEW,
)

TERMINAL_STATUSES = (
    InvoiceStatus.SCHEDULED,
    InvoiceStatus.SUPPLIER_CONTACTED,
    InvoiceStatus.REJECTED,
)

# Uma única fonte de verdade para as transições. `PROCESSING -> PROCESSING` é
# permitido porque start/resume e o retry reafirmam o status antes de rodar.
ALLOWED_TRANSITIONS: dict[InvoiceStatus, frozenset[InvoiceStatus]] = {
    InvoiceStatus.RECEIVED: frozenset(
        {InvoiceStatus.PROCESSING, InvoiceStatus.FAILED}
    ),
    InvoiceStatus.PROCESSING: frozenset(
        {
            InvoiceStatus.PROCESSING,
            InvoiceStatus.WAITING_APPROVAL,
            InvoiceStatus.WAITING_EMAIL_REVIEW,
            InvoiceStatus.WAITING_MANUAL_REVIEW,
            InvoiceStatus.SCHEDULED,
            InvoiceStatus.SUPPLIER_CONTACTED,
            InvoiceStatus.REJECTED,
            InvoiceStatus.FAILED,
        }
    ),
    InvoiceStatus.WAITING_APPROVAL: frozenset(
        {InvoiceStatus.PROCESSING, InvoiceStatus.FAILED}
    ),
    InvoiceStatus.WAITING_EMAIL_REVIEW: frozenset(
        {InvoiceStatus.PROCESSING, InvoiceStatus.FAILED}
    ),
    InvoiceStatus.WAITING_MANUAL_REVIEW: frozenset(
        {InvoiceStatus.PROCESSING, InvoiceStatus.FAILED}
    ),
    InvoiceStatus.FAILED: frozenset({InvoiceStatus.PROCESSING}),
    InvoiceStatus.SCHEDULED: frozenset(),
    InvoiceStatus.SUPPLIER_CONTACTED: frozenset(),
    InvoiceStatus.REJECTED: frozenset(),
}

# Ações humanas permitidas por status (usada pela API admin).
ACTIONS_BY_STATUS: dict[InvoiceStatus, frozenset[str]] = {
    InvoiceStatus.WAITING_APPROVAL: frozenset({"approve", "reject"}),
    InvoiceStatus.WAITING_EMAIL_REVIEW: frozenset({"send_email", "discard"}),
    InvoiceStatus.WAITING_MANUAL_REVIEW: frozenset({"resubmit", "reject"}),
}


class InvalidTransition(ValueError):
    """Transição de status não permitida pela máquina de estados."""


def parse_status(value: str | InvoiceStatus) -> InvoiceStatus:
    try:
        return value if isinstance(value, InvoiceStatus) else InvoiceStatus(value)
    except ValueError as exc:
        raise ValueError(f"Status inválido: {value!r}.") from exc


def can_transition(current: str | InvoiceStatus, new: str | InvoiceStatus) -> bool:
    current_status = parse_status(current)
    new_status = parse_status(new)
    if current_status == new_status:
        return True
    return new_status in ALLOWED_TRANSITIONS[current_status]


def transition(invoice, new_status: str | InvoiceStatus) -> None:
    """Aplica uma transição válida na nota; levanta InvalidTransition se proibida."""
    current = parse_status(invoice.status)
    new = parse_status(new_status)
    if not can_transition(current, new):
        raise InvalidTransition(
            f"Transição de {current.value} para {new.value} não é permitida."
        )
    invoice.status = new.value
